"""Tests for the corpus stage, on abstract fixture stores (tier ids fx-*).

The fixture orthography and every form in these tests are made up: vowels e and o, a long
vowel ee, a digraph ts, and "." as the break marker.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import db, formats, pipeline, shared_lists, tiers  # noqa: E402
from lectkit.hgrep import Orthography  # noqa: E402
from lectkit.matching import Matcher  # noqa: E402
from lectkit.stages import corpus  # noqa: E402

ORTH = """\
graphemes:
  - {grapheme: e}
  - {grapheme: o}
  - {grapheme: ee}
  - {grapheme: p}
  - {grapheme: t}
  - {grapheme: k}
  - {grapheme: s}
  - {grapheme: m}
  - {grapheme: ts}
break_marker: "."
segment_markers: ["-", "."]
fold: {case: true, marks: true}
"""

SPEAKERS = """\
speakers:
  - {id: sp1, name: Speaker One, role: speaker, lect: fx-a, names: [S. One]}
  - {id: sp2, name: Speaker Two, role: speaker, lect_unsettled: true}
  - {id: iv1, name: Asker One, role: interviewer}
"""

NOTATION = r"""
notations:
  - id: fx
    clause_separator: ";"
    translation_markers: ["=", "- "]
    inline_speakers: [iv1, sp1]
    notes: ['note:[^#]*#']
    other_lect_tags: ['\[other\]']
    unclear: ['x+']
    doubt: "?"
    alternatives: "/"
    working_language: [the, of, pet, met]
    working_share: 0.4
    minimum_length: 3
    exclude_words: [pet]
    not_words: ['(.)\1*']
"""

MAP = """\
lect_labels: {Label A: fx-a}
""" + NOTATION + """
documents:
  - {id: idx, files: ["corpus/*INDEX.md"], reader: none, reason: an index of documents}
  - {id: rec, files: ["corpus/rec/*.md"], reader: record, notation: fx, anchor: "[{id:0>3}]"}
  - id: tr
    files: ["corpus/tr/*.md"]
    reader: transcript
    notation: fx
    lect_fields: [language]
    lect: fx-b
    speakers_field: voices
    unread_if: {retired: "true"}
  - {id: un, files: ["corpus/un/*.md"], reader: units}
"""


def make(store: Path, files: dict[str, str], cmap: str | None = MAP,
         speakers: str | None = SPEAKERS, orth: str | None = ORTH) -> Path:
    for rel, text in {**files, ".lectkit/corpus.yaml": cmap, "corpus/speakers.yaml": speakers,
                      "paradigm/orthography.yaml": orth}.items():
        if text is not None:
            p = store / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
    return store


@pytest.fixture
def store(tmp_path):
    s = tmp_path / "fx-open"
    s.mkdir()
    return s


def build(store: Path):
    reg, audience = pipeline.single_store(store)
    return pipeline.build(reg, audience, [corpus.STAGE])


def q(store: Path, sql: str) -> list[tuple]:
    con = db.connect_ro(store)
    try:
        return [tuple(r) for r in con.execute(sql)]
    finally:
        con.close()


def keys(store: Path) -> list[str]:
    return [r[0] for r in q(store, "SELECT key FROM token ORDER BY utterance_id, ord")]


def transcript(*lines: str, front: str = "") -> dict[str, str]:
    return {"corpus/tr/one.md": (f"---\n{front}---\n" if front else "") + "## T\n\n"
            + "\n".join(lines) + "\n"}


RECORD = """\
---
id: 7
speaker: Speaker One
---

# Kepo tosem pet-so.

**Translation:** A  made-up line.

## Analysis

- **Kepo** - kepo . thing [a12]
- **tosem**
  - -em . affix [-b3]
  - tos . other [a40]
  - tos . again [a41]
"""


def test_every_markdown_file_is_a_document(store):
    """@AC-corpus_stage-1. One document per markdown file, with path, reader, frontmatter and tier."""
    make(store, {"corpus/rec/r1.md": RECORD, "corpus/un/deep/u.md": "---\ntitle: fx\n---\ntext\n",
                 "corpus/tr/data.txt": "not a document"})
    build(store)
    assert q(store, "SELECT path, reader, rule, tier FROM document ORDER BY path") == [
        ("corpus/rec/r1.md", "record", "rec", "fx-open"),
        ("corpus/un/deep/u.md", "units", "un", "fx-open")]
    fm = dict(q(store, "SELECT path, frontmatter FROM document"))
    assert json.loads(fm["corpus/rec/r1.md"]) == {"id": 7, "speaker": "Speaker One"}
    assert json.loads(fm["corpus/un/deep/u.md"]) == {"title": "fx"}


def test_documents_without_speech_carry_a_reason(store):
    """@AC-corpus_stage-2. An index rule's reason, and a file no rule claims."""
    make(store, {"corpus/tr/INDEX.md": "# Index\n", "corpus/else/x.md": "# Kepo tosem\n"})
    build(store)
    assert q(store, "SELECT path, reader, rule, unread_reason FROM document ORDER BY path") == [
        ("corpus/else/x.md", "none", None, "no rule in the corpus map claims it"),
        ("corpus/tr/INDEX.md", "none", "idx", "an index of documents")]
    assert q(store, "SELECT count(*) FROM utterance") == [(0,)]


def test_record_becomes_one_utterance(store):
    """@AC-corpus_stage-3. Anchor, speaker, the speaker's lect, headline, translation and tokens."""
    make(store, {"corpus/rec/r1.md": RECORD})
    build(store)
    assert q(store, "SELECT anchor, speaker_id, speaker, lect, text, translation, tier "
                    "FROM utterance") == [
        ("[007]", "sp1", "Speaker One", "fx-a", "Kepo tosem pet-so.", "A made-up line.", "fx-open")]
    assert q(store, "SELECT ord, written, key, tier FROM token ORDER BY ord") == [
        (0, "Kepo", "kepo", "fx-open"), (1, "tosem", "tosem", "fx-open"),
        (2, "pet-so", "pet.so", "fx-open")]
    assert q(store, "SELECT id, name, role, lect, lect_unsettled, tier FROM speaker ORDER BY id") == [
        ("iv1", "Asker One", "interviewer", None, 0, "fx-open"),
        ("sp1", "Speaker One", "speaker", "fx-a", 0, "fx-open"),
        ("sp2", "Speaker Two", "speaker", None, 1, "fx-open")]


def test_record_analysis_names_lexemes(store):
    """@AC-corpus_stage-4. The first id under a word that isn't an affix's; none for an unlisted word."""
    make(store, {"corpus/rec/r1.md": RECORD,
                 "corpus/rec/r2.md": "---\nid: 8\n---\n# Kepo\n"})
    build(store)
    assert q(store, "SELECT t.key, t.lexeme FROM token t JOIN utterance u ON u.id = t.utterance_id "
                    "ORDER BY u.id, t.ord") == [
        ("kepo", "a12"), ("tosem", "a40"), ("pet.so", None), ("kepo", None)]
    assert q(store, "SELECT anchor, speaker, lect, translation FROM utterance "
                    "ORDER BY id")[1] == ("[008]", None, None, None)


def test_record_without_a_headline(store):
    """@AC-corpus_stage-5. No headline: a document with a reason and no utterances."""
    make(store, {"corpus/rec/r1.md": "---\nid: 1\n---\n\n**Translation:** fx\n"})
    build(store)
    assert q(store, "SELECT reader, unread_reason FROM document") == [("record", "it has no headline")]
    assert q(store, "SELECT count(*) FROM utterance") == [(0,)]


def test_transcript_yields_recorded_speakers_lines(store):
    """@AC-corpus_stage-6. Recorded speakers' lines are utterances; an interviewer's aren't."""
    make(store, transcript(
        "### Heading", "",
        "- `T1 1.5` **Asker One:** the  word of kepo",
        "- `T1 2.5` **S. One:** kepo   tosem",
        "not a bullet",
        "- a bullet with no anchor",
        "- `T1 3.5` meko"))
    build(store)
    assert q(store, "SELECT ord, anchor, speaker_id, speaker, text FROM utterance ORDER BY ord") == [
        (0, "T1 2.5", "sp1", "S. One", "kepo tosem"), (1, "T1 3.5", None, None, "meko")]
    assert keys(store) == ["kepo", "tosem", "meko"]


