"""Tests for the cells stage, on abstract fixture stores (tier ids fx-*, lects fx1 to fx3,
made-up stems and shapes in letters chosen for the fixtures)."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import db, pipeline, tiers  # noqa: E402
from lectkit.hgrep import Orthography  # noqa: E402
from lectkit.matching import form_key  # noqa: E402
from lectkit.stages import cells, model  # noqa: E402

P = "paradigm/"

LECTS = """
lects:
  - {id: fx1, name: Lect One, model: lects/fx1}
  - {id: fx2, name: Lect Two, model: fx-main}
  - {id: fx3, name: Lect Three, model: fx-main}
"""
PHONOLOGY = """
lect: fx1
orthography: {graphemes: [ng, k, t, p, n, g, e, o, a]}
vowels: [e, o, a]
"""
LECT_LEXICON = """
lect: fx1
words:
  - {id: 'fx1:toke', headword: toke, pos: nominal}
  - {id: 'fx1:peton', headword: peton, pos: nominal}
  - {id: 'fx1:ko-te', headword: ko-te, pos: nominal}
  - {id: 'fx1:xoke', headword: xoke, pos: nominal}
  - {id: 'fx1:kepo', headword: kepo-x, stem: kepo, pos: verb, class: classA}
  - {id: 'fx1:teko', headword: teko, pos: verb, class: classB, features: {fx-f: true}}
"""
INFLECTION = """
lect: fx1
slots:
  - {id: s-one, pos: nominal, allomorphs: [{form: ko}]}
  - id: s-cond
    pos: nominal
    allomorphs:
      - {when: {final: n}, drop: 1, form: te}
      - {when: {final: vowel}, form: pe}
  - id: s-rw
    pos: nominal
    allomorphs:
      - {when: {stem_ends: ke}, rewrite: {pattern: "ke$", to: ko}, form: ta}
  - {id: s-none, pos: nominal, allomorphs: [{when: {final: n}, none: true}, {form: to}]}
  - {id: s-gap, pos: nominal, allomorphs: [{when: {final: n}, form: ka}]}
  - {id: s-two, after: [s-one], allomorphs: [{form: te}]}
  - {id: s-bound, pos: nominal, bound: true, allomorphs: [{form: po}]}
  - {id: s-three, after: [s-bound], allomorphs: [{form: ne}]}
  - id: s-ctx
    pos: nominal
    after: [s-one, stem]
    allomorphs: [{when: {after: s-one}, form: na}, {form: 'no'}]
  - {id: v-der, pos: verb, bound: true, yields: {class: classB}, allomorphs: [{form: ke}]}
  - id: v-end
    pos: verb
    after: [v-der, stem]
    allomorphs: [{when: {class: classA}, form: ta}, {when: {class: classB}, form: to}]
  - id: v-cond
    pos: verb
    allomorphs:
      - {when: {feature: {fx-f: true}}, form: a}
      - {when: {syllables: 3}, form: e}
      - {when: {syllables: odd}, form: pa}
      - {when: {syllables: even, final: consonant}, form: o}
      - {when: {syllables: even}, form: ga}
  - id: tab-one
    pos: pronoun
    paradigm: {c1: eko, c2: ''}
    features: {t: one}
    cells: {c1: {case: x}}
  - {id: s-tab, after: ['table:tab-one'], allomorphs: [{form: ga}]}
  - {id: s-zero, pos: nominal, allomorphs: [{form: ''}]}
  - id: s-cl1
    bound: true
    allomorphs: [{when: {feature: {table: tab-one}}, form: ge}, {form: ga}]
  - {id: s-cl2, bound: true, allomorphs: [{form: ne}]}
templates:
  - id: t-nom
    pos: nominal
    positions:
      - {id: der, slots: [s-bound]}
      - {id: case, slots: [s-one, s-zero], required: true}
      - {id: cl, slots: [s-cl1, s-cl2, s-absent], repeat: 2}
  - id: t-tab
    pos: pronoun
    hosts: [{table: tab-one, from: cl}]
    positions:
      - {id: first, slots: [s-one]}
      - {id: cl, slots: [s-cl1]}
"""
ORTHOGRAPHY = """
graphemes:
  - {grapheme: ee, kind: vowel}
  - {grapheme: a, kind: vowel}
  - {grapheme: e, kind: vowel}
  - {grapheme: o, kind: vowel}
  - {grapheme: ng, kind: consonant}
  - {grapheme: k, kind: consonant}
  - {grapheme: t, kind: consonant}
  - {grapheme: p, kind: consonant}
  - {grapheme: n, kind: consonant}
  - {grapheme: g, kind: consonant}
break_marker: "."
segment_markers: ["-", "."]
"""
V_LEXICON = """
words:
  - {lexeme_id: vA, headword: toke-ta, part_of_speech: [verb], variants: [to-ke, tok]}
  - {lexeme_id: vB, headword: pen-ta, part_of_speech: [verb]}
  - {lexeme_id: vC, headword: ne toko-ta, part_of_speech: [verb]}
  - {lexeme_id: vD, headword: kopo-ka, part_of_speech: [verb]}
  - {lexeme_id: vE, headword: tepo, part_of_speech: [verb]}
  - {lexeme_id: vF, headword: tok, part_of_speech: [verb], derived_from: {lexeme: vA, slot: one}}
  - lexeme_id: vG
    headword: teke-ta
    part_of_speech: [verb]
    derived_from: {lexeme: vA, slot: one, status: rejected}
  - {lexeme_id: vH, headword: ton-ge-ta, part_of_speech: [verb]}
  - {lexeme_id: nX, headword: kana, part_of_speech: [noun]}
"""
V_CLASSES = """
classes:
  classA:
    subtypes:
      e: {c-one: go, c-two: te, c-two_alt: [ta, to], c-mode: fxlong, c-def: ke}
      o: {c-one: ko, c-two: te}
  classB:
    subtypes:
      b: {c-one: po, c-two: ne}
finals: {f-one: na, f-vow: ete}
"""
V_RULES = "exceptions:\n  - {headword: pen-ta, overrides: {c-two: ka}}\n"
V_SLOTS = """
verb_slots:
  - {name: one, parts: [own.c-one]}
  - {name: two, parts: [own.c-two, rec.f-one]}
  - {name: fixed, parts: [own.c-one, asB.c-two]}
  - {name: need, requires: own.c-def, parts: [own.c-def, rec.f-one]}
  - {name: same, distinct_from: [one], parts: [own.c-one]}
  - {name: fn, parts: [own.c-two, after(own.c-two)]}
  - {name: fn2, parts: [after(own.c-def)]}
  - {name: fn3, parts: [after(own.c-one)]}
  - {name: mode, stem_mode: own.c-mode, parts: [own.c-two]}
  - {name: vow, parts: [rec.f-vow]}
  - {name: alt, parts: [own.c-two], alt_parts: [own.c-one]}
"""
V_GEN = """
paradigm: fx-verbs
lexemes: {file: paradigm/lexicon-fxv.yaml, pos: verb, derived_kept: [rejected]}
lects: {field: model, value: fx-main, same_as: {fx3: fx2}}
orthography: {file: paradigm/orthography.yaml, break_kinds: [consonant]}
stem:
  classes:
    - {ends: "-ta", class: classA, subtype: {last_of: [e, o], among: [e, o], else: e}}
    - {ends: "-ka", class: classB, subtype: b}
namespaces:
  own:
    classes: paradigm/fx-classes.yaml
    rule: "fx.{key}"
    env: "{class}/{subtype}"
    alternants: "{key}_alt"
    lexical: {rows: [paradigm/fx-rules.yaml, exceptions], field: overrides, env: lexical}
  asB: {classes: paradigm/fx-classes.yaml, row: [classB, b], rule: "fx.{key}", env: B}
  rec: {record: [paradigm/fx-classes.yaml, finals], rule: "fin.{key}"}
