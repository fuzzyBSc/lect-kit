"""Tests for the join stage, on abstract fixture stores (tier ids fx-*, lects fx2 and fx3,
made-up stems and shapes). The corpus tables are filled by a fixture stage, so the tests
don't depend on any corpus reader."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import db, formats, pipeline, tiers  # noqa: E402
from lectkit.stages import cells, join, model  # noqa: E402

P = "paradigm/"
LECTS = "lects:\n  - {id: fx2, model: fx-main}\n  - {id: fx3, model: fx-main}\n"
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
break_marker: "."
segment_markers: ["-", "."]
"""
LEXICON = """
words:
  - {lexeme_id: U, headword: pano, part_of_speech: [verb], variants: [panu]}
  - {lexeme_id: H1, headword: kena, part_of_speech: [verb], merged_from: [old-h1]}
  - {lexeme_id: H2, headword: kena, part_of_speech: [verb]}
  - {lexeme_id: W1, headword: tepa, gloss: water, part_of_speech: [verb], works: {fx-work: w7}}
  - {lexeme_id: W2, headword: tepa, gloss: 'fire, flame', part_of_speech: [verb], works: {fx-work: w7}}
  - {lexeme_id: W3, headword: neko, part_of_speech: [verb], works: {fx-work: w3}}
  - {lexeme_id: G1, headword: goke, part_of_speech: [verb]}
  - {lexeme_id: G2, headword: gokeg, part_of_speech: [verb]}
  - {lexeme_id: D1, headword: noke, part_of_speech: [verb]}
  - {lexeme_id: D2, headword: nokeg, part_of_speech: [verb]}
  - {lexeme_id: E1, headword: kopa, part_of_speech: [verb]}
  - {lexeme_id: E2, headword: kop, part_of_speech: [verb]}
  - {lexeme_id: N, headword: nopa, part_of_speech: [verb]}
  - {lexeme_id: A, headword: toke, part_of_speech: [verb]}
  - {lexeme_id: T, headword: teke, part_of_speech: [verb]}
  - {lexeme_id: K, headword: pake, part_of_speech: [verb]}
  - {lexeme_id: V, headword: peko, part_of_speech: [verb]}
  - {lexeme_id: C1, headword: ana, part_of_speech: [verb]}
  - {lexeme_id: C2, headword: ana, part_of_speech: [closed]}
  - {lexeme_id: X, headword: kak, part_of_speech: [verb]}
"""
SLOTS = """
verb_slots:
  - {name: one, parts: [lit.go], lexemes: [U, H1, H2, W1, W2, W3, G1, N, V, C1, C2]}
  - {name: o, parts: [lit.o], lexemes: [G2, D2]}
  - {name: g_o, parts: [lit.g, lit.o], lexemes: [D1]}
  - {name: lx, parts: [lit.xx], allomorph: by-lect, lexemes: [E1, E2]}
  - {name: same1, parts: [lit.pe], lexemes: [A, T, K]}
  - {name: same2, parts: [lit.pe], lexemes: [A]}
  - {name: p_e, parts: [lit.p, lit.e], lexemes: [T, K]}
  - {name: gone, parts: [lit.go], lexemes: [X]}
"""
RULES = "tails:\n  - {ends: one, shape: go, alt: ga}\nbare:\n  kak: {base: kak, fills: [same1]}\n"
GEN = """
paradigm: fx-verbs
lexemes: {file: paradigm/lexicon-fxj.yaml}
lects: {field: model, value: fx-main}
orthography: {file: paradigm/orthography.yaml}
namespaces:
  lit: {literal: true, rule: "fx.{slot}"}
allomorphs:
  by-lect:
    rows:
      - {when: {lect: fx2, ends: [pa]}, shape: te}
      - {when: {lect: fx3, ends: [p]}, shape: ate}
build:
  - {operation: slots, table: verb_slots, parts: needed}
  - {operation: veto, lexeme_slots: [paradigm/fx-rules.yaml, vetoes]}
  - {operation: alternant, tails: [paradigm/fx-rules.yaml, tails], fields: {cells_end: ends, from: shape, to: alt}}
"""
FILES = {
    P + "lects.yaml": LECTS, P + "orthography.yaml": ORTHOGRAPHY, P + "lexicon-fxj.yaml": LEXICON,
    P + "verb-slots.yaml": SLOTS, P + "generation-fxj.yaml": GEN,
    P + "fx-rules.yaml": RULES + "vetoes:\n  X: {gone: never said}\n",
    ".lectkit/formats.yaml": "files:\n  - {path: paradigm/fx-rules.yaml, format: case-tables}\n",
    ".lectkit/join.yaml": "closed_classes: [closed]\n",
}

# The corpus, as the fixture stage writes it. Documents: 1 attests, 2 doesn't.
# Utterances: (id, document, lect, project lect, has a translation).
UTTERANCES = [(1, 1, "fx2", None, 1), (2, 1, "fx3", None, 0), (3, 1, None, None, 0),
              (4, 1, "fx2", "fx3", 0), (5, 2, "fx2", None, 0), (6, 1, "fx2", None, 0)]
