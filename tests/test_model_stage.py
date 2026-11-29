"""Tests for the model stage, on abstract fixture stores (tier ids fx-*, labels such as stemA)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import db, formats, model_readers, pipeline, tiers  # noqa: E402
from lectkit.stages import model  # noqa: E402

P = "paradigm/"

LEXICON = """
words:
  - lexeme_id: stemA
    headword: stemA-hw
    gloss: glossA
    part_of_speech: [noun, adjective]
    senses: [glossA1, glossA2]
    variants: [stemA-v]
    inflecting_variants: [stemA-iv]
    language: {fx-l1: confirmed, fx-l2: not_expected}
    works: {fx-work: w1}
    denotes: person
    merged_from: [old-1, old-2]
    features: {fx-f: true}
  - lexeme_id: stemB
    headword: stemB-hw
    gloss: glossB
    part_of_speech: [noun]
    derived_from: {lexeme: stemA, slot: fx-slot, relation: extended}
"""
SLOTS = """
noun_slots:
  - {name: fx-slot, group: core, parts: [part-1, part-2], alt_parts: [part-3], host: person}
  - {name: fx-slot2, group: stacked, parts: []}
"""
FILES = {
    P + "lexicon-fx.yaml": LEXICON,
    P + "noun-slots.yaml": SLOTS,
    P + "fx-unclaimed.yaml": "words:\n  - {lexeme_id: stemU, headword: stemU-hw}\n",
    P + "fx-extra.yaml": "words:\n  - {lexeme_id: stemX, headword: stemX-hw, gloss: glossX}\n",
    P + "lects/fx-l3/lexicon.yaml":
        "lect: fx-l3\nwords:\n  - {id: 'fx-l3:stemC', headword: stemC-hw, gloss: glossC, pos: noun}\n",
    P + "lects.yaml":
        "lects:\n  - id: fx-l1\n    name: Lect One\n"
        "    other_names: [{form: Lect-1}, {form: L-One, by: [fx-work]}]\n"
        "  - {id: fx-l3, name: Lect Three}\n"
        "ambiguous_names: [{form: Lect, lects: [fx-l1, fx-l3]}]\n",
    P + "fx-classes.yaml":
        "classes:\n  classA:\n    description: the A class\n    subtypes:\n      sub1:\n"
        "        description: after a\n        cell-1: sfx-1\n        cell-2: [sfx-2, sfx-3]\n"
        "finals: {cell-9: sfx-9}\n",
    P + "fx-cases.yaml": "cases_by_final:\n  fin-1: {cell-1: sfx-1}\nlinker: sfx-l\n",
    P + "fx-rules.yaml":
        "exceptions:\n  - {headword: stemA-hw, labels: [fx-label], overrides: {cell-1: sfx-7}}\n"
        "label_descriptions: {fx-label: an exception}\n",
    P + "suffix-allomorphs.yaml":
        "suffixes:\n  - {surface: sfx-1, canonical: sfx-0, gloss: glossS}\n",
    P + "suffix-families.yaml":
        "families:\n  - {canonical: sfx-0, variants: [sfx-0, sfx-1, sfx-2, sfx-1]}\n"
        "  - {canonical: sfx-5, variants: [sfx-6]}\n  - {canonical: sfx-8}\n",
    P + "morphotactics.yaml":
        "noun_continuations:\n  - {from: fx-slot, to: fx-slot2}\n"
        "excluded:\n  - {from: fx-slot2, to: fx-slot, reason: never}\n",
    P + "orthography.yaml":
        "graphemes:\n  - {grapheme: a, kind: vowel}\n  - {grapheme: ng, kind: consonant}\n"
        "break_marker: '.'\n",
    P + "historical_spelling_fx-rec.yaml":
        "source: {author: Recorder One, date: '1900', language: Lect One, tier: low}\n"
        "grapheme_rules:\n"
        "  - {id: r1, historical: [oo], modern: [u, uu], confidence: high, context: any}\n"
        "word_list:\n  - {historical: stemoo, modern: [stemu], meaning: glossA, source: p. 1}\n",
    P + "fx-reg.yaml": "source: {spelling_field: fx-as-written}\n"
                       "grapheme_correspondences:\n  - {id: r1, historical: [ee], modern: [ii]}\n"
                       "word_list:\n  - {fx-as-written: stemee, modern: [stemi]}\n"
                       "  - {historical: [stemaa], fx-as-written: fx-other, modern: [stema]}\n",
    P + "fx-sounds.yaml":
        "segments:\n  a: {type: vowel, length: short, phonemic: a, phonetic: a}\n"
        "  ng: {type: consonant, place: velar, manner: nasal, alternatives: [n]}\n"
        "resolutions:\n  - {id: res-1, when: {segment: n, followed_by: [g]}, becomes: ng}\n"
        "allophony:\n  - {id: allo-1, segment: a, becomes: e, default: 'off',"
        " environment: {right: [y]}}\n"
        "suprasegmentals: {primary: \"'\"}\n",
    P + "phoneme-sequences.yaml": "initial: [b a, ng a]\nfinal: [a ng]\n",
    P + "fx-contours.yaml":
        "contours:\n  2:\n    none: {confidence: stated, pitch: {median: [0.1, -0.1]}}\n"
        "    1: {confidence: stated}\nunits: {pitch: semitones}\n",
    P + "fx-closed.yaml":
        "pronoun_paradigm:\n  - family: FX-1\n    stem: stemP-\n"
        "    cells: {cell-1: {filled_by: stemA, note: n}, cell-2: stemB}\n"
        "subject_expression: {rules: [{families: [FX-1], clause: statement}]}\n",
    P + "constructions.yaml":
        "version: 1\nconstructions:\n  - id: fx-cx\n    name: fx construction\n"
        "    licence: {lexeme: stemA}\n    meaning: m\n    gloss_frame: <role-1> acts\n"
        "    roles:\n      - {name: role-1, macro: AGENT, core: true, required: false,"
        " marking: [{host: nominal, slot: fx-slot}], claim: c, falsifier: f}\n"
        "operators:\n  - {id: fx-op, name: fx operator, claim: c, falsifier: f}\n",
    P + "lects/fx-l3/constructions.yaml":
        "lect: fx-l3\nconstructions:\n  - {id: fx-cx, kind: phrase, roles: [{name: head}]}\n",
    P + "fx-loans.yaml":
        "loan_verbs:\n  - {loan_form: stemL, source_language: Other, gloss: glossL}\n"
        "adaptation_rules:\n  consonants:\n    - {from: f, to: b, evidence: [stemL]}\n",
    P + "links/lexical_fx-l1_fx-l3.yaml":
        "a_lect: fx-l1\nb_lect: fx-l3\nlinks:\n"
        "  - {a: stemA, b: 'fx-l3:stemC', status: cognate, via: [fx.a]}\n",
    P + "fx-compounds.yaml":
        "roots:\n  - {form: root-1, gloss: glossR}\n"
        "compositions:\n  - {lexeme: stemA, modifier: mod-1, root: root-1, status: proposed}\n"
        "not_composed:\n  - {lexeme: stemB, root: root-1, why: w}\n",
    P + "fx-roles.yaml":
        "version: 1\nroles:\n  - {id: AGENT, core_capable: true}\n"
        "unmapped:\n  - {label: fx-odd}\nlabels: {AGENT: doer}\n",
    ".lectkit/formats.yaml":
        "files:\n"
        "  - {path: paradigm/fx-extra.yaml, format: lexicon}\n"
        "  - {path: paradigm/fx-cases.yaml, format: case-tables}\n"
        "  - {path: paradigm/fx-rules.yaml, format: lexeme-rules}\n"
        "  - {path: paradigm/fx-reg.yaml, format: historical-spelling}\n"
        "  - {path: paradigm/fx-sounds.yaml, format: phonology}\n"
        "  - {path: paradigm/fx-contours.yaml, format: accent-contours}\n"
        "  - {path: paradigm/fx-closed.yaml, format: closed-paradigms}\n"
        "  - {path: paradigm/fx-loans.yaml, format: loanwords}\n"
        "  - {path: paradigm/fx-compounds.yaml, format: compounds}\n"
        "  - {path: paradigm/fx-roles.yaml, format: role-register}\n",
}


def write(store: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        f = store / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    return store


def build(store: Path) -> None:
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [model.STAGE])


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    """One store holding a small file of every format, built once."""
    store = write(tmp_path_factory.mktemp("stores") / "fx-open", FILES)
    build(store)
    c = db.connect_ro(store)
    yield c
    c.close()


def q(con, sql: str, *args) -> list[tuple]:
    return [tuple(r) for r in con.execute(sql, args)]


def test_every_file_is_listed_with_its_format(con):
    """@AC-model_stage-1. One model_file row for each file, with its format and tier."""
    rows = dict((p, (f, t)) for p, f, t in q(con, "SELECT path, format, tier FROM model_file"))
    assert rows[P + "lexicon-fx.yaml"] == ("lexicon", "fx-open")
    assert rows[P + "noun-slots.yaml"] == ("slot-table", "fx-open")
    assert set(rows) == {r for r in FILES if r.startswith(P)}


def test_an_unclaimed_file_is_listed_and_not_read(con):
    """@AC-model_stage-2. No format, and nothing from the file in any table."""
    assert q(con, "SELECT format FROM model_file WHERE path = ?", P + "fx-unclaimed.yaml") == [(None,)]
    assert q(con, "SELECT 1 FROM lexeme WHERE id = 'stemU'") == []
    assert q(con, "SELECT 1 FROM model_record WHERE file = ?", P + "fx-unclaimed.yaml") == []


def test_the_project_map_claims_a_file(con):
    """@AC-model_stage-3. A file the store's own map names is read by that format."""
    assert q(con, "SELECT headword, file FROM lexeme WHERE id = 'stemX'") == [
        ("stemX-hw", P + "fx-extra.yaml")]
    assert q(con, "SELECT format FROM model_file WHERE path = ?", P + "fx-extra.yaml") == [("lexicon",)]


