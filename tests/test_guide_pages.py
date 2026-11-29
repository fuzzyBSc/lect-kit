"""Tests for the guide-page renderer, on an abstract fixture store (tier fx-open).

The orthography, block kinds (fx-key, fx-quote, ...), lects, wording and every form are
made up.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import db, guide_blocks, guide_pages, pipeline, site  # noqa: E402
from lectkit.stages import cells, corpus, model  # noqa: E402

pytestmark = pytest.mark.usefixtures("kit_schemas")

ORTH = "graphemes:\n" + "".join(f"  - {{grapheme: {g}}}\n" for g in "eoptksm") \
    + 'break_marker: "."\nsegment_markers: ["-", "."]\n'
SPEAKERS = ("speakers:\n  - {id: sp1, name: Speaker One, role: speaker, lect: fx-a}\n"
            "  - {id: sp2, name: Speaker Two, role: speaker}\n"
            "  - {id: iv1, name: Asker One, role: interviewer}\n")
CORPUS_MAP = r"""
lect_labels: {Label A: fx-a, Label B: fx-b}
layers:
  block: "**Reading**"
  block_fields: {gloss: gloss}
documents:
  - id: tr
    files: ["corpus/tr/*.md"]
    reader: transcript
    lect: fx-a
    anchor_parts: '(?P<source>\S+)\s+(?P<time>[\d.]+)$'
  - {id: rec, files: ["corpus/rec/*.md"], reader: record, anchor: "[{id:0>3}]"}
  - id: wr
    files: ["corpus/wr/*.md", "corpus/nw/*.md"]
    reader: units
    id_field: name
    lect: fx-b
    columns: {text: "old*", modern: ["new*"], translation: means}
"""
TABLE = """\
| Old way | New way | Means |
|---|---|---|
| Keppo tossem | kepo tosem | a thing |  ^ab12
| Mekko mekko mekko | meko | another |  ^cd34
"""
CORPUS = {
    "corpus/tr/one.md": "\n".join([
        "- `T1 12.75` **Speaker One:** kepo tosem",
        "- `T1 20.10` **Speaker One:** meko",
        "- `T1 20.60` **Speaker One:** motek", ""]),
    "corpus/rec/r1.md": "---\nid: 7\n---\n# Kepo tosem.\n",
    "corpus/rec/r2.md": "---\nid: 8\n---\n# Meko tosem.\n\n**Reading** (2030-01-02)\n"
                        "gloss: The project's gloss.\n",
    "corpus/wr/work.yaml": "id: fx-work\ntitle: A made-up work\ncite_as: Fx 1900\n",
    "corpus/wr/w.md": "---\nname: fx-doc\n---\n" + TABLE,
    "corpus/nw/work.yaml": "id: fx-plain\ntitle: A work nobody named\n",
    "corpus/nw/w.md": "---\nname: fx-bare\n---\n" + TABLE,
}
MODEL = {
    "paradigm/orthography.yaml": ORTH,
    "paradigm/lects.yaml": "lects:\n  - {id: fx-a, name: Lect A}\n  - {id: fx-b, name: Lect B}\n"
                           "  - {id: fx-n, name: Lect N}\n",
    "paradigm/lexicon-fx.yaml": """\
words:
  - {lexeme_id: stemA, headword: stemA-hw, gloss: glossA}
  - {lexeme_id: stemB, headword: stemB-hw, gloss: glossB}
  - lexeme_id: stemD
    headword: stemD-hw
    gloss: glossD
    derived_from: {lexeme: stemA, slot: slot-1, relation: extended, status: confirmed}
  - lexeme_id: stemE
    headword: stemE-hw
    derived_from: {lexeme: stemA, slot: slot-1, relation: extended, status: proposed}
  - lexeme_id: stemF
    headword: stemF-hw
    derived_from: {lexeme: stemB, slot: slot-1, relation: extended, status: confirmed}
  - {lexeme_id: twin1, headword: twin-hw}
  - {lexeme_id: twin2, headword: twin-hw}
""",
    "paradigm/lects/fx-n/lexicon.yaml":
        "lect: fx-n\nwords:\n  - {id: 'fx-n:stemC', headword: stemC-hw, gloss: glossC}\n"
        "  - {id: 'fx-n:stemY', headword: stemY-hw}\n",
    "paradigm/lects/fx-b/lexicon.yaml":
        "lect: fx-b\nwords:\n  - {id: 'fx-b:stemZ', headword: stemZ-hw}\n",
    "paradigm/links/lexical_fx_fx-n.yaml":
        "a_lect: fx\nb_lect: fx-n\nlinks:\n  - {a: stemA, b: 'fx-n:stemC', status: cognate}\n"
        "  - {a: stemA, b: 'fx-n:stemY', status: look-alike}\n",
    "paradigm/links/lexical_fx_fx-b.yaml":
        "a_lect: fx\nb_lect: fx-b\nlinks:\n  - {a: stemA, b: 'fx-b:stemZ', status: cognate}\n",
}
CHECKS = """
citing: {fx-key: {attests: true}, fx-quote: {}, fx-list: {}}
cite_by:
  - {source: reel, time: at}
  - {source: doc, locator: unit}
  - {anchor: ref}
lect_field: lect
lects: {A: fx-a, B: fx-b}
links:
  guides: "guides/entries/*.md"
  fields: [headword, variants]
  file_name: true
"""
CONF = r"""
blocks:
  fx-key: {as: sentence, fields: {form: shape, link: see}}
  fx-quote: {as: quote}
  fx-list: {as: wordlist}
  fx-note: {as: source-note, fields: {chapter_strip: part_}}
  fx-made: {as: constructed}
  fx-table: {as: table}
  fx-later: {as: placeholder}
  fx-derived: {as: derived, fields: {statuses: [confirmed]}}
citation:
  separator: " ~ "
  timed: "Reel {source} at {seconds}"
  unit: "{work}: {locator}"
  unnamed_work: a made-up source
  bare: {rules: [rec], show: "record {locator}", strip: "[]"}
  locators:
    - {match: '\d+', show: "no. {0}"}
    - {match: 'p\.? ?(\d+)', show: "page {1}"}
    - {show: "unit {0}"}
wording:
  not_held: Fx source not held.
  wordlist_heading: Fx word list
  alignments_heading: Fx agrees
  differences_heading: Fx differs
  constructed_mark: fx-built
  frame_label: "Fx after:"
  slot_labels: {slot-1: Slot one}
lect_label:
  order: [fx-a, fx-b]
  codes: {fx-a: A, fx-b: B}
  statuses: {confirmed: "{code}", not_confirmed: "{code} unrecorded"}
  rules:
    - {one: confirmed, rest: not_expected, label: "{code} alone"}
  join: "; "
  wrap: "<{label}>"
families:
  - name: fx-dict
    kind: dictionary
    guides: "guides/entries/*.md"
    anchor_prefix: fx-
    anchor_leading: {"-": sfx-}
    pos_split: ["; ", " - "]
    cognates: {require: link}
    fragments: fx-dict/parts
    index: fx-dict/index.json
    order:
      - {match: "[0-9]*", by: file, section: front}
      - {by: title, ignore_leading: "-", section: entry, ties: {field: pos, first: [fx-pointer]}}
      - {match: "x-*", by: file, section: theme}
    fields: {title: [headword, title], gloss: means, lects: lect, pos_link: pos_see,
             variant_lect: lect}
  - {name: fx-prose, kind: prose, guides: "guides/notes/*.md", folder: fx-notes}
  - name: fx-course
    kind: chapters
    guides: "guides/course/*.md"
    editions:
      - {code: ea, suffix: _ea, folder: ea, lect: fx-a, contents: toc_ea}
      - {code: eb, suffix: _eb, lect: fx-b, contents: toc_eb}
"""
WORDING = {
    "render/pages/fx-dict.yaml": "file: fx-dict.html\ntitle: Fx dictionary\ncontents: Fx entries\n"
                                 "variants_label: Fx also\nalso_written: Fx also written\n"
                                 "lect_unrecorded: Fx lect not recorded\nalso_in: Fx also in\n",
    "render/pages/fx-prose.yaml": "file: fx-prose.html\ntitle: Fx notes\n",
    "render/pages/fx-course.yaml": "file: fx-course.html\ntitle: Fx course\nprevious: Fx back\n"
                                   "next: Fx on\ncontents: Fx list\n"
                                   "edition_labels: {ea: Edition A}\n",
}


def block(kind: str, *items: dict, **fields: object) -> str:
    return f"```{kind}\n{yaml.safe_dump(list(items) or fields, allow_unicode=True)}```\n"


def guide(*parts: str, **fm: object) -> str:
    return (f"---\n{yaml.safe_dump(fm)}---\n" if fm else "") + "\n".join(parts)


def make(tmp_path: Path, files: dict[str, str | None], conf: str | None = CONF,
         stages: list | None = None) -> Path:
    store = tmp_path / "fx-open"
    for rel, text in {**CORPUS, **MODEL, **WORDING, ".lectkit/corpus.yaml": CORPUS_MAP,
                      "corpus/speakers.yaml": SPEAKERS, ".lectkit/guides.yaml": CHECKS,
                      "render/guides.yaml": conf, **files}.items():
        if text is not None:
            p = store / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [corpus.STAGE, model.STAGE] + (stages or []))
    return store


def render(store: Path) -> site.RenderReport:
    return site.render(store, guide_pages.pages(store))


def out(store: Path, rel: str) -> str:
    return (store / "renderings" / rel).read_text(encoding="utf-8")


def entry(tmp_path: Path, *parts: str, **fm: object) -> tuple[str, site.RenderReport]:
    """The dictionary page of a store whose one entry is made of `parts`."""
    store = make(tmp_path, {"guides/entries/stema.md": guide("### stemA", *parts, **fm)})
    rep = render(store)
    return out(store, "fx-dict.html"), rep


KEY = dict(reel="T1", at="12s", text="kepo tosem", gloss="A made-up line.")


def test_family_needs_wording(tmp_path):
    """@AC-guide_pages-1. A family with no wording file is skipped; the others are written."""
    store = make(tmp_path, {"render/pages/fx-course.yaml": None,
                            "guides/entries/stema.md": "### stemA\n"})
    rep = render(store)
    assert [p for p, _ in rep.written] == ["fx-dict", "fx-prose"] and rep.skipped == ["fx-course"]


ENTRIES = {
    "guides/entries/0-front.md": "## Front\n",
    "guides/entries/-sfx.md": guide("### -sfx", headword="-sfx"),
    "guides/entries/stemb.md": guide("### stemB", headword="stemB"),
    "guides/entries/zed.md": guide("### A title", title="A title"),
    "guides/entries/x-theme.md": "### Theme\n",
    "guides/entries/plain.md": "no heading here\n",
}


def test_dictionary_order_and_anchors(tmp_path):
    """@AC-guide_pages-2. Sections follow the configured order; ids come from file names."""
    store = make(tmp_path, ENTRIES)
    render(store)
    text = out(store, "fx-dict.html")
    ids = [s.split('"')[0] for s in text.split('<section class="entry" id="')[1:]]
    assert ids == ["fx-0-front", "fx-zed", "fx-plain", "fx-sfx-sfx", "fx-stemb", "fx-x-theme"]
    assert '<li><a href="#fx-plain">plain</a></li>' in text and "<summary>Fx entries</summary>" in text


def test_anchor_keeps_a_closing_marker_when_it_must():
    """@AC-guide_pages-2. Two file names that differ by a closing marker get two anchors; two that can't differ stop the render."""
    fam = {"name": "f", "anchor_prefix": "p-"}
    assert guide_pages.anchors(fam, ["stem-", "stem", "a b"]) == {
        "stem": "p-stem", "stem-": "p-stem-", "a b": "p-a-b"}
    with pytest.raises(site.RenderError, match="STEM and stem would share one anchor"):
        guide_pages.anchors(fam, ["stem", "STEM"])


def test_dictionary_without_order_or_rest_group(tmp_path):
    """@AC-guide_pages-2. With no order, guides go by file name; one no group takes is left out and counted."""
    conf = yaml.safe_load(CONF)
    conf["families"][0].pop("order")
    store = make(tmp_path, ENTRIES, yaml.safe_dump(conf))
    render(store)
    text = out(store, "fx-dict.html")
    assert text.index('id="fx-0-front"') < text.index('id="fx-plain"') < text.index('id="fx-zed"')
    conf["families"][0]["order"] = [{"match": "x-*"}, "not-a-group"]
    (store / "render/guides.yaml").write_text(yaml.safe_dump(conf), encoding="utf-8")
    rep = render(store)
    assert out(store, "fx-dict.html").count("<section") == 1
    assert rep.counts["fx-dict"]["guides in no order group"] == 5


def test_fragments_follow_the_guides(tmp_path):
    """@AC-guide_pages-3. One fragment per entry; a deleted guide's fragment is removed."""
    store = make(tmp_path, ENTRIES)
    render(store)
    parts = store / "renderings/fx-dict/parts"
    assert len(list(parts.iterdir())) == 6
    assert out(store, "fx-dict/parts/fx-stemb.html").startswith('<section class="entry" id="fx-stemb">')
    (store / "guides/entries/stemb.md").unlink()
    rep = render(store)
    assert rep.removed == ["fx-dict/parts/fx-stemb.html"] and len(list(parts.iterdir())) == 5


META = dict(headword="stemA", pos="fx-noun - of a [[other|kind]]; 3 times", pos_see="other", means="glossA <b>",
            lect={"fx-a": "confirmed", "fx-b": "not_confirmed"}, usage="Use `it` so.",
            variants=["stemA-v", {"form": "stemA-w", "lect": "B", "note": "a *note*"},
                      {"form": "stemA-x", "lect": "C"}, {"note": "no form"}],
            staged_extra="fx-staged-frontmatter")


def test_index_json(tmp_path):
    """@AC-guide_pages-4. The index has a row per guide, with what its frontmatter gives."""
    store = make(tmp_path, {"guides/entries/stema.md": guide("### stemA", **META),
                            "guides/entries/x-theme.md": "### Theme\n"})
    render(store)
    assert json.loads(out(store, "fx-dict/index.json")) == [
        {"id": "fx-stema", "title": "stemA", "section": "entry", "pos": "fx-noun - of a [[other|kind]]; 3 times",
         "gloss": "glossA <b>", "lects": "<A; B unrecorded>",
         "variants": ["stemA-v", "stemA-w", "stemA-x"]},
        {"id": "fx-x-theme", "title": "Theme", "section": "theme"}]