# Tokens: (id, utterance, written, key, alternates, status, lexeme, form, gloss).
TOKENS = [
    (1, 1, "panogo", "panogo", None, None, None, None, None),
    (2, 1, "kenago", "kenago", None, None, "H2", None, None),
    (3, 1, "kenago", "kenago", None, None, "old-h1", None, None),
    (4, 1, "kenago", "kenago", None, None, None, None, None),
    (5, 1, "tepago", "tepago", None, None, "w7", "tepa", "fire"),
    (6, 1, "panogo", "panogo", None, None, "w9", "pano", None),
    (7, 1, "panogo", "panogo", None, None, "w8", "panu", None),
    (8, 1, "panogo", "panogo", None, None, "zz", "zzz", None),
    (9, 1, "nekogo", "nekogo", None, None, "w3", "nekk", None),
    (10, 1, "panogo/xx", "panogo", '["panogo", "xxxx"]', None, None, None, None),
    (11, 1, "goke-go", "gokego", None, None, None, None, None),
    (12, 1, "gokego", "gokego", None, None, None, None, None),
    (13, 1, "nokego", "nokego", None, None, None, None, None),
    (14, 1, "kopate", "kopate", None, None, None, None, None),
    (15, 2, "kopate", "kopate", None, None, None, None, None),
    (16, 3, "kopate", "kopate", None, None, None, None, None),
    (17, 4, "kopate", "kopate", None, None, None, None, None),
    (18, 1, "panogo", "panogo", None, "unresolved", None, None, None),
    (19, 5, "nopago", "nopago", None, None, None, None, None),
    (20, 1, "tokepe", "tokepe", None, None, None, None, None),
    (21, 1, "tekepe", "tekepe", None, None, None, None, None),
    (22, 1, "pake-p-e", "pakepe", None, None, None, None, None),
    (23, 1, "pekoga", "pekoga", None, None, None, None, None),
    (24, 6, "panogo", "panogo", None, None, None, None, None),
    (25, 1, "anago", "anago", None, None, None, None, None),
    (26, 6, "tokepe", "tokepe", None, None, None, None, None),
    (27, 1, "tepago", "tepago", None, None, None, None, None),
]
ROLES = [(1, 6, "tokepe", "same2")]

CORPUS_SCHEMA = """
CREATE TABLE document (id INTEGER PRIMARY KEY, path TEXT, attests INTEGER, rule TEXT,
    tier TEXT NOT NULL);
CREATE TABLE citation (utterance_id INTEGER PRIMARY KEY, source TEXT, seconds INTEGER,
    tier TEXT NOT NULL);
CREATE TABLE utterance (id INTEGER PRIMARY KEY, document_id INTEGER, lect TEXT, project_lect TEXT,
    translation TEXT, tier TEXT NOT NULL);
CREATE TABLE token (id INTEGER PRIMARY KEY, utterance_id INTEGER, ord INTEGER, written TEXT,
    key TEXT, alternates TEXT, status TEXT, lexeme TEXT, lexeme_source TEXT, lexeme_form TEXT,
    lexeme_gloss TEXT, mark TEXT, tier TEXT NOT NULL);
CREATE TABLE role_analysis (id INTEGER PRIMARY KEY, utterance_id INTEGER, key TEXT, slot TEXT,
    tier TEXT NOT NULL);
"""


def corpus_stage(tier: str, tokens=TOKENS) -> pipeline.Stage:
    def run(ctx):
        ctx.con.executemany("INSERT INTO document VALUES (?, ?, ?, NULL, ?)",
                            [(1, "corpus/fx-a.md", 1, tier), (2, "corpus/fx-b.md", 0, tier)])
        ctx.con.executemany("INSERT INTO utterance VALUES (?, ?, ?, ?, ?, ?)",
                            [(u, d, lect, pl, "said" if tr else None, tier)
                             for u, d, lect, pl, tr in UTTERANCES])
        ctx.con.executemany(
            "INSERT INTO token VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)",
            [(i, u, i, w, k, alts, st, lx, "layer" if lx else None, f, g, tier)
             for i, u, w, k, alts, st, lx, f, g in tokens])
        ctx.con.executemany("INSERT INTO role_analysis VALUES (?, ?, ?, ?, ?)",
                            [(*r, tier) for r in ROLES])
    return pipeline.Stage("fx-corpus", CORPUS_SCHEMA, run)


def write(store: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        f = store / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    return store


def build(store: Path, tier: str = "fx-open") -> None:
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [corpus_stage(tier), model.STAGE, cells.STAGE, join.STAGE])


VERDICTS = ("verdicts:\n"
            "  - {lexeme: N, slot: one, lect: fx3, status: unattested, note: looked and found none}\n"
            "  - {lexeme: U, slot: one, lect: fx2, status: unattested, note: looked and found none}\n")


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    store = write(tmp_path_factory.mktemp("stores") / "fx-open",
                  {**FILES, ".lectkit/cell_verdicts.yaml": VERDICTS})
    build(store)
    c = db.connect_ro(store)
    yield c
    c.close()


def q(con, sql: str, *args) -> list[tuple]:
    return [tuple(r) for r in con.execute(sql, args)]


def resolution(con, token: int):
    rows = q(con, "SELECT lexeme_id, method, rivals FROM token_resolution WHERE token_id = ?", token)
    return rows[0] if rows else None


def cell(con, lexeme: str, slot: str, lect: str = "fx2") -> tuple:
    return q(con, "SELECT a.status, a.why, a.utterance_id, a.tokens, a.elsewhere FROM cell_attestation a "
                  "JOIN form f ON f.id = a.form_id WHERE f.lexeme_id = ? AND f.slot = ? AND f.lect = ?",
             lexeme, slot, lect)[0]


# --- which lexeme a token is ---------------------------------------------------------------

def test_a_unique_spelling(con):
    """@AC-join_stage-1. One lexeme builds the key."""
    assert resolution(con, 1) == ("U", "unique_surface", 1)


def test_an_identification_settles_it(con):
    """@AC-join_stage-2. The named lexeme, and the lexeme an old id was merged into."""
    assert resolution(con, 2) == ("H2", "glosser", 2)
    assert resolution(con, 3) == ("H1", "glosser", 2)


