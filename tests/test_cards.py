"""Tests for the flashcard pages and the deck package, on an abstract fixture store (tier
fx-open). The note types, fields, decks, notes, clips and wording are made up."""
from __future__ import annotations

import io
import json
import sqlite3
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import deck_package, pipeline, site  # noqa: E402
from lectkit.pages import cards  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402

pytestmark = pytest.mark.usefixtures("kit_schemas")

T1 = "CREATE TABLE t1 (v TEXT, tier TEXT NOT NULL);"
WORDING = ("file: fx-cards.html\ntitle: Fx cards\ncount: '{cards} fx cards'\nshow_answer: Fx show\n"
           "again: Fx again\ngood: Fx good\nprevious: Fx back\nnext: Fx on\nfinished: Fx done\n"
           "restart: Fx restart\npackage: Fx download\n")
TYPES = {"types": [
    {"name": "fx-basic", "number": 1234567890123, "fields": ["Front", "Back", "Extra"], "css": ".card{color:red}",
     "templates": [{"name": "forward", "front": "{{Front}}", "back": "{{FrontSide}}<hr id=answer>{{Back}}"},
                   {"name": "reverse", "front": "{{#Extra}}{{Back}}{{/Extra}}", "back": "{{Front}}"}]},
    {"name": "fx-plain", "fields": ["Word"], "templates": [{"name": "only", "front": "{{Word}}", "back": "{{Word}}"}]}]}
DECKS = {"decks": [{"id": "d1", "name": "Deck <one>", "description": "Fx first deck", "publish": True},
                   {"id": "d2", "name": "Deck two"}]}


def note(nid: str, front: str = "", back: str = "", **more) -> dict:
    extra = {"Extra": more.pop("Extra")} if "Extra" in more else {}
    return {"id": nid, "decks": ["d1"],
            "fields": {"Front": front or f"front-{nid}", "Back": back or f"back-{nid}", **extra}, **more}


def make(tmp_path: Path, notes: list[dict] | dict | None, decks: dict | None = DECKS, types: dict | str | None = TYPES,
         media: dict | None = None) -> Path:
    store = tmp_path / "fx-open"
    files = {"render/pages/cards.yaml": WORDING}
    if decks is not None:
        files["cards/decks.yaml"] = yaml.safe_dump(decks)
    if types is not None:
        files["cards/types.yaml"] = types if isinstance(types, str) else yaml.safe_dump(types)
    if notes is not None:
        files["cards/notes/fx.yaml"] = yaml.safe_dump(
            notes if isinstance(notes, dict) else {"type": "fx-basic", "tier": "fx-open", "notes": notes})
    if media is not None:
        files["media/manifest.yaml"] = yaml.safe_dump(media)
    for rel, text in files.items():
        (store / rel).parent.mkdir(parents=True, exist_ok=True)
        (store / rel).write_text(text, encoding="utf-8")
    for c in (media or {}).get("clips", []):
        (store / "media" / c["file"]).parent.mkdir(parents=True, exist_ok=True)
        (store / "media" / c["file"]).write_bytes(f"sound of {c['id']}".encode())
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [Stage("one", T1, lambda ctx: None)])
    return store


def render(store: Path) -> site.RenderReport:
    return site.render(store, [cards.PAGE])


def out(store: Path, rel: str) -> str:
    return (store / "renderings" / rel).read_text(encoding="utf-8")


def test_no_decks_no_pages(tmp_path):
    """@AC-cards-1. With no decks file the page is not written, and that is counted."""
    store = make(tmp_path, None, decks=None, types=None)
    rep = render(store)
    assert rep.unwritten == ["cards"] and rep.counts["cards"]["stores with no decks of cards"] == 1
    store2 = make(tmp_path / "bare", None, types=None)          # decks and nothing else
    rep = render(store2)
    assert rep.unwritten == ["cards"] and rep.counts["cards"]["published decks with no card, not written"] == 1


