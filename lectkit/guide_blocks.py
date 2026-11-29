"""Rendering a guide's data blocks (features/guide_pages.feature).

One registry, `RENDERERS`: each block renderer takes the block's entries and gives HTML.
A store's render/guides.yaml maps its own block kinds and field names to these. What the
database can supply is taken from the database when the page is rendered: the citation
line, the speaker, the unit's other spelling, its glosses. A copy of any of those that an
older tool staged into the guide file is never read.
"""
from __future__ import annotations

import re
import sqlite3
from collections import Counter
from html import escape
from pathlib import Path
from typing import Callable

from lectkit import guide_checks, guide_model, guide_words, words
from lectkit.site import RenderError, one_line

CONF_REL = "render/guides.yaml"
EMPTY = "<!--lectkit-empty-->"      # stands where a block showed nothing, until the page is tidied
_LINK = re.compile(r"\[\[([^\[\]|]+)(?:\|([^\[\]]*))?\]\]")
CITED_CSS = Path(__file__).resolve().parent / "assets" / "cited.css"
_MARKS = ((re.compile(r"`([^`]+)`"), r"<code>\1</code>"),
          (re.compile(r"\*\*(.+?)\*\*"), r"<strong>\1</strong>"),
          (re.compile(r"(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])"), r"<em>\1</em>"))


def need(mapping: object, key: str, where: str) -> str:
    """A value the store's configuration must give."""
    v = mapping.get(key) if isinstance(mapping, dict) else None
    if not isinstance(v, str) or not v:
        raise RenderError(f"{CONF_REL}: {where} needs {key!r}")
    return v


def fill(pattern: str, **values: object) -> str:
    for k, v in values.items():
        pattern = pattern.replace("{" + k + "}", str(v))
    return pattern


def marks(text: object, whole: bool = True) -> str:
    """Text escaped, with its code, strong and emphasis marks as elements. `whole` is
    false for a piece of a line, whose spaces at either end are kept."""
    out = escape(one_line(text) if whole else str(text), quote=False)
    for rx, to in _MARKS:
        out = rx.sub(to, out)
    return out


def cited_css() -> str:
    """The one rule set of the citation block (`Blocks.cited`), which every page that shows
    the block carries and no page adds to."""
    return CITED_CSS.read_text(encoding="utf-8")


def places(text: str, written: list[str]) -> list[list[int]]:
    """[start, end] of each of the words `written` as it stands in `text`, with no letter
    either side. A word the text doesn't hold as written has no place. What a page hands
    `Blocks.cited` as `hits`."""
    out: list[list[int]] = []
    for w in dict.fromkeys(x for x in written if x):
        at = text.find(w)
        while at >= 0:
            end = at + len(w)
            if not (at and text[at - 1].isalpha()) and not (end < len(text) and text[end].isalpha()):
                out.append([at, end])
            at = text.find(w, end)
    return sorted(out)


def on_page(block: str, names, tagger, rel: str) -> str:
    """A citation block as a page's data carries it for a script to insert: what the page
    itself would print, with the speakers' names behind the page's reveal (`names`,
    guide_extras.Names) and its words marked as printed words are (`tagger`, where the
    store marks them; `rel` is the page's file)."""
    block = names.wrap(block)
    return tagger.page(rel, block) if tagger is not None else block


def lect_label(rule: dict, statuses: object) -> str:
    """One label from per-lect statuses, by the store's rule (`lect_label` in the file)."""
    if not isinstance(statuses, dict):
        return ""
    order = [str(x) for x in rule.get("order") or []]
    codes = rule.get("codes") or {}
    got = {k: str(statuses.get(k) or "").strip().lower() for k in order}
    label = None
    for r in rule.get("rules") or []:
        alone = [k for k in order if got[k] == r.get("one")]
        if len(alone) == 1 and len(order) > 1 \
                and all(got[k] == r.get("rest") for k in order if k != alone[0]):
            label = fill(str(r.get("label", "")), code=codes.get(alone[0], alone[0]))
            break
    if label is None:
        words = rule.get("statuses") or {}
        parts = [fill(str(words[got[k]]), code=codes.get(k, k)) for k in order if got[k] in words]
        label = str(rule.get("join", ", ")).join(parts)
    return fill(str(rule.get("wrap", "{label}")), label=label) if label else ""


