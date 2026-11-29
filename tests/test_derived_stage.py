"""Tests for the derived stage, on abstract fixture stores (tier ids fx-*, lects fx1 to fx3,
made-up stems and shapes). The corpus tables are filled by a fixture stage, so the tests
don't depend on any corpus reader."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import db, pipeline, tiers  # noqa: E402
from lectkit.stages import cells, derived, join, model  # noqa: E402

P = "paradigm/"
LECTS = ("lects:\n  - {id: fx1, model: lects/fx1}\n  - {id: fx2, model: fx-main}\n"
         "  - {id: fx3, model: fx-main}\n")
ORTHOGRAPHY = """
graphemes:
  - {grapheme: a, kind: vowel}
  - {grapheme: e, kind: vowel}
  - {grapheme: o, kind: vowel}
  - {grapheme: k, kind: consonant}
  - {grapheme: t, kind: consonant}
  - {grapheme: p, kind: consonant}
  - {grapheme: n, kind: consonant}
  - {grapheme: g, kind: consonant}
  - {grapheme: ng, kind: consonant}
break_marker: "."
segment_markers: ["-", "."]
"""
LEXICON = """
words:
  - lexeme_id: A
    headword: pano
    gloss: run
    senses: [move fast, Run]
    part_of_speech: [verb]
    variants: [pane]
    language: {fx2: 'yes', fx3: 'yes'}
  - {lexeme_id: B, headword: kena, part_of_speech: [verb], language: {fx2: no-more, fx3: unsure}}
  - {lexeme_id: C, headword: tepa, part_of_speech: [verb]}
  - lexeme_id: D
    headword: panot
    part_of_speech: [verb]
    derived_from: {lexeme: A, slot: ta}
    language: {fx2: 'yes'}
  - {lexeme_id: E, headword: kopa, part_of_speech: [verb]}
  - {lexeme_id: F, headword: kopo, part_of_speech: [verb]}
  - {lexeme_id: G1, headword: goke, part_of_speech: [verb]}
  - {lexeme_id: G2, headword: gokeg, part_of_speech: [verb]}
  - {lexeme_id: H, headword: tepag-o, part_of_speech: [verb]}
  - {lexeme_id: T, headword: te, part_of_speech: [verb]}
  - {lexeme_id: S, headword: teko-na, part_of_speech: [verb]}
  - {lexeme_id: K, headword: kanto, part_of_speech: [verb]}
  - {lexeme_id: K2, headword: ken, part_of_speech: [verb]}
  - {lexeme_id: K3, headword: toka, part_of_speech: [verb]}
  - {lexeme_id: X, headword: ana, part_of_speech: [verb], fx_subclass: AUXK}
  - {lexeme_id: M, headword: neko, part_of_speech: [verb]}
  - {lexeme_id: Z, headword: ega, part_of_speech: [state]}
  - {lexeme_id: Y, headword: oko, part_of_speech: [thing]}
  - {lexeme_id: R, headword: tono, part_of_speech: [verb]}
  - {lexeme_id: N, headword: nopa, part_of_speech: [verb]}
  - {lexeme_id: V1, headword: goto, part_of_speech: [verb]}
"""
N_LEXICON = """
words:
  - {lexeme_id: N1, headword: gota, part_of_speech: [noun]}
  - {lexeme_id: N2, headword: ne ga, part_of_speech: [noun]}
"""
LECT_LEXICON = "lect: fx1\nwords:\n  - {id: 'fx1:ota', headword: ota, pos: nominal}\n"
SLOTS = """
verb_slots:
  - {name: one, parts: [lit.go], lexemes: [A, B, C, G1, X, Z, Y]}
  - {name: ta, parts: [lit.ta], lexemes: [A, M]}
  - {name: t_a, parts: [lit.t, lit.a], lexemes: [M]}
  - {name: o, parts: [lit.o], lexemes: [G2]}
  - {name: ko, parts: [lit.ko], lexemes: [T]}
  - {name: lx, parts: [lit.xx], allomorph: by-lect, lexemes: [E, F]}
"""
N_SLOTS = """
noun_slots:
  - {name: nn, parts: [lit.pe], lexemes: [N1]}
  - {name: bare, parts: [], lexemes: [N2]}
"""
GEN = """
paradigm: fx-verbs
lexemes: {file: paradigm/lexicon-fxd.yaml}
lects: {field: model, value: fx-main}
orthography: {file: paradigm/orthography.yaml}
namespaces:
  lit: {literal: true, rule: "fx.{slot}"}
allomorphs:
  by-lect:
    rows:
      - {when: {lect: fx2}, shape: te}
build:
  - {operation: slots, table: verb_slots, parts: needed}
  - {operation: alternant, tails: [paradigm/fx-rules.yaml, tails], fields: {cells_end: ends, from: shape, to: alt}}
"""
N_GEN = """
paradigm: fx-nouns
lexemes: {file: paradigm/lexicon-fxn.yaml}
lects: {field: model, value: fx-main}
orthography: {file: paradigm/orthography.yaml}
namespaces:
  lit: {literal: true, rule: "fx.{slot}"}
build:
  - {operation: slots, table: noun_slots, parts: needed}
"""
SYLLABIFIER = """
digraphs: [ng]
vowels: [a, e, o]
consonants: [k, t, p, n, g]
division:
  onset: 1
  closing:
    - {coda: [n], after: [e]}
  prefixes: [eka]
"""
SOUNDS = """
segments:
  a: {type: vowel, phonemic: a, phonetic: A}
  e: {type: vowel, phonemic: e, phonetic: E}
  o: {type: vowel, phonemic: o, phonetic: O}
  k: {type: consonant, phonemic: k, phonetic: k}
  t: {type: consonant, phonemic: t, phonetic: t}
  p: {type: consonant, phonemic: p, phonetic: p}
  n: {type: consonant, phonemic: n, phonetic: n}
  ng: {type: consonant, phonemic: N, phonetic: N}
resolutions:
  - {id: r-n, when: {segment: n, followed_by: [t]}, becomes: ng}
