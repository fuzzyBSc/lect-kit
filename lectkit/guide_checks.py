"""Checking a store's guides against its database (features/check_guides.feature).

A consumer (knowledge/spec_build.md, "Two kinds of script"): it reads guides through
`lectkit.guides` and the sealed database through `db.connect_ro`, and writes nothing.
The store says what to check in `.lectkit/guides.yaml`:

    citing      {block kind: {attests: true|false}}. The kinds of block that cite the
                record. `attests: true` says a block of that kind must rest on a document
                that attests.
    cite_by     the ways a block names what it cites, tried in order; the first whose
                fields the block all carries is used. Each is one of
                  {source: FIELD, time: FIELD}     a recording and a time in it
                  {source: FIELD, locator: FIELD}  a document and a unit of it
                  {anchor: FIELD}                  a unit's own anchor
    lect_field  the block field that holds a lect label
    lects       {label: lect}
    needs       rules, each: guides (a path pattern), except (path patterns left out),
                unless ({frontmatter field: value} that exempts a guide), kind,
                minimum_words, attests, segmented_counts (one word written with a segment
                marker inside it stands as a sentence, with a warning)
    links       guides (a path pattern), fields (frontmatter fields a link may name; a
                value written as a mapping is named by its form_field, "form" unless
                given), drop_after (phrases: a target is also read up to each),
                file_name (true: a guide's file name counts too),
                families (a model file of format suffix-families: a target that is a
                shape of one of its families, and that no guide has as a name, names the
                guide that has the family's canonical shape)
    constructed {block kind: {text, frame, frame_reason, licence: the block's fields,
                no_frame: the word a frame field holds to say the line follows none}}. The
                kinds of block that hold a line nobody was recorded saying. Every word of
                its text must be placed in the lect its lect_field declares
                (lectkit/guide_words.py), or be named with a reason in its licence field,
                and its frame must cite one unit, or say it has none and why.
    sections    {heading: pattern}, or a list of {guides: path pattern, heading: pattern}:
                a line the pattern matches opens the section of a guide that its first
                group names. Read where a higher tier's copy of a guide adds to it
                (lectkit/guide_layers.py); the checks don't use it.

A finding names a guide and a line. It never quotes a guide's or the record's text.
"""
from __future__ import annotations

import fnmatch
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from lectkit import db, guide_words, guides, renamed, yamlio
from lectkit.corpus_layers import unit_key

CONF_REL = ".lectkit/guides.yaml"
KEYS = {"citing", "cite_by", "lect_field", "lects", "needs", "links", "constructed", "sections"}
WAYS = ({"source", "time"}, {"source", "locator"}, {"anchor"})
_TIME = re.compile(r"(\d+)(\.\d+)?")
_SEGMENTED = re.compile(r"\w[^\w\s]+\w")

ROWS = """
SELECT c.source, c.locator, c.seconds, c.anchor, d.path, d.attests, u.lect, u.project_lect,
       u.lect_withheld,
       (SELECT count(*) FROM token t WHERE t.utterance_id = u.id AND t.status IS NULL) AS words,
       (SELECT group_concat(t.written, ' ') FROM token t
         WHERE t.utterance_id = u.id AND t.status IS NULL) AS written,
       c.text, c.historical_text, c.translation, c.project_gloss, u.speaker_id, d.work, d.rule,
       u.id AS utterance_id
  FROM citation c JOIN utterance u ON u.id = c.utterance_id
  JOIN document d ON d.id = u.document_id
"""


class CheckError(ValueError):
    pass


@dataclass(frozen=True)
class Finding:
    level: str          # ERROR | WARN
    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"[{self.level}] {self.path}:{self.line}: {self.message}"


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    guides: int = 0
    blocks: int = 0
    unheld: Counter = field(default_factory=Counter)    # source -> citations of it
    constructed: Counter = field(default_factory=Counter)   # what became of constructed blocks

    def count(self, level: str) -> int:
        return sum(1 for f in self.findings if f.level == level)


