"""Readers for the model stage: one for each paradigm format that has tables of its own.

A reader is chosen by the file's format and never by its name. It writes rows for the
sections it knows and returns their names; `leftovers` then keeps every other section
as JSON in model_record, so nothing a claimed file holds is dropped. Where a format's
schema names the lists that hold its records, the reader takes the lists from the schema
(`File.declared`), so a format can serve files whose lists are named differently.
"""
from __future__ import annotations

import fnmatch
import json
import sqlite3
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Callable, Iterator

from lectkit.formats import Schema
from lectkit.layers import Composed


class ModelError(ValueError):
    pass


def _json(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)


def _text(v: Any) -> str | None:
    """A value as a text column: text as it is, nothing as NULL, anything else as JSON."""
    return v if v is None or isinstance(v, str) else _json(v)


def _flag(v: Any) -> int | None:
    return None if v is None else int(bool(v))


def _list(v: Any) -> list:
    return [] if v is None else v if isinstance(v, list) else [v]


@dataclass
class File:
    """One composed paradigm file, with what a reader needs to write its rows."""
    con: sqlite3.Connection
    rel: str
    fmt: Schema
    comp: Composed
    rank: dict[str, int]          # tier -> its place in the build's order, lowest first

    @property
    def doc(self) -> dict:
        return self.comp.doc

    @property
    def name(self) -> str:
        """What the file's name adds to its format's pattern, else the name without its ending."""
        for pat in self.fmt.files:
            if pat.count("*") == 1 and fnmatch.fnmatchcase(self.rel, pat):
                head, tail = pat.split("*")
                return self.rel[len(head):len(self.rel) - len(tail)]
        return PurePosixPath(self.rel).stem

    def add(self, table: str, **cols: Any) -> int:
        names = ", ".join(f'"{c.rstrip("_")}"' for c in cols)
        marks = ", ".join("?" * len(cols))
        return self.con.execute(f'INSERT INTO "{table}" ({names}) VALUES ({marks})',
                                list(cols.values())).lastrowid

    def tier(self, path: tuple, *fields: str) -> str:
        """The tier that added the value at `path`, raised to the tier of any named field of it."""
        tiers = [self.comp.tier_of(path)] + [self.comp.tier_of(path + (f,)) for f in fields]
        return max(tiers, key=self.rank.__getitem__)

    def deep(self, path: tuple) -> str:
        """The highest tier of anything at or under `path`: the tier of a row that holds it all."""
        n = len(path)
        tiers = [self.comp.tier_of(path)] + [t for p, t in self.comp.origin.items()
                                             if len(p) > n and p[:n] == path]
        return max(tiers, key=self.rank.__getitem__)

    def declared(self, section: str) -> bool:
        """Whether the format's schema names the top-level list `section`."""
        return any(fnmatch.fnmatchcase(section, pat) for pat in self.fmt.keys)

    def lists(self) -> Iterator[tuple[str, list]]:
        """The top-level lists the schema names, in the file's order."""
        for section, node in self.doc.items():
            if isinstance(node, list) and self.declared(section):
                yield section, node

    def records(self, node: Any, path: tuple) -> Iterator[tuple[int, Any, tuple]]:
        """(place, item, the item's path) for each item of the list at `path`."""
        key = self.fmt.key_for(tuple(s for s in path if isinstance(s, str)))
        for n, item in enumerate(_list(node)):
            step = ("id", item[key]) if key and isinstance(item, dict) and key in item else ("#", n)
            yield n, item, path + (step,)

    def values(self, v: Any, path: tuple) -> Iterator[tuple[int, Any, str]]:
        """(place, value, tier) for a field that holds one value or a list of them."""
        if isinstance(v, list):
            for n, item, p in self.records(v, path):
                yield n, item, self.deep(p)
        elif v is not None:
            yield 0, v, self.deep(path)


