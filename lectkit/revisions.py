"""Each guide's revision history, read from the store's own change history
(features/revisions.feature; knowledge/spec_build.md, "Revision history").

A consumer. It runs read-only git commands in the store (`rev-parse`, `log`, `cat-file`)
and writes nothing there. A store that is not the top of a git checkout has no history
and gets no stamps. Given an audience's view (lectkit/audience.py) it reads the
history of every store the view was written from: a guide's history is that of the store
that holds it. The store's render/revisions.yaml (format revision-rules) says what
is stamped and what counts:

    families    [{family, file}]: the families of render/guides.yaml whose guides are
                stamped, and the site file the public record of each is written to
    ignore      {lines: [pattern], fields: [name]}: a line a pattern matches, and a key of
                one of these names with everything nested under it, is no part of a
                guide's content. Blank lines and trailing spaces never are
    sections    {heading: pattern, first: name}: a line the pattern matches opens the
                section its first group names; `first` names what comes before any
    labels      first: the label of a guide's first revision
                other: the label of a change no rule fits
                rules: in order, {label, unless: [label], and one of
                         blocks: [kind] with change: more | fewer | text, or with
                                 fields: [name] (those fields' values changed)
                         frontmatter: [field]
                         prose: true | links: true | sections: true}
                descriptions: {label: the words published for it}
    since       a date: earlier revisions are counted and not listed
    redactions  {guide path: [date]}: revisions counted and not listed
    wording     the words of a stamp: revision_count ("{count}"), revision_first and
                revision_last ("{date}"); section_changed and section_unchanged ("{date}")
                where section headings carry a date; date ("{day} {month} {year}") and
                months (twelve names). Without the last two a date is shown as written

render/revision_seed.yaml (format revision-seed) carries earlier history forward:

    entries     [{guide: path, revisions: [{date, labels: [label], sections: [name]}]}]

A seeded guide's revisions are the seed's, then every change the store's history makes
after the guide first appears in it. The commit that brings a seeded guide into the store
is the state the seed ends at and is not a revision. With no seed file a guide's first
revision is the commit that added it.

What is published is dates, counts, labels and section names. No commit identifier, no
message and no earlier text leaves this module.
"""
from __future__ import annotations

import datetime
import fnmatch
import re
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from html import escape, unescape
from pathlib import Path

from lectkit import audience, guides, yamlio
from lectkit.site import RenderError, one_line

CONF_REL = "render/revisions.yaml"
SEED_REL = "render/revision_seed.yaml"
GUIDES_REL = "render/guides.yaml"
KEYS = {"families", "ignore", "sections", "labels", "since", "redactions", "wording"}
RULE_KEYS = {"label", "unless", "blocks", "change", "fields", "frontmatter", "prose", "links",
             "sections"}
CONDITIONS = ("blocks", "frontmatter", "prose", "links", "sections")
CHANGES = ("more", "fewer", "text")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FENCE = re.compile(r"^```([A-Za-z][A-Za-z0-9-]*)\s*$")
_FENCE_END = re.compile(r"^```\s*$")
_LINK = re.compile(r"\[\[([^\[\]|]+)")
_TOP_KEY = re.compile(r"^([A-Za-z_][\w-]*):(.*)$")
_BOLD_LINE = re.compile(r"(<p><strong>)([^<]+)(</strong>)")
_MEMO: dict[tuple, "History"] = {}


def today() -> datetime.date:
    return datetime.date.today()


def _bad(rel: str, text: str) -> RenderError:
    return RenderError(f"{rel}: {text}")


def _load(store: Path, rel: str) -> tuple[dict | None, str]:
    p = Path(store) / rel
    if not p.is_file():
        return None, ""
    text = p.read_text(encoding="utf-8")
    try:
        doc = yamlio.load(text)
    except yamlio.YamlError:
        raise _bad(rel, "not valid YAML") from None
    if not isinstance(doc, dict):
        raise _bad(rel, "expected a mapping")
    return doc, text


