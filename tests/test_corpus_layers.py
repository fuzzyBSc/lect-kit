"""Tests for a corpus document a higher tier adds to, on abstract fixture stores (tiers
fx-open, fx-a, fx-b). Every form is made up, in the fixture orthography of
test_corpus_stage."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import heading_refs, pipeline, tiers  # noqa: E402
from lectkit.stages import corpus  # noqa: E402
from test_corpus_stage import MAP, make, q  # noqa: E402

REL = "corpus/tr/one.md"
GAPS = MAP + "gaps:\n  mark: '\\{\\{(?P<id>[a-z0-9-]+)\\|(?P<shown>[^}]*)\\}\\}'\n"
REG = """\
register: 1
tiers:
 - {id: fx-open, name: Open, store: {path: fx-open, remote: allowed}}
 - {id: fx-a, name: A, sees: [fx-open], store: {path: fx-a, remote: allowed}}
 - {id: fx-b, name: B, sees: [fx-open, fx-a], store: {path: fx-b, remote: allowed}}
"""
LOW = "## T\n\n- `T1 1.0` **Speaker One:** kepo\n- `T1 3.0` **Speaker One:** tosem\n"


def stores(tmp_path: Path, low: str, high: str | None, cmap: str = MAP, top: str | None = None) -> Path:
    make(tmp_path / "fx-open", {REL: low}, cmap=cmap)
    for tier, text in (("fx-a", high), ("fx-b", top)):
        (tmp_path / tier).mkdir(exist_ok=True)
        make(tmp_path / tier, {REL: text} if text is not None else {}, cmap=None, speakers=None, orth=None)
    (tmp_path / "tiers.yaml").write_text(REG, encoding="utf-8")
    return tmp_path


def build(root: Path, audience: str = "fx-a") -> Path:
    pipeline.build(tiers.load(root / "tiers.yaml"), audience, [corpus.STAGE])
    return root / audience


UNITS = "SELECT anchor, text, tier FROM utterance ORDER BY ord"
WORDS = "SELECT t.key, t.status, t.tier FROM token t JOIN utterance u ON u.id = t.utterance_id ORDER BY u.ord, t.ord"


def test_a_higher_tier_adds_units(tmp_path):
    """@AC-corpus_layers-1. One document of the lower tier; the added unit, its words and its citation take the higher tier."""
    high = "---\nlayer:\n  follows: {T1 2.0: T1 1.0}\n---\n- `T1 2.0` **Speaker One:** meko pemo\n"
    top = build(stores(tmp_path, LOW, high))
    assert q(top, "SELECT path, tier FROM document") == [(REL, "fx-open")]
    assert q(top, UNITS) == [("T1 1.0", "kepo", "fx-open"), ("T1 2.0", "meko pemo", "fx-a"),
                             ("T1 3.0", "tosem", "fx-open")]
    assert q(top, WORDS) == [("kepo", None, "fx-open"), ("meko", None, "fx-a"), ("pemo", None, "fx-a"),
                             ("tosem", None, "fx-open")]
    assert q(top, "SELECT anchor, section, tier FROM citation ORDER BY utterance_id") == [
        ("T1 1.0", "T", "fx-open"), ("T1 2.0", "T", "fx-a"), ("T1 3.0", "T", "fx-open")]
    low = build(tmp_path, "fx-open")
    assert q(low, UNITS) == [("T1 1.0", "kepo", "fx-open"), ("T1 3.0", "tosem", "fx-open")]
    assert q(low, "SELECT count(*) FROM token WHERE tier != 'fx-open'") == [(0,)]


def test_where_an_added_unit_goes(tmp_path):
    """@AC-corpus_layers-2. No place: first, then straight after the layer's unit before it; a place: after the unit named."""
    high = ("---\nlayer:\n  follows: {t1 2.5: T1 1.0}\n---\n- `T1 0.1` **Speaker One:** meko\n"
            "- `T1 0.2` **Speaker One:** pemo\n- `T1 2.5` **Speaker One:** sekem\n")
    top = build(stores(tmp_path, LOW, high))
    assert [r[0] for r in q(top, UNITS)] == ["T1 0.1", "T1 0.2", "T1 1.0", "T1 2.5", "T1 3.0"]
    for follows, said in (("{T1 2.5: T9 9.9}", "fx-a's copy puts a unit after one the document doesn't have"),
                          ("{T9 9.9: T1 1.0}", "fx-a's copy places a unit it doesn't hold")):
        (tmp_path / "fx-a" / REL).write_text(
            f"---\nlayer:\n  follows: {follows}\n---\n- `T1 2.5` **Speaker One:** sekem\n", encoding="utf-8")
        with pytest.raises(pipeline.BuildError, match=rf"CorpusError: corpus/tr/one\.md: {said}$"):
            build(tmp_path)


