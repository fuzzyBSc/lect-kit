"""Tests for the guide check, on an abstract fixture store (tier fx-open).

The orthography, the block kinds (fx-key, fx-quote) and every form are made up.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import db, guide_checks, guides, pipeline  # noqa: E402
from lectkit.stages import corpus, model  # noqa: E402

ORTH = "graphemes:\n" + "".join(f"  - {{grapheme: {g}}}\n" for g in "eoptksm") \
    + 'break_marker: "."\nsegment_markers: ["-", "."]\n'
SPEAKERS = "speakers:\n  - {id: sp1, name: Speaker One, role: speaker, lect: fx-a}\n"
CORPUS_MAP = r"""
lect_labels: {Label A: fx-a, Label B: fx-b}
layers:
  block: "**Reading**"
  block_fields: {lect: lect}
  section: ["<!-- fx:start -->", "<!-- fx:end -->"]
  tables: {reading: reading}
  columns: {line: unit, as written: written, reads: reading}
  marks: {(open): unresolved}
  no_lect: [not known]
documents:
  - id: tr
    files: ["corpus/tr/*.md"]
    reader: transcript
    lect: fx-a
    anchor_parts: '(?P<source>\S+)\s+(?P<time>[\d.]+)$'
  - {id: rec, files: ["corpus/rec/*.md"], reader: record, anchor: "[{id:0>3}]"}
  - {id: wr, files: ["corpus/wr/*.md"], reader: units, spelling: modern, id_field: name, lect: fx-b}
  - {id: an, files: ["corpus/an/*.md"], reader: units, spelling: modern, id_field: name, attests: false}
"""
CORPUS = {
    "corpus/tr/one.md": "\n".join([
        "- `T1 12.75` **Speaker One:** kepo tosem",
        "- `T1 20.10` **Speaker One:** meko",
        "- `T1 20.60` **Speaker One:** motek",
        "- `T1 40.0`", "- **Speaker One:** kepo", "- **Speaker One:** tosem",
        "- `T1 50.0` **Speaker One:** pet-so",
        "- `T1 60.0` **Speaker One:** kepo",
        "- `T1 70.0` **Speaker One:** kepo tosem",
        "", "<!-- fx:start -->", "### Reading — token", "", "| Line | As written | Reads |",
        "|---|---|---|", "| T1 70.0 | tosem | (open) |", "<!-- fx:end -->", ""]),
    "corpus/tr/two.md": "**Reading** (2030-01-01)\nscope: file\nlect: Not Known\n\n"
                        "- `T2 1.0` **Speaker One:** kepo tosem\n",
    "corpus/tr/three.md": "**Reading** (2030-01-01)\nscope: file\nlect: Label B\n\n"
                          "- `T3 1.0` **Speaker One:** kepo tosem\n",
    "corpus/rec/r1.md": "---\nid: 7\n---\n# Kepo tosem.\n",
    "corpus/wr/w.md": "---\nname: fx-doc\n---\nkepo tosem ^ab12\n",
    "corpus/an/a.md": "---\nname: fx-study\n---\nkepo tosem ^cd34\n",
}
CONF = """
citing:
  fx-key: {attests: true}
  fx-quote:
cite_by:
  - {source: reel, time: at}
  - {source: doc, locator: unit}
  - {anchor: ref}
lect_field: lect
lects: {A: fx-a, B: fx-b}
needs:
  - guides: "guides/entries/*.md"
    except: ["guides/entries/x-*"]
    unless: {kind: [index, stub], sort: Front}
    kind: fx-key
    minimum_words: 2
    attests: true
    segmented_counts: true
links:
  guides: "guides/entries/*.md"
  fields: [headword, variants]
  file_name: true