def _pattern(rel: str, what: str, value: object, groups: int = 0) -> re.Pattern:
    try:
        rx = re.compile(str(value))
    except re.error:
        raise _bad(rel, f"{what} isn't a pattern the kit can read") from None
    if rx.groups < groups:
        raise _bad(rel, f"{what} needs a group that names the section")
    return rx


def _names(rel: str, what: str, value: object) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(x, str) or not x for x in value):
        raise _bad(rel, f"{what} must be a list of names")
    return value


def _date(rel: str, what: str, value: object) -> str:
    if not _DATE.match(str(value)):
        raise _bad(rel, f"{what} must be a date written yyyy-mm-dd")
    return str(value)


def check_config(conf: dict) -> dict:
    """The rules, checked, with their patterns compiled under `_lines` and `_heading`."""
    rel = CONF_REL
    for key in conf:
        if key not in KEYS:
            raise _bad(rel, f"names something the kit doesn't know ({key})")
    fams = conf.get("families")
    if not isinstance(fams, list) or not fams or any(
            not isinstance(f, dict) or not isinstance(f.get("family"), str) or not f["family"]
            for f in fams):
        raise _bad(rel, "families must list at least one family by name")
    ignore = conf.get("ignore") or {}
    sections = conf.get("sections") or {}
    labels = conf.get("labels")
    wording = conf.get("wording") or {}
    if not all(isinstance(x, dict) for x in (ignore, sections, labels, wording)):
        raise _bad(rel, "ignore, sections, labels and wording must each be a mapping")
    out = {**conf, "wording": wording}
    lines = ignore.get("lines") or []
    if not isinstance(lines, list):
        raise _bad(rel, "ignore: lines must be a list of patterns")
    out["_lines"] = [_pattern(rel, "ignore: a line pattern", x) for x in lines]
    fields = _names(rel, "ignore: fields", ignore.get("fields"))
    out["_fields"] = re.compile(
        r"^(\s*)-?\s*(?:" + "|".join(re.escape(f) for f in fields) + r")\s*:(.*)$") if fields else None
    out["_heading"] = _pattern(rel, "sections: heading", sections["heading"], 1) \
        if sections.get("heading") else None
    out["_first"] = str(sections.get("first") or "")
    for key in ("first", "other"):
        if not isinstance(labels.get(key), str) or not labels[key]:
            raise _bad(rel, f"labels needs {key!r}, a label")
    rules = labels.get("rules") or []
    if not isinstance(rules, list):
        raise _bad(rel, "labels: rules must be a list")
    for rule in rules:
        if not isinstance(rule, dict) or not isinstance(rule.get("label"), str) or not rule["label"]:
            raise _bad(rel, "labels: each rule needs a label")
        what = f"labels: the rule for {rule['label']}"
        for key in rule:
            if key not in RULE_KEYS:
                raise _bad(rel, f"{what} names something the kit doesn't know ({key})")
        if sum(1 for c in CONDITIONS if rule.get(c)) != 1:
            raise _bad(rel, f"{what} needs exactly one of {', '.join(CONDITIONS)}")
        _names(rel, f"{what}: unless", rule.get("unless"))
        if rule.get("blocks"):
            _names(rel, f"{what}: blocks", rule["blocks"])
            if rule.get("fields"):
                _names(rel, f"{what}: fields", rule["fields"])
            elif rule.get("change") not in CHANGES:
                raise _bad(rel, f"{what} needs fields, or a change that is one of {', '.join(CHANGES)}")
        if rule.get("frontmatter"):
            _names(rel, f"{what}: frontmatter", rule["frontmatter"])
    if not isinstance(labels.get("descriptions") or {}, dict):
        raise _bad(rel, "labels: descriptions must be a mapping")
    if conf.get("since") is not None:
        out["since"] = _date(rel, "since", conf["since"])
    red = conf.get("redactions") or {}
    if not isinstance(red, dict) or any(not isinstance(v, list) for v in red.values()):
        raise _bad(rel, "redactions must map a guide to a list of dates")
    out["redactions"] = {str(k): [_date(rel, f"redactions: {k}", d) for d in v] for k, v in red.items()}
    return out