def test_a_lexeme_with_its_senses_variants_and_expectations(con):
    """@AC-model_stage-4. The lexeme row, its child rows in file order, and its other fields as properties."""
    assert q(con, "SELECT headword, gloss, file, ord, lect, tier FROM lexeme WHERE id = 'stemA'") == [
        ("stemA-hw", "glossA", P + "lexicon-fx.yaml", 0, None, "fx-open")]
    assert q(con, "SELECT ord, pos FROM lexeme_pos WHERE lexeme_id = 'stemA' ORDER BY ord") == [
        (0, "noun"), (1, "adjective")]
    assert q(con, "SELECT ord, sense FROM lexeme_sense WHERE lexeme_id = 'stemA' ORDER BY ord") == [
        (0, "glossA1"), (1, "glossA2")]
    assert q(con, "SELECT kind, form FROM lexeme_variant WHERE lexeme_id = 'stemA' ORDER BY kind") == [
        ("inflecting_variants", "stemA-iv"), ("variants", "stemA-v")]
    assert q(con, "SELECT lect, status FROM lexeme_lect WHERE lexeme_id = 'stemA' ORDER BY lect") == [
        ("fx-l1", "confirmed"), ("fx-l2", "not_expected")]
    assert q(con, "SELECT work, ref FROM lexeme_work WHERE lexeme_id = 'stemA'") == [("fx-work", "w1")]
    assert q(con, "SELECT name, ord, value FROM lexeme_property WHERE lexeme_id = 'stemA'"
                  " ORDER BY name, ord") == [
        ("denotes", 0, "person"), ("features", 0, '{"fx-f": true}'),
        ("merged_from", 0, "old-1"), ("merged_from", 1, "old-2")]