def test_published_deck_has_a_page(tmp_path):
    """@AC-cards-2. A published deck gets a page with a card per note and template; the index lists it."""
    store = make(tmp_path, [note("n1", Extra="x"), note("n2"), note("n3", decks=["d2"])])
    rep = render(store)
    deck = out(store, "decks/d1.html")
    ids = [(a.split('data-note="')[1].split('"')[0]) for a in deck.split('<article class="card-pair"')[1:]]
    assert ids == ["n1", "n1", "n2"]
    assert ('<article class="card-pair" id="card-1" data-note="n1" data-type="fx-basic">\n'
            '<div class="card front">front-n1</div>\n'
            '<div class="card back">front-n1<hr id=answer>back-n1</div>\n</article>') in deck
    assert "<title>Deck &lt;one&gt;</title>" in deck and '<a href="../fx-cards.html">Fx cards</a>' in deck
    index = out(store, "fx-cards.html")
    assert ('<li><a href="decks/d1.html">Deck &lt;one&gt;</a> <span class="deck-count">3 fx cards</span> '
            '<span class="deck-desc">Fx first deck</span></li>') in index
    assert "Deck two" not in index and not (store / "renderings/decks/d2.html").exists()
    assert rep.counts["cards"]["decks not marked for publishing"] == 1 and rep.counts["cards"]["cards"] == 3


def test_template_filling():
    """@AC-cards-3. Fields, the front side, kept and dropped sections, filters and unknown names."""
    f = {"A": "<b>a</b>", "B": " ", "C": "c"}
    assert cards.fill("{{A}}/{{ C }}/{{None}}", f) == "<b>a</b>/c/"
    assert cards.fill("{{FrontSide}}|{{C}}", f, "FRONT") == "FRONT|c"
    assert cards.fill("{{#A}}has {{C}}{{/A}}{{#B}}no{{/B}}{{^B}}empty{{/B}}{{^A}}gone{{/A}}", f) == "has cempty"
    assert cards.fill("{{#A}}{{#C}}in{{/C}}{{/A}}", f) == "in"
    assert cards.fill("{{text:A}} {{furigana:A}}", f) == "a <b>a</b>"


def test_empty_front_makes_no_card(tmp_path):
    """@AC-cards-3. A template whose front comes out empty makes no card, and a note with none is in no deck."""
    store = make(tmp_path, [note("n1"), {"id": "n2", "decks": ["d1"], "fields": {"Back": "b"}}])
    render(store)
    deck = out(store, "decks/d1.html")
    assert deck.count("<article") == 1 and 'data-note="n2"' not in deck


def test_tier_of_a_note(tmp_path):
    """@AC-cards-4. A note of a tier the audience doesn't read is not rendered, and is counted; no tier is an error."""
    store = make(tmp_path, [note("n1"), note("n2", "fx-closed-front", tier="fx-closed")],
                 decks={"decks": [{**DECKS["decks"][0], "package": True}]})
    rep = render(store)
    assert "fx-closed-front" not in out(store, "decks/d1.html") + out(store, "fx-cards.html")
    assert b"fx-closed-front" not in collection(store, "d1")[1]
    assert rep.counts["cards"]["notes of a tier this audience doesn't read, not rendered"] == 1
    store2 = make(tmp_path / "bare", {"type": "fx-basic", "notes": [note("n9")]})
    with pytest.raises(site.RenderError, match="cards/notes/fx.yaml: note n9: it has no tier"):
        render(store2)


MEDIA = {"voices": [{"id": "v1", "name": "Voice One", "publish": True}, {"id": "v2", "name": "Voice Two"}],
         "clips": [{"id": "c1", "file": "rec/c1.mp3", "kind": "recorded", "voice": "v1", "tier": "fx-open", "text": "t"},
                   {"id": "c2", "file": "rec/c2.mp3", "kind": "recorded", "voice": "v2", "tier": "fx-open", "text": "t"}]}