def test_anchor_alone_covers_the_lines_under_it(store):
    """@AC-corpus_stage-7. A lone anchor, with or without an end time, carries to the lines below."""
    make(store, transcript(
        "- kepo before any anchor",
        "- `T1 1.0` - 4.5",
        "- **Speaker One:** kepo",
        "- **Asker One:** the word",
        "- tosem",
        "- `T1 4.5`",
        "- meko"))
    build(store)
    assert q(store, "SELECT anchor, speaker_id, text FROM utterance ORDER BY ord") == [
        ("T1 1.0", "sp1", "kepo"), ("T1 1.0", None, "tosem"), ("T1 4.5", None, "meko")]


@pytest.mark.parametrize("files, where", [
    (transcript("- `T1 1.0` kepo", "- `T1 2.0` **Nobody Known:** kepo"), "corpus/tr/one.md line 4"),
    ({"corpus/rec/r1.md": "---\nid: 1\nspeaker: Nobody Known\n---\n# Kepo\n"}, "corpus/rec/r1.md"),
])
def test_unknown_speaker_stops_the_build(store, files, where):
    """@AC-corpus_stage-8. A name the speakers file doesn't hold is an error naming the file."""
    make(store, files)
    with pytest.raises(pipeline.BuildError, match=f"stage corpus: CorpusError: {where}: names a "
                                                  f"speaker corpus/speakers.yaml doesn't hold"):
        build(store)
    assert not db.live_path(store).exists()


def test_joint_attribution(store):
    """@AC-corpus_stage-9. Two recorded speakers: read, pointing at neither. With an interviewer: not read."""
    make(store, transcript(
        "- `T1 1.0` **Speaker One / Speaker Two:** kepo",
        "- `T1 2.0` **Speaker One / Asker One:** tosem"))
    build(store)
    assert q(store, "SELECT anchor, speaker_id, speaker, lect FROM utterance") == [
        ("T1 1.0", None, "Speaker One / Speaker Two", None)]
    assert keys(store) == ["kepo"]


def test_words_after_a_translation_marker(store):
    """@AC-corpus_stage-10. Each clause is cut at its own marker; the text keeps the whole line."""
    line = "kepo tosem = some thing ; meko - more kepo ; pet-so"
    make(store, transcript(f"- `T1 1.0` **Speaker One:** {line}"))
    build(store)
    assert keys(store) == ["kepo", "tosem", "meko", "pet.so"]
    assert q(store, "SELECT text FROM utterance") == [(line,)]


def test_inline_speaker_codes(store):
    """@AC-corpus_stage-11. An interviewer's code ends the lect; a recorded speaker's takes it up again."""
    make(store, transcript(
        "- `T1 1.0` **Speaker One:** kepo iv1 meko sp1 tosem = again sp1 the met sp1 pet-so iv1 skot"))
    build(store)
    assert keys(store) == ["kepo", "tosem", "pet.so"]


def test_notes_and_other_lect_tags(store):
    """@AC-corpus_stage-12. A note's words and a tagged word aren't tokens."""
    make(store, transcript(
        "- `T1 1.0` **Speaker One:** kepo note: tosem ; meko# skot, [other] , motek",
        "- `T1 2.0` note: kepo tosem#",
        "- `T1 3.0` **Speaker One:**"))
    build(store)
    assert keys(store) == ["kepo", "motek"]
    assert q(store, "SELECT anchor FROM utterance") == [("T1 1.0",)]


def test_unattributed_working_language_line(store):
    """@AC-corpus_stage-13. Above the share an unattributed line isn't read; an attributed one is."""
    make(store, transcript(
        "- `T1 1.0` what was said about kepo",
        "- `T1 2.0` kepo tosem said",
        "- `T1 3.0` **Speaker One:** what was said about kepo",
        "- `T1 4.0` 12.5"))
    build(store)
    assert [r[0] for r in q(store, "SELECT anchor FROM utterance ORDER BY ord")] == [
        "T1 2.0", "T1 3.0", "T1 4.0"]
    assert keys(store) == ["kepo", "tosem", "kepo"]


def test_clause_wholly_in_the_working_language(store, tmp_path, monkeypatch):
    """@AC-corpus_stage-14. A clause of working-language words yields nothing, shared list included."""
    lists = tmp_path / "lists"
    lists.mkdir()
    (lists / "fx-words.txt").write_text("# fx\nsome\nmost\n", encoding="utf-8")
    monkeypatch.setattr(shared_lists, "LIST_DIR", lists)
    make(store, transcript("- `T1 1.0` **Speaker One:** some met of the most ; met kepo ; Most"),
         cmap=MAP.replace("[the, of, pet, met]", '["list:fx-words", the, of, met]'))
    build(store)
    assert keys(store) == ["met", "kepo"]


def test_matching_key():
    """@AC-corpus_stage-15. Case and segment markers go; the break marker stays where it is needed."""
    import yaml
    mt = Matcher(Orthography.from_doc(yaml.safe_load(ORTH), "fx"))
    assert mt.key("Kepo") == mt.key("ke-po") == "kepo"
    assert mt.key("petso") == "petso" and mt.split("petso") == ("p", "e", "ts", "o")
    assert mt.key("pet-so") == mt.key("pet.so") == mt.key("PET.-SO") == "pet.so"
    assert mt.key("pe-ep") == "pe.ep" and mt.key("peep") == "peep"
    assert mt.key("ke.po") == "kepo"
    assert mt.key("kexo") is None and mt.key("-") is None and mt.key("") is None
    bare = Matcher(Orthography(["e", "t", "s", "ts"]))
    assert bare.key("ts") == "ts" and bare.key("TES") == "tes"


def test_words_that_are_not_lect_material(store):
    """@AC-corpus_stage-16. Outside the orthography, too short, excluded, not a word, beside a digit."""
    make(store, transcript("- `T1 1.0` **Speaker One:** kazo ko pet sss 3tosem meko2 kepo"))
    build(store)
    assert q(store, "SELECT ord, key FROM token") == [(6, "kepo")]


def test_doubted_words(store):
    """@AC-corpus_stage-17. Readings joined by the doubt marker and a doubled marker; a question stands."""
    make(store, transcript("- `T1 1.0` **Speaker One:** kepo?tosem meko?? ?skot motek? ; tosem?"))
    build(store)
    assert keys(store) == ["motek", "tosem"]


def test_alternative_hearings(store):
    """@AC-corpus_stage-18. One token per run, keyed by the first reading, with every reading listed."""
    make(store, transcript(
        "- `T1 1.0` **Speaker One:** kepo-te/to, meko//motek-so /skot/ kazo/tosem pet/ko mek / tes"))
    build(store)
    assert q(store, "SELECT ord, written, key, alternates FROM token ORDER BY ord") == [
        (0, "kepo-te/to", "kepote", '["kepote", "kepoto"]'),
        (2, "meko//motek-so", "meko", '["meko", "motekso"]'),
        (4, "skot", "skot", None),
        (5, "kazo/tosem", "tosem", None),
        (9, "mek", "mek", None), (10, "tes", "tes", None)]


def test_a_mark_after_a_word(store):
    """@AC-corpus_stage-58. The mark's name is on the token; the written form and key stay."""
    marks = '    doubt: "?"\n    word_marks: {cut: ["\'", "’"]}'
    make(store, transcript("- `T1 1.0` **Speaker One:** kepo' kepo tosem’"),
         cmap=MAP.replace('    doubt: "?"', marks))
    build(store)
    assert q(store, "SELECT written, key, mark FROM token ORDER BY ord") == [
        ("kepo", "kepo", "cut"), ("kepo", "kepo", None), ("tosem", "tosem", "cut")]


def test_transcript_lect(store):
    """@AC-corpus_stage-19. A mapped label, a label the map doesn't hold, and the rule's default."""
    line = "- `T1 1.0` **Speaker One:** kepo\n"
    make(store, {"corpus/tr/a.md": "---\nlanguage: label a\n---\n" + line,
                 "corpus/tr/b.md": "---\nlanguage: Several\n---\n" + line,
                 "corpus/tr/c.md": "---\ntitle: fx\n---\n" + line})
    build(store)
    assert q(store, "SELECT d.path, d.lect, u.lect FROM document d JOIN utterance u "
                    "ON u.document_id = d.id ORDER BY d.path") == [
        ("corpus/tr/a.md", "fx-a", "fx-a"), ("corpus/tr/b.md", None, None),
        ("corpus/tr/c.md", "fx-b", "fx-b")]


