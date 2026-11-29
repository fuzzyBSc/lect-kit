"""Tests for the slides family of guide pages, on the guide-page fixture store (tier
fx-open). The guides, block kinds (fx-quote, fx-clip), clips and wording are made up."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import test_guide_pages as gp  # noqa: E402
from lectkit import guide_pages, site  # noqa: E402

pytestmark = pytest.mark.usefixtures("kit_schemas")

BREAK = "<!-- fx-slide -->"
FAMILY = {"name": "fx-decks", "kind": "slides", "guides": "guides/decks/*.md", "folder": "fx-shown",
          "slides": {"break": r"^<!--\s*fx-slide\s*-->$", "audio": {"kind": "fx-clip", "clip": "play"}}}
WORDING = "file: fx-decks.html\ntitle: Fx decks\n"
DECK = "\n\n".join(["# A note to writers", "fx-private-note", BREAK, "# Deck one", "first", BREAK,
                    "## Second", gp.block("fx-quote", reel="T1", at="12s", text="kepo tosem", gloss="A made-up line."),
                    BREAK, "## Third", gp.block("fx-quote", reel="T9", at="1s", text="fx-unheld-text"), BREAK, ""])
MANIFEST = yaml.safe_dump({
    "voices": [{"id": "v1", "name": "Speaker One", "publish": True}, {"id": "v2", "name": "Voice Two"}],
    "clips": [{"id": "c1", "file": "rec/c1.mp3", "kind": "recorded", "voice": "v1", "tier": "fx-open", "text": "kepo"},
              {"id": "c2", "file": "rec/c2.mp3", "kind": "recorded", "voice": "v2", "tier": "fx-open", "text": "meko"},
              {"id": "s1", "file": "made/s1.wav", "kind": "synthesised", "engine": "fx-engine", "tier": "fx-open",
               "text": "tosem"}]})


def conf(**slides) -> str:
    doc = yaml.safe_load(gp.CONF)
    fam = dict(FAMILY)
    if slides:
        fam["slides"] = slides.get("slides")
    doc["families"].append(fam)
    return yaml.safe_dump(doc)


def make(tmp_path: Path, files: dict[str, str]) -> Path:
    return gp.make(tmp_path, {"render/pages/fx-decks.yaml": WORDING, **files}, conf())


def test_breaks_make_slides(tmp_path):
    """@AC-slides-1. Three breaks give three numbered sections; the note before the first is left out."""
    store = make(tmp_path, {"guides/decks/one.md": DECK})
    rep = gp.render(store)
    text = gp.out(store, "fx-shown/one.html")
    assert [s.split('"')[0] for s in text.split('<section class="slide" id="')[1:]] == ["slide-1", "slide-2", "slide-3"]
    assert "fx-private-note" not in text and "A note to writers" not in text and "fx-slide" not in text
    assert "<title>Deck one</title>" in text and '<p class="slide-count">2 / 3</p>' in text
    assert rep.counts["fx-decks"]["slides"] == 3


def test_cited_line_on_a_slide(tmp_path):
    """@AC-slides-2. A citing block shows its text, gloss and the one citation line; one not held shows the note only."""
    store = make(tmp_path, {"guides/decks/one.md": DECK})
    gp.render(store)
    text = gp.out(store, "fx-shown/one.html")
    second = text[text.index('id="slide-2"'):text.index('id="slide-3"')]
    assert "kepo tosem" in second and "A made-up line." in second and "Speaker One ~ Reel T1 at 12" in second
    third = text[text.index('id="slide-3"'):]
    assert "Fx source not held." in third and "fx-unheld-text" not in third


def test_family_page_lists_decks(tmp_path):
    """@AC-slides-3. The family's page links each deck by title; a guide with no break is not written."""
    store = make(tmp_path, {"guides/decks/one.md": DECK, "guides/decks/two.md": f"{BREAK}\n\nplain words\n",
                            "guides/decks/none.md": "# No slides here\n"})
    rep = gp.render(store)
    index = gp.out(store, "fx-decks.html")
    assert index.index('<a href="fx-shown/one.html">Deck one</a>') < index.index('<a href="fx-shown/two.html">two</a>')
    assert '<nav class="links"><a href="../fx-decks.html">Fx decks</a></nav>' in gp.out(store, "fx-shown/two.html")
    assert not (store / "renderings/fx-shown/none.html").exists()
    assert rep.counts["fx-decks"]["slide guides with no slide, not written"] == 1