def test_a_documents_own_gloss_id(con):
    """@AC-join_stage-3. Headword with gloss, an id in another work, headword, variant, spelling."""
    assert resolution(con, 5) == ("W2", "glosser", 2)
    assert resolution(con, 9) == ("W3", "glosser", 1)
    assert resolution(con, 6) == ("U", "glosser", 1)
    assert resolution(con, 7) == ("U", "glosser", 1)
    assert resolution(con, 8) == ("U", "unique_surface", 1)


def test_several_hearings(con):
    """@AC-join_stage-4. One hearing is one lexeme's and the other is nothing's."""
    assert resolution(con, 10) == ("U", "alternation", 1)


def test_the_corpus_cuts_choose(con):
    """@AC-join_stage-5. The reading nearest the written cuts, for the unmarked token too."""
    assert resolution(con, 12) == ("G1", "segmentation", 2)
    assert resolution(con, 11) == ("G1", "segmentation", 2)


def test_fewest_boundaries_as_a_default(con):
    """@AC-join_stage-6. No token cuts the spelling, so the reading with fewer boundaries stands."""
    assert resolution(con, 13) == ("D2", "default", 2)


def test_an_open_spelling_is_claimed(con):
    """@AC-join_stage-7. No resolution; a claim for each cell that builds the spelling."""
    assert resolution(con, 4) is None
    assert q(con, "SELECT f.lexeme_id, f.lect FROM token_claim c JOIN form f ON f.id = c.form_id "
                  "WHERE c.token_id = 4 ORDER BY 1, 2") == [("H1", "fx2"), ("H2", "fx2")]


def test_a_token_is_matched_in_its_own_lect(con):
    """@AC-join_stage-8. Each lect's lexeme, both for no lect, and the project's reading first."""
    assert resolution(con, 14) == ("E1", "unique_surface", 1)
    assert resolution(con, 15) == ("E2", "unique_surface", 1)
    assert resolution(con, 16) is None
    assert q(con, "SELECT count(*) FROM token_claim WHERE token_id = 16") == [(2,)]
    assert resolution(con, 17) == ("E2", "unique_surface", 1)


def test_a_set_aside_token(con):
    """@AC-join_stage-9. A token with a status is left alone."""
    assert resolution(con, 18) is None
    assert q(con, "SELECT count(*) FROM token_claim WHERE token_id = 18") == [(0,)]


def test_a_closed_class_holds_its_spelling(con):
    """@AC-join_stage-2. Between homographs, the one of a part of speech the store names is taken."""
    assert resolution(con, 25) == ("C2", "closed_class", 2)
    assert resolution(con, 27) is None        # no claimant is of such a class


# --- what the record says about each cell ----------------------------------------------------

def test_every_cell_has_one_row(con):
    """@AC-join_stage-10. One row for each form; empty cells are not_predicted or impossible."""
    assert q(con, "SELECT count(*) FROM cell_attestation") == q(con, "SELECT count(*) FROM form")
    assert cell(con, "U", "o")[0] == "not_predicted"
    assert q(con, "SELECT a.status, a.reason FROM cell_attestation a JOIN form f ON f.id = a.form_id "
                  "WHERE f.lexeme_id = 'X' AND f.slot = 'gone' AND f.lect = 'fx2'") == [
        ("impossible", "never said")]
    assert cell(con, "G2", "o") == ("unexamined", None, None, 0, 0)


def test_a_token_attests_its_lects_cell(con):
    """@AC-join_stage-11. Attested in fx2 with the best utterance; counted as elsewhere in fx3."""
    assert cell(con, "U", "one", "fx2") == ("attested", None, 1, 6, 0)
    assert cell(con, "U", "one", "fx3") == ("unexamined", None, None, 0, 6)
    assert q(con, "SELECT ord, utterance_id, tokens FROM cell_utterance c JOIN form f "
                  "ON f.id = c.form_id WHERE f.lexeme_id = 'U' AND f.lect = 'fx2'") == [(0, 1, 5), (1, 6, 1)]


def test_only_an_attesting_document_attests(con):
    """@AC-join_stage-12. Resolved, and the cell is still unexamined."""
    assert resolution(con, 19) == ("N", "unique_surface", 1)
    assert cell(con, "N", "one", "fx2")[0] == "unexamined"


def test_between_one_lexemes_cells(con):
    """@AC-join_stage-13. A named slot, the corpus's cuts, the fewest boundaries, or neither."""
    assert cell(con, "A", "same2")[:3] == ("attested", None, 6)
    assert cell(con, "A", "same1")[:2] == ("unexamined", "ambiguous")
    assert cell(con, "K", "p_e")[:2] == ("attested", "segmentation")
    assert cell(con, "K", "same1")[0] == "unexamined"
    assert cell(con, "T", "same1")[:2] == ("attested", "default")
    assert cell(con, "T", "p_e")[0] == "unexamined"


def test_a_contested_cell(con):
    """@AC-join_stage-14. Cells of a spelling open between lexemes say so."""
    assert cell(con, "W1", "one", "fx3")[:2] == ("unexamined", None)
    assert cell(con, "W1", "one", "fx2")[:2] == ("unexamined", "contested")
    assert cell(con, "H2", "one")[0] == "attested"       # an identified token attests it all the same