def leftovers(f: File, done: set[str]) -> None:
    """Keep every section no reader took, one model_record row for each record or entry."""
    for section, node in f.doc.items():
        if section in done:
            continue
        sp = (str(section),)
        if isinstance(node, list):
            rows = [(p[-1][1] if p[-1][0] == "id" else None, r, f.deep(p))
                    for _, r, p in f.records(node, sp)]
        elif isinstance(node, dict):
            rows = [(k, v, f.deep(sp + (k,))) for k, v in node.items()]
        else:
            rows = [(None, node, f.tier(sp))]
        for n, (key, value, tier) in enumerate(rows):
            f.add("model_record", file=f.rel, format=f.fmt.name, section=sp[0],
                  key=None if key is None else str(key), ord=n, data=_json(value), tier=tier)


# --- lexemes ---------------------------------------------------------------------------

_POS = ("part_of_speech", "pos")
_VARIANTS = ("variants", "inflecting_variants")


def lexicon(f: File) -> set[str]:
    key = f.fmt.key_for(("words",))
    lect = _text(f.doc.get("lect"))
    for n, w, p in f.records(f.doc.get("words"), ("words",)):
        lid = w[key]
        f.add("lexeme", id=lid, headword=_text(w.get("headword")), gloss=_text(w.get("gloss")),
              file=f.rel, ord=n, lect=lect, tier=f.tier(p, "headword", "gloss"))
        for field, value in w.items():
            fp = p + (field,)
            if field in (key, "headword", "gloss"):
                continue
            if field in _POS:
                for i, x, t in f.values(value, fp):
                    f.add("lexeme_pos", lexeme_id=lid, ord=i, pos=_text(x), tier=t)
            elif field == "senses":
                for i, x, t in f.values(value, fp):
                    f.add("lexeme_sense", lexeme_id=lid, ord=i, sense=_text(x), tier=t)
            elif field in _VARIANTS:
                for i, x, t in f.values(value, fp):
                    f.add("lexeme_variant", lexeme_id=lid, kind=field, ord=i, form=_text(x),
                          tier=t)
            elif field == "language" and isinstance(value, dict):
                for k, x in value.items():
                    f.add("lexeme_lect", lexeme_id=lid, lect=str(k), status=_text(x),
                          tier=f.deep(fp + (k,)))
            elif field == "works" and isinstance(value, dict):
                for k, x in value.items():
                    f.add("lexeme_work", lexeme_id=lid, work=str(k), ref=_text(x),
                          tier=f.deep(fp + (k,)))
            elif field == "derived_from" and isinstance(value, dict):
                f.add("lexeme_derivation", lexeme_id=lid, base_id=_text(value.get("lexeme")),
                      slot=_text(value.get("slot")), relation=_text(value.get("relation")),
                      status=_text(value.get("status")), why=_text(value.get("why")),
                      data=_json(value), tier=f.deep(fp))
            else:
                for i, x, t in f.values(value, fp):
                    f.add("lexeme_property", lexeme_id=lid, name=field, ord=i, value=_text(x),
                          tier=t)
    return {"words", "lect"}


def lect_register(f: File) -> set[str]:
    for n, r, p in f.records(f.doc.get("lects"), ("lects",)):
        f.add("lect", id=r["id"], name=_text(r.get("name")), ord=n, file=f.rel, data=_json(r),
              tier=f.deep(p))
        for i, o, op in f.records(r.get("other_names"), p + ("other_names",)):
            f.add("lect_name", lect_id=r["id"], ord=i, form=o["form"], data=_json(o),
                  tier=f.deep(op))
    return {"lects"}


def compounds(f: File) -> set[str]:
    done = set()
    for section, node in f.lists():
        if f.fmt.key_for((section,)) != "lexeme":
            continue
        done.add(section)
        for n, r, p in f.records(node, (section,)):
            f.add("lexeme_composition", file=f.rel, section=section, lexeme_id=r["lexeme"], ord=n,
                  root=_text(r.get("root")), modifier=_text(r.get("modifier")),
                  status=_text(r.get("status")), why=_text(r.get("why")), data=_json(r),
                  tier=f.deep(p))
    return done