def check_seed(doc: dict) -> dict[str, list[dict]]:
    """{guide path: its seeded revisions, oldest first}."""
    rel = SEED_REL
    rows = doc.get("entries")
    if set(doc) - {"entries"} or not isinstance(rows, list):
        raise _bad(rel, "expected one key, entries, holding a list")
    out: dict[str, list[dict]] = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("guide"), str) or not row["guide"] \
                or not isinstance(row.get("revisions"), list) or not row["revisions"]:
            raise _bad(rel, "each entry needs a guide and a list of revisions")
        if row["guide"] in out:
            raise _bad(rel, f"{row['guide']} is seeded twice")
        revs = []
        for r in row["revisions"]:
            if not isinstance(r, dict):
                raise _bad(rel, f"{row['guide']}: a revision must be a mapping")
            revs.append({"date": _date(rel, f"{row['guide']}: a revision's date", r.get("date")),
                         "labels": _names(rel, f"{row['guide']}: labels", r.get("labels")),
                         "sections": _names(rel, f"{row['guide']}: sections", r.get("sections"))})
        if [r["date"] for r in revs] != sorted(r["date"] for r in revs):
            raise _bad(rel, f"{row['guide']}: its revisions must be oldest first")
        out[row["guide"]] = revs
    return out


# ── a version's content, and what moved between two ──
def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def normalise(text: str, conf: dict) -> str:
    """A guide's text without what the rules ignore, blank lines and trailing spaces."""
    lines = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if any(rx.search(line) for rx in conf["_lines"]):
            continue
        if conf["_fields"] is not None and conf["_fields"].match(line):
            base = _indent(line)
            while i < len(lines) and (not lines[i].strip() or _indent(lines[i]) > base):
                i += 1
            continue
        if line.strip():
            out.append(line.rstrip())
    return "\n".join(out)


@dataclass
class Profile:
    frontmatter: dict[str, str] = field(default_factory=dict)
    blocks: list[tuple[str, str]] = field(default_factory=list)      # (kind, its lines)
    prose: list[str] = field(default_factory=list)
    links: set[str] = field(default_factory=set)
    sections: dict[str, list[str]] = field(default_factory=dict)     # name -> its lines, in order


def profile(text: str, conf: dict) -> Profile:
    """The parts of a normalised guide that the label rules compare."""
    p = Profile()
    lines = text.split("\n")
    start = 0
    if lines[0].strip() == "---" and "---" in [x.strip() for x in lines[1:]]:
        start = [x.strip() for x in lines[1:]].index("---") + 2
        key = ""
        for line in lines[1:start - 1]:
            m = _TOP_KEY.match(line)
            key = m.group(1) if m else key
            p.frontmatter[key] = p.frontmatter.get(key, "") + (m.group(2) if m else line).strip() + "\n"
    section = conf["_first"]
    p.sections[section] = []
    kind: str | None = None
    for line in lines[start:]:
        if kind is not None:
            p.sections[section].append(line)
            if _FENCE_END.match(line):
                kind = None
            else:
                p.blocks[-1] = (kind, p.blocks[-1][1] + line.strip() + "\n")
            continue
        m = _FENCE.match(line)
        if m:
            kind = m.group(1)
            p.blocks.append((kind, ""))
            p.sections[section].append(line)
            continue
        h = conf["_heading"].match(line) if conf["_heading"] is not None else None
        if h:
            section, line = h.group(1).strip(), line[h.end():]
            p.sections.setdefault(section, [])
            if not line.strip():
                continue
        p.sections[section].append(line)
        p.prose.append(line.strip())
        p.links.update(x.strip() for x in _LINK.findall(line))
    return p


def _field_values(texts: list[str], fields: list[str]) -> set[str]:
    rx = re.compile(r"^-?\s*(" + "|".join(re.escape(f) for f in fields) + r")\s*:\s*(.+?)\s*$", re.M)
    return {f"{m.group(1)}={m.group(2)}" for t in texts for m in rx.finditer(t)}