functions:
  after:
    rule: fx.after
    env: "after {arg}"
    else: own.c-two
    rows:
      - {matches: "o$", shape: pa}
      - {part: rec.f-one}
stem_modes:
  fxlong: {rewrite: [{pattern: "e$", to: ee}]}
build:
  - {operation: slots, table: verb_slots}
  - {operation: variants, slot: "var-{n}"}
"""
N_LEXICON = """
words:
  - {lexeme_id: n1, headword: kana, part_of_speech: [noun]}
  - {lexeme_id: n2, headword: peton, part_of_speech: [noun], denotes: person}
  - {lexeme_id: n3, headword: toka, part_of_speech: [part], variants: [toko]}
  - {lexeme_id: n4, headword: gona, part_of_speech: [pron]}
  - {lexeme_id: n5, headword: tega-, part_of_speech: [noun]}
  - {lexeme_id: n6, headword: kop, part_of_speech: [noun]}
  - lexeme_id: n7
    headword: kona
    part_of_speech: [noun]
    variants: [kon-o, konn, kok]
    inflecting_variants: [kono]
  - {lexeme_id: n8, headword: tegane, part_of_speech: [noun]}
  - {lexeme_id: n9, headword: pega, part_of_speech: [noun]}
  - {lexeme_id: n10, headword: nata, part_of_speech: [noun]}
  - {lexeme_id: n11, headword: pegake, part_of_speech: [noun]}
"""
N_CASES = """
cases_by_final:
  a: {c-erg: ka, c-loc: "?", c-abl: te}
  o: {c-erg: ko}
  e: {c-erg: ke}
  n: {c-erg: to, c-abl: te}
  n_x: {c-erg: ge}
remap3: {n: n_x}
person_rows:
  - {slot: all, suffix: pe, ok3: sure}
  - {slot: abl2, suffix: po}
part_cases:
  - {slot: erg, suffix: te, pos: [part]}
  - {slot: abl, suffix: o, pos: [part], stems: [toka]}
  - {slot: erg, suffix: ne, stems: [other]}
part_rows:
  - {slot: bare, suffix: ''}
  - {slot: cl, suffix: ne}
  - {slot: cl2, suffix: ge, pos: [zzz]}
  - {slot: clf, suffix_by_final: {a: go, e: ko}}
  - {slot: side, suffix: ke, stems: [toka]}
stemwords:
  tegane: {base: tega, fills: [cl]}
  pegake: {base: pega, fills: [side]}
order: [cl, side]
aliases: {cl2: cl}
nothosts: {n9: a homograph}
lexvetoes: {n1: {abl: no abl here, zzz: nothing}}
bases:
  - {base: tega, bound: true}
  - {base: nata, bound: false, short: [nan, nata]}
free: [side]
y2: {erg: go, zzz: ka}
lenstems: [peton]
len: {abl: ka}
tails:
  - {ends: erg_cl, shape: kane, alt: kan}
contraction: {slot: clf, when_fills: cl, requires_final: e, shapes: [o, oo]}
apocope: {slot: cl, drops: e, before_clitics: [k]}
"""
N_SLOTS = """
noun_slots:
  - {name: bare, group: core, parts: []}
  - {name: erg, group: core, parts: [case.c-erg]}
  - {name: loc, group: core, parts: [case.c-loc]}
  - {name: abl, group: core, parts: [case.c-abl]}
  - {name: der, group: deriv, parts: [lit.pe], allomorph: set-one}
  - {name: der2, group: deriv, parts: [lit.ke], stems: [kana]}
  - {name: der3, group: deriv, parts: [lit.ko], lexemes: [n2]}
  - {name: link, group: deriv, parts: [lit.to], allomorph: set-link}
  - {name: kin, group: deriv, parts: [lit.xx], allomorph: set-kin}
  - {name: cl, group: disc, parts: [cli.ne]}
  - {name: cl2, group: disc, parts: [cli.ge], pos: [pron]}
  - {name: clf, group: disc, suffix_by_final: {a: go, n: ko, e: ko}}
"""
N_CONT = """
noun_continuations:
  - {from: erg, to: cl}
  - {from: erg, to: clf}
  - {from: der, to: c-erg}
  - {from: cl, to: der}
  - {from: cl, to: cl2, hosts: bases}
  - {from: erg, to: side, stems: [toka]}
  - {from: abl, to: cl}
  - {from: abl, to: side, stems: [toka]}
  - {from: erg, to: cl2, varieties: [fx3]}
  - {from: loc, to: cl}
  - {from: cl, to: clf}
"""
N_CLOSED = """
pronoun_paradigm:
  - family: F1
    cells: {subj: {filled_by: n4}, loc: {filled_by: n9}, own1: {filled_by: n2}}
"""
C = "paradigm/fx-cases.yaml"
N_GEN = f"""
paradigm: fx-nouns
lexemes:
  file: paradigm/lexicon-fxn.yaml
  pos: "noun|part|pron"
  stems_field: inflecting_variants
lects: {{field: model, value: fx-main}}
orthography: {{file: paradigm/orthography.yaml, break_kinds: [consonant], no_shape: "?"}}
stem:
  finals:
    - {{ends: nn, key: n}}
    - {{ends: p}}
    - {{classes: {C}}}
  remap: {{fx3: [{C}, remap3]}}
  inherits: "_"
kinds:
  kpart: {{pos: part}}
  kpron: {{pos: pron, not_pos: noun}}
  kother: {{pos: "part|pron", not_kind: kpart}}
sets:
  bases: {{from: [{C}, bases], field: base}}
namespaces:
  case:
    classes: {C}
    by: final
    by_lect: true
    rule: "case.{{key}}"
    before: [{{when: {{lect: fx2, final: n}}, drop: 1}}]
  plain: {{classes: {C}, by: final, rule: "case.{{key}}"}}
  lit: {{literal: true, rule: "d.{{slot}}"}}
  cli: {{literal: true, rule: "c.{{slot}}"}}
allomorphs:
  set-one:
    rule: d.one
    rows:
      - {{when: {{lect: fx2, final: n}}, shape: te}}
      - {{when: {{final: [a]}}, shape: pa}}
      - {{shape: po}}
  set-link:
    rows:
      - {{when: {{ends: [a]}}, prefix: n, env: after-a}}
      - {{env: null}}
  set-kin:
    rule: d.kin
    rows:
      - {{part: case.c-loc}}
      - {{part: case.c-abl}}
      - {{shape: ta}}