class Blocks:
    """What every block renderer needs: the record, the store's wording, and the counts and
    link resolver of the page being written."""

    def __init__(self, con: sqlite3.Connection, conf: dict, check: dict):
        self.conf = conf
        self.ways = check.get("cite_by") or []
        self.citing = check.get("citing") or {}
        self.lect_field = str(check.get("lect_field") or "")
        self.lects = {str(k).lower(): str(v) for k, v in (check.get("lects") or {}).items()}
        self.record = guide_checks.Record(con)
        self.speakers = dict(con.execute("SELECT id, name FROM speaker"))
        self.works = dict(con.execute("SELECT id, cite_as FROM work"))
        self.lect_names = dict(con.execute("SELECT id, name FROM lect"))
        self.lexemes = {r[0]: (r[1], r[2])
                        for r in con.execute("SELECT id, headword, gloss FROM lexeme")}
        self.derived: dict[str, list] = {}
        for r in con.execute("SELECT base_id, lexeme_id, status FROM lexeme_derivation"):
            self.derived.setdefault(r[0], []).append((r[1], r[2]))
        self.con = con
        self.model = guide_model.Model(con, conf, self.record)
        self.has_forms = self.model.has_forms
        self.words = guide_words.Words(con)
        self.counts: Counter = Counter()
        self.href: Callable[[str], str | None] = lambda target: None
        self.label: Callable[[str], str | None] = lambda target: None   # an unlabelled link's label
        self.lexemes_of_guide: list[str] = []    # the lexemes the guide being written is about
        self.spec_of_guide: object = None        # the examples its frontmatter names for a paradigm
        self.lect_of_guide: str | None = None    # the lect of the edition it is a chapter of
        self.tagging: dict | None = None         # the store's render/words.yaml, where it has one

    # ── wording ──
    def word(self, key: str) -> str:
        return escape(one_line(need(self.conf.get("wording"), key, "wording")))

    # ── text ──
    def link(self, target: str, label_html: str) -> str:
        href = self.href(target.strip())
        if href is None:
            self.counts["links unresolved"] += 1
            return label_html
        return f'<a href="{escape(href)}">{label_html}</a>'

    def inline(self, text: object) -> str:
        """A field's text: escaped, marks honoured, [[links]] resolved."""
        raw, out, at = one_line(text), [], 0
        for m in _LINK.finditer(raw):
            out.append(marks(raw[at:m.start()], False))
            out.append(self.link(m.group(1), marks(m.group(2) or self.label(m.group(1)) or m.group(1))))
            at = m.end()
        return "".join(out) + marks(raw[at:], False)

    # ── the one citation line ──
    def locator(self, raw: object) -> str:
        raw = one_line(raw)
        for rule in (self.conf.get("citation") or {}).get("locators") or []:
            m = re.fullmatch(str(rule.get("match", ".*")), raw)
            if m:
                return fill(need(rule, "show", "a citation locator"),
                            **{str(n): g or "" for n, g in enumerate([m.group(0), *m.groups()])})
        return raw

    def work_name(self, work: object) -> str:
        name = self.works.get(work)
        if not name:
            self.counts["works unnamed"] += 1
            name = need(self.conf.get("citation"), "unnamed_work", "citation")
        return name

    def place(self, row) -> str:
        c = self.conf.get("citation") or {}
        bare = c.get("bare") or {}
        if row["seconds"] is not None:      # the whole second the line starts in
            return fill(need(c, "timed", "citation"), source=row["source"],
                        seconds=int(float(row["locator"])))
        if row["rule"] in (bare.get("rules") or []):
            return fill(need(bare, "show", "citation: bare"),
                        locator=str(row["locator"]).strip(str(bare.get("strip") or " ")))
        return fill(need(c, "unit", "citation"), work=self.work_name(row["work"]),
                    locator=self.locator(row["locator"]))

    def citation_line(self, row, said: object = None) -> str:
        """Speaker, separator, place: every citation a reader sees. Escaped. The speaker is
        the database's; where the unit has none, `said`: the block's own words for who."""
        sep = str((self.conf.get("citation") or {}).get("separator", " · "))
        speaker = self.speakers.get(row["speaker_id"]) or one_line(said)
        return escape(sep.join(p for p in (speaker, self.place(row)) if p))

    def resolve(self, item: dict):
        """The one unit an entry cites, or None."""
        verdict, rows, _ = self.record.resolve(self.ways, item)
        return rows[0] if verdict == "ok" else None

    def cite(self, kind: str, item: dict):
        row = self.resolve(item)
        self.counts[f"blocks {'shown' if row is not None else 'unresolved'}: {kind}"] += 1
        return row

    def lang(self, item: dict, row=None) -> str:
        """The lang attribute of a line of a block: its unit's lect, else the lect the block
        names, else the edition's. Empty where the store gives that lect no tag."""
        lect = None if row is None or row["lect_withheld"] else row["project_lect"] or row["lect"]
        lect = lect or self.lects.get(one_line(item.get(self.lect_field)).lower()) or self.lect_of_guide
        tag = words.lang_of(self.tagging, lect)
        return f' lang="{escape(tag)}"' if tag else ""

    def lect_code(self, item: dict, row) -> str:
        """The label of a cited unit's lect, by the store's `lect_label` rule; empty where
        neither the unit nor the block gives one."""
        rule = self.conf.get("lect_label") or {}
        lect = None if row["lect_withheld"] else row["project_lect"] or row["lect"]
        code = (rule.get("codes") or {}).get(lect) or one_line(item.get(self.lect_field))
        return fill(str(rule.get("wrap", "{label}")), label=code) if code else ""

    # ── the one citation block ──
    def unit(self, row, entry: "Entry | None" = None) -> dict:
        """What every presentation of a recorded unit shows (features/guide_pages.feature
        @AC-guide_pages-51): `text`, the writer's where a block gives it, else the unit's as
        its citation row holds it (the project's reading where it made one), with any doubt
        mark or other notation exactly as written, never taken out or added; `other`, the
        unit as written where that is another spelling with as many words; `gloss`, the
        writer's, else the project's, else the recorder's translation; `cite`, the one
        citation line (HTML); `lect`, its lect's label; `lang`, the lang attribute of its text."""
        e = entry if entry is not None else Entry({}, {})
        text = one_line(e.get("text")) or one_line(row["text"])
        other = one_line(row["historical_text"])
        return {"text": text,
                "other": other if other and text and len(other.split()) == len(text.split()) else "",
                "gloss": one_line(e.get("gloss") or row["project_gloss"] or row["translation"]),
                "cite": self.citation_line(row, e.get("speaker")),
                "lect": self.lect_code(e.item, row),
                "lang": self.lang(e.item, row)}

    def cited(self, shown: dict, note: str = "", hits: object = ()) -> str:
        """The citation block of a unit, from what `unit` gave: its text with the other
        spelling, its gloss, its citation line with the lect's label, and the block's note,
        each a line of its own. Every presentation of a recorded unit shows this, and none
        lays the unit out its own way. `hits` is the one hook a presentation has into the
        block: [start, end] places in the text (`places` finds a word's), each marked as
        the cited word (`mark.c-hit`, styled once with the block). The text is not rebuilt."""
        return '<div class="cited">\n' + _lines(
            ("c-text", _text(shown, hits)), ("c-gloss", _gloss(self, shown)), ("c-cite", _cite(shown)),
            ("c-note", note)) + "</div>"

    # ── the checks every presentation of a recorded unit is held to ──
    def accepts(self, row, lect: object, attests: object = True) -> bool:
        """True where the citing-block checks accept a unit nobody wrote a citation for, as
        a unit of `lect`: none of `guide_checks.faults`, and a citation of its own place
        would resolve to it alone (`Record.recites`), which is asked wherever the store
        says how a block cites (`cite_by`)."""
        return not guide_checks.faults([row], str(lect) if lect else None, attests) \
            and (not self.ways or self.record.recites(self.ways, row))

    def accepts_block(self, kind: str, item: dict, row) -> bool:
        """True where the guide check finds no fault in a citing block of `kind` that
        resolved to this unit: the lect the block names, and attestation where the store
        asks it of the kind."""
        label = self.lects.get(one_line(item.get(self.lect_field)).lower())
        return not guide_checks.faults([row], label, (self.citing.get(kind) or {}).get("attests"))