def test_meta_line(tmp_path):
    """@AC-guide_pages-5. The heading is followed by the line built from frontmatter, and nothing unmapped."""
    store = make(tmp_path, {"guides/entries/stema.md": guide("### stemA", "", "Body.", **META),
                            "guides/entries/other.md": guide("### other", headword="other", pos="fx-verb",
                                                             variants=["other"])})
    render(store)
    text = out(store, "fx-dict/parts/fx-stema.html")
    assert text.index('<h3 id="fx-stema-stema">stemA</h3>') < text.index('<div class="meta">') < text.index("<p>Body.</p>")
    assert ('<div class="meta"><strong class="pos"><a href="#fx-other">fx-noun</a></strong> · '
            '<span class="pos-more">of a <a href="#fx-other">kind</a></span> · <span class="pos-more">3 times</span> · '
            '<em class="gloss">“glossA &lt;b&gt;”</em> · <span class="lects">&lt;A; B unrecorded&gt;'
            '</span></div>') in text
    assert ('<div class="lect-forms"><span class="lect-name">Lect B</span><code>stemA-w</code> '
            '<span class="note">a <em>note</em></span></div>') in text
    assert '<span class="lect-name">C</span><code>stemA-x</code></div>' in text
    assert '<span class="lect-name">Fx also</span><code>stemA-v</code></p>' in text
    assert '<p class="usage">Use <code>it</code> so.</p>' in text
    assert "fx-staged-frontmatter" not in text and "no form" not in text
    other = out(store, "fx-dict/parts/fx-other.html")
    assert '<div class="meta"><strong class="pos">fx-verb</strong></div>' in other
    assert "Fx also" not in other and "usage" not in other      # a variant that is the headword isn't listed


def test_meta_without_a_heading(tmp_path):
    """@AC-guide_pages-5. An entry with no heading still gets its line, at the top."""
    store = make(tmp_path, {"guides/entries/stema.md": guide("Body.", pos="fx-noun")})
    render(store)
    assert out(store, "fx-dict/parts/fx-stema.html").startswith(
        '<section class="entry" id="fx-stema">\n<div class="meta">')


RULE = yaml.safe_load(CONF)["lect_label"]


@pytest.mark.parametrize("statuses, label", [
    ({"fx-a": "confirmed", "fx-b": "Not_Confirmed"}, "<A; B unrecorded>"),
    ({"fx-b": "confirmed"}, "<B>"),
    ({"fx-b": "confirmed", "fx-a": "not_expected"}, "<B alone>"),
    ({"fx-a": "fx-unknown", "fx-b": "confirmed"}, "<B>"),
    ({"fx-a": "fx-unknown"}, ""), ({}, ""), ("not a mapping", ""),
])
def test_lect_label(statuses, label):
    """@AC-guide_pages-6. Statuses give wordings in order; one alone gives the standing-alone wording."""
    assert guide_blocks.lect_label(RULE, statuses) == label


def test_lect_label_defaults():
    """@AC-guide_pages-6. With no join, wrap or codes the label is the lect ids, comma-separated; one lect never stands alone."""
    rule = {"order": ["fx-a", "fx-b"], "statuses": {"confirmed": "{code}"}}
    assert guide_blocks.lect_label(rule, {"fx-a": "confirmed", "fx-b": "confirmed"}) == "fx-a, fx-b"
    one = {"order": ["fx-a"], "statuses": {"confirmed": "{code}"},
           "rules": [{"one": "confirmed", "rest": "x", "label": "{code} alone"}]}
    assert guide_blocks.lect_label(one, {"fx-a": "confirmed"}) == "fx-a"


def test_prose_family(tmp_path):
    """@AC-guide_pages-7. Each guide is a page in the folder; the index lists them by title."""
    store = make(tmp_path, {"guides/notes/b.md": "# Zed note\n\nText [[stemA]].\n",
                            "guides/notes/a.md": "No heading.\n",
                            "guides/entries/stema.md": guide("### stemA", headword="stemA")})
    rep = render(store)
    assert rep.more["fx-prose"] == ["fx-notes/a.html", "fx-notes/b.html"]
    index = out(store, "fx-prose.html")
    assert index.index('<a href="fx-notes/a.html">a</a>') < index.index('<a href="fx-notes/b.html">Zed note</a>')
    page = out(store, "fx-notes/b.html")
    assert "<title>Zed note</title>" in page and '<h1 id="zed-note">Zed note</h1>' in page
    assert '<nav class="links"><a href="../fx-prose.html">Fx notes</a></nav>' in page
    assert '<a href="../fx-dict.html#fx-stema">stemA</a>' in page


COURSE = {
    "guides/course/toc_ea.md": "# List A\n\n- [One](chap-1_ea.html)\n- [Two](chap-2_ea.html)\n"
                               "- [Three](chap-3_ea.html)\n- [Gone](gone_ea.html)\n",
    "guides/course/chap-1_ea.md": "# One\n\n[other](chap-1_eb.html#part) [list](toc_ea.html) "
                                  "[out](elsewhere.html)\n",
    "guides/course/chap-2_ea.md": "# Two\n",
    "guides/course/chap-3_ea.md": "No heading.\n",
    "guides/course/loose_ea.md": "# Loose\n",
    "guides/course/chap-1_eb.md": "# One B\n",
    "guides/course/toc_eb.md": "No heading.\n",
    "guides/course/plan.md": "# A plan\n",
}


def test_chaptered_family(tmp_path):
    """@AC-guide_pages-8. Chapters sit in their edition's folder with links before and after; a guide of no edition is counted."""
    store = make(tmp_path, COURSE)
    rep = render(store)
    assert rep.more["fx-course"] == [
        "ea/chap-1_ea.html", "ea/chap-2_ea.html", "ea/chap-3_ea.html", "ea/loose_ea.html",
        "eb/chap-1_eb.html", "toc_ea.html", "toc_eb.html"]
    assert rep.counts["fx-course"] == {"guides read": 7, "guides in no edition": 1}
    main = out(store, "fx-course.html")
    assert '<li><a href="toc_ea.html">Edition A</a></li>' in main
    assert '<li><a href="toc_eb.html">eb</a></li>' in main
    one, two, three = (out(store, f"ea/chap-{n}_ea.html") for n in (1, 2, 3))
    assert ('<nav class="chapter"><span></span><a class="up" href="../toc_ea.html">Fx list</a>'
            '<a class="next" href="chap-2_ea.html">Fx on</a></nav>') in one
    assert '<a class="prev" href="chap-1_ea.html">Fx back</a>' in two
    assert '<a class="next" href="chap-3_ea.html">Fx on</a>' in two
    assert '<a class="prev" href="chap-2_ea.html">Fx back</a><a class="up"' in three
    assert three.count("<span></span>") == 2 and "<title>chap-3_ea</title>" in three
    assert '<article data-lect="fx-a">' in one and "<title>One</title>" in one
    loose = out(store, "ea/loose_ea.html")
    assert loose.count("<span></span>") == 4 and 'class="up"' in loose
    assert "<title>toc_eb</title>" in out(store, "toc_eb.html")


def test_edition_without_contents(tmp_path):
    """@AC-guide_pages-8. An edition with no contents guide still gets its chapters, and no entry on the family's page."""
    store = make(tmp_path, {"guides/course/chap-1_eb.md": "# One B\n"})
    rep = render(store)
    assert rep.more["fx-course"] == ["eb/chap-1_eb.html"]
    assert "<li>" not in out(store, "fx-course.html")
    assert 'class="up"' not in out(store, "eb/chap-1_eb.html")


def test_links_between_guides_follow_the_pages(tmp_path):
    """@AC-guide_pages-9. A link to another guide's file points at where that page was written."""
    store = make(tmp_path, COURSE)
    render(store)
    toc, one = out(store, "toc_ea.html"), out(store, "ea/chap-1_ea.html")
    assert '<a href="ea/chap-1_ea.html">One</a>' in toc and '<a href="gone_ea.html">Gone</a>' in toc
    assert '<a href="../eb/chap-1_eb.html#part">other</a>' in one
    assert '<a href="../toc_ea.html">list</a>' in one and '<a href="elsewhere.html">out</a>' in one


def test_citing_block_shows_reading_and_citation(tmp_path):
    """@AC-guide_pages-10. The block's text, gloss and note, the unit's citation line, and no staged field."""
    text, rep = entry(tmp_path, block(
        "fx-quote", **KEY, note="A `note`.", lect="A", staged_text="fx-staged kepo",
        staged_gloss="fx-staged gloss"))
    assert ('<div class="cited">\n<p class="c-text"><code>kepo tosem</code></p>\n'
            '<p class="c-gloss"><em>A made-up line.</em></p>\n'
            '<p class="c-cite">Speaker One ~ Reel T1 at 12 <span class="c-lect">&lt;A&gt;</span></p>\n'
            '<p class="c-note"><small>A <code>note</code>.</small></p>\n</div>') in text
    assert "fx-staged" not in text and "staged_text" not in text
    assert rep.counts["fx-dict"] == {"guides read": 1, "blocks shown: fx-quote": 1}


def lines(text: str) -> list[str]:
    return [s.split("</p>")[0] for s in text.split('<p class="c-cite">')[1:]]


def test_citation_lines(tmp_path):
    """@AC-guide_pages-11. Timed, named work, unnamed work and bare places; the speaker from the speaker table."""
    text, rep = entry(tmp_path, block(
        "fx-quote", dict(reel="T1", at="12s"), dict(doc="fx-doc", unit="ab12"),
        dict(doc="fx-bare", unit="cd34", lect="B"), dict(ref="[007]", lect="fx-odd")))
    assert lines(text) == [
        'Speaker One ~ Reel T1 at 12 <span class="c-lect">&lt;A&gt;</span>',
        'Fx 1900: unit ab12 <span class="c-lect">&lt;B&gt;</span>',
        'a made-up source: unit cd34 <span class="c-lect">&lt;B&gt;</span>',
        'record 007 <span class="c-lect">&lt;fx-odd&gt;</span>']
    assert "fx-plain" not in text and rep.counts["fx-dict"]["works unnamed"] == 1


def test_locator_wording(tmp_path):
    """@AC-guide_pages-11. A locator is shown in the first wording that fits, or as written when none does."""
    store = make(tmp_path, {})
    con = db.connect_ro(store)
    conf = yaml.safe_load(CONF)
    try:
        b = guide_blocks.Blocks(con, conf, {})
        assert [b.locator(x) for x in ("12", "p. 3", "ab12")] == ["no. 12", "page 3", "unit ab12"]
        conf["citation"]["locators"] = [{"match": "x(y)?", "show": "<{0}{1}>"}]
        assert [b.locator(x) for x in ("x", "ab12")] == ["<x>", "ab12"]
    finally:
        con.close()


def test_unresolved_citing_blocks(tmp_path):
    """@AC-guide_pages-12. A block that doesn't resolve shows the note only, and is counted."""
    gone = dict(text="fx-kept-out", gloss="fx-kept-out")
    text, rep = entry(
        tmp_path, block("fx-quote", dict(reel="T9", at="1s", **gone), dict(ref="ab12", **gone)),
        block("fx-key", dict(slots=[{"text": "fx-kept-out"}])),
        block("fx-list", dict(reel="T1", at="99s", **gone)))
    assert text.count('<p class="c-unheld">Fx source not held.</p>') == 4 and "fx-kept-out" not in text
    assert rep.counts["fx-dict"] == {
        "guides read": 1, "blocks unresolved: fx-quote": 2, "blocks unresolved: fx-key": 1,
        "blocks unresolved: fx-list": 1}


def test_unit_supplies_what_the_block_lacks(tmp_path):
    """@AC-guide_pages-13. No gloss: the project's, else the recorder's. No text: the unit's. Another spelling of as many words is shown."""
    text, _ = entry(tmp_path, block(
        "fx-quote", dict(ref="[008]", text="meko tosem"), dict(doc="fx-doc", unit="ab12", text="kepo tosem"),
        dict(doc="fx-doc", unit="cd34", text="meko"), dict(ref="[007]")))
    assert "<em>The project's gloss.</em>" in text
    assert ('<p class="c-text"><code>kepo tosem</code> <span class="c-hist">Keppo tossem</span></p>\n'
            '<p class="c-gloss"><em>a thing</em></p>') in text
    assert '<p class="c-text"><code>meko</code></p>\n<p class="c-gloss"><em>another</em></p>' in text
    assert "Mekko" not in text
    assert '<div class="cited">\n<p class="c-text"><code>Kepo tosem.</code></p>\n<p class="c-cite">record 007</p>\n</div>' in text


def test_sentence_block(tmp_path):
    """@AC-guide_pages-14. Slots are columns headed by role and form note; gloss and citation span them."""
    store = make(tmp_path, {
        "guides/entries/stema.md": guide("### stemA", block("fx-key", dict(
            **KEY, note="Note.", slots=[
                dict(role="FX-DOER", shape="marked `so`", see="other", text="kepo"),
                dict(see="nowhere", text="to<sem"), dict(role="FX-REST"), dict(shape="as [[other]]"), "not a slot"])),
            block("fx-key", KEY)),
        "guides/entries/other.md": "### other\n"})
    rep = render(store)
    text = out(store, "fx-dict/parts/fx-stema.html")
    assert ('<thead><tr><th>FX-DOER<br><a href="#fx-other"><em>marked <code>so</code></em></a></th>'
            '<th><em>nowhere</em></th><th>FX-REST</th><th><em>as <a href="#fx-other">other</a></em></th></tr></thead>') in text
    assert '<tr class="c-text"><td>kepo</td><td>to&lt;sem</td><td></td><td></td></tr>' in text
    assert '<tr class="c-gloss"><td colspan="4"><em>A made-up line.</em></td></tr>' in text
    assert '<tr class="c-cite"><td colspan="4">Speaker One ~ Reel T1 at 12 <span class="c-lect">&lt;A&gt;</span></td></tr>' in text
    assert '<tr class="c-note"><td colspan="4"><small>Note.</small></td></tr>' in text
    assert '<div class="cited">\n<p class="c-text"><code>kepo tosem</code></p>' in text
    assert rep.counts["fx-dict"]["blocks shown: fx-key"] == 2
    assert rep.counts["fx-dict"]["links unresolved"] == 1