build:
  - {{operation: slots, table: noun_slots, group: core, parts: needed}}
  - operation: rows
    rows: [{C}, person_rows]
    group: core
    cell: "p-{{slot}}"
    rule: "case.p-{{slot}}"
    scope: {{feature: {{denotes: person}}}}
    lect_needs: {{fx3: {{ok3: sure}}}}
  - {{operation: variants, slot: "var-{{n}}", group: core, always: 2}}
  - {{operation: slots, table: noun_slots, group: deriv, parts: needed}}
  - {{operation: slots, table: noun_slots, group: disc, parts: needed, by_final_rule: "c.{{slot}}"}}
  - {{operation: blank, kinds: [kpart], groups: [core, deriv], keep: [bare]}}
  - {{operation: rows, kinds: [kpart], rows: [{C}, part_cases], group: core, rule: "pc.{{slot}}", unfit: skip, freezes: true}}
  - {{operation: rows, kinds: [kpart], rows: [{C}, part_rows], group: disc, rule: "c.{{slot}}", skip: [bare]}}
  - operation: continuations
    rows: [paradigm/morphotactics.yaml, noun_continuations]
    group: deriv
    cell: "{{from}}_{{to}}"
    shape:
      - {{to: [der], allomorph: set-one}}
      - {{rows: [[{C}, part_rows]], field: suffix, rule: "c.{{to}}"}}
      - {{rows: [[{C}, part_rows]], field: suffix_by_final, rule: "c.{{to}}"}}
      - {{part: "plain.{{to}}"}}
  - {{operation: blank, kinds: [kpron], groups: [deriv], match: "_cl$"}}
  - operation: veto
    filled: [{C}, stemwords]
    order: [{C}, order]
    aliases: [{C}, aliases]
    groups: [disc]
    reason: "{{headword}} fills it: {{base}} plus {{fills}}"
    reason_order: "ordered {{order}}; {{headword}} fills {{outer}}"
    continues: "continues {{slot}}"
  - operation: veto
    lexemes: [{C}, nothosts]
    order: [{C}, order]
    aliases: [{C}, aliases]
    reason: "{{headword}} is not a host: {{why}}"
    continues: "continues {{slot}}"
  - {{operation: veto, lexeme_slots: [{C}, lexvetoes], continues: "continues {{slot}}"}}
  - operation: veto
    bound: [{C}, bases]
    field: base
    flag: bound
    except: [{C}, nothosts]
    bare: bare
    groups: [disc]
    free: [{C}, free]
    reason_bare: "{{headword}}- is bound"
    reason: "{{headword}}- is bound, so not this"
  - {{operation: alternant, when: {{final: n}}, stem_drop: 1, shapes: [{C}, y2]}}
  - {{operation: alternant, cells: [der], allomorph: set-one, as_lect: {{fx2: fx3, fx3: fx2}}}}
  - {{operation: alternant, when: {{final: n, stems: [{C}, lenstems]}}, stem_drop: 1, shapes: [{C}, len]}}
  - operation: alternant
    source_tail: [{C}, contraction]
    filled: [{C}, stemwords]
    aliases: [{C}, aliases]
    cell: "{{from}}_{{to}}"
    overwrite: true
  - {{operation: alternant_stems, from: {{rows: [{C}, bases], match: base, field: short}}}}
  - {{operation: alternant_stems, from: {{variants: [kpart, kpron]}}, skip: [bare]}}
  - {{operation: alternant, clip: [{C}, apocope]}}
  - {{operation: alternant, tails: [{C}, tails], fields: {{cells_end: ends, from: shape, to: alt}}}}
  - operation: listed
    table: [paradigm/fx-closed.yaml, pronoun_paradigm]
    order: [subj, loc, own1]
    cells: [loc, own1]
    own: [own1]
    bare: bare
"""
FORMATS = """
files:
  - {path: paradigm/fx-classes.yaml, format: inflection-classes}
  - {path: paradigm/fx-rules.yaml, format: lexeme-rules}
  - {path: paradigm/fx-cases.yaml, format: case-tables}
  - {path: paradigm/fx-closed.yaml, format: closed-paradigms}
"""
LECT_FILES = {
    P + "lects.yaml": LECTS,
    P + "lects/fx1/phonology.yaml": PHONOLOGY,
    P + "lects/fx1/lexicon.yaml": LECT_LEXICON,
    P + "lects/fx1/inflection.yaml": INFLECTION,
}
VERB_FILES = {
    P + "lects.yaml": LECTS, P + "orthography.yaml": ORTHOGRAPHY,
    P + "lexicon-fxv.yaml": V_LEXICON, P + "fx-classes.yaml": V_CLASSES,
    P + "fx-rules.yaml": V_RULES, P + "verb-slots.yaml": V_SLOTS,
    P + "generation-fxv.yaml": V_GEN, ".lectkit/formats.yaml": FORMATS,
}
NOUN_FILES = {
    P + "lects.yaml": LECTS, P + "orthography.yaml": ORTHOGRAPHY,
    P + "lexicon-fxn.yaml": N_LEXICON, P + "fx-cases.yaml": N_CASES,
    P + "noun-slots.yaml": N_SLOTS, P + "morphotactics.yaml": N_CONT,
    P + "fx-closed.yaml": N_CLOSED, P + "generation-fxn.yaml": N_GEN,
    ".lectkit/formats.yaml": FORMATS,
}
STAGES = [model.STAGE, cells.STAGE]


def write(store: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        f = store / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    return store


def build(store: Path, stages=STAGES) -> None:
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, stages)


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    """One store with a lect's own inflection file, a verb paradigm and a noun paradigm."""
    store = write(tmp_path_factory.mktemp("stores") / "fx-open",
                  {**LECT_FILES, **VERB_FILES, **NOUN_FILES})
    build(store)
    c = db.connect_ro(store)
    yield c
    c.close()


def q(con, sql: str, *args) -> list[tuple]:
    return [tuple(r) for r in con.execute(sql, args)]


def form(con, lexeme: str, slot: str, lect: str = "fx1"):
    """(surface, segmented) of one cell, or None when form has no row for it."""
    rows = q(con, "SELECT surface, segmented FROM form WHERE lexeme_id = ? AND slot = ? "
                  "AND lect = ?", lexeme, slot, lect)
    return rows[0] if rows else None


def surface(con, lexeme: str, slot: str, lect: str = "fx2"):
    got = form(con, lexeme, slot, lect)
    return got[0] if got else "(no row)"


def steps(con, lexeme: str, slot: str, lect: str = "fx1", alt: int = 0) -> list[tuple]:
    return q(con, "SELECT s.rule, s.shape, s.env FROM form_step s JOIN form f ON f.id = s.form_id "
                  "WHERE f.lexeme_id = ? AND f.slot = ? AND f.lect = ? AND s.alt = ? ORDER BY s.pos",
             lexeme, slot, lect, alt)


def alternants(con, lexeme: str, slot: str, lect: str = "fx2") -> list[str]:
    return [r[0] for r in q(
        con, "SELECT a.surface FROM form_alternant a JOIN form f ON f.id = a.form_id "
             "WHERE f.lexeme_id = ? AND f.slot = ? AND f.lect = ? ORDER BY a.ord", lexeme, slot, lect)]


def candidates(con, lexeme: str, slot: str, lect: str = "fx2") -> list[str]:
    return [r[0] for r in q(
        con, "SELECT c.surface FROM scope_candidate c JOIN form f ON f.id = c.form_id "
             "WHERE f.lexeme_id = ? AND f.slot = ? AND f.lect = ? ORDER BY c.ord", lexeme, slot, lect)]


def reason(con, lexeme: str, slot: str, lect: str = "fx2"):
    return q(con, "SELECT surface, reason FROM form WHERE lexeme_id = ? AND slot = ? AND lect = ?",
             lexeme, slot, lect)[0]


# --- one derivation, three spellings -----------------------------------------------------

def test_a_slot_with_one_shape(con):
    """@AC-cells_stage-1. Surface, segmented form, key, tier and the one step."""
    assert q(con, "SELECT surface, segmented, key, tier, listed FROM form WHERE lexeme_id = "
                  "'fx1:toke' AND slot = 's-one' AND lect = 'fx1'") == [
        ("tokeko", "toke-ko", "tokeko", "fx-open", 0)]
    assert steps(con, "fx1:toke", "s-one") == [("s-one#0", "ko", None)]
    assert form(con, "fx1:kepo", "s-one") is None        # a verb is not of the slot's class


def test_the_key_is_the_matchers(con):
    """@AC-cells_stage-2. The key is form_key's under the lect's graphemes; none for a foreign letter."""
    orth = Orthography(["ng", "k", "t", "p", "n", "g", "e", "o", "a"], "", ["-"])
    key = q(con, "SELECT key FROM form WHERE lexeme_id = 'fx1:toke' AND slot = 's-one'")[0][0]
    assert key == form_key(orth, "tokeko")
    assert q(con, "SELECT surface, key FROM form WHERE lexeme_id = 'fx1:xoke' AND slot = 's-one'") == [
        ("xokeko", None)]


def test_the_break_marker_at_a_boundary(con):
    """@AC-cells_stage-3. n + g gets the break marker unmarked and the segment marker when
    segmented; two vowels that spell a vowel grapheme get none."""
    assert form(con, "vB", "one", "fx2") == ("pen.go", "pen-go")
    assert q(con, "SELECT key FROM form WHERE lexeme_id = 'vB' AND slot = 'one' AND lect = 'fx2'") == [
        ("pen.go",)]
    assert form(con, "vA", "vow", "fx2") == ("tokeete", "toke-ete")