def test_unsettled_speaker_attests_no_lect(store):
    """@AC-corpus_stage-20. An unsettled speaker's lines carry no lect; nor do bare lines beside only them."""
    make(store, {
        "corpus/tr/a.md": "- `T1 1.0` **Speaker Two:** kepo\n- `T1 2.0` **Speaker One:** kepo\n"
                          "- `T1 3.0` tosem\n",
        "corpus/tr/b.md": "- `T2 1.0` **Speaker Two:** kepo\n- `T2 2.0` tosem\n"})
    build(store)
    assert q(store, "SELECT anchor, lect FROM utterance ORDER BY id") == [
        ("T1 1.0", None), ("T1 2.0", "fx-b"), ("T1 3.0", "fx-b"), ("T2 1.0", None), ("T2 2.0", None)]


def test_sole_recorded_speaker_takes_unattributed_lines(store):
    """@AC-corpus_stage-21. One listed recorded speaker: bare lines are theirs. Two: nobody's."""
    make(store, {
        "corpus/tr/a.md": '---\nvoices: ["SP1: Speaker One", "IV1: Asker One", "ZZ: Unlisted"]\n---\n'
                          "- `T1 1.0` kepo\n",
        "corpus/tr/b.md": '---\nvoices: ["SP1: Speaker One", "SP2: Speaker Two"]\n---\n'
                          "- `T2 1.0` kepo\n",
        "corpus/tr/c.md": "---\nvoices: Speaker One\n---\n- `T3 1.0` kepo\n"})
    build(store)
    assert q(store, "SELECT anchor, speaker_id, speaker FROM utterance ORDER BY id") == [
        ("T1 1.0", "sp1", "Speaker One"), ("T2 1.0", None, None), ("T3 1.0", None, None)]


def test_retired_document_is_not_read(store):
    """@AC-corpus_stage-22. A frontmatter field the rule names retires the document, with a reason."""
    make(store, {"corpus/tr/a.md": "---\nretired: true\n---\n- `T1 1.0` kepo\n",
                 "corpus/tr/b.md": "---\nretired: false\n---\n- `T2 1.0` kepo\n"})
    build(store)
    assert q(store, "SELECT path, unread_reason FROM document ORDER BY path") == [
        ("corpus/tr/a.md", "its frontmatter retires it (retired)"), ("corpus/tr/b.md", None)]
    assert q(store, "SELECT anchor FROM utterance") == [("T2 1.0",)]


def test_unit_anchored_document(store):
    """@AC-corpus_stage-23. Each line ending in a caret anchor is an utterance, with no tokens."""
    make(store, {"corpus/un/u.md": "---\ntitle: fx\n---\n# Units\n\n| r1 | Kepo | thing |  ^ab12\n"
                                   "a line with no anchor\n- [p. 1] kepo tosem ^zz90\n^lone\n"})
    build(store)
    assert q(store, "SELECT ord, anchor, text, speaker, lect FROM utterance ORDER BY ord") == [
        (0, "ab12", "| r1 | Kepo | thing |", None, None),
        (1, "zz90", "- [p. 1] kepo tosem", None, None)]
    assert q(store, "SELECT count(*) FROM token") == [(0,)]


def test_higher_store_adds(tmp_path):
    """@AC-corpus_stage-24. Both stores' documents, each with its tier; added speaker and rule are used."""
    make(tmp_path / "fx-open", transcript("- `T1 1.0` **Speaker One:** kepo"))
    make(tmp_path / "fx-a", {"corpus/more/x.md": "- `T9 1.0` **Speaker Three:** tosem meko\n"},
         cmap='documents:\n  - {id: more, files: ["corpus/more/*.md"], reader: transcript, '
              'notation: fx}\n',
         speakers="speakers:\n  - {id: sp3, name: Speaker Three, role: speaker}\n", orth=None)
    regfile = tmp_path / "tiers.yaml"
    regfile.write_text(
        "register: 1\ntiers:\n"
        " - {id: fx-open, name: Open, store: {path: fx-open, remote: allowed}}\n"
        " - {id: fx-a, name: A, sees: [fx-open], store: {path: fx-a, remote: allowed}}\n",
        encoding="utf-8")
    pipeline.build(tiers.load(regfile), "fx-a", [corpus.STAGE])
    top = tmp_path / "fx-a"
    assert q(top, "SELECT path, rule, tier FROM document ORDER BY path") == [
        ("corpus/more/x.md", "more", "fx-a"), ("corpus/tr/one.md", "tr", "fx-open")]
    assert q(top, "SELECT anchor, speaker_id, tier FROM utterance ORDER BY anchor") == [
        ("T1 1.0", "sp1", "fx-open"), ("T9 1.0", "sp3", "fx-a")]
    assert q(top, "SELECT key, tier FROM token ORDER BY key") == [
        ("kepo", "fx-open"), ("meko", "fx-a"), ("tosem", "fx-a")]
    assert dict(q(top, "SELECT id, tier FROM speaker")) == {
        "sp1": "fx-open", "sp2": "fx-open", "iv1": "fx-open", "sp3": "fx-a"}


@pytest.mark.parametrize("change, message", [
    ({"cmap": MAP.replace("reader: units", "reader: fx-unknown")},
     r"\.lectkit/corpus\.yaml: un: the kit has no reader 'fx-unknown'"),
    ({"cmap": MAP.replace("reader: record, notation: fx", "reader: record, notation: fx-none")},
     r"\.lectkit/corpus\.yaml: rec: no notation 'fx-none'"),
    ({"orth": None}, r"\.lectkit/corpus\.yaml: rec: reading words needs paradigm/orthography\.yaml"),
    ({"orth": "break_marker: '.'\n"}, r"paradigm/orthography\.yaml: an orthography needs"),
    ({"speakers": "speakers:\n  - {id: sp1, name: Speaker One}\n"},
     r"corpus/speakers\.yaml: sp1: a speaker needs a name and a role"),
    ({"speakers": "speakers:\n  - {id: sp1, id: sp2}\n"}, r"corpus/speakers\.yaml: line 2"),
    ({"cmap": "documents: 3\n"}, r"\.lectkit/corpus\.yaml: documents must be a list"),
    ({"cmap": MAP.replace("'note:[^#]*#'", "'note:[^#*#'")},
     r"\.lectkit/corpus\.yaml: notation fx: not a valid pattern"),
    ({"cmap": MAP.replace("[iv1, sp1]", "[iv1, fx-nobody]")},
     r"\.lectkit/corpus\.yaml: notation fx: inline speaker 'fx-nobody' isn't in"),
])
def test_unreadable_store_stops_the_build(store, change, message):
    """@AC-corpus_stage-25. A bad corpus map, speakers file or orthography is an error naming the file."""
    make(store, {"corpus/rec/r1.md": RECORD}, **change)
    with pytest.raises(pipeline.BuildError, match="stage corpus: CorpusError: " + message):
        build(store)


def test_unreadable_and_missing_frontmatter(store):
    """@AC-corpus_stage-26. Bad frontmatter: a reason and no utterances. None: read with none."""
    make(store, {"corpus/tr/a.md": "---\nx: 1\nx: 2\n---\n- `T1 1.0` kepo\n",
                 "corpus/tr/b.md": "- `T2 1.0` kepo\n",
                 "corpus/tr/c.md": "---\n- a list\n---\n- `T3 1.0` kepo\n"})
    build(store)
    assert q(store, "SELECT path, frontmatter, unread_reason FROM document ORDER BY path") == [
        ("corpus/tr/a.md", "{}", "its frontmatter can't be read"),
        ("corpus/tr/b.md", "{}", None), ("corpus/tr/c.md", "{}", None)]
    assert [r[0] for r in q(store, "SELECT anchor FROM utterance ORDER BY id")] == ["T2 1.0", "T3 1.0"]


def test_corpus_map_and_speakers_are_kit_formats():
    """@AC-corpus_stage-27. Both files have a kit format whose records join on id."""
    schemas = formats.load_schemas()
    cmap = formats.format_for(".lectkit/corpus.yaml", schemas)
    who = formats.format_for("corpus/speakers.yaml", schemas)
    assert (cmap.name, who.name) == ("corpus-map", "speakers")
    assert cmap.key_for(("documents",)) == cmap.key_for(("notations",)) == "id"
    assert who.key_for(("speakers",)) == "id"


def test_store_with_no_corpus(store):
    """@AC-corpus_stage-28. No corpus folder and no map: four empty tables."""
    rep = build(store)
    assert rep.stages == [("corpus", 0)]
    assert q(store, "SELECT (SELECT count(*) FROM document), (SELECT count(*) FROM utterance), "
                    "(SELECT count(*) FROM token), (SELECT count(*) FROM speaker)") == [(0, 0, 0, 0)]