"""


def block(kind: str, **fields: object) -> str:
    return f"```{kind}\n{yaml.safe_dump(fields)}```\n"


def guide(*parts: str, **fm: object) -> str:
    return (f"---\n{yaml.safe_dump(fm)}---\n" if fm else "") + "\n".join(parts)


GOOD = block("fx-key", reel="T1", at="12s")


def store_with(tmp_path: Path, files: dict[str, str], conf: str | None = CONF,
               corpus_files: dict[str, str] = CORPUS) -> Path:
    store = tmp_path / "fx-open"
    for rel, text in {**corpus_files, ".lectkit/corpus.yaml": CORPUS_MAP,
                      "corpus/speakers.yaml": SPEAKERS, "paradigm/orthography.yaml": ORTH,
                      ".lectkit/guides.yaml": conf, **files}.items():
        if text is not None:
            p = store / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [corpus.STAGE])
    return store


def found(store: Path) -> list[tuple[str, str, str]]:
    return [(f.level, f.path, f.message) for f in guide_checks.check(store).findings]


def messages(store: Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for _, path, message in found(store):
        out.setdefault(Path(path).stem, []).append(message)
    return out


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_guides.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


def test_source_and_time_resolve(tmp_path):
    """@AC-check_guides-1. A whole second, truncated or rounded, or the exact time, names the line."""
    store = store_with(tmp_path, {"guides/notes/n.md": guide(
        block("fx-quote", reel="T1", at="12s"), block("fx-quote", reel="T1", at=13),
        block("fx-quote", reel="T1", at="12.75"), block("fx-quote", reel="T1", at=" 21 s "),
        block("fx-quote", reel="T1", at="20.6"))})
    rep = guide_checks.check(store)
    assert rep.findings == [] and (rep.guides, rep.blocks) == (1, 5)


def test_document_unit_and_anchor_resolve(tmp_path):
    """@AC-check_guides-2. A document id with a unit, with or without its caret, and an anchor."""
    store = store_with(tmp_path, {"guides/notes/n.md": guide(
        block("fx-quote", doc="fx-doc", unit="ab12"), block("fx-quote", doc="fx-doc", unit="^AB12"),
        block("fx-quote", ref="[007]"),
        "```fx-quote\n- {doc: fx-doc, unit: ab12}\n- {ref: '[007]'}\n```\n")})
    rep = guide_checks.check(store)
    assert rep.findings == [] and rep.blocks == 5


def test_unresolved_citations_are_errors(tmp_path):
    """@AC-check_guides-3. A source not held, and a unit not held, each named by guide and line only."""
    text = guide("# A page", "", block("fx-quote", reel="T9", at="12s", said="kepo tosem"),
                 block("fx-quote", reel="T1", at="99s"), block("fx-quote", reel="T1", at="soon"),
                 block("fx-quote", doc="fx-doc", unit="zz99"), block("fx-quote", ref="[999]"))
    store = store_with(tmp_path, {"guides/notes/n.md": text})
    rep = guide_checks.check(store)
    lines = [b.line for b in guides.parse(text).blocks]
    held, unit = ("the fx-quote block cites a source the database holds no unit of",
                  "the fx-quote block cites a unit the database doesn't hold")
    assert [(f.level, f.path, f.line, f.message) for f in rep.findings] == [
        ("ERROR", "guides/notes/n.md", n, m) for n, m in zip(lines, [held, unit, unit, unit, unit])]
    assert str(rep.findings[0]) == f"[ERROR] guides/notes/n.md:{lines[0]}: {held}"
    assert not any("kepo" in str(f) for f in rep.findings)
    assert dict(rep.unheld) == {"T9": 1}


def test_ambiguous_citation(tmp_path):
    """@AC-check_guides-4. Two lines in one second are two units; two rows of one anchor are one."""
    store = store_with(tmp_path, {"guides/notes/n.md": guide(
        block("fx-quote", reel="T1", at="20s"), block("fx-quote", reel="T1", at="40s"))})
    assert found(store) == [
        ("ERROR", "guides/notes/n.md", "the fx-quote block cites a place that fits 2 units")]


def test_block_that_cites_nothing(tmp_path):
    """@AC-check_guides-5. No citation fields, an empty field, or an entry that isn't a mapping."""
    store = store_with(tmp_path, {"guides/notes/n.md": guide(
        block("fx-quote", said="kepo"), block("fx-quote", reel="T1", at=""),
        "```fx-quote\n- just a word\n```\n", block("fx-other", said="not a citing kind"))})
    assert [m for _, _, m in found(store)] == [
        "the fx-quote block names nothing it cites", "the fx-quote block names nothing it cites",
        "the fx-quote block holds an entry that isn't a mapping"]


