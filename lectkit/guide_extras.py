"""What a guide page shows that the model tables supply (features/guide_pages.feature):
the lexeme an entry is about, earlier spellings of its word, words of related lects, and
speakers' names behind a reveal.

Earlier spellings are page configuration as well as data. Which spelling registers are
published under entries, under what label, and which rows are another word's spelling
are the store's decisions, in render/entry_spellings.yaml (format entry-spellings):

    registers        {register: {label, year, lects: [lect], row_lect_required: bool}}.
                     Only a register listed here is shown. `year` orders the rows.
    sources          [{prefix, label, year}]: a row whose own source text holds a prefix,
                     not followed by a letter or digit, takes that label and year. The
                     earliest wins, then the longest prefix.
    row_lect_field   the field of a row that names its own lects, by the labels of the
                     guide check's `lects`
    skip_containing  texts: a row whose spelling holds one is not shown
    segment_marker   the mark dropped from inside a form when matching ("-" unless given)
    exclusions       [{entry, modern, spelling, reason}]: on that entry file, rows of that
                     modern form, or of those spellings, are another word's and not shown.
                     A reason is required.
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from html import escape
from pathlib import Path

from lectkit import yamlio
from lectkit.site import RenderError, one_line

SPELLINGS_REL = "render/entry_spellings.yaml"
ASSETS = Path(__file__).resolve().parent / "assets"
_SPLIT_TAG = re.compile(r"(<[^>]+>)")


class Lexemes:
    """Which lexeme an entry is about: the one its frontmatter names, else the one lexeme
    of the store's own register with its headword."""

    def __init__(self, con: sqlite3.Connection):
        self.ids: set[str] = set()
        self.by_headword: dict[str, list[str]] = {}
        for lid, hw in con.execute("SELECT id, headword FROM lexeme WHERE lect IS NULL"):
            self.ids.add(lid)
            self.by_headword.setdefault(one_line(hw), []).append(lid)

    def of(self, named: object, headword: object, counts: Counter) -> list[str]:
        named = [str(x) for x in (named if isinstance(named, list) else [named]) if x]
        held = [x for x in named if x in self.ids]
        if held or not one_line(headword):
            return held
        found = self.by_headword.get(one_line(headword), [])
        if len(found) != 1:
            counts["entries with several lexemes" if found else "entries with no lexeme"] += 1
            return []
        return found


def match_keys(form: object, marker: str) -> list[str]:
    """A form as written and with the segment marker dropped from inside it. A leading
    marker says the form is bound, and is kept: a suffix isn't the free word it sounds like."""
    key = one_line(form).casefold()
    bare = key.lstrip(marker).replace(marker, "")
    bare = marker + bare if key.startswith(marker) and bare else bare
    return [k for k in dict.fromkeys([key, bare]) if k]