@pytest.mark.parametrize("high, said", [
    ("- `t1 1.0` **Speaker One:** fxsecret\n", "fx-a's copy writes a unit the document already has"),
    ("---\nfx-note: fxsecret\n---\n", "the frontmatter of fx-a's copy holds layer, and nothing else"),
    ("---\nlayer: {fxsecret: 1}\n---\n", "fx-a's layer holds fills, follows and precedes, and nothing else"),
    ("---\nlayer: {fills: [fxsecret]}\n---\n", "fx-a's layer: fills maps a name to text"),
    ("---\nlayer: [\n---\n", "the frontmatter of fx-a's copy can't be read"),
])
def test_a_layer_cant_rewrite_the_document(tmp_path, high, said):
    """@AC-corpus_layers-3. The error names the document and the tier, and nothing the layer holds."""
    with pytest.raises(pipeline.BuildError, match=r"CorpusError: corpus/tr/one\.md: " + said + "$") as e:
        build(stores(tmp_path, LOW, high))
    assert "fxsecret" not in str(e.value)


def test_a_layer_on_a_document_that_isnt_read(tmp_path):
    """@AC-corpus_layers-3. A layer adds only to a document the build reads."""
    with pytest.raises(pipeline.BuildError, match=r"CorpusError: corpus/tr/one\.md: fx-a adds to a document that isn't read$"):
        build(stores(tmp_path, "---\nretired: true\n---\n" + LOW, "- `T1 2.0` **Speaker One:** meko\n"))


GAPPED = ("## T\n\n- `T1 1.0` **Speaker One:** kepo {{g1|tosem}} meko\n"
          "- `T1 2.0` **Speaker One:** tosem sekem\n")


def test_a_gap_shows_its_stand_in(tmp_path):
    """@AC-corpus_layers-4. The unit reads with the substitute, which is evidence for no word; the same word elsewhere still is."""
    low = build(stores(tmp_path, GAPPED, None, cmap=GAPS), "fx-open")
    assert q(low, UNITS) == [("T1 1.0", "kepo tosem meko", "fx-open"), ("T1 2.0", "tosem sekem", "fx-open")]
    assert q(low, WORDS) == [("kepo", None, "fx-open"), ("tosem", "stand-in", "fx-open"), ("meko", None, "fx-open"),
                             ("tosem", None, "fx-open"), ("sekem", None, "fx-open")]
    top = build(tmp_path)               # a higher audience with no fill reads the same
    assert q(top, WORDS) == q(low, WORDS)


def test_a_higher_tier_fills_a_gap(tmp_path):
    """@AC-corpus_layers-5. The unit holds the fill and takes its tier; two tiers can't fill one gap."""
    fill = "---\nlayer:\n  fills: {g1: pemo}\n---\n"
    top = build(stores(tmp_path, GAPPED, fill, cmap=GAPS))
    assert q(top, UNITS) == [("T1 1.0", "kepo pemo meko", "fx-a"), ("T1 2.0", "tosem sekem", "fx-open")]
    assert q(top, WORDS) == [("kepo", None, "fx-a"), ("pemo", None, "fx-a"), ("meko", None, "fx-a"),
                             ("tosem", None, "fx-open"), ("sekem", None, "fx-open")]
    assert q(top, "SELECT text, tier FROM citation ORDER BY utterance_id")[0] == ("kepo pemo meko", "fx-a")
    low = build(tmp_path, "fx-open")
    assert q(low, UNITS)[0] == ("T1 1.0", "kepo tosem meko", "fx-open")
    (tmp_path / "fx-b" / REL).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / "fx-b" / REL).write_text(fill, encoding="utf-8")
    with pytest.raises(pipeline.BuildError, match=r"CorpusError: corpus/tr/one\.md: fx-a and fx-b both fill one gap$"):
        build(tmp_path, "fx-b")


