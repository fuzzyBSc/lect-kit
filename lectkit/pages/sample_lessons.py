"""The sample lessons page (features/page_sample_lessons.feature).

Short lessons made of recorded sentences. A file of the store (the wording's `specification`)
chooses them:

    lessons:
      - id, title, subtitle, intro
        sentences: [{entry: a guide's file name, seq: the place of a block in it, from 1}]
      - id, title, subtitle, intro
        paradigm: {slot, label, words: [lexeme ids]}

A sentence is the block the file names, read with lectkit/guides.py and resolved to its
unit by the guide check's resolver (guide_checks.Record). It is shown by the guide pages'
citation block (guide_blocks.Blocks.cited): the page's data carries the block as the
guide's own page prints it for that entry, and the script inserts it as it is. A block the
guide check would fault (its lect, attestation where the store asks it of the kind) is
left out and counted. Its words' glosses are the register's. Every drill is made from the
lesson's own sentences, and what a drill asks (the line, its words as tiles) is the
drill's own. A paradigm lesson's recorded cell carries the citation block of the first of
its units the citing-block checks accept; with none it is shown as the join's
`unexamined`. With no lessons file the page is not written.

The wording file gives:

    specification  the lessons file, from the store's root
    entries   the folder its guides are in
    kind      the kind of block a sentence is
    fields    the block's field names: text, gloss, speaker, slots, word, lexeme
              (each defaults to its own name; `word` to text)
    lects     the lects a paradigm lesson shows, in order
    statuses  {status: the word shown for it}
    labels    the words the script shows. Needed: check, continue, right, wrong ({answer}),
              meaning_prompt, word_prompt, build_prompt ({gloss}), form_prompt
              ({headword}, {gloss}, {label}), finished, back. Optional: close, done,
              table_heading, table_note, no_cell
    intro, notes   paragraphs over and under the list of lessons
    noscript  a note for a reader without scripts
"""
from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path

from lectkit import guides, yamlio
from lectkit.guide_blocks import Entry, cited_css
from lectkit.pages.paradigm_pages import DRAWN, RECORDED, UNCREDITED, UNCREDITED_COUNT, Cited
from lectkit.site import Page, PageContext, RenderError, one_line

ASSETS = Path(__file__).resolve().parent.parent / "assets"
NEEDED = ("check", "continue", "right", "wrong", "meaning_prompt", "word_prompt", "build_prompt",
          "form_prompt", "finished", "back")
FIELDS = {"text": "text", "gloss": "gloss", "speaker": "speaker", "slots": "slots", "word": "text",
          "lexeme": "lexeme"}
_EDGE = re.compile(r"^[^\w]+|[^\w]+$")


def _map(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value: object) -> list:
    return value if isinstance(value, list) else []


def _need(ctx: PageContext, where: object, key: str, name: str) -> str:
    v = _map(where).get(key)
    if not isinstance(v, str) or not v.strip():
        raise RenderError(f"page {ctx.page}: its wording needs {name!r}")
    return one_line(v)


def bare(token: str) -> str:
    """A word with the punctuation around it taken off."""
    return _EDGE.sub("", token)


def rotate(items: list, k: int) -> list:
    k %= max(len(items), 1)
    return items[k:] + items[:k]


def exercises_for(sentences: list[dict]) -> list[dict]:
    """The drills of a lesson, from its own sentences and in a fixed order."""
    out: list[dict] = [{"type": "read", "s": i} for i in range(len(sentences))]
    glosses = [s["gloss"] for s in sentences]
    pool = [w for s in sentences for w in s["words"] if w[1]]
    for i, s in enumerate(sentences):
        others = [g for j, g in enumerate(glosses) if j != i][:3]
        opts = rotate([s["gloss"], *others], i)
        out.append({"type": "meaning", "s": i, "options": opts, "answer": opts.index(s["gloss"])})
        own = [w for w in s["words"] if w[1]]
        if own:
            target = own[i % len(own)]
            wrong = list(dict.fromkeys(w[1] for w in pool if w[1] != target[1]))
            if len(wrong) >= 2:
                opts = rotate([target[1], *wrong[:3]], i + 1)
                out.append({"type": "word", "s": i, "word": target[0], "options": opts,
                            "answer": opts.index(target[1])})
        if len(s["tokens"]) >= 2:
            mine = {t.lower() for t in s["tokens"]}
            extra = next((t for j, o in enumerate(sentences) if j != i for t in o["tokens"]
                          if t.lower() not in mine), None)
            tiles = rotate([*s["tokens"], *([extra] if extra else [])][::-1], i + 1)
            if [t.lower() for t in tiles[:len(s["tokens"])]] == [t.lower() for t in s["tokens"]]:
                tiles = tiles[::-1]
            out.append({"type": "build", "s": i, "tiles": tiles, "answer": s["tokens"]})
    return out