def test_a_headwords_own_markers(con):
    """@AC-cells_stage-4. A marker inside the headword is a boundary of the stem."""
    assert form(con, "vH", "one", "fx2") == ("ton.gego", "ton-ge-go")
    assert form(con, "fx1:ko-te", "s-one") == ("koteko", "ko-te-ko")


# --- conditioned shapes --------------------------------------------------------------------

def test_the_first_matching_row(con):
    """@AC-cells_stage-5. Final grapheme, vowel or consonant, class, feature, syllables, ending."""
    assert form(con, "fx1:toke", "s-cond") == ("tokepe", "toke-pe")
    assert steps(con, "fx1:toke", "s-cond") == [("s-cond#1", "pe", None)]
    assert steps(con, "fx1:peton", "s-cond") == [("s-cond#0", "te", None)]
    assert form(con, "fx1:kepo", "v-cond")[0] == "kepoga"            # two syllables, vowel-final
    assert steps(con, "fx1:kepo", "v-cond") == [("v-cond#4", "ga", None)]
    assert form(con, "fx1:teko", "v-cond")[0] == "tekoa"             # the feature row comes first
    assert form(con, "fx1:kepo", "v-end")[0] == "kepota"
    assert form(con, "fx1:teko", "v-end")[0] == "tekoto"


def test_a_row_changes_the_stem(con):
    """@AC-cells_stage-6. A dropped grapheme and a rewrite; the segmented form spells the surface."""
    assert form(con, "fx1:peton", "s-cond") == ("petote", "peto-te")
    assert form(con, "fx1:toke", "s-rw") == ("tokota", "toko-ta")
    for surf, seg in q(con, "SELECT surface, segmented FROM form WHERE surface IS NOT NULL"):
        assert seg.replace("-", "") == surf.replace(".", "") or "." in seg


def test_no_row_and_a_none_row(con):
    """@AC-cells_stage-7. No matching row: an empty cell. A none row: no cell at all."""
    assert form(con, "fx1:toke", "s-gap") == (None, None)
    assert form(con, "fx1:peton", "s-gap")[0] == "petonka"
    assert form(con, "fx1:peton", "s-none") is None
    assert form(con, "fx1:toke", "s-none")[0] == "toketo"


# --- stacking --------------------------------------------------------------------------------

def test_a_slot_follows_another(con):
    """@AC-cells_stage-8. The stacked cell, its two steps, and no cell on the bare stem."""
    assert form(con, "fx1:toke", "s-one+s-two") == ("tokekote", "toke-ko-te")
    assert steps(con, "fx1:toke", "s-one+s-two") == [("s-one#0", "ko", None), ("s-two#0", "te", None)]
    assert form(con, "fx1:toke", "s-two") is None


def test_a_bound_slot_hosts(con):
    """@AC-cells_stage-9. No cell for the bound slot; the slot after it is built."""
    assert form(con, "fx1:toke", "s-bound") is None
    assert form(con, "fx1:toke", "s-bound+s-three") == ("tokepone", "toke-po-ne")


def test_what_a_row_follows_and_a_changed_class(con):
    """@AC-cells_stage-10. A row conditioned on the slot before it, and a yielded class."""
    assert form(con, "fx1:toke", "s-ctx")[0] == "tokeno"
    assert form(con, "fx1:toke", "s-one+s-ctx")[0] == "tokekona"
    assert form(con, "fx1:kepo", "v-der+v-end") == ("kepoketo", "kepo-ke-to")
    assert steps(con, "fx1:kepo", "v-der+v-end")[1] == ("v-end#1", "to", None)


# --- listed tables and templates -------------------------------------------------------------

def test_a_closed_table_is_listed(con):
    """@AC-cells_stage-11. One listed cell for each entry, the empty one with no surface."""
    assert q(con, "SELECT slot, surface, listed FROM form WHERE lexeme_id = 'fx1:tab-one' "
                  "ORDER BY slot") == [("tab-one.c1", "eko", 1), ("tab-one.c2", None, 1)]
    assert steps(con, "fx1:tab-one", "tab-one.c1") == []
    assert form(con, "fx1:tab-one.c1", "table:tab-one+s-tab") == ("ekoga", "eko-ga")
    assert form(con, "fx1:tab-one.c2", "table:tab-one+s-tab") is None


def test_a_template(con):
    """@AC-cells_stage-12. Every path through the required position with one overt suffix at most."""
    got = dict(q(con, "SELECT slot, surface FROM form WHERE lexeme_id = 'fx1:toke' "
                      "AND paradigm = 't-nom'"))
    assert got == {"s-bound+s-zero": "tokepo", "s-zero+s-cl1": "tokega", "s-zero+s-cl2": "tokene"}
    assert form(con, "fx1:toke", "s-one+s-cl1") is None      # two overt suffixes


def test_table_cells_enter_a_template(con):
    """@AC-cells_stage-13. A filled cell hosts the named position onward, as a table host."""
    assert q(con, "SELECT slot, surface, paradigm FROM form WHERE lexeme_id = 'fx1:tab-one.c1' "
                  "AND paradigm IS NOT NULL") == [("s-cl1", "ekoge", "t-tab")]


def test_a_cell_built_two_ways_is_one(con):
    """@AC-cells_stage-14. The slot list and the template both build it; form holds it once."""
    assert q(con, "SELECT count(*), max(paradigm) FROM form WHERE lexeme_id = 'fx1:toke' "
                  "AND slot = 's-one'") == [(1, "fx1")]
    assert q(con, "SELECT surface FROM form WHERE lexeme_id = 'fx1:toke' AND slot = 's-zero'") == [
        ("toke",)]


# --- tiers -----------------------------------------------------------------------------------

REGISTER = ("register: 1\ntiers:\n"
            " - {id: fx-a, name: A, sees: [], store: {path: fx-a, remote: allowed}}\n"
            " - {id: fx-b, name: B, sees: [], store: {path: fx-b, remote: allowed}}\n"
            " - {id: fx-inner, name: Inner, sees: [fx-a], store: {path: fx-inner, remote: allowed}}\n"
            " - {id: fx-top, name: Top, sees: [fx-a, fx-b], store: {path: fx-top, remote: allowed}}\n")
SMALL = "lect: fx1\nslots:\n  - {id: s-one, pos: nominal, allomorphs: [{form: ko}]}\n"
EXTRA = "lect: fx1\nslots:\n  - {id: s-in, pos: nominal, allomorphs: [{form: te}]}\n"


@pytest.fixture
def layered(tmp_path):
    write(tmp_path / "fx-a", {**LECT_FILES, P + "lects/fx1/inflection.yaml": SMALL})
    write(tmp_path / "fx-inner", {P + "lects/fx1/inflection.yaml": EXTRA})
    write(tmp_path / "fx-b", {P + "lects/fx1/inflection.yaml": EXTRA})
    (tmp_path / "fx-top").mkdir()
    (tmp_path / "fx-tiers.yaml").write_text(REGISTER, encoding="utf-8")
    return tiers.load(tmp_path / "fx-tiers.yaml"), tmp_path


def test_a_cell_takes_its_inputs_combined_tier(layered, kit_schemas):
    """@AC-cells_stage-15. A slot added by the inner tier makes the cell inner; others stay open."""
    reg, root = layered
    pipeline.build(reg, "fx-inner", STAGES)
    c = db.connect_ro(root / "fx-inner")
    assert q(c, "SELECT slot, tier FROM form WHERE lexeme_id = 'fx1:toke' ORDER BY slot") == [
        ("s-in", "fx-inner"), ("s-one", "fx-a")]
    assert q(c, "SELECT s.tier FROM form_step s JOIN form f ON f.id = s.form_id "
                "WHERE f.slot = 's-in' LIMIT 1") == [("fx-inner",)]
    c.close()