def test_a_derivation_link(con):
    """@AC-model_stage-5. The derived lexeme names its base and the base's slot."""
    assert q(con, "SELECT lexeme_id, base_id, slot, relation, status FROM lexeme_derivation") == [
        ("stemB", "stemA", "fx-slot", "extended", None)]


def test_a_lects_own_lexicon(con):
    """@AC-model_stage-6. The lexeme carries the lect its file names, and a single part of speech is a row."""
    assert q(con, "SELECT headword, lect FROM lexeme WHERE id = 'fx-l3:stemC'") == [("stemC-hw", "fx-l3")]
    assert q(con, "SELECT ord, pos FROM lexeme_pos WHERE lexeme_id = 'fx-l3:stemC'") == [(0, "noun")]


def test_the_lect_register(con):
    """@AC-model_stage-7. Lects in order, and each one's other names in order."""
    assert q(con, "SELECT id, name, ord FROM lect ORDER BY ord") == [
        ("fx-l1", "Lect One", 0), ("fx-l3", "Lect Three", 1)]
    assert q(con, "SELECT ord, form FROM lect_name WHERE lect_id = 'fx-l1' ORDER BY ord") == [
        (0, "Lect-1"), (1, "L-One")]
    assert json.loads(q(con, "SELECT data FROM lect_name WHERE form = 'L-One'")[0][0])["by"] == ["fx-work"]


