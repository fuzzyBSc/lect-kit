"""The traced lexicon page (features/page_traced_lexicon.feature).

The lexemes the record bears out: each with its gloss, the kind of evidence it rests on,
the places it can be found, the speakers it was recorded from, and whether the work the
register was seeded from has it. The rows are the derived stage's lexeme_source; the
places are the units of attesting documents that hold a token resolved to the lexeme. A
row no such unit bears out, or that names a speaker none of its units has, is withheld
and counted. The list is drawn by the page's script (lectkit/assets/traced_lexicon.js)
from one data block, so the page stays small however long the list is.

The wording file gives:

    labels        the words the script shows. Needed: gloss, traces, where, filter, count
                  ({n}), more ({n}). Optional: senses, people, people_one and people_many
                  ({names}), more_places ({n}), trace_counts ({documents}, {tokens}),
                  only_unseeded ({n}), seed, all
    kinds         {kind: {label, rules: [patterns of document rule names]}}
    mixed         the label for a lexeme recorded in documents of several kinds
    per_source    the most places shown for one source (3 unless given)
    page_size     the most rows drawn at once (40 unless given)
    intro         paragraphs over the list, filled with {lexemes}, {seeded}, {unseeded},
                  {withheld}
    seed          {work, present, absent, url, link}: the work the register was seeded
                  from. `url` is filled with {ref}, {initial} and {headword}
    works_heading, works_note, work_fields: [{key, label}]
                  the list of works cited, and the fields of a work's file it shows
    noscript      a note for a reader without scripts

A place is written by the guide pages' citation wording (render/guides.yaml), and
speakers' names sit behind the same reveal.
"""
from __future__ import annotations

import fnmatch
import json
import re
from html import escape
from pathlib import Path

from lectkit import guide_extras, guide_pages
from lectkit.pages.paradigm_pages import Lines
from lectkit.site import Page, PageContext, RenderError, one_line

ASSETS = Path(__file__).resolve().parent.parent / "assets"
NEEDED = ("gloss", "traces", "where", "filter", "count", "more")
_HOLE = re.compile(r"\{(\w+)\}")

PLACES = """
SELECT r.lexeme_id, t.written, u.id AS unit, u.speaker_id, c.source, c.locator, c.seconds,
       d.work, d.rule
  FROM token_resolution r JOIN token t ON t.id = r.token_id
  JOIN utterance u ON u.id = t.utterance_id JOIN document d ON d.id = u.document_id
  JOIN citation c ON c.utterance_id = u.id
 WHERE d.attests = 1 ORDER BY u.id, t.ord
"""