def test_deck_steps_and_prints(tmp_path):
    """@AC-slides-4. The page links the slide script and prints a slide a page; the script holds no wording."""
    store = make(tmp_path, {"guides/decks/one.md": DECK})
    gp.render(store)
    text = gp.out(store, "fx-shown/one.html")
    assert '<script src="../assets/lk_slides.js" defer></script>' in text
    assert "@media print{section.slide,section.slide[hidden]{display:block;break-after:page" in text
    assert " hidden" not in text.split("<main>")[1]            # every slide is shown without the script
    script = gp.out(store, "assets/lk_slides.js")
    assert script == (ROOT / "lectkit/assets/lk_slides.js").read_text(encoding="utf-8")
    code = "\n".join(ln for ln in script.split("*/", 1)[1].splitlines())
    assert "textContent" not in code and "innerHTML" not in code


def test_slide_audio_goes_through_the_manifest(tmp_path):
    """@AC-slides-5. A published clip gets a player; a held-back or unknown one shows nothing and is counted."""
    deck = "\n\n".join([BREAK, "# Heard", gp.block("fx-clip", play="c1"), gp.block("fx-clip", play="s1"), BREAK,
                        "## Unheard", gp.block("fx-clip", {"play": "c2"}, {"play": "fx-none"}), ""])
    store = make(tmp_path, {"guides/decks/one.md": deck, "media/manifest.yaml": MANIFEST})
    for name in ("rec/c1.mp3", "rec/c2.mp3", "made/s1.wav"):
        (store / "media" / name).parent.mkdir(parents=True, exist_ok=True)
        (store / "media" / name).write_bytes(name.encode())
    rep = gp.render(store)
    text = gp.out(store, "fx-shown/one.html")
    assert ('<figure class="clip"><audio controls preload="none" src="../media/recorded/c1.mp3"></audio>'
            '<figcaption><span class="w">kepo</span> · Speaker One</figcaption></figure>') in text
    assert 'src="../media/synthesised/s1.wav"></audio><figcaption><span class="w">tosem</span></figcaption>' in text
    assert (store / "renderings/media/recorded/c1.mp3").read_bytes() == b"rec/c1.mp3"
    assert not (store / "renderings/media/recorded/c2.mp3").exists() and "c2" not in text and "meko" not in text
    assert rep.counts["fx-decks"]["audio blocks whose clip isn't published, not shown"] == 2
    (store / "guides/entries").mkdir(parents=True, exist_ok=True)
    (store / "guides/entries/stema.md").write_text("### stemA\n\n" + gp.block("fx-clip", play="c1"), encoding="utf-8")
    with pytest.raises(site.RenderError, match="a fx-clip block, which render/guides.yaml doesn't map"):
        gp.render(store)


@pytest.mark.parametrize("slides", [None, {}, {"break": "("}, "odd"])
def test_bad_slides_family_stops(tmp_path, slides):
    """@AC-slides-6. A slides family with no break pattern, or a bad one, stops with the family's name."""
    store = tmp_path / "fx-open"
    (store / "render").mkdir(parents=True)
    doc = yaml.safe_load(gp.CONF)
    doc["families"].append({**FAMILY, "slides": slides})
    (store / "render/guides.yaml").write_text(yaml.safe_dump(doc), encoding="utf-8")
    with pytest.raises(site.RenderError, match="family fx-decks: slides needs break"):
        guide_pages.load_config(store)


def test_slides_without_audio_blocks(tmp_path):
    """@AC-slides-5. A family that names no audio block kind maps none: the kind is unknown there too."""
    doc = yaml.safe_load(conf())
    doc["families"][-1]["slides"] = {"break": FAMILY["slides"]["break"]}
    store = gp.make(tmp_path, {"render/pages/fx-decks.yaml": WORDING,
                               "guides/decks/one.md": f"{BREAK}\n\n" + gp.block("fx-clip", play="c1")},
                    yaml.safe_dump(doc))
    with pytest.raises(site.RenderError, match="a fx-clip block"):
        gp.render(store)