def test_inflection_classes_become_rule_rows(con):
    """@AC-model_stage-8. A row for each cell value, a list in its order, and descriptions kept apart."""
    f = P + "fx-classes.yaml"
    assert q(con, "SELECT class, subtype, description FROM inflection_class WHERE file = ?"
                  " ORDER BY subtype", f) == [("classA", None, "the A class"), ("classA", "sub1", "after a")]
    assert q(con, "SELECT class, subtype, slot, ord, suffix FROM rule WHERE file = ? ORDER BY id", f) == [
        ("classA", "sub1", "cell-1", 0, "sfx-1"),
        ("classA", "sub1", "cell-2", 0, "sfx-2"), ("classA", "sub1", "cell-2", 1, "sfx-3")]


def test_suffix_shapes_by_stem_final(con):
    """@AC-model_stage-9. A rule row for each final and cell, with no subtype."""
    assert q(con, "SELECT class, subtype, slot, suffix FROM rule WHERE file = ?", P + "fx-cases.yaml") == [
        ("fin-1", None, "cell-1", "sfx-1")]


def test_rows_about_one_lexeme(con):
    """@AC-model_stage-10. The row is kept under its file, list and headword, as JSON."""
    (file, section, hw, data), = q(con, "SELECT file, section, headword, data FROM rule_row")
    assert (file, section, hw) == (P + "fx-rules.yaml", "exceptions", "stemA-hw")
    assert json.loads(data)["overrides"] == {"cell-1": "sfx-7"}


def test_a_slot_table(con):
    """@AC-model_stage-11. Slots with table, group and place, and parts with alternatives marked."""
    assert q(con, "SELECT slot_table, name, ord, grp FROM slot ORDER BY ord") == [
        ("noun_slots", "fx-slot", 0, "core"), ("noun_slots", "fx-slot2", 1, "stacked")]
    assert q(con, "SELECT slot, alt, ord, part FROM slot_part ORDER BY alt, ord") == [
        ("fx-slot", 0, 0, "part-1"), ("fx-slot", 0, 1, "part-2"), ("fx-slot", 1, 0, "part-3")]
    assert json.loads(q(con, "SELECT data FROM slot WHERE name = 'fx-slot'")[0][0])["host"] == "person"


def test_suffix_allomorphs_and_order(con):
    """@AC-model_stage-12. Each surface with its canonical form, and each pair under its list's name."""
    assert q(con, "SELECT surface, canonical, gloss FROM suffix") == [("sfx-1", "sfx-0", "glossS")]
    assert q(con, "SELECT section, from_slot, to_slot FROM continuation ORDER BY id") == [
        ("noun_continuations", "fx-slot", "fx-slot2"), ("excluded", "fx-slot2", "fx-slot")]