allophony:
  - {id: on-rule, segment: p, becomes: b, default: on, environment: {between_vowels: true}}
  - {id: l-rule, segment: a, becomes: '1', default: on, environment: {left: [k]}}
  - {id: off-rule, segment: [o], becomes: U, default: off, environment: {word_final: true}}
  - {id: rc-rule, segment: e, becomes: '2', default: off, environment: {right: [n], right_is_coda: true}}
  - {id: syl-rule, segment: a, becomes: '3', default: off, environment: {syllable: second}}
  - id: pos-rule
    segment: [k, t]
    becomes: {k: K, t: T}
    default: off
    environment: {position: word_initial}
suprasegmentals: {syllable_break: "|"}
"""
CONSTRUCTIONS = """
operators:
  - id: op-aux
    words: {pos: verb}
    undecided_beside: {pos: state}
    dependent: {subclass: AUXK, cell: [one]}
    head: {final: [lit.ta]}
  - {id: op-other, dependent: {labels: [fx-x]}, head: {labels: [fx-y]}}
constructions:
  - {id: cx-one, licence: {lexeme: A}}
  - {id: cx-two, licence: {lexeme: [A, D]}}
  - {id: cx-three, licence: {cell: [one]}}
  - {id: cx-none}
"""
SETTINGS = """
attestation: {claiming: ['yes'], withdrawing: [no-more]}
sources: {methods: [glosser]}
boundaries: {minimum_stem: 3}
evidence: {minimum_root: 3, bare_root: [fx-nouns]}
unaccounted: {minimum_length: 4, rounds: 2, minimum_root: 3, suffixes: [ne]}
phonology_examples: {per_rule: 2, per_phoneme: 1}
constructions: {subclass: fx_subclass}
"""
SEARCH = ("{construction: cx-one, lexeme: A, lect: fx3, status: unattested, author: fx-person, "
          "scope: every fx document, date: 2000-01-01}")
FILES = {
    P + "lects.yaml": LECTS, P + "orthography.yaml": ORTHOGRAPHY, P + "lexicon-fxd.yaml": LEXICON,
    P + "lexicon-fxn.yaml": N_LEXICON, P + "lects/fx1/lexicon.yaml": LECT_LEXICON,
    P + "verb-slots.yaml": SLOTS, P + "noun-slots.yaml": N_SLOTS,
    P + "generation-fxd.yaml": GEN, P + "generation-fxn.yaml": N_GEN,
    P + "fx-rules.yaml": "tails:\n  - {ends: one, shape: go, alt: ga}\n",
    P + "suffix-allomorphs.yaml": "suffixes:\n  - {surface: ge}\n",
    P + "syllabifier.yaml": SYLLABIFIER, P + "fx-sounds.yaml": SOUNDS,
    P + "constructions.yaml": CONSTRUCTIONS,
    ".lectkit/formats.yaml": ("files:\n  - {path: paradigm/fx-rules.yaml, format: case-tables}\n"
                              "  - {path: paradigm/syllabifier.yaml, format: syllabifier}\n"
                              "  - {path: paradigm/fx-sounds.yaml, format: phonology}\n"),
    ".lectkit/derived.yaml": SETTINGS,
    ".lectkit/frame_searches.yaml": f"searches:\n  - {SEARCH}\n",
}

# The corpus, as the fixture stage writes it. Document 1 attests and is of a work; 2 doesn't.
# Utterances: (id, document, lect, speaker).
UTTERANCES = [(1, 1, "fx2", "sp1"), (2, 1, "fx3", "sp2"), (3, 1, None, None), (4, 2, "fx2", "sp1"),
              (6, 1, "fx2", "sp1"), (10, 2, "fx2", None), (11, 2, "fx2", None), (12, 2, "fx2", None),
              (13, 2, "fx2", None), (14, 2, "fx2", None), (15, 2, "fx2", None), (16, 2, "fx2", None),
              (17, 2, "fx2", None)]
# Tokens: (utterance, key, status, lexeme, lexeme form, lexeme gloss).
TOKENS = [
    (1, "panogo", None, "A", None, "sprint"), (1, "panota", None, "A", None, "RUN"),
    (6, "panogo", None, "A", None, "dash"), (4, "panogo", None, None, None, None),
    (1, "tepago", None, "zz", "zzz", "burn"), (1, "kenaga", None, None, None, None),
    (1, "kopate", None, None, None, None), (2, "kopate", None, None, None, None),
    (3, "kopate", None, None, None, None), (1, "kopate", "unresolved", None, None, None),
    (2, "kopote", None, None, None, None),
    (1, "pano", None, None, None, None), (1, "pane", None, None, None, None),
    (1, "kena", None, None, None, None), (1, "tepa", None, None, None, None),
    (1, "kanto", None, None, None, None), (1, "ken", None, None, None, None),
    (1, "toka", None, None, None, None), (1, "ega", None, None, None, None),
    (1, "ota", None, None, None, None),
    (1, "kokoko", None, None, None, None), (2, "kokoko", None, None, None, None),
    (1, "kantopa", None, None, None, None), (1, "tangpa", None, None, None, None),
    (1, "keno", None, None, None, None), (1, "kano", None, None, None, None),
    (1, "ton.go", None, None, None, None), (1, "ekatopa", None, None, None, None),
    (1, "eka", None, None, None, None),
    (1, "panogene", None, None, None, None), (1, "panogenege", None, None, None, None),
    (1, "tege", None, None, None, None), (1, "kok", None, None, None, None),
    (1, "panoko", None, None, None, None),
    (1, "tonoke", None, None, None, None), (1, "goto", None, None, None, None),
    (1, "gota", None, None, None, None),
    (10, "anago", None, None, None, None), (10, "panota", None, None, None, None),
    (11, "anago", None, None, None, None), (11, "panogo", None, None, None, None),
    (12, "anago", None, None, None, None), (12, "nekota", None, None, None, None),
    (13, "anago", None, None, None, None),
    (14, "anago", None, None, None, None), (14, "panota", None, None, None, None),
    (14, "nekota", None, None, None, None),
    (15, "anago", None, None, None, None), (15, "pano", None, "A", None, None),
    (16, "anago", None, None, None, None), (16, "panota", None, None, None, None),
    (16, "egago", None, None, None, None),
    (17, "anago", None, None, None, None), (17, "okogo", None, None, None, None),
    (1, "panoge", None, None, None, None), (1, "nk", None, None, None, None),
]

CORPUS_SCHEMA = """
CREATE TABLE document (id INTEGER PRIMARY KEY, path TEXT, attests INTEGER, work TEXT,
    rule TEXT, tier TEXT NOT NULL);