def test_rule_with_no_notation(store):
    """@AC-corpus_stage-30. With no notation nothing is cut, and graphemes alone decide a token."""
    make(store, {"corpus/plain/p.md": "- `T1 1.0` what was the kepo = to? ; pet/ko sss\n"},
         cmap='documents:\n  - {id: plain, files: ["corpus/plain/*.md"], reader: transcript}\n')
    build(store)
    assert keys(store) == ["kepo", "to", "pet", "ko", "sss"]
    assert q(store, "SELECT lect, speaker FROM utterance") == [(None, None)]


def test_record_that_cannot_fill_its_anchor(store):
    """@AC-corpus_stage-29. A record without the field the anchor format names is an error."""
    make(store, {"corpus/rec/r1.md": "---\ntitle: fx\n---\n# Kepo\n"})
    with pytest.raises(pipeline.BuildError, match="stage corpus: CorpusError: corpus/rec/r1.md: its "
                                                  "frontmatter doesn't fill the rule's anchor"):
        build(store)


# ─── The project's layer ──────────────────────────────────────────────────────

LAYERS = """
layers:
  block: "**Reading**"
  block_fields: {spelling: text, gloss: gloss, parts: morphemes, lect: lect}
  section: ["<!-- fx:start -->", "<!-- fx:end -->"]
  tables: {reading: reading, word: lexeme, part: role}
  columns: {line: unit, unit: unit, as written: written, reads: reading, word: lexeme,
            slot: slot, part: role, by: author, sure: confidence}
  marks: {(open): unresolved, (other): other-lect}
  unsettled: [low]
"""
LMAP = MAP + LAYERS
TOKEN_HEAD = "Line | As written | Reads | Sure"
WORD_HEAD = "Line | As written | Word | Sure"


def table(name: str, scope: str, header: str, *rows: str) -> str:
    return (f"### {name} — {scope}\n\nSome words about the table.\n\n| {header} |\n|---|---|\n"
            + "".join(f"| {r} |\n" for r in rows))


def project(*tables: str) -> str:
    return "\n<!-- fx:start -->\n## The project's own reading\n\n" + "\n".join(tables) \
        + "<!-- fx:end -->\n"


def analysis(store: Path) -> list[tuple]:
    return q(store, "SELECT kind, scope, unit, written, field, value, reached, status "
                    "FROM analysis ORDER BY id")


def test_block_gives_a_record_a_project_reading(store):
    """@AC-corpus_stage-31. The recorded text stays; the reading, gloss and date sit beside it."""
    block = ("\n**Reading** (2030-01-02)\nspelling: Kepo meko.\ngloss: >-\n  A new\n  line.\n"
             "why: it was misheard\n")
    make(store, {"corpus/rec/r1.md": RECORD + block}, cmap=LMAP)
    build(store)
    assert q(store, "SELECT text, translation, project_text, project_gloss, project_morphemes, "
                    "project_lect, analysis_dated FROM utterance") == [
        ("Kepo tosem pet-so.", "A made-up line.", "Kepo meko.", "A new line.", None, None,
         "2030-01-02")]
    assert q(store, "SELECT written, key, lexeme, lexeme_source, lexeme_form, lexeme_gloss "
                    "FROM token ORDER BY ord") == [
        ("Kepo", "kepo", "a12", "analysis", "kepo", "thing"), ("meko", "meko", None, None, None, None)]
    assert analysis(store) == [
        ("block", "section", None, None, "text", "Kepo meko.", 1, "applied"),
        ("block", "section", None, None, "gloss", "A new line.", 1, "applied")]


def test_block_scopes_in_a_transcript(store):
    """@AC-corpus_stage-32. File, section and unit blocks each reach their own utterances."""
    make(store, transcript(
        "**Reading** (2030-01-01)", "scope: file", "lect: Label A", "",
        "### Part one", "- `T1 1.0` **Speaker One:** kepo",
        "### Part two", "", "**Reading** (2030-01-03)", "lect: FX-Other", "",
        "- `T1 2.0` **Speaker One:** tosem", "- `T1 3.0` **Speaker One:** meko", "",
        "**Reading** (2030-01-04)", "unit: t1  3.0", "spelling: motek", "parts: mot-ek"), cmap=LMAP)
    build(store)
    assert q(store, "SELECT anchor, section, text, project_text, project_morphemes, project_lect, "
                    "analysis_dated FROM utterance ORDER BY ord") == [
        ("T1 1.0", "Part one", "kepo", None, None, "fx-a", "2030-01-01"),
        ("T1 2.0", "Part two", "tosem", None, None, "fx-other", "2030-01-03"),
        ("T1 3.0", "Part two", "meko", "motek", "mot-ek", "fx-other", "2030-01-04")]
    assert keys(store) == ["kepo", "tosem", "motek"]
    assert [(r[1], r[4], r[6]) for r in analysis(store)] == [
        ("file", "lect", 3), ("section", "lect", 2), ("unit", "text", 1), ("unit", "morphemes", 1)]


def test_token_record_corrects_a_key(store):
    """@AC-corpus_stage-33. The written form stays; the key comes from the reading; two words, two tokens."""
    make(store, {"corpus/tr/one.md": "- `T1 1.0` **Speaker One:** kepox tosem\n"
                                     "- `T1 2.0` **Speaker One:** kepo\n"
                                     "- `T1 3.0` **Speaker One:** kepotosem\n"
                 + project(table("Reading", "token", TOKEN_HEAD, "T1 1.0 | kepox | meko | high",
                                 TOKEN_HEAD, "T1 3.0 | kepotosem | kepo tosem | high"))},
         cmap=LMAP)
    build(store)
    assert q(store, "SELECT u.anchor, t.ord, t.written, t.key, t.reading FROM token t "
                    "JOIN utterance u ON u.id = t.utterance_id ORDER BY t.id") == [
        ("T1 1.0", 0, "kepo", "meko", "meko"), ("T1 1.0", 1, "tosem", "tosem", None),
        ("T1 2.0", 0, "kepo", "kepo", None),
        ("T1 3.0", 0, "kepotosem", "kepo", "kepo tosem"),
        ("T1 3.0", 0, "kepotosem", "tosem", "kepo tosem")]
    assert q(store, "SELECT text FROM utterance ORDER BY ord")[0] == ("kepox tosem",)
    assert [r[-1] for r in analysis(store)] == ["applied", "applied"]


def test_token_record_marks_a_word(store):
    """@AC-corpus_stage-34. A marked word is a token with a status, where it is lect material."""
    make(store, {"corpus/tr/one.md": "- `T1 1.0` **Speaker One:** kepo tosem kazo meko\n"
                 + project(table("Reading", "token", TOKEN_HEAD, "T1 1.0 | kepo | (open) | low",
                                 "T1 1.0 | Tosem | (Other) |", "T1 1.0 | kazo | (open) |"))},
         cmap=LMAP)
    build(store)
    assert q(store, "SELECT written, key, status, reading FROM token ORDER BY id") == [
        ("kepo", "kepo", "unresolved", None), ("tosem", "tosem", "other-lect", None),
        ("meko", "meko", None, None)]
    assert [(r[5], r[6], r[7]) for r in analysis(store)] == [
        ("(open)", 1, "applied"), ("(Other)", 1, "applied"), ("(open)", 1, "applied")]


def test_reading_settles_an_open_run(store):
    """@AC-corpus_stage-35. A run of alternatives, or a doubted run, becomes one token from its reading."""
    make(store, {"corpus/tr/one.md": "- `T1 1.0` **Speaker One:** kepo/meko, tosem??mek 2pet/ko skot\n"
                 + project(table("Reading", "token", TOKEN_HEAD, "T1 1.0 | kepo/meko | motek | high",
                                 "T1 1.0 | tosem??mek | tosem | high", "T1 1.0 | skot | (open) |",
                                 "T1 1.0 | 2pet/ko | motek | high"))}, cmap=LMAP)
    build(store)
    assert q(store, "SELECT ord, written, key, alternates, reading, status FROM token ORDER BY id") == [
        (0, "kepo/meko", "motek", None, "motek", None),
        (2, "tosem??mek", "tosem", None, "tosem", None),
        (4, "pet/ko", "motek", None, "motek", None),
        (6, "skot", "skot", None, None, "unresolved")]