def test_closed_inputs_are_not_built(layered, kit_schemas):
    """@AC-cells_stage-16. A lexeme in one tier and a slot in a tier closed to it: no cell, counted."""
    reg, root = layered
    pipeline.build(reg, "fx-top", STAGES)
    c = db.connect_ro(root / "fx-top")
    assert q(c, "SELECT count(*) FROM form WHERE slot = 's-in'") == [(0,)]
    assert q(c, "SELECT count(*) FROM form WHERE slot = 's-one'") == [(4,)]
    assert q(c, "SELECT value FROM cells_summary WHERE key = 'closed'") == [(4,)]
    c.close()


def test_the_stage_reads_tables_only(tmp_path, kit_schemas):
    """@AC-cells_stage-17. With the paradigm folder gone after the model stage, the cells are the same."""
    store = write(tmp_path / "fx-open", {**LECT_FILES, **VERB_FILES})
    build(store)
    c = db.connect_ro(store)
    before = q(c, "SELECT lexeme_id, slot, lect, surface FROM form ORDER BY id")
    c.close()
    gone = pipeline.Stage("fx-gone", "", lambda ctx: shutil.rmtree(store / "paradigm"))
    build(store, [model.STAGE, gone, cells.STAGE])
    c = db.connect_ro(store)
    assert q(c, "SELECT lexeme_id, slot, lect, surface FROM form ORDER BY id") == before and before
    c.close()


# --- the rule tables of a paradigm -----------------------------------------------------------

def test_a_paradigm_names_its_lexemes_lects_and_slots(con):
    """@AC-cells_stage-18. Each verb has every slot in both lects; the noun has none."""
    assert q(con, "SELECT lect, count(*) FROM form WHERE lexeme_id = 'vD' AND paradigm = 'fx-verbs' "
                  "GROUP BY lect") == [("fx2", 11), ("fx3", 11)]
    assert q(con, "SELECT count(*) FROM form WHERE lexeme_id = 'nX'") == [(0,)]
    assert surface(con, "vA", "one", "fx3") == surface(con, "vA", "one", "fx2") == "tokego"


def test_class_subtype_and_stem(con):
    """@AC-cells_stage-19. The ending gives the class, the last vowel the subtype; no ending, no cells."""
    assert steps(con, "vA", "one", "fx2") == [("fx.c-one", "go", "classA/e")]
    assert form(con, "vC", "one", "fx2") == ("ne tokoko", "ne toko-ko")
    assert steps(con, "vC", "one", "fx2") == [("fx.c-one", "ko", "classA/o")]
    assert steps(con, "vD", "one", "fx2") == [("fx.c-one", "po", "classB/b")]
    assert q(con, "SELECT count(*), count(surface) FROM form WHERE lexeme_id = 'vE'") == [(22, 0)]


def test_a_slot_is_parts_in_order(con):
    """@AC-cells_stage-20. Stem, class cell, record value; each step under its namespace's rule."""
    assert form(con, "vA", "two", "fx2") == ("toketena", "toke-te-na")
    assert steps(con, "vA", "two", "fx2") == [("fx.c-two", "te", "classA/e"), ("fin.f-one", "na", None)]


def test_a_fixed_class_row(con):
    """@AC-cells_stage-21. The second part reads classB's row whatever the lexeme's class."""
    assert surface(con, "vA", "fixed") == "tokegone"
    assert steps(con, "vA", "fixed", "fx2")[1] == ("fx.c-two", "ne", "B")


def test_a_lexemes_own_row_overrides(con):
    """@AC-cells_stage-22. The override applies to the lexeme's own class parts only."""
    assert surface(con, "vB", "two") == "penkana"
    assert steps(con, "vB", "two", "fx2")[0] == ("fx.c-two", "ka", "lexical")
    assert surface(con, "vB", "fixed") == "pen.gone"
    assert surface(con, "vG", "two") == "teketena"


def test_a_slot_needs_its_defining_part(con):
    """@AC-cells_stage-23. Empty without the part; the candidates use the shape other rows give it."""
    assert surface(con, "vA", "need") == "tokekena"
    assert surface(con, "vD", "need") is None
    assert candidates(con, "vD", "need") == ["kopokena"]
    assert candidates(con, "vC", "need") == ["ne tokokena"]
    assert q(con, "SELECT s.rule, s.shape FROM scope_candidate_step s JOIN scope_candidate c "
                  "ON c.id = s.candidate_id JOIN form f ON f.id = c.form_id "
                  "WHERE f.lexeme_id = 'vD' AND f.lect = 'fx2' ORDER BY s.pos") == [
        ("fx.c-def", "ke"), ("fin.f-one", "na")]
    assert candidates(con, "vA", "need") == []


def test_a_cell_yields_to_its_rival(con):
    """@AC-cells_stage-24. Spelt like the earlier cell it is distinct from, it is empty."""
    assert surface(con, "vA", "same") is None and candidates(con, "vA", "same") == []


def test_a_computed_part(con):
    """@AC-cells_stage-25. The row is chosen by the shape of the part in brackets."""
    assert surface(con, "vA", "fn3") == "tokepa"
    assert steps(con, "vA", "fn3", "fx2") == [("fx.after", "pa", "after go")]
    assert steps(con, "vA", "fn", "fx2")[1] == ("fx.after", "na", "after te")
    assert surface(con, "vD", "fn2") == "kopone"            # no part to follow: the fallback
    assert steps(con, "vD", "fn2", "fx2") == [("fx.after", "ne", "classB/b")]


def test_a_stem_mode(con):
    """@AC-cells_stage-26. The stem is rewritten and the mode's step comes first."""
    assert form(con, "vA", "mode", "fx2") == ("tokeete", "tokee-te")
    assert steps(con, "vA", "mode", "fx2") == [("fx.c-mode", "fxlong", "classA/e"),
                                               ("fx.c-two", "te", "classA/e")]
    assert surface(con, "vD", "mode") == "kopone"


def test_alternants_are_not_cells(con):
    """@AC-cells_stage-27. Each distinct other shape, in order, with its own steps."""
    assert alternants(con, "vA", "two") == ["toketana", "toketona"]
    assert q(con, "SELECT a.segmented, a.key FROM form_alternant a JOIN form f ON f.id = a.form_id "
                  "WHERE f.lexeme_id = 'vA' AND f.slot = 'two' AND f.lect = 'fx2' AND a.ord = 0") == [
        ("toke-ta-na", "toketana")]
    assert steps(con, "vA", "two", "fx2", alt=2)[0] == ("fx.c-two", "to", "classA/e")
    assert alternants(con, "vA", "alt") == ["tokego", "toketo"]
    assert alternants(con, "vD", "two") == []
    assert q(con, "SELECT count(*) FROM form WHERE lexeme_id = 'vA' AND lect = 'fx2'") == [(13,)]


def test_a_headword_of_several_words(con):
    """@AC-cells_stage-28. The first word is carried in front, unchanged."""
    assert form(con, "vC", "two", "fx2") == ("ne tokotena", "ne toko-te-na")


def test_listed_variants(con):
    """@AC-cells_stage-29. One listed cell for each variant, with no steps."""
    assert q(con, "SELECT slot, surface, segmented, listed FROM form WHERE lexeme_id = 'vA' "
                  "AND lect = 'fx2' AND slot LIKE 'var-%' ORDER BY slot") == [
        ("var-1", "toke", "to-ke", 1), ("var-2", "tok", "tok", 1)]
    assert steps(con, "vA", "var-1", "fx2") == []


def test_a_form_of_another_lexeme_has_no_cells(con):
    """@AC-cells_stage-30. The derived row has none; the rejected derivation is an ordinary word."""
    assert q(con, "SELECT count(*) FROM form WHERE lexeme_id = 'vF'") == [(0,)]
    assert surface(con, "vG", "one") == "tekego"