CREATE TABLE utterance (id INTEGER PRIMARY KEY, document_id INTEGER, lect TEXT, project_lect TEXT,
    translation TEXT, speaker_id TEXT, tier TEXT NOT NULL);
CREATE TABLE token (id INTEGER PRIMARY KEY, utterance_id INTEGER, ord INTEGER, written TEXT,
    key TEXT, alternates TEXT, status TEXT, lexeme TEXT, lexeme_source TEXT, lexeme_form TEXT,
    lexeme_gloss TEXT, mark TEXT, tier TEXT NOT NULL);
CREATE TABLE role_analysis (id INTEGER PRIMARY KEY, utterance_id INTEGER, key TEXT, slot TEXT,
    lexeme TEXT, role TEXT, tier TEXT NOT NULL);
"""


def corpus_stage(tier: str, more=None) -> pipeline.Stage:
    def run(ctx):
        ctx.con.executemany("INSERT INTO document VALUES (?, ?, ?, ?, NULL, ?)", [
            (1, "corpus/fx-a.md", 1, "fx-work", tier), (2, "corpus/fx-b.md", 0, None, tier)])
        if more:
            more(ctx.con, tier)
        ctx.con.executemany("INSERT INTO utterance VALUES (?, ?, ?, NULL, NULL, ?, ?)",
                            [(*u, tier) for u in UTTERANCES])
        ctx.con.executemany(
            "INSERT INTO token VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, NULL, ?)",
            [(i, u, i, k, k, st, lx, "layer" if lx else None, f, g, tier)
             for i, (u, k, st, lx, f, g) in enumerate(TOKENS, 1)])
    return pipeline.Stage("fx-corpus", CORPUS_SCHEMA, run)


def write(store: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        f = store / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    return store


def build(store: Path, extra=(), more=None) -> None:
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [corpus_stage("fx-open", more), model.STAGE, cells.STAGE,
                                   join.STAGE, *extra, derived.STAGE])


def q(con, sql: str, *args) -> list[tuple]:
    return [tuple(r) for r in con.execute(sql, args)]


def built(tmp_path, changes: dict[str, str | None], more=None):
    """A store with some files changed or left out (None), built and opened. `more` adds
    rows to the fixture corpus."""
    files = {**FILES, **changes}
    store = write(tmp_path / "fx-open", {k: v for k, v in files.items() if v is not None})
    build(store, more=more)
    return db.connect_ro(store)


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    store = write(tmp_path_factory.mktemp("stores") / "fx-open", FILES)
    build(store)
    c = db.connect_ro(store)
    yield c
    c.close()


@pytest.fixture(scope="module")
def bare(tmp_path_factory):
    """The corpus alone: no model, no settings."""
    store = tmp_path_factory.mktemp("bare") / "fx-open"
    store.mkdir()
    build(store)
    c = db.connect_ro(store)
    yield c
    c.close()


@pytest.fixture(scope="module")
def unset(tmp_path_factory):
    """The whole model, and no settings or searches."""
    files = {k: v for k, v in FILES.items() if "derived" not in k and "searches" not in k}
    store = write(tmp_path_factory.mktemp("unset") / "fx-open", files)
    build(store)
    c = db.connect_ro(store)
    yield c
    c.close()


def att(con, lexeme: str, lect: str):
    rows = q(con, "SELECT claim, claimed, attested, cells, tokens, elsewhere, utterance_id "
                  "FROM lexeme_attestation WHERE lexeme_id = ? AND lect = ?", lexeme, lect)
    return rows[0] if rows else None


def syl(con, word: str):
    return q(con, "SELECT syllables FROM syllabification WHERE word = ?", word)[0][0]


def hyphenated(con, word: str):
    return q(con, "SELECT hyphenated, hyphen_source FROM syllabification WHERE word = ?", word)[0]


def examples(con, context: str, key: str) -> list[str]:
    return [r[0] for r in q(con, "SELECT word FROM phon_example WHERE context = ? AND key = ? "
                                 "ORDER BY length(word), word", context, key)]


def example(con, context: str, key: str, word: str) -> tuple:
    return q(con, "SELECT syllables, phonemic, phonetic, rules_applied FROM phon_example "
                  "WHERE context = ? AND key = ? AND word = ?", context, key, word)[0]


def verdict(con, utterance: int) -> list[tuple]:
    return q(con, "SELECT construction_id, test, verdict, reason, head, cells "
                  "FROM construction_verdict WHERE utterance_id = ?", utterance)


def summary(con, lexeme: str) -> tuple:
    return q(con, "SELECT paradigm, cells, built, attested, lects, evidence, root "
                  "FROM lexeme_summary WHERE lexeme_id = ?", lexeme)[0]


# --- a lexeme in each lect -------------------------------------------------------------------

def test_attestation_from_attested_cells(con):
    """@AC-derived_stage-1. Two cells and three tokens in fx2, the first cell's utterance; none in fx3."""
    assert att(con, "A", "fx2") == ("yes", 1, 1, 2, 3, 0, 1)
    assert att(con, "A", "fx3")[:4] == ("yes", 1, 0, 0)


def test_a_lect_the_register_doesnt_name(con):
    """@AC-derived_stage-2. No claim, and attested all the same."""
    assert att(con, "C", "fx2") == (None, 0, 1, 1, 1, 0, 1)