class Entry:
    """One entry of a block, read through the store's field names."""

    def __init__(self, item: dict, fields: dict, kind: str = ""):
        self.item, self.fields, self.kind = item, fields, kind      # kind: its block's, where that matters

    def get(self, name: str) -> object:
        v = self.item.get(self.fields.get(name, name))
        return v if v not in (None, "") else None


def _unheld(b: Blocks) -> str:
    return f'<p class="c-unheld">{b.word("not_held")}</p>'


def _text(shown: dict, hits: object = ()) -> str:
    """A unit's text line, by its citation block's rule (`Blocks.unit`), with the places
    `hits` names marked."""
    raw, body, at = shown["text"], "", 0
    for a, z in hits or ():
        body += escape(raw[at:a]) + f'<mark class="c-hit">{escape(raw[a:z])}</mark>'
        at = z
    text = f'<code{shown["lang"]}>{body}{escape(raw[at:])}</code>' if raw else ""
    return text + f' <span class="c-hist">{escape(shown["other"])}</span>' if text and shown["other"] else text


def _gloss(b: Blocks, shown: dict) -> str:
    return f"<em>{b.inline(shown['gloss'])}</em>" if shown["gloss"] else ""


def _cite(shown: dict) -> str:
    return shown["cite"] + (f' <span class="c-lect">{escape(shown["lect"])}</span>' if shown["lect"] else "")


