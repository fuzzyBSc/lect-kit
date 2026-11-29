"""Tests for lectkit.media on an abstract fixture store (tier fx-open). The voices, clips,
texts and the bytes standing in for sound are made up."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import media, pipeline, site  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402

pytestmark = pytest.mark.usefixtures("kit_schemas")

T1 = "CREATE TABLE t1 (v TEXT, tier TEXT NOT NULL);"
WORDING = "file: fx-heard.html\ntitle: Fx recordings\n"
MADE = "synthesised_heading: Fx made sounds\nsynthesised_note: Fx these are synthesised.\n"
VOICES = [{"id": "v1", "name": "Voice One", "publish": True}, {"id": "v2", "name": "Voice Two"}]


def clip(cid: str, **more) -> dict:
    return {"id": cid, "file": f"rec/{cid}.mp3", "kind": "recorded", "voice": "v1", "tier": "fx-open",
            "text": f"fxtext-{cid}", **more}


def made(cid: str, **more) -> dict:
    return {"id": cid, "file": f"made/{cid}.wav", "kind": "synthesised", "engine": "fx-engine",
            "tier": "fx-open", "text": f"fxtext-{cid}", **more}


def make(tmp_path: Path, clips: list[dict] | None, wording: str = WORDING, voices=VOICES,
         absent: tuple[str, ...] = ()) -> Path:
    store = tmp_path / "fx-open"
    (store / "render/pages").mkdir(parents=True)
    (store / "render/pages/recordings.yaml").write_text(wording, encoding="utf-8")
    manifest(store, clips, voices, absent)
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [Stage("one", T1, lambda ctx: None)])
    return store


def manifest(store: Path, clips, voices=VOICES, absent: tuple[str, ...] = ()) -> None:
    if clips is None:
        return
    (store / "media").mkdir(exist_ok=True)
    (store / "media/manifest.yaml").write_text(yaml.safe_dump({"voices": voices, "clips": clips}),
                                               encoding="utf-8")
    for c in clips:
        f = store / "media" / c["file"]
        f.parent.mkdir(parents=True, exist_ok=True)
        if c["id"] not in absent:
            f.write_bytes(f"sound of {c['id']}".encode())


def render(store: Path) -> site.RenderReport:
    return site.render(store, [media.PAGE])


def test_no_manifest_no_clip(tmp_path):
    """@AC-media-1. With no manifest the page is not written and the site has no media folder."""
    store = make(tmp_path, None)
    rep = render(store)
    assert rep.unwritten == ["recordings"] and not (store / "renderings/media").exists()
    assert rep.counts["recordings"]["stores with no clip in a media manifest"] == 1


def test_recorded_clip_is_published(tmp_path):
    """@AC-media-2. A publishable voice's clip in the audience's tier is copied and listed with a player."""
    store = make(tmp_path, [clip("c1", gloss="fx <gloss>", lect="fx-a")])
    rep = render(store)
    assert (store / "renderings/media/recorded/c1.mp3").read_bytes() == b"sound of c1"
    text = (store / "renderings/fx-heard.html").read_text(encoding="utf-8")
    assert ('<section class="voice" id="voice-v1"><h2>Voice One</h2>\n<ul class="clips"><li id="clip-c1">'
            '<span class="w" lang="fx-a">fxtext-c1</span> <span class="clip-gloss">fx &lt;gloss&gt;</span> '
            '<audio controls preload="none" src="media/recorded/c1.mp3"></audio></li>') in text
    assert rep.counts["recordings"]["clips published"] == 1 and "synthesised" not in text
    render(store)                                  # a second render leaves the copy as it is
    assert (store / "renderings/media/recorded/c1.mp3").read_bytes() == b"sound of c1"


def test_clips_held_back_stay_in_the_store(tmp_path):
    """@AC-media-3. A voice not marked, a withheld clip, another tier and a missing file: none is copied, each is counted."""
    store = make(tmp_path, [clip("c2", voice="v2"), clip("c3", withheld=True), clip("c4", tier="fx-closed"),
                            clip("c5")], absent=("c5",))
    rep = render(store)
    assert rep.unwritten == ["recordings"] and not (store / "renderings/media").exists()
    counts = rep.counts["recordings"]
    assert counts["clips held back: of a voice not marked as publishable"] == 1
    assert counts["clips held back: withheld"] == 1
    assert counts["clips held back: of a tier this audience doesn't read"] == 1
    assert counts["clips held back: whose file isn't held"] == 1 and "clips published" not in counts
    lib = media.Library(store, {"fx-open"})
    assert lib.url("c2") is None and lib.url("nothing") is None


def test_synthesised_clips_are_apart_and_say_so(tmp_path):
    """@AC-media-4. A synthesised clip goes to its own folder and section, under the store's statement."""
    store = make(tmp_path, [clip("c1"), made("s1")], WORDING + MADE)
    render(store)
    assert (store / "renderings/media/synthesised/s1.wav").is_file()
    assert sorted(p.name for p in (store / "renderings/media/recorded").iterdir()) == ["c1.mp3"]
    text = (store / "renderings/fx-heard.html").read_text(encoding="utf-8")
    assert ('<section class="made" id="synthesised"><h2>Fx made sounds</h2>\n'
            '<p class="note">Fx these are synthesised.</p>') in text
    assert text.index('id="clip-c1"') < text.index('id="synthesised"') < text.index('id="clip-s1"')
    (store / "render/pages/recordings.yaml").write_text(WORDING, encoding="utf-8")
    with pytest.raises(site.RenderError, match="page recordings: its wording needs 'synthesised_heading'"):
        render(store)