def paradigm_exercises(rows: list[dict]) -> list[dict]:
    endings = sorted({r["ending"] for r in rows if r["ending"]})
    out: list[dict] = [{"type": "table"}]
    for i, r in enumerate(rows):
        if r["ending"] and len(endings) >= 2:
            opts = rotate([r["stem"] + e for e in endings], i)
            out.append({"type": "form", "row": i, "options": opts,
                        "answer": opts.index(r["stem"] + r["ending"])})
    return out


class Source:
    """What the lessons draw on: the guides, the record and the register."""

    def __init__(self, ctx: PageContext):
        self.ctx = ctx
        w = ctx.wording
        self.entries = _need(ctx, w, "entries", "entries").strip("/")
        self.kind = _need(ctx, w, "kind", "kind")
        self.fields = {**FIELDS, **{str(k): str(v) for k, v in _map(w.get("fields")).items()}}
        self.lects = [str(x) for x in _list(w.get("lects"))]
        self.cited = Cited(ctx)
        self.lines = self.cited.open()
        self.lect_names = dict(ctx.con.execute("SELECT id, name FROM lect"))
        self.lexemes = {r[0]: (one_line(r[1]), one_line(r[2])) for r in ctx.con.execute(
            "SELECT id, headword, gloss FROM lexeme")}
        self.guides: dict[str, list[dict] | None] = {}

    def items(self, entry: str) -> list[dict] | None:
        """The entries of a guide's blocks of the lessons' kind, in order; None with no guide."""
        if entry not in self.guides:
            f = self.ctx.store / self.entries / f"{entry}.md"
            self.guides[entry] = [i for b in guides.read(f).of_kind(self.kind) for i in b.items
                                  if isinstance(i, dict)] if f.is_file() else None
        return self.guides[entry]

    def sentence(self, named: dict) -> dict | None:
        ctx, F = self.ctx, self.fields
        items = self.items(one_line(named.get("entry")))
        seq = named.get("seq")
        if items is None:
            ctx.counts["sentences left out: no such guide"] += 1
            return None
        if not isinstance(seq, int) or not 1 <= seq <= len(items):
            ctx.counts["sentences left out: no such block"] += 1
            return None
        item = items[seq - 1]
        row = self.lines.resolve(item)
        if row is None or not one_line(item.get(F["text"])):
            ctx.counts["sentences left out: not held"] += 1
            return None
        if not self.lines.accepts_block(self.kind, item, row):
            ctx.counts["sentences left out: the citing-block checks fault the block"] += 1
            return None
        shown = self.lines.unit(row, Entry(item, F))     # the guides' one citation block
        text, gloss = shown["text"], shown["gloss"]
        if not gloss:
            ctx.counts["sentences left out: no gloss"] += 1
            return None
        words = []
        for s in _list(item.get(F["slots"])):
            word = bare(one_line(_map(s).get(F["word"])))
            if word:
                words.append([word, self.lexemes.get(one_line(_map(s).get(F["lexeme"])), ("", ""))[1]])
        return {"text": text, "tokens": [bare(t) for t in text.split() if bare(t)], "gloss": gloss,
                "words": words, "block": self.cited.printed(row, Entry(item, F))}

    def paradigm(self, spec: dict) -> dict:
        ctx, con = self.ctx, self.ctx.con
        slot = one_line(spec.get("slot"))
        rows = []
        for lid in [str(x) for x in _list(spec.get("words"))]:
            if lid not in self.lexemes:
                ctx.counts["paradigm rows left out: no such lexeme"] += 1
                continue
            stem = next((one_line(r[0]) for r in con.execute(
                "SELECT stem FROM lexeme_paradigm WHERE lexeme_id = ? AND stem IS NOT NULL", (lid,))), "")
            cells: list = [None] * len(self.lects)
            shape = ""
            for r in con.execute(
                    "SELECT f.id, f.lect, f.surface, f.segmented, a.status FROM form f"
                    "  JOIN cell_attestation a ON a.form_id = f.id"
                    " WHERE f.lexeme_id = ? AND f.slot = ? AND f.surface != '' ORDER BY f.id", (lid, slot)):
                if r["lect"] not in self.lects:
                    continue
                cell = [r["segmented"] or r["surface"], r["status"]]
                if r["status"] == RECORDED:
                    block = self.cited.first([u[0] for u in con.execute(
                        "SELECT utterance_id FROM cell_utterance WHERE form_id = ? ORDER BY ord", (r["id"],))],
                        r["lect"])
                    if block:
                        cell.append(block)
                    else:
                        cell[1] = UNCREDITED
                        ctx.counts[UNCREDITED_COUNT] += 1
                cells[self.lects.index(r["lect"])] = cell
                shape = shape or cell[0]
            if not shape:
                ctx.counts["paradigm rows left out: no form"] += 1
                continue
            ending = bare(shape[len(stem):]) if stem and shape.startswith(stem) else ""
            rows.append({"hw": self.lexemes[lid][0], "gloss": self.lexemes[lid][1], "stem": stem,
                         "ending": ending, "cells": cells})
        return {"label": one_line(spec.get("label") or slot), "rows": rows}