def load_config(store: Path) -> dict | None:
    """The store's guides configuration, checked, or None when it has none."""
    p = Path(store) / CONF_REL
    if not p.is_file():
        return None
    try:
        conf = yamlio.load_file(p)
    except yamlio.YamlError as e:
        raise CheckError(f"{CONF_REL}: {e}") from None
    if not isinstance(conf, dict):
        raise CheckError(f"{CONF_REL}: expected a mapping")
    renamed.check(conf, "guide-checks", CONF_REL, CheckError)
    for key in conf:
        if key not in KEYS:
            raise CheckError(f"{CONF_REL}: names something the check doesn't know ({key})")
    for way in conf.get("cite_by") or []:
        if not isinstance(way, dict) or set(way) not in WAYS:
            raise CheckError(f"{CONF_REL}: cite_by: a way is source and time, source and "
                             f"locator, or anchor")
    return conf


def _at(held: list, cited: object) -> list:
    """The rows of one source a cited time names. A whole second names the unit whose time
    truncates or rounds to it; a time with a fraction names the unit at exactly that time."""
    raw = str(cited).strip().rstrip("s").strip()
    m = _TIME.fullmatch(raw)
    timed = [r for r in held if r["seconds"] is not None] if m else []
    exact = [r for r in timed if m.group(2) and abs(float(r["locator"]) - float(raw)) < 5e-4]
    return exact or [r for r in timed if int(m.group(1)) in
                     (int(float(r["locator"])), int(float(r["locator"]) + 0.5))]


class Record:
    """The database's citable units, held for the length of one check or render."""

    def __init__(self, con):
        rows = con.execute(ROWS).fetchall()
        self.by_source: dict[str, list] = {}
        self.by_anchor: dict[str, list] = {}
        self.by_utterance = {r["utterance_id"]: r for r in rows}
        for r in rows:
            self.by_source.setdefault(str(r["source"]), []).append(r)
            self.by_anchor.setdefault(str(r["anchor"]), []).append(r)

    def resolve(self, ways: list[dict], item: dict) -> tuple[str, list, str | None]:
        """(verdict, rows, source) for a block entry: ok, ambiguous, no-source, no-unit or
        nothing (it carries none of the configured citation fields)."""
        way = next((w for w in ways if all(item.get(f) not in (None, "") for f in w.values())),
                   None)
        if way is None:
            return "nothing", [], None
        if "anchor" in way:
            source, rows = None, self.by_anchor.get(str(item[way["anchor"]]).strip(), [])
        else:
            source = str(item[way["source"]]).strip()
            held = self.by_source.get(source)
            if not held:
                return "no-source", [], source
            if "time" in way:
                rows = _at(held, item[way["time"]])
            else:
                key = unit_key(item[way["locator"]])
                rows = [r for r in held if key in (unit_key(r["locator"]), unit_key(r["anchor"]))]
        units = {(r["path"], r["anchor"]) for r in rows}
        return ("ok" if len(units) == 1 else "ambiguous" if units else "no-unit"), rows, source

    def recites(self, ways: list[dict], row) -> bool:
        """True where a citing block could cite this unit and resolve to it alone: some way
        of citing, filled from the unit's own place, names it and no other unit."""
        place = {"source": row["source"], "anchor": row["anchor"],
                 "time": row["locator"] if row["seconds"] is not None else None,
                 "locator": row["locator"]}
        for way in ways:
            item = {field: place[part] for part, field in way.items()}
            if all(v not in (None, "") for v in item.values()):
                verdict, rows, _ = self.resolve([way], item)
                if verdict == "ok" and rows[0]["utterance_id"] == row["utterance_id"]:
                    return True
        return False


def faults(rows: list, lect: str | None, attests: object) -> list[str]:
    """What the citing-block checks find wrong with the units a citation resolved to:
    `withheld` (a lect is asked for and the project gives the unit none), `lect` (the unit
    is another lect's) and `attests` (attestation is asked for and a document doesn't
    attest). Every presentation of a recorded unit is held to these
    (features/guide_pages.feature @AC-guide_pages-51)."""
    out = []
    of = rows[0]["project_lect"] or rows[0]["lect"]
    if lect and rows[0]["lect_withheld"]:
        out.append("withheld")
    elif lect and of and lect != of:
        out.append("lect")
    if attests and not all(r["attests"] for r in rows):
        out.append("attests")
    return out