def _note(b: Blocks, e: Entry) -> str:
    return f"<small>{b.inline(e.get('note'))}</small>" if e.get("note") else ""


def _lines(*parts: tuple[str, str]) -> str:
    return "".join(f'<p class="{c}">{h}</p>\n' for c, h in parts if h)


def quote(b: Blocks, kind: str, items: list[dict], fields: dict) -> str:
    """A quoted line of the record, with its gloss and citation."""
    out = []
    for item in items:
        row = b.cite(kind, item)
        e = Entry(item, fields)
        out.append(_unheld(b) if row is None else b.cited(b.unit(row, e), _note(b, e)))
    return "\n".join(out)


def sentence(b: Blocks, kind: str, items: list[dict], fields: dict) -> str:
    """A recorded sentence set out slot by slot."""
    out = []
    for item in items:
        e, row = Entry(item, fields), b.cite(kind, item)
        slots = [Entry(s, fields) for s in e.get("slots") or [] if isinstance(s, dict)]
        if row is None:
            out.append(_unheld(b))
            continue
        shown = b.unit(row, e)
        if not slots:
            out.append(b.cited(shown, _note(b, e)))
            continue
        head, cells = [], []
        for s in slots:
            form = ""
            if s.get("link"):
                form = b.link(str(s.get("link")), f"<em>{marks(s.get('form') or s.get('link'))}</em>")
            elif s.get("form"):
                form = f"<em>{b.inline(s.get('form'))}</em>"
            head.append("<th>" + "<br>".join(
                p for p in (escape(one_line(s.get("role"))), form) if p) + "</th>")
            cells.append(f"<td>{escape(one_line(s.get('text')))}</td>")
        n = len(slots)
        rows = "".join(f'<tr class="{c}"><td colspan="{n}">{h}</td></tr>\n' for c, h in (
            ("c-gloss", _gloss(b, shown)), ("c-cite", _cite(shown)), ("c-note", _note(b, e))) if h)
        out.append(f'<table class="cited sentence">\n<thead><tr>{"".join(head)}</tr></thead>\n'
                   f'<tbody>\n<tr class="c-text"{b.lang(item, row)}>{"".join(cells)}</tr>\n{rows}</tbody>\n</table>')
    return "\n".join(out)