def test_wordlist_block(tmp_path):
    """@AC-guide_pages-15. One heading; each entry is a row with text, gloss and citation (the unit's text where it gives none)."""
    text, _ = entry(tmp_path, block("fx-list", dict(KEY, note="N."), dict(reel="T1", at="12s")))
    assert text.count('<p class="c-heading">Fx word list</p>') == 1
    assert ('<div class="c-row"><code>kepo tosem</code> <em>A made-up line.</em> '
            '<span class="c-cite">Speaker One ~ Reel T1 at 12 <span class="c-lect">&lt;A&gt;</span></span> <small>N.</small></div>\n'
            '<div class="c-row"><code>kepo tosem</code> <span class="c-cite">Speaker One ~ Reel T1 at 12 <span class="c-lect">&lt;A&gt;</span></span></div>') in text


def test_source_note(tmp_path):
    """@AC-guide_pages-16. A header by the work's public name, the points under their headings, never the content."""
    text, rep = entry(tmp_path, block(
        "fx-note", dict(source="fx-work", chapter="part_first_things", section="On `kepo` (1.2)",
                        content="fx-staged-content", alignments=[
                            dict(point="Both say so.", explanation="Because."), dict(point="Only a point."),
                            dict(explanation="Only why."), "not a point"],
                        differences=[dict(point="It differs.")]),
        dict(source="fx-nowhere", alignments=[])))
    assert ('<p class="s-head"><strong>Fx 1900</strong>, First things — On <code>kepo</code> (1.2)</p>\n'
            '<p class="s-label"><em>Fx agrees</em></p>\n<ul><li><strong>Both say so.</strong> — Because.</li>'
            '<li><strong>Only a point.</strong></li><li>Only why.</li></ul>\n'
            '<p class="s-label"><em>Fx differs</em></p>\n<ul><li><strong>It differs.</strong></li></ul>') in text
    assert '<p class="s-head"><strong>a made-up source</strong></p>\n</div>' in text
    assert "fx-staged-content" not in text and "fx-nowhere" not in text
    assert rep.counts["fx-dict"] == {"guides read": 1, "blocks shown: fx-note": 2, "works unnamed": 1}


def test_constructed_block(tmp_path):
    """@AC-guide_pages-17. Marked as constructed, with the recorded line it follows from the database and no staged analysis."""
    text, rep = entry(tmp_path, block(
        "fx-made", dict(text="kepo meko", gloss="A built line.", note="N.",
                        frame=dict(reel="T1", at="12s", staged="fx-staged-frame"),
                        built=[dict(word="kepo", verdict="fx-staged-verdict")]),
        dict(text="meko", frame=dict(reel="T9", at="1s")),
        dict(text="tosem", frame="none", frame_reason="fx-reason")))
    assert ('<div class="made">\n<p class="c-text"><code>kepo meko</code> <span class="c-mark">fx-built</span></p>\n'
            '<p class="c-gloss"><em>A built line.</em></p>\n'
            '<p class="c-frame">Fx after:</p>\n'
            '<div class="cited">\n<p class="c-text"><code>kepo tosem</code></p>\n'
            '<p class="c-cite">Speaker One ~ Reel T1 at 12 <span class="c-lect">&lt;A&gt;</span></p>\n</div>\n'
            '<p class="c-note"><small>N.</small></p>\n</div>') in text
    assert "fx-staged" not in text and "fx-reason" not in text and text.count("Fx after:") == 1
    assert rep.counts["fx-dict"] == {"guides read": 1, "blocks shown: fx-made": 3, "frames unresolved": 1}


def test_table_block(tmp_path):
    """@AC-guide_pages-18. Caption, a column per slot, a row per lexeme from the database, cells pending."""
    text, rep = entry(tmp_path, block(
        "fx-table", dict(caption="Fx *forms*", slots=["slot-1", "slot_two"], lexemes=["stemA", "stemQ"],
                         rows=[dict(cells={"slot-1": {"form": "fx-staged-form"}})]),
        dict(slots=["slot-1"])))
    assert ('<table class="forms"><caption>Fx <em>forms</em></caption>\n'
            '<thead><tr><th></th><th>Slot one</th><th>slot two</th></tr></thead>\n'
            '<tbody><tr><th><code>stemA-hw</code> <em>glossA</em></th><td class="pending"></td>'
            '<td class="pending"></td></tr><tr><th><code>stemQ</code></th>') in text
    assert "fx-staged-form" not in text and '<table class="forms">\n<thead>' in text
    assert rep.counts["fx-dict"] == {"guides read": 1, "blocks shown: fx-table": 2, "cells pending": 4}


def test_placeholder_block(tmp_path):
    """@AC-guide_pages-19. Nothing of the block is shown; its kind is counted."""
    text, rep = entry(tmp_path, "", "Before.", "", block("fx-later", cells=["fx-staged-cell"]), "After.")
    assert "fx-staged-cell" not in text and "<p>Before.</p>" in text and "<p>After.</p>" in text
    assert rep.counts["fx-dict"] == {"guides read": 1, "blocks placeholder: fx-later": 1}


def test_unmapped_or_broken_block_stops_the_render(tmp_path):
    """@AC-guide_pages-20. An unmapped kind or a broken block is an error with file and line; plain code stays code."""
    store = make(tmp_path, {"guides/entries/stema.md": "### stemA\n\n```fx-unknown\na: 1\n```\n"})
    with pytest.raises(site.RenderError, match=r"guides/entries/stema.md:3: a fx-unknown block"):
        render(store)
    (store / "guides/entries/stema.md").write_text("### stemA\n```fx-quote\na: [\n```\n", encoding="utf-8")
    with pytest.raises(site.RenderError, match=r"guides/entries/stema.md:2: the fx-quote block isn't valid"):
        render(store)
    (store / "guides/entries/stema.md").write_text("### stemA\n\n```\nkept: <as code>\n```\n", encoding="utf-8")
    render(store)
    assert "<pre><code>kept: &lt;as code&gt;\n</code></pre>" in out(store, "fx-dict.html")


def test_links(tmp_path):
    """@AC-guide_pages-21. Links resolve by headword, variant or file name; an unknown name is plain text and counted."""
    store = make(tmp_path, {
        "guides/entries/stema.md": guide(
            "### stemA", "", "See [[stemB]], [[stemB-v|the *variant*]], [[file-c]] and [[nowhere|no <such>]].",
            "", "| a | b |", "|---|---|", "| [[stemB|in a table]] | `[[stemB]]` |", "",
            block("fx-quote", **dict(KEY, gloss="As in [[stemB]] and [[gone]].")), headword="stemA"),
        "guides/entries/stemb.md": guide("### stemB", headword="stemB", variants=["stemB-v"]),
        "guides/entries/file-c.md": "### C\n"})
    rep = render(store)
    text = out(store, "fx-dict/parts/fx-stema.html")
    assert ('See <a href="#fx-stemb">stemB</a>, <a href="#fx-stemb">the <em>variant</em></a>, '
            '<a href="#fx-file-c">C</a> and no &lt;such&gt;.') in text      # unlabelled: the guide's title
    assert '<td><a href="#fx-stemb">in a table</a></td>' in text
    assert '<td><code><a href="#fx-stemb">stemB</a></code></td>' in text
    assert '<em>As in <a href="#fx-stemb">stemB</a> and gone.</em>' in text
    assert rep.counts["fx-dict"]["links unresolved"] == 2


def test_link_to_an_unpublished_dictionary(tmp_path):
    """@AC-guide_pages-21. When the dictionary isn't published, a link to it is plain text and counted."""
    store = make(tmp_path, {"render/pages/fx-dict.yaml": None, "guides/notes/a.md": "# A\n\n[[stemA]]\n",
                            "guides/entries/stema.md": guide("### stemA", headword="stemA")})
    rep = render(store)
    assert "<p>stemA</p>" in out(store, "fx-notes/a.html")
    assert rep.counts["fx-prose"]["links unresolved"] == 1


def test_markdown(tmp_path):
    """@AC-guide_pages-22. Tables, definition lists and emphasis become elements; block text is escaped."""
    text, _ = entry(tmp_path, "", "A line.\n| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n", "term\n:   meaning\n",
                    "Some *marked* text.", "", block("fx-quote", **dict(KEY, text="<kepo>", gloss="a **b** <i>")))
    assert "<p>A line.</p>\n<table>" in text and "<td>4</td>" in text
    assert "<dt>term</dt>\n<dd>meaning</dd>" in text and "<em>marked</em>" in text
    assert "<code>&lt;kepo&gt;</code>" in text and "<em>a <strong>b</strong> &lt;i&gt;</em>" in text


@pytest.mark.parametrize("conf, needle", [
    ("- a\n", "expected a mapping"),
    ("a: [\n", "not valid YAML"),
    ("fx-extra: 1\n", r"names something the renderer doesn't know \(fx-extra\)"),
    ("blocks: {fx-a: {as: fx-nothing}}\n", "blocks: fx-a names no block renderer"),
    ("blocks: {fx-a: quote}\n", "blocks: fx-a names no block renderer"),
    ("families: [not-a-family]\n", "a family needs a name"),
    ("families:\n  - {name: f, kind: prose, guides: g}\n  - {name: f, kind: prose, guides: g}\n",
     "two families are named f"),
    ("families: [{name: f, kind: fx-kind, guides: g}]\n", "family f: its kind is one of"),
    ("families: [{name: f, kind: prose}]\n", "family f: it needs a guides pattern"),
])
def test_unusable_configuration(tmp_path, conf, needle):
    """@AC-guide_pages-23. A configuration the renderer can't use is an error naming the file."""
    (tmp_path / "render").mkdir()
    (tmp_path / "render/guides.yaml").write_text(conf, encoding="utf-8")
    with pytest.raises(site.RenderError, match="render/guides.yaml: " + needle):
        guide_pages.pages(tmp_path)


def test_no_configuration_no_pages(tmp_path):
    """@AC-guide_pages-23. A store with no render/guides.yaml has no guide pages."""
    assert guide_pages.pages(tmp_path) == []


@pytest.mark.parametrize("drop, needle", [
    (("wording", "not_held"), "wording needs 'not_held'"),
    (("citation", "timed"), "citation needs 'timed'"),
    (("citation", "bare", "show"), "citation: bare needs 'show'"),
    (("wording",), "wording needs 'not_held'"),
])
def test_missing_block_wording_stops_the_render(tmp_path, drop, needle):
    """@AC-guide_pages-23. Wording a block needs and the file lacks stops the render, naming the key."""
    conf = yaml.safe_load(CONF)
    at = conf
    for k in drop[:-1]:
        at = at[k]
    del at[drop[-1]]
    store = make(tmp_path, {"guides/entries/stema.md": guide("### stemA", block(
        "fx-quote", dict(reel="T1", at="12s"), dict(ref="[007]"), dict(reel="T9", at="1s")))},
        yaml.safe_dump(conf))
    with pytest.raises(site.RenderError, match="render/guides.yaml: " + needle):
        render(store)


def test_unusable_check_configuration(tmp_path):
    """@AC-guide_pages-23. A guide-check configuration that can't be read stops the render."""
    store = make(tmp_path, {"guides/entries/stema.md": "### stemA\n"})
    (store / ".lectkit/guides.yaml").write_text("fx-extra: 1\n", encoding="utf-8")
    with pytest.raises(site.RenderError, match=r"\.lectkit/guides.yaml"):
        render(store)


def test_counts(tmp_path):
    """@AC-guide_pages-24. The page counts guides read, blocks by kind and outcome, and unresolved links."""
    _, rep = entry(tmp_path, "", "[[nowhere]]", "", block("fx-quote", KEY, dict(reel="T9", at="1s")),
                   block("fx-later", a=1), block("fx-later", a=2))
    assert rep.counts["fx-dict"] == {
        "guides read": 1, "links unresolved": 1, "blocks shown: fx-quote": 1,
        "blocks unresolved: fx-quote": 1, "blocks placeholder: fx-later": 2}
    assert rep.more["fx-dict"] == ["fx-dict/index.json", "fx-dict/parts/fx-stema.html"]


def test_second_render_reads_the_guides_again(tmp_path):
    """@AC-guide_pages-24. The same pages rendered twice read the guides as they then are."""
    store = make(tmp_path, {"guides/entries/stema.md": "### stemA\n"})
    pages = guide_pages.pages(store)
    site.render(store, pages)
    (store / "guides/entries/stema.md").write_text("### stemA\n\nChanged.\n", encoding="utf-8")
    site.render(store, pages)
    assert "<p>Changed.</p>" in out(store, "fx-dict.html")


def cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "render.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


def test_render_command_prints_counts(tmp_path):
    """@AC-render-13. The command prints each page's file, its further files and what it counted."""
    store = make(tmp_path, {"guides/entries/stema.md": "### stemA\n", "guides/entries/b.md": "### B\n"})
    r = cli("--store", str(store))
    assert r.returncode == 0, r.stderr
    assert "[WROTE] fx-dict: fx-dict.html\n[WROTE] fx-dict: 3 further files\n" \
           "[COUNT] fx-dict: guides read: 2\n" in r.stdout
    assert "[WROTE] fx-prose: fx-prose.html\n[WROTE] fx-course" in r.stdout
    (store / "guides/entries/b.md").unlink()
    assert "[REMOVED] fx-dict/parts/fx-b.html" in cli("--store", str(store)).stdout


def test_render_command_takes_families(tmp_path):
    """@AC-render-14. A family renders as a page, alone with --page; an unusable configuration exits 1."""
    store = make(tmp_path, {"guides/entries/stema.md": "### stemA\n"})
    r = cli("--store", str(store), "--page", "fx-prose")
    assert r.returncode == 0 and "[WROTE] fx-prose" in r.stdout and "fx-dict" not in r.stdout
    (store / "render/guides.yaml").write_text("fx-extra: 1\n", encoding="utf-8")
    r = cli("--store", str(store))
    assert r.returncode == 1 and "[ERROR] render/guides.yaml:" in r.stderr


# ── pass 2: what the model tables supply under a heading, and the tidying of a page ──