def test_the_stage_counts(con):
    """@AC-cells_stage-31. cells_summary agrees with the tables."""
    got = dict(q(con, "SELECT key, value FROM cells_summary"))
    assert got["forms"] == q(con, "SELECT count(surface) FROM form")[0][0]
    assert got["empty"] == q(con, "SELECT count(*) FROM form WHERE surface IS NULL")[0][0]
    assert got["alternants"] == q(con, "SELECT count(*) FROM form_alternant")[0][0]
    assert got["candidates"] == q(con, "SELECT count(*) FROM scope_candidate")[0][0]
    assert got["closed"] == 0


def test_what_a_paradigm_makes_of_a_lexeme(con):
    """@AC-cells_stage-44. Stem, class and subtype or final key, kinds, and whether it is built."""
    row = lambda lid: q(con, "SELECT paradigm, stem, class, subtype, kinds, built, tier "   # noqa: E731
                             "FROM lexeme_paradigm WHERE lexeme_id = ?", lid)
    assert [r[1:4] + r[5:] for r in row("vA")] == [("toke", "classA", "e", 1, "fx-open")]
    assert [r[1:4] + r[5:] for r in row("vE")] == [("tepo", None, None, 1, "fx-open")]
    assert [r[5] for r in row("vF")] == [0] and [r[5] for r in row("vG")] == [1]
    assert row("nX") == []
    (name, stem, cls, sub, kinds, built, _), = row("n2")
    assert (stem, cls, sub, kinds, built) == ("peton", "n", None, "[]", 1)
    assert [r[4] for r in row("n3")] == ['["kpart"]']
    assert name != row("vA")[0][0]
    assert q(con, "SELECT count(*) FROM lexeme_paradigm") == q(
        con, "SELECT count(*) FROM (SELECT DISTINCT lexeme_id, paradigm FROM lexeme_paradigm)")


# --- stems with a final key, and the operations of a build -----------------------------------

def test_final_keys_and_rows_by_lect(con):
    """@AC-cells_stage-32. The row by final and lect, the row a row is named after, no key, no shape."""
    assert steps(con, "n1", "erg", "fx2") == [("case.c-erg", "ka", "a")]
    assert form(con, "n2", "erg", "fx3") == ("peton.ge", "peton-ge")
    assert steps(con, "n2", "erg", "fx3") == [("case.c-erg", "ge", "n_x")]
    assert steps(con, "n2", "abl", "fx3") == [("case.c-abl", "te", "n")]     # n_x doesn't state it
    assert q(con, "SELECT count(*), count(surface) FROM form WHERE lexeme_id = 'n6'") == [(56, 0)]
    assert surface(con, "n1", "loc") is None


def test_a_namespace_changes_the_stem(con):
    """@AC-cells_stage-33. One lect drops the stem's final grapheme before the shape."""
    assert form(con, "n2", "erg", "fx2") == ("petoto", "peto-to")
    assert form(con, "n2", "abl", "fx3") == ("petonte", "peton-te")


def test_literal_parts_and_shape_sets(con):
    """@AC-cells_stage-34. The part's own name as its shape; a set's first fitting row."""
    assert form(con, "n1", "cl", "fx2") == ("kanane", "kana-ne")
    assert steps(con, "n1", "cl", "fx2") == [("c.cl", "ne", None)]
    assert steps(con, "n1", "der", "fx2") == [("d.one", "pa", "a")]
    assert steps(con, "n2", "der", "fx2") == [("d.one", "te", "n")]
    assert steps(con, "n2", "der", "fx3") == [("d.one", "po", "n")]
    assert steps(con, "n1", "link", "fx2") == [("d.link", "nto", "after-a")]
    assert steps(con, "n2", "link", "fx2") == [("d.link", "to", None)]
    assert steps(con, "n1", "kin", "fx2") == [("d.kin", "te", "a")]         # the second part: the first has no shape
    assert steps(con, "n7", "kin", "fx3") == [("d.kin", "te", "a")]


def test_slot_scopes_and_candidates(con):
    """@AC-cells_stage-35. Outside a scope the cell is empty and the lifted form is a candidate."""
    assert surface(con, "n1", "der2") == "kanake"
    assert surface(con, "n2", "der2") is None and candidates(con, "n2", "der2") == ["petonke"]
    assert surface(con, "n2", "der3") == "petonko" and surface(con, "n1", "der3") is None
    assert surface(con, "n4", "cl2") == "gonage" and surface(con, "n1", "cl2") is None
    assert candidates(con, "n1", "cl2") == ["kanage"]
    assert steps(con, "n2", "clf", "fx2") == [("c.clf", "ko", "n")]
    assert surface(con, "n8", "clf") == "teganeko"


def test_cells_from_rows(con):
    """@AC-cells_stage-36. The row's cell under the operation's name and rule, by feature and lect."""
    assert form(con, "n2", "p-all", "fx2") == ("petonpe", "peton-pe")
    assert steps(con, "n2", "p-all", "fx2") == [("case.p-all", "pe", None)]
    assert surface(con, "n2", "p-all", "fx3") == "petonpe"
    assert surface(con, "n2", "p-abl2", "fx2") == "petonpo" and surface(con, "n2", "p-abl2", "fx3") is None
    assert surface(con, "n1", "p-all") is None and candidates(con, "n1", "p-all") == ["kanape"]


def test_a_kind_of_word(con):
    """@AC-cells_stage-37. Emptied groups with candidates, the kind's own rows, and a pattern."""
    assert surface(con, "n3", "bare") == "toka"
    assert surface(con, "n3", "der") is None and candidates(con, "n3", "der") == ["tokapa"]
    assert steps(con, "n3", "erg", "fx2") == [("pc.erg", "te", None)]
    assert surface(con, "n3", "abl") == "tokao"
    assert surface(con, "n3", "cl") == "tokane" and surface(con, "n3", "side") == "tokake"
    assert surface(con, "n3", "cl2") is None                 # its row doesn't fit, and still writes
    assert steps(con, "n3", "clf", "fx2") == [("c.clf", "go", "a")]
    assert surface(con, "n1", "erg") == "kanaka" and surface(con, "n1", "side") is None
    assert surface(con, "n4", "erg_cl") is None and surface(con, "n4", "erg_clf") == "gonakago"
    assert candidates(con, "n4", "erg_cl") == ["gonakane"]


def test_continuations(con):
    """@AC-cells_stage-38. The following slot's shape on the final of the form stood on."""
    assert form(con, "n1", "erg_cl", "fx2") == ("kanakane", "kana-ka-ne")
    assert steps(con, "n1", "erg_cl", "fx2") == [("case.c-erg", "ka", "a"), ("c.cl", "ne", None)]
    assert steps(con, "n1", "erg_clf", "fx2")[1] == ("c.clf", "go", "a")
    assert steps(con, "n1", "der_c-erg", "fx2")[1] == ("case.c-erg", "ka", "a")
    assert steps(con, "n1", "cl_der", "fx2")[1] == ("d.one", "po", "e")
    assert surface(con, "n1", "loc_cl") is None and candidates(con, "n1", "loc_cl") == []
    assert surface(con, "n10", "cl_cl2") == "natanege" and surface(con, "n1", "cl_cl2") is None
    assert surface(con, "n3", "erg_side") == "tokateke" and surface(con, "n1", "erg_side") is None
    assert surface(con, "n3", "abl_cl") is None            # the host-limited row froze the cell
    assert surface(con, "n3", "abl_side") == "tokaoke"     # this row names the host
    assert surface(con, "n7", "abl_cl") == "konatene"
    assert surface(con, "n1", "erg_cl2", "fx2") is None and surface(con, "n1", "erg_cl2", "fx3") == "kanakage"