def _fits(rule: dict, a: Profile, b: Profile) -> bool:
    if rule.get("blocks"):
        was = [t for k, t in a.blocks if k in rule["blocks"]]
        now = [t for k, t in b.blocks if k in rule["blocks"]]
        if rule.get("fields"):
            return _field_values(was, rule["fields"]) != _field_values(now, rule["fields"])
        return {"more": len(now) > len(was), "fewer": len(now) < len(was),
                "text": was != now}[rule["change"]]
    if rule.get("frontmatter"):
        return any(a.frontmatter.get(f) != b.frontmatter.get(f) for f in rule["frontmatter"])
    if rule.get("prose"):
        return a.prose != b.prose
    if rule.get("links"):
        return a.links != b.links
    return list(a.sections) != list(b.sections)


def classify(a: Profile | None, b: Profile, conf: dict) -> list[str]:
    """The labels of the change from `a` to `b`, in the rules' order."""
    labels = conf["labels"]
    if a is None:
        return [labels["first"]]
    out: list[str] = []
    for rule in labels.get("rules") or []:
        if set(rule.get("unless") or []) & set(out) or rule["label"] in out:
            continue
        if _fits(rule, a, b):
            out.append(rule["label"])
    return out or [labels["other"]]


def changed_sections(a: Profile | None, b: Profile) -> list[str]:
    if a is None:
        return sorted(n for n in b.sections if b.sections[n])
    return sorted(n for n in set(a.sections) | set(b.sections)
                  if a.sections.get(n, []) != b.sections.get(n, []))


# ── reading the store's history ──
def _git(store: Path, *args: str, stdin: bytes | None = None) -> bytes | None:
    """A read-only git command's output, or None where git can't answer."""
    try:
        r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=store, input=stdin,
                           capture_output=True)
    except OSError:
        return None
    return r.stdout if r.returncode == 0 else None


def _walk(store: Path) -> list[tuple[str, str, list[tuple[str, str, str]]]]:
    """(commit, date, [(status, path, old path)]) for each commit that touched a guide,
    oldest first."""
    out = _git(store, "log", "--reverse", "--format=%x01%H%x1f%ad", "--date=short",
               "--name-status", "-M", "--", guides.GUIDES_DIR) or b""
    commits = []
    for chunk in out.decode("utf-8", errors="replace").split("\x01")[1:]:
        header, _, rest = chunk.partition("\n")
        sha, _, date = header.partition("\x1f")
        changes = []
        for line in rest.split("\n"):
            parts = line.split("\t")
            if len(parts) >= 3 and parts[0].startswith("R"):
                changes.append(("R", parts[2], parts[1]))
            elif len(parts) >= 2:
                changes.append((parts[0][:1], parts[1], ""))
        commits.append((sha.strip(), date.strip(), changes))
    return commits