def test_lect_label_must_agree(tmp_path):
    """@AC-check_guides-6. A label of another lect, or on a unit whose lect is withheld, is an error."""
    store = store_with(tmp_path, {"guides/notes/n.md": guide(
        block("fx-quote", reel="T1", at="12s", lect="B"),
        block("fx-quote", reel="T2", at="1", lect="a"),
        block("fx-quote", reel="T3", at="1", lect="A"),
        block("fx-quote", reel="T3", at="1", lect="B"),
        block("fx-quote", reel="T1", at="12s", lect="A"),
        block("fx-quote", reel="T1", at="12s"),
        block("fx-quote", reel="T1", at="12s", lect="Some other label"),
        block("fx-quote", ref="[007]", lect="B"))})
    assert [m for _, _, m in found(store)] == [
        "the fx-quote block is labelled fx-b, and the cited unit is fx-a",
        "the fx-quote block is labelled fx-a, and the project gives the cited unit no lect",
        "the fx-quote block is labelled fx-a, and the cited unit is fx-b"]


def test_attestation_is_required_of_some_kinds(tmp_path):
    """@AC-check_guides-7. Only a kind that must rest on attestation is held to it."""
    store = store_with(tmp_path, {"guides/notes/n.md": guide(
        block("fx-key", doc="fx-study", unit="cd34"), block("fx-quote", doc="fx-study", unit="cd34"),
        block("fx-key", doc="fx-doc", unit="ab12"))})
    assert [m for _, _, m in found(store)] == [
        "the fx-key block must rest on attestation, and the document it cites doesn't attest"]


def test_guide_that_needs_a_sentence(tmp_path):
    """@AC-check_guides-8. One qualifying block is enough; none, unresolved, one word or an analyst's isn't."""
    need = "needs a fx-key block that cites a recorded sentence of at least 2 word(s)"
    store = store_with(tmp_path, {
        "guides/entries/good.md": guide(block("fx-key", reel="T1", at="60s"), GOOD, headword="stemA"),
        "guides/entries/shared.md": guide(block("fx-key", reel="T1", at="40s"), headword="stemB"),
        "guides/entries/none.md": guide("Just prose.", headword="stemC"),
        "guides/entries/quote.md": guide(block("fx-quote", reel="T1", at="12s"), headword="stemD"),
        "guides/entries/lost.md": guide(block("fx-key", reel="T1", at="99s"), headword="stemE"),
        "guides/entries/word.md": guide(block("fx-key", reel="T1", at="60s"), headword="stemF"),
        "guides/entries/study.md": guide(block("fx-key", doc="fx-study", unit="cd34"),
                                         headword="stemG"),
        "guides/notes/n.md": guide("Not under the path the need names.")})
    assert messages(store) == {
        "none": [need], "quote": [need], "word": [need],
        "lost": ["the fx-key block cites a unit the database doesn't hold", need],
        "study": ["the fx-key block must rest on attestation, and the document it cites doesn't "
                  "attest", need]}
    assert all(f.line == 1 for f in guide_checks.check(store).findings if f.message == need)


def test_guides_exempt_from_the_need(tmp_path):
    """@AC-check_guides-9. A path the need leaves out, or a frontmatter value, exempts a guide."""
    store = store_with(tmp_path, {
        "guides/entries/x-front.md": guide("Prose.", headword="stemA"),
        "guides/entries/index.md": guide("Prose.", headword="stemB", kind="Index"),
        "guides/entries/front.md": guide("Prose.", headword="stemC", sort="front"),
        "guides/entries/plain.md": guide("Prose.", headword="stemD", kind="entry")})
    assert list(messages(store)) == ["plain"]


def test_single_segmented_word_stands_with_a_warning(tmp_path):
    """@AC-check_guides-10. One segmented word qualifies with a warning; one bare word doesn't."""
    files = {"guides/entries/seg.md": guide(block("fx-key", reel="T1", at="50s"), headword="stemA"),
             "guides/entries/bare.md": guide(block("fx-key", reel="T1", at="60s"), headword="stemB")}
    store = store_with(tmp_path, files)
    assert found(store) == [
        ("ERROR", "guides/entries/bare.md",
         "needs a fx-key block that cites a recorded sentence of at least 2 word(s)"),
        ("WARN", "guides/entries/seg.md",
         "its only recorded sentence in a fx-key block is a single word")]
    strict = store_with(tmp_path / "strict", files, conf=CONF.replace("segmented_counts: true", ""))
    assert [level for level, _, _ in found(strict)] == ["ERROR", "ERROR"]