@pytest.mark.parametrize("clips, voices, needle", [
    ([clip("c1", voice=None)], VOICES, "clip c1: a recording names one of the manifest's voices"),
    ([clip("c1", voice="v9")], VOICES, "clip c1: a recording names"),
    ([made("s1", voice="v1")], VOICES, "clip s1: a synthesised clip names what made it, and no voice"),
    ([made("s1", engine=None)], VOICES, "clip s1: a synthesised clip names"),
    ([clip("c1", tier=None)], VOICES, "clip c1: it needs tier"),
    ([clip("c1", text=" ")], VOICES, "clip c1: it needs text"),
    ([clip("c1", kind="odd")], VOICES, "clip c1: its kind is one of"),
    ([clip("c1"), clip("c1")], VOICES, "clip c1: its id is used twice"),
    ([clip("c1", file="../c1.mp3")], VOICES, "clip c1: its file must be an audio file under media/"),
    ([clip("c1", file="rec/c1.txt")], VOICES, "clip c1: its file must be"),
    ([clip("c1"), made("s1", file="rec/s1.wav")], VOICES, "clip s1: recorded and synthesised files can't share"),
    ([{"file": "x.mp3"}], VOICES, "each clip needs an id"),
    ([clip("c1")], [{"id": "v1"}], "each voice needs an id and a name"),
    ([clip("c1")], VOICES + VOICES[:1], "the voice v1 is listed twice"),
])
def test_untrusted_manifest_stops(tmp_path, clips, voices, needle):
    """@AC-media-5. A manifest the kit can't trust stops with the clip's id and never its text."""
    store = tmp_path / "fx-open"
    store.mkdir()
    (store / "media").mkdir()
    (store / "media/manifest.yaml").write_text(yaml.safe_dump({"voices": voices, "clips": clips}), encoding="utf-8")
    with pytest.raises(site.RenderError, match=needle) as e:
        media.Library(store, {"fx-open"})
    assert "fxtext" not in str(e.value) and str(e.value).startswith("media/manifest.yaml: ")


@pytest.mark.parametrize("text, needle", [("a: [", "not valid YAML"), ("odd: 1\n", "expected a mapping")])
def test_unreadable_manifest_stops(tmp_path, text, needle):
    """@AC-media-5. A manifest that isn't YAML, or holds another key, stops the render."""
    (tmp_path / "media").mkdir()
    (tmp_path / "media/manifest.yaml").write_text(text, encoding="utf-8")
    with pytest.raises(site.RenderError, match=needle):
        media.Library(tmp_path, set())


def test_clip_is_named_by_id_or_file_name(tmp_path):
    """@AC-media-12. A clip's id and its file's name both find it; no other spelling does, and a held-back clip has no path under either."""
    store = tmp_path / "fx-open"
    store.mkdir()
    manifest(store, [clip("c1", file="rec/take-one.mp3"), clip("c2", file="rec/take-two.mp3", voice="v2")])
    lib = media.Library(store, {"fx-open"})
    assert lib.url("c1") == lib.url("take-one.mp3") == "media/recorded/c1.mp3"
    assert lib.find("take-one.mp3") is lib.clips["c1"] and lib.clips["c1"].name == "take-one.mp3"
    assert [lib.url(x) for x in ("fx-none", "fx-none.mp3", "rec/take-one.mp3", "take-one")] == [None] * 4
    assert lib.find("take-two.mp3") is lib.clips["c2"] and lib.url("c2") is None and lib.url("take-two.mp3") is None


def test_two_clips_cannot_share_a_name(tmp_path):
    """@AC-media-13. Two clips whose files have one name stop the read, naming the name and both ids, never a text."""
    store = tmp_path / "fx-open"
    store.mkdir()
    manifest(store, [clip("c1", file="rec/same.mp3"), clip("c2", file="rec-more/same.mp3")])
    with pytest.raises(site.RenderError, match="clip c2: the name same.mp3 is clip c1's as well") as e:
        media.Library(store, {"fx-open"})
    assert "fxtext" not in str(e.value) and str(e.value).startswith("media/manifest.yaml: ")