def test_two_tiers_fill_two_gaps(tmp_path):
    """@AC-corpus_layers-5. A unit takes the lowest tier whose fills make it what the audience reads."""
    low = ("- `T1 1.0` **Speaker One:** kepo {{g1|tosem}}\n- `T1 2.0` **Speaker One:** {{g2|tosem}} sekem\n"
           "- `T1 3.0` **Speaker One:** meko\n")
    root = stores(tmp_path, low, "---\nlayer:\n  fills: {g1: pemo}\n---\n", cmap=GAPS,
                  top="---\nlayer:\n  fills: {g2: temo}\n---\n")
    assert q(build(root, "fx-b"), UNITS) == [("T1 1.0", "kepo pemo", "fx-a"), ("T1 2.0", "temo sekem", "fx-b"),
                                             ("T1 3.0", "meko", "fx-open")]
    assert q(build(root, "fx-a"), UNITS) == [("T1 1.0", "kepo pemo", "fx-a"), ("T1 2.0", "tosem sekem", "fx-open"),
                                             ("T1 3.0", "meko", "fx-open")]
    assert [r[1] for r in q(root / "fx-a", WORDS)] == [None, None, "stand-in", None, None]


def test_no_gap_mark_and_no_layers(tmp_path):
    """@AC-corpus_layers-6. Without a mark the text is read as written; a bad mark stops the build."""
    low = build(stores(tmp_path, "- `T1 1.0` **Speaker One:** kepo {{g1|tosem}} meko\n", None), "fx-open")
    assert q(low, UNITS) == [("T1 1.0", "kepo {{g1|tosem}} meko", "fx-open")]
    assert "stand-in" not in [r[1] for r in q(low, WORDS)]
    for bad, said in (("'('", "gaps: mark is not a pattern"), ("'x'", "gaps: mark needs the groups id and shown")):
        (tmp_path / "fx-open/.lectkit/corpus.yaml").write_text(MAP + f"gaps:\n  mark: {bad}\n", encoding="utf-8")
        with pytest.raises(pipeline.BuildError, match=rf"CorpusError: \.lectkit/corpus\.yaml: {said}$"):
            build(tmp_path, "fx-open")
    (tmp_path / "fx-open/.lectkit/corpus.yaml").write_text(MAP + "gaps: {fx: 1}\n", encoding="utf-8")
    with pytest.raises(pipeline.BuildError, match=r"CorpusError: \.lectkit/corpus\.yaml: gaps holds mark, and nothing else$"):
        build(tmp_path, "fx-open")


def test_a_timed_unit_goes_by_its_time(tmp_path):
    """@AC-corpus_layers-2. Where the map says how an anchor gives a time, a unit with no place goes by its own time, and repeats no anchor."""
    timed = MAP.replace('unread_if: {retired: "true"}',
                        'unread_if: {retired: "true"}\n    anchor_parts: "(?P<source>[A-Z0-9]+) (?P<time>[0-9.]+)"')
    assert timed != MAP
    high = ("- `T1 2.0` **Speaker One:** meko\n- `T1 0.5` **Speaker One:** pemo\n"
            "- `T1 9.0` **Speaker One:** sekem\n- `T7 1.5` **Speaker One:** temo\n")
    top = build(stores(tmp_path, LOW, high, cmap=timed))
    assert [r[0] for r in q(top, UNITS)] == ["T1 0.5", "T1 1.0", "T1 2.0", "T1 3.0", "T1 9.0", "T7 1.5"]


def test_a_fill_cant_change_how_the_document_divides(tmp_path):
    """@AC-corpus_layers-5. A fill is words of its unit: one that opens another unit stops the build."""
    fill = '---\nlayer:\n  fills:\n    g1: "pemo\\n- `T1 1.5` **Speaker One:** fxsecret"\n---\n'
    with pytest.raises(pipeline.BuildError,
                       match=r"CorpusError: corpus/tr/one\.md: a gap changes how the document divides into units$"):
        build(stores(tmp_path, GAPPED, fill, cmap=GAPS))