def test_an_alternant_attests(con):
    """@AC-join_stage-15. The cell is attested and names the alternant shape."""
    assert q(con, "SELECT a.status, a.alternant FROM cell_attestation a JOIN form f ON f.id = a.form_id "
                  "WHERE f.lexeme_id = 'V' AND f.slot = 'one' AND f.lect = 'fx2'") == [("attested", 0)]
    assert q(con, "SELECT a.alternant FROM cell_attestation a JOIN form f ON f.id = a.form_id "
                  "WHERE f.lexeme_id = 'U' AND f.slot = 'one' AND f.lect = 'fx2'") == [(None,)]


def test_a_persons_verdict(con):
    """@AC-join_stage-16. Unattested with the note; never over an attested cell."""
    assert q(con, "SELECT a.status, a.reason FROM cell_attestation a JOIN form f ON f.id = a.form_id "
                  "WHERE f.lexeme_id = 'N' AND f.slot = 'one' AND f.lect = 'fx3'") == [
        ("unattested", "looked and found none")]
    assert cell(con, "U", "one", "fx2")[0] == "attested"


@pytest.mark.parametrize("row", ["{lexeme: N, slot: one, lect: fx3, status: unattested}",
                                 "{lexeme: N, slot: one, lect: fx3, status: attested, note: n}"])
def test_a_bad_verdict_stops_the_build(tmp_path, row):
    """@AC-join_stage-16. A verdict needs a person's status and a note."""
    store = write(tmp_path / "fx-open", {**FILES, ".lectkit/cell_verdicts.yaml": f"verdicts:\n  - {row}\n"})
    with pytest.raises(pipeline.BuildError, match="verdict"):
        build(store)


def test_rows_take_the_combined_tier(tmp_path):
    """@AC-join_stage-17. A token of the inner tier makes its resolution and attestation inner."""
    write(tmp_path / "fx-open", {k: v for k, v in FILES.items() if "join.yaml" not in k})
    (tmp_path / "fx-inner").mkdir()
    (tmp_path / "fx-tiers.yaml").write_text(
        "register: 1\ntiers:\n"
        " - {id: fx-open, name: Open, sees: [], store: {path: fx-open, remote: allowed}}\n"
        " - {id: fx-inner, name: Inner, sees: [fx-open], store: {path: fx-inner, remote: allowed}}\n",
        encoding="utf-8")
    reg = tiers.load(tmp_path / "fx-tiers.yaml")
    pipeline.build(reg, "fx-inner", [corpus_stage("fx-inner"), model.STAGE, cells.STAGE, join.STAGE])
    c = db.connect_ro(tmp_path / "fx-inner")
    assert q(c, "SELECT DISTINCT tier FROM token_resolution") == [("fx-inner",)]
    assert q(c, "SELECT a.tier FROM cell_attestation a JOIN form f ON f.id = a.form_id "
                "WHERE f.lexeme_id = 'U' AND f.slot = 'one' AND f.lect = 'fx2'") == [("fx-inner",)]
    assert q(c, "SELECT DISTINCT tier FROM cell_attestation WHERE status = 'not_predicted'") == [("fx-open",)]
    assert q(c, "SELECT count(*) FROM token_resolution WHERE method = 'closed_class'") == [(0,)]
    c.close()


def test_a_verdicts_tier_is_on_the_cell(tmp_path):
    """@AC-join_stage-27. A verdict the inner store holds makes the open lexeme's cell row inner."""
    write(tmp_path / "fx-open", FILES)
    write(tmp_path / "fx-inner", {".lectkit/cell_verdicts.yaml": VERDICTS})
    (tmp_path / "fx-tiers.yaml").write_text(
        "register: 1\ntiers:\n"
        " - {id: fx-open, name: Open, sees: [], store: {path: fx-open, remote: allowed}}\n"
        " - {id: fx-inner, name: Inner, sees: [fx-open], store: {path: fx-inner, remote: allowed}}\n",
        encoding="utf-8")
    pipeline.build(tiers.load(tmp_path / "fx-tiers.yaml"), "fx-inner",
                   [corpus_stage("fx-open"), model.STAGE, cells.STAGE, join.STAGE])
    c = db.connect_ro(tmp_path / "fx-inner")
    assert q(c, "SELECT a.status, a.tier FROM cell_attestation a JOIN form f ON f.id = a.form_id "
                "WHERE f.lexeme_id = 'N' AND f.slot = 'one' AND f.lect = 'fx3'") == [
        ("unattested", "fx-inner")]
    assert q(c, "SELECT a.tier FROM cell_attestation a JOIN form f ON f.id = a.form_id "
                "WHERE f.lexeme_id = 'N' AND f.slot = 'one' AND f.lect = 'fx2'") == [("fx-open",)]
    c.close()


Q_LEXICON = """
words:
  - {lexeme_id: Q1, headword: pano, part_of_speech: [verb]}
  - {lexeme_id: Q2, headword: kaeno, part_of_speech: [verb]}
  - {lexeme_id: Q3, headword: tano, part_of_speech: [verb]}
"""
Q_SLOTS = """
verb_slots:
  - {name: a, parts: [lit.a], lexemes: [Q1, Q3]}
  - {name: go, parts: [lit.go], lexemes: [Q1, Q2]}
  - {name: ta, parts: [lit.ta], lexemes: [Q1]}
  - {name: ko, parts: [lit.ko], lexemes: [Q1]}
"""
Q_FILES = {
    P + "lects.yaml": LECTS, P + "orthography.yaml": ORTHOGRAPHY, P + "lexicon-fxj.yaml": Q_LEXICON,
    P + "verb-slots.yaml": Q_SLOTS, P + "generation-fxj.yaml": GEN.split("  - {operation: veto")[0],
    P + "phoneme-sequences.yaml": "initial: [p a, t a]\nmedial: [a n, n o, o g, e n]\nfinal: [g o]\n",
    ".lectkit/join.yaml": "sequences:\n  positions: {first: initial, inner: medial, last: final}\n"
                          "  impossible: [[vowel, vowel]]\n"
                          "  reason: 'fx: {first}+{second} ({position})'\n",
}
Q_TOKENS = [(1, 1, "toko", "toko", None, None, None, None, None),
            (2, 1, "tanoa", "tanoa", None, None, None, None, None)]