def wordlist(b: Blocks, kind: str, items: list[dict], fields: dict) -> str:
    """Forms recorded with no sentence around them, under their own heading."""
    rows = []
    for item in items:
        e, row = Entry(item, fields), b.cite(kind, item)
        if row is None:
            rows.append(_unheld(b))
            continue
        shown = b.unit(row, e)
        parts = (_text(shown), _gloss(b, shown), f'<span class="c-cite">{_cite(shown)}</span>', _note(b, e))
        rows.append('<div class="c-row">' + " ".join(p for p in parts if p) + "</div>")
    return (f'<div class="cited wordlist">\n<p class="c-heading">{b.word("wordlist_heading")}</p>\n'
            + "\n".join(rows) + "\n</div>")


def source_note(b: Blocks, kind: str, items: list[dict], fields: dict) -> str:
    """How the guide's analysis sits beside a published one: a header and the points."""
    out = []
    for item in items:
        e = Entry(item, fields)
        b.counts[f"blocks shown: {kind}"] += 1
        chapter = one_line(e.get("chapter")).removeprefix(str(fields.get("chapter_strip", "")))
        chapter = chapter.replace("_", " ").strip()
        head = ", ".join(p for p in (
            f"<strong>{escape(b.work_name(e.get('source')))}</strong>",
            escape(chapter[:1].upper() + chapter[1:])) if p)
        section = f" — {b.inline(e.get('section'))}" if e.get("section") else ""
        lists = ""
        for name, key in (("alignments", "alignments_heading"), ("differences", "differences_heading")):
            points = []
            for pt in e.get(name) or []:
                pe = Entry(pt if isinstance(pt, dict) else {}, fields)
                both = [f"<strong>{b.inline(pe.get('point'))}</strong>" if pe.get("point") else "",
                        b.inline(pe.get("explanation")) if pe.get("explanation") else ""]
                points.append("<li>" + " — ".join(p for p in both if p) + "</li>")
            points = [p for p in points if p != "<li></li>"]
            if points:
                lists += f'<p class="s-label"><em>{b.word(key)}</em></p>\n<ul>{"".join(points)}</ul>\n'
        out.append(f'<div class="source-note">\n<p class="s-head">{head}{section}</p>\n{lists}</div>')
    return "\n".join(out)


def _placing(b: Blocks, e: Entry, item: dict, w: dict) -> tuple[str, str]:
    """(what a constructed line rests on, each of its words with its placing), in the store's
    `wording.constructed`. Worked out from the database, never read from the block."""
    lect = b.lects.get(one_line(item.get(b.lect_field)).lower()) or b.lect_of_guide
    placed = b.words.line(e.get("text"), lect, e.get("licence"))
    bad = sum(1 for _, how in placed if how in ("unplaced", "elsewhere"))
    b.counts["constructed lines with a word unplaced or outside its lect" if bad
             else "constructed lines with every word placed"] += 1
    b.counts["constructed words unplaced or outside their lect"] += bad
    names = w.get("placings") if isinstance(w.get("placings"), dict) else {}
    each = "; ".join(
        (f"<mark>{escape(word)}</mark>" if how in ("unplaced", "elsewhere") else escape(word))
        + f" {escape(one_line(names.get(how) or how))}" for word, how in placed)
    summaries = w.get("summaries") if isinstance(w.get("summaries"), dict) else {}
    return escape(one_line(summaries.get(guide_words.worst([how for _, how in placed])))), each