def test_card_sound_goes_through_the_manifest(tmp_path):
    """@AC-cards-5. A published clip gets a player; a note with a held-back clip is dropped, or kept silent where the deck asks."""
    notes = [note("n1", "one [sound:c1]"), note("n2", "two [sound:c2]"), note("n3", "three [sound:fx-none]")]
    store = make(tmp_path, notes, media=MEDIA)
    rep = render(store)
    deck = out(store, "decks/d1.html")
    assert '<div class="card front">one <audio controls preload="none" src="../media/recorded/c1.mp3"></audio></div>' in deck
    assert (store / "renderings/media/recorded/c1.mp3").is_file()
    assert not (store / "renderings/media/recorded/c2.mp3").exists()
    assert 'data-note="n2"' not in deck and 'data-note="n3"' not in deck and "[sound:" not in deck
    assert rep.counts["cards"]["notes whose sound isn't published, left out"] == 2
    silent = {"decks": [{**DECKS["decks"][0], "unpublished_audio": "silent"}]}
    store2 = make(tmp_path / "silent", notes, decks=silent, media=MEDIA)
    rep = render(store2)
    deck = out(store2, "decks/d1.html")
    assert '<div class="card front">two </div>' in deck and "c2" not in deck and "[sound:" not in deck
    assert rep.counts["cards"]["notes shown without a sound that isn't published"] == 2


def test_images_are_left_out(tmp_path):
    """@AC-cards-6. An image element in a field is left out, and that is counted."""
    store = make(tmp_path, [note("n1", 'see <img src="fx.png" alt="x"> this')])
    rep = render(store)
    assert '<div class="card front">see  this</div>' in out(store, "decks/d1.html")
    assert rep.counts["cards"]["images left out of cards"] == 1


def test_deck_page_is_a_study_page_and_a_list(tmp_path):
    """@AC-cards-7. The page passes the script its wording, shows every card without it, and scopes each type's style."""
    store = make(tmp_path, [note("n1"), {"id": "n2", "type": "fx-plain", "decks": ["d1"], "fields": {"Word": "w"}}])
    render(store)
    deck = out(store, "decks/d1.html")
    assert ('<div class="lectkit-cards" data-deck="d1" data-show-answer="Fx show" data-again="Fx again" '
            'data-good="Fx good" data-previous="Fx back" data-next="Fx on" data-finished="Fx done" '
            'data-restart="Fx restart">') in deck
    assert '<script src="../assets/lk_cards.js" defer></script>' in deck and " hidden" not in deck.split("<main>")[1]
    assert '@scope ([data-type="fx-basic"]) {.card{color:red}}' in deck and '@scope ([data-type="fx-plain"]) {}' in deck
    script = out(store, "assets/lk_cards.js")
    assert script == (ROOT / "lectkit/assets/lk_cards.js").read_text(encoding="utf-8")
    assert not [ln for ln in script.split("*/", 1)[1].splitlines() if 'textContent = "' in ln and '""' not in ln]
    (store / "render/pages/cards.yaml").write_text(WORDING.replace("again: Fx again\n", ""), encoding="utf-8")
    with pytest.raises(site.RenderError, match="page cards: its wording needs 'again'"):
        render(store)


def test_decks_by_chapter(tmp_path):
    """@AC-cards-8. chapters.json lists the deck under each chapter it names."""
    store = make(tmp_path, [note("n1")], decks={"decks": [{**DECKS["decks"][0], "chapters": ["ch1", "ch2"]}]})
    render(store)
    row = {"deck": "d1", "name": "Deck <one>", "file": "decks/d1.html", "cards": 1}
    assert json.loads(out(store, "decks/chapters.json")) == {"ch1": [row], "ch2": [row]}


def collection(store: Path, deck: str) -> tuple[zipfile.ZipFile, bytes, dict]:
    z = zipfile.ZipFile(io.BytesIO((store / f"renderings/apkg/{deck}.apkg").read_bytes()))
    return z, z.read("collection.anki2"), json.loads(z.read("media"))