def test_vetoes(con):
    """@AC-cells_stage-39. Reasons with their names filled in, continuations, and no candidates."""
    assert reason(con, "n8", "cl") == (None, "tegane fills it: tega plus cl")
    assert reason(con, "n8", "cl_der") == (None, "continues cl")
    assert reason(con, "n11", "cl") == (None, "ordered cl then side; pegake fills side")
    assert reason(con, "n9", "cl") == (None, "pega is not a host: a homograph")
    assert reason(con, "n1", "abl") == (None, "no abl here")
    assert reason(con, "n1", "abl_cl") == (None, "continues abl")
    assert reason(con, "n5", "bare") == (None, "tega- is bound")
    assert reason(con, "n5", "cl") == (None, "tega- is bound, so not this")
    assert candidates(con, "n1", "abl") == [] and candidates(con, "n5", "bare") == []
    assert reason(con, "n8", "cl2") == (None, None)        # no rule built it: nothing to veto
    assert surface(con, "n5", "erg") == "tegaka"


def test_a_listed_cell(con):
    """@AC-cells_stage-40. The bare form sits in the table's cell; an own cell is that lexeme's only."""
    assert q(con, "SELECT slot, surface, listed FROM form WHERE lexeme_id = 'n9' AND lect = 'fx2' "
                  "AND slot IN ('bare', 'loc') ORDER BY slot") == [("bare", None, 0), ("loc", "pega", 1)]
    assert surface(con, "n2", "own1") == "peton" and surface(con, "n2", "bare") is None
    assert q(con, "SELECT DISTINCT lexeme_id FROM form WHERE slot = 'own1'") == [("n2",)]
    assert surface(con, "n4", "bare") == "gona"


def test_alternant_operations(con):
    """@AC-cells_stage-41. Each other shape once, with no steps, and none on an empty cell."""
    assert alternants(con, "n2", "erg") == ["petogo"]
    assert steps(con, "n2", "erg", "fx2", alt=1) == []
    assert alternants(con, "n2", "der", "fx2") == ["petonpo"] and alternants(con, "n2", "der", "fx3") == ["petonte"]
    assert alternants(con, "n1", "der") == []
    assert alternants(con, "n2", "abl") == ["petoka"]
    assert alternants(con, "n1", "cl_clf") == ["kanano", "kananoo", "kananko"]
    assert alternants(con, "n8", "clf") == ["tegano", "teganoo"]
    assert alternants(con, "n1", "cl") == ["kanan"]
    assert alternants(con, "n1", "erg_cl") == ["kanakan"]
    assert q(con, "SELECT count(*) FROM form_alternant a JOIN form f ON f.id = a.form_id "
                  "WHERE f.surface IS NULL") == [(0,)]


def test_other_stems(con):
    """@AC-cells_stage-42. A second stem's shapes; the bare and listed cells left alone."""
    assert alternants(con, "n10", "erg", "fx2") == ["nato"] and alternants(con, "n10", "erg", "fx3") == ["nan.ge"]
    assert alternants(con, "n10", "bare") == ["nan"]
    assert alternants(con, "n7", "erg") == ["konoko"]
    assert alternants(con, "n3", "cl") == ["tokone", "tokan", "tokon"]
    assert alternants(con, "n3", "bare") == [] and alternants(con, "n7", "var-1") == []
    assert q(con, "SELECT slot, surface FROM form WHERE lexeme_id = 'n7' AND lect = 'fx2' "
                  "AND slot LIKE 'var-%' ORDER BY slot") == [("var-1", "kono"), ("var-2", "konn")]


BROKEN = [
    ("verb-slots.yaml", "parts: [own.c-one]}", "parts: [zzz.c-one]}", "no namespace"),
    ("verb-slots.yaml", "after(own.c-one)", "zzz(own.c-one)", "isn't a function"),
    ("fx-classes.yaml", "c-one: po", "c-one: p-o", "segment marker"),
    ("generation-fxv.yaml", "operation: variants", "operation: zzz", "isn't an operation"),
    ("lects/fx1/inflection.yaml", "when: {final: n}, drop", "when: {zzz: n}, drop", "isn't a condition"),
]


@pytest.mark.parametrize("name, old, new, said", BROKEN)
def test_a_mistake_stops_the_build(tmp_path, kit_schemas, name, old, new, said):
    """@AC-cells_stage-43. The build stops and the error names what is wrong."""
    files = {**LECT_FILES, **VERB_FILES}
    assert old in files[P + name]
    files[P + name] = files[P + name].replace(old, new)
    with pytest.raises(pipeline.BuildError, match=said):
        build(write(tmp_path / "fx-open", files))


def test_an_unknown_shape_set_stops_the_build(tmp_path, kit_schemas):
    """@AC-cells_stage-34. A slot naming a set the file doesn't define is an error."""
    files = {**NOUN_FILES, P + "noun-slots.yaml": N_SLOTS.replace("allomorph: set-kin", "allomorph: zzz")}
    with pytest.raises(pipeline.BuildError, match="shape set"):
        build(write(tmp_path / "fx-open", files))


def test_a_lect_without_graphemes_stops_the_build(tmp_path, kit_schemas):
    """@AC-cells_stage-2. A lect whose graphemes no sound file names can't be keyed."""
    files = {k: v for k, v in LECT_FILES.items() if "phonology" not in k}
    with pytest.raises(pipeline.BuildError, match="graphemes"):
        build(write(tmp_path / "fx-open", files))


def test_a_lects_own_register_is_recorded(con):
    """@AC-cells_stage-45. A row for each lexeme of the lect, under the lect's id, with the
    stem, the class where it has one, and its parts of speech."""
    assert q(con, "SELECT lexeme_id, stem, class, kinds, built FROM lexeme_paradigm "
                  "WHERE paradigm = 'fx1' AND lexeme_id IN ('fx1:kepo', 'fx1:toke') ORDER BY 1") == [
        ("fx1:kepo", "kepo", "classA", '["verb"]', 1), ("fx1:toke", "toke", None, '["nominal"]', 1)]
    assert q(con, "SELECT count(*) FROM lexeme_paradigm WHERE paradigm = 'fx1'") == q(
        con, "SELECT count(*) FROM lexeme WHERE lect = 'fx1'")


FOLD_LEXICON = """
words:
  - {lexeme_id: F1, headword: kote, part_of_speech: [noun], variants: [kotek, pano]}
  - {lexeme_id: F2, headword: kotek, part_of_speech: [noun]}
  - {lexeme_id: F3, headword: pano, part_of_speech: [noun]}
  - {lexeme_id: F4, headword: teko, part_of_speech: [noun], variants: [tekok]}
  - {lexeme_id: F5, headword: tekok, part_of_speech: [noun], variants: [teko]}
"""
FOLD_GEN = """
paradigm: fx-fold
lexemes: {file: paradigm/lexicon-fxf.yaml%s}
lects: {field: model, value: fx-main}
orthography: {file: paradigm/orthography.yaml}
namespaces:
  lit: {literal: true, rule: "fx.{slot}"}
build:
  - {operation: slots, table: noun_slots, parts: needed}
"""
FOLD_FILES = {
    P + "lects.yaml": LECTS, P + "orthography.yaml": ORTHOGRAPHY, P + "lexicon-fxf.yaml": FOLD_LEXICON,
    P + "noun-slots.yaml": "noun_slots:\n  - {name: one, parts: [lit.pe]}\n",
}


@pytest.mark.parametrize("setting, built", [
    (", fold_variants: {strip: ['k$']}", {"F1": 1, "F2": 0, "F3": 1, "F4": 1, "F5": 1}),
    (", fold_variants: {}", {"F1": 1, "F2": 1, "F3": 1, "F4": 1, "F5": 1}),
    ("", {"F1": 1, "F2": 1, "F3": 1, "F4": 1, "F5": 1})])
def test_a_listed_variant_is_folded_into_its_lexeme(tmp_path, setting, built):
    """@AC-cells_stage-46. One stem by the file's comparison: no cells and marked not built;
    another stem, a pair that list each other, and a file with no setting keep their cells."""
    store = write(tmp_path / "fx-open", {**FOLD_FILES, P + "generation-fxf.yaml": FOLD_GEN % setting})
    build(store)
    c = db.connect_ro(store)
    assert dict(q(c, "SELECT lexeme_id, built FROM lexeme_paradigm")) == built
    assert {r[0] for r in q(c, "SELECT DISTINCT lexeme_id FROM form")} == {k for k, v in built.items() if v}
    c.close()