SPELL_CONF = """
registers:
  fxreg: {label: Fx 1900, year: 1900, lects: [fx-a]}
  fxtwo: {label: Fx Two 1910, year: 1910, lects: [fx-a, fx-b]}
  fxreq: {label: Fx Req 1920, year: 1920, lects: [fx-a, fx-b], row_lect_required: true}
  fxbad: not-a-mapping
sources:
  - {prefix: fxold1850, label: Fx Old 1850, year: 1850}
  - not-a-mapping
row_lect_field: lect
skip_containing: ["(done)"]
exclusions:
  - {entry: stema.md, spelling: Excl, reason: it is another word}
  - {entry: stema.md, modern: stemQ, spelling: [Never], reason: nothing matches this}
"""
SPELL_FILES = {
    "paradigm/historical_spelling_fxreg.yaml": """\
source: {author: Fx Author, date: '1900', language: Lect A}
word_list:
  - {historical: [Stemmah], modern: [stemA], source: fxreg1900 leaf 1}
  - {historical: [Stemmav], modern: [stemav], lect: [B, fx-unknown]}
  - {historical: [Olda], modern: [stemA], source: fxold1850 leaf 2}
  - {historical: [Oldb], modern: [stemA], source: fxold1850b leaf 3}
  - {historical: ["Skip (done)"], modern: [stemA]}
  - {historical: [Excl], modern: [stemA]}
  - {historical: [Lem, Lemm], modern: [other], lemma: stemA}
  - {historical: [Stemmah], modern: [stemA]}
""",
    "paradigm/historical_spelling_fxtwo.yaml":
        "source: {author: Fx Two}\nword_list:\n  - {historical: [Twoa], modern: [stemA]}\n",
    "paradigm/historical_spelling_fxreq.yaml":
        "source: {author: Fx Req}\nword_list:\n  - {historical: [Reqa], modern: [stemA]}\n"
        "  - {historical: [Reqb], modern: [stemA], lect: A}\n",
    "paradigm/historical_spelling_fxunreg.yaml":
        "source: {author: Fx Un}\nword_list:\n  - {historical: [Unreg], modern: [stemA]}\n",
    "render/entry_spellings.yaml": SPELL_CONF,
}
SPELL_ENTRIES = {
    "guides/entries/stema.md": guide("### stemA", headword="stemA", variants=["stemA-v"],
                                     historical_spellings=[{"spelling": "fx-staged-spelling"}]),
    "guides/entries/again.md": guide("### stemA again", headword="stemA"),
    "guides/entries/zother.md": guide("### other", headword="other"),
}


def also(text: str) -> str:
    return text.split('<div class="also-written">')[1].split("</div>")[0]


def test_earlier_spellings(tmp_path):
    """@AC-guide_pages-26. Registered rows that spell an entry's forms are listed, oldest first, by lect."""
    store = make(tmp_path, {**SPELL_FILES, **SPELL_ENTRIES})
    rep = render(store)
    got = also(out(store, "fx-dict/parts/fx-stema.html"))

    def item(spelling, label):
        return f'<span class="aw-item"><em>{spelling}</em> <span class="aw-src">{label}</span></span>'
    assert got == (
        '<span class="aw-label">Fx also written</span>'
        '<span class="aw-group"><span class="lect-name">Lect A</span>'
        + item("Olda", "Fx Old 1850") + item("Lem / Lemm", "Fx 1900") + item("Oldb", "Fx 1900")
        + item("Stemmah", "Fx 1900") + item("Reqb", "Fx Req 1920") + "</span>"
        '<span class="aw-group"><span class="lect-name">Lect B</span>' + item("Stemmav", "Fx 1900") + "</span>"
        '<span class="aw-group"><span class="lect-name">Fx lect not recorded</span>'
        + item("Twoa", "Fx Two 1910") + "</span>")
    page = out(store, "fx-dict.html")
    assert "fx-staged-spelling" not in page and "Unreg" not in page and "Skip" not in page and "Reqa" not in page
    assert also(out(store, "fx-dict/parts/fx-zother.html")).count("aw-item") == 1
    assert rep.counts["fx-dict"]["earlier spellings shown"] == 7 + 7 + 1


def test_spelling_exclusions(tmp_path):
    """@AC-guide_pages-27. An excluded row is kept off its entry only; fired and idle exclusions are counted."""
    store = make(tmp_path, {**SPELL_FILES, **SPELL_ENTRIES})
    rep = render(store)
    assert "Excl" not in out(store, "fx-dict/parts/fx-stema.html")
    assert "<em>Excl</em>" in out(store, "fx-dict/parts/fx-again.html")
    assert rep.counts["fx-dict"]["spelling exclusions that fired"] == 1
    assert rep.counts["fx-dict"]["spelling exclusions that matched nothing"] == 1


def test_spellings_with_no_lects_are_one_run(tmp_path):
    """@AC-guide_pages-26. Where no row has a lect the spellings are one run with no lect names."""
    store = make(tmp_path, {**SPELL_FILES, **SPELL_ENTRIES,
                            "render/entry_spellings.yaml": "registers:\n  fxtwo: {label: Fx Two}\n"})
    render(store)
    assert also(out(store, "fx-dict/parts/fx-stema.html")) == (
        '<span class="aw-label">Fx also written</span><span class="aw-item"><em>Twoa</em> '
        '<span class="aw-src">Fx Two</span></span>')


@pytest.mark.parametrize("conf, needle", [
    ("a: [\n", "render/entry_spellings.yaml is not valid YAML"),
    ("- a\n", "render/entry_spellings.yaml must be a mapping"),
    ("exclusions:\n  - {entry: a.md, modern: x}\n", "an exclusion needs an entry, a reason"),
    ("exclusions:\n  - {entry: a.md, reason: r}\n", "an exclusion needs an entry, a reason"),
    ("exclusions: [not-a-mapping]\n", "an exclusion needs an entry, a reason"),
])
def test_unusable_spellings_configuration(tmp_path, conf, needle):
    """@AC-guide_pages-27. An exclusion with no reason, or a file that can't be read, stops the render."""
    store = make(tmp_path, {"guides/entries/stema.md": "### stemA\n", "render/entry_spellings.yaml": conf})
    with pytest.raises(site.RenderError, match=needle):
        render(store)


LEXEME_ENTRIES = {
    "guides/entries/a.md": guide("### a", block("fx-derived", staged="fx-staged-row"), headword="nobody",
                                 lexeme="stemA"),
    "guides/entries/b.md": guide("### b", block("fx-derived", a=1), headword="stemB-hw", lexeme="fx-ghost"),
    "guides/entries/c.md": guide("### c", headword="twin-hw"),
    "guides/entries/d.md": guide("### d", headword="nobody", lexeme=["fx-ghost"]),
    "guides/entries/e.md": guide("### e", block("fx-derived", lexeme="stemA"), title="No headword"),
}


def test_entry_lexeme(tmp_path):
    """@AC-guide_pages-28. An entry's lexeme is the one it names, else its headword's one lexeme; the rest are counted."""
    store = make(tmp_path, LEXEME_ENTRIES)
    rep = render(store)
    assert rep.counts["fx-dict"]["entries with several lexemes"] == 1
    assert rep.counts["fx-dict"]["entries with no lexeme"] == 1
    assert "stemD-hw" in out(store, "fx-dict/parts/fx-a.html")
    assert "stemF-hw" in out(store, "fx-dict/parts/fx-b.html")


def test_derived_block(tmp_path):
    """@AC-guide_pages-30. The lexemes built on the block's lexeme, or the entry's, of a listed status."""
    store = make(tmp_path, LEXEME_ENTRIES)
    rep = render(store)
    listed = '<ul class="derived"><li><code>stemD-hw</code> <em>glossD</em></li></ul>'
    assert listed in out(store, "fx-dict/parts/fx-a.html") and listed in out(store, "fx-dict/parts/fx-e.html")
    assert '<ul class="derived"><li><code>stemF-hw</code></li></ul>' in out(store, "fx-dict/parts/fx-b.html")
    page = out(store, "fx-dict.html")
    assert "fx-staged-row" not in page and "stemE-hw" not in page
    assert rep.counts["fx-dict"]["blocks shown: fx-derived"] == 3
    conf = yaml.safe_load(CONF)
    del conf["blocks"]["fx-derived"]["fields"]
    (store / "render/guides.yaml").write_text(yaml.safe_dump(conf), encoding="utf-8")
    render(store)
    assert "stemE-hw" in out(store, "fx-dict/parts/fx-a.html")


def test_cognates(tmp_path):
    """@AC-guide_pages-29. A linked word of a related lect shows on the link alone only where the store says so."""
    store = make(tmp_path, LEXEME_ENTRIES)
    rep = render(store)
    assert ('<div class="also-in"><span class="aw-label">Fx also in</span><span class="aw-group">'
            '<span class="lect-name">Lect N</span><span class="aw-item"><em>stemC-hw</em></span></span></div>'
            ) in out(store, "fx-dict/parts/fx-a.html")
    page = out(store, "fx-dict.html")
    assert page.count('<div class="also-in">') == 1 and "stemZ-hw" not in page and "stemY-hw" not in page
    assert rep.counts["fx-dict"]["cognates shown"] == 1
    conf = yaml.safe_load(CONF)
    conf["families"][0]["cognates"] = {}
    (store / "render/guides.yaml").write_text(yaml.safe_dump(conf), encoding="utf-8")
    rep = render(store)
    assert '<div class="also-in">' not in out(store, "fx-dict.html")
    assert rep.counts["fx-dict"]["cognates awaiting attestation"] == 1


def test_speaker_field_stands_where_the_unit_has_no_speaker(tmp_path):
    """@AC-guide_pages-25. The block's speaker field is shown only where the database gives the unit no speaker."""
    text, _ = entry(tmp_path, block(
        "fx-quote", dict(ref="[007]", speaker="nobody named (fx-wording)"),
        dict(reel="T1", at="12s", speaker="fx-overruled")),
        block("fx-list", dict(ref="[007]", speaker="fx-list-said")),
        block("fx-key", dict(ref="[007]", speaker="fx-key-said", slots=[dict(text="kepo")])),
        block("fx-made", dict(text="kepo", frame=dict(ref="[007]", speaker="fx-frame-said"))))
    assert lines(text)[:2] == ["nobody named (fx-wording) ~ record 007",
                               'Speaker One ~ Reel T1 at 12 <span class="c-lect">&lt;A&gt;</span>']
    assert "fx-overruled" not in text and "fx-list-said ~ record 007" in text
    assert "fx-key-said ~ record 007" in text and '<p class="c-cite">fx-frame-said ~ record 007</p>' in text


FORMS = pipeline.Stage("cells", cells.SCHEMA, lambda ctx: ctx.con.executemany(
        "INSERT INTO form (lexeme_id, slot, lect, surface, segmented, tier) VALUES (?, ?, ?, ?, ?, ?)",
        [("stemA", "slot-1", "fx-a", "stemas", "stema-s", ctx.sources[-1].tier),
         ("stemA", "slot_two", "fx-a", "stemat", None, ctx.sources[-1].tier),
         ("stemA", "slot-1", "fx-b", "stemab", "stema-b", ctx.sources[-1].tier)]))


def test_table_cells_come_from_the_built_forms(tmp_path):
    """@AC-guide_pages-18. With forms in the database, each cell is the block's lect's form, written with its segments."""
    store = make(tmp_path, {"guides/entries/stema.md": guide("### stemA", block(
        "fx-table", lect="A", slots=["slot-1", "slot_two", "slot-3"], lexemes=["stemA"],
        rows=[dict(cells={"slot-1": {"form": "fx-staged-form"}})]))}, stages=[FORMS])
    rep = render(store)
    text = out(store, "fx-dict.html")
    assert ('<td><code>stema-s</code></td><td><code>stemat</code></td><td class="none"></td></tr>') in text
    assert "fx-staged-form" not in text and "stema-b" not in text
    assert rep.counts["fx-dict"]["cells filled"] == 2 and rep.counts["fx-dict"]["cells with no form"] == 1


def test_heading_left_with_nothing_is_not_shown(tmp_path):
    """@AC-guide_pages-31. A bold line over nothing but a block that shows nothing is dropped; others stay."""
    text, rep = entry(
        tmp_path, "", "**FX-EMPTY-ONE**", "", block("fx-later", a=1), "**FX-KEPT**", "", "Some text.", "",
        "**FX-EMPTY-TWO**", "", block("fx-later", a=1), block("fx-derived", a=1), "---", "",
        "**FX-SHOWN**", "", block("fx-later", a=1), block("fx-quote", KEY), "**FX-EMPTY-LAST**", "",
        block("fx-later", a=2))
    assert "FX-EMPTY" not in text and "lectkit-empty" not in text
    assert "<p><strong>FX-KEPT</strong></p>" in text and "<p><strong>FX-SHOWN</strong></p>" in text
    assert rep.counts["fx-dict"]["headings with nothing under them, not shown"] == 3


def test_title_ties(tmp_path):
    """@AC-guide_pages-32. Of two entries with one title, the one the tie rule names comes first."""
    store = make(tmp_path, {
        "guides/entries/a-word.md": guide("### same", headword="same"),
        "guides/entries/b-pointer.md": guide("### same", headword="same", pos="FX-POINTER"),
        "guides/entries/c-word.md": guide("### same", headword="same", pos="fx-noun")})
    render(store)
    text = out(store, "fx-dict.html")
    assert text.index('id="fx-b-pointer"') < text.index('id="fx-a-word"') < text.index('id="fx-c-word"')


def test_arrows_and_spanning_rows(tmp_path):
    """@AC-guide_pages-33. "->" is an arrow; a row with only its first cell filled spans the table."""
    text, _ = entry(tmp_path, "", "From a -> b.", "", "| a | b | c |", "|---|---|---|",
                    "| *spans* | | |", "| 1 | 2 | 3 |", "| 4 | | 6 |")
    assert "From a &rarr; b." in text
    assert '<tr>\n<td colspan="3"><em>spans</em></td>\n</tr>' in text
    assert "<td>4</td>\n<td></td>\n<td>6</td>" in text


def test_heading_ids_are_prefixed(tmp_path):
    """@AC-guide_pages-34. A heading inside an entry has its entry's anchor before its own slug."""
    store = make(tmp_path, {"guides/entries/a.md": "### a\n\n#### Notes\n",
                            "guides/entries/b.md": "### b\n\n#### Notes\n"})
    render(store)
    text = out(store, "fx-dict.html")
    assert '<h4 id="fx-a-notes">Notes</h4>' in text and '<h4 id="fx-b-notes">Notes</h4>' in text