def lexical_links(f: File) -> set[str]:
    a, b = _text(f.doc.get("a_lect")), _text(f.doc.get("b_lect"))
    for n, r, p in f.records(f.doc.get("links"), ("links",)):
        f.add("lexical_link", file=f.rel, pair=f.name, a_lect=a, b_lect=b, ord=n,
              a=_text(r.get("a")), b=_text(r.get("b")), status=_text(r.get("status")),
              data=_json(r), tier=f.deep(p))
    return {"links", "a_lect", "b_lect"}


# --- classes, slots, suffixes ----------------------------------------------------------

def _cells(f: File, cls: str, subtype: str | None, cells: dict, path: tuple) -> None:
    for slot, v in cells.items():
        if slot == "description":
            continue
        for i, x, t in f.values(v, path + (slot,)):
            f.add("rule", file=f.rel, class_=cls, subtype=subtype, slot=str(slot), ord=i,
                  suffix=_text(x), tier=t)


def inflection_classes(f: File) -> set[str]:
    for cls, c in (f.doc.get("classes") or {}).items():
        cp = ("classes", cls)
        f.add("inflection_class", file=f.rel, class_=str(cls), subtype=None,
              description=_text(c.get("description")), tier=f.tier(cp, "description"))
        for st, cells in (c.get("subtypes") or {}).items():
            sp = cp + ("subtypes", st)
            f.add("inflection_class", file=f.rel, class_=str(cls), subtype=str(st),
                  description=_text(cells.get("description")), tier=f.tier(sp, "description"))
            _cells(f, str(cls), str(st), cells, sp)
    return {"classes"}


def case_tables(f: File) -> set[str]:
    for final, cells in (f.doc.get("cases_by_final") or {}).items():
        fp = ("cases_by_final", final)
        f.add("inflection_class", file=f.rel, class_=str(final), subtype=None, description=None,
              tier=f.tier(fp))
        _cells(f, str(final), None, cells, fp)
    return {"cases_by_final"}


def lexeme_rules(f: File) -> set[str]:
    done = set()
    for section, node in f.lists():
        done.add(section)
        for n, r, p in f.records(node, (section,)):
            f.add("rule_row", file=f.rel, section=section, headword=r["headword"], ord=n,
                  data=_json(r), tier=f.deep(p))
    return done


def slot_table(f: File) -> set[str]:
    done = set()
    for section, node in f.lists():
        done.add(section)
        for n, r, p in f.records(node, (section,)):
            f.add("slot", slot_table=section, name=r["name"], ord=n, grp=_text(r.get("group")),
                  file=f.rel, data=_json(r), tier=f.deep(p))
            for alt, field in enumerate(("parts", "alt_parts")):
                for i, x, t in f.values(r.get(field), p + (field,)):
                    f.add("slot_part", slot_table=section, slot=r["name"], alt=alt, ord=i,
                          part=_text(x), tier=t)
    return done


def suffix_allomorphs(f: File) -> set[str]:
    for n, r, p in f.records(f.doc.get("suffixes"), ("suffixes",)):
        f.add("suffix", file=f.rel, surface=r["surface"], ord=n,
              canonical=_text(r.get("canonical")), gloss=_text(r.get("gloss")), data=_json(r),
              tier=f.deep(p))
    return {"suffixes"}


def suffix_families(f: File) -> set[str]:
    for n, r, p in f.records(f.doc.get("families"), ("families",)):
        canonical, seen = str(r["canonical"]), set()
        shapes = [(v, t) for _, v, t in f.values(r.get("variants"), p + ("variants",))]
        for m, (v, t) in enumerate([(canonical, f.tier(p, "canonical"))] + shapes):
            if str(v) not in seen:
                seen.add(str(v))
                f.add("suffix_family", file=f.rel, canonical=canonical, ord=n, variant=str(v),
                      vord=m, tier=t)
    return {"families"}


