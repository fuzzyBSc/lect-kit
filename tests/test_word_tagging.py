"""Tests for lectkit.words (features/word_tagging.feature), on abstract fixture stores."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from lectkit import pipeline, site, words  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402
from lectkit.site import Page  # noqa: E402

F = "paradigm/fx-orthography.yaml"
DDL = """
CREATE TABLE model_file (path TEXT, format TEXT, tier TEXT NOT NULL);
CREATE TABLE grapheme (file TEXT, grapheme TEXT, ord INTEGER, kind TEXT, tier TEXT NOT NULL);
CREATE TABLE model_record (id INTEGER PRIMARY KEY, file TEXT, format TEXT, section TEXT,
                           key TEXT, ord INTEGER, data TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme (id TEXT, headword TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_variant (lexeme_id TEXT, form TEXT, tier TEXT NOT NULL);
CREATE TABLE form (id INTEGER, surface TEXT, tier TEXT NOT NULL);
CREATE TABLE form_alternant (form_id INTEGER, surface TEXT, tier TEXT NOT NULL);
"""
BARE = """
CREATE TABLE model_file (path TEXT, format TEXT, tier TEXT NOT NULL);
CREATE TABLE grapheme (file TEXT, grapheme TEXT, ord INTEGER, kind TEXT, tier TEXT NOT NULL);
CREATE TABLE model_record (id INTEGER PRIMARY KEY, file TEXT, format TEXT, section TEXT,
                           key TEXT, ord INTEGER, data TEXT, tier TEXT NOT NULL);
"""
GRAPHEMES = ["t", "k", "l", "m", "n", "g", "ng", "a", "i", "o"]


def rec(fmt, section, key, value):
    return ("model_record", (None, F, fmt, section, key, 0, json.dumps(value)))


ORTH = [("model_file", (F, "orthography"))] \
    + [("grapheme", (F, g, n, None)) for n, g in enumerate(GRAPHEMES)] \
    + [rec("orthography", "break_marker", None, "."),
       rec("orthography", "segment_markers", None, "-"),
       rec("orthography", "segment_markers", None, "·")]
SYL = [rec("syllabifier", "digraphs", None, "ng")] \
    + [rec("syllabifier", "vowels", None, v) for v in "aio"] \
    + [rec("syllabifier", "division", "onset", 1)]
LEX = [("lexeme", ("L1", "tika")), ("lexeme", ("L2", "ko")), ("lexeme_variant", ("L1", "tiko")),
       ("form", (1, "lomi")), ("form", (2, "ti")), ("form_alternant", (1, "lomo")),
       rec("fx-list", "fx-not", None, "mimo")]
WORDS = 'language: {default: und-x-fx, lects: {fx1: und-x-fx1}}\nsyllable_marker: "·"\n'
PROSE = WORDS + "prose: {minimum_syllables: 2, short_headwords: true}\n"


def make(tmp_path, body, conf=WORDS, rows=None, ddl=DDL, more=None) -> Path:
    store = tmp_path / "fx-open"
    store.mkdir(parents=True)

    def fill(ctx):
        tier = ctx.sources[-1].tier
        for table, values in ORTH + SYL + LEX if rows is None else rows:
            marks = ", ".join("?" * (len(values) + 1))
            ctx.con.execute(f"INSERT INTO {table} VALUES ({marks})", (*values, tier))

    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [Stage("fx-model", ddl, fill)])
    for rel, text in {"render/pages/one.yaml": "file: one.html\n", "render/words.yaml": conf}.items():
        if text is not None:
            (store / rel).parent.mkdir(parents=True, exist_ok=True)
            (store / rel).write_text(text, encoding="utf-8")

    def page(ctx):
        for rel, text in (more or {}).items():
            ctx.add_file(rel, text)
        return body
    make.report = site.render(store, [Page("one", page)])
    return store


def read(store, rel="one.html") -> str:
    return (store / "renderings" / rel).read_text(encoding="utf-8")


def one(tmp_path, body, conf=WORDS, **kw) -> str:
    return read(make(tmp_path, body, conf, **kw))


def test_no_file_no_tagging(tmp_path):
    """@AC-word_tagging-1. With no words file the page is as the renderer wrote it."""
    store = make(tmp_path, "<code>tika</code>", conf=None)
    assert read(store) == "<code>tika</code>"
    assert not (store / "renderings/assets").exists() and make.report.forms is None
    assert words.check(store) == [] and words.lang_of(None, "fx1") == ""


def test_holder_takes_tag_and_syllables(tmp_path):
    """@AC-word_tagging-2. A form holder is marked on itself, and no element is added."""
    text = one(tmp_path, "<p><code>tika lomi</code> and <span class=\"w\">Lomi</span></p>")
    assert '<code lang="und-x-fx" data-syl="ti·ka lo·mi">tika lomi</code>' in text
    assert '<span class="w" lang="und-x-fx" data-syl="lo·mi">Lomi</span>' in text
    assert text.count("<") == 6
    counts = make.report.counts["one"]
    assert counts["words tagged"] == 3 and counts["elements tagged"] == 2 and make.report.forms == 2


def test_only_lect_words_are_tagged_beside_other_words(tmp_path):
    """@AC-word_tagging-3. A holder with other words in it is not tagged whole: its lect words are, one by one."""
    assert one(tmp_path, "<code>tika (see xyz)</code>") == \
        '<code><span lang="und-x-fx" data-syl="ti·ka">tika</span> (see xyz)</code>'


def test_holder_with_no_lect_word(tmp_path):
    """@AC-word_tagging-4. Nothing is marked on a holder with no word of the lect, or none at all."""
    assert one(tmp_path, "<code>xyz.md</code><code></code><code>") == "<code>xyz.md</code><code></code><code>"


def test_marker_stands_for_the_break_marker(tmp_path):
    """@AC-word_tagging-5. The mark between syllables keeps two letters apart as the break marker did."""
    store = make(tmp_path, "<code>min.go mingo</code>")
    assert 'data-syl="min·go mi·ngo"' in read(store)
    m = words.Tagger.open(None, tmp_path / "nowhere")
    assert m is None
    from lectkit import db
    con = db.connect_ro(store)
    t = words.Tagger.open(con, store)
    con.close()
    assert t.matcher.key("min·go") == "min.go" == t.matcher.key("min.go") != t.matcher.key("mingo")


def test_segmented_form(tmp_path):
    """@AC-word_tagging-6. A form written with segment markers is divided as the word it spells."""
    text = one(tmp_path, "<code>tika-lo</code> <code>-lo</code>")
    assert 'data-syl="ti·ka·lo">tika-lo<' in text and 'data-syl="lo">-lo<' in text


def test_lect_language_tag(tmp_path):
    """@AC-word_tagging-7. The lect's own tag where the lect is known; a tag already there stays."""
    text = one(tmp_path, '<article data-lect="fx1"><code>tika</code><p><br><img src="a"/></article>'
                         '<p lang="und-x-fx1"><code>lomi</code></p><div data-lect="fx9"><p lang="en">'
                         '<code>tika</code></p></div><code lang="und-x-fx1">lomi</code></span>')
    assert text.count('<code lang="und-x-fx1" data-syl="ti·ka">') == 1
    assert '<p lang="und-x-fx1"><code lang="und-x-fx1" data-syl="lo·mi">' in text
    assert '<p lang="en"><code lang="und-x-fx" data-syl="ti·ka">' in text
    assert '<code lang="und-x-fx1" data-syl="lo·mi">lomi</code></span>' in text
    assert words.lang_of(words.load_config(tmp_path / "fx-open"), "fx1") == "und-x-fx1"
    assert words.lang_of(words.load_config(tmp_path / "fx-open"), "fx9") == ""


def test_known_words_in_running_text(tmp_path):
    """@AC-word_tagging-8. A word the model knows is wrapped where the store asks for it."""
    text = one(tmp_path, "<p>The word tika &amp; Lomi, lomo, tiko but not kati.</p>", PROSE)
    assert 'word <span lang="und-x-fx" data-syl="ti·ka">tika</span> &amp; ' in text
    assert '<span lang="und-x-fx" data-syl="lo·mi">Lomi</span>, <span' in text
    assert text.count("<span") == 4 and "not kati.</p>" in text
    assert make.report.counts["one"]["spans added"] == 4


def test_running_text_is_left_alone_unless_asked(tmp_path):
    """@AC-word_tagging-9. With no prose section a paragraph is unchanged."""
    assert one(tmp_path, "<p>The word tika.</p>") == "<p>The word tika.</p>"


def test_not_words(tmp_path):
    """@AC-word_tagging-10. A spelling the store lists is never marked, from the model or its own list."""
    conf = PROSE + "not_words: {model: {format: fx-list, section: fx-not}, list: [Tika]}\n"
    body = "<p>mimo tika lomi</p><code>mimo</code><code>tika</code>"
    assert one(tmp_path, body, conf) == body.replace("lomi", '<span lang="und-x-fx" data-syl="lo·mi">lomi</span>')


def test_short_words_in_running_text(tmp_path):
    """@AC-word_tagging-11. A short word is marked in running text only as a headword, where allowed."""
    text = one(tmp_path, "<p>ko ti</p>", PROSE)
    assert text == '<p><span lang="und-x-fx" data-syl="ko">ko</span> ti</p>'


def test_short_headwords_not_allowed(tmp_path):
    """@AC-word_tagging-11. Without the allowance a short headword is left as text too."""
    assert one(tmp_path, "<p>ko ti</p>", WORDS + "prose: {minimum_syllables: 2}\n") == "<p>ko ti</p>"


def test_structure_is_never_tagged(tmp_path):
    """@AC-word_tagging-12. Scripts, styles, comments, structure and the store's skipped tags are untouched."""
    body = ('<script>var a = "<code>tika</code>";</script><style>tika{}</style><pre><code>tika</code></pre>'
            "<nav>tika</nav><button>tika</button><!-- <code>tika</code> --><h2>tika <code>tika</code></h2>"
            '<span data-syl="x">tika</span><!DOCTYPE html>')
    assert one(tmp_path, body, PROSE + "skip: [H2]\n") == body


def test_holder_with_markup_inside(tmp_path):
    """@AC-word_tagging-13. Words of a holder that holds elements are wrapped one by one."""
    text = one(tmp_path, "<code>tika<strong>lomi</strong> kati</code><code><em>ko</em></code>")
    assert text == ('<code><span lang="und-x-fx" data-syl="ti·ka">tika</span><strong>'
                    '<span lang="und-x-fx" data-syl="lo·mi">lomi</span></strong> '
                    '<span lang="und-x-fx" data-syl="ka·ti">kati</span></code>'
                    '<code><em><span lang="und-x-fx" data-syl="ko">ko</span></em></code>')


def test_store_chooses_the_holders(tmp_path):
    """@AC-word_tagging-14. The holders are the store's: a tag with a class, or a child of one."""
    text = one(tmp_path, '<table><tr class="line"><td>tika</td></tr><tr><td class="form x">lomi</td>'
                         "<td>ko</td></tr></table><code>tika</code>",
               WORDS + 'holders: [td.form, "tr.line>td"]\n')
    assert text.count("data-syl") == 2 and '<td lang="und-x-fx" data-syl="ti·ka">' in text
    assert '<td class="form x" lang="und-x-fx" data-syl="lo·mi">' in text


def test_default_holders_include_a_line_of_cells(tmp_path):
    """@AC-word_tagging-14. Without the list, the kit's own form markup is what holds forms."""
    text = one(tmp_path, '<table><tr class="c-text" lang="und-x-fx1"><td>tika</td></tr></table>')
    assert '<td lang="und-x-fx1" data-syl="ti·ka">tika</td>' in text


def test_word_the_model_cannot_divide(tmp_path):
    """@AC-word_tagging-15. With no syllable rules a lect word is not marked, and is counted."""
    store = make(tmp_path, "<code>tika</code><code><b>lomi</b></code>", rows=ORTH, ddl=BARE)
    assert "data-syl" not in read(store)
    assert make.report.counts["one"]["forms with no syllables"] == 2


def test_prose_on_a_model_with_no_lexicon(tmp_path):
    """@AC-word_tagging-8. A model with no lexicon tables knows no word of running text."""
    assert one(tmp_path, "<p>tika</p>", PROSE, rows=ORTH + SYL, ddl=BARE) == "<p>tika</p>"


def test_pages_left_out(tmp_path):
    """@AC-word_tagging-16. A page the store skips is as written; further pages are marked like the first."""
    store = make(tmp_path, "<code>tika</code>", WORDS + "pages: {skip: [plain/*]}\n",
                 more={"plain/a.html": "<code>tika</code>", "other/b.html": "<code>tika</code>",
                       "other/b.json": '"<code>tika</code>"'})
    assert read(store, "plain/a.html") == "<code>tika</code>"
    assert "data-syl" in read(store, "other/b.html") and "data-syl" not in read(store, "other/b.json")


def test_browser_files(tmp_path):
    """@AC-word_tagging-17. The orthography goes to the browser as data, beside a script with none in it."""
    store = make(tmp_path, "<code>tika</code>")
    data = json.loads(read(store, "assets/words.json"))
    assert set(data["orthography"]["graphemes"]) == set(GRAPHEMES)
    assert data["orthography"]["break_marker"] == "." and data["orthography"]["segment_markers"] == ["-", "·"]
    assert data["orthography"]["fold"] == {"case": True, "marks": True}
    assert data["syllable_marker"] == "·" and data["placeholder"] == "_"
    assert data["langs"] == ["und-x-fx", "und-x-fx1"]
    script = read(store, "assets/lk_words.js")
    assert "create" in script and '"ng"' not in script


def test_citing_block_carries_its_lect(tmp_path):
    """@AC-word_tagging-18. A quoted line's code element has its unit's lect's tag before the page is marked."""
    import test_guide_pages as gp
    store = gp.make(tmp_path, {
        "guides/entries/stema.md": gp.guide("### stemA", gp.block("fx-quote", gp.KEY)),
        "render/words.yaml": 'language: {default: und-x-fx, lects: {fx-a: und-x-fxa}}\nsyllable_marker: "-"\n'})
    gp.render(store)
    assert '<code lang="und-x-fxa"' in gp.out(store, "fx-dict.html")


@pytest.mark.parametrize("conf, needle", [
    ("- a\n", "expected a mapping"), ("lang: [", "not valid YAML"),
    (WORDS + "fx: 1\n", "doesn't have (fx)"), ("language: {lects: {}}\n", "default tag"),
    ('language: {default: und}\nsyllable_marker: "."\n', "segment marker"),
    ('language: {default: und}\nsyllable_marker: "+"\n', "segment marker")])
def test_unusable_words_file(tmp_path, conf, needle):
    """@AC-word_tagging-19. A words file the kit cannot read stops the render, naming the file."""
    with pytest.raises(site.RenderError, match="render/words.yaml") as e:
        make(tmp_path, "<code>tika</code>", conf)
    assert needle in str(e.value)


def test_check_passes_what_the_model_bears_out(tmp_path):
    """@AC-word_tagging-20 @AC-word_tagging-23. A site as rendered has nothing to report, and the
    script keys every marked form as the kit does."""
    store = make(tmp_path, "<code>tika min.go (xyz)</code><p>Lomi</p>", PROSE)
    assert shutil.which("node") and words.check(store) == []


def test_check_finds_what_the_model_did_not_give(tmp_path):
    """@AC-word_tagging-21 @AC-word_tagging-22. A changed entry, a short list and an entry that spells
    another word are errors that name the page and no word."""
    store = make(tmp_path, "<code>tika lomi</code><code>min.go</code><code>tika ko</code>")
    f = store / "renderings/one.html"
    f.write_text(read(store).replace("ti·ka lo·mi", "tik·a lo·mi").replace("min·go", "mi·ngo")
                 .replace("ti·ka ko", "ti·ka"), encoding="utf-8")
    found = [str(x) for x in words.check(store)]
    assert found == ["[ERROR] one.html: has 1 element(s) whose entries don't number their words",
                     "[ERROR] one.html: has 1 word(s) whose syllables spell another word",
                     "[ERROR] one.html: has 1 word(s) with syllables the model didn't give"]


def test_check_finds_a_script_that_keys_differently(tmp_path):
    """@AC-word_tagging-23. A script whose keys are not the kit's is an error that says how many differ."""
    store = make(tmp_path, "<code>tika</code>")
    script = store / "renderings/assets/lk_words.js"
    script.write_text(script.read_text(encoding="utf-8").replace('return parts.join("");', 'return "x";'),
                      encoding="utf-8")
    assert [str(x) for x in words.check(store)] == \
        ["[ERROR] assets/lk_words.js: reads 2 marked form(s) differently from the kit"]
    script.write_text("throw new Error('fx');", encoding="utf-8")
    assert "reads 2 marked form(s) differently" in str(words.check(store)[0])


def test_check_without_node_or_script(tmp_path):
    """@AC-word_tagging-24. With no Node the script is not run, and a warning says so."""
    store = make(tmp_path, "<code>tika</code>")
    assert [str(x) for x in words.check(store, node="fx-no-such-node")] == \
        ["[WARN] assets/lk_words.js: wasn't run against the kit's keys: no Node here"]
    (store / "renderings/assets/lk_words.js").unlink()
    assert words.check(store) == []


def test_syllable_needs_a_vowel(tmp_path):
    """@AC-word_tagging-25. Letters that are graphemes but make a syllable with no vowel are not marked."""
    store = make(tmp_path, "<code>tk</code>")
    assert read(store) == "<code>tk</code>"
    assert make.report.counts["one"]["forms with no syllables"] == 0


def test_a_page_can_ask_for_a_drawn_forms_marks(tmp_path):
    """@AC-word_tagging-26. The marks of a form a script will draw are the ones a holder would carry."""
    got = {}

    def page(ctx):
        got.update(a=ctx.mark("tika-lomi"), b=ctx.mark("tk"), c=ctx.mark("lomi", "fx1"), d=ctx.mark(""))
        return "<p>x</p>"
    store = make(tmp_path / "on", "")
    site.render(store, [Page("one", page)])
    assert got == {"a": ("und-x-fx", "ti·ka·lo·mi"), "b": None, "c": ("und-x-fx1", "lo·mi"), "d": None}
    store = make(tmp_path / "off", "", conf=None)
    site.render(store, [Page("one", page)])
    assert got["a"] is None