def test_predicted_forms_are_held_to_the_sequences(tmp_path):
    """@AC-join_stage-26. A ruled-out pair is impossible, another unlisted pair unevidenced;
    a recorded word and the headword license a pair; an attested cell stays attested."""
    store = write(tmp_path / "fx-open", Q_FILES)
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [corpus_stage("fx-open", Q_TOKENS), model.STAGE, cells.STAGE, join.STAGE])
    c = db.connect_ro(store)
    seen = lambda lx, slot: q(c, "SELECT a.status, a.why, a.reason FROM cell_attestation a "   # noqa: E731
                                 "JOIN form f ON f.id = a.form_id WHERE f.lexeme_id = ? "
                                 "AND f.slot = ? AND f.lect = 'fx2'", lx, slot)[0]
    assert seen("Q1", "a") == ("impossible", None, "fx: o+a (final)")
    assert seen("Q1", "ta") == ("unexamined", "unevidenced", "fx: o+t (medial)")
    assert seen("Q1", "ko") == ("unexamined", None, None)       # a recorded word holds o k and k o
    assert seen("Q1", "go") == ("unexamined", None, None)
    assert seen("Q2", "go") == ("unexamined", None, None)       # its own headword holds a e
    assert seen("Q3", "a")[0] == "attested"
    c.close()


# --- grounds a store turns on -----------------------------------------------------------------

G_ORTHOGRAPHY = ORTHOGRAPHY.replace("  - {grapheme: g, kind: consonant}\n",
                                    "  - {grapheme: g, kind: consonant}\n"
                                    "  - {grapheme: ng, kind: consonant}\n")
G_LEXICON = """
words:
  - {lexeme_id: P1, headword: kena, part_of_speech: [verb]}
  - {lexeme_id: P2, headword: kena, part_of_speech: [verb]}
  - {lexeme_id: S1, headword: pano, part_of_speech: [special]}
  - {lexeme_id: V1, headword: neko, part_of_speech: [verb]}
  - {lexeme_id: S2, headword: ana, part_of_speech: [special]}
  - {lexeme_id: S3, headword: ana, part_of_speech: [verb]}
  - {lexeme_id: N1, headword: Toke, part_of_speech: [verb]}
  - {lexeme_id: N2, headword: toke, part_of_speech: [verb]}
  - {lexeme_id: L1, headword: pan, part_of_speech: [verb]}
  - {lexeme_id: L2, headword: ten, part_of_speech: [verb]}
  - {lexeme_id: L3, headword: ten, part_of_speech: [verb]}
  - {lexeme_id: U1, headword: ote, part_of_speech: [verb]}
  - {lexeme_id: U2, headword: epo, part_of_speech: [verb]}
  - {lexeme_id: U3, headword: eto, part_of_speech: [verb]}
  - {lexeme_id: U4, headword: apan, part_of_speech: [verb]}
  - {lexeme_id: F1, headword: kopa, part_of_speech: [verb]}
  - {lexeme_id: F2, headword: kopa, part_of_speech: [verb]}
  - {lexeme_id: F3, headword: nopa, part_of_speech: [verb]}
  - {lexeme_id: F4, headword: peko, part_of_speech: [verb]}
  - {lexeme_id: G1, headword: goke, part_of_speech: [verb]}
  - {lexeme_id: G2, headword: goke, part_of_speech: [verb]}
  - {lexeme_id: H1, headword: tapo, part_of_speech: [verb]}
  - {lexeme_id: J1, headword: teke, part_of_speech: [verb]}
  - {lexeme_id: J2, headword: tek, part_of_speech: [verb]}
"""
G_SLOTS = """
verb_slots:
  - {name: one, parts: [lit.go], lexemes: [P1, P2, S1, V1, S2, S3, N1, N2, L1, L2, L3, U1, U2, U3, U4, F1, F2, F3, F4, G1, G2]}
  - {name: o, parts: [lit.o], lexemes: [H1, J1]}
  - {name: eo, parts: [lit.eo], lexemes: [J2]}
"""
G_CONSTRUCTIONS = """
constructions:
  - {id: cx-pair, members: [F1, F3]}
  - {id: cx-other, members: [F2, F4]}
  - {id: cx-cell, members: [G1], roles: [{name: other, needs: [o]}, {name: plain}]}
  - {id: cx-one-cell, members: [G1], roles: [{name: other, needs: o}]}
"""
G_JOIN = r"""
closed_classes: [special]
twins:
  - {from: [glossed], to: [lines]}
  - {from: [glossed-again], to: [lines]}
restored:
  - {method: fx-restored, mark: cut, append: [go, ko], pos: [special]}
case: {method: fx-case}
loose_break: {method: fx-loose}
uncertain:
  method: fx-uncertain
  pattern: '(?<!^)[A-Z]+|^[A-Z]{2,}'
  readings: {K: [t, p], PP: [otego], N: [ng]}
constructions: {method: fx-expression, lexemes: members, cells: needs}
"""
G_FILES = {
    P + "lects.yaml": LECTS, P + "orthography.yaml": G_ORTHOGRAPHY, P + "lexicon-fxj.yaml": G_LEXICON,
    P + "verb-slots.yaml": G_SLOTS, P + "generation-fxj.yaml": GEN.split("  - {operation: veto")[0],
    P + "constructions.yaml": G_CONSTRUCTIONS, ".lectkit/join.yaml": G_JOIN,
}
# Documents: (id, rule). Document 1 writes a capital after a line's first word.
G_DOCUMENTS = [(1, "lines"), (2, "glossed"), (3, "glossed-again"), (4, "lines")]
# Utterances: (id, document, second at source fx-src or None).
G_UTTERANCES = [(1, 1, None), (10, 2, 5), (11, 4, 5), (12, 2, 6), (13, 4, 6), (14, 2, 7), (15, 4, 7),
                (16, 2, 8), (17, 3, 8), (18, 4, 8), (20, 4, None), (30, 4, None), (31, 4, None),
                (32, 4, None), (33, 4, None), (34, 4, None), (35, 4, None)]