def _sentence(rows: list, need: dict) -> str | None:
    """How well cited rows meet a need: "yes", "one-word" (stands, with a warning) or None."""
    if not rows or (need.get("attests") and not all(r["attests"] for r in rows)):
        return None
    words = sum(r["words"] for r in rows)
    if words >= int(need.get("minimum_words") or 1):
        return "yes"
    one = words == 1 and _SEGMENTED.search(" ".join(r["written"] or "" for r in rows))
    return "one-word" if one and need.get("segmented_counts") else None


def exempt(need: dict, rel: str, fm: dict) -> bool:
    if any(fnmatch.fnmatchcase(rel, p) for p in need.get("except") or []):
        return True
    return any(str(fm.get(k, "")).strip().lower() in
               [str(v).lower() for v in (vs if isinstance(vs, list) else [vs])]
               for k, vs in (need.get("unless") or {}).items())


def link_names(rel: str, fm: dict, links: dict) -> set[str]:
    """The names a [[link]] may use for the guide at `rel`, under the store's `links` rule.
    A listed value written as a mapping is a name by its form. `aliases` gives a guide
    further names by its file name: each `{match, names}` is a pattern the file's stem must
    match in full and the names it then has, "{1}" standing for the pattern's first group."""
    names: set[str] = set()
    form = str(links.get("form_field") or "form")
    if fnmatch.fnmatchcase(rel, str(links.get("guides", "*"))):
        for f in links.get("fields") or []:
            v = fm.get(f)
            for x in v if isinstance(v, list) else [v]:
                x = x.get(form) if isinstance(x, dict) else x
                names |= {str(x).strip()} if x is not None else set()
        names |= {Path(rel).stem} if links.get("file_name") else set()
        for alias in links.get("aliases") or []:
            m = re.fullmatch(str(alias.get("match")), Path(rel).stem) if isinstance(alias, dict) else None
            for name in alias.get("names") or [] if m else []:
                for n, group in enumerate(m.groups(), 1):
                    name = str(name).replace("{%d}" % n, group or "")
                names.add(str(name).strip())
    return names


def frame_of(record: Record, ways: list[dict], item: dict, fields: dict) -> tuple[str, object]:
    """What a constructed block's frame comes to: ("ok", the unit's row), ("none", the
    reason it gives for following no unit), ("unreasoned", None) where it says it follows
    none and not why, ("missing", None) or ("unresolved", None)."""
    frame = item.get(str(fields.get("frame") or "frame"))
    if isinstance(frame, dict):
        verdict, rows, _ = record.resolve(ways, frame)
        return ("ok", rows[0]) if verdict == "ok" else ("unresolved", None)
    if frame in (None, ""):
        return "missing", None
    if str(frame).strip().lower() != str(fields.get("no_frame") or "none").lower():
        return "unresolved", None
    reason = str(item.get(str(fields.get("frame_reason") or "frame_reason")) or "").strip()
    return ("none", reason) if reason else ("unreasoned", None)


def _constructed(rep: Report, err, record: Record, words: guide_words.Words, conf: dict,
                 g: guides.Guide) -> None:
    """Hold each constructed block to the database: its words placed, its frame resolved."""
    kinds = conf.get("constructed") or {}
    lects = {str(k).lower(): str(v) for k, v in (conf.get("lects") or {}).items()}
    for b in g.of_kind(*kinds):
        fields = kinds[b.kind] if isinstance(kinds[b.kind], dict) else {}
        for item in b.items:
            rep.constructed["blocks"] += 1
            if not isinstance(item, dict):
                err(b.line, f"the {b.kind} block holds an entry that isn't a mapping")
                continue
            text = item.get(str(fields.get("text") or "text"))
            lect = lects.get(str(item.get(conf.get("lect_field") or "", "")).strip().lower())
            if text in (None, "") or lect is None:
                err(b.line, f"the {b.kind} block needs a text and a lect label the "
                            f"configuration knows")
                continue
            placed = words.line(text, lect, item.get(str(fields.get("licence") or "licence")))
            for n, (_, how) in enumerate(placed, 1):
                if how == "unplaced":
                    err(b.line, f"word {n} of the {b.kind} block is placed by nothing: no unit "
                                f"records it, no cell builds it and it is no headword")
                elif how == "elsewhere":
                    err(b.line, f"word {n} of the {b.kind} block is recorded or built only "
                                f"outside {lect}, the block's lect")
            bad = {how for _, how in placed} & {"unplaced", "elsewhere"}
            rep.constructed["with a word unplaced or outside its lect" if bad
                            else "with every word placed"] += 1
            frame, _ = frame_of(record, conf.get("cite_by") or [], item, fields)
            if frame not in ("ok", "none"):
                rep.constructed["with a frame unresolved"] += 1
                err(b.line, f"the {b.kind} block " + {
                    "missing": "names no frame, and doesn't say it has none",
                    "unreasoned": "says it follows no frame and gives no reason",
                    "unresolved": "names a frame that doesn't resolve to one unit",
                }[frame])