def test_the_store_says_which_statuses_claim(con, unset):
    """@AC-derived_stage-3. Claimed, withdrawn, neither; with no settings nothing claims."""
    assert att(con, "A", "fx2")[:2] == ("yes", 1)
    assert att(con, "B", "fx2")[:2] == ("no-more", -1)
    assert att(con, "B", "fx3")[:2] == ("unsure", 0)
    assert att(unset, "A", "fx2")[:2] == ("yes", 0)


def test_a_form_of_another_lexeme(con):
    """@AC-derived_stage-4. The base's cell in the named slot attests it, by the same utterance."""
    assert att(con, "D", "fx2") == ("yes", 1, 1, 1, 1, 0, 1)
    assert att(con, "D", "fx3") is None


def test_tokens_in_another_lect(con):
    """@AC-derived_stage-5. Counted as elsewhere, and no attestation."""
    assert att(con, "A", "fx3")[2:6] == (0, 0, 0, 3)
    assert att(con, "F", "fx2") == (None, 0, 0, 0, 0, 1, None)


# --- meanings and sources --------------------------------------------------------------------

def test_meanings_register_first_then_recorded(con):
    """@AC-derived_stage-6. Gloss, senses, then recorded glosses in spelling order; no case twin."""
    assert q(con, "SELECT ord, gloss, basis, utterance_id, lect FROM lexeme_meaning "
                  "WHERE lexeme_id = 'A' ORDER BY ord") == [
        (0, "run", "register", None, None), (1, "move fast", "register", None, None),
        (2, "dash", "recorded", 6, "fx2"), (3, "sprint", "recorded", 1, "fx2")]


def test_the_store_caps_meanings(tmp_path):
    """@AC-derived_stage-7. The first two only."""
    c = built(tmp_path, {".lectkit/derived.yaml": SETTINGS + "meanings: {maximum: 2}\n"})
    assert q(c, "SELECT gloss FROM lexeme_meaning WHERE lexeme_id = 'A' ORDER BY ord") == [
        ("run",), ("move fast",)]
    c.close()


def test_a_gloss_on_a_token_resolved_otherwise(con):
    """@AC-derived_stage-8. The identification named nothing, so its gloss is no meaning."""
    assert q(con, "SELECT lexeme_id, method FROM token_resolution WHERE token_id = 5") == [
        ("C", "unique_surface")]
    assert q(con, "SELECT count(*) FROM lexeme_meaning WHERE lexeme_id = 'C'") == [(0,)]


def test_sources_are_attesting_documents(con):
    """@AC-derived_stage-9. One document, its three tokens, its speaker and work; not document 2."""
    assert q(con, "SELECT documents, tokens, works, speakers FROM lexeme_source "
                  "WHERE lexeme_id = 'A'") == [(1, 3, '["fx-work"]', '["sp1"]')]


def test_the_store_says_which_grounds_are_credited(con, unset):
    """@AC-derived_stage-10. A lexeme resolved only by spelling has no row; with no settings it has."""
    assert q(con, "SELECT count(*) FROM lexeme_source WHERE lexeme_id = 'C'") == [(0,)]
    assert q(unset, "SELECT documents, tokens FROM lexeme_source WHERE lexeme_id = 'C'") == [(1, 1)]


# --- shapes ----------------------------------------------------------------------------------

def test_a_shape_in_each_lect(con):
    """@AC-derived_stage-11. A row for each lect and one for none; the set-aside token isn't counted."""
    assert q(con, "SELECT lect, occurrences FROM shape WHERE key = 'kopate' ORDER BY lect") == [
        (None, 1), ("fx2", 1), ("fx3", 1)]


def test_what_a_shape_says(con):
    """@AC-derived_stage-12. Predicted by lect, by an alternant, a headword, a variant, resolved."""
    shape = lambda key, lect: q(con, "SELECT predicted, is_headword, resolved FROM shape "   # noqa: E731
                                     "WHERE key = ? AND lect IS ?", key, lect)[0]
    assert shape("kopate", "fx2") == (1, 0, 1)
    assert shape("kopate", "fx3") == (0, 0, 1)
    assert shape("kopate", None) == (1, 0, 1)
    assert shape("kenaga", "fx2") == (1, 0, 1)
    assert shape("kena", "fx2") == (0, 1, 0)
    assert shape("pane", "fx2") == (0, 1, 0)
    assert shape("kokoko", "fx2") == (0, 0, 0)


# --- syllables and boundaries ----------------------------------------------------------------

def test_syllables_from_the_syllabifier_data(con):
    """@AC-derived_stage-13. Recorded and predicted words; a cluster is split, a digraph never."""
    assert syl(con, "panogo") == "pa-no-go"
    assert syl(con, "kantopa") == "kan-to-pa"
    assert syl(con, "tangpa") == "tang-pa"
    assert syl(con, "nk") == "nk"
    assert q(con, "SELECT count(*) FROM syllabification") == q(
        con, "SELECT count(*) FROM (SELECT key FROM token UNION SELECT surface FROM form "
             "WHERE surface IS NOT NULL)")


def test_the_division_rule_is_the_stores(tmp_path):
    """@AC-derived_stage-14. Two consonants open the next syllable."""
    c = built(tmp_path, {P + "syllabifier.yaml": SYLLABIFIER.replace("onset: 1", "onset: 2")})
    assert syl(c, "kantopa") == "ka-nto-pa"
    c.close()


def test_a_closing_consonant(con):
    """@AC-derived_stage-15. After the named vowel it stays; after another it opens the next."""
    assert syl(con, "keno") == "ken-o"
    assert syl(con, "kano") == "ka-no"


def test_a_listed_prefix(con):
    """@AC-derived_stage-16. Split off whole from a longer word; alone it is divided as any word."""
    assert syl(con, "ekatopa") == "eka-to-pa"
    assert syl(con, "eka") == "e-ka"


def test_the_break_marker_survives(con):
    """@AC-derived_stage-17. Kept in front of the second letter, which never joins the first."""
    assert syl(con, "ton.go") == "ton-.go"