def test_an_added_unit_reads_under_the_heading_in_force(tmp_path):
    """@AC-corpus_layers-7. A layer's unit takes the document's heading where it lands, unless the layer opens one above it."""
    from lectkit import hgrep, matching, yamlio
    from lectkit.corpus_readers import CorpusMap, Speakers
    from test_corpus_stage import ORTH, SPEAKERS
    timed = MAP.replace('unread_if: {retired: "true"}',
                        'unread_if: {retired: "true"}\n    anchor_parts: "(?P<source>[A-Z0-9]+) (?P<time>[0-9.]+)"')
    low = ("## One\n\n- `T1 1.0` **Speaker One:** kepo\n\n## Two\n\n- `T1 5.0` **Speaker One:** tosem\n"
           "- `T1 9.0` **Speaker One:** tosem\n\n## Three\n\n- `T1 12.0` **Speaker One:** tosem\n")
    high = ("- `T1 2.0` **Speaker One:** meko\n\n## Fx held\n\n- `T1 6.0` **Speaker One:** pemo\n"
            "- `T1 6.0` **Speaker One:** sekem\n- `T1 9.5` **Speaker One:** temo\n- `T1 13.0` **Speaker One:** temo\n"
            "- `T1 0.5` **Speaker One:** temo\n")
    top = build(stores(tmp_path, low, high, cmap=timed))
    assert q(top, "SELECT anchor, section, tier FROM utterance ORDER BY ord") == [
        ("T1 0.5", None, "fx-a"), ("T1 1.0", "One", "fx-open"), ("T1 2.0", "One", "fx-a"),
        ("T1 5.0", "Two", "fx-open"), ("T1 6.0", "Fx held", "fx-a"), ("T1 6.0", "Fx held", "fx-a"),
        ("T1 9.0", "Two", "fx-open"), ("T1 9.5", "Fx held", "fx-a"),
        ("T1 12.0", "Three", "fx-open"), ("T1 13.0", "Three", "fx-a")]
    m = matching.Matcher(hgrep.Orthography.from_doc(yamlio.load(ORTH), "o"))
    who = Speakers.from_doc(yamlio.load(SPEAKERS))
    got = corpus.composed(CorpusMap.from_doc(yamlio.load(timed), m, who), who, m, "fx-open", REL, low, [("fx-a", high)])
    assert [(u.anchor, u.tier) for u in got][:3] == [("T1 0.5", "fx-a"), ("T1 1.0", None), ("T1 2.0", "fx-a")]


TIMED = MAP.replace('unread_if: {retired: "true"}',
                    'unread_if: {retired: "true"}\n    anchor_parts: "(?P<source>[A-Z0-9]+) (?P<time>[0-9.]+)"')


def test_a_layer_opens_a_heading_twice_in_the_same_words(tmp_path):
    """@AC-corpus_layers-7. Each heading line of a layer opens a heading, whatever the one before it says."""
    low = "## One\n\n- `T1 1.0` **Speaker One:** kepo\n\n## Two\n\n- `T1 5.0` **Speaker One:** tosem\n"
    high = ("## Fx held\n\n- `T1 2.0` **Speaker One:** meko\n\n## Fx held\n\n- `T1 6.0` **Speaker One:** pemo\n"
            "- `T1 7.0` **Speaker One:** sekem\n")
    top = build(stores(tmp_path, low, high, cmap=TIMED))
    assert q(top, "SELECT anchor, section, tier FROM utterance ORDER BY ord") == [
        ("T1 1.0", "One", "fx-open"), ("T1 2.0", "Fx held", "fx-a"), ("T1 5.0", "Two", "fx-open"),
        ("T1 6.0", "Fx held", "fx-a"), ("T1 7.0", "Fx held", "fx-a")]


def test_a_layer_can_put_a_unit_before_a_unit_of_the_document(tmp_path):
    """@AC-corpus_layers-8. The unit comes straight before the one named, under its heading; the layer's next unit follows it."""
    low = ("## One\n\n- `T1 1.0` **Speaker One:** kepo\n\n## Two\n\n- `T1 5.0` **Speaker One:** tosem\n")
    high = ("---\nlayer:\n  precedes: {T1 3.0: t1 5.0}\n---\n- `T1 2.0` **Speaker One:** meko\n"
            "- `T1 3.0` **Speaker One:** pemo\n- `fx-note` **Speaker One:** sekem\n")
    top = build(stores(tmp_path, low, high, cmap=TIMED))
    assert q(top, "SELECT anchor, section, tier FROM utterance ORDER BY ord") == [
        ("T1 1.0", "One", "fx-open"), ("T1 2.0", "One", "fx-a"), ("T1 3.0", "Two", "fx-a"),
        ("fx-note", "Two", "fx-a"), ("T1 5.0", "Two", "fx-open")]
    # A heading the layer wrote above them stays with the units before the placed one.
    headed = high.replace("---\n- `T1 2.0`", "---\n## Fx held\n\n- `T1 2.0`")
    assert headed != high
    top = build(stores(tmp_path / "headed", low, headed, cmap=TIMED))
    assert q(top, "SELECT anchor, section, tier FROM utterance ORDER BY ord") == [
        ("T1 1.0", "One", "fx-open"), ("T1 2.0", "Fx held", "fx-a"), ("T1 3.0", "Two", "fx-a"),
        ("fx-note", "Two", "fx-a"), ("T1 5.0", "Two", "fx-open")]
    for layer, said in (("precedes: {T1 3.0: T9 9.9}", "puts a unit before one the document doesn't have, or gives it two places"),
                        ("precedes: {T1 3.0: T1 5.0}\n  follows: {T1 3.0: T1 1.0}",
                         "puts a unit before one the document doesn't have, or gives it two places"),
                        ("precedes: {T9 9.9: T1 5.0}", "places a unit it doesn't hold")):
        (tmp_path / "fx-a" / REL).write_text(f"---\nlayer:\n  {layer}\n---\n- `T1 3.0` **Speaker One:** pemo\n",
                                             encoding="utf-8")
        with pytest.raises(pipeline.BuildError, match=rf"CorpusError: corpus/tr/one\.md: fx-a's copy {said}$"):
            build(tmp_path)