def _paragraphs(value: object, cls: str) -> str:
    return "".join(f'<p class="{cls}">{escape(one_line(p))}</p>\n'
                   for p in (_list(value) or [value]) if one_line(p))


def render(ctx: PageContext) -> str | None:
    wording = ctx.wording
    labels = _map(wording.get("labels"))
    for key in NEEDED:
        _need(ctx, labels, key, f"labels: {key}")
    rel = _need(ctx, wording, "specification", "specification")
    _need(ctx, wording, "entries", "entries")
    _need(ctx, wording, "kind", "kind")
    if not (ctx.store / rel).is_file():
        ctx.counts["no lessons file"] = 1
        return None
    try:
        spec = yamlio.load_file(ctx.store / rel)
    except yamlio.YamlError:
        raise RenderError(f"page {ctx.page}: {rel} is not valid YAML") from None
    src = Source(ctx)

    lessons = []
    for ls in _list(_map(spec).get("lessons")):
        ls = _map(ls)
        lesson = {k: one_line(ls.get(k)) for k in ("id", "title", "subtitle", "intro")}
        if isinstance(ls.get("paradigm"), dict):
            pg = src.paradigm(ls["paradigm"])
            lesson["exercises"] = paradigm_exercises(pg["rows"]) if pg["rows"] else []
            lesson["paradigm"] = {"label": pg["label"], "rows": [
                {k: r[k] for k in ("hw", "gloss", "cells")} for r in pg["rows"]]}
        else:
            found = [s for s in (src.sentence(_map(x)) for x in _list(ls.get("sentences"))) if s]
            lesson["sentences"] = found
            lesson["exercises"] = exercises_for(found)
            ctx.counts["sentences"] += len(found)
        if not lesson["exercises"]:
            ctx.counts["lessons left out: nothing held"] += 1
            continue
        ctx.counts["drills"] += len(lesson["exercises"])
        lessons.append(lesson)
    ctx.counts["lessons"] = len(lessons)

    statuses = {str(k): one_line(v) for k, v in _map(wording.get("statuses")).items()}
    data = {"w": {str(k): one_line(v) for k, v in labels.items() if one_line(v)},
            "lects": [one_line(src.lect_names.get(x) or x) for x in src.lects],
            "statuses": statuses, "recorded": RECORDED, "lessons": lessons}
    dump = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", chr(92) + "u003c")
    body = (_paragraphs(wording.get("intro"), "lede") + src.cited.switch()
            + f'\n<div id="lkl-app" class="lkl"{" " + DRAWN if ctx.tagger is not None else ""} aria-live="polite"></div>\n'
            + _paragraphs(wording.get("notes"), "note")
            + (f'<noscript><p>{ctx.opt("noscript")}</p></noscript>\n' if ctx.opt("noscript") else "")
            + f'<script type="application/json" id="lkl-data">{dump}</script>\n'
            + f'<script>{(ASSETS / "lessons.js").read_text(encoding="utf-8")}</script>\n')
    ctx.counts += type(ctx.counts)()            # drop the counts that stayed at nothing
    return ctx.shell(body, (ASSETS / "lessons.css").read_text(encoding="utf-8") + cited_css())


PAGE = Page("sample-lessons", render)