def test_marked_words_do_not_count(tmp_path):
    """@AC-check_guides-11. A word the project's layer marks as unresolved isn't a word of the sentence."""
    store = store_with(tmp_path, {
        "guides/entries/e.md": guide(block("fx-key", reel="T1", at="70s"), headword="stemA")})
    assert [m for _, _, m in found(store)] == [
        "needs a fx-key block that cites a recorded sentence of at least 2 word(s)"]


def test_parse_problems_are_reported(tmp_path):
    """@AC-check_guides-12. A block the guide reader couldn't parse is an error with its line."""
    store = store_with(tmp_path, {"guides/notes/n.md": "# A page\n\n```fx-quote\nreel: [T1\n```\n"})
    assert [str(f) for f in guide_checks.check(store).findings] == [
        "[ERROR] guides/notes/n.md:3: the fx-quote block isn't valid YAML"]


def test_links_must_name_a_guide(tmp_path):
    """@AC-check_guides-13. A headword, a variant or a file name is a guide; anything else isn't."""
    text = guide("See [[stemB]], [[stemB-2|the other]], [[other-file]] and [[stemZ]].", GOOD,
                 headword="stemA")
    store = store_with(tmp_path, {
        "guides/entries/a.md": text,
        "guides/entries/other-file.md": guide(GOOD, headword="stemB", variants=["stemB-2", "stemB-3"]),
        "guides/notes/n.md": guide("Outside the path: [[stemZ]].", headword="stemQ")})
    rep = guide_checks.check(store)
    assert [(f.level, f.path, f.line, f.message) for f in rep.findings] == [
        ("ERROR", "guides/entries/a.md", guides.parse(text).links[0].line,
         "links to a name no guide has")]
    bare = store_with(tmp_path / "bare", {"guides/entries/a.md": text},
                      conf="citing: {fx-key: }\ncite_by: [{source: reel, time: at}]\n")
    assert guide_checks.check(bare).findings == []


def test_command_prints_findings_and_counts(tmp_path):
    """@AC-check_guides-14. One line per finding, a line of counts, and exit 1 only on an error."""
    store = store_with(tmp_path, {
        "guides/entries/seg.md": guide(block("fx-key", reel="T1", at="50s"), headword="stemA"),
        "guides/entries/none.md": guide("Prose.", headword="stemB")})
    rep = guide_checks.check(store)
    assert (rep.count("ERROR"), rep.count("WARN")) == (1, 1)
    r = run_cli("--store", str(store))
    assert r.returncode == 1, r.stderr
    assert r.stdout.splitlines() == [
        "[ERROR] guides/entries/none.md:1: needs a fx-key block that cites a recorded sentence of "
        "at least 2 word(s)",
        "[WARN] guides/entries/seg.md:1: its only recorded sentence in a fx-key block is a single word",
        "2 guide(s), 1 citing block(s), 1 error(s), 1 warning(s)"]
    (store / "guides/entries/none.md").unlink()
    r = run_cli("--store", str(store))
    assert r.returncode == 0 and r.stdout.splitlines()[-1] == \
        "1 guide(s), 1 citing block(s), 0 error(s), 1 warning(s)"


def test_command_counts_unheld_sources(tmp_path):
    """@AC-check_guides-15. With --sources, each source the database doesn't hold and its citations."""
    store = store_with(tmp_path, {"guides/notes/n.md": guide(
        block("fx-quote", reel="T8", at="1"), block("fx-quote", doc="fx-gone", unit="u1"),
        block("fx-quote", doc="fx-gone", unit="u2"), block("fx-quote", reel="T1", at="99s"))})
    r = run_cli("--store", str(store), "--sources")
    assert r.returncode == 1
    assert r.stdout.splitlines()[-3:] == [
        "[SOURCE] fx-gone: 2 citation(s) of a source the database doesn't hold",
        "[SOURCE] T8: 1 citation(s) of a source the database doesn't hold",
        "1 guide(s), 4 citing block(s), 4 error(s), 0 warning(s)"]
    assert "[SOURCE]" not in run_cli("--store", str(store)).stdout