class Spellings:
    """Earlier spellings of entries' words, from the model's spelling registers."""

    def __init__(self, con: sqlite3.Connection, store: Path, lects: dict[str, str]):
        self.index: dict[str, list[dict]] = {}
        self.exclusions: list[dict] = []
        p = Path(store) / SPELLINGS_REL
        if not p.is_file():
            return
        try:
            conf = yamlio.load_file(p)
        except yamlio.YamlError:
            raise RenderError(f"{SPELLINGS_REL} is not valid YAML") from None
        if not isinstance(conf, dict):
            raise RenderError(f"{SPELLINGS_REL} must be a mapping")
        self.marker = str(conf.get("segment_marker") or "-")
        for x in conf.get("exclusions") or []:
            if not isinstance(x, dict) or not x.get("entry") or not one_line(x.get("reason")) \
                    or not (x.get("modern") or x.get("spelling")):
                raise RenderError(f"{SPELLINGS_REL}: an exclusion needs an entry, a reason, and "
                                  f"a modern form or spellings")
            sp = x.get("spelling")
            self.exclusions.append({
                "entry": str(x["entry"]), "fired": False,
                "modern": one_line(x.get("modern")).casefold() or None,
                "spelling": {one_line(s) for s in (sp if isinstance(sp, list) else [sp])} if sp else None})
        registers = conf.get("registers") or {}
        skip = [str(s) for s in conf.get("skip_containing") or []]
        sources = [s for s in conf.get("sources") or [] if isinstance(s, dict)]
        for r in con.execute("SELECT register, historical, modern, source, data FROM historical_form"
                             " ORDER BY id"):
            reg = registers.get(r["register"])
            spelling = " / ".join(one_line(h) for h in json.loads(r["historical"]))
            if not isinstance(reg, dict) or not spelling or any(s in spelling for s in skip):
                continue
            data = json.loads(r["data"])
            named = [(int(s.get("year") or 0), -len(str(s["prefix"])), one_line(s.get("label")))
                     for s in sources if re.search(re.escape(str(s.get("prefix"))) + r"(?![0-9A-Za-z])",
                                                   str(r["source"] or ""))]
            year, _, label = min(named) if named else (int(reg.get("year") or 0), 0,
                                                       one_line(reg.get("label")))
            own = data.get(str(conf.get("row_lect_field") or "")) or []
            row_lects = [lects[str(x).lower()] for x in (own if isinstance(own, list) else [own])
                         if str(x).lower() in lects]
            if not row_lects and reg.get("row_lect_required"):
                continue
            of_register = [str(x) for x in reg.get("lects") or []]
            item_lects = row_lects or (of_register if len(of_register) == 1 else [])
            lemma = data.get("lemma") or []
            for modern in json.loads(r["modern"]):
                item = {"spelling": spelling, "modern": one_line(modern), "label": label,
                        "year": year, "lects": item_lects}
                keys = match_keys(modern, self.marker)
                for lf in lemma if isinstance(lemma, list) else [lemma]:
                    keys += [k for k in match_keys(lf, self.marker) if k not in keys]
                for key in keys:
                    held = self.index.setdefault(key, [])
                    if not any(h["spelling"] == spelling and h["label"] == label for h in held):
                        held.append(item)

    def of(self, file_name: str, forms: list[str]) -> list[dict]:
        """The rows that spell one of an entry's forms, oldest first, less its exclusions."""
        out: list[dict] = []
        for form in forms:
            for key in match_keys(form, self.marker) if self.index else []:
                for item in self.index.get(key, []):
                    hit = next((x for x in self.exclusions if x["entry"] == file_name
                                and x["modern"] in (None, item["modern"].casefold())
                                and (x["spelling"] is None or item["spelling"] in x["spelling"])), None)
                    if hit:
                        hit["fired"] = True
                    elif not any(o["spelling"] == item["spelling"] and o["label"] == item["label"]
                                 for o in out):
                        out.append(item)
        return sorted(out, key=lambda i: (i["year"], i["spelling"]))


def also_written(items: list[dict], order: list[str], lect_names: dict, label: str,
                 unrecorded: str) -> str:
    """The line of earlier spellings. `label` and `unrecorded` are escaped wording."""
    def run(rows: list[dict]) -> str:
        return "".join(f'<span class="aw-item"><em>{escape(i["spelling"])}</em> '
                       f'<span class="aw-src">{escape(i["label"])}</span></span>' for i in rows)
    groups = [(escape(one_line(lect_names.get(lect) or lect)), [i for i in items if lect in i["lects"]])
              for lect in order]
    groups = [(n, rows) for n, rows in groups if rows]
    loose = [i for i in items if not any(lect in i["lects"] for lect in order)]
    if not groups:
        body = run(loose)
    else:
        body = "".join(f'<span class="aw-group"><span class="lect-name">{n}</span>{run(rows)}</span>'
                       for n, rows in groups + ([(unrecorded, loose)] if loose else []))
    return f'<div class="also-written"><span class="aw-label">{label}</span>{body}</div>'