def _families(con, file: object) -> dict[str, str]:
    """{shape: its family's canonical shape} from the model file the links rule names. A
    shape two families list goes to the first. A database built without the model stage
    has no families."""
    if not file or not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'suffix_family'").fetchone():
        return {}
    out: dict[str, str] = {}
    for r in con.execute("SELECT variant, canonical FROM suffix_family WHERE file = ? ORDER BY ord, vord",
                         (str(file),)):
        out.setdefault(r["variant"], r["canonical"])
    return out


class LinkNames:
    """The names links may use, and how a link's target is read to one of them. The guide
    check and the page renderer share it, so a link the check passes is a link a page has."""

    def __init__(self, links: dict, con=None):
        self.links = links
        self.families = _families(con, links.get("families")) if con is not None else {}
        self.owner: dict[str, str] = {}       # name -> the first guide that has it
        self.owners: dict[str, list[str]] = {}    # name -> every guide that has it: those it
        self.heads: dict[str, int] = {}           # is the file name or first field of come first
        self.about: dict[str, str] = {}       # guide -> what a description is held against
        self.folded: dict[str, str] = {}      # the name in one case -> the name

    def add(self, rel: str, fm: dict) -> None:
        first = dict(self.links, fields=(self.links.get("fields") or [])[:1], aliases=None)
        own = link_names(rel, fm, first)          # its file name and what its first field says
        for name in sorted(link_names(rel, fm, self.links)):
            at = self.heads.get(name, 0) if name in own else len(self.owners.get(name, []))
            self.owners.setdefault(name, []).insert(at, rel)
            self.heads[name] = self.heads.get(name, 0) + (name in own)
            self.owner[name] = self.owners[name][0]
            self.folded.setdefault(name.casefold(), name)
        said = [Path(rel).stem] + [str(fm.get(f)) for f in self.links.get("describe") or [] if fm.get(f)]
        self.about[rel] = " ".join(said).casefold()

    def guide(self, target: str) -> str | None:
        """The guide a target names. A guide whose file name or first name field is the
        name comes before one that only lists it. Where several guides have the name and the target
        closes with a bracketed description, the guide whose file name and `describe`
        fields hold the description, or most of its words; otherwise the first."""
        name = self.find(target)
        if name is None:
            return None
        owners = self.owners[name]
        head = re.sub(r"`([^`]+)`", r"\1", target).strip()
        if len(owners) == 1 or "(" not in head or not self.links.get("describe"):
            return owners[0]
        said = head.rsplit("(", 1)[1].rstrip(") ").casefold()
        words = [w for w in re.findall(r"[\w.-]+", said) if len(w) > 1]

        def score(rel: str) -> int:
            about = self.about[rel]
            return 4 * bool(said and said in about) + sum(1 for w in words if w in about)
        return max(owners, key=score)             # the first of those that score alike

    def find(self, target: str) -> str | None:
        """The name a target comes to: as written, or without its code marks, a bracketed
        description after it, the other names it is joined to by " / ", a phrase the store
        lists to drop, or a closing stop; failing those, the canonical shape of the suffix
        family one of them is a shape of; and failing all those, in any case."""
        head = re.sub(r"`([^`]+)`", r"\1", target).strip()
        tries = [target.strip(), head]
        if "(" in head:
            head = head.rsplit("(", 1)[0].strip()
            tries.append(head)
        tries += [part.strip() for part in head.split(" / ")]
        for phrase in self.links.get("drop_after") or []:
            head = head.split(str(phrase), 1)[0].strip()
        tries.append(head)
        tries += [t.rstrip(".;,:") for t in tries]
        for t in tries:
            if t in self.owner:
                return t
        for t in tries:
            if self.families.get(t) in self.owner:
                return self.families[t]
        return next((self.folded[t.casefold()] for t in tries if t.casefold() in self.folded), None)