@pytest.mark.parametrize("conf, message", [
    ("citing: [fx-key\n", r"\.lectkit/guides\.yaml: not valid YAML"),
    ("- fx-key\n", r"\.lectkit/guides\.yaml: expected a mapping"),
    ("citing: {fx-key: }\nreaders: 3\n", r"names something the check doesn't know \(readers\)"),
    ("cite_by: [{source: reel}]\n", r"cite_by: a way is source and time, source and locator, or anchor"),
    ("cite_by: [reel]\n", r"cite_by: a way is"),
])
def test_unreadable_configuration(tmp_path, conf, message):
    """@AC-check_guides-16. A configuration that isn't valid, or names something unknown, is an error."""
    store = store_with(tmp_path, {"guides/notes/n.md": "# A page\n"}, conf=conf)
    with pytest.raises(guide_checks.CheckError, match=message):
        guide_checks.check(store)
    r = run_cli("--store", str(store))
    assert r.returncode == 1 and r.stderr.startswith("[ERROR] .lectkit/guides.yaml:")


def test_no_database_and_no_configuration(tmp_path):
    """@AC-check_guides-16. No database is an error; no configuration checks parse problems only."""
    store = store_with(tmp_path, {
        "guides/notes/n.md": "# A page\n\n```fx-quote\nreel: [T1\n```\n" + block("fx-quote", reel="T9", at=1)},
        conf=None)
    assert [f.message for f in guide_checks.check(store).findings] == [
        "the fx-quote block isn't valid YAML"]
    (store / ".lectkit/guides.yaml").write_text(CONF, encoding="utf-8")
    db.live_path(store).unlink()
    with pytest.raises(guide_checks.CheckError, match="run the build first"):
        guide_checks.check(store)
    r = run_cli("--store", str(store))
    assert r.returncode == 1 and "run the build first" in r.stderr


def test_check_does_not_change_the_database(tmp_path):
    """@AC-check_guides-17. The database file is the same bytes after a check."""
    store = store_with(tmp_path, {"guides/entries/a.md": guide(GOOD, headword="stemA")})
    before = db.live_path(store).read_bytes()
    assert guide_checks.check(store).findings == []
    assert db.live_path(store).read_bytes() == before
    assert sorted(p.name for p in (store / "data").iterdir()) == ["lect.db"]


def test_link_targets_are_read_as_written(tmp_path):
    """@AC-check_guides-18. Code marks, case, a closing stop, a bracketed description, " / " and a listed phrase are read through."""
    text = guide("See [[`stemB`]], [[STEMb]], [[stemB.]], [[stemB (a kind of thing)]], [[stemZ / stemB]], "
                 "[[stemB fx-family entry]], [[`stemb` (thing).]] and [[stemZ (thing)]].", GOOD, headword="stemA")
    store = store_with(tmp_path, {
        "guides/entries/a.md": text, "guides/entries/b.md": guide(GOOD, headword="stemB")},
        conf=CONF.replace("  file_name: true", "  file_name: true\n  drop_after: [' fx-family']"))
    assert [f.message for f in guide_checks.check(store).findings] == ["links to a name no guide has"]


def test_a_mapping_variant_is_a_name_by_its_form(tmp_path):
    """@AC-check_guides-19. A variant written as a mapping is named by its form field."""
    text = guide("See [[stemB-w]] and [[stemB-x]].", GOOD, headword="stemA")
    other = guide(GOOD, headword="stemB", variants=[{"form": "stemB-w", "note": "n"}, {"shape": "stemB-x"}, {"note": "n"}])
    store = store_with(tmp_path, {"guides/entries/a.md": text, "guides/entries/b.md": other})
    assert len(guide_checks.check(store).findings) == 1
    store = store_with(tmp_path / "two", {"guides/entries/a.md": text, "guides/entries/b.md": other},
                       conf=CONF.replace("  file_name: true", "  file_name: true\n  form_field: shape"))
    assert len(guide_checks.check(store).findings) == 1


# ── constructed lines: every word placed, every frame resolved ──

MADE_CONF = CONF + """
constructed:
  fx-made: {text: line, frame: after, no_frame: nil, frame_reason: why, licence: allowed}
  fx-plain:
"""
MADE_FILES = {
    "paradigm/lects.yaml": "lects:\n  - {id: fx-a, name: Lect A}\n  - {id: fx-b, name: Lect B}\n",
    "paradigm/lexicon-fx.yaml": "words:\n  - {lexeme_id: stemA, headword: tepe, variants: [tepo]}\n",
    "corpus/wr/x.md": "---\nname: fx-doc2\n---\nsoko ^ef56\n",
    "corpus/an/b.md": "---\nname: fx-study2\n---\nmopo ^gh78\n",
}


