"""Tests for lectkit.site and the spellings page, on abstract fixture stores."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import db, pipeline, site  # noqa: E402
from lectkit.pages import spellings  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402
from lectkit.site import Page  # noqa: E402
from lectkit.stages import model  # noqa: E402

T1 = "CREATE TABLE t1 (v TEXT, tier TEXT NOT NULL);"


def _fill(ctx):
    ctx.con.execute("INSERT INTO t1 VALUES ('row-1', ?)", (ctx.sources[-1].tier,))


def _one(ctx):
    v = ctx.con.execute("SELECT v FROM t1").fetchone()[0]
    return ctx.shell(f"<p>{v}</p>")


ONE = Page("one", _one)
TWO = Page("two", lambda ctx: ctx.shell("<p>second</p>"))


def write(store: Path, rel: str, text: str) -> None:
    f = store / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")


@pytest.fixture
def store(tmp_path):
    s = tmp_path / "fx-open"
    s.mkdir()
    reg, audience = pipeline.single_store(s)
    pipeline.build(reg, audience, [Stage("one", T1, _fill)])
    return s


def test_page_is_written_under_the_prefix(store):
    """@AC-render-1. The page lands in renderings/<prefix>/ under its wording's file name."""
    write(store, "render/site.yaml", "prefix: fxsite\nlanguage: ja\n")
    write(store, "render/pages/one.yaml", "file: fx-one.html\ntitle: Page one\nlede: About it\n")
    rep = site.render(store, [ONE])
    assert rep.written == [("one", "fx-one.html")]
    text = (store / "renderings/fxsite/fx-one.html").read_text(encoding="utf-8")
    assert '<html lang="ja">' in text and "<h1>Page one</h1>" in text
    assert '<p class="lede">About it</p>' in text and "<p>row-1</p>" in text


def test_page_without_wording_is_skipped(store):
    """@AC-render-2. Only pages the store has wording for are written."""
    write(store, "render/pages/one.yaml", "file: one.html\ntitle: One\n")
    rep = site.render(store, [ONE, TWO])
    assert rep.written == [("one", "one.html")] and rep.skipped == ["two"]
    assert sorted(p.name for p in (store / "renderings").iterdir()) == ["one.html"]


def test_no_site_file(store):
    """@AC-render-3. With no site file the page is at the top of renderings/, in English."""
    write(store, "render/pages/one.yaml", "file: one.html\ntitle: One\n")
    site.render(store, [ONE])
    text = (store / "renderings/one.html").read_text(encoding="utf-8")
    assert '<html lang="en">' in text and 'class="lede"' not in text


@pytest.mark.parametrize("wording, needle", [
    ("file: one.html\n", "page one: its wording needs 'title'"),
    ("title: One\n", "page one: its wording needs 'file'"),
    ("file: sub/one.html\ntitle: One\n", "page one: its wording needs 'file'"),
    ("- a\n", "render/pages/one.yaml must be a mapping"),
    ("file: [\n", "render/pages/one.yaml is not valid YAML"),
])
def test_missing_wording_stops_the_render(store, wording, needle):
    """@AC-render-4. A missing or unusable wording key is an error naming the page and key."""
    write(store, "render/pages/one.yaml", wording)
    with pytest.raises(site.RenderError, match=needle):
        site.render(store, [ONE])


def test_bad_prefix_stops_the_render(store):
    """@AC-render-4. A prefix that isn't one folder name is an error."""
    write(store, "render/site.yaml", "prefix: a/b\n")
    with pytest.raises(site.RenderError, match="prefix must be one folder name"):
        site.render(store, [ONE])


def test_wording_is_escaped(store):
    """@AC-render-5. Markup in wording is shown as characters."""
    write(store, "render/pages/one.yaml", "file: one.html\ntitle: 'A <b> title'\n")
    site.render(store, [ONE])
    text = (store / "renderings/one.html").read_text(encoding="utf-8")
    assert "A &lt;b&gt; title" in text and "<b>" not in text