def test_no_syllabifier_no_syllables(bare):
    """@AC-derived_stage-18. The words are there, undivided."""
    assert q(bare, "SELECT syllables, hyphenated FROM syllabification WHERE word = 'panogo'") == [
        (None, None)]


def test_boundaries_from_the_cells(con):
    """@AC-derived_stage-19. One analysis is taken; two cells, or a cell and a headword, give none."""
    assert hyphenated(con, "panogo") == ("pano-go", "paradigm")
    assert hyphenated(con, "gokego") == (None, None)
    assert hyphenated(con, "tepago") == (None, None)
    assert hyphenated(con, "kokoko") == (None, None)
    assert hyphenated(con, "ota") == ("ota", "paradigm")     # one lect's own register, unrivalled


def test_a_headwords_stem_competes(con, unset):
    """@AC-derived_stage-20. The stem of a headword with a boundary rivals the cell spelt the same."""
    assert hyphenated(con, "teko") == (None, None)
    assert hyphenated(con, "panota") == ("pano-ta", "paradigm")
    assert hyphenated(unset, "teko") == (None, None)


# --- sound examples --------------------------------------------------------------------------

def test_a_word_is_transcribed(con):
    """@AC-derived_stage-21. The resolution in the phonemic form; a default rule and the break."""
    assert example(con, "phoneme", "ng", "kanto") == ("kan-to", "/kaNto/", "[k1N|tO]", '["l-rule"]')
    assert example(con, "rule", "on-rule", "tepa") == ("te-pa", "/tepa/", "[tE|bA]", '["on-rule"]')


def test_examples_are_the_shortest_headwords(con):
    """@AC-derived_stage-22. Capped, shortest first; never a lect's own word, a phrase or a non-word."""
    assert examples(con, "rule", "pos-rule") == ["ken", "kena"]
    assert examples(con, "phoneme", "k") == ["ken"]
    assert q(con, "SELECT max(n) FROM (SELECT count(*) n FROM phon_example WHERE context = 'phoneme' "
                  "GROUP BY key)") == [(1,)]
    words = {r[0] for r in q(con, "SELECT DISTINCT word FROM phon_example")}
    assert not words & {"ota", "ne ga", "nopa", "ega"} and syl(con, "ne ga") and syl(con, "ota")


def test_a_rule_off_by_default(con):
    """@AC-derived_stage-23. Its examples are transcribed with it on."""
    assert example(con, "rule", "off-rule", "pano") == ("pa-no", "/pano/", "[pA|nU]", '["off-rule"]')
    assert example(con, "phoneme", "o", "pano")[2] == "[pA|nO]"


def test_a_rules_environment(con):
    """@AC-derived_stage-24. Left, right with a coda, syllable, edges, between vowels; first wins."""
    assert examples(con, "rule", "l-rule") == ["toka", "kanto"]
    assert examples(con, "rule", "rc-rule") == ["ken"]
    assert examples(con, "rule", "syl-rule") == ["kena", "tepa"]       # in toka the earlier rule wins
    assert examples(con, "rule", "on-rule") == ["tepa"]
    assert examples(con, "rule", "off-rule") == ["pano", "kanto"]
    assert example(con, "rule", "pos-rule", "kena")[2] == "[KEn|A]"


@pytest.mark.parametrize("environment", ["{nearby: true}", "{syllable: third}",
                                         "{position: word_medial}"])
def test_an_unknown_environment_stops_the_build(tmp_path, environment):
    """@AC-derived_stage-25. The error names the rule."""
    sounds = SOUNDS.replace("{between_vowels: true}", environment)
    with pytest.raises(pipeline.BuildError, match="on-rule"):
        built(tmp_path, {P + "fx-sounds.yaml": sounds})


def test_no_settings_no_examples(unset, bare):
    """@AC-derived_stage-26. Nothing asked for, nothing drawn."""
    assert q(unset, "SELECT count(*) FROM phon_example") == [(0,)]
    assert q(bare, "SELECT count(*) FROM phon_example") == [(0,)]


# --- constructions ---------------------------------------------------------------------------

def test_an_operator_on_each_utterance(con):
    """@AC-derived_stage-27. Holds, refuted and ambiguous by the cells the head's spelling fills."""
    assert verdict(con, 10) == [("op-aux", "operator", "holds", None, "panota", '["ta"]')]
    assert verdict(con, 11) == [("op-aux", "operator", "refuted", None, "panogo", '["one"]')]
    assert verdict(con, 12) == [("op-aux", "operator", "ambiguous", None, "nekota", '["t_a", "ta"]')]
    assert verdict(con, 1) == []


def test_a_dependent_with_no_one_head(con):
    """@AC-derived_stage-28. Alone, two others, a head with no cell, an undecided neighbour."""
    assert [v[2:5] for u in (13, 14, 15, 16) for v in verdict(con, u)] == [
        ("unlinked", "others", None), ("unlinked", "others", None),
        ("unlinked", "no_cell", "pano"), ("unlinked", "beside", None)]


def test_an_operator_names_its_words(con):
    """@AC-derived_stage-29. A word of another part of speech is no head."""
    assert [v[2:4] for v in verdict(con, 17)] == [("unlinked", "others")]


def test_an_operator_with_no_subclass(con, unset):
    """@AC-derived_stage-30. No row for it; and with no subclass field named, none at all."""
    assert q(con, "SELECT DISTINCT construction_id FROM construction_verdict") == [("op-aux",)]
    assert q(unset, "SELECT count(*) FROM construction_verdict") == [(0,)]


def test_frame_cells(con, unset):
    """@AC-derived_stage-31. Construction, licensed lexeme and lect; counted utterances."""
    assert q(con, "SELECT construction_id, lexeme, lect, utterances FROM construction_frame_cell "
                  "ORDER BY 1, 2, 3") == [
        ("cx-one", "A", "fx2", 8), ("cx-one", "A", "fx3", 0), ("cx-two", "A", "fx2", 8),
        ("cx-two", "A", "fx3", 0), ("cx-two", "D", "fx2", 0)]
    assert q(unset, "SELECT DISTINCT status, author FROM construction_frame_cell") == [
        ("unexamined", None)]