def _fill(ctx) -> None:
    t = ctx.sources[-1].tier
    ctx.con.executemany("INSERT INTO form VALUES (?, 'stemA', ?, ?, ?, NULL, ?, NULL, 0, NULL, ?)", [
        (1, "slot-1", "fx-a", "kepos", "kepos", t), (2, "slot-1", "fx-b", "tosems", "tosems", t),
        (3, "slot-2", "fx-a", "kepom", "kepom", t)])
    ctx.con.execute("INSERT INTO form_alternant VALUES (3, 0, 'kepoke', NULL, 'kepoke', ?)", (t,))


def made_store(tmp_path: Path, *blocks: str) -> Path:
    from lectkit.stages import cells, model
    store = tmp_path / "fx-open"
    for rel, text in {**CORPUS, **MADE_FILES, ".lectkit/corpus.yaml": CORPUS_MAP,
                      "corpus/speakers.yaml": SPEAKERS, "paradigm/orthography.yaml": ORTH,
                      ".lectkit/guides.yaml": MADE_CONF,
                      "guides/notes/n.md": "# A page\n\n" + "\n".join(blocks)}.items():
        p = store / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [corpus.STAGE, model.STAGE, pipeline.Stage("cells", cells.SCHEMA, _fill)])
    return store


AFTER = dict(reel="T1", at="12s")


def test_constructed_words_must_be_placed(tmp_path, kit_schemas):
    """@AC-check_guides-20. A word nothing places is an error naming its place in the text; recorded, built, listed and licensed words pass."""
    store = made_store(tmp_path, block(
        "fx-made", lect="A", line="Kepo kepos, kepoke tepo (pepe) zzz mopo sosos!", after=AFTER,
        allowed={"pepe": "a made-up name", "sosos": " "}))
    rep = guide_checks.check(store)
    nothing = "is placed by nothing: no unit records it, no cell builds it and it is no headword"
    assert [f.message for f in rep.findings] == [f"word {n} of the fx-made block {nothing}" for n in (6, 7, 8)]
    assert all(f.line == 3 and f.path == "guides/notes/n.md" for f in rep.findings)
    assert not any(w in str(f) for f in rep.findings for w in ("zzz", "mopo", "sosos"))
    assert rep.constructed == {"blocks": 1, "with a word unplaced or outside its lect": 1}


def test_constructed_word_outside_its_lect(tmp_path, kit_schemas):
    """@AC-check_guides-21. A word recorded or built only in another lect is an error; in its own lect it passes."""
    store = made_store(tmp_path, block("fx-plain", lect="A", text="soko tosems kepo", frame=AFTER),
                       block("fx-plain", lect="B", text="soko tosems kepo", frame=AFTER))
    rep = guide_checks.check(store)
    assert [(f.line, f.message) for f in rep.findings] == [
        (3, f"word {n} of the fx-plain block is recorded or built only outside fx-a, the block's lect")
        for n in (1, 2)]
    assert rep.constructed == {"blocks": 2, "with a word unplaced or outside its lect": 1,
                               "with every word placed": 1}


def test_constructed_frame_must_resolve(tmp_path, kit_schemas):
    """@AC-check_guides-22. A frame that cites a held unit, or gives a reason for having none, passes; the rest are errors."""
    line = dict(lect="A", line="kepo")
    store = made_store(
        tmp_path, block("fx-made", after=AFTER, **line), block("fx-made", after=dict(reel="T9", at="1s"), **line),
        block("fx-made", **line), block("fx-made", after="NIL", why="fx-reason", **line),
        block("fx-made", after="nil", **line), block("fx-made", after="fx-other", **line),
        block("fx-plain", lect="A", text="kepo", frame="none", frame_reason="fx-reason"))
    rep = guide_checks.check(store)
    assert [f.message.removeprefix("the fx-made block ") for f in rep.findings] == [
        "names a frame that doesn't resolve to one unit", "names no frame, and doesn't say it has none",
        "says it follows no frame and gives no reason", "names a frame that doesn't resolve to one unit"]
    assert rep.constructed == {"blocks": 7, "with every word placed": 7, "with a frame unresolved": 4}