def test_links_resolve_to_published_pages(store):
    """@AC-render-6. A link to a published page points at its file; one to an unpublished page is left out."""
    write(store, "render/pages/one.yaml",
          "file: one.html\ntitle: One\nlinks:\n  - {page: two, text: To two}\n"
          "  - {page: three, text: To three}\n  - not-a-mapping\n")
    write(store, "render/pages/two.yaml", "file: fx-two.html\ntitle: Two\n")
    site.render(store, [ONE, TWO])
    text = (store / "renderings/one.html").read_text(encoding="utf-8")
    assert '<a href="fx-two.html">To two</a>' in text and "To three" not in text
    assert "nav class=\"links\"" not in (store / "renderings/fx-two.html").read_text(encoding="utf-8")


def cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "render.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


def test_unbuilt_store_cannot_render(tmp_path):
    """@AC-render-7. Without a database the command exits 1 and says to build."""
    r = cli("--store", str(tmp_path))
    assert r.returncode == 1 and "run the build first" in r.stderr


SPELLING = """\
source: {author: "Hon. Fx Author, of somewhere", date: '1890-1900', language: "Lect One (a note). More."}
grapheme_rules:
  - id: r1
    historical: [oo]
    modern: [u, uu]
    confidence: high
    context: "any <a> and `b`"
    examples:
      - {historical: [stemoo], modern: [stemu]}
      - {historical: [othoo], modern: [othu]}
  - {id: r2, historical: ["<ee>"], modern: ["`i`"], confidence: low}
word_list:
  - {historical: [stemoo], modern: [stemu]}
"""
WORDS_ONLY = """\
source: {author: Fx Lister, date: '1850', language: Lect Two}
word_list:
  - {historical: [stemee], modern: [stemi]}
  - {historical: [stemaa], modern: [stema]}
"""
WORDING = """\
file: fx-spellings.html
title: Old spellings
summary_heading: Registers
drop_titles: ["Hon."]
summary_note: A note
column_register: Recorder
column_language: Recorded
column_rules: Rules
column_words: Words
column_written: Written
column_modern: Modern
column_context: Where
column_confidence: Confidence
column_example: Example
"""


@pytest.fixture
def spelled(tmp_path, kit_schemas):
    s = tmp_path / "fx-open"
    write(s, "paradigm/historical_spelling_fxreg1900.yaml", SPELLING)
    write(s, "paradigm/historical_spelling_fxlist.yaml", WORDS_ONLY)
    write(s, "paradigm/historical_spelling_fxempty.yaml", "source: {author: Nobody}\n")
    write(s, "render/pages/spellings.yaml", WORDING)
    reg, audience = pipeline.single_store(s)
    pipeline.build(reg, audience, [model.STAGE])
    return s


def page(store: Path) -> str:
    site.render(store, [spellings.PAGE])
    return (store / "renderings/fx-spellings.html").read_text(encoding="utf-8")


def test_render_command(spelled):
    """@AC-render-8. The command prints a line per page written and refuses an unknown page."""
    r = cli("--store", str(spelled))
    assert r.returncode == 0, r.stderr
    assert "[WROTE] spellings: fx-spellings.html" in r.stdout
    (spelled / "render/pages/spellings.yaml").unlink()
    assert "[SKIPPED] spellings" in cli("--store", str(spelled)).stdout
    r = cli("--store", str(spelled), "--page", "fx-nopage")
    assert r.returncode == 1 and "no page 'fx-nopage'" in r.stderr


def test_render_leaves_the_database_unchanged(spelled):
    """@AC-render-9. The database's bytes are the same after a render."""
    before = db.live_path(spelled).read_bytes()
    page(spelled)
    assert db.live_path(spelled).read_bytes() == before


def test_register_section_lists_rules_in_order(spelled):
    """@AC-page_spellings-1. A register's section shows each rule's letters, context and confidence, in order."""
    text = page(spelled)
    sec = text.split('<section id="fxreg1900">')[1].split("</section>")[0]
    assert sec.index('<td class="hs">oo</td>') < sec.index('<td class="hs">ee</td>')
    assert '<td class="mute">any a and b</td><td>high</td>' in sec and "<td>i</td>" in sec