def test_a_generation_file_composes_under_layering(tmp_path, kit_schemas):
    """@AC-cells_stage-47. A higher tier adds to a generation file; the cells are unchanged,
    and no operation carries a key the layering reserves."""
    from lectkit import layers, yamlio
    files = {**LECT_FILES, **VERB_FILES, **NOUN_FILES}
    write(tmp_path / "fx-a", files)
    write(tmp_path / "fx-inner", {P + "generation-fxn.yaml": "allomorphs:\n  fx-added: {rows: []}\n"})
    (tmp_path / "fx-tiers.yaml").write_text(REGISTER, encoding="utf-8")
    reg = tiers.load(tmp_path / "fx-tiers.yaml")
    cells_of = {}
    for audience in ("fx-a", "fx-inner"):
        pipeline.build(reg, audience, STAGES)
        c = db.connect_ro(tmp_path / audience)
        cells_of[audience] = q(c, "SELECT lexeme_id, slot, lect, surface FROM form ORDER BY 1, 2, 3")
        c.close()
    assert cells_of["fx-a"] and cells_of["fx-a"] == cells_of["fx-inner"]

    def keys(node):
        if isinstance(node, dict):
            yield from node
            for v in node.values():
                yield from keys(v)
        elif isinstance(node, list):
            for v in node:
                yield from keys(v)
    for rel, text in files.items():
        if "generation-" in rel:
            assert layers.REPLACES not in set(keys(yamlio.load(text)))


def test_a_build_asked_for_some_lexemes(con, tmp_path, kit_schemas):
    """@AC-cells_stage-48. Asked for two lexemes, the stages build their cells only, each as
    the full build has it; asked for none in particular, they build every cell as before."""
    store = write(tmp_path / "fx-open", {**LECT_FILES, **VERB_FILES, **NOUN_FILES})
    reg, audience = pipeline.single_store(store)
    wanted = ("fx1:toke", "vA")
    cell = ("SELECT f.lexeme_id, f.slot, f.lect, f.surface, f.segmented, f.key, f.reason, f.listed, "
            "f.paradigm, f.tier FROM form f WHERE f.lexeme_id IN (?, ?) ORDER BY 1, 2, 3")
    step = ("SELECT f.lexeme_id, f.slot, f.lect, s.alt, s.pos, s.rule, s.shape, s.env, s.tier "
            "FROM form_step s JOIN form f ON f.id = s.form_id WHERE f.lexeme_id IN (?, ?) "
            "ORDER BY 1, 2, 3, 4, 5")
    alt = ("SELECT f.lexeme_id, f.slot, f.lect, a.ord, a.surface, a.segmented, a.key, a.tier "
           "FROM form_alternant a JOIN form f ON f.id = a.form_id WHERE f.lexeme_id IN (?, ?) "
           "ORDER BY 1, 2, 3, 4")
    made = "SELECT * FROM lexeme_paradigm WHERE lexeme_id IN (?, ?) ORDER BY 1, 2"
    with pipeline.scratch(reg, audience, STAGES, lexemes=frozenset(wanted)) as some:
        for sql in (cell, step, alt, made):
            assert q(some, sql, *wanted) == q(con, sql, *wanted) and q(con, sql, *wanted)
        assert {r[0] for r in q(some, "SELECT DISTINCT lexeme_id FROM form")} == set(wanted)
        assert {r[0] for r in q(some, "SELECT DISTINCT lexeme_id FROM lexeme_paradigm")} == set(wanted)
        assert q(some, "SELECT count(*) FROM form_step s JOIN form f ON f.id = s.form_id "
                       "WHERE f.lexeme_id NOT IN (?, ?)", *wanted) == [(0,)]
    with pipeline.scratch(reg, audience, STAGES) as every:
        for table in ("form", "form_step", "form_alternant", "scope_candidate", "lexeme_paradigm",
                      "cells_summary"):
            assert q(every, f"SELECT * FROM {table}") == q(con, f"SELECT * FROM {table}")
        by_paradigm, by_lect = cells.matchers(every)
        assert sorted(by_paradigm) == ["fx-nouns", "fx-verbs"] and sorted(by_lect) == ["fx1"]
        assert form_key(by_lect["fx1"], "TOKE-KO") == "tokeko"
    assert not (store / "data").exists()                  # a scratch build writes no store


MARK_FILES = {
    P + "lects.yaml": "lects:\n  - {id: fx1, name: Lect One, model: lects/fx1}\n",
    P + "lects/fx1/phonology.yaml": "lect: fx1\northography: {graphemes: [p, k, e, é, o]}\nvowels: [e, é, o]\n",
    P + "lects/fx1/lexicon.yaml": "lect: fx1\nwords:\n  - {id: 'fx1:pe', headword: pé, pos: nominal}\n",
    P + "lects/fx1/inflection.yaml": "lect: fx1\nslots:\n  - {id: s-one, pos: nominal, allomorphs: [{form: ko}]}\n",
}
MARK_ORTHOGRAPHY = ("graphemes:\n  - {grapheme: p}\n  - {grapheme: k}\n  - {grapheme: e}\n"
                    "  - {grapheme: é}\n  - {grapheme: o}\nfold: {marks: false}\n")


@pytest.mark.parametrize("orthography, key", [(MARK_ORTHOGRAPHY, "péko"), (None, "peko")])
def test_a_lects_cells_are_keyed_under_the_store_fold(tmp_path, orthography, key):
    """@AC-cells_stage-49. With the store's orthography folding no marks, the cell's key keeps
    é, as the join's own key of that spelling does; the reported matcher folds the same way;
    with no orthography file the default fold takes the mark off."""
    import unicodedata
    files = dict(MARK_FILES)
    if orthography:
        files[P + "orthography.yaml"] = orthography
    store = write(tmp_path / "fx-open", files)
    build(store)
    c = db.connect_ro(store)
    try:
        got = q(c, "SELECT key FROM form WHERE lexeme_id = 'fx1:pe' AND slot = 's-one'")
        assert [unicodedata.normalize("NFC", k) for (k,) in got] == [key]
        _, by_lect = cells.matchers(c)
        assert unicodedata.normalize("NFC", form_key(by_lect["fx1"], "péko")) == key
    finally:
        c.close()


def test_a_lects_slot_cells_name_the_lect(con):
    """@AC-cells_stage-50. Slot cells and their stacked cells name the lect, the paradigm
    lexeme_paradigm files the word under; templates keep their names; tables carry none."""
    assert q(con, "SELECT DISTINCT paradigm FROM form WHERE lexeme_id = 'fx1:toke' AND slot = 's-one'") == [
        ("fx1",)]
    stacked = q(con, "SELECT DISTINCT paradigm FROM form WHERE lect = 'fx1' AND slot LIKE 's-%+%' "
                     "AND lexeme_id NOT LIKE 'fx1:tab-%' AND lexeme_id IN (SELECT lexeme_id FROM lexeme_paradigm)")
    assert ("fx1",) in stacked
    assert q(con, "SELECT DISTINCT paradigm FROM form WHERE lexeme_id = 'fx1:toke' AND slot = 's-zero+s-cl1'") == [
        ("t-nom",)]
    assert q(con, "SELECT DISTINCT paradigm FROM form WHERE lexeme_id = 'fx1:tab-one' OR "
                  "lexeme_id LIKE 'fx1:tab-one.%' AND slot LIKE 'table:%'") == [(None,)]
    filed = {r[0] for r in q(con, "SELECT lexeme_id FROM lexeme_paradigm WHERE paradigm = 'fx1'")}
    built = {r[0] for r in q(con, "SELECT DISTINCT lexeme_id FROM form WHERE paradigm = 'fx1'")}
    assert built and built <= filed