def rows(data: bytes, tmp_path: Path, sql: str) -> list[tuple]:
    f = tmp_path / "read.anki2"
    f.write_bytes(data)
    con = sqlite3.connect(f)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def test_deck_package(tmp_path):
    """@AC-cards-9. The package holds the deck's types, notes, cards and media; it is the same on a second render; a withdrawn one is removed."""
    packaged = {"decks": [{**DECKS["decks"][0], "package": True, "number": 1700000000001}, DECKS["decks"][1]]}
    notes = [note("n1", "one [sound:c1]", "<i>b</i>", Extra="x", tags=["fx-t1", "fx-t2"], modified="2030-01-05"),
             note("n2", "two [sound:c2]"), {"id": "n3", "type": "fx-plain", "decks": ["d1"], "fields": {"Word": "w"}}]
    store = make(tmp_path, notes, decks=packaged, media=MEDIA)
    rep = render(store)
    first = (store / "renderings/apkg/d1.apkg").read_bytes()
    z, data, listed = collection(store, "d1")
    assert listed == {"0": "c1.mp3"} and z.read("0") == b"sound of c1"
    got = rows(data, tmp_path, "SELECT guid, mid, mod, tags, flds, sfld FROM notes ORDER BY guid")
    assert got == [("n1", 1234567890123, 1893801600, " fx-t1 fx-t2 ", "one [sound:c1.mp3]\x1f<i>b</i>\x1fx",
                    "one [sound:c1.mp3]"),
                   ("n3", deck_package.stable_id("type fx-plain"), 0, "", "w", "w")]
    assert rows(data, tmp_path, "SELECT count(*), min(ord), max(ord), min(did), max(due) FROM cards") == [
        (3, 0, 1, 1700000000001, 3)]
    models, decks = (json.loads(x) for x in rows(data, tmp_path, "SELECT models, decks FROM col")[0])
    assert decks["1700000000001"]["name"] == "Deck <one>"
    assert [t["qfmt"] for t in models["1234567890123"]["tmpls"]] == ["{{Front}}", "{{#Extra}}{{Back}}{{/Extra}}"]
    assert [f["name"] for f in models["1234567890123"]["flds"]] == ["Front", "Back", "Extra"]
    assert rep.counts["cards"]["packages written"] == 1
    assert ('<a class="deck-package" href="apkg/d1.apkg" download>Fx download</a>') in out(store, "fx-cards.html")
    render(store)
    assert (store / "renderings/apkg/d1.apkg").read_bytes() == first


def test_card_names_its_sound_by_file_name(tmp_path):
    """@AC-cards-13. A field naming a clip's file name gets the clip's player, and is packaged as written with the clip under that name."""
    named = {"voices": MEDIA["voices"], "clips": [
        {**MEDIA["clips"][0], "file": "rec/take-one.mp3"}, {**MEDIA["clips"][1], "file": "rec/take-two.mp3"}]}
    packaged = {"decks": [{**DECKS["decks"][0], "package": True}]}
    notes = [note("n1", "one [sound:take-one.mp3]"), note("n2", "two [sound:c1]"), note("n3", "three [sound:take-two.mp3]")]
    store = make(tmp_path, notes, decks=packaged, media=named)
    rep = render(store)
    deck = out(store, "decks/d1.html")
    player = '<audio controls preload="none" src="../media/recorded/c1.mp3"></audio>'
    assert f'<div class="card front">one {player}</div>' in deck and f'<div class="card front">two {player}</div>' in deck
    assert (store / "renderings/media/recorded/c1.mp3").read_bytes() == b"sound of c1"
    assert 'data-note="n3"' not in deck and rep.counts["cards"]["notes whose sound isn't published, left out"] == 1
    z, data, listed = collection(store, "d1")
    assert listed == {"0": "take-one.mp3"} and z.read("0") == b"sound of c1"
    assert rows(data, tmp_path, "SELECT guid, sfld FROM notes ORDER BY guid") == [
        ("n1", "one [sound:take-one.mp3]"), ("n2", "two [sound:take-one.mp3]")]