def suffix_order(f: File) -> set[str]:
    done = set()
    for section, node in f.lists():
        done.add(section)
        for n, r, p in f.records(node, (section,)):
            f.add("continuation", file=f.rel, section=section, ord=n,
                  from_slot=_text(r.get("from")), to_slot=_text(r.get("to")), data=_json(r),
                  tier=f.deep(p))
    return done


# --- spelling and sound ----------------------------------------------------------------

def orthography(f: File) -> set[str]:
    for n, r, p in f.records(f.doc.get("graphemes"), ("graphemes",)):
        f.add("grapheme", file=f.rel, grapheme=r["grapheme"], ord=n, kind=_text(r.get("kind")),
              tier=f.deep(p))
    return {"graphemes"}


_RULE_LISTS = ("grapheme_correspondences", "grapheme_rules")


def historical_spelling(f: File) -> set[str]:
    src = f.doc.get("source")
    src = src if isinstance(src, dict) else {}
    f.add("spelling_register", register=f.name, file=f.rel, author=_text(src.get("author")),
          year=_text(src.get("date")),
          language=_text(src.get("language_recorded") or src.get("language")),
          reliability=_text(src.get("reliability_tier") or src.get("tier")), data=_json(src),
          tier=f.deep(("source",)))
    for section in _RULE_LISTS:
        for n, r, p in f.records(f.doc.get(section), (section,)):
            f.add("spelling_rule", register=f.name, section=section, ord=n,
                  rule_id=_text(r.get("id")), historical=_json(_list(r.get("historical"))),
                  modern=_json(_list(r.get("modern"))), context=_text(r.get("context")),
                  confidence=_text(r.get("confidence")), data=_json(r), tier=f.deep(p))
    own = _text(src.get("spelling_field")) or "historical"   # the register's own name for it
    for n, r, p in f.records(f.doc.get("word_list"), ("word_list",)):
        f.add("historical_form", register=f.name, ord=n,
              historical=_json(_list(r.get("historical", r.get(own)))),
              modern=_json(_list(r.get("modern"))),
              meaning=_text(r.get("meaning")), confidence=_text(r.get("confidence")),
              source=_text(r.get("source")), data=_json(r), tier=f.deep(p))
    return {"source", "word_list", *_RULE_LISTS}


def phonology(f: File) -> set[str]:
    for n, (ph, s) in enumerate((f.doc.get("segments") or {}).items()):
        f.add("phon_segment", file=f.rel, phoneme=str(ph), ord=n, type=_text(s.get("type")),
              place=_text(s.get("place")), manner=_text(s.get("manner")),
              length=_text(s.get("length")), phonemic=_text(s.get("phonemic")),
              phonetic=_text(s.get("phonetic")), alternatives=_json(_list(s.get("alternatives"))),
              same_as=_text(s.get("same_as")), data=_json(s), tier=f.deep(("segments", ph)))
    for n, r, p in f.records(f.doc.get("resolutions"), ("resolutions",)):
        when = r.get("when") or {}
        f.add("phon_resolution", file=f.rel, id=r["id"], ord=n, segment=_text(when.get("segment")),
              followed_by=_json(_list(when.get("followed_by"))), becomes=_text(r.get("becomes")),
              example=_text(r.get("example")), data=_json(r), tier=f.deep(p))
    for n, r, p in f.records(f.doc.get("allophony"), ("allophony",)):
        f.add("phon_rule", file=f.rel, id=r["id"], ord=n, segments=_json(_list(r.get("segment"))),
              becomes=_json(r.get("becomes")), default_value=_text(r.get("default")),
              status=_text(r.get("status")), environment=_json(r.get("environment") or {}),
              data=_json(r), tier=f.deep(p))
    return {"segments", "resolutions", "allophony"}


def phoneme_sequences(f: File) -> set[str]:
    done = set()
    for section, node in f.lists():
        done.add(section)
        for n, pair, p in f.records(node, (section,)):
            first, _, second = str(pair).partition(" ")
            f.add("phon_sequence", file=f.rel, position=section, ord=n, first=first,
                  second=second.strip(), tier=f.deep(p))
    return done