def test_a_layer_names_a_heading_by_its_code(tmp_path):
    """@AC-corpus_layers-9. The unit reads under the heading the code names; nothing is restated."""
    low = "## One\n\n- `T1 1.0` **Speaker One:** kepo\n\n## Two\n\n- `T1 5.0` **Speaker One:** tosem\n"
    high = f"{heading_refs.line('Two')}\n\n- `T1 6.0` **Speaker One:** meko\n\n## Fx held\n\n- `T1 7.0` **Speaker One:** pemo\n"
    top = f"{heading_refs.line('Fx held', 3)}\n\n- `T1 8.0` **Speaker One:** sekem\n"
    root = stores(tmp_path, low, high, cmap=TIMED, top=top)
    assert q(build(root, "fx-b"), "SELECT anchor, section, tier FROM utterance ORDER BY ord") == [
        ("T1 1.0", "One", "fx-open"), ("T1 5.0", "Two", "fx-open"), ("T1 6.0", "Two", "fx-a"),
        ("T1 7.0", "Fx held", "fx-a"), ("T1 8.0", "Fx held", "fx-b")]
    (tmp_path / "fx-a" / REL).write_text(f"{heading_refs.line('Fx gone')}\n\n- `T1 6.0` **Speaker One:** meko\n",
                                         encoding="utf-8")
    with pytest.raises(pipeline.BuildError,
                       match=r"CorpusError: corpus/tr/one\.md: fx-a's copy names a heading or a header row the document doesn't have$"):
        build(tmp_path)


def test_a_layer_names_a_header_row_by_its_code(tmp_path):
    """@AC-corpus_layers-10. The layer's rows are read by the header row the code names."""
    rel, head, row = "corpus/un/u.md", "| Fx printed | Fx  english |", "| kepo | thing | ^ab12"
    cmap = MAP.replace("reader: units}", 'reader: units, columns: {text: "fx printed", translation: "fx*english"}}')
    high = ("---\nlayer:\n  follows: {cd34: ab12}\n---\n" + heading_refs.MARK + heading_refs.code(head)
            + "\n|---|---|\n| meko | other | ^cd34\n")
    make(tmp_path / "fx-open", {rel: f"## T\n\n{head}\n|---|---|\n{row}\n"}, cmap=cmap)
    make(tmp_path / "fx-a", {rel: high}, cmap=None, speakers=None, orth=None)
    (tmp_path / "fx-b").mkdir()
    (tmp_path / "tiers.yaml").write_text(REG, encoding="utf-8")
    assert q(build(tmp_path), "SELECT anchor, text, translation, section, tier FROM utterance ORDER BY ord") == [
        ("ab12", "kepo", "thing", "T", "fx-open"), ("cd34", "meko", "other", "T", "fx-a")]
    (tmp_path / "fx-a" / rel).write_text(high.replace(heading_refs.code(head), heading_refs.code(row)),
                                         encoding="utf-8")
    with pytest.raises(pipeline.BuildError,
                       match=r"CorpusError: corpus/un/u\.md: fx-a's copy names a heading or a header row "
                             r"the document doesn't have$") as e:
        build(tmp_path)
    assert heading_refs.code(row) not in str(e.value)


def test_a_layer_of_analysis_alone_is_read(tmp_path):
    """@AC-corpus_layers-11. A copy with no unit of its own still gives the tier its analysis records."""
    from test_corpus_stage import LMAP, WORD_HEAD, project, table
    high = project(table("Word", "token", WORD_HEAD, "T1 1.0 | kepo | fx-lex-1 | high"))
    root = stores(tmp_path, LOW, high, cmap=LMAP)
    records = "SELECT kind, unit, written, value, tier FROM analysis ORDER BY id"
    assert q(build(root), records) == [("word", "T1 1.0", "kepo", "fx-lex-1", "fx-a")]
    assert q(build(root, "fx-open"), records) == []