def test_a_persons_search(con):
    """@AC-derived_stage-32. Unattested with author and scope; the others stay unexamined."""
    assert q(con, "SELECT status, author, scope FROM construction_frame_cell "
                  "WHERE construction_id = 'cx-one' ORDER BY lect") == [
        ("unexamined", None, None), ("unattested", "fx-person", "every fx document")]


@pytest.mark.parametrize("old, new, said", [
    ("author: fx-person, ", "", "author"), ("status: unattested", "status: attested", "unattested"),
    ("lect: fx3", "lect: fx9", "frame cell")])
def test_a_bad_search_stops_the_build(tmp_path, old, new, said):
    """@AC-derived_stage-32. A record needs its fields, the one status, and a real frame cell."""
    with pytest.raises(pipeline.BuildError, match=said):
        built(tmp_path, {".lectkit/frame_searches.yaml": f"searches:\n  - {SEARCH.replace(old, new)}\n"})


# --- spellings nothing accounts for ----------------------------------------------------------

def test_an_unaccounted_spelling(con):
    """@AC-derived_stage-33. Its count, its count by lect, and two of its utterances."""
    assert q(con, "SELECT n, lects, utterances, candidate FROM unaccounted_form "
                  "WHERE key = 'kokoko'") == [(2, '{"fx2": 1, "fx3": 1}', "[1, 2]", 0)]
    assert q(con, "SELECT count(*) FROM unaccounted_form WHERE key IN "
                  "('panogo', 'pano', 'pane', 'kopate', 'kenaga')") == [(0,)]


def test_stripping_suffixes(con, unset):
    """@AC-derived_stage-34. Two rounds reach the headword; a third, or too short a rest, doesn't."""
    listed = {r[0] for r in q(con, "SELECT key FROM unaccounted_form")}
    assert not {"panogene", "panoge"} & listed
    assert {"panogenege", "tege"} <= listed
    assert "kok" not in listed
    assert {"panogene", "kok"} <= {r[0] for r in q(unset, "SELECT key FROM unaccounted_form")}


def test_a_scope_candidate_is_marked(con):
    """@AC-derived_stage-35. A lifted scope would build it."""
    assert q(con, "SELECT candidate FROM unaccounted_form WHERE key = 'panoko'") == [(1,)]


# --- one row for each lexeme -----------------------------------------------------------------

def test_a_lexemes_summary(con):
    """@AC-derived_stage-36. Paradigm, cells, cells with a form, attested, lects, evidence."""
    assert summary(con, "A") == ("fx-verbs", 12, 4, 2, '["fx2"]', "attested", "pano")
    assert q(con, "SELECT count(*) FROM lexeme_summary") == q(con, "SELECT count(*) FROM lexeme")
    assert summary(con, "fx1:ota")[:4] == (None, 0, 0, 0)


def test_how_near_the_record_comes(con):
    """@AC-derived_stage-37. Elsewhere only, a spelling that begins with the stem, nothing, too short."""
    assert [summary(con, x)[5] for x in ("F", "R", "N", "T")] == [
        "other_lect", "root_only", "absent", "untested"]
    assert summary(con, "fx1:ota")[5] == "absent"            # only its own lect's spellings count


def test_the_bare_stem_by_paradigm(con):
    """@AC-derived_stage-38. It counts for the paradigm the store lists, and not for the other."""
    assert summary(con, "N1")[5:] == ("root_only", "gota")
    assert summary(con, "V1")[5:] == ("absent", "goto")


# --- the stage's own rules -------------------------------------------------------------------

def test_rows_take_the_combined_tier(tmp_path):
    """@AC-derived_stage-39. Inner attestation makes the row inner; a word in both tiers is open."""
    write(tmp_path / "fx-open", FILES)
    (tmp_path / "fx-inner").mkdir()
    (tmp_path / "fx-tiers.yaml").write_text(
        "register: 1\ntiers:\n"
        " - {id: fx-open, name: Open, sees: [], store: {path: fx-open, remote: allowed}}\n"
        " - {id: fx-inner, name: Inner, sees: [fx-open], store: {path: fx-inner, remote: allowed}}\n",
        encoding="utf-8")
    reg = tiers.load(tmp_path / "fx-tiers.yaml")
    pipeline.build(reg, "fx-inner", [corpus_stage("fx-inner"), model.STAGE, cells.STAGE, join.STAGE,
                                     derived.STAGE])
    c = db.connect_ro(tmp_path / "fx-inner")
    tier = lambda sql: q(c, sql)[0][0]      # noqa: E731
    assert tier("SELECT tier FROM lexeme_attestation WHERE lexeme_id = 'A' AND lect = 'fx2'") == "fx-inner"
    assert tier("SELECT tier FROM lexeme_summary WHERE lexeme_id = 'N'") == "fx-open"
    assert tier("SELECT tier FROM lexeme_summary WHERE lexeme_id = 'A'") == "fx-inner"
    assert tier("SELECT tier FROM syllabification WHERE word = 'panogo'") == "fx-open"
    assert tier("SELECT tier FROM syllabification WHERE word = 'kokoko'") == "fx-inner"
    assert tier("SELECT tier FROM phon_example WHERE word = 'pano' LIMIT 1") == "fx-open"
    assert tier("SELECT tier FROM construction_verdict LIMIT 1") == "fx-inner"
    c.close()


def test_the_stage_reads_tables_only(tmp_path, con):
    """@AC-derived_stage-40. With the paradigm folder gone before it runs, its tables are the same."""
    store = write(tmp_path / "fx-open", FILES)
    gone = pipeline.Stage("fx-gone", "", lambda ctx: shutil.rmtree(store / "paradigm"))
    build(store, [gone])
    c = db.connect_ro(store)
    for table in ("lexeme_attestation", "lexeme_meaning", "shape", "syllabification", "phon_example",
                  "construction_verdict", "construction_frame_cell", "unaccounted_form",
                  "lexeme_summary", "lexeme_source"):
        assert q(c, f"SELECT * FROM {table}") == q(con, f"SELECT * FROM {table}") != []
    c.close()