def test_families_of_suffix_shapes(con, tmp_path):
    """@AC-model_stage-27. A row for each shape of a family, its canonical shape first where it isn't listed."""
    assert q(con, "SELECT canonical, ord, variant, vord FROM suffix_family ORDER BY ord, vord") == [
        ("sfx-0", 0, "sfx-0", 0), ("sfx-0", 0, "sfx-1", 2), ("sfx-0", 0, "sfx-2", 3),
        ("sfx-5", 1, "sfx-5", 0), ("sfx-5", 1, "sfx-6", 1), ("sfx-8", 2, "sfx-8", 0)]
    write(tmp_path / "fx-open", {P + "suffix-families.yaml": "families:\n  - {variants: [sfx-1]}\n"})
    with pytest.raises(pipeline.BuildError, match="suffix-families.yaml: families: record #0 has no canonical"):
        build(tmp_path / "fx-open")


def test_orthography_graphemes(con):
    """@AC-model_stage-13. Graphemes in order with their kind, and the rest of the file kept as JSON."""
    assert q(con, "SELECT grapheme, kind, ord FROM grapheme ORDER BY ord") == [
        ("a", "vowel", 0), ("ng", "consonant", 1)]
    assert q(con, "SELECT section, data FROM model_record WHERE file = ?", P + "orthography.yaml") == [
        ("break_marker", '"."')]


def test_a_spelling_register(con):
    """@AC-model_stage-14. The register is named from the file, with its rules and word list."""
    assert q(con, "SELECT register, author, year, language, reliability FROM spelling_register"
                  " ORDER BY register") == [
        ("fx-rec", "Recorder One", "1900", "Lect One", "low"), ("fx-reg", None, None, None, None)]
    assert q(con, "SELECT section, rule_id, historical, modern, context, confidence FROM spelling_rule"
                  " WHERE register = 'fx-rec'") == [
        ("grapheme_rules", "r1", '["oo"]', '["u", "uu"]', "any", "high")]
    assert q(con, "SELECT section FROM spelling_rule WHERE register = 'fx-reg'") == [
        ("grapheme_correspondences",)]
    assert q(con, "SELECT register, historical, modern, meaning, source FROM historical_form "
                  "WHERE register = 'fx-rec'") == [("fx-rec", '["stemoo"]', '["stemu"]', "glossA", "p. 1")]


def test_a_register_names_its_spelling_field(con):
    """@AC-model_stage-26. The header's field is read; the format's own field wins where a row has it."""
    assert q(con, "SELECT historical, modern FROM historical_form WHERE register = 'fx-reg' ORDER BY ord") == [
        ('["stemee"]', '["stemi"]'), ('["stemaa"]', '["stema"]')]


def test_the_sound_model(con):
    """@AC-model_stage-15. Segments, resolutions, rules, sequences by position, and contours."""
    assert q(con, "SELECT phoneme, ord, type, place, manner, length, alternatives FROM phon_segment"
                  " ORDER BY ord") == [
        ("a", 0, "vowel", None, None, "short", "[]"),
        ("ng", 1, "consonant", "velar", "nasal", None, '["n"]')]
    assert q(con, "SELECT id, segment, followed_by, becomes FROM phon_resolution") == [
        ("res-1", "n", '["g"]', "ng")]
    assert q(con, "SELECT id, segments, becomes, default_value, environment FROM phon_rule") == [
        ("allo-1", '["a"]', '"e"', "off", '{"right": ["y"]}')]
    assert q(con, "SELECT position, first, second FROM phon_sequence ORDER BY id") == [
        ("initial", "b", "a"), ("initial", "ng", "a"), ("final", "a", "ng")]
    assert q(con, "SELECT syllables, long_at, confidence FROM phon_contour ORDER BY long_at") == [
        ("2", "1", "stated"), ("2", "none", "stated")]
    assert q(con, "SELECT section, key FROM model_record WHERE file = ?", P + "fx-sounds.yaml") == [
        ("suprasegmentals", "primary")]


def test_a_closed_class_paradigm(con):
    """@AC-model_stage-16. The family with its stem, and each cell with the lexeme that fills it."""
    assert q(con, "SELECT section, family, stem FROM closed_paradigm") == [
        ("pronoun_paradigm", "FX-1", "stemP-")]
    assert q(con, "SELECT cell, ord, filled_by FROM closed_paradigm_cell ORDER BY ord") == [
        ("cell-1", 0, "stemA"), ("cell-2", 1, "stemB")]
    assert q(con, "SELECT section FROM model_record WHERE file = ?", P + "fx-closed.yaml") == [
        ("subject_expression",)]