def test_clip_no_longer_allowed_is_removed(tmp_path):
    """@AC-media-6. When the voice stops being publishable the file leaves the site, and that is counted."""
    store = make(tmp_path, [clip("c1")])
    render(store)
    assert (store / "renderings/media/recorded/c1.mp3").is_file()
    manifest(store, [clip("c1")], [{"id": "v1", "name": "Voice One", "publish": False}])
    manifest(store, [clip("c1"), clip("c2")], [{"id": "v1", "name": "Voice One", "publish": True}])
    render(store)
    manifest(store, [clip("c1", withheld=True), clip("c2")])
    rep = render(store)
    assert not (store / "renderings/media/recorded/c1.mp3").exists()
    assert (store / "renderings/media/recorded/c2.mp3").is_file()
    assert rep.removed == ["media/recorded/c1.mp3"]


def test_withdrawn_clips_leave_nothing(tmp_path):
    """@AC-media-11. With every clip held back, or no manifest, the clips, the list and the page go."""
    store = make(tmp_path, [clip("c1"), made("s1")], WORDING + MADE)
    render(store)
    site_dir = store / "renderings"
    assert (site_dir / "media/clips.json").is_file() and (site_dir / "fx-heard.html").is_file()
    manifest(store, [clip("c1", withheld=True), made("s1", withheld=True)])
    rep = render(store)
    assert sorted(rep.removed) == ["fx-heard.html", "media/recorded/c1.mp3", "media/synthesised/s1.wav"]
    assert not (site_dir / "fx-heard.html").exists()
    manifest(store, [clip("c1"), made("s1")])
    render(store)
    (store / "media/manifest.yaml").unlink()
    rep = render(store)
    assert "media/recorded/c1.mp3" in rep.removed and not list(site_dir.rglob("*.mp3"))


def test_clips_are_listed_for_scripts(tmp_path):
    """@AC-media-7. clips.json names each published clip and no held-back one."""
    store = make(tmp_path, [clip("c1"), clip("c2", voice="v2"), made("s1")], WORDING + MADE)
    render(store)
    doc = json.loads((store / "renderings/media/clips.json").read_text(encoding="utf-8"))
    assert doc == {"clips": [
        {"id": "c1", "file": "media/recorded/c1.mp3", "kind": "recorded", "text": "fxtext-c1", "voice": "Voice One"},
        {"id": "s1", "file": "media/synthesised/s1.wav", "kind": "synthesised", "text": "fxtext-s1",
         "engine": "fx-engine"}]}


def test_check_finds_audio_no_row_allows(tmp_path):
    """@AC-media-8. An audio file that is no published clip's is an error; a clean site has no finding."""
    store = make(tmp_path, [clip("c1"), made("s1")], WORDING + MADE)
    render(store)
    assert media.check(store) == []
    out = store / "renderings"
    (out / "decks").mkdir()
    (out / "decks/stray.OGG").write_bytes(b"something else")
    (out / "decks/notes.txt").write_text("not audio", encoding="utf-8")
    found = media.check(store)
    assert [(f.level, f.path) for f in found] == [("ERROR", "decks/stray.OGG")]
    assert "no row of the media manifest allows" in found[0].message


def test_check_finds_a_clip_in_the_wrong_place(tmp_path):
    """@AC-media-9. A held-back clip under another name, a synthesised clip among recordings, and a swapped file are errors."""
    store = make(tmp_path, [clip("c1"), clip("c2", voice="v2"), made("s1")], WORDING + MADE)
    render(store)
    out = store / "renderings"
    (out / "copy.mp3").write_bytes(b"sound of c2")
    (out / "media/recorded/extra.wav").write_bytes(b"sound of s1")
    (out / "media/recorded/c1.mp3").write_bytes(b"swapped")
    found = {f.path: f.message for f in media.check(store)}
    assert found == {
        "copy.mp3": "is a clip the media manifest holds back from this site",
        "media/recorded/extra.wav": "is a synthesised clip in the folder of recorded clips",
        "media/recorded/c1.mp3": "isn't the file its clip of the media manifest names"}
    assert not any("fxtext" in str(f) for f in media.check(store))


def test_check_needs_a_site_and_a_database(tmp_path):
    """@AC-media-10. With nothing rendered, or no database, the check stops and says so."""
    store = make(tmp_path, [clip("c1")])
    with pytest.raises(site.RenderError, match="nothing is rendered yet"):
        media.check(store)
    render(store)
    (store / "data/lect.db").unlink()
    with pytest.raises(site.RenderError, match="no database"):
        media.check(store)