def test_lexeme_record_identifies_a_token(store):
    """@AC-corpus_stage-36. The layer's id is on the token, over the record's own analysis."""
    words = table("Word", "token", WORD_HEAD, "[007] | Kepo | fx-lex-9 | high",
                  "[007] | kepo | fx-lex-9 | high", "[007] | pet-so | | high")
    make(store, {"corpus/rec/r1.md": RECORD + project(words),
                 "corpus/tr/one.md": "- `T1 1.0` **Speaker One:** kepo/meko tosem\n" + project(
                     table("Word", "token", WORD_HEAD, "T1 1.0 | kepo | fx-lex-1 | high"))},
         cmap=LMAP)
    build(store)
    assert q(store, "SELECT t.key, t.lexeme, t.lexeme_source, t.lexeme_form, t.lexeme_gloss "
                    "FROM token t ORDER BY t.id") == [
        ("kepo", "fx-lex-9", "layer", None, None), ("tosem", "a40", "analysis", "tos", "other"),
        ("pet.so", None, None, None, None),
        ("kepo", "fx-lex-1", "layer", None, None), ("tosem", None, None, None, None)]
    assert [(r[5], r[6], r[7]) for r in analysis(store)] == [
        ("fx-lex-9", 1, "applied"), ("fx-lex-9", 1, "applied"), (None, 0, "token-not-found"),
        ("fx-lex-1", 1, "applied")]


def test_analysed_line_is_read(store):
    """@AC-corpus_stage-37. A record naming a word keeps a working-language-looking line."""
    make(store, {"corpus/tr/one.md": "- `T1 1.0` what was said about kepo\n"
                                     "- `T1 2.0` what was said about tosem\n"
                 + project(table("Word", "token", WORD_HEAD, "T1 1.0 | kepo | fx-lex-1 | high"))},
         cmap=LMAP)
    build(store)
    assert q(store, "SELECT u.anchor, t.key, t.lexeme FROM utterance u JOIN token t "
                    "ON t.utterance_id = u.id") == [("T1 1.0", "kepo", "fx-lex-1")]


def test_role_records(store):
    """@AC-corpus_stage-38. Each role row is kept with its utterance; a row with no role isn't one."""
    head = "Line | As written | Slot | Word | Part | By | Sure"
    make(store, {"corpus/tr/one.md": "- `T1 1.0` **Speaker One:** kepo tosem\n" + project(
        table("Part", "token", head, "T1 1.0 | Kepo | fx-slot | fx-lex-1 | agent  role | fx-by | high",
              "T1 1.0 | tosem | fx-slot | fx-lex-2 | | fx-by | high",
              "T9 9.9 | kepo | | | patient | fx-by | high"))}, cmap=LMAP)
    build(store)
    assert q(store, "SELECT u.anchor, r.unit, r.written, r.key, r.slot, r.lexeme, r.role, r.author, "
                    "r.confidence, r.tier FROM role_analysis r LEFT JOIN utterance u "
                    "ON u.id = r.utterance_id ORDER BY r.id") == [
        ("T1 1.0", "T1 1.0", "Kepo", "kepo", "fx-slot", "fx-lex-1", "AGENT_ROLE", "fx-by", "high",
         "fx-open"),
        (None, "T9 9.9", "kepo", "kepo", None, None, "PATIENT", "fx-by", "high", "fx-open")]
    assert [(r[4], r[5], r[7]) for r in analysis(store)] == [
        ("role", "agent  role", "applied"), ("role", None, "token-not-found"),
        ("role", "patient", "unit-not-found")]


def test_unsettled_records_are_not_applied(store):
    """@AC-corpus_stage-39. An unsettled reading or identification changes nothing and says so."""
    make(store, {"corpus/tr/one.md": "- `T1 1.0` **Speaker One:** kepo tosem\n" + project(
        table("Reading", "token", TOKEN_HEAD, "T1 1.0 | kepo | meko | Low"),
        table("Word", "token", WORD_HEAD, "T1 1.0 | tosem | fx-lex-1 | low"))}, cmap=LMAP)
    build(store)
    assert q(store, "SELECT key, reading, lexeme FROM token ORDER BY ord") == [
        ("kepo", None, None), ("tosem", None, None)]
    assert [(r[0], r[6], r[7]) for r in analysis(store)] == [
        ("reading", 0, "unsettled"), ("word", 0, "unsettled")]


def test_analysis_table_audits_every_record(store):
    """@AC-corpus_stage-40. One row per record, with what it reached and why it reached nothing."""
    make(store, {
        "corpus/tr/one.md": "## T\n\n- `T1 1.0` **Speaker One:** kepo tosem\n\n"
                            "**Reading** (2030-01-05)\nspelling: [unclosed\n\n"
                            "**Reading**\nwhy: a block that says nothing of a unit\n"
        + project(table("Reading", "token", TOKEN_HEAD, "T1 1.0 | kepo | meko | high",
                        "T9 9.9 | kepo | meko | high", "T1 1.0 | motek | meko | high",
                        "| kepo | meko | high", "T1 1.0 | | meko | high"),
                  "### A heading that names no table\n\n| Line | Reads |\n|---|---|\n| T1 1.0 | x |\n",
                  table("Remark", "unit", "Unit | Reads", "^T1 1.0 | a remark on the line")),
        "corpus/else/x.md": "# Kepo\n\n**Reading** (2030-01-06)\nspelling: kepo\n"}, cmap=LMAP)
    build(store)
    assert q(store, "SELECT d.path, a.line, a.kind, a.scope, a.unit, a.written, a.field, a.value, "
                    "a.dated, a.reached, a.status, a.tier FROM analysis a JOIN document d "
                    "ON d.id = a.document_id ORDER BY a.id") == [
        ("corpus/else/x.md", 3, "block", "section", None, None, "text", "kepo", "2030-01-06", 0,
         "not-read", "fx-open"),
        ("corpus/tr/one.md", 5, "block", "section", None, None, None, None, "2030-01-05", 0,
         "unreadable", "fx-open"),
        ("corpus/tr/one.md", 20, "reading", "token", "T1 1.0", "kepo", "reading", "meko", None, 1,
         "applied", "fx-open"),
        ("corpus/tr/one.md", 21, "reading", "token", "T9 9.9", "kepo", "reading", "meko", None, 0,
         "unit-not-found", "fx-open"),
        ("corpus/tr/one.md", 22, "reading", "token", "T1 1.0", "motek", "reading", "meko", None, 0,
         "token-not-found", "fx-open"),
        ("corpus/tr/one.md", 38, "remark", "unit", "^T1 1.0", None, None, "a remark on the line",
         None, 0, "not-read", "fx-open")]
    assert keys(store) == ["meko", "tosem"]


def test_unit_record_gives_a_modern_reading(store):
    """@AC-corpus_stage-41. A written unit's tokens come from the project's reading of it."""
    head = "Unit | Reads | Sure"
    make(store, {"corpus/un/u.md": "## Leaf\n\nkeppo tossem ^ab12\nmekko ^cd34\npetto ^ef56\n"
                 + project(table("Reading", "unit", head, "^ab12 | kepo meko | high",
                                 "^ef56 | (open) |"))}, cmap=LMAP)
    build(store)
    assert q(store, "SELECT anchor, section, text, modern_text, project_text FROM utterance "
                    "ORDER BY ord") == [
        ("ab12", "Leaf", "keppo tossem", None, "kepo meko"), ("cd34", "Leaf", "mekko", None, None),
        ("ef56", "Leaf", "petto", None, None)]
    assert q(store, "SELECT u.anchor, t.key FROM token t JOIN utterance u ON u.id = t.utterance_id "
                    "ORDER BY t.id") == [("ab12", "kepo"), ("ab12", "meko")]


# ─── Written documents ────────────────────────────────────────────────────────

def units_map(**keys: object) -> str:
    rule = {"id": "wr", "files": ["corpus/wr/*.md"], "reader": "units", "notation": "fx", **keys}
    return (LMAP.replace("documents:", "documents:\n  - " + json.dumps(rule)))


WORDS = """\
## Leaf one

| No | Old way | New way | Means | Sure |
|----|---------|---------|-------|------|
| 1 | Keppo tossem | kepo tosem | a thing | high |  ^ab12
| 2 | Mekko |  | another | high |  ^cd34
| 3 | Motekk | motek | a third | low |  ^ef56
"""
COLUMNS = {"text": "old*", "modern": ["newer*", "new*"], "translation": "means", "confidence": "sure"}


def test_table_columns_give_text_modern_and_translation(store):
    """@AC-corpus_stage-42. @AC-corpus_stage-44. Tokens come from a settled modern cell only."""
    make(store, {"corpus/wr/w.md": WORDS}, cmap=units_map(columns=COLUMNS))
    build(store)
    assert q(store, "SELECT anchor, section, text, modern_text, translation FROM utterance "
                    "ORDER BY ord") == [
        ("ab12", "Leaf one", "Keppo tossem", "kepo tosem", "a thing"),
        ("cd34", "Leaf one", "Mekko", None, "another"),
        ("ef56", "Leaf one", "Motekk", "motek", "a third")]
    assert q(store, "SELECT u.anchor, t.key FROM token t JOIN utterance u ON u.id = t.utterance_id "
                    "ORDER BY t.id") == [("ab12", "kepo"), ("ab12", "tosem")]
    assert q(store, "SELECT anchor, text, historical_text FROM citation ORDER BY utterance_id") == [
        ("ab12", "kepo tosem", "Keppo tossem"), ("cd34", None, "Mekko"), ("ef56", None, "Motekk")]