def test_alternatives_are_slash_separated(spelled):
    """@AC-page_spellings-2. Two modern readings are shown with a slash between them."""
    assert "<td>u / uu</td>" in page(spelled)


def test_first_example_is_shown(spelled):
    """@AC-page_spellings-3. The rule's row shows its first example only."""
    text = page(spelled)
    assert '<span class="hs">stemoo</span> → stemu' in text and "othoo" not in text


def test_summary_lists_registers_oldest_first(spelled):
    """@AC-page_spellings-4. The summary is in date order; a register with no rules has no section or link."""
    text = page(spelled)
    summary = text.split('<section id="registers">')[1].split("</section>")[0]
    assert summary.index("Fx Lister 1850") < summary.index("Fx Author 1900")
    assert "<td>Fx Lister 1850</td><td>Lect Two</td>" in summary
    assert '<td class="num"></td><td class="num">2</td>' in summary
    assert '<a href="#fxreg1900">Fx Author 1900</a></td><td>Lect One</td>' \
           '<td class="num">2</td><td class="num">1</td>' in summary
    assert 'id="fxlist"' not in text and '<p class="note">A note</p>' in summary


def test_register_label(spelled):
    """@AC-page_spellings-5. A register is named by author and year, or by the wording's label."""
    assert "<h2>Fx Author 1900</h2>" in page(spelled)
    with (spelled / "render/pages/spellings.yaml").open("a", encoding="utf-8") as f:
        f.write("labels: {fxreg1900: The Fx register}\n")
    assert "<h2>The Fx register</h2>" in page(spelled)


def test_empty_register_is_not_listed(spelled):
    """@AC-page_spellings-6. A register with no rules and no words isn't on the page."""
    assert "Nobody" not in page(spelled) and "fxempty" not in page(spelled)


def test_language_is_cut_to_its_first_clause(spelled):
    """@AC-page_spellings-7. The summary shows the language's first clause, or the wording's label."""
    assert "</a></td><td>Lect One</td>" in page(spelled)
    with (spelled / "render/pages/spellings.yaml").open("a", encoding="utf-8") as f:
        f.write("language_labels: {fxreg1900: Lect One and more}\n")
    assert "</a></td><td>Lect One and more</td>" in page(spelled)


def test_titles_are_dropped_and_the_name_year_wins(spelled):
    """@AC-page_spellings-8 @AC-page_spellings-9. A listed title is dropped; the year is the register name's."""
    text = page(spelled)
    assert "<h2>Fx Author 1900</h2>" in text and "Hon." not in text and "1890" not in text


def _many(names):
    def page(ctx):
        for n in names:
            ctx.add_file(n, f"<p>{n}</p>")
        ctx.own_folder("parts/")
        ctx.counts["fx-things"] += 3
        return ctx.shell("<p>main</p>")
    return Page("one", page)


def test_page_writes_further_files(store):
    """@AC-render-10. A page's further files land in folders of the site and are reported under it."""
    write(store, "render/pages/one.yaml", "file: one.html\ntitle: One\n")
    rep = site.render(store, [_many(["parts/a.html", "deep/er/b.html"])])
    assert rep.written == [("one", "one.html")]
    assert rep.more == {"one": ["deep/er/b.html", "parts/a.html"]}
    assert rep.counts == {"one": {"fx-things": 3}}
    assert (store / "renderings/parts/a.html").read_text(encoding="utf-8") == "<p>parts/a.html</p>"
    assert (store / "renderings/deep/er/b.html").is_file()


@pytest.mark.parametrize("names, bad", [
    (["../out.html"], "../out.html"), ([".hidden/a.html"], ".hidden/a.html"),
    (["/a.html"], "/a.html"), ([""], "''"), (["a//b.html"], "a//b.html"),
    (["c:/a.html"], "c:/a.html"), (["a" + chr(92) + "b.html"], "b.html"),
])
def test_further_file_must_be_inside_the_site(store, names, bad):
    """@AC-render-11. A path that leaves the site, or is hidden, stops the render."""
    write(store, "render/pages/one.yaml", "file: one.html\ntitle: One\n")
    with pytest.raises(site.RenderError, match="page one: .*isn't a path inside the site") as e:
        site.render(store, [_many(names)])
    assert bad in str(e.value)