# Tokens: (id, utterance, ord, written, key, mark, lexeme).
G_TOKENS = [
    (1, 1, 1, "tokego", "tokego", None, None), (2, 1, 2, "Tokego", "tokego", None, None),
    (3, 1, 0, "Tokego", "tokego", None, None),
    (10, 10, 0, "kenago", "kenago", None, "P2"), (11, 11, 0, "kenago", "kenago", None, None),
    (12, 12, 0, "kenago", "kenago", None, "P2"), (13, 13, 0, "kenago", "kenago", None, "P1"),
    (14, 14, 0, "kenago", "kenago", None, "P2"), (15, 15, 0, "kenago", "kenago", None, None),
    (16, 15, 1, "kenago", "kenago", None, None),
    (17, 16, 0, "kenago", "kenago", None, "P1"), (18, 17, 0, "kenago", "kenago", None, "P2"),
    (19, 18, 0, "kenago", "kenago", None, None),
    (20, 20, 0, "pano", "pano", "cut", None), (21, 20, 1, "pano", "pano", None, None),
    (22, 20, 2, "neko", "neko", "cut", None), (23, 20, 3, "ana", "ana", "cut", None),
    (24, 20, 4, "tokego", "tokego", None, None),
    (25, 20, 5, "pango", "pango", None, None), (26, 20, 6, "tengo", "tengo", None, None),
    (27, 20, 7, "-oKego", "okego", None, None), (28, 20, 8, "eKogo", "ekogo", None, None),
    (29, 20, 9, "otEko", "oteko", None, None), (40, 35, 0, "PP", "pp", None, None),
    (41, 20, 11, "apaNo", "apano", None, None),
    (30, 30, 0, "kopago", "kopago", None, None), (31, 30, 1, "nopago", "nopago", None, None),
    (32, 31, 0, "kopago", "kopago", None, None),
    (33, 32, 0, "kopago", "kopago", None, None), (34, 32, 1, "nopago", "nopago", None, None),
    (35, 32, 2, "pekogo", "pekogo", None, None),
    (36, 33, 0, "gokego", "gokego", None, None), (37, 33, 1, "tapoo", "tapoo", None, None),
    (38, 34, 0, "gokego", "gokego", None, None), (39, 34, 1, "tekeo", "tekeo", None, None),
]


def grounds_corpus(tier: str = "fx-open") -> pipeline.Stage:
    def run(ctx):
        ctx.con.executemany("INSERT INTO document VALUES (?, ?, 1, ?, ?)",
                            [(d, f"corpus/fx-{d}.md", rule, tier) for d, rule in G_DOCUMENTS])
        ctx.con.executemany("INSERT INTO utterance VALUES (?, ?, 'fx2', NULL, NULL, ?)",
                            [(u, d, tier) for u, d, _ in G_UTTERANCES])
        ctx.con.executemany("INSERT INTO citation VALUES (?, 'fx-src', ?, ?)",
                            [(u, sec, tier) for u, _, sec in G_UTTERANCES])
        ctx.con.executemany(
            "INSERT INTO token VALUES (?, ?, ?, ?, ?, NULL, NULL, ?, ?, NULL, NULL, ?, ?)",
            [(i, u, n, w, k, lx, "layer" if lx else None, mark, tier)
             for i, u, n, w, k, mark, lx in G_TOKENS])
    return pipeline.Stage("fx-corpus", CORPUS_SCHEMA, run)


@pytest.fixture(scope="module")
def grounds(tmp_path_factory):
    store = write(tmp_path_factory.mktemp("grounds") / "fx-open", G_FILES)
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [grounds_corpus(), model.STAGE, cells.STAGE, join.STAGE])
    c = db.connect_ro(store)
    yield c
    c.close()


def test_an_identification_is_carried_to_a_twin(grounds):
    """@AC-join_stage-18. Carried at the same source and second; never over the token's own,
    across unequal counts, or where two twins disagree."""
    assert resolution(grounds, 11) == ("P2", "glosser", 2)
    assert resolution(grounds, 13) == ("P1", "glosser", 2)
    assert resolution(grounds, 15) is None and resolution(grounds, 16) is None
    assert resolution(grounds, 19) is None


def test_a_marked_word_is_read_with_an_ending_restored(grounds):
    """@AC-join_stage-19. The restored spelling names one lexeme of the listed part of speech."""
    assert resolution(grounds, 20) == ("S1", "fx-restored", 1)
    assert resolution(grounds, 23) == ("S2", "fx-restored", 1)      # the closed class holds it
    assert q(grounds, "SELECT count(*) FROM cell_attestation WHERE status = 'attested' AND form_id IN "
                      "(SELECT id FROM form WHERE lexeme_id IN ('S1', 'S2'))") == [(0,)]
    assert resolution(grounds, 21) is None
    assert resolution(grounds, 22) is None