def test_rows_without_anchors_are_numbered(store):
    """@AC-corpus_stage-43. Rows of tables that have the modern column are numbered through the document."""
    doc = ("| Old way | New way |\n|---|---|\n| Keppo | kepo |\n| Mekko | meko |\n\n"
           "| Old way | Note |\n|---|---|\n| Tossem | not a unit |\n\n"
           "## Later\n\n| New way | Old way |\n|:--|--:|\n| tosem | Tossem |\n")
    make(store, {"corpus/wr/w.md": doc, "corpus/wr/x.md": doc},
         cmap=units_map(columns=COLUMNS, number="n{n}"))
    build(store)
    assert q(store, "SELECT anchor, section, text, modern_text FROM utterance WHERE document_id = 1 "
                    "ORDER BY ord") == [
        ("n1", None, "Keppo", "kepo"), ("n2", None, "Mekko", "meko"), ("n3", "Later", "Tossem", "tosem")]
    make(store, {}, cmap=units_map(columns=COLUMNS))
    build(store)
    assert q(store, "SELECT count(*) FROM utterance") == [(0,)]


def test_labelled_line_gives_a_modern_reading(store):
    """@AC-corpus_stage-45. A line the rule's pattern reads is a numbered unit under its heading."""
    doc = "## Part\n\nOld: keppo tossem\nNew: **kepo tosem**\n\nNew:\n"
    make(store, {"corpus/wr/w.md": doc},
         cmap=units_map(modern_line="^New:\\s*\\**(.*?)\\**$", number="n{n}"))
    build(store)
    assert q(store, "SELECT anchor, section, text, modern_text FROM utterance ORDER BY ord") == [
        ("n1", "Part", "New: **kepo tosem**", "kepo tosem"), ("n2", "Part", "New:", None)]
    assert keys(store) == ["kepo", "tosem"]
    make(store, {}, cmap=units_map(modern_line="^New:\\s*(.*)$"))
    build(store)
    assert q(store, "SELECT count(*) FROM utterance") == [(0,)]


def test_attests_is_the_rules_to_say(store):
    """@AC-corpus_stage-46. A rule may say its documents attest nothing; unread documents never do."""
    make(store, {"corpus/wr/w.md": "kepo ^ab12\n", "corpus/rec/r1.md": RECORD,
                 "corpus/else/x.md": "kepo ^ab12\n", "corpus/tr/INDEX.md": "# Index\n",
                 "corpus/tr/a.md": "---\nretired: true\n---\n- `T1 1.0` kepo\n"},
         cmap=units_map(attests=False, id_field="name"))
    build(store)
    assert q(store, "SELECT path, attests FROM document ORDER BY path") == [
        ("corpus/else/x.md", 0), ("corpus/rec/r1.md", 1), ("corpus/tr/INDEX.md", 0),
        ("corpus/tr/a.md", 0), ("corpus/wr/w.md", 0)]
    assert q(store, "SELECT count(*) FROM utterance u JOIN document d ON d.id = u.document_id "
                    "WHERE d.path = 'corpus/wr/w.md'") == [(1,)]


def test_doubt_over_a_whole_run(store):
    """@AC-corpus_stage-51. With doubt_run, a marker anywhere in a run doubts every word of it."""
    make(store, {"corpus/wr/w.md": "kepo? tosem-meko-?? motek ^ab12\n"},
         cmap=units_map(spelling="modern").replace('doubt: "?"', 'doubt: "?"\n    doubt_run: true'))
    build(store)
    assert keys(store) == ["motek"]


def test_unit_document_speaker_and_lect(store):
    """@AC-corpus_stage-47. A unit document's frontmatter gives its units a speaker and a lect."""
    make(store, {"corpus/wr/a.md": "---\nname: fx-doc-a\nvoice: S. One\nlanguage: Label A\n---\nkepo ^ab12\n",
                 "corpus/wr/b.md": "---\nvoice: Nobody is named on the page\n---\nkepo ^ab12\n"},
         cmap=units_map(speaker_field="voice", lect_fields=["language"], id_field="name",
                        spelling="modern"))
    build(store)
    assert q(store, "SELECT d.path, d.doc_id, d.lect, u.speaker_id, u.speaker, u.lect, c.text, "
                    "c.historical_text, c.source, c.locator, c.seconds FROM utterance u "
                    "JOIN document d ON d.id = u.document_id JOIN citation c ON c.utterance_id = u.id "
                    "ORDER BY d.path") == [
        ("corpus/wr/a.md", "fx-doc-a", "fx-a", "sp1", "Speaker One", "fx-a", "kepo", None,
         "fx-doc-a", "ab12", None),
        ("corpus/wr/b.md", None, None, None, None, None, "kepo", None, None, "ab12", None)]
    assert keys(store) == ["kepo", "kepo"]


# ─── Citations ────────────────────────────────────────────────────────────────

def test_every_unit_has_a_citation(store):
    """@AC-corpus_stage-48. One row per utterance: anchor, modern text, historical text, translation, reading."""
    block = "\n**Reading** (2030-01-02)\nspelling: Kepo meko.\ngloss: A new line.\n"
    make(store, {"corpus/rec/r1.md": RECORD + block, "corpus/wr/w.md": WORDS,
                 "corpus/tr/one.md": "### Part\n- `T1 1.0` **Speaker One:** kepo  tosem = a thing ; "
                                     "note: x# meko\n- `T1 2.0` **Speaker One:** the of\n"},
         cmap=units_map(columns=COLUMNS))
    build(store)
    assert q(store, "SELECT count(*) FROM utterance") == q(store, "SELECT count(*) FROM citation")
    assert q(store, "SELECT anchor, text, historical_text, translation, project_text, project_gloss, "
                    "section, tier FROM citation ORDER BY utterance_id") == [
        ("[007]", "Kepo meko.", None, "A made-up line.", "Kepo meko.", "A new line.", None, "fx-open"),
        ("T1 1.0", "kepo tosem ; meko", None, None, None, None, "Part", "fx-open"),
        ("T1 2.0", None, None, None, None, None, "Part", "fx-open"),
        ("ab12", "kepo tosem", "Keppo tossem", "a thing", None, None, "Leaf one", "fx-open"),
        ("cd34", None, "Mekko", "another", None, None, "Leaf one", "fx-open"),
        ("ef56", None, "Motekk", "a third", None, None, "Leaf one", "fx-open")]


def test_citation_names_source_and_place(store):
    """@AC-corpus_stage-49. Anchor parts, or frontmatter fields, give the source, locator and second."""
    cmap = (LMAP.replace("reader: transcript", "reader: transcript\n    anchor_parts: "
                         "'(?P<source>\\S+)\\s+(?P<time>[\\d.]+)$'")
            .replace('anchor: "[{id:0>3}]"', 'anchor: "[{id:0>3}]", source_field: reel, '
                     'locator_field: at, id_field: id'))
    make(store, {"corpus/tr/one.md": "- `T1 12.75` **Speaker One:** kepo\n- `T1x` **Speaker One:** kepo\n",
                 "corpus/rec/r1.md": "---\nid: 1\nreel: R5\nat: 70.2\n---\n# Kepo\n",
                 "corpus/rec/r2.md": "---\nid: 2\nreel: R5\nat: side b\n---\n# Kepo\n",
                 "corpus/rec/r3.md": "---\nid: 3\n---\n# Kepo\n"}, cmap=cmap)
    build(store)
    assert q(store, "SELECT anchor, source, locator, seconds FROM citation ORDER BY utterance_id") == [
        ("[001]", "R5", "70.2", 70), ("[002]", "R5", "side b", None), ("[003]", "3", "[003]", None),
        ("T1 12.75", "T1", "12.75", 12), ("T1x", None, "T1x", None)]
    assert q(store, "SELECT doc_id FROM document ORDER BY path") == [("1",), ("2",), ("3",), (None,)]