HIDE = {"hide": True, "default": "a hidden speaker", "switch": "Fx names", "reveal": "Fx show",
        "storage_key": "fx.names",
        "stand_ins": {"Speaker One": "an elder of <somewhere>", "Extra Person": "a helper"}}


def test_speakers_names_behind_a_reveal(tmp_path):
    """@AC-guide_pages-35. Each speaker's name is a control showing its stand-in; the page carries the switch."""
    conf = yaml.safe_load(CONF)
    conf["speakers"] = HIDE
    prose = ('Speaker One said so, Speaker Two too; Extra Person helped Asker One. '
             '<span title="Speaker One">x</span>')
    store = make(tmp_path, {
        "guides/entries/stema.md": guide("### stemA", "", prose, "", block("fx-quote", KEY),
                                         usage="As Speaker Two has it."),
        "guides/notes/n.md": "# N\n\nSpeaker Two.\n", **COURSE,
        "guides/course/chap-2_ea.md": "# Two\n\nSpeaker One.\n"}, yaml.safe_dump(conf))
    render(store)
    text = out(store, "fx-dict.html")

    def name(shown, stand_in):
        return ('<span class="speaker-name" tabindex="0" role="button" aria-label="Fx show">'
                f'<span class="sn-hidden">{stand_in}</span><span class="sn-shown">{shown}</span></span>')
    assert (f'<p>{name("Speaker One", "an elder of &lt;somewhere&gt;")} said so, '
            f'{name("Speaker Two", "a hidden speaker")} too; {name("Extra Person", "a helper")} helped '
            'Asker One. <span title="Speaker One">x</span></p>') in text
    assert f'<p class="c-cite">{name("Speaker One", "an elder of &lt;somewhere&gt;")} ~ Reel' in text
    assert f'<p class="usage">As {name("Speaker Two", "a hidden speaker")} has it.</p>' in text
    switch = '<button type="button" class="sn-toggle" aria-pressed="false" data-key="fx.names">Fx names</button>'
    for page in (text, out(store, "fx-notes/n.html"), out(store, "ea/chap-2_ea.html"), out(store, "toc_ea.html")):
        assert page.count(switch) == 1 and "sn-reveal" in page and ".speaker-name .sn-shown" in page
    assert name("Speaker Two", "a hidden speaker") in out(store, "fx-notes/n.html")
    assert "sn-toggle" not in out(store, "fx-dict/parts/fx-stema.html")


def test_speakers_names_plain_unless_asked(tmp_path):
    """@AC-guide_pages-35. Without the rule names show plainly; a rule with no default stops the render."""
    conf = yaml.safe_load(CONF)
    conf["speakers"] = {"hide": False, "default": "x"}
    store = make(tmp_path, {"guides/entries/stema.md": "### stemA\n\nSpeaker One said so.\n"},
                 yaml.safe_dump(conf))
    render(store)
    text = out(store, "fx-dict.html")
    assert "<p>Speaker One said so.</p>" in text and "sn-toggle" not in text and "<script" not in text
    conf["speakers"] = {"hide": True}
    (store / "render/guides.yaml").write_text(yaml.safe_dump(conf), encoding="utf-8")
    with pytest.raises(site.RenderError, match="speakers needs 'default'"):
        render(store)


def test_speakers_rule_with_nobody_to_hide(tmp_path):
    """@AC-guide_pages-35. With no speaker in the database and no further name, the text is left as it is."""
    conf = yaml.safe_load(CONF)
    conf["speakers"] = {"hide": True, "default": "x"}
    store = make(tmp_path, {"guides/entries/stema.md": "### stemA\n\nSpeaker One said so.\n",
                            "corpus/speakers.yaml": "speakers:\n  - {id: sp1, name: Speaker One, role: interviewer}\n"}, yaml.safe_dump(conf))
    render(store)
    assert "<p>Speaker One said so.</p>" in out(store, "fx-dict.html")


def test_part_of_speech_that_links_a_guide_itself(tmp_path):
    """@AC-guide_pages-5. A part of speech that links a guide in its own words keeps that link, and no other."""
    store = make(tmp_path, {
        "guides/entries/stema.md": guide("### stemA", pos="A form of [[other]]", pos_see="other"),
        "guides/entries/other.md": "### other\n"})
    render(store)
    assert ('<strong class="pos">A form of <a href="#fx-other">other</a></strong>'
            ) in out(store, "fx-dict/parts/fx-stema.html")


# ── pass 3: what the cells, the join and the constructions supply ──

def _unit(ctx, anchor: str) -> int:
    return ctx.con.execute("SELECT utterance_id FROM citation WHERE anchor = ?", (anchor,)).fetchone()[0]


def _fill_cells(ctx) -> None:
    t = ctx.sources[-1].tier
    forms = [  # id, lexeme, slot, lect, surface, segmented, key, reason
        (1, "stemA", "slot-1", "fx-a", "kepos", "kepo-s", "kepos", None),
        (2, "stemA", "slot-1", "fx-b", "kepos", "kepo-s", "kepos", None),
        (3, "stemA", "slot_two", "fx-a", "kepot", None, "kepot", None),
        (4, "stemA", "slot_two", "fx-b", "kepom", "kepo-m", "kepom", None),
        (5, "stemA", "slot-3", "fx-a", None, None, None, "fx-vetoed"),
        (6, "stemA", "slot-3", "fx-b", None, None, None, None),
        (7, "stemA", "slot-9", "fx-a", None, None, None, None),
        (8, "stemA", "slot-9", "fx-b", None, None, None, None),
        (9, "stemA", "slot-5", "fx-a", "kepok", "kepo-k", "kepok", None),
        (10, "stemA", "slot-5", "fx-b", "kepok", "kepo-k", "kepok", None),
        (11, "stemB", "slot-1", "fx-a", "tosems", "tosem-s", "tosems", None),
        (12, "stemB", "slot-1", "fx-b", "tosems", "tosem-s", "tosems", None),
        (13, "fx-n:stemC", "slot-1", "fx-n", "mokes", None, "mokes", None),
        (14, "stemB", "slot-3", "fx-a", None, None, None, "fx-no-rule-here"),
        (15, "stemA", "slot-6", "fx-a", "kepoo", None, "kepoo", None),
    ]
    ctx.con.executemany("INSERT INTO form VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 'fx-words', ?)",
                        [(*f, t) for f in forms])
    ctx.con.executemany("INSERT INTO form_step VALUES (?, 0, ?, ?, ?, ?, ?)", [
        (1, 0, "fx.rule-1", "s", "fx-env", t), (2, 0, "fx.rule-1", "s", "fx-env", t),
        (3, 0, "fx.rule-2", "t", None, t), (4, 0, "fx.rule-2", "m", None, t),
        (9, 0, "fx.rule-5", "k", None, t), (9, 1, "fx.rule-6", "", None, t),
        (10, 0, "fx.rule-5", "k", None, t), (10, 1, "fx.rule-6", "", None, t)])
    ctx.con.executemany("INSERT INTO form_alternant VALUES (?, ?, ?, ?, ?, ?)", [
        (9, 0, "kepoke", "kepo-ke", "kepoke", t), (9, 1, "kepokk", None, "kepokk", t),
        (10, 0, "kepoke", "kepo-ke", "kepoke", t), (11, 0, "tosemm", None, "tosemm", t)])
    ctx.con.executemany("INSERT INTO lexeme_paradigm VALUES (?, 'fx-words', ?, ?, ?, '[]', 1, ?)", [
        ("stemA", "kepo", "fx-c", "fx-s", t), ("stemB", "tosem", "fx-c", None, t)])


def _fill_join(ctx) -> None:
    t = ctx.sources[-1].tier
    rows = [  # form, status, why, unit, alternant, reason
        (1, "attested", None, _unit(ctx, "T1 12.75"), None, None),
        (2, "unexamined", None, None, None, None), (3, "unexamined", "contested", None, None, None),
        (4, "unexamined", None, None, None, None), (5, "impossible", None, None, None, "fx-ruled"),
        (6, "not_predicted", None, None, None, None), (7, "not_predicted", None, None, None, None),
        (8, "not_predicted", None, None, None, None),
        (9, "attested", None, _unit(ctx, "[007]"), 0, None),
        (10, "unattested", None, None, None, None), (11, "unexamined", None, None, None, None),
        (12, "unexamined", None, None, None, None), (13, "attested", None, None, None, None),
        (14, "not_predicted", None, None, None, None), (15, "attested", None, None, None, None)]
    ctx.con.executemany("INSERT INTO cell_attestation VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?)",
                        [(*r, t) for r in rows])


def _fill_derived(ctx) -> None:
    t = ctx.sources[-1].tier
    ctx.con.executemany(
        "INSERT INTO construction_frame_cell VALUES ('fx-con', 'stemA', ?, ?, ?, NULL, NULL, ?)",
        [("fx-ghost", "unexamined", 0, t), ("fx-b", "unattested", 2, t), ("fx-n", "unexamined", 1, t),
         ("fx-a", "unexamined", 3, t)])


def _stages(*names: str) -> list:
    from lectkit.stages import cells, derived, join
    made = {"cells": pipeline.Stage("cells", cells.SCHEMA, _fill_cells),
            "join": pipeline.Stage("join", join.SCHEMA, _fill_join),
            "derived": pipeline.Stage("derived", derived.SCHEMA, _fill_derived)}
    return [made[n] for n in names]


ALL = ("cells", "join", "derived")
SLOTS = {"paradigm/noun-slots.yaml": "noun_slots:\n  - {name: slot-1, group: fx-core}\n"
                                      "  - {name: slot_two, group: fx-more}\n  - {name: slot-3}\n"}
CONSTRUCTIONS = {"paradigm/constructions.yaml": """\
constructions:
  - id: fx-con
    name: Fx `frame`
    gloss_frame: "<fx_doer> does <thing> & more"
    licence: {lexeme: stemA}
    roles:
      - name: fx_doer
        marking: [{host: fx-host, slot: slot-1}, {slot_unmodelled: slot-8}, {host: fx-lost}, fx-text]
      - {name: thing}
  - {id: fx-bare, licence: {lexeme: [stemB, stemA]}}
  - {id: fx-open, licence: {cell: [slot-1]}}
  - {id: fx-free}
"""}
WORDS = {
    "paradigm": {
        "slot": "Fx slot", "form": "Fx form", "recorded": "Fx said", "shared": "Fx same-spelt",
        "built": "Fx made", "ruled_out": "Fx barred", "empty": "Fx none", "recorded_as": "Fx as",
        "also": "Fx also", "step": "{rule}:{shape}:{env}", "step_join": " + ",
        "shown": "{shown} of {cells} fx-rows", "class": {"fx-words": "Fx class {class}"},
        "form_of": "Fx {slot} of {base}", "slot_labels": {"slot-1": "Fx one"}},
    "cell_marks": {"recorded": {"label": "Fx key said"}, "built": {"mark": "*", "label": "Fx key made"},
                   "shared": {"mark": "~"}, "empty": "fx-not-a-mapping"},
    "frame": {"role": "Fx role", "marking": "Fx marking", "cell": "{lect} {status} ({units})",
              "statuses": {"unexamined": "fx-unsearched"}},
    "constructed": {
        "summaries": {"recorded": "Fx all said", "built": "Fx some made", "unplaced": "Fx some lost"},
        "placings": {"recorded": "fx-said", "built": "fx-made", "headword": "fx-listed",
                     "elsewhere": "fx-elsewhere", "licensed": "fx-allowed"},
        "how": "Fx how", "frame_unresolved": "Fx frame not held."},
}


def conf3(wording: dict | None = None, family: dict | None = None, **top: object) -> str:
    """CONF with this pass's block kinds and wording, and changes to its dictionary family."""
    conf = yaml.safe_load(CONF)
    conf["blocks"].update({"fx-paradigm": {"as": "paradigm"}, "fx-frame": {"as": "frame"}})
    conf["wording"].update(WORDS if wording is None else wording)
    conf["families"][0].update(family or {})
    conf.update(top)
    return yaml.safe_dump(conf, allow_unicode=True)


def cells_store(tmp_path: Path, files: dict, conf: str | None = None, stages: tuple = ALL) -> Path:
    return make(tmp_path, {**SLOTS, **CONSTRUCTIONS, **files}, conf3() if conf is None else conf,
                _stages(*stages))


PARADIGM_ENTRY = guide("### stemA", "", "**FX-PARADIGM**", "",
                       block("fx-paradigm", cells=[dict(form="fx-staged-cell")]), lexeme="stemA")


def rows_of(text: str) -> dict[str, str]:
    body = text.split('<div class="paradigm">')[1].split("<tbody>")[1].split("</tbody>")[0]
    return {r.split("</th>")[0]: r.split("</th>", 1)[1].removesuffix("</tr>")
            for r in body.split('<tr><th scope="row">')[1:]}


def test_paradigm_where_the_block_stands(tmp_path):
    """@AC-guide_pages-36. A row per slot in the model's order, a column per lect, the class and the count, nothing staged."""
    store = cells_store(tmp_path, {
        "guides/entries/stema.md": PARADIGM_ENTRY,
        "guides/entries/none.md": guide("### none", "", "**FX-LEFT**", "", block("fx-paradigm", a=1))})
    rep = render(store)
    text = out(store, "fx-dict/parts/fx-stema.html")
    assert ('<p><strong>FX-PARADIGM</strong></p>\n<div class="paradigm">\n'
            '<p class="p-head">Fx class fx-c(fx-s) · 5 of 6 fx-rows</p>\n'
            '<table class="forms"><thead><tr><th scope="col">Fx slot</th><th scope="col">Fx form</th>'
            '<th scope="col">A</th><th scope="col">B</th></tr></thead>') in text
    assert list(rows_of(text)) == ["Fx one", "slot two", "slot-3", "slot-5", "slot-6"]
    assert "fx-staged-cell" not in text
    assert "FX-LEFT" not in out(store, "fx-dict/parts/fx-none.html")
    counts = rep.counts["fx-dict"]
    assert (counts["blocks shown: fx-paradigm"], counts["blocks empty: fx-paradigm"],
            counts["entries given a paradigm"]) == (1, 1, 1)