@pytest.mark.parametrize("names", [["parts/a.html", "parts/a.html"], ["one.html"]])
def test_further_file_is_written_once(store, names):
    """@AC-render-11. One path written twice, or over the page's own file, stops the render."""
    write(store, "render/pages/one.yaml", "file: one.html\ntitle: One\n")
    with pytest.raises(site.RenderError, match="page one: .* is written twice"):
        site.render(store, [_many(names)])


def test_owned_folder_keeps_nothing_stale(store):
    """@AC-render-12. A file in an owned folder that this render didn't write is removed and reported."""
    write(store, "render/pages/one.yaml", "file: one.html\ntitle: One\n")
    site.render(store, [_many(["parts/a.html", "parts/sub/b.html", "other/c.html"])])
    rep = site.render(store, [_many(["parts/a.html"])])
    assert rep.removed == ["parts/sub/b.html"]
    assert (store / "renderings/parts/a.html").is_file() and (store / "renderings/other/c.html").is_file()
    assert site.render(store, [_many([])]).removed == ["parts/a.html"]


def test_register_marks_are_not_shown(spelled):
    """@AC-page_spellings-10. Angle brackets and backticks around letters are dropped."""
    text = page(spelled)
    assert '<td class="mute">any a and b</td>' in text and "`" not in text and "&lt;a&gt;" not in text


def _nothing(ctx):
    ctx.counts["fx-missing"] += 1
    return None


def test_page_with_nothing_to_show_is_not_written(store):
    """@AC-render-15. No file; the report names the page as not written and keeps its count."""
    write(store, "render/pages/one.yaml", "file: one.html\ntitle: One\n")
    rep = site.render(store, [Page("one", _nothing)])
    assert rep.written == [] and rep.unwritten == ["one"] and rep.skipped == []
    assert rep.counts == {"one": {"fx-missing": 1}}
    assert not (store / "renderings/one.html").exists()


def test_alternatives_from_plain_values():
    """@AC-page_spellings-2 @AC-page_spellings-3. A plain word or a number is one alternative; an example with no historical form shows nothing."""
    assert spellings._alts("stemoo") == "stemoo"
    assert spellings._alts(7) == "7"
    assert spellings._alts('["a", "", "b"]') == "a / b"
    assert spellings._example('{"examples": [{"modern": ["stemu"]}]}') == ""
    assert spellings._example('{"examples": ["stemoo"]}') == ""


def test_page_writes_a_binary_file(store):
    """@AC-render-16. Bytes are written as given, counted, held to the same paths, and swept from an owned folder."""
    write(store, "render/pages/one.yaml", "file: one.html\ntitle: One\n")
    data = bytes(range(256))

    def binary(names):
        def fn(ctx):
            ctx.own_folder("parts")
            for n in names:
                ctx.add_binary(n, data)
            return ctx.shell("<p>x</p>")
        return Page("one", fn)
    rep = site.render(store, [binary(["parts/fx.bin", "parts/old.bin"])])
    assert (store / "renderings/parts/fx.bin").read_bytes() == data
    assert rep.more == {"one": ["parts/fx.bin", "parts/old.bin"]}
    assert site.render(store, [binary(["parts/fx.bin"])]).removed == ["parts/old.bin"]
    for names in (["parts/fx.bin", "parts/fx.bin"], ["../fx.bin"], ["one.html"]):
        with pytest.raises(site.RenderError, match="written twice|isn't a path inside the site"):
            site.render(store, [binary(names)])


def test_page_with_nothing_to_show_leaves_nothing_behind(store):
    """@AC-render-17. A page that now shows nothing has its own file and its owned folder's files removed."""
    write(store, "render/pages/one.yaml", "file: one.html\ntitle: One\n")
    site.render(store, [_many(["parts/a.html", "other/c.html"])])

    def gone(ctx):
        ctx.own_folder("parts")
        return None
    rep = site.render(store, [Page("one", gone)])
    assert rep.removed == ["one.html", "parts/a.html"] and rep.unwritten == ["one"]
    assert (store / "renderings/other/c.html").is_file()