def test_form_key_is_the_token_key():
    """@AC-corpus_stage-50. One function keys a generated form the way a token is keyed."""
    import yaml
    from lectkit import matching
    orth = Orthography.from_doc(yaml.safe_load(ORTH), "fx")
    assert matching.form_key(orth, "Pet-so") == Matcher(orth).key("pet-so") == "pet.so"
    assert matching.form_key(orth, "petso") == "petso" and matching.form_key(orth, "kazo") is None
    other = Orthography(["e", "t", "s"])
    assert matching.form_key(other, "tes") == "tes" and matching.form_key(other, "petso") is None


# ─── Scenes, sections, works and neighbouring documents ───────────────────────

SCENES = """\
## Story

### Scene 1

**Old way**

Keppo tossem
mekko.

**Meaning:**

A thing happened.

New: kepo tosem

### Scene 2

just a line
another line

## After

keppo ^ab12

### Scene 3

**New way**
meko
**A label the rule doesn't name**
more"""


def test_unit_set_off_by_its_opening_line(store):
    """@AC-corpus_stage-52. An opening line names a unit; labelled parts give its text and readings."""
    make(store, {"corpus/wr/w.md": SCENES}, cmap=units_map(
        unit_start=r"^###\s+Scene\s+(\d+)", modern_line=r"^New:\s*(.+)$",
        parts={"text": "old*", "translation": "meaning", "modern": ["new way"]}))
    build(store)
    assert q(store, "SELECT anchor, section, text, translation, modern_text FROM utterance "
                    "ORDER BY ord") == [
        ("1", "Story", "Keppo tossem mekko.", "A thing happened.", "kepo tosem"),
        ("2", "Story", "just a line another line", None, None),
        ("ab12", "After", "keppo", None, None),
        ("3", "After", "meko more", None, "meko")]
    assert q(store, "SELECT u.anchor, t.key FROM token t JOIN utterance u ON u.id = t.utterance_id "
                    "ORDER BY t.id") == [("1", "kepo"), ("1", "tosem"), ("3", "meko")]


def test_section_lects_from_frontmatter(store):
    """@AC-corpus_stage-53. A heading that holds a key gives its units, and those under it, the lect."""
    doc = ('---\nsessions: {"1b": Label A, "2": Not a label}\n---\n'
           "## Section 1b — first\nkepo ^ab11\n### Sub 1B part\nkepo ^ab12\n"
           "## Section 1bb\nkepo ^ab13\n## Section 2\nkepo ^ab14\n")
    make(store, {"corpus/wr/w.md": doc}, cmap=units_map(section_lects_field="sessions", lect="fx-b"))
    build(store)
    assert q(store, "SELECT anchor, section, lect FROM utterance ORDER BY ord") == [
        ("ab11", "Section 1b — first", "fx-a"), ("ab12", "Sub 1B part", "fx-a"),
        ("ab13", "Section 1bb", "fx-b"), ("ab14", "Section 2", None)]


def test_section_speakers_from_frontmatter(store):
    """@AC-corpus_stage-54. A heading that holds a key gives its units the section's speaker."""
    doc = ('---\nvoice: Speaker Two\nvoices: {"1b": S. One, "1c": Nobody Known}\n---\n'
           "## Section 1b\nkepo ^ab11\n## Section 1c\nkepo ^ab12\n## Other\nkepo ^ab13\n")
    make(store, {"corpus/wr/w.md": doc},
         cmap=units_map(section_speakers_field="voices", speaker_field="voice"))
    build(store)
    assert q(store, "SELECT anchor, speaker_id, speaker FROM utterance ORDER BY ord") == [
        ("ab11", "sp1", "Speaker One"), ("ab12", "sp2", "Speaker Two"),
        ("ab13", "sp2", "Speaker Two")]


def test_block_withholds_the_lect(store):
    """@AC-corpus_stage-55. A value that means no lect leaves the lect empty and sets the flag."""
    make(store, transcript("**Reading** (2030-01-01)", "scope: file", "lect: Not Known", "",
                           "- `T1 1.0` **Speaker One:** kepo"),
         cmap=LMAP.replace("unsettled: [low]", "unsettled: [low]\n  no_lect: [not known]"))
    build(store)
    assert q(store, "SELECT lect, project_lect, lect_withheld FROM utterance") == [("fx-b", None, 1)]
    make(store, transcript("- `T1 1.0` **Speaker One:** kepo"))
    build(store)
    assert q(store, "SELECT lect, project_lect, lect_withheld FROM utterance") == [("fx-b", None, 0)]


def test_record_about_a_neighbouring_document(store):
    """@AC-corpus_stage-56. A record is applied in the one folder neighbour that holds its unit."""
    role_head = "Line | As written | Slot | Word | Part | By | Sure"
    make(store, {
        "corpus/tr/a.md": "- `T1 1.0` **Speaker One:** kepo\n" + project(
            table("Word", "token", WORD_HEAD, "T1 1.0 | kepo | fx-lex-1 | high",
                  "T2 1.0 | tosem | fx-lex-2 | high")),
        "corpus/tr/b.md": "- `T2 1.0` **Speaker One:** tosem\n" + project(
            table("Reading", "token", TOKEN_HEAD, "T1 1.0 | kepo | meko | high",
                  "T1 1.0 | motek | meko | high", "T3 1.0 | kepo | meko | high",
                  "T5 1.0 | kepo | meko | high"),
            table("Part", "token", role_head, "T1 1.0 | kepo | fx-slot | fx-lex-1 | agent | fx-by | high")),
        "corpus/tr/c.md": "- `T3 1.0` **Speaker One:** kepo\n",
        "corpus/tr/d.md": "- `T3 1.0` **Speaker One:** kepo\n",
        "corpus/tr/sub/e.md": "- `T5 1.0` **Speaker One:** kepo\n"}, cmap=LMAP)
    build(store)
    assert q(store, "SELECT u.anchor, t.written, t.key, t.reading, t.lexeme FROM token t "
                    "JOIN utterance u ON u.id = t.utterance_id ORDER BY t.id") == [
        ("T1 1.0", "kepo", "meko", "meko", "fx-lex-1"), ("T2 1.0", "tosem", "tosem", None, "fx-lex-2"),
        ("T3 1.0", "kepo", "kepo", None, None), ("T3 1.0", "kepo", "kepo", None, None),
        ("T5 1.0", "kepo", "kepo", None, None)]
    assert q(store, "SELECT d.path, a.kind, a.unit, a.written, a.reached, a.status, a.applied_in "
                    "FROM analysis a JOIN document d ON d.id = a.document_id ORDER BY a.id") == [
        ("corpus/tr/a.md", "word", "T1 1.0", "kepo", 1, "applied", None),
        ("corpus/tr/a.md", "word", "T2 1.0", "tosem", 1, "applied", "corpus/tr/b.md"),
        ("corpus/tr/b.md", "reading", "T1 1.0", "kepo", 1, "applied", "corpus/tr/a.md"),
        ("corpus/tr/b.md", "reading", "T1 1.0", "motek", 0, "token-not-found", None),
        ("corpus/tr/b.md", "reading", "T3 1.0", "kepo", 0, "unit-not-found", None),
        ("corpus/tr/b.md", "reading", "T5 1.0", "kepo", 0, "unit-not-found", None),
        ("corpus/tr/b.md", "part", "T1 1.0", "kepo", 1, "applied", "corpus/tr/a.md")]
    assert q(store, "SELECT d.path, u.anchor, r.role FROM role_analysis r JOIN document d "
                    "ON d.id = r.document_id LEFT JOIN utterance u ON u.id = r.utterance_id") == [
        ("corpus/tr/a.md", "T1 1.0", "AGENT")]


WORK = "id: fx-work\ntitle: A made-up work\nauthor: An Author\nyear: 1900\ncite_as: Fx 1900\n"


def test_work_file_describes_its_folder(store):
    """@AC-corpus_stage-57. A work row per work file, named by the documents under its folder."""
    make(store, {"corpus/wr/work.yaml": WORK, "corpus/wr/w.md": "kepo ^ab12\n",
                 "corpus/wr/deep/x.md": "kepo ^ab12\n", "corpus/rec/r1.md": RECORD},
         cmap=units_map())
    build(store)
    assert q(store, "SELECT id, path, title, author, year, cite_as, tier FROM work") == [
        ("fx-work", "corpus/wr", "A made-up work", "An Author", "1900", "Fx 1900", "fx-open")]
    assert json.loads(q(store, "SELECT data FROM work")[0][0])["cite_as"] == "Fx 1900"
    assert q(store, "SELECT path, work FROM document ORDER BY path") == [
        ("corpus/rec/r1.md", None), ("corpus/wr/deep/x.md", "fx-work"), ("corpus/wr/w.md", "fx-work")]