def test_paradigm_cells_say_recorded_or_built(tmp_path):
    """@AC-guide_pages-37. Recorded with its citation, built with its steps, ruled out and empty with a reason, other shapes, merged cells, counts."""
    store = cells_store(tmp_path, {
        "guides/entries/stema.md": PARADIGM_ENTRY,
        "guides/entries/stemb.md": guide("### stemB", block("fx-paradigm", a=1), lexeme="stemB")})
    rep = render(store)
    rows = rows_of(out(store, "fx-dict/parts/fx-stema.html"))
    assert rows["Fx one"] == (
        '<td class="p-form"><code>kepo-s</code> <span class="p-steps">fx.rule-1:s:fx-env</span></td>'
        '<td class="is-recorded"><span class="p-mark">Fx said</span> '
        '<span class="c-cite">Speaker One ~ Reel T1 at 12</span></td>'
        '<td class="is-built"><span class="p-mark">Fx made</span></td>')
    assert rows["slot two"] == (
        '<td class="p-form"></td><td class="is-shared"><code>kepot</code> '
        '<span class="p-mark">Fx same-spelt</span> <span class="p-steps">fx.rule-2:t:</span></td>'
        '<td class="is-built"><code>kepo-m</code> <span class="p-mark">Fx made</span> '
        '<span class="p-steps">fx.rule-2:m:</span></td>')
    assert rows["slot-3"] == (
        '<td class="p-form"></td><td class="is-ruled-out"><span class="p-mark">Fx barred</span> '
        '<span class="p-why">fx-ruled</span></td>'
        '<td class="is-empty"><span class="p-mark">Fx none</span></td>')
    assert rows["slot-5"] == (
        '<td class="p-form"><code>kepo-k</code> <span class="p-alt">Fx also <code>kepo-ke</code>, '
        '<code>kepokk</code></span> <span class="p-steps">fx.rule-5:k: + fx.rule-6::</span></td>'
        '<td class="is-recorded"><span class="p-mark">Fx said</span> Fx as <code>kepo-ke</code> '
        '<span class="c-cite">record 007</span></td>'
        '<td class="is-built"><span class="p-mark">Fx made</span></td>')
    # a recorded cell whose unit the join doesn't name, in the one lect that has the cell
    assert rows["slot-6"] == ('<td class="p-form"><code>kepoo</code></td><td class="is-recorded">'
                              '<span class="p-mark">Fx said</span></td><td class="is-empty"></td>')
    other = rows_of(out(store, "fx-dict/parts/fx-stemb.html"))
    assert other["Fx one"] == (
        '<td class="p-form"><code>tosem-s</code> <span class="p-alt">Fx also <code>tosemm</code></span>'
        '</td><td class="is-built" colspan="2"><span class="p-mark">Fx made</span></td>')
    assert other["slot-3"] == ('<td class="p-form"></td><td class="is-empty"><span class="p-mark">Fx none'
                               '</span> <span class="p-why">fx-no-rule-here</span></td>'
                               '<td class="is-empty"></td>')
    counts = rep.counts["fx-dict"]
    assert {k[15:]: v for k, v in counts.items() if k.startswith("paradigm cells")} == {
        "recorded": 3, "built": 5, "shared": 1, "ruled out": 1, "empty": 2}


def test_paradigm_wording_is_the_stores(tmp_path):
    """@AC-guide_pages-37. With none of the optional wording a cell shows its state's name and no steps, shapes or counts; with no wording at all the render stops."""
    conf = conf3({"paradigm": {"slot": "S", "form": "F"}})
    store = cells_store(tmp_path, {"guides/entries/stema.md": PARADIGM_ENTRY}, conf)
    render(store)
    text = out(store, "fx-dict/parts/fx-stema.html")
    rows = rows_of(text)
    assert '<div class="paradigm">\n<table class="forms">' in text
    assert rows["slot-1"] == ('<td class="p-form"><code>kepo-s</code></td><td class="is-recorded">'
                              '<span class="p-mark">recorded</span> <span class="c-cite">Speaker One ~ '
                              'Reel T1 at 12</span></td><td class="is-built"><span class="p-mark">built</span></td>')
    assert rows["slot-3"].count('<span class="p-mark">ruled out</span>') == 1
    assert "kepo-ke" not in rows["slot-5"]
    (store / "render/guides.yaml").write_text(conf3({}), encoding="utf-8")
    with pytest.raises(site.RenderError, match="wording needs 'paradigm'"):
        render(store)


@pytest.mark.parametrize("show, rows, hidden", [
    ({"groups": ["fx-core"]}, ["Fx one"], 5),
    ({"recorded": True}, ["Fx one", "slot-5", "slot-6"], 3),
    ({"ruled_out": True}, ["slot-3"], 5),
    ({"differing": True}, ["slot two"], 5),
    ({"groups": ["fx-none"]}, None, 0),
    ("fx-not-a-rule", ["Fx one", "slot two", "slot-3", "slot-5", "slot-6"], 1),
])
def test_paradigm_rows_shown_by_the_stores_rule(tmp_path, show, rows, hidden):
    """@AC-guide_pages-38. A row shows for its group, a recording, a ruling out or differing forms; without a rule, for a form or a reason."""
    store = cells_store(tmp_path, {"guides/entries/stema.md": PARADIGM_ENTRY},
                        conf3(paradigm={"show": show}))
    rep = render(store)
    text = out(store, "fx-dict/parts/fx-stema.html")
    assert (list(rows_of(text)) if rows else None) == rows
    assert rep.counts["fx-dict"]["paradigm rows not shown"] == hidden


GIVEN = {"generated": [{"as": "paradigm", "kind": "fx-paradigm", "heading": "FX-FORMS",
                        "before": ["FX-NOTES", "FX-MORE"], "unless": {"sort": "fx-pointer"}},
                       {"as": "frame", "kind": "fx-frame", "before": ["FX-MORE"]}]}


def test_guide_with_no_block_is_given_a_paradigm(tmp_path):
    """@AC-guide_pages-39. Under the heading it has, a new one before a listed heading, or at the end; never twice, never to an exempt guide."""
    body = ["### w", "", "**FX-MORE**", "", "More.", "", "**FX-NOTES**", "", "Notes."]
    store = cells_store(tmp_path, {
        "guides/entries/before.md": guide(*body, lexeme="stemA"),
        "guides/entries/under.md": guide("### w", "", "**FX-FORMS**", "", "Said first.", lexeme="stemB"),
        "guides/entries/end.md": guide("### w", "", "Only this.", lexeme="stemB"),
        "guides/entries/has.md": guide("### w", block("fx-paradigm", a=1), "", "**FX-NOTES**", lexeme="stemB"),
        "guides/entries/exempt.md": guide(*body, lexeme="stemA", sort="FX-POINTER"),
        "guides/entries/nothing.md": guide(*body, lexeme="twin1"),
        "guides/entries/nolex.md": guide(*body)}, conf3(family=GIVEN))
    rep = render(store)
    text = out(store, "fx-dict/parts/fx-before.html")
    # the frame, with no heading of its own, then the paradigm under its new heading
    assert text.index('<div class="frame">') < text.index("<strong>FX-MORE</strong>") \
        < text.index("<p><strong>FX-FORMS</strong></p>\n<div class=\"paradigm\">") \
        < text.index("<strong>FX-NOTES</strong>")
    text = out(store, "fx-dict/parts/fx-under.html")
    assert text.count("FX-FORMS") == 1 and \
        text.index("FX-FORMS") < text.index('<div class="paradigm">') < text.index("Said first.")
    text = out(store, "fx-dict/parts/fx-end.html")
    assert text.index("Only this.") < text.index("<p><strong>FX-FORMS</strong></p>\n<div class=\"paradigm\">")
    text = out(store, "fx-dict/parts/fx-has.html")
    assert text.count('<div class="paradigm">') == 1 and "FX-FORMS" not in text
    for name in ("exempt", "nothing", "nolex"):
        text = out(store, f"fx-dict/parts/fx-{name}.html")
        assert "FX-FORMS" not in text and '<div class="paradigm">' not in text
    assert '<div class="frame">' in out(store, "fx-dict/parts/fx-exempt.html")
    counts = rep.counts["fx-dict"]
    assert counts["guides given a paradigm with no block for it"] == 3
    assert counts["guides given a frame with no block for it"] == 5
    conf = yaml.safe_load(conf3(family={"generated": [{"as": "fx-unknown"}]}))
    (store / "render/guides.yaml").write_text(yaml.safe_dump(conf), encoding="utf-8")
    with pytest.raises(site.RenderError, match="generated: each is one of paradigm, frame"):
        guide_pages.pages(store)


def test_derived_word_and_examples(tmp_path):
    """@AC-guide_pages-40. A derived word shows the base's one cell; an entry naming examples shows a row for each example and slot."""
    spec = {"slots": ["slot-1", "slot-3", "slot-7"],
            "exemplars": {"fx-first": "stemA", "fx-second": "stemB-hw", "fx-twins": "twin-hw",
                          "fx-nobody": "fx-ghost"}}
    conf = conf3(family={"fields": {"title": ["headword", "title"], "paradigm_examples": "fx_examples"}})
    store = cells_store(tmp_path, {
        "guides/entries/derived.md": guide("### d", block("fx-paradigm", a=1), lexeme="stemD"),
        "guides/entries/plain.md": guide("### e", block("fx-paradigm", a=1), lexeme="stemE"),
        "guides/entries/sfx.md": guide("### -s", block("fx-paradigm", a=1), fx_examples=spec),
        "guides/entries/bad.md": guide("### -t", block("fx-paradigm", a=1), fx_examples="fx-text"),
        "guides/entries/empty.md": guide("### -u", block("fx-paradigm", a=1),
                                         fx_examples={"slots": ["slot-7"], "exemplars": {"x": "stemA"}})},
        conf)
    rep = render(store)
    text = out(store, "fx-dict/parts/fx-derived.html")
    assert '<p class="p-of">Fx Fx one of stemA-hw</p>\n<div class="paradigm">' in text
    assert list(rows_of(text)) == ["Fx one"] and "1 of 1 fx-rows" in text
    rows = rows_of(out(store, "fx-dict/parts/fx-sfx.html"))
    assert list(rows) == [
        '<code>stemA-hw</code> <span class="p-of">Fx one · fx-first</span>',
        '<code>stemA-hw</code> <span class="p-of">slot-3 · fx-first</span>',
        '<code>stemB-hw</code> <span class="p-of">Fx one · fx-second</span>',
        '<code>stemB-hw</code> <span class="p-of">slot-3 · fx-second</span>']
    assert '<div class="paradigm">\n<table' in out(store, "fx-dict/parts/fx-sfx.html")
    for name in ("bad", "empty"):
        assert '<div class="paradigm">' not in out(store, f"fx-dict/parts/fx-{name}.html")
    counts = rep.counts["fx-dict"]
    assert counts["paradigm examples with no cell"] == 9 and counts["entries given a paradigm"] == 3
    words = dict(WORDS, paradigm={k: v for k, v in WORDS["paradigm"].items() if k != "form_of"})
    (store / "render/guides.yaml").write_text(conf3(words), encoding="utf-8")
    render(store)
    assert 'class="p-of"' not in out(store, "fx-dict/parts/fx-derived.html")


FRAME = ('<div class="frame">\n<p><strong>Fx <code>frame</code></strong> — <var>fx doer</var> does '
         '<var>thing</var> &amp; more</p>\n'
         '<table class="forms"><thead><tr><th scope="col">Fx role</th><th scope="col">Fx marking</th></tr>'
         '</thead><tbody><tr><td>fx_doer</td><td>fx-host: slot-1 | slot-8</td></tr>'
         '<tr><td>thing</td><td></td></tr></tbody></table>\n')


def test_construction_frames(tmp_path):
    """@AC-guide_pages-41. Name, gloss frame, roles with their marking and each lect's status; nothing staged; none where nothing is licensed."""
    files = {
        "guides/entries/stema.md": guide("### stemA", "", "**FX-FRAME**", "",
                                         block("fx-frame", dict(construction="fx-staged-frame")), lexeme="stemA"),
        "guides/entries/stemd.md": guide("### stemD", "", "**FX-FRAME**", "", block("fx-frame", a=1),
                                         lexeme="stemD")}
    store = cells_store(tmp_path, files)
    rep = render(store)
    text = out(store, "fx-dict/parts/fx-stema.html")
    assert FRAME + '<p class="c-frame">A fx-unsearched (3); B unattested (2); Lect N fx-unsearched (1); ' \
                   'fx-ghost fx-unsearched (0)</p>\n</div>\n<div class="frame">\n<p><strong>fx-bare</strong></p>\n</div>' in text
    assert "fx-staged-frame" not in text and "<strong>FX-FRAME</strong>" in text
    assert "FX-FRAME" not in out(store, "fx-dict/parts/fx-stemd.html")
    assert (rep.counts["fx-dict"]["frames shown"], rep.counts["fx-dict"]["blocks empty: fx-frame"]) == (2, 1)
    # with no derived stage, and no wording for the cell or the statuses
    words = dict(WORDS, frame={"role": "Fx role", "marking": "Fx marking"})
    bare = cells_store(tmp_path / "bare", files, conf3(words), stages=("cells",))
    render(bare)
    assert FRAME + "</div>" in out(bare, "fx-dict/parts/fx-stema.html")
    plain = cells_store(tmp_path / "plain", files, conf3(words))
    render(plain)
    assert '<p class="c-frame">A: unexamined; B: unattested;' in out(plain, "fx-dict/parts/fx-stema.html")


TABLE_ENTRY = guide("### stemA", block("fx-table", lect="A", slots=["slot-1", "slot_two", "slot-3", "slot-7"],
                                       lexemes=["stemA"]),
                    block("fx-table", lect="B", slots=["slot-3"], lexemes=["stemA"]))


def test_table_cells_are_marked(tmp_path):
    """@AC-guide_pages-42. Each cell has its state's class and mark, and the table a key of the marks used."""
    store = cells_store(tmp_path, {"guides/entries/stema.md": TABLE_ENTRY})
    rep = render(store)
    text = out(store, "fx-dict.html")
    assert ('<td class="is-recorded"><code>kepo-s</code></td>'
            '<td class="is-shared"><code>kepot</code><sup class="c-m">~</sup></td>'
            '<td class="is-ruled-out"></td><td class="none"></td></tr></tbody></table>'
            '<p class="c-legend"><span class="c-key">Fx key said</span></p>') in text
    assert '<td class="is-empty"></td></tr></tbody></table>\n' in text
    counts = rep.counts["fx-dict"]
    assert (counts["cells recorded"], counts["cells shared"], counts["cells ruled out"],
            counts["cells empty"], counts["cells filled"], counts["cells with no form"]) == (1, 1, 1, 1, 2, 3)
    (store / "guides/entries/stema.md").write_text(guide("### stemA", block(
        "fx-table", lect="B", slots=["slot-1"], lexemes=["stemA"])), encoding="utf-8")
    render(store)
    assert ('<td class="is-built"><code>kepo-s</code><sup class="c-m">*</sup></td></tr></tbody></table>'
            '<p class="c-legend"><span class="c-key"><sup>*</sup> Fx key made</span></p>') in out(store, "fx-dict.html")


