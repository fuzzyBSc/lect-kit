"""Tests for pictures of the media manifest and their place on cards, on an abstract
fixture store (tier fx-open). The pictures are the smallest byte shapes the description
reader needs; their names, descriptions and credit are made up."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import media, site  # noqa: E402
from test_cards import DECKS, MEDIA, collection, make, note, out, render, rows  # noqa: E402
from test_image_text import jpeg, segment, tiff  # noqa: E402

pytestmark = pytest.mark.usefixtures("kit_schemas")

SAID = b'Fx drawing of a "fxthing" & more.'
ALT = 'alt="Fx drawing of a &quot;fxthing&quot; &amp; more."'
PACKAGED = {"decks": [{**DECKS["decks"][0], "package": True}]}


def pic(pid: str, **more) -> dict:
    return {"id": pid, "file": f"pics/fx {pid}.jpg", "tier": "fx-open", **more}


def with_pictures(tmp_path: Path, notes: list[dict], pictures: list[dict], bare: tuple[str, ...] = (),
                  absent: tuple[str, ...] = (), **kw) -> Path:
    store = make(tmp_path, notes, media={**MEDIA, "pictures": pictures}, **kw)
    for p in pictures:
        f = store / "media" / p["file"]
        f.parent.mkdir(parents=True, exist_ok=True)
        if p["id"] not in absent:
            f.write_bytes(jpeg(None if p["id"] in bare else tiff(SAID), before=segment(0xE0, p["id"].encode())))
    return store


def test_card_picture_goes_through_the_manifest(tmp_path):
    """@AC-cards-6. A published picture is shown from its site file with its description; any other image is left out and counted."""
    notes = [note("n1", '<img class="fx" src="fx p1.jpg">'), note("n2", "two <img src='p1'> [sound:c1]"),
             note("n3", '<img src="fx p2.jpg">'), note("n4", 'four <img src=fx-none.png> <img alt="x">')]
    store = with_pictures(tmp_path, notes, [pic("p1", credit="Fx <maker>"), pic("p2")], bare=("p2",))
    rep = render(store)
    deck = out(store, "decks/d1.html")
    shown = f'<img src="../media/pictures/p1.jpg" {ALT} title="Fx &lt;maker&gt;">'
    assert f'<div class="card front">{shown}</div>' in deck             # a picture alone is a card's front
    assert f'<div class="card front">two {shown} <audio' in deck
    assert 'data-note="n3"' not in deck and '<div class="card front">four  </div>' in deck
    assert deck.count("<img") == 4 and "p2" not in deck                 # n1 and n2, front and back
    assert (store / "renderings/media/pictures/p1.jpg").read_bytes() == (store / "media/pics/fx p1.jpg").read_bytes()
    assert not (store / "renderings/media/pictures/p2.jpg").exists()
    counts = rep.counts["cards"]
    assert counts["images left out of cards"] == 3 and counts["pictures published"] == 1
    assert counts["pictures held back: whose file carries no description"] == 1


def test_a_template_image_is_held_to_the_manifest_too(tmp_path):
    """@AC-cards-6. An image element a template writes is shown or left out by the same rule."""
    types = {"types": [{"name": "fx-basic", "fields": ["Front", "Back"], "templates": [
        {"name": "t", "front": '{{Front}} <img src="p1"><img src="fx-stray.gif">', "back": "{{Back}}"}]}]}
    store = with_pictures(tmp_path, [note("n1")], [pic("p1")], types=types)
    render(store)
    assert f'<div class="card front">front-n1 <img src="../media/pictures/p1.jpg" {ALT}></div>' in out(store, "decks/d1.html")


def test_card_picture_in_a_package(tmp_path):
    """@AC-cards-14. The package holds a shown picture under its file's own name, and no picture that was left out."""
    notes = [note("n1", 'one <img src="p1">'), note("n2", 'two <img src="fx p2.jpg">')]
    store = with_pictures(tmp_path, notes, [pic("p1"), pic("p2", withheld=True)], decks=PACKAGED)
    render(store)
    first = (store / "renderings/apkg/d1.apkg").read_bytes()
    z, data, listed = collection(store, "d1")
    assert listed == {"0": "fx p1.jpg"} and z.read("0") == (store / "media/pics/fx p1.jpg").read_bytes()
    assert rows(data, tmp_path, "SELECT guid, flds FROM notes ORDER BY guid") == [
        ("n1", 'one <img src="fx p1.jpg">\x1fback-n1\x1f'), ("n2", "two \x1fback-n2\x1f")]
    render(store)
    assert (store / "renderings/apkg/d1.apkg").read_bytes() == first