def test_constructions_and_roles(con):
    """@AC-model_stage-17. A construction for each file that holds it, operators from their list, roles with flags."""
    assert q(con, "SELECT file, id, section, kind, name, licence FROM construction ORDER BY file, ord, section") == [
        (P + "constructions.yaml", "fx-cx", "constructions", None, "fx construction", '{"lexeme": "stemA"}'),
        (P + "constructions.yaml", "fx-op", "operators", None, "fx operator", None),
        (P + "lects/fx-l3/constructions.yaml", "fx-cx", "constructions", "phrase", None, None)]
    assert q(con, "SELECT construction_id, name, macro, core, required, marking, claim FROM"
                  " construction_role ORDER BY file") == [
        ("fx-cx", "role-1", "AGENT", 1, 0, '[{"host": "nominal", "slot": "fx-slot"}]', "c"),
        ("fx-cx", "head", None, None, None, None, None)]


def test_loanwords_and_adaptation_rules(con):
    """@AC-model_stage-18. The loan under its list's name, and each adaptation rule as JSON."""
    assert q(con, "SELECT kind, form, source_language, gloss, native_form FROM loanword") == [
        ("loan_verbs", "stemL", "Other", "glossL", None)]
    (section, ord_, rule), = q(con, "SELECT section, ord, rule FROM loan_adaptation_rule")
    assert (section, ord_, json.loads(rule)["to"]) == ("consonants", 0, "b")


def test_lexical_links(con):
    """@AC-model_stage-19. The pair from the file's name, both lects, both ids and the status."""
    assert q(con, "SELECT pair, a_lect, b_lect, a, b, status FROM lexical_link") == [
        ("fx-l1_fx-l3", "fx-l1", "fx-l3", "stemA", "fx-l3:stemC", "cognate")]


def test_compounds(con):
    """@AC-model_stage-20. A row for each lexeme read, under its list's name; roots are kept as JSON."""
    assert q(con, "SELECT section, lexeme_id, root, modifier, status, why FROM lexeme_composition"
                  " ORDER BY section") == [
        ("compositions", "stemA", "root-1", "mod-1", "proposed", None),
        ("not_composed", "stemB", "root-1", None, None, "w")]
    assert q(con, "SELECT section, key FROM model_record WHERE file = ?", P + "fx-compounds.yaml") == [
        ("roots", "root-1")]


def test_what_no_table_holds_is_kept_as_json(con):
    """@AC-model_stage-21. A row for each identified record, unidentified record, mapping entry and single value."""
    assert q(con, "SELECT format, section, key, ord, data FROM model_record WHERE file = ?"
                  " ORDER BY id", P + "fx-roles.yaml") == [
        ("role-register", "version", None, 0, "1"),
        ("role-register", "roles", "AGENT", 0, '{"id": "AGENT", "core_capable": true}'),
        ("role-register", "unmapped", None, 0, '{"label": "fx-odd"}'),
        ("role-register", "labels", "AGENT", 0, '"doer"')]


TIERS = ("register: 1\ntiers:\n"
         " - {id: fx-open, name: Open, sees: [], store: {path: fx-open, remote: allowed}}\n"
         " - {id: fx-a, name: A, sees: [fx-open], store: {path: fx-a, remote: allowed}}\n")


@pytest.fixture
def two(tmp_path):
    """fx-a sees fx-open; fx-a adds a sense, a lexeme and a slot field at the same paths."""
    write(tmp_path / "fx-open", {P + "lexicon-fx.yaml": LEXICON, P + "noun-slots.yaml": SLOTS})
    write(tmp_path / "fx-a", {
        P + "lexicon-fx.yaml":
            "words:\n  - {lexeme_id: stemA, senses: [glossA3]}\n"
            "  - {lexeme_id: stemZ, headword: stemZ-hw, gloss: glossZ}\n",
        P + "noun-slots.yaml": "noun_slots:\n  - {name: fx-slot, stem: stemZ-hw}\n",
        P + "fx-more.yaml": "words:\n  - {lexeme_id: stemY, headword: stemY-hw}\n",
        ".lectkit/formats.yaml": "files:\n  - {path: paradigm/fx-more.yaml, format: lexicon}\n"})
    (tmp_path / "fx-tiers.yaml").write_text(TIERS, encoding="utf-8")
    return tiers.load(tmp_path / "fx-tiers.yaml"), tmp_path