class Cognates:
    """Words of related lects that a lexical link joins to an entry's lexeme."""

    def __init__(self, con: sqlite3.Connection, rule: dict, guide_lects: list[str]):
        self.require = str(rule.get("require") or "attestation")
        self.by_lexeme: dict[str, list[tuple[str, str]]] = {}
        self.joined = con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND "
                                  "name = 'cell_attestation'").fetchone() is not None
        # a word its own lect's record attests: a cell of it in that lect that a unit holds
        attested = {r[0] for r in con.execute(
            "SELECT DISTINCT f.lexeme_id FROM form f JOIN cell_attestation a ON a.form_id = f.id "
            "JOIN lexeme x ON x.id = f.lexeme_id WHERE a.status = 'attested' AND f.lect = x.lect"
        )} if self.joined else set()
        self.held_back: dict[str, int] = {}
        statuses = [str(s) for s in rule.get("statuses") or ["cognate"]]
        for r in con.execute(
                "SELECT k.a, k.b, k.status, x.headword, x.lect, t.name FROM lexical_link k"
                " JOIN lexeme x ON x.id = k.b JOIN lect t ON t.id = x.lect ORDER BY k.id"):
            if r["status"] not in statuses or r["lect"] in guide_lects:
                continue
            if self.require == "link" or r["b"] in attested:
                self.by_lexeme.setdefault(r["a"], []).append(
                    (one_line(r["name"] or r["lect"]), one_line(r["headword"])))
            else:
                self.held_back[r["a"]] = self.held_back.get(r["a"], 0) + 1

    def html(self, lexemes: list[str], label: str, counts: Counter) -> str:
        found = list(dict.fromkeys(c for lex in lexemes for c in self.by_lexeme.get(lex, [])))
        counts["cognates not attested in their own lect, held back" if self.joined else
               "cognates awaiting attestation"] += sum(self.held_back.get(lex, 0) for lex in lexemes)
        if not found:
            return ""
        counts["cognates shown"] += len(found)
        names = list(dict.fromkeys(n for n, _ in found))
        body = "".join(
            f'<span class="aw-group"><span class="lect-name">{escape(n)}</span>'
            + "".join(f'<span class="aw-item"><em>{escape(hw)}</em></span>' for m, hw in found if m == n)
            + "</span>" for n in names)
        return f'<div class="also-in"><span class="aw-label">{label}</span>{body}</div>'


class Names:
    """Speakers' names behind a reveal, where the store's `speakers` rule asks for it."""

    def __init__(self, con: sqlite3.Connection, rule: object):
        self.rule = rule if isinstance(rule, dict) and rule.get("hide") else None
        if self.rule is None:
            return
        stand_ins = self.rule.get("stand_ins") or {}
        default = one_line(self.rule.get("default"))
        if not default:
            raise RenderError("render/guides.yaml: speakers needs 'default'")
        self.stand_in = {one_line(n): default for (n,) in con.execute(
            "SELECT name FROM speaker WHERE role = 'speaker'")}
        self.stand_in.update({one_line(n): one_line(s) for n, s in stand_ins.items()})
        names = sorted((n for n in self.stand_in if n), key=len, reverse=True)
        self.rx = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(n) for n in names) + r")(?!\w)") \
            if names else None

    def wrap(self, html: str) -> str:
        """Each name in the page's text as a control that shows its stand-in."""
        if self.rule is None or self.rx is None:
            return html
        reveal = escape(one_line(self.rule.get("reveal")))

        def one(m: re.Match) -> str:
            return (f'<span class="speaker-name" tabindex="0" role="button" aria-label="{reveal}">'
                    f'<span class="sn-hidden">{escape(self.stand_in[m.group(0)])}</span>'
                    f'<span class="sn-shown">{escape(m.group(0))}</span></span>')
        parts = _SPLIT_TAG.split(html)
        parts[::2] = [self.rx.sub(one, p) for p in parts[::2]]
        return "".join(parts)

    def switch(self) -> str:
        """The switch for all names, with the reveal's style and script. Empty when names show."""
        if self.rule is None:
            return ""
        css = (ASSETS / "speaker_names.css").read_text(encoding="utf-8")
        js = (ASSETS / "speaker_names.js").read_text(encoding="utf-8")
        return (f'<button type="button" class="sn-toggle" aria-pressed="false" '
                f'data-key="{escape(one_line(self.rule.get("storage_key")) or "speaker-names")}">'
                f'{escape(one_line(self.rule.get("switch")))}</button>\n'
                f"<style>{css}</style>\n<script>{js}</script>")