def borrowed_note(b: Blocks, blocks: list[tuple[list[dict], dict]]) -> str:
    """One note for a guide whose constructed lines follow recorded lines of another lect:
    said once for the guide, however many lines borrow. `blocks` is each constructed
    block's (entries, field names). The store words it (`wording.constructed.borrowed`,
    with {lect} for the lines' own lect and {from} for the lects lent from); with no
    wording, with lines of more than one lect, or with nothing borrowed, there is none."""
    w = (b.conf.get("wording") or {}).get("constructed")
    w = w if isinstance(w, dict) else {}
    if not w.get("borrowed"):
        return ""
    own, lent = set(), set()
    for items, fields in blocks:
        for item in items:
            mine = b.lects.get(one_line(item.get(b.lect_field)).lower()) or b.lect_of_guide
            if mine:
                own.add(mine)
            verdict, found = guide_checks.frame_of(b.record, b.ways, item, fields)
            if verdict != "ok" or found["lect_withheld"]:
                continue
            theirs = found["project_lect"] or found["lect"]
            if mine and theirs and theirs != mine:
                lent.add(theirs)
    if not lent or len(own) != 1:
        return ""
    name = lambda lect: one_line(b.lect_names.get(lect) or lect)    # noqa: E731
    said = fill(str(w["borrowed"]), lect=name(own.pop()),
                **{"from": str(w.get("borrowed_join", ", ")).join(sorted(name(x) for x in lent))})
    b.counts["guides with a borrowed-frame note"] += 1
    return f'<p class="c-borrowed">{escape(said)}</p>\n'


def constructed(b: Blocks, kind: str, items: list[dict], fields: dict) -> str:
    """A line nobody was recorded saying: marked as such, with what the database makes of
    each of its words and the recorded line it follows."""
    out = []
    w = (b.conf.get("wording") or {}).get("constructed")
    w = w if isinstance(w, dict) else {}
    for item in items:
        e = Entry(item, fields)
        b.counts[f"blocks shown: {kind}"] += 1
        verdict, found = guide_checks.frame_of(b.record, b.ways, item, fields)
        shape = followed = ""
        if verdict == "ok":         # the recorded line it follows, shown as every recorded unit is
            speaker = fields.get("speaker", "speaker")
            shape = b.word("frame_label")
            followed = b.cited(b.unit(found, Entry({speaker: e.get("frame").get(speaker)}, fields))) + "\n"
        elif verdict != "none":
            b.counts["frames unresolved"] += 1
            shape = escape(one_line(w.get("frame_unresolved")))
        summary, each = _placing(b, e, item, w) if w else ("", "")
        text = f'<code{b.lang(item)}>{escape(one_line(e.get("text")))}</code> ' \
               f'<span class="c-mark">{summary or b.word("constructed_mark")}</span>'
        gloss = f"<em>{b.inline(e.get('gloss'))}</em>" if e.get("gloss") else ""
        how = f'<details class="c-how"><summary>{escape(one_line(w.get("how")))}</summary>' \
              f'<p>{each}</p></details>\n' if each and w.get("how") else ""
        out.append('<div class="made">\n' + _lines(
            ("c-text", text), ("c-gloss", gloss), ("c-frame", shape)) + followed
            + _lines(("c-note", _note(b, e))) + how + "</div>")
    return "\n".join(out)