def test_case_chooses_where_the_document_shows_the_habit(grounds):
    """@AC-join_stage-20. Lower case is the other word, a capital mid-line the name; a capital
    that opens a line, and a document with no capital mid-line, say nothing."""
    assert resolution(grounds, 1) == ("N2", "fx-case", 2)
    assert resolution(grounds, 2) == ("N1", "fx-case", 2)
    assert resolution(grounds, 3) is None
    assert resolution(grounds, 24) is None


def test_a_spelling_is_asked_again_without_the_break_marker(grounds):
    """@AC-join_stage-21. One lexeme answers, and its cell is attested; two leave the token unresolved."""
    assert q(grounds, "SELECT key FROM form WHERE lexeme_id = 'L1' AND slot = 'one' AND lect = 'fx2'") == [("pan.go",)]
    assert resolution(grounds, 25) == ("L1", "fx-loose", 1)
    assert resolution(grounds, 26) is None
    assert q(grounds, "SELECT a.status FROM cell_attestation a JOIN form f ON f.id = a.form_id "
                      "WHERE f.lexeme_id = 'L1' AND f.slot = 'one' AND f.lect = 'fx2'") == [("attested",)]


def test_an_uncertain_stretch_is_read_each_way(grounds):
    """@AC-join_stage-22. One lexeme among the readings; two, an unlisted stretch and a word
    that is all one stretch settle nothing. A reading is asked loosely too."""
    assert resolution(grounds, 27) == ("U1", "fx-uncertain", 1)
    assert resolution(grounds, 28) is None
    assert resolution(grounds, 29) is None
    assert resolution(grounds, 40) is None
    assert resolution(grounds, 41) == ("U4", "fx-uncertain", 1)


def test_a_fixed_expression_settles_its_word(grounds):
    """@AC-join_stage-23. Beside the expression's other lexeme; not alone, and not where two
    expressions pick different lexemes."""
    assert resolution(grounds, 30) == ("F1", "fx-expression", 2)
    assert q(grounds, "SELECT a.status, a.utterance_id FROM cell_attestation a JOIN form f "
                      "ON f.id = a.form_id WHERE f.lexeme_id = 'F1' AND f.slot = 'one' AND f.lect = 'fx2'") == [("attested", 30)]
    assert resolution(grounds, 32) is None
    assert resolution(grounds, 33) is None


def test_an_expression_that_needs_a_cell(grounds):
    """@AC-join_stage-24. Beside a token that can only be the cell; not beside one that could
    be another."""
    assert resolution(grounds, 36) == ("G1", "fx-expression", 2)
    assert resolution(grounds, 38) is None


def test_the_join_settings_are_kit_formats(tmp_path):
    """@AC-join_stage-25. Both files have a format; an unread setting, and a ground that needs
    the orthography in a store without one, stop the build."""
    schemas = formats.load_schemas()
    assert formats.format_for(".lectkit/join.yaml", schemas).name == "join-settings"
    assert formats.format_for(".lectkit/cell_verdicts.yaml", schemas).name == "cell-verdicts"
    store = write(tmp_path / "fx-open", {**FILES, ".lectkit/join.yaml": "closed_class: [closed]\n"})
    with pytest.raises(pipeline.BuildError, match="no setting 'closed_class'"):
        build(store)
    bare = write(tmp_path / "bare" / "fx-open", {P + "lects.yaml": LECTS, ".lectkit/join.yaml": G_JOIN})
    with pytest.raises(pipeline.BuildError, match="orthography"):
        build(bare)


# --- hearings read for their stretches, homographs, word-list glosses ------------------------

H_LEXICON = """
words:
  - {lexeme_id: Q1, headword: kana, gloss: water, part_of_speech: [verb]}
  - {lexeme_id: Q2, headword: kana, gloss: 'stone, rock', part_of_speech: [verb]}
  - {lexeme_id: R1, headword: tapo, part_of_speech: [verb]}
  - {lexeme_id: R2, headword: tepo, gloss: tree, part_of_speech: [verb]}
  - {lexeme_id: Z1, headword: pote, gloss: walking stick, part_of_speech: [verb]}
  - {lexeme_id: Z2, headword: peka, gloss: bird, part_of_speech: [verb]}
  - {lexeme_id: Z3, headword: neko, gloss: water, part_of_speech: [verb]}
  - {lexeme_id: Z4, headword: tone, gloss: rain, part_of_speech: [verb]}
  - {lexeme_id: Z5, headword: kepa, gloss: cloud, part_of_speech: [verb]}
  - {lexeme_id: Z6, headword: gate, gloss: walking, part_of_speech: [verb]}
"""
H_SLOTS = """
verb_slots:
  - {name: one, parts: [lit.go], lexemes: [Q1, R1, R2, Z1, Z2, Z3, Z4, Z5, Z6]}
  - {name: g_o, parts: [lit.g, lit.o], lexemes: [Q2]}
"""
H_JOIN = r"""
uncertain: {method: fx-uncertain, pattern: '(?<!^)[A-Z]+', readings: {K: [p, t]}, arms: /}
homographs: {method: fx-homograph}
wordlist_gloss: {rules: [fx-list], most: 3, stop: [the, of, a], strip: [{ending: s, longer: 3}], stem: 4, shortest: 2}
"""
# Documents: (id, rule). Utterances: (id, document, translation).
H_DOCUMENTS = [(1, "fx-lines"), (2, "fx-list"), (3, "fx-lines")]
H_UTTERANCES = [(1, 1, None), (2, 3, None), (10, 2, "fish"), (11, 2, "birds"), (12, 2, "fish"),
                (13, 2, "the fish of the river below them"), (14, 1, "fish"), (15, 2, "walks"), (16, 2, "a stick"),
                (17, 2, "fish")]