def test_table_cells_unmarked_without_wording_or_join(tmp_path):
    """@AC-guide_pages-42. With no wording for marks, or no join, the forms stand unmarked."""
    words = {k: v for k, v in WORDS.items() if k != "cell_marks"}
    store = cells_store(tmp_path, {"guides/entries/stema.md": TABLE_ENTRY}, conf3(words))
    render(store)
    assert '<td><code>kepo-s</code></td><td><code>kepot</code></td><td class="none"></td>' in out(store, "fx-dict.html")
    bare = cells_store(tmp_path / "bare", {"guides/entries/stema.md": TABLE_ENTRY}, stages=("cells",))
    rep = render(bare)
    text = out(bare, "fx-dict.html")
    assert '<td><code>kepo-s</code></td>' in text and '<p class="c-legend">' not in text
    assert "cells recorded" not in rep.counts["fx-dict"]


def test_cognates_by_attestation(tmp_path):
    """@AC-guide_pages-43. A linked word shows once a cell of it in its own lect is attested; the rest are held back and counted."""
    links = {"paradigm/links/lexical_fx_fx-n.yaml":
             "a_lect: fx\nb_lect: fx-n\nlinks:\n  - {a: stemA, b: 'fx-n:stemC', status: cognate}\n"
             "  - {a: stemA, b: 'fx-n:stemY', status: cognate}\n"}
    store = cells_store(tmp_path, {**links, **LEXEME_ENTRIES},
                        conf3(family={"cognates": {"require": "attestation"}}))
    rep = render(store)
    text = out(store, "fx-dict/parts/fx-a.html")
    assert '<span class="lect-name">Lect N</span><span class="aw-item"><em>stemC-hw</em></span>' in text
    assert "stemY-hw" not in out(store, "fx-dict.html")
    counts = rep.counts["fx-dict"]
    assert (counts["cognates shown"], counts["cognates not attested in their own lect, held back"]) == (1, 1)


MADE = dict(lect="A", text="Kepo, kepos stemE-hw mokes (pepe) sosos!", gloss="A built line.",
            licence={"pepe": "a made-up name", "sosos": ""},
            built=[dict(word="kepo", verdict="fx-staged-verdict")], frame=dict(reel="T1", at="12s"))
MADE_FILES = {"paradigm/lexicon-fx2.yaml": "words:\n  - {lexeme_id: stemP, headword: tepe, variants: [tepo]}\n",
              "corpus/wr/x.md": "---\nname: fx-doc2\n---\n| Old way | New way | Means |\n|---|---|---|\n"
                                "| Sokko | soko | a thing |  ^ef56\n"}


def test_constructed_words_are_placed(tmp_path):
    """@AC-guide_pages-44. Each word's placing comes from the database; the mark is the weakest placing's summary."""
    store = cells_store(tmp_path, {**MADE_FILES, "guides/entries/stema.md": guide(
        "### stemA", block("fx-made", MADE), block("fx-made", dict(lect="A", text="kepo tosem", frame=dict(ref="[007]"))),
        block("fx-made", dict(lect="A", text="kepos tepo", frame=dict(ref="[007]"))),
        block("fx-made", dict(text="soko mokes", frame=dict(ref="[007]"))),
        block("fx-made", dict(lect="A", text="soko", frame=dict(ref="[007]"))),
        block("fx-made", dict(lect="A", frame=dict(ref="[007]"))))})
    rep = render(store)
    text = out(store, "fx-dict.html")
    assert ('<p class="c-text"><code>Kepo, kepos stemE-hw mokes (pepe) sosos!</code> '
            '<span class="c-mark">Fx some lost</span></p>') in text
    assert ('<details class="c-how"><summary>Fx how</summary><p>Kepo fx-said; kepos fx-made; '
            '<mark>stemE-hw</mark> unplaced; <mark>mokes</mark> fx-elsewhere; pepe fx-allowed; '
            '<mark>sosos</mark> unplaced</p></details>') in text
    assert '<code>kepo tosem</code> <span class="c-mark">Fx all said</span>' in text
    # no summary for a headword: the store's plain mark stands
    assert '<code>kepos tepo</code> <span class="c-mark">fx-built</span>' in text and "tepo fx-listed" in text
    # with no lect, any lect's record or cell places a word; in a lect, another's doesn't
    assert "<p>soko fx-said; mokes fx-made</p>" in text and "<p><mark>soko</mark> fx-elsewhere</p>" in text
    assert "fx-staged-verdict" not in text and text.count('<details class="c-how">') == 5
    counts = rep.counts["fx-dict"]
    assert (counts["constructed lines with every word placed"],
            counts["constructed lines with a word unplaced or outside its lect"],
            counts["constructed words unplaced or outside their lect"]) == (4, 2, 4)


def test_constructed_line_in_a_chapter_takes_its_editions_lect(tmp_path):
    """@AC-guide_pages-44. A chapter's block with no lect label is placed in its edition's lect, a table's cells too."""
    made = block("fx-made", dict(text="mokes", frame=dict(ref="[007]")))
    table = block("fx-table", slots=["slot-1"], lexemes=["stemA"])
    store = cells_store(tmp_path, {"guides/course/toc_ea.md": "# A\n\n[one](c1_ea.html)\n",
                                   "guides/course/c1_ea.md": "# C\n\n" + made + table,
                                   "guides/notes/n.md": "# N\n\n" + made})
    render(store)
    assert "<p><mark>mokes</mark> fx-elsewhere</p>" in out(store, "ea/c1_ea.html")
    assert '<td class="is-recorded"><code>kepo-s</code></td>' in out(store, "ea/c1_ea.html")
    assert "<p>mokes fx-made</p>" in out(store, "fx-notes/n.html")


def test_constructed_frames(tmp_path):
    """@AC-guide_pages-45. A frame that resolves is cited; one that doesn't, or is missing, shows the wording and is counted; one given up with a reason shows nothing."""
    text, rep = None, None
    store = cells_store(tmp_path, {"guides/entries/stema.md": guide(
        "### stemA", block("fx-made", dict(lect="A", text="kepo", frame=dict(reel="T1", at="12s"))),
        block("fx-made", dict(lect="A", text="kepo", frame=dict(reel="T9", at="1s")), dict(lect="A", text="kepo"),
              dict(lect="A", text="kepo", frame="fx-other"), dict(lect="A", text="kepo", frame="none")),
        block("fx-made", dict(lect="A", text="kepo", frame="None", frame_reason="fx-reason")))})
    rep = render(store)
    text = out(store, "fx-dict.html")
    assert text.count('<p class="c-frame">Fx after:</p>') == 1 and text.count("Speaker One ~ Reel T1 at 12") == 1
    assert text.count('<p class="c-frame">Fx frame not held.</p>') == 4 and text.count('class="c-frame"') == 5
    assert "fx-reason" not in text and rep.counts["fx-dict"]["frames unresolved"] == 4


def test_a_borrowed_frame_is_said_once_for_the_guide(tmp_path):
    """@AC-guide_pages-53. Lines of one lect that follow another lect's recorded line: one sentence, before the first."""
    lent = dict(lect="B", text="kepo", frame=dict(reel="T1", at="12s"))
    files = {"guides/entries/stema.md": guide("### stemA", block("fx-made", lent), "Between.", block("fx-made", lent, lent)),
             "guides/entries/stemb.md": guide("### stemB", block("fx-made", dict(lent, lect="A")))}
    words = {**WORDS, "constructed": {**WORDS["constructed"], "borrowed": "Fx lent to {lect} from {from}."}}
    store = cells_store(tmp_path / "said", files, conf3(wording=words))
    rep = render(store)
    text = out(store, "fx-dict.html")
    note = '<p class="c-borrowed">Fx lent to Lect B from Lect A.</p>'
    assert text.count(note) == 1 and text.index(note) < text.index('<div class="made">') < text.index("Between.")
    assert rep.counts["fx-dict"]["guides with a borrowed-frame note"] == 1
    plain = cells_store(tmp_path / "unsaid", files)
    render(plain)
    assert "c-borrowed" not in out(plain, "fx-dict.html")


GLOSS_GUIDES = {
    "guides/entries/0-terms.md": "## Terms\n\n- **fx-term / Fx-Other**: a `made-up` *meaning*.\n"
                                 "- **fx-term**: a second meaning.\n- **fx-blank**:   \n- **`*`**: no name.\n"
                                 "```\n- **fx-in-code**: not prose.\n```\n",
    "guides/entries/0-use.md": "## Use\n\n- `[fx-A]`, or `[fx-B]` — in [[stemA|both]] lects.\n- [fx-C] - one.\n",
}
GLOSSARY = {"file": "fx-dict/glossary.json", "groups": [
    {"name": "terms", "guide": "0-terms", "match": r"^- \*\*(.+?)\*\*:[ ]*(.*?)[ ]*$", "split": " / ", "fold": True},
    {"name": "labels", "guide": "0-use", "match": r"^-\s+(.*?\[[^\]]+\].*?)\s+[—-]\s+(.+?)\s*$", "keys": r"\[[^\]]+\]"},
    {"name": "whole", "guide": "0-use", "match": r"^## (\w+)()"},
    {"name": "lost", "guide": "fx-no-such-guide", "match": r"(a)(b)"}]}


def test_glossary_file(tmp_path):
    """@AC-guide_pages-46. Each group's names and explanations from its guide, marks dropped, the first standing, with the guide's anchor."""
    store = make(tmp_path, GLOSS_GUIDES, conf3(family={"glossary": GLOSSARY}))
    render(store)
    assert json.loads(out(store, "fx-dict/glossary.json")) == {
        "terms": {"fx-term": "a made-up meaning.", "fx-other": "a made-up meaning."},
        "labels": {"[fx-A]": "in stemA|both lects.", "[fx-B]": "in stemA|both lects.", "[fx-C]": "one."},
        "whole": {}, "lost": {},
        "source": {"terms": "fx-0-terms", "labels": "fx-0-use", "whole": "fx-0-use"}}
    conf = yaml.safe_load(conf3(family={"glossary": dict(GLOSSARY, file=None)}))
    (store / "render/guides.yaml").write_text(yaml.safe_dump(conf), encoding="utf-8")
    render(store)


@pytest.mark.parametrize("group, needle", [
    ({"name": "t", "match": "(a"}, "glossary group t: match isn't a pattern"),
    ({"name": "t", "match": "(a)(b)", "keys": "[a"}, "glossary group t: keys isn't a pattern"),
    ({"name": "t", "match": "(a)"}, "glossary group t: match needs two groups"),
    ({"match": "(a)(b)"}, "a glossary group needs a name and a match"),
    ({"name": "t"}, "a glossary group needs a name and a match"),
])
def test_unusable_glossary_group(tmp_path, group, needle):
    """@AC-guide_pages-46. A group whose pattern can't be read, has fewer than two groups, or has no name stops the render."""
    store = make(tmp_path, GLOSS_GUIDES, conf3(family={"glossary": {"file": "fx-dict/g.json", "groups": [group]}}))
    with pytest.raises(site.RenderError, match=needle):
        render(store)


MORPH_FILES = {
    "paradigm/suffix-allomorphs.yaml": """\
suffixes:
  - {surface: po-mo, canonical: -po-mo, gloss: "fx-gloss one (-fx-x/-fx-y kind)"}
  - {surface: te, gloss: fx-gloss two}
  - {surface: pomo, canonical: -pom.o, gloss: fx-later-gloss}
  - {surface: ke}
  - {surface: k-e, canonical: -k-e, gloss: fx-gloss for ke}
  - {surface: so, gloss: "(-fx-z kind)"}
""",
    "paradigm/suffix-other.yaml": "suffixes:\n  - {surface: skipped, gloss: fx-unlisted-file}\n",
    "paradigm/noun-cases.yaml": """\
cases_by_final:
  e: {slot-b: mo, slot-a: mo, slot-c: "?", slot-d: te, slot-e: "-"}
  o: {slot-a: mo, slot-b: ko}
fx_more:
  - {ending: -ko, means: fx-spare for ko}
  - {ending: -to, means: fx-spare for to}
  - {ending: -to, means: fx-second spare}
  - {ending: -om}
  - fx-not-a-mapping
""",
    "guides/entries/-ko.md": guide("### -ko", headword="-ko", means="fx-entry gloss", variants=["-po-mo", "tom", "-"]),
    "guides/entries/-om.md": guide("### -om", headword="-om", means="fx-om one"),
    "guides/entries/-om2.md": guide("### -om again", headword="-om", means="fx-om two"),
    "guides/entries/-om3.md": guide("### -om thrice", headword="-om"),
    "guides/entries/-pe.md": guide("### -pe", headword="-pe", means="fx-pe gloss", variants=["-pe"]),
}
MORPHOLOGY = {
    "file": "fx-dict/morphology.json", "minimum_root": 3, "class_markers": ["fx-x", 7],
    "suffixes": {"files": ["paradigm/suffix-allomorphs.yaml"], "class_note": r"\s*\((-[\w/-]+) kind\)\s*$"},
    "rules": {"files": ["paradigm/noun-cases.yaml"], "skip": ["?"]},
    "more": ["om", "to", "te", "pe", "-", "tom"],
    "glosses": [{"file": "paradigm/noun-cases.yaml", "sections": ["fx_more"], "form": "ending", "gloss": "means"}]}