def check(store: Path) -> Report:
    """Check every guide in `store` against its database."""
    store = Path(store)
    conf = load_config(store)
    rep = Report()
    read = [(rel, guides.read(f, rel)) for _, f, rel in guides.find([("", store)])]
    rep.guides = len(read)
    for rel, g in read:
        rep.findings += [Finding("ERROR", rel, line, text) for line, text in g.problems]
    if conf is None:
        return rep
    try:
        con = db.connect_ro(store)
    except db.DbError as e:
        raise CheckError(str(e)) from None
    try:
        record = Record(con)
        words = guide_words.Words(con) if conf.get("constructed") else None
        _check(rep, conf, read, record, words, con)
    finally:
        con.close()
    rep.unheld = +rep.unheld
    return rep


def _check(rep: Report, conf: dict, read: list, record: Record, words, con=None) -> None:
    citing = conf.get("citing") or {}
    ways = conf.get("cite_by") or []
    lects = {str(k).lower(): str(v) for k, v in (conf.get("lects") or {}).items()}
    links = conf.get("links") or {}
    names = LinkNames(links, con)
    for rel, g in read:
        names.add(rel, g.frontmatter)
    for rel, g in read:
        def err(line: int, text: str, level: str = "ERROR") -> None:
            rep.findings.append(Finding(level, rel, line, text))
        cited: dict[str, list] = {}           # kind -> the rows each of its entries resolved to
        for b in g.of_kind(*citing):
            for item in b.items:
                rep.blocks += 1
                if not isinstance(item, dict):
                    err(b.line, f"the {b.kind} block holds an entry that isn't a mapping")
                    continue
                verdict, rows, source = record.resolve(ways, item)
                if verdict != "ok":
                    rep.unheld[source] += verdict == "no-source"
                    err(b.line, f"the {b.kind} block " + {
                        "nothing": "names nothing it cites",
                        "no-source": "cites a source the database holds no unit of",
                        "no-unit": "cites a unit the database doesn't hold",
                        "ambiguous": f"cites a place that fits {len({(r['path'], r['anchor']) for r in rows})} units",
                    }[verdict])
                    continue
                cited.setdefault(b.kind, []).append(rows)
                label = lects.get(str(item.get(conf.get("lect_field") or "", "")).strip().lower())
                lect = rows[0]["project_lect"] or rows[0]["lect"]
                for fault in faults(rows, label, (citing[b.kind] or {}).get("attests")):
                    err(b.line, f"the {b.kind} block " + {
                        "withheld": f"is labelled {label}, and the project gives the cited unit no lect",
                        "lect": f"is labelled {label}, and the cited unit is {lect}",
                        "attests": "must rest on attestation, and the document it cites doesn't attest",
                    }[fault])
        for need in conf.get("needs") or []:
            if not fnmatch.fnmatchcase(rel, str(need.get("guides", "*"))) \
                    or exempt(need, rel, g.frontmatter):
                continue
            met = {_sentence(rows, need) for rows in cited.get(str(need.get("kind")), [])}
            if "yes" in met:
                continue
            if "one-word" in met:
                err(1, f"its only recorded sentence in a {need.get('kind')} block is a single "
                       f"word", "WARN")
            else:
                err(1, f"needs a {need.get('kind')} block that cites a recorded sentence of at "
                       f"least {int(need.get('minimum_words') or 1)} word(s)")
        if fnmatch.fnmatchcase(rel, str(links.get("guides", "*"))) and links:
            for ln in g.links:
                if names.find(ln.target) is None:
                    err(ln.line, "links to a name no guide has")
        if words is not None:
            _constructed(rep, err, record, words, conf, g)