@pytest.mark.parametrize("settings, said", [("fx-section: {a: 1}\n", "fx-section"),
                                            ("meanings: {most: 2}\n", "most")])
def test_unknown_settings_stop_the_build(tmp_path, settings, said):
    """@AC-derived_stage-41. The error names the section or the key."""
    with pytest.raises(pipeline.BuildError, match=said):
        built(tmp_path, {".lectkit/derived.yaml": settings})


# --- word-list glosses, stripped suffixes, coverage ---------------------------------------------

def word_lists(con, tier):
    """Document 3 is a word list of rule fx-list; 4 is of another rule."""
    con.executemany("INSERT INTO document VALUES (?, ?, 1, NULL, ?, ?)",
                    [(3, "corpus/fx-list.md", "fx-list", tier), (4, "corpus/fx-other.md", "fx-prose", tier)])
    con.executemany("INSERT INTO utterance VALUES (?, ?, 'fx2', NULL, ?, NULL, ?)", [
        (30, 3, "to  hurry", tier), (31, 3, "two words", tier), (32, 4, "elsewhere", tier),
        (33, 3, "a gloss that runs on far too long to be one", tier), (34, 3, "by a guess", tier),
        (35, 3, "run", tier)])
    con.executemany(
        "INSERT INTO token VALUES (?, ?, 0, ?, ?, NULL, NULL, ?, ?, NULL, NULL, NULL, ?)",
        [(900 + n, u, k, k, lx, "layer" if lx else None, tier) for n, (u, k, lx) in enumerate([
            (30, "panogo", "A"), (31, "panogo", "A"), (31, "panota", "A"), (32, "panogo", "A"),
            (33, "panogo", "A"), (34, "tepago", None), (35, "panogo", "A")])])


LISTED = SETTINGS.replace("sources:", "meanings: {wordlist: {rules: [fx-list], maximum_length: 20, "
                                      "methods: [glosser]}}\nsources:")


def test_a_word_list_gloss_is_a_meaning(tmp_path):
    """@AC-derived_stage-42. The translation of a one-word unit of a listed rule, after the
    register's and the recorded glosses; nothing from the units that don't qualify."""
    c = built(tmp_path, {".lectkit/derived.yaml": LISTED}, word_lists)
    assert q(c, "SELECT ord, gloss, basis, utterance_id, lect FROM lexeme_meaning "
                "WHERE lexeme_id = 'A' AND basis = 'wordlist'") == [(4, "to hurry", "wordlist", 30, "fx2")]
    assert q(c, "SELECT count(*) FROM lexeme_meaning WHERE lexeme_id = 'C' AND basis = 'wordlist'") == [(0,)]
    c.close()


def test_no_setting_no_word_list_meanings(tmp_path):
    """@AC-derived_stage-42. With no setting no meaning has that basis."""
    c = built(tmp_path, {}, word_lists)
    assert q(c, "SELECT count(*) FROM lexeme_meaning WHERE basis = 'wordlist'") == [(0,)]
    c.close()


STRIPPED = SETTINGS.replace(
    "boundaries: {minimum_stem: 3}",
    "boundaries: {minimum_stem: 3, rules: {minimum_root: 3, whole: [kokoko, tege], "
    "given: {kano: ka-no, keno: keno}}}")
SUFFIXES = ("suffixes:\n  - {surface: ge, canonical: -ge}\n  - {surface: pa, canonical: -pa}\n"
            "  - {surface: gene, canonical: -ge-ne}\n  - {surface: go, canonical: -go}\n"
            "  - {surface: ko}\n")


def stripped_words(con, tier):
    con.executemany(
        "INSERT INTO token VALUES (?, 1, 0, ?, ?, NULL, NULL, NULL, NULL, NULL, NULL, NULL, ?)",
        [(900 + n, k, k, tier) for n, k in enumerate(["kokokopa", "tegepa", "tango", "ekatopage"])])


def test_suffixes_are_stripped_where_no_cell_segments(tmp_path):
    """@AC-derived_stage-43. Longest suffix first, down to a root; whole roots and given
    spellings as the settings say; never across a grapheme, a marker or a contested spelling."""
    c = built(tmp_path, {".lectkit/derived.yaml": STRIPPED, P + "suffix-allomorphs.yaml": SUFFIXES},
              stripped_words)
    seg = lambda word: q(c, "SELECT hyphenated, hyphen_source FROM syllabification "   # noqa: E731
                            "WHERE word = ?", word)[0]
    assert seg("panogenege") == ("pano-ge-ne-ge", "rules")
    assert seg("ekatopage") == ("ekato-pa-ge", "rules")
    assert seg("kokokopa") == ("kokoko-pa", "rules")        # the root is whole
    assert seg("tegepa") == ("tege-pa", "rules")
    assert seg("kokoko") == (None, None) and seg("tege") == (None, None)
    assert seg("kano") == ("ka-no", "rules")                # given
    assert seg("keno") == (None, None)                      # given whole
    assert seg("tango") == (None, None)                     # the cut would part ng
    assert seg("ton.go") == (None, None)                    # a marker in it
    assert seg("panogo") == ("pano-go", "paradigm")
    assert seg("kok") == (None, None)                       # too short to leave a root
    c.close()


def test_no_setting_nothing_is_stripped(con):
    """@AC-derived_stage-43. With no setting no boundary comes from the suffixes."""
    assert q(con, "SELECT count(*) FROM syllabification WHERE hyphen_source = 'rules'") == [(0,)]