def test_constructed_block_needs_text_and_lect(tmp_path, kit_schemas):
    """@AC-check_guides-23. No text, an unknown lect label, or an entry that isn't a mapping is an error."""
    store = made_store(tmp_path, block("fx-made", lect="A", after=AFTER),
                       block("fx-made", lect="C", line="kepo", after=AFTER),
                       "```fx-made\n- fx-text\n```\n")
    rep = guide_checks.check(store)
    need = "the fx-made block needs a text and a lect label the configuration knows"
    assert [f.message for f in rep.findings] == [
        need, need, "the fx-made block holds an entry that isn't a mapping"]
    assert rep.constructed == {"blocks": 3}


def test_command_counts_constructed_blocks(tmp_path, kit_schemas):
    """@AC-check_guides-24. Before the last line, what became of the constructed blocks."""
    store = made_store(tmp_path, block("fx-plain", lect="A", text="kepo", frame=AFTER),
                       block("fx-plain", lect="A", text="zzz"))
    r = run_cli("--store", str(store))
    assert r.returncode == 1 and r.stdout.splitlines()[-2:] == [
        "[CONSTRUCTED] 2 block(s): 1 with every word placed, 1 with a word unplaced or outside its lect, "
        "1 with a frame unresolved",
        "1 guide(s), 0 citing block(s), 2 error(s), 0 warning(s)"]
    assert "[CONSTRUCTED]" not in run_cli("--store", str(store_with(tmp_path / "plain", {}))).stdout


def test_a_guide_named_by_its_file_name(tmp_path):
    """@AC-check_guides-25. An alias pattern over the file's stem gives the guide further names."""
    alias = ("  file_name: true\n  aliases:\n    - {match: 'fx-7-(.+)', names: ['topic-{1}']}\n"
             "    - {match: '(x)?fx-7-things', names: ['fx{1}also']}\n    - not-a-mapping\n")
    store = store_with(tmp_path, {
        "guides/entries/a.md": guide("See [[topic-things]], [[fxalso]], [[topic-nothing]] and [[topic-7-other]].",
                                     GOOD, headword="stemA"),
        "guides/entries/fx-7-things.md": guide(GOOD, headword="stemB"),
        "guides/entries/zfx-7-other.md": guide(GOOD, headword="stemC")},
        conf=CONF.replace("  file_name: true\n", alias))
    assert [f.message for f in guide_checks.check(store).findings] == ["links to a name no guide has"] * 2


def test_a_link_to_a_shape_of_a_suffix_family(tmp_path):
    """@AC-check_guides-26. A shape no guide has names the guide of its family's canonical shape."""
    files = {
        "guides/entries/a.md": guide("See [[sfx-1]], [[sfx-2]] and [[sfx-9]].", GOOD, headword="stemA"),
        "guides/entries/fam.md": guide(GOOD, headword="sfx-0"),
        "guides/entries/own.md": guide(GOOD, headword="stemB", variants=["sfx-2"]),
        "paradigm/fx-families.yaml": "families:\n  - {canonical: sfx-0, variants: [sfx-1, sfx-2]}\n"
                                     "  - {canonical: sfx-7, variants: [sfx-9, sfx-1]}\n",
        ".lectkit/formats.yaml": "files:\n  - {path: paradigm/fx-families.yaml, format: suffix-families}\n"}
    named = CONF + "  families: paradigm/fx-families.yaml\n"
    store = store_with(tmp_path, files, conf=named)
    assert [f.message for f in guide_checks.check(store).findings] == ["links to a name no guide has"] * 2
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [corpus.STAGE, model.STAGE])
    assert [f.message for f in guide_checks.check(store).findings] == ["links to a name no guide has"]
    con = db.connect_ro(store)
    names = guide_checks.LinkNames(yaml.safe_load(named)["links"], con)
    con.close()
    for rel in ("guides/entries/fam.md", "guides/entries/own.md"):
        names.add(rel, guides.read(store / rel, rel).frontmatter)
    assert names.guide("sfx-1") == "guides/entries/fam.md" and names.guide("sfx-2") == "guides/entries/own.md"
    assert names.guide("sfx-9") is None
    (store / ".lectkit/guides.yaml").write_text(CONF, encoding="utf-8")
    assert [f.message for f in guide_checks.check(store).findings] == ["links to a name no guide has"] * 2