@pytest.mark.parametrize("text, message", [
    ("title: A work with no id\n", "corpus/wr/work.yaml: a work needs an id"),
    ("id: fx-a\nid: fx-b\n", "corpus/wr/work.yaml: line 2"),
])
def test_bad_work_file_stops_the_build(store, text, message):
    """@AC-corpus_stage-57. A work file with no id, or that isn't valid, is an error naming it."""
    make(store, {"corpus/wr/work.yaml": text})
    with pytest.raises(pipeline.BuildError, match="stage corpus: CorpusError: " + message):
        build(store)


TWO_STORES = ("register: 1\ntiers:\n"
              " - {id: fx-open, name: Open, store: {path: fx-open, remote: allowed}}\n"
              " - {id: fx-a, name: A, sees: [fx-open], store: {path: fx-a, remote: allowed}}\n")


def _two_stores(tmp_path, above: str):
    make(tmp_path / "fx-open", {"corpus/wr/work.yaml": WORK, "corpus/wr/w.md": "kepo ^ab12\n"},
         cmap=units_map())
    make(tmp_path / "fx-a", {"corpus/wr/work.yaml": above, "corpus/wr/more/x.md": "kepo ^cd34\n"},
         cmap=None, speakers=None, orth=None)
    regfile = tmp_path / "tiers.yaml"
    regfile.write_text(TWO_STORES, encoding="utf-8")
    return tiers.load(regfile)


def test_higher_work_file_adds_to_the_lower_one(tmp_path):
    """@AC-corpus_stage-62. One work row a path, composed from the stores the audience reads."""
    reg = _two_stores(tmp_path, "notes: Held above\n")
    pipeline.build(reg, "fx-a", [corpus.STAGE])
    top = tmp_path / "fx-a"
    assert q(top, "SELECT id, path, cite_as, tier FROM work") == [
        ("fx-work", "corpus/wr", "Fx 1900", "fx-open")]
    data = json.loads(q(top, "SELECT data FROM work")[0][0])
    assert (data["title"], data["notes"]) == ("A made-up work", "Held above")
    assert q(top, "SELECT path, work, tier FROM document ORDER BY path") == [
        ("corpus/wr/more/x.md", "fx-work", "fx-a"), ("corpus/wr/w.md", "fx-work", "fx-open")]
    pipeline.build(reg, "fx-open", [corpus.STAGE])
    assert "notes" not in json.loads(q(tmp_path / "fx-open", "SELECT data FROM work")[0][0])


def test_higher_work_file_cannot_change_the_lower_one(tmp_path):
    """@AC-corpus_stage-62. A higher work file that changes a lower value is an error naming it."""
    reg = _two_stores(tmp_path, "id: fx-other\n")
    with pytest.raises(pipeline.BuildError, match="stage corpus: CorpusError: corpus/wr/work.yaml: "
                                                  "id: a fx-a layer can't change a value"):
        pipeline.build(reg, "fx-a", [corpus.STAGE])


def test_untimed_transcript_line_takes_its_own_anchor(store):
    """@AC-corpus_stage-59. A caret anchor at the end of a line whose code gives no time is the unit's anchor."""
    timed = MAP.replace('unread_if: {retired: "true"}',
                        'unread_if: {retired: "true"}\n    anchor_parts: "(?P<source>[A-Z0-9]+) (?P<time>[0-9.]+)"')
    lines = ("- `T1` **Speaker One:** kepo tosem ^ab12", "- `T1 2.0` **Speaker One:** meko ^cd34",
             "- `T1`", "- **Speaker One:** pemo ^ef56", "- `T1` **Speaker One:** sekem")
    make(store, transcript(*lines), cmap=timed)
    build(store)
    assert q(store, "SELECT anchor, text FROM utterance ORDER BY ord") == [
        ("ab12", "kepo tosem"), ("T1 2.0", "meko ^cd34"), ("ef56", "pemo"), ("T1", "sekem")]
    make(store, transcript(*lines))
    build(store)
    assert q(store, "SELECT anchor, text FROM utterance ORDER BY ord") == [
        ("T1", "kepo tosem ^ab12"), ("T1 2.0", "meko ^cd34"), ("T1", "pemo ^ef56"), ("T1", "sekem")]


IDENTIFIED = MAP.replace("speakers_field: voices", 'speakers_field: voices\n    identified_field: known\n'
                         '    anchor_parts: "(?P<source>[A-Z0-9]+) (?P<time>[0-9.]+)"')


def test_a_document_identifies_a_written_name_between_times(store):
    """@AC-corpus_stage-60. A name on the lines is another speaker inside the times given."""
    assert IDENTIFIED != MAP
    lines = ("- `T1 1.0` **Speaker Two:** kepo\n- `T1 5.0` **Speaker Two:** tosem\n"
             "- `T1 2.0` **Speaker One:** kepo\n- `T1` **Speaker Two:** kepo tosem ^ab12\n")
    make(store, {
        "corpus/tr/a.md": "---\nknown:\n  - {label: Speaker Two, speaker: S. One, until: 5}\n---\n" + lines,
        "corpus/tr/b.md": "---\nknown:\n  - {label: Speaker Two, speaker: Speaker One}\n---\n"
                          + lines.replace("T1", "T2").replace("ab12", "cd34"),
        "corpus/tr/c.md": lines.replace("T1", "T3").replace("ab12", "ef56")}, cmap=IDENTIFIED)
    build(store)
    got = q(store, "SELECT anchor, speaker_id, speaker, lect, text FROM utterance ORDER BY id")
    assert got[:4] == [
        ("T1 1.0", "sp1", "Speaker One", "fx-b", "kepo"), ("T1 5.0", "sp2", "Speaker Two", None, "tosem"),
        ("T1 2.0", "sp1", "Speaker One", "fx-b", "kepo"), ("ab12", "sp2", "Speaker Two", None, "kepo tosem")]
    assert [r[:4] for r in got[4:8]] == [
        ("T2 1.0", "sp1", "Speaker One", "fx-b"), ("T2 5.0", "sp1", "Speaker One", "fx-b"),
        ("T2 2.0", "sp1", "Speaker One", "fx-b"), ("cd34", "sp1", "Speaker One", "fx-b")]
    assert [r[1] for r in got[8:]] == ["sp2", "sp2", "sp1", "sp2"]


@pytest.mark.parametrize("front, cmap, message", [
    ("known: Speaker One", IDENTIFIED, "must be a list of records"),
    ("known:\n  - {label: Speaker Two}", IDENTIFIED, "holds label and speaker"),
    ("known:\n  - {label: Speaker Two, speaker: Speaker One, to: 3}", IDENTIFIED, "holds label and speaker"),
    ("known:\n  - {label: Speaker Two, speaker: Nobody}", IDENTIFIED, "doesn't hold"),
    ("known:\n  - {label: Speaker Two, speaker: Speaker One, until: soon}", IDENTIFIED, "times in seconds"),
    ("known:\n  - {label: Speaker Two, speaker: Speaker One, from: 4, until: 4}", IDENTIFIED, "before until"),
    ("known:\n  - {label: Speaker Two, speaker: Speaker One, from: 4}",
     MAP.replace("speakers_field: voices", "speakers_field: voices\n    identified_field: known"),
     "needs the rule's anchor_parts"),
])
def test_an_identification_that_cannot_be_read_stops_the_build(store, front, cmap, message):
    """@AC-corpus_stage-60. What the record may hold, and what it needs of the rule."""
    make(store, {"corpus/tr/a.md": f"---\n{front}\n---\n- `T1 1.0` **Speaker Two:** kepo\n"}, cmap=cmap)
    with pytest.raises(Exception, match=message):
        build(store)


def test_a_table_the_kit_reads_nothing_from(store):
    """@AC-corpus_stage-61. The map names the table; its rows are kept and nothing reads them."""
    doc = "- `T1 1.0` **Speaker One:** kepo\n" + project(table("Remark", "unit", "Unit | Reads", "T1 1.0 | meko"))
    make(store, {"corpus/tr/one.md": doc}, cmap=LMAP.replace("part: role}", "part: role, remark: unread}"))
    build(store)
    assert q(store, "SELECT text, project_text FROM utterance") == [("kepo", None)]
    assert keys(store) == ["kepo"]
    assert [(r[0], r[6], r[7]) for r in analysis(store)] == [("remark", 0, "not-read")]
    make(store, {}, cmap=LMAP.replace("part: role}", "part: role, remark: fx-odd}"))
    with pytest.raises(pipeline.BuildError, match=r"CorpusError: \.lectkit/corpus\.yaml: layers: a table is "
                                                  r"reading, lexeme, role or unread$"):
        build(store)