def _map(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _fill(pattern: object, **values: object) -> str:
    return _HOLE.sub(lambda m: str(values.get(m.group(1), m.group(0))), one_line(pattern))


def _need(ctx: PageContext, where: object, key: str, name: str) -> str:
    v = _map(where).get(key)
    if not isinstance(v, str) or not v.strip():
        raise RenderError(f"page {ctx.page}: its wording needs {name!r}")
    return one_line(v)


def _dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _number(ctx: PageContext, key: str, default: int) -> int:
    v = ctx.wording.get(key)
    return v if isinstance(v, int) and v > 0 else default


class Kinds:
    """The kind of evidence a document rule is, by the wording's patterns."""

    def __init__(self, ctx: PageContext):
        self.ctx = ctx
        self.labels: list[str] = []
        self.rules: list[tuple[str, int]] = []
        kinds = _map(ctx.wording.get("kinds"))
        if not kinds:
            raise RenderError(f"page {ctx.page}: its wording needs 'kinds'")
        for kind, how in kinds.items():
            self.labels.append(_need(ctx, how, "label", f"kinds: {kind}: label"))
            self.rules += [(str(p), len(self.labels) - 1) for p in _map(how).get("rules") or []]
        self.unnamed: dict[str, int] = {}
        self.mixed: int | None = None

    def of(self, rules: set[str]) -> int:
        found = set()
        for rule in rules:
            at = next((n for p, n in self.rules if fnmatch.fnmatchcase(rule, p)), None)
            if at is None:
                if rule not in self.unnamed:
                    self.labels.append(rule)
                    self.unnamed[rule] = len(self.labels) - 1
                    self.ctx.counts["document rules of no kind"] += 1
                at = self.unnamed[rule]
            found.add(at)
        if len(found) == 1:
            return found.pop()
        if self.mixed is None:
            self.labels.append(_need(self.ctx, self.ctx.wording, "mixed", "mixed"))
            self.mixed = len(self.labels) - 1
        return self.mixed


def _works(ctx: PageContext, cited: set[str]) -> str:
    """The works the listed places cite, each with what its file says of it."""
    rows = [r for r in ctx.con.execute("SELECT id, title, author, year, cite_as, data FROM work")
            if r["id"] in cited]
    if not rows:
        return ""
    rows.sort(key=lambda r: (one_line(r["cite_as"] or r["id"]).casefold(), r["id"]))
    fields = [f for f in ctx.wording.get("work_fields") or [] if isinstance(f, dict) and f.get("key")]
    items = []
    for r in rows:
        data = _map(json.loads(r["data"] or "{}"))
        parts = [one_line(r["title"]), ", ".join(p for p in (one_line(r["author"]), one_line(r["year"])) if p)]
        parts += [f'{one_line(f.get("label"))} {one_line(data[f["key"]])}'.strip()
                  for f in fields if one_line(data.get(f["key"]))]
        items.append(f'<li><b>{escape(one_line(r["cite_as"] or r["id"]))}</b>: '
                     f'{escape(". ".join(p for p in parts if p))}</li>')
    note = ctx.opt("works_note")
    return (f'<section class="lkt-works"><h2>{ctx.text("works_heading")}</h2>\n'
            + (f'<p class="note">{note}</p>\n' if note else "")
            + f'<ul>{"".join(items)}</ul></section>\n')


def render(ctx: PageContext) -> str:
    con, wording = ctx.con, ctx.wording
    labels = _map(wording.get("labels"))
    for key in NEEDED:
        _need(ctx, labels, key, f"labels: {key}")
    W = {str(k): one_line(v) for k, v in labels.items() if one_line(v)}
    kinds = Kinds(ctx)
    per_source = _number(ctx, "per_source", 3)
    seed = _map(wording.get("seed"))
    seed_work = one_line(seed.get("work"))

    conf = guide_pages.load_config(ctx.store) or {}
    lines = Lines(con, conf)
    names = guide_extras.Names(con, conf.get("speakers"))

    # the units that bear each lexeme out, in the corpus's order
    units: dict[str, dict[int, list]] = {}          # lexeme -> unit -> [row, written forms]
    for r in con.execute(PLACES):
        unit = units.setdefault(r["lexeme_id"], {}).setdefault(r["unit"], [r, []])
        if one_line(r["written"]) not in unit[1]:
            unit[1].append(one_line(r["written"]))

    pos: dict[str, list[str]] = {}
    for r in con.execute("SELECT lexeme_id, pos FROM lexeme_pos ORDER BY lexeme_id, ord"):
        pos.setdefault(r[0], []).append(one_line(r[1]))
    senses: dict[str, list[str]] = {}
    for r in con.execute("SELECT lexeme_id, sense FROM lexeme_sense ORDER BY lexeme_id, ord"):
        senses.setdefault(r[0], []).append(one_line(r[1]))
    refs = {r[0]: one_line(r[1]) or True for r in con.execute(
        "SELECT lexeme_id, ref FROM lexeme_work WHERE work = ?", (seed_work,))} if seed_work else {}
    people = {r["id"]: (one_line(r["name"]), r["role"]) for r in con.execute(
        "SELECT id, name, role FROM speaker")}

    speaker_at: dict[str, int] = {}
    speakers: list[str] = []
    cited: set[str] = set()
    rows = []
    for r in con.execute(
            "SELECT s.lexeme_id AS id, s.documents, s.tokens, s.speakers, x.headword, x.gloss"
            "  FROM lexeme_source s JOIN lexeme x ON x.id = s.lexeme_id").fetchall():
        mine = units.get(r["id"])
        if not mine:
            ctx.counts["lexemes withheld: no place"] += 1
            continue
        named = [str(s) for s in json.loads(r["speakers"] or "[]")]
        if set(named) - {u[0]["speaker_id"] for u in mine.values()}:
            ctx.counts["lexemes withheld: speaker"] += 1
            continue
        by_source: dict[str, list] = {}
        for row, forms in mine.values():
            by_source.setdefault(str(row["source"]), []).append([lines.place(row), forms])
            if row["work"]:
                cited.add(row["work"])
        where = [[places[:per_source], len(places) - per_source] if len(places) > per_source
                 else [places] for places in by_source.values()]
        who = []
        for s in named:
            if people.get(s, ("", ""))[1] == "speaker":
                if s not in speaker_at:
                    speaker_at[s] = len(speakers)
                    speakers.append(names.wrap(escape(people[s][0])))
                who.append(speaker_at[s])
        gloss = one_line(r["gloss"])
        own = senses.get(r["id"], [])
        if [s.casefold() for s in own] == [gloss.casefold()]:
            own = []
        ref = refs.get(r["id"], 0)
        if seed_work:
            ctx.counts["lexemes in the seed" if ref else "lexemes not in the seed"] += 1
        rows.append([r["id"], one_line(r["headword"]), ", ".join(pos.get(r["id"], [])), gloss, own,
                     kinds.of({u[0]["rule"] or "" for u in mine.values()}), where, who,
                     1 if ref is True else ref, r["documents"], r["tokens"]])
    rows.sort(key=lambda x: (x[1].casefold(), x[0]))
    ctx.counts["lexemes"] = len(rows)
    ctx.counts["works unnamed"] += lines.counts["works unnamed"]

    data = {"w": W, "kinds": kinds.labels, "speakers": speakers,
            "page": _number(ctx, "page_size", 40), "lex": rows}
    if seed_work:
        data["seed"] = {k: one_line(seed.get(k)) for k in ("present", "absent", "url", "link")
                        if one_line(seed.get(k))}
    values = {"lexemes": len(rows), "seeded": ctx.counts["lexemes in the seed"],
              "unseeded": ctx.counts["lexemes not in the seed"],
              "withheld": ctx.counts["lexemes withheld: no place"] + ctx.counts["lexemes withheld: speaker"]}
    intro = wording.get("intro")
    intro = intro if isinstance(intro, list) else [intro] if intro else []
    find = escape(W["filter"])
    body = (
        "".join(f'<p class="lede">{escape(_fill(p, **values))}</p>\n' for p in intro if one_line(p))
        + names.switch()
        + f'\n<div class="lkt">\n<input id="lkt-q" type="search" autocomplete="off" placeholder="{find}"'
          f' aria-label="{find}">\n<div id="lkt-filters"></div>\n<nav id="lkt-az" class="toc"></nav>\n'
          f'<p id="lkt-count" class="mute"></p>\n<div id="lkt-list" aria-live="polite"></div>\n'
          f'<button type="button" id="lkt-more" hidden></button>\n</div>\n'
        + _works(ctx, cited)
        + (f'<noscript><p>{ctx.opt("noscript")}</p></noscript>\n' if ctx.opt("noscript") else "")
        + f'<script type="application/json" id="lkt-data">{_dump(data).replace("<", chr(92) + "u003c")}</script>\n'
        + f'<script>{(ASSETS / "traced_lexicon.js").read_text(encoding="utf-8")}</script>\n')
    ctx.counts += type(ctx.counts)()            # drop the counts that stayed at nothing
    return ctx.shell(body, (ASSETS / "traced_lexicon.css").read_text(encoding="utf-8"))


PAGE = Page("traced-lexicon", render)