def accent_contours(f: File) -> set[str]:
    for count, by_long in (f.doc.get("contours") or {}).items():
        for long_at, c in by_long.items():
            f.add("phon_contour", file=f.rel, syllables=str(count), long_at=str(long_at),
                  confidence=_text(c.get("confidence")), data=_json(c),
                  tier=f.deep(("contours", count, long_at)))
    return {"contours"}


# --- closed classes, constructions, loans ----------------------------------------------

def closed_paradigms(f: File) -> set[str]:
    done = set()
    for section, node in f.lists():
        done.add(section)
        for n, r, p in f.records(node, (section,)):
            f.add("closed_paradigm", file=f.rel, section=section, family=r["family"], ord=n,
                  stem=_text(r.get("stem")), note=_text(r.get("note")),
                  tier=f.tier(p, "stem", "note"))
            for i, (cell, c) in enumerate((r.get("cells") or {}).items()):
                c = c if isinstance(c, dict) else {"filled_by": c}
                f.add("closed_paradigm_cell", file=f.rel, section=section, family=r["family"],
                      cell=str(cell), ord=i, filled_by=_text(c.get("filled_by")), data=_json(c),
                      tier=f.deep(p + ("cells", cell)))
    return done


def constructions(f: File) -> set[str]:
    done = set()
    for section, node in f.lists():
        done.add(section)
        for n, r, p in f.records(node, (section,)):
            f.add("construction", file=f.rel, id=r["id"], section=section, ord=n,
                  kind=_text(r.get("kind")), name=_text(r.get("name")),
                  meaning=_text(r.get("meaning")), gloss_frame=_text(r.get("gloss_frame")),
                  licence=_text(r.get("licence")), claim=_text(r.get("claim")),
                  falsifier=_text(r.get("falsifier")), data=_json(r), tier=f.deep(p))
            for i, role, rp in f.records(r.get("roles"), p + ("roles",)):
                f.add("construction_role", file=f.rel, construction_id=r["id"], name=role["name"],
                      ord=i, macro=_text(role.get("macro")), core=_flag(role.get("core")),
                      required=_flag(role.get("required")), marking=_text(role.get("marking")),
                      claim=_text(role.get("claim")), falsifier=_text(role.get("falsifier")),
                      data=_json(role), tier=f.deep(rp))
    return done


def loanwords(f: File) -> set[str]:
    done = {"adaptation_rules"}
    for section, node in f.lists():
        done.add(section)
        for n, r, p in f.records(node, (section,)):
            f.add("loanword", file=f.rel, kind=section, ord=n, form=r["loan_form"],
                  source_language=_text(r.get("source_language")), gloss=_text(r.get("gloss")),
                  native_form=_text(r.get("native_form")), data=_json(r), tier=f.deep(p))
    for section, rows in (f.doc.get("adaptation_rules") or {}).items():
        for n, r, p in f.records(rows, ("adaptation_rules", section)):
            f.add("loan_adaptation_rule", file=f.rel, section=str(section), ord=n, rule=_json(r),
                  tier=f.deep(p))
    return done


READERS: dict[str, Callable[[File], set[str]]] = {
    "lexicon": lexicon,
    "lect-lexicon": lexicon,
    "lect-register": lect_register,
    "compounds": compounds,
    "lexical-links": lexical_links,
    "inflection-classes": inflection_classes,
    "case-tables": case_tables,
    "lexeme-rules": lexeme_rules,
    "slot-table": slot_table,
    "suffix-allomorphs": suffix_allomorphs,
    "suffix-order": suffix_order,
    "suffix-families": suffix_families,
    "orthography": orthography,
    "historical-spelling": historical_spelling,
    "phonology": phonology,
    "phoneme-sequences": phoneme_sequences,
    "accent-contours": accent_contours,
    "closed-paradigms": closed_paradigms,
    "constructions": constructions,
    "loanwords": loanwords,
}