def test_pictures_are_published_by_the_manifest(tmp_path):
    """@AC-media-14. A picture is published where its tier is read, its file is held and described, and it isn't withheld; it has two names."""
    pictures = [pic("p1"), pic("p2", tier="fx-closed"), pic("p3", withheld=True), pic("p4"), pic("p5")]
    store = with_pictures(tmp_path, [note("n1")], pictures, bare=("p4",), absent=("p5",))
    lib = media.Library(store, {"fx-open"})
    assert list(lib.allowed_pictures()) == ["media/pictures/p1.jpg"]
    assert lib.find_picture("p1") is lib.find_picture("fx p1.jpg") is lib.pictures["p1"]
    assert lib.described(lib.pictures["p1"]) == SAID.decode() and lib.described(lib.pictures["p5"]) is None
    assert [lib.find_picture(n) for n in ("p2", "fx p3.jpg", "p4", "p5", "pics/fx p1.jpg", "fx p1", "c1")] == [None] * 7
    assert lib.picture_counts() == {
        "pictures published": 1, "pictures held back: of a tier this audience doesn't read": 1,
        "pictures held back: withheld": 1, "pictures held back: whose file carries no description": 1,
        "pictures held back: whose file isn't held": 1}
    assert lib.find("c1") is not None and lib.url("p1") is None         # a picture is no clip
    render(store)
    assert [f.name for f in (store / "renderings/media/pictures").iterdir()] == ["p1.jpg"]


@pytest.mark.parametrize("pictures, needle", [
    ([{"id": "p 1", "file": "pics/a.jpg", "tier": "fx-open"}], "each picture needs an id"),
    (["fx-secret-text"], "each picture needs an id"),
    ([pic("p1"), pic("p1")], "picture p1: its id is used twice"),
    ([pic("p1", file="pics/a.mp3")], "picture p1: its file must be a picture file under media/"),
    ([pic("p1", file="../a.jpg")], "picture p1: its file must be a picture file under media/"),
    ([pic("p1", tier=" ")], "picture p1: it needs tier"),
    ([pic("p1", file="rec/a.jpg")], "picture p1: pictures and clips can't share a folder"),
    ([pic("p1", file="pics/same.jpg"), pic("p2", file="more/same.jpg")],
     "picture p2: the name same.jpg is picture p1's as well"),
])
def test_untrusted_picture_rows_stop(tmp_path, pictures, needle):
    """@AC-media-15. A picture row the kit can't trust stops the render, naming the manifest and the id."""
    store = make(tmp_path, [note("n1")], media={**MEDIA, "pictures": pictures})
    with pytest.raises(site.RenderError, match="media/manifest.yaml: " + needle) as e:
        render(store)
    assert "fx-secret-text" not in str(e.value)


def test_check_holds_the_pictures_folder_to_the_manifest(tmp_path):
    """@AC-media-16. A file in the pictures folder that no row allows, or that isn't its picture's, is an error; a withdrawn picture leaves the site."""
    notes = [note("n1", '<img src="p1">'), note("n2", '<img src="p2">')]
    pictures = [pic("p1"), pic("p2")]
    store = with_pictures(tmp_path, notes, pictures)
    render(store)
    folder = store / "renderings/media/pictures"
    assert media.check(store) == [] and sorted(f.name for f in folder.iterdir()) == ["p1.jpg", "p2.jpg"]
    (folder / "fx-stray.jpg").write_bytes(b"fx")
    (folder / "p2.jpg").write_bytes(b"fx other")
    assert [(f.path, f.message) for f in media.check(store)] == [
        ("media/pictures/fx-stray.jpg", "is a picture no row of the media manifest allows on this site"),
        ("media/pictures/p2.jpg", "isn't the file its picture of the media manifest names")]
    (store / "media/manifest.yaml").write_text(
        yaml.safe_dump({**MEDIA, "pictures": [pictures[0], {**pictures[1], "withheld": True}]}), encoding="utf-8")
    rep = render(store)
    assert sorted(rep.removed) == ["media/pictures/fx-stray.jpg", "media/pictures/p2.jpg"]
    assert media.check(store) == [] and 'data-note="n2"' not in out(store, "decks/d1.html")