ROLES = """
roles:
  - {id: DOER, labels: [doer, subject]}
  - {id: DONE-TO, labels: [object]}
  - {id: OWNER, labels: [owner]}
  - {id: PLACE, labels: [place]}
"""
COVERED = """
constructions:
  - id: cx-run
    licence: {lexeme: A}
    roles:
      - {name: runner, macro: DOER, core: true, required: true, marking: [{slot: bare}]}
      - {name: goal, macro: PLACE, core: true, marking: [{slot: nn, lexemes: [N1]}]}
  - id: cx-cell
    licence: {lexeme: C, cell: [one]}
    roles:
      - {name: verb, filler: predicate, cell: [one], core: true, required: true}
      - {name: clause, filler: clause, core: true, required: true}
      - {name: thing, macro: any, core: true, marking: [{inherited: true, slot: nn}]}
  - id: cx-by-cell
    licence: {cell: ta}
    roles: [{name: said, lexeme: N2, core: true, required: true}]
  - id: cx-sub
    licence: {rule: fx-sub}
    roles: [{name: who, macro: DOER, core: true}]
  - id: cx-fixed
    licence: {none: true}
    members: [N1, N2]
    roles: [{name: word, lexeme: N1, core: true, required: true}]
  - id: cx-plain
    licence: {none: true}
    roles: [{name: owner, macro: OWNER, core: true}, {name: owned, macro: DOER, core: true, required: true}]
  - id: cx-other-cell
    licence: {lexeme: K}
    roles: [{name: verb, filler: predicate, cell: [ta], core: true, required: true}]
  - {id: cx-nothing}
"""
COVERAGE = SETTINGS.replace(
    "constructions: {subclass: fx_subclass}",
    "constructions: {subclass: fx_subclass, coverage: {predicate_roles: [act], "
    "subordinate_cells: ['*_sub'], adnominal: [OWNER], case_parts: 'lit.', fixed: members}}")
N_SLOTS_MORE = N_SLOTS + "  - {name: nn-far, parts: [lit.pe, lit.ta], lexemes: [N1]}\n"
# (utterance, slot, lexeme, role)
ANALYSED = [
    (40, "one", "A", "ACT"), (40, "bare", "N2", "DOER"), (40, "nn-far", "N1", "PLACE"),
    (40, "bare", "N2", "OWNER"), (40, "bare", "N2", "ASIDE"),
    (41, "one", "A", "ACT"), (41, "bare", "N2", "DOER"), (41, "bare", "N2", "OBJECT"),
    (42, "one", "A", "ACT"), (42, "nn", "N1", "DOER"),
    (43, "one", "A", "ACT"), (43, "ta", "M", "ACT"),
    (44, "one", None, "ACT"),
    (45, "one", "A", "ACT"), (45, None, "N2", "DOER"),
    (46, None, None, "ASIDE"),
    (47, "one", "B", "ACT"), (47, "bare", "N2", "DOER"),
    (48, "bare", "N2", "DOER"), (48, "bare", "N2", "OWNER"),
    (49, "bare", "N1", "DOER"), (49, "bare", "N2", "ASIDE"),
    (50, "one", "C", "ACT"), (50, "nn", "N1", "SUBJECT"),
    (51, "ta", "M", "ACT"), (51, "bare", "N2", "ASIDE"),
    (52, "ta_sub", "M", "ACT"), (52, "bare", "N2", "DOER"),
    (53, "one", "A", "ACT"), (53, "bare", "N2", "DOER"), (53, "bare", "N2", "PLACE"),
    (54, "one", "A", "ACT"),
    (56, "bare", "N2", "OWNER"),
    (57, "one", "K", "ACT"),
]


def analysed(con, tier):
    con.executemany("INSERT INTO utterance VALUES (?, 1, 'fx2', NULL, NULL, NULL, ?)",
                    [(u, tier) for u in sorted({r[0] for r in ANALYSED})])
    con.executemany("INSERT INTO role_analysis (utterance_id, slot, lexeme, role, tier) "
                    "VALUES (?, ?, ?, ?, ?)", [(*r, tier) for r in ANALYSED])


def test_role_analyses_are_held_to_the_catalogue(tmp_path):
    """@AC-derived_stage-44. Matched with the construction, unmatched with the reason,
    unanalysable, or out of scope, one row for each analysed utterance."""
    c = built(tmp_path, {".lectkit/derived.yaml": COVERAGE, P + "roles.yaml": ROLES,
                         P + "constructions.yaml": COVERED, P + "noun-slots.yaml": N_SLOTS_MORE,
                         ".lectkit/frame_searches.yaml": None,
                         ".lectkit/formats.yaml": FILES[".lectkit/formats.yaml"]
                         + "  - {path: paradigm/roles.yaml, format: role-register}\n"},
              analysed)
    got = {u: (v, cid, why) for u, v, cid, why in q(
        c, "SELECT utterance_id, verdict, construction_id, reason FROM construction_coverage")}
    assert got == {
        40: ("matched", "cx-run", None),          # a case after another part is that case; the owner is adnominal
        41: ("unmatched", None, "no_cover"),      # a participant no role takes
        42: ("unmatched", None, "no_cover"),      # marking the role doesn't allow
        43: ("unanalysable", None, "clauses"),
        44: ("unanalysable", None, "no_lexeme"),
        45: ("unanalysable", None, "no_cell"),
        46: ("out_of_scope", None, None),
        47: ("unmatched", None, "no_licence"),
        48: ("matched", "cx-plain", None),        # no predicate: the owner is the predication
        49: ("matched", "cx-fixed", None),        # every lexeme of the expression stands
        50: ("matched", "cx-cell", None),         # the predicate's cell, and inherited marking
        51: ("matched", "cx-by-cell", None),      # licensed by the cell; its word carries no role
        52: ("matched", "cx-sub", None),          # a subordinate cell is a clause of its own
        53: ("matched", "cx-run", None),          # a marking listed for other lexemes says nothing of this one
        54: ("unmatched", None, "no_cover"),      # a required role finds no word
        56: ("unmatched", None, "no_cover"),      # cx-plain needs what is owned
        57: ("unmatched", None, "no_cover"),      # the predicate is not in the cell the role needs
    }
    assert q(c, "SELECT predicate FROM construction_coverage WHERE utterance_id = 40") == [("A",)]
    c.close()


def test_no_setting_no_coverage(con):
    """@AC-derived_stage-44. With no setting the table is empty."""
    assert q(con, "SELECT count(*) FROM construction_coverage") == [(0,)]