# Tokens: (id, utterance, written, key, alternates, lexeme).
H_TOKENS = [
    (1, 1, "teKo-go/tekko-go", "tekogo", '["tekogo", "tekkogo"]', None),
    (2, 1, "teKo-go/tapo-go", "tekogo", '["tekogo", "tapogo"]', None),
    (3, 1, "tapo-go/taKo-go", "tapogo", '["tapogo", "takogo"]', None),
    (4, 1, "kanago", "kanago", None, None),
    (5, 2, "kanago", "kanago", None, None),
    (10, 10, "potego", "potego", None, None), (11, 11, "pekago", "pekago", None, None),
    (12, 12, "nekogo", "nekogo", None, "Z3"), (13, 13, "tonego", "tonego", None, None),
    (14, 14, "kepago", "kepago", None, None), (15, 15, "gatego", "gatego", None, None),
    (16, 17, "tepogo", "tepogo", None, None), (17, 17, "tepogo", "tepogo", None, None),
]


def h_corpus(tokens=H_TOKENS) -> pipeline.Stage:
    def run(ctx):
        t = "fx-open"
        ctx.con.executemany("INSERT INTO document VALUES (?, ?, 1, ?, ?)",
                            [(d, f"corpus/fx-{d}.md", rule, t) for d, rule in H_DOCUMENTS])
        ctx.con.executemany("INSERT INTO utterance VALUES (?, ?, 'fx2', NULL, ?, ?)",
                            [(u, d, tr, t) for u, d, tr in H_UTTERANCES])
        ctx.con.executemany(
            "INSERT INTO token VALUES (?, ?, 0, ?, ?, ?, NULL, ?, ?, NULL, NULL, NULL, ?)",
            [(i, u, w, k, alts, lx, "layer" if lx else None, t) for i, u, w, k, alts, lx in tokens])
    return pipeline.Stage("fx-corpus", CORPUS_SCHEMA, run)


def h_build(tmp_path, join_yaml: str = H_JOIN, tokens=H_TOKENS):
    store = write(tmp_path / "fx-open", {
        P + "lects.yaml": LECTS, P + "orthography.yaml": ORTHOGRAPHY, P + "lexicon-fxj.yaml": H_LEXICON,
        P + "verb-slots.yaml": H_SLOTS, P + "generation-fxj.yaml": GEN.split("  - {operation: veto")[0],
        ".lectkit/join.yaml": join_yaml})
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [h_corpus(tokens), model.STAGE, cells.STAGE, join.STAGE])
    return db.connect_ro(store)


def test_each_hearing_is_read_for_its_stretches(tmp_path):
    """@AC-join_stage-28. A bare later hearing takes the first's stem; one lexeme between hearings and readings resolves, under alternation or the ground's method; a reading naming another leaves it open; no mark, no reading."""
    assert join._arms("teKo-go/ga", "/", "-") == ["teKo-go", "teKo-ga"]
    assert join._arms("teKo-go//teko-ga", "/", "-") == ["teKo-go", "teko-ga"] and join._arms("tekogo", "/", "-") == []
    assert join._arms("teko/tapo", "/", "") == ["teko", "tapo"]
    c = h_build(tmp_path)
    assert resolution(c, 1) == ("R2", "fx-uncertain", 1)
    assert resolution(c, 2) is None                         # a reading of the first hearing names another lexeme
    assert resolution(c, 3) == ("R1", "alternation", 1)
    c.close()
    plain = h_build(tmp_path / "plain", H_JOIN.replace(", arms: /", ""))
    assert resolution(plain, 1) is None and resolution(plain, 2) == ("R1", "alternation", 1)
    plain.close()


def test_one_headwords_lexemes_are_not_told_apart_by_cuts(tmp_path):
    """@AC-join_stage-29. Open and claiming both; the corpus's identification of the spelling settles it; without the guard the fewest boundaries do."""
    c = h_build(tmp_path)
    assert resolution(c, 4) is None and resolution(c, 5) is None
    assert {r[0] for r in q(c, "SELECT f.lexeme_id FROM token_claim k JOIN form f ON f.id = k.form_id "
                               "WHERE k.token_id = 4")} == {"Q1", "Q2"}
    c.close()
    named = h_build(tmp_path / "named", tokens=H_TOKENS + [(6, 1, "kanago", "kanago", None, "Q2")])
    assert resolution(named, 4) == ("Q2", "fx-homograph", 2) and resolution(named, 6) == ("Q2", "glosser", 2)
    named.close()
    plain = h_build(tmp_path / "plain", H_JOIN.replace("homographs: {method: fx-homograph}\n", ""))
    assert resolution(plain, 4) == ("Q1", "default", 2)
    plain.close()


def test_a_word_lists_gloss_that_names_another_word(tmp_path):
    """@AC-join_stage-30. No cell attested and the cell contested; an ending taken off, the letters compared, a phrase, a glosser and a document that is no word list attest."""
    c = h_build(tmp_path)
    assert resolution(c, 10) == ("Z1", "unique_surface", 1)          # the token is still read as its spelling
    assert cell(c, "Z1", "one")[:2] == ("unexamined", "contested")
    for lexeme in ("Z2", "Z3", "Z4", "Z5", "Z6", "R2"):           # R2: a unit of two words
        assert cell(c, lexeme, "one")[0] == "attested", lexeme
    c.close()
    off = h_build(tmp_path / "off", H_JOIN.split("wordlist_gloss")[0])
    assert cell(off, "Z1", "one")[0] == "attested"
    off.close()