def test_morphology_file(tmp_path):
    """@AC-guide_pages-47. Suffix rows, rule shapes and further shapes, keyed without markers, longest first, with glosses and one entry's anchor."""
    formats = ("files:\n  - {path: paradigm/suffix-other.yaml, format: suffix-allomorphs}\n"
               "  - {path: paradigm/noun-cases.yaml, format: case-tables}\n")
    store = make(tmp_path, {**MORPH_FILES, ".lectkit/formats.yaml": formats},
                 conf3(family={"morphology": MORPHOLOGY}))
    render(store)
    assert json.loads(out(store, "fx-dict/morphology.json")) == {
        "v": 1, "minimum_root": 3, "class_markers": ["fx-x", "7"], "sfx": [
            ["pomo", "-po-mo", "fx-gloss one", ["fx-x", "fx-y"], "fx-sfx-ko"],
            ["tom", "-tom", ""],
            ["ke", "-ke", "fx-gloss for ke"],
            ["ko", "-ko", "slot-b", [], "fx-sfx-ko"],
            ["mo", "-mo", "slot-a / slot-b"],
            ["om", "-om", "fx-om one / fx-om two"],
            ["pe", "-pe", "fx-pe gloss", [], "fx-sfx-pe"],
            ["so", "-so", "", ["fx-z"]],
            ["te", "-te", "fx-gloss two"],
            ["to", "-to", "fx-spare for to"]]}
    bare = dict(MORPHOLOGY, suffixes={"files": ["paradigm/suffix-allomorphs.yaml"]}, bound="+")
    del bare["rules"], bare["more"], bare["glosses"], bare["minimum_root"], bare["class_markers"]
    (store / "render/guides.yaml").write_text(conf3(family={"morphology": bare}), encoding="utf-8")
    render(store)
    got = json.loads(out(store, "fx-dict/morphology.json"))
    assert got["minimum_root"] == 0 and got["class_markers"] == []
    assert got["sfx"][0] == ["pomo", "-po-mo", "fx-gloss one (-fx-x/-fx-y kind)"] and ["te", "+te", "fx-gloss two"] in got["sfx"]


def test_derived_word_shows_the_cells_built_on_its_slot(tmp_path):
    """@AC-guide_pages-48. The base's slot and the slots the tables build on it; nothing from a slot's name."""
    slots = ("noun_slots:\n  - {name: slot-1, group: fx-core, parts: [fx.a, fx.end]}\n"
             "  - {name: slot_two, group: fx-more, stem: fx-ns.slot-1, parts: [fx.b]}\n"
             "  - {name: slot-3, parts: [fx.a, fx.other]}\n"
             "  - {name: slot-6, parts: [fx.z], stem: fx-ns.slot-none}\n"
             "  - {name: slot-9, stem: fx-ns.slot_two, parts: [fx.c]}\n"
             "  - {name: slot-1x, parts: [fx.q]}\n")
    files = {"paradigm/noun-slots.yaml": slots,
             "paradigm/morphotactics.yaml": "fx_continuations:\n  - {from: slot-1, to: '5'}\n  - {from: slot-1}\n",
             "paradigm/generation-fx.yaml": ("paradigm: fx-words\nbuild:\n"
                                             "  - {operation: continuations, rows: [paradigm/morphotactics.yaml, fx_continuations], cell: 'slot-{to}'}\n"
                                             "  - {operation: continuations, rows: [paradigm/morphotactics.yaml, fx_continuations]}\n"
                                             "  - {operation: slots, table: noun_slots}\n"),
             "guides/entries/derived.md": guide("### d", block("fx-paradigm", a=1), lexeme="stemD")}
    store = cells_store(tmp_path, files)
    rep = render(store)
    rows = rows_of(out(store, "fx-dict/parts/fx-derived.html"))
    # slot-9 is built on slot_two, which is built on slot-1, and has neither form nor reason: not shown
    assert list(rows) == ["Fx one", "slot two", "slot-3", "slot-5"]
    assert rep.counts["fx-dict"]["cells stacked on a derived word's slot"] == 3
    (store / "render/guides.yaml").write_text(conf3(paradigm={"show": {"groups": ["fx-more"]}}), encoding="utf-8")
    rep = render(store)
    assert list(rows_of(out(store, "fx-dict/parts/fx-derived.html"))) == ["Fx one", "slot two"]
    assert rep.counts["fx-dict"]["paradigm rows not shown"] == 2
    (store / "render/guides.yaml").write_text(conf3(paradigm={"show": {"groups": ["fx-none"]}}), encoding="utf-8")
    render(store)
    assert list(rows_of(out(store, "fx-dict/parts/fx-derived.html"))) == ["Fx one"]


def test_class_file_shapes_are_glossed_by_slot(tmp_path):
    """@AC-guide_pages-49. A rule key is named by the simplest slot that uses it as a part, with its classes."""
    files = dict(MORPH_FILES, **{
        "paradigm/fx-classes.yaml": ("classes:\n  ca:\n    subtypes:\n      s1: {k_one: mi, k_two: mo, k_lost: mu, k_no: '?'}\n"
                                     "  cb:\n    subtypes:\n      s1: {k_one: mi, k_two: mi}\n"),
        "paradigm/generation-fx.yaml": ("paradigm: fx-words\nnamespaces:\n  fx-ns: {classes: paradigm/fx-classes.yaml}\n"
                                        "  fx-lit: {literal: true}\n"),
        "paradigm/noun-slots.yaml": ("noun_slots:\n  - {name: slot_long, parts: [fx-lit.x, fx-ns.k_one]}\n"
                                     "  - {name: slot_one, parts: [fx-ns.k_one]}\n"
                                     "  - {name: slot-2, parts: [fx-ns.k_two]}\n")})
    by_slot = {"files": ["paradigm/fx-classes.yaml"], "labels": {"slot-2": "Fx two"}, "skip": ["?"],
               "classes": {"ca": "-a"}, "class_note": "{gloss} ({classes} kind)"}
    morph = dict(MORPHOLOGY, rules=dict(MORPHOLOGY["rules"], by_slot=by_slot))
    formats = "files:\n  - {path: paradigm/noun-cases.yaml, format: case-tables}\n"
    store = make(tmp_path, {**files, ".lectkit/formats.yaml": formats}, conf3(family={"morphology": morph}))
    render(store)
    got = {r[0]: r[2] for r in json.loads(out(store, "fx-dict/morphology.json"))["sfx"]}
    assert "mi" not in got                                    # no other source lists the shape
    more = dict(morph, more=[*MORPHOLOGY["more"], "mi", "mu"])
    (store / "render/guides.yaml").write_text(conf3(family={"morphology": more}), encoding="utf-8")
    render(store)
    got = {r[0]: r[2] for r in json.loads(out(store, "fx-dict/morphology.json"))["sfx"]}
    assert got["mi"] == "slot one (-a, cb kind) / Fx two (cb kind)"
    assert got["mo"] == "slot-a / slot-b" and got["mu"] == "" and "?" not in got
    plain = dict(by_slot, labels="fx-text", classes=None, class_note=None)
    (store / "render/guides.yaml").write_text(
        conf3(family={"morphology": dict(more, rules=dict(MORPHOLOGY["rules"], by_slot=plain))}), encoding="utf-8")
    render(store)
    got = {r[0]: r[2] for r in json.loads(out(store, "fx-dict/morphology.json"))["sfx"]}
    assert got["mi"] == "slot one / slot-2"


def test_a_description_chooses_between_guides_of_one_name(tmp_path):
    """@AC-guide_pages-50. Several guides with a name: the bracketed description picks, else the first."""
    files = {
        "guides/entries/a-doer.md": guide("### -ko", headword="-ko-a", variants=["-ko"], means="fx-doer of a thing"),
        "guides/entries/b-place.md": guide("### -ko", headword="-ko-b", variants=["-ko"], means="at the fx-place"),
        "guides/entries/from.md": guide("### from", "", "See [[-ko (fx-place)]], [[`-ko` (the fx-doer one)]], "
                                        "[[-ko]] and [[-ko (x)]].", headword="from")}
    described = CHECKS.replace("  file_name: true", "  file_name: true\n  describe: [means, fx-absent]")
    store = make(tmp_path, {**files, ".lectkit/guides.yaml": described})
    render(store)
    text = out(store, "fx-dict/parts/fx-from.html")
    assert ('<a href="#fx-b-place">-ko (fx-place)</a>, <a href="#fx-a-doer"><code>-ko</code> (the fx-doer one)</a>, '
            '<a href="#fx-a-doer">-ko</a> and <a href="#fx-a-doer">-ko (x)</a>') in text
    store = make(tmp_path / "plain", files)
    render(store)
    assert '<a href="#fx-a-doer">-ko (fx-place)</a>' in out(store, "fx-dict/parts/fx-from.html")
    files["guides/entries/c-own.md"] = guide("### -ko", headword="-ko", means="fx-own")
    files["guides/entries/d-own.md"] = guide("### -ko", headword="-ko", means="fx-later")
    store = make(tmp_path / "own", files)
    render(store)
    assert '<a href="#fx-c-own">-ko</a>' in out(store, "fx-dict/parts/fx-from.html")


def test_one_citation_block_and_its_checks(tmp_path):
    """@AC-guide_pages-51. One function makes a recorded unit's display, the writer's text first and a doubt mark as written; one renders it as the page does; one holds a unit to the citing-block checks."""
    from lectkit import guide_checks
    from lectkit.pages.paradigm_pages import Lines
    text, _ = entry(tmp_path, block("fx-quote", dict(reel="T1", at="12s")))
    store = tmp_path / "fx-open"
    con = db.connect_ro(store)
    try:
        b = guide_blocks.Blocks(con, yaml.safe_load(CONF), yaml.safe_load(CHECKS))
        row = next(r for r in b.record.by_source["T1"] if r["locator"].startswith("12"))
        shown = b.unit(row)
        assert {k: shown[k] for k in ("text", "other", "gloss", "cite", "lect")} == {
            "text": "kepo tosem", "other": "", "gloss": "", "cite": "Speaker One ~ Reel T1 at 12", "lect": "<A>"}
        assert b.cited(shown) in text                          # the page prints the same block
        assert Lines(con, yaml.safe_load(CONF)).unit(row) == shown
        doubted = dict(row, text="kepo ?tosem ?")
        assert b.unit(doubted)["text"] == "kepo ?tosem ?"      # never taken out
        own = b.unit(row, guide_blocks.Entry({"words": "fx own", "means": "Fx g."}, {"text": "words", "gloss": "means"}))
        assert (own["text"], own["gloss"]) == ("fx own", "Fx g.")
        assert guide_checks.faults([row], "fx-a", True) == []
        assert guide_checks.faults([row], None, False) == []
        assert guide_checks.faults([row], "fx-b", False) == ["lect"]
        assert guide_checks.faults([dict(row, lect_withheld=1, attests=0)], "fx-a", True) == ["withheld", "attests"]
        assert b.record.recites(b.ways, row)
        assert not b.record.recites([], row)
        assert not b.record.recites(b.ways, dict(row, utterance_id=-1))
        assert not b.record.recites([{"anchor": "ref"}], dict(row, anchor=None))
    finally:
        con.close()


def test_a_cited_word_is_marked_by_the_blocks_one_hook(tmp_path):
    """@AC-guide_pages-52. The block with places is the same block with each place wrapped; a word is placed where it stands as written; one rule set on every page that shows the block; a block for a script is what its page prints, and a unit nobody cited is held to the same checks."""
    import re
    from lectkit import guide_extras
    from lectkit.pages.paradigm_pages import Lines
    text, _ = entry(tmp_path, block("fx-quote", dict(reel="T1", at="12s")))
    store = tmp_path / "fx-open"
    con = db.connect_ro(store)
    try:
        conf, checks = yaml.safe_load(CONF), yaml.safe_load(CHECKS)
        b = guide_blocks.Blocks(con, conf, checks)
        row = next(r for r in b.record.by_source["T1"] if r["locator"].startswith("12"))
        plain = b.cited(b.unit(row))
        assert plain in text and b.cited(b.unit(row), hits=[]) == plain
        assert guide_blocks.places("ab xab ab, abx ab", ["ab", "", "ab", "q"]) == [[0, 2], [7, 9], [15, 17]]
        doubted = b.unit(dict(row, text="kepo ?tosem <kepo>"))
        hits = guide_blocks.places(doubted["text"], ["kepo"])
        assert hits == [[0, 4], [13, 17]]
        marked = b.cited(doubted, hits=hits)
        assert ('<code><mark class="c-hit">kepo</mark> ?tosem &lt;<mark class="c-hit">kepo</mark>&gt;</code>') in marked
        assert re.sub(r"</?mark[^>]*>", "", marked) == b.cited(doubted)            # nothing else of the block differs
        # the lean reader other pages use prints the same block and is held to the same checks
        lean = Lines(con, conf, checks)
        assert lean.cited(lean.unit(row)) == plain and lean.cited(lean.unit(dict(row, project_gloss="See [[stemA|that]]."))) \
            .count("<em>See that.</em>") == 1 and lean.counts["links unresolved"] == 1
        for reader in (b, lean):
            assert reader.accepts(row, "fx-a") and reader.accepts(row, None)
            assert not reader.accepts(row, "fx-b") and not reader.accepts(dict(row, attests=0), "fx-a")
            assert reader.accepts(dict(row, attests=0), "fx-a", attests=False)
            assert not reader.accepts(dict(row, utterance_id=-1), "fx-a")           # its place finds another unit
            assert reader.accepts_block("fx-key", {"lect": "A"}, row) and not reader.accepts_block("fx-quote", {"lect": "B"}, row)
            assert not reader.accepts_block("fx-key", {}, dict(row, attests=0))
            assert reader.accepts_block("fx-quote", {}, dict(row, attests=0)) and reader.accepts_block("fx-none", {}, row)
        assert Lines(con, conf).accepts(dict(row, utterance_id=-1), "fx-a")         # nothing says how a block cites
        # one rule set, on the guide's page
        css = guide_blocks.cited_css()
        assert css in text and ".c-hit{" in css and ".cited{" in css
        assert not re.search(r"(^|[},])\.cited[ ,{]|\.c-(cite|hist|hit)\b", guide_pages.CSS.replace(css, ""), re.M)
        # for a script to insert: names behind the reveal, words marked, as the page's are
        names = guide_extras.Names(con, {"hide": True, "default": "Fx hidden", "switch": "Fx names", "reveal": "Fx show"})

        class Marking:
            def page(self, rel: str, html: str) -> str:
                return html.replace("<code>", f'<code data-fx="{rel}">')
        made = guide_blocks.on_page(plain, names, Marking(), "fx/page.html")
        assert '<span class="sn-shown">Speaker One</span>' in made and '<code data-fx="fx/page.html">kepo tosem</code>' in made
        assert guide_blocks.on_page(plain, guide_extras.Names(con, None), None, "fx/page.html") == plain
    finally:
        con.close()