def test_withdrawn_decks_leave_nothing(tmp_path):
    """@AC-cards-12. A package, a deck page and the cards page each leave the site when the store withdraws them."""
    packaged = {"decks": [{**DECKS["decks"][0], "package": True}]}
    store = make(tmp_path, [note("n1")], decks=packaged)
    render(store)
    out_dir = store / "renderings"
    assert (out_dir / "apkg/d1.apkg").is_file() and (out_dir / "decks/d1.html").is_file()
    (store / "cards/decks.yaml").write_text(yaml.safe_dump(DECKS), encoding="utf-8")
    assert render(store).removed == ["apkg/d1.apkg"]
    (store / "cards/decks.yaml").write_text(yaml.safe_dump({"decks": [{"id": "d1", "name": "Deck one"}]}), encoding="utf-8")
    rep = render(store)
    assert sorted(rep.removed) == ["decks/chapters.json", "decks/d1.html", "fx-cards.html"]
    (store / "cards/decks.yaml").write_text(yaml.safe_dump(packaged), encoding="utf-8")
    render(store)
    (store / "cards/decks.yaml").unlink()
    rep = render(store)
    assert sorted(rep.removed) == ["apkg/d1.apkg", "decks/chapters.json", "decks/d1.html", "fx-cards.html"]


def test_package_writer_touches_no_store():
    """@AC-cards-10. The package writer names no store path and no database helper."""
    code = (ROOT / "lectkit/deck_package.py").read_text(encoding="utf-8").split('"""', 2)[2]
    assert "lect.db" not in code and "from lectkit" not in code and "tempfile.TemporaryDirectory" in code
    assert len(deck_package.build({"id": 5, "name": "d"}, [{"id": 6, "name": "t", "fields": ["a"], "templates": [
        {"name": "x", "front": "{{a}}", "back": ""}]}], [], {})) > 100


def bad_notes(**change) -> dict:
    return {"type": "fx-basic", "tier": "fx-open", "notes": [{**note("n1"), **change}]}


@pytest.mark.parametrize("kw, needle", [
    (dict(decks="a: ["), "cards/decks.yaml: not valid YAML"),
    (dict(decks="- a\n"), "cards/decks.yaml: expected a mapping"),
    (dict(decks={"decks": "x"}), "cards/decks.yaml: decks must be a list"),
    (dict(decks={"decks": [{"id": "d 1", "name": "x"}]}), "each deck needs an id and a name"),
    (dict(decks={"decks": DECKS["decks"] + DECKS["decks"][:1]}), "the deck d1 is listed twice"),
    (dict(decks={"decks": [{"id": "d1", "name": "x", "unpublished_audio": "odd"}]}), "deck d1: unpublished_audio"),
    (dict(types={"types": [{"fields": ["a"]}]}), "cards/types.yaml: each type needs a name"),
    (dict(types={"types": [{"name": "t", "fields": ["a"], "templates": []}]}), "type t: it needs fields, and templates"),
    (dict(types={"types": [{"name": "t", "fields": ["a"], "templates": [{"name": "x", "front": "f"}]}]}), "type t: it needs"),
    (dict(notes=bad_notes(type="fx-none")), "note n1: cards/types.yaml has no such type"),
    (dict(notes=bad_notes(decks=["d9"])), "note n1: cards/decks.yaml has no such deck"),
    (dict(notes=bad_notes(fields={"Odd": "fx-secret-text"})), "note n1: its fields must be fields of its type"),
    (dict(notes=bad_notes(modified="soon")), "note n1: modified must be a date"),
    (dict(notes={"type": "fx-basic", "tier": "fx-open", "notes": [note("n1"), note("n1")]}), "each note needs an id of its own"),
])
def test_bad_card_sources_stop(tmp_path, kw, needle):
    """@AC-cards-11. A source the kit can't read stops with the file and the id, never a field's text."""
    args = {"notes": [note("n1")], **kw}
    if isinstance(args.get("decks"), str):
        store = make(tmp_path, args["notes"])
        (store / "cards/decks.yaml").write_text(args["decks"], encoding="utf-8")
    else:
        store = make(tmp_path, **args)
    with pytest.raises(site.RenderError, match=needle) as e:
        render(store)
    assert "fx-secret-text" not in str(e.value)