def table(b: Blocks, kind: str, items: list[dict], fields: dict) -> str:
    """A table of lexemes by slots, each cell the form the cells stage built for the
    block's lect. With no forms in the database the cells are empty and counted."""
    out = []
    m = b.model
    for item in items:
        e = Entry(item, fields)
        b.counts[f"blocks shown: {kind}"] += 1
        slots = [str(s) for s in e.get("slots") or []]
        head = "".join(f"<th>{escape(m.slot_label(s))}</th>" for s in slots)
        body, used = [], {}
        lect = b.lects.get(one_line(item.get(b.lect_field)).lower()) or b.lect_of_guide
        for lex in e.get("lexemes") or []:
            hw, gloss = b.lexemes.get(str(lex), (str(lex), None))
            cells = ""
            for s in slots:
                cell = m.cell(str(lex), s, lect)
                form = cell["shown"] if cell is not None else None
                cls, sign = guide_model.mark(m, cell, used)
                b.counts["cells pending" if not b.has_forms else
                         "cells filled" if form else "cells with no form"] += 1
                if cls:
                    b.counts[f"cells {cls[3:].replace('-', ' ')}"] += 1
                attr = f' class="{cls}"' if cls else ""
                cells += f"<td{attr}><code>{escape(form)}</code>{sign}</td>" if form else \
                    f'<td class="{cls or ("none" if b.has_forms else "pending")}">{sign}</td>'
            body.append(f"<tr><th><code>{escape(one_line(hw))}</code>"
                        + (f" <em>{escape(one_line(gloss))}</em>" if gloss else "") + "</th>"
                        + cells + "</tr>")
        caption = f"<caption>{b.inline(e.get('caption'))}</caption>" if e.get("caption") else ""
        out.append(f'<table class="forms">{caption}\n<thead><tr><th></th>{head}</tr></thead>\n'
                   f'<tbody>{"".join(body)}</tbody></table>' + guide_model.legend(used))
    return "\n".join(out)


def placeholder(b: Blocks, kind: str, items: list[dict], fields: dict) -> str:
    """A block whose content a later stage will supply from the database. Nothing is shown."""
    b.counts[f"blocks placeholder: {kind}"] += 1
    return EMPTY


def derived(b: Blocks, kind: str, items: list[dict], fields: dict) -> str:
    """The lexemes the model builds on a lexeme: the block's, or failing that the guide's.
    `fields.statuses` lists the derivation statuses that show; without it, all do."""
    out = []
    for item in items:
        e = Entry(item, fields)
        bases = [str(e.get("lexeme"))] if e.get("lexeme") else b.lexemes_of_guide
        rows = [b.lexemes[lex] for base in bases for lex, status in b.derived.get(base, [])
                if lex in b.lexemes and status in (fields.get("statuses") or [status])]
        b.counts[f"blocks {'shown' if rows else 'empty'}: {kind}"] += 1
        if rows:
            out.append('<ul class="derived">' + "".join(
                f"<li><code>{escape(one_line(hw))}</code>"
                + (f" <em>{escape(one_line(gloss))}</em>" if gloss else "") + "</li>"
                for hw, gloss in rows) + "</ul>")
    return "\n".join(out) or EMPTY


def paradigm(b: Blocks, kind: str, items: list[dict], fields: dict) -> str:
    """The paradigm of the lexeme the guide is about, drawn from the cells and the join.
    Nothing the block holds is read: it marks where the paradigm goes."""
    made = guide_model.paradigm(b.model, b, b.lexemes_of_guide, b.spec_of_guide)
    b.counts[f"blocks {'shown' if made else 'empty'}: {kind}"] += 1
    return made or EMPTY


def frame(b: Blocks, kind: str, items: list[dict], fields: dict) -> str:
    """The constructions the guide's lexeme licenses, drawn from the model and the derived
    stage. Nothing the block holds is read: it marks where they go."""
    made = guide_model.frames(b.model, b, b.lexemes_of_guide)
    b.counts[f"blocks {'shown' if made else 'empty'}: {kind}"] += 1
    return made or EMPTY


RENDERERS: dict[str, Callable[[Blocks, str, list, dict], str]] = {
    "quote": quote, "sentence": sentence, "wordlist": wordlist, "source-note": source_note,
    "constructed": constructed, "table": table, "placeholder": placeholder,
    "derived": derived, "paradigm": paradigm, "frame": frame,
}