def test_a_higher_tiers_records_carry_its_tier(two):
    """@AC-model_stage-22 @AC-model_stage-3. Added senses and lexemes carry fx-a; the lower build holds neither."""
    reg, root = two
    pipeline.build(reg, "fx-a", [model.STAGE])
    con = db.connect_ro(root / "fx-a")
    assert q(con, "SELECT id, tier FROM lexeme ORDER BY id") == [
        ("stemA", "fx-open"), ("stemB", "fx-open"), ("stemY", "fx-a"), ("stemZ", "fx-a")]
    assert q(con, "SELECT sense, tier FROM lexeme_sense WHERE lexeme_id = 'stemA' ORDER BY ord") == [
        ("glossA1", "fx-open"), ("glossA2", "fx-open"), ("glossA3", "fx-a")]
    assert q(con, "SELECT tier FROM model_file WHERE path = ? ORDER BY tier", P + "lexicon-fx.yaml") == [
        ("fx-a",), ("fx-open",)]
    con.close()
    build(root / "fx-open")
    con = db.connect_ro(root / "fx-open")
    assert q(con, "SELECT id FROM lexeme ORDER BY id") == [("stemA",), ("stemB",)]
    assert q(con, "SELECT sense FROM lexeme_sense WHERE lexeme_id = 'stemA' ORDER BY ord") == [
        ("glossA1",), ("glossA2",)]
    assert q(con, "SELECT DISTINCT tier FROM lexeme_sense") == [("fx-open",)]
    con.close()


def test_a_row_holding_a_whole_record_takes_its_highest_tier(two):
    """@AC-model_stage-23. A slot whose JSON holds a field fx-a added carries fx-a; an untouched slot doesn't."""
    reg, root = two
    pipeline.build(reg, "fx-a", [model.STAGE])
    con = db.connect_ro(root / "fx-a")
    assert q(con, "SELECT name, tier, data ->> 'stem' FROM slot ORDER BY ord") == [
        ("fx-slot", "fx-a", "stemZ-hw"), ("fx-slot2", "fx-open", None)]
    assert q(con, "SELECT DISTINCT tier FROM slot_part") == [("fx-open",)]
    con.close()


@pytest.mark.parametrize("files,higher,msg", [
    ({P + "lexicon-fx.yaml": "words: []\nwords: []\n"}, None, "lexicon-fx.yaml: .*duplicate key"),
    ({P + "lexicon-fx.yaml": "- stemA\n"}, None, "lexicon-fx.yaml: expected a mapping"),
    ({P + "lexicon-fx.yaml": LEXICON},
     {P + "lexicon-fx.yaml": "words:\n  - {lexeme_id: stemA, gloss: changed}\n"},
     "lexicon-fx.yaml: .*can't change a value"),
])
def test_an_unreadable_file_stops_the_build(tmp_path, files, higher, msg):
    """@AC-model_stage-24. The error names the model stage and the file."""
    write(tmp_path / "fx-open", files)
    if higher is None:
        with pytest.raises(pipeline.BuildError, match="stage model: ModelError: paradigm/" + msg):
            build(tmp_path / "fx-open")
        return
    write(tmp_path / "fx-a", higher)
    (tmp_path / "fx-tiers.yaml").write_text(TIERS, encoding="utf-8")
    with pytest.raises(pipeline.BuildError, match="stage model: ModelError: paradigm/" + msg):
        pipeline.build(tiers.load(tmp_path / "fx-tiers.yaml"), "fx-a", [model.STAGE])


def test_every_reader_has_a_format():
    """@AC-model_stage-25. No reader is registered for a format the kit has no schema for."""
    assert set(model_readers.READERS) <= set(formats.load_schemas())