def _blobs(store: Path, pairs: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """The text of each (commit, path), read in one git process."""
    buf = _git(store, "cat-file", "--batch",
               stdin="".join(f"{sha}:{path}\n" for sha, path in pairs).encode("utf-8")) or b""
    out: dict[tuple[str, str], str] = {}
    pos = 0
    for pair in pairs:
        end = buf.find(b"\n", pos)
        if end < 0:
            break
        header = buf[pos:end].split()
        pos = end + 1
        if len(header) == 3 and header[1] == b"blob":
            size = int(header[2])
            out[pair] = buf[pos:pos + size].decode("utf-8", errors="replace")
            pos += size + 1
    return out


@dataclass
class History:
    conf: dict
    families: dict[str, dict] = field(default_factory=dict)       # family -> its row of the rules
    members: dict[str, list[str]] = field(default_factory=dict)   # family -> its guides now
    records: dict[str, dict] = field(default_factory=dict)        # guide -> its whole record
    counts: Counter = field(default_factory=Counter)

    def public(self, rel: str) -> dict | None:
        """A guide's record as published: without the revisions before `since` and the
        redacted ones. They still count."""
        rec = self.records.get(rel)
        if rec is None:
            return None
        since = self.conf.get("since")
        hidden = set(self.conf["redactions"].get(rel, []))
        kept = [r for r in rec["revisions"]
                if r["date"] not in hidden and (not since or r["date"] >= since)]
        return {**rec, "revisions": kept or rec["revisions"][-1:]}

    def label_words(self) -> dict[str, str]:
        d = self.conf["labels"].get("descriptions") or {}
        return {str(k): one_line(v) for k, v in d.items()}


def _record(versions: list[tuple[str, str]], seed: list[dict] | None, conf: dict) -> dict | None:
    """A guide's record from its (date, text) versions, oldest first."""
    revs = [dict(r) for r in seed or []]
    was_text: str | None = None
    was: Profile | None = None
    for date, raw in versions:
        text = normalise(raw, conf)
        if text == was_text:
            continue
        now = profile(text, conf)
        if was is not None or not seed:
            revs.append({"date": date, "labels": classify(was, now, conf),
                         "sections": changed_sections(was, now)})
        was_text, was = text, now
    if was is None:
        return None
    for n, r in enumerate(revs, 1):
        r["rev"] = n
    last = {name: r["date"] for r in revs for name in r["sections"]}
    return {"first": revs[0]["date"], "last": revs[-1]["date"], "count": len(revs),
            "section_last": {n: last.get(n, revs[0]["date"]) for n in was.sections if was.sections[n]},
            "revisions": revs}


def history(store: Path) -> History | None:
    """The revision history of the store's stamped guides, or None when the store has no
    rules. Read once for each state of the store."""
    store = Path(store)
    doc, conf_text = _load(store, CONF_REL)
    if doc is None:
        return None
    conf = check_config(doc)
    seed_doc, seed_text = _load(store, SEED_REL)
    seeds = check_seed(seed_doc) if seed_doc is not None else {}
    pages, pages_text = _load(store, GUIDES_REL)
    patterns = {str(f.get("name")): str(f.get("guides")) for f in (pages or {}).get("families") or []
                if isinstance(f, dict)}
    hist = History(conf=conf)
    live = [rel for _, _, rel in guides.find([("", store)])]
    for row in conf["families"]:
        if row["family"] not in patterns:
            raise _bad(CONF_REL, f"{GUIDES_REL} has no family {row['family']}")
        hist.families[row["family"]] = row
        hist.members[row["family"]] = [r for r in live if fnmatch.fnmatchcase(r, patterns[row["family"]])]
    wanted = {r for rels in hist.members.values() for r in rels}
    heads = [(co, _git(co, "rev-parse", "--verify", "-q", "HEAD") if (co / ".git").exists() else None)
             for co in audience.checkouts(store)]
    if all(head is None for _, head in heads):
        hist.counts["the store has no change history to read"] += 1
        return hist
    key = (str(store.resolve()), tuple((str(co), head) for co, head in heads), conf_text, seed_text,
           pages_text, tuple(sorted(wanted)))
    if key in _MEMO:
        return _MEMO[key]
    held: set[str] = set()
    for co, head in heads:               # a guide's history is its own store's: the lowest
        mine = {r for r in wanted if (co / r).is_file()} - held    # that holds it, not a layer's
        held |= mine
        if head is not None:
            _read(co, mine, seeds, conf, hist)
    hist.counts["guides in no commit yet"] += len(wanted - set(hist.records))
    hist.counts["seeded guides the store doesn't hold"] += len(seeds)
    hist.counts += Counter()
    _MEMO[key] = hist
    return hist


def _read(store: Path, wanted: set[str], seeds: dict[str, list[dict]], conf: dict, hist: History) -> None:
    """Add to `hist` the records of the guides in `wanted`, from the history of the checkout
    at `store`. A seed that is used is taken out of `seeds`."""
    series: dict[str, int] = {}          # path now -> series
    paths: dict[int, set[str]] = {}      # series -> every path it has had
    timeline: dict[int, list[tuple[str, str, str]]] = {}   # series -> (commit, date, path)
    for sha, date, changes in _walk(store):
        for status, path, old in changes:
            if status == "D":
                series.pop(path, None)
                continue
            sid = series.pop(old, None) if status == "R" else series.get(path)
            if sid is None:
                sid = len(paths)
            series[path] = sid
            paths.setdefault(sid, set()).add(path)
            timeline.setdefault(sid, []).append((sha, date, path))
    kept = {rel: sid for rel, sid in series.items() if rel in wanted}
    blobs = _blobs(store, [(sha, path) for sid in kept.values() for sha, _, path in timeline[sid]])
    for rel, sid in sorted(kept.items()):
        seed = next((seeds.pop(p) for p in sorted(paths[sid]) if p in seeds), None)
        versions = [(date, blobs[(sha, path)]) for sha, date, path in timeline[sid]
                    if (sha, path) in blobs]
        rec = _record(versions, seed, conf)
        if rec is not None:
            hist.records[rel] = rec
            hist.counts["guides with history carried forward from the seed"] += 1 if seed else 0


# ── what a page shows ──
def date_words(iso: str, wording: dict) -> str:
    """A date in the wording's words: `date` with {day}, {month} and {year}, the month from
    the wording's twelve `months`. Without them, the date as written."""
    months, pattern = wording.get("months"), wording.get("date")
    if not isinstance(months, list) or len(months) != 12 or not isinstance(pattern, str):
        return iso
    y, m, d = (int(x) for x in iso.split("-"))
    return pattern.replace("{day}", str(d)).replace("{month}", one_line(months[m - 1])) \
        .replace("{year}", str(y))


def time_html(iso: str, wording: dict) -> str:
    return f'<time datetime="{escape(iso)}">{escape(date_words(iso, wording))}</time>'


def _worded(wording: dict, key: str, **values: str) -> str:
    """A wording pattern, escaped, with its {names} replaced by HTML already made."""
    text = wording.get(key)
    if not isinstance(text, str) or not text.strip():
        raise _bad(CONF_REL, f"wording needs {key!r}")
    out = escape(one_line(text))
    for name, html in values.items():
        out = out.replace("{" + name + "}", html)
    return out


def stamp(rec: dict, wording: dict) -> str:
    """The line under an entry: its revision count and dates."""
    bits = [f'<span class="rev-count">{_worded(wording, "revision_count", count=str(rec["count"]))}</span>']
    if rec["last"] != rec["first"]:
        bits.append(f'<span class="rev-last">'
                    f'{_worded(wording, "revision_last", date=time_html(rec["last"], wording))}</span>')
    bits.append(f'<span class="rev-first">'
                f'{_worded(wording, "revision_first", date=time_html(rec["first"], wording))}</span>')
    return (f'<p class="revision" data-revisions="{rec["count"]}" data-first="{escape(rec["first"])}" '
            f'data-last="{escape(rec["last"])}">{" · ".join(bits)}</p>')


def mark_sections(html: str, rec: dict, wording: dict) -> tuple[str, int]:
    """`html` with the date each section last changed after its bold heading line, where
    the wording has `section_changed`. (the text, how many were marked)."""
    if not wording.get("section_changed"):
        return html, 0
    done = 0

    def mark(m: re.Match) -> str:
        nonlocal done
        when = rec["section_last"].get(one_line(unescape(m.group(2))))
        if when is None:
            return m.group(0)
        done += 1
        key = "section_unchanged" if when == rec["first"] and wording.get("section_unchanged") \
            else "section_changed"
        return (f'{m.group(0)} <span class="section-age" data-changed="{escape(when)}">'
                f'{_worded(wording, key, date=time_html(when, wording))}</span>')
    return _BOLD_LINE.sub(mark, html), done


def public_file(hist: History, anchors: dict[str, str]) -> dict:
    """The published record of the guides in `anchors` (guide -> anchor)."""
    entries = {}
    for rel, aid in anchors.items():
        rec = hist.public(rel)
        if rec is not None:
            entries[aid] = rec
    return {"labels": hist.label_words(), "entries": entries}
