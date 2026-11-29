"""Tests for the site shell, on made-up rendered pages and wording."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import pipeline, shell, site  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402

PAGE = ("<!DOCTYPE html>\n<html lang=\"en\"><head><title>{t}</title><style>\n/* a note */\n"
        "p  {{ margin : 0 ; }}\n.a {{ width: calc(1px + 2px); }}\n</style></head>\n"
        "<body class=\"fx\"><main>\n<p>{t}</p>\n<script>\n/* a note */\nvar a = 1; /* kept */\n</script>\n"
        "<script type=\"fx/data\">/* left */</script>\n</main></body></html>\n")
CONF = {
    "header": {
        "home": {"text": "FX", "label": "Fx home", "href": "index.html"},
        "menu": "Fx menu",
        "navigation": [{"key": "read", "text": "Fx read", "href": "one.html"},
                {"key": "more", "text": "Fx <more>", "href": "index.html#more", "small_only": True},
                {"text": "Fx keyless", "href": "two.html"}],
        "sections": [{"match": "sub/*", "navigation": "read", "crumb": {"text": "Fx up", "href": "one.html"}},
                     {"match": "two.html", "navigation": "more"}],
        "skip": ["skipped.html"],
    },
    "landing": {
        "file": "index.html", "title": "Fx <site>", "heading": "Fx heading", "intro": ["Fx intro."],
        "groups": [
            {"key": "fx-first", "heading": "Fx group", "blurb": "Fx blurb", "pages": [
                {"file": "one.html", "title": "Fx one", "purpose": "For <reading>."},
                {"file": "gone.html", "title": "Fx gone", "purpose": "Not rendered."},
                {"file": "one.html#part", "title": "Fx part", "purpose": "A place in a page."}]},
            {"heading": "Fx empty group", "pages": [{"file": "gone-too.html", "title": "x"}]}],
        "other": {"heading": "Fx other"}, "unlisted": ["skipped.html"], "footer": "Fx footer.",
    },
    "minify": True,
    "offline": {
        "name": "Fx site", "short_name": "FX", "description": "Fx described", "theme": "#123456",
        "cache": "fx", "icon": {"text": "FX", "foreground": "#fff", "background": "#123456"},
        "icons": [{"file": "icons/fx.png", "sizes": "192x192", "purpose": "maskable"}, {"file": "icons/fx2.svg"}],
        "page": {"file": "offline.html", "title": "Fx offline", "intro": ["Fx keep it."], "save": "Fx save",
                 "remove": "Fx remove", "saving": "Fx saving {n}", "saved": "Fx saved {n}",
                 "removed": "Fx removed", "failed": "Fx failed"},
        "packs": [{"id": "sub", "label": "Fx sub", "description": "The folder", "match": ["sub/*"]},
                  {"id": "core", "label": "Fx core", "always": True}, "not-a-pack"],
        "exclude": ["skipped.html"],
    },
}


def make(tmp_path: Path, conf: object = CONF, prefix: str = "") -> tuple[Path, Path]:
    store = tmp_path / "fx-open"
    out = store / "renderings" / prefix
    for rel in ("one.html", "two.html", "skipped.html", "sub/three.html"):
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text(PAGE.format(t=rel), encoding="utf-8")
    (out / "sub/fragment.html").write_text("<section><p>fx</p></section>\n", encoding="utf-8")
    (out / "assets").mkdir()
    (out / "assets/old.html").write_text(PAGE.format(t="asset"), encoding="utf-8")
    (out / "assets/fx.css").write_text("/* a note */\na  { b : c ; }\n", encoding="utf-8")
    (out / "assets/fx.js").write_text("/* a note */\nvar b = 2;\n", encoding="utf-8")
    (store / "render/icons").mkdir(parents=True)
    (store / "render/icons/fx.png").write_bytes(b"fx-png")
    (store / "render/icons/fx2.svg").write_text("<svg/>", encoding="utf-8")
    if prefix:
        (store / "render/site.yaml").write_text(f"prefix: {prefix}\nlanguage: ja\n", encoding="utf-8")
    if conf is not None:
        (store / "render/shell.yaml").write_text(
            conf if isinstance(conf, str) else yaml.safe_dump(conf), encoding="utf-8")
    return store, out


def read(out: Path, rel: str) -> str:
    return (out / rel).read_text(encoding="utf-8")


def only(*steps: str) -> dict:
    return {k: v for k, v in CONF.items() if k in steps}


def test_header_on_every_reading_page(tmp_path):
    """@AC-site_shell-1. The header follows the body tag, with links from where the page is and its section marked."""
    store, out = make(tmp_path, only("header"))
    rep = shell.apply(store)
    one, three, two = read(out, "one.html"), read(out, "sub/three.html"), read(out, "two.html")
    assert '<body class="fx">\n<!-- lectkit-site-header --><div class="lectkit-site" role="navigation" aria-label="Fx home">' in one
    assert ('<button type="button" class="lectkit-menu" aria-expanded="false" aria-label="Fx menu">&#9776;</button>'
            '<a class="lectkit-home" href="index.html">FX</a><ul class="lectkit-links"><li><a href="one.html">Fx read</a></li>'
            '<li class="lectkit-small"><a href="index.html#more">Fx &lt;more&gt;</a></li>'
            '<li><a href="two.html">Fx keyless</a></li></ul></div></div><!-- /lectkit-site-header -->') in one
    assert '<a class="lectkit-home" href="../index.html">FX</a>' in three
    assert '<li><a href="../one.html" aria-current="page">Fx read</a></li>' in three
    assert '<div class="lectkit-crumb"><a href="../one.html">&lsaquo; Fx up</a></div></div><!-- /lectkit-site-header -->' in three
    assert '<a href="index.html#more" aria-current="page">' in two and "lectkit-crumb" not in two
    assert ('<!-- lectkit-site-head --><link rel="stylesheet" href="../assets/site_header.css">'
            '<script src="../assets/site_header.js" defer></script><!-- /lectkit-site-head -->\n</head>') in three
    assert ".lectkit-site" in read(out, "assets/site_header.css") and "lectkit-open" in read(out, "assets/site_header.js")
    assert rep.did == [("header", "3 page(s)")]


def test_other_pages_are_left_alone_and_a_second_run_changes_nothing(tmp_path):
    """@AC-site_shell-2. Skipped pages, fragments and assets keep their bytes; a second run adds nothing."""
    store, out = make(tmp_path, only("header"))
    before = {rel: read(out, rel) for rel in ("skipped.html", "sub/fragment.html", "assets/old.html")}
    shell.apply(store)
    first = read(out, "one.html")
    shell.apply(store)
    assert {rel: read(out, rel) for rel in before} == before
    assert read(out, "one.html") == first and first.count("lectkit-site-header -->") == 2
    assert first.count("lectkit-site-head -->") == 2


def test_landing_page(tmp_path):
    """@AC-site_shell-3. The home page lists rendered pages by group, drops the others and counts both kinds."""
    store, out = make(tmp_path, only("landing"), prefix="fxsite")
    rep = shell.apply(store)
    text = read(out, "index.html")
    assert '<html lang="ja">' in text and "<title>Fx &lt;site&gt;</title>" in text
    assert "<h1>Fx heading</h1>\n<p>Fx intro.</p>\n" in text
    assert ('<section class="group" id="fx-first"><h2>Fx group</h2>\n<p>Fx blurb</p>\n<ul class="pages">\n'
            '<li><a href="one.html">Fx one</a><span>For &lt;reading&gt;.</span></li>\n'
            '<li><a href="one.html#part">Fx part</a><span>A place in a page.</span></li>\n</ul></section>') in text
    assert "Fx gone" not in text and "Fx empty group" not in text
    assert ('<section class="group"><h2>Fx other</h2>\n<ul class="pages">\n'
            '<li><a href="two.html">two</a></li>\n</ul></section>') in text
    assert "<footer><p>Fx footer.</p>\n</footer>" in text and "skipped" not in text
    assert rep.counts == {"landing: listed pages that weren't rendered": 2,
                          "landing: rendered pages no group lists": 1}
    assert rep.did == [("landing", "index.html")]


def test_landing_page_with_little_said(tmp_path):
    """@AC-site_shell-3. With no heading the title heads the page; with no place for other pages they are only counted."""
    store, out = make(tmp_path, {"landing": {"title": "Fx title"}})
    rep = shell.apply(store)
    text = read(out, "index.html")
    assert "<h1>Fx title</h1>" in text and "<section" not in text and "<footer" not in text
    assert rep.counts["landing: rendered pages no group lists"] == 3


def test_minify(tmp_path):
    """@AC-site_shell-4. Bare style and script elements and asset files get smaller; nothing else changes."""
    store, out = make(tmp_path, only("minify"))
    (out / "assets/small.css").write_text("a{b:c}", encoding="utf-8")
    rep = shell.apply(store)
    one = read(out, "one.html")
    assert "<style>p{margin:0}.a{width:calc(1px + 2px)}</style>" in one
    assert "<script>\nvar a = 1; /* kept */\n</script>" in one
    assert '<script type="fx/data">/* left */</script>' in one
    assert read(out, "assets/fx.css") == "a{b:c}" and read(out, "assets/fx.js") == "var b = 2;\n"
    assert read(out, "assets/small.css") == "a{b:c}"
    assert rep.did[0][0] == "minify" and rep.did[0][1].endswith("character(s) fewer")
    assert shell.apply(store).did == [("minify", "0 character(s) fewer")]


def test_site_can_be_installed(tmp_path):
    """@AC-site_shell-5. The manifest, the icons, and the head links of each reading page."""
    store, out = make(tmp_path, only("offline"))
    shell.apply(store)
    assert json.loads(read(out, "manifest.webmanifest")) == {
        "name": "Fx site", "short_name": "FX", "description": "Fx described", "start_url": "./index.html",
        "scope": "./", "display": "standalone", "background_color": "#ffffff", "theme_color": "#123456",
        "icons": [{"src": "icons/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"},
                  {"src": "icons/fx.png", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
                  {"src": "icons/fx2.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}]}
    icon = read(out, "icons/icon.svg")
    assert 'fill="#123456"/>' in icon and 'fill="#fff">FX</text>' in icon
    assert (out / "icons/fx.png").read_bytes() == b"fx-png"
    three = read(out, "sub/three.html")
    assert ('<!-- lectkit-site-head --><link rel="manifest" href="../manifest.webmanifest">'
            '<meta name="theme-color" content="#123456"><script src="../assets/offline.js" defer></script>'
            '<!-- /lectkit-site-head -->') in three
    assert "lectkit-site-header" not in three and "serviceWorker" in read(out, "assets/offline.js")


def test_offline_defaults_and_a_missing_icon(tmp_path):
    """@AC-site_shell-5. Colours and names not given fall back; an icon file that isn't there stops the run."""
    store, out = make(tmp_path, {"offline": {"name": "Fx"}})
    rep = shell.apply(store)
    m = json.loads(read(out, "manifest.webmanifest"))
    assert m["theme_color"] == "#444444" and 'fill="#444"' in read(out, "icons/icon.svg")
    assert not (out / "offline.html").exists() and 'content="#444444"' in read(out, "one.html")
    assert rep.counts["offline: files in no pack"] > 0 and '"__CACHE__' not in read(out, "sw.js")
    (store / "render/shell.yaml").write_text("offline: {icons: [{file: icons/none.png}]}\n", encoding="utf-8")
    with pytest.raises(site.RenderError, match="render/icons/none.png isn't there"):
        shell.apply(store)


def test_packs(tmp_path):
    """@AC-site_shell-6. Each file is in the first pack that fits; the version follows the files."""
    store, out = make(tmp_path, only("offline"))
    shell.apply(store)
    data = json.loads(read(out, "offline/packs.json"))
    sub, core = data["packs"]
    assert (sub["id"], sub["label"], sub["description"], sub["always"]) == ("sub", "Fx sub", "The folder", False)
    assert sorted(sub["files"]) == ["sub/fragment.html", "sub/three.html"]
    assert sub["bytes"] == sum((out / f).stat().st_size for f in sub["files"]) and len(sub["files"]["sub/three.html"]) == 12
    assert core["always"] is True and {"one.html", "offline.html", "manifest.webmanifest", "icons/icon.svg",
                                       "assets/offline.js"} <= set(core["files"])
    assert not {"skipped.html", "sw.js", "offline/packs.json"} & set(core["files"])
    shell.apply(store)
    assert json.loads(read(out, "offline/packs.json"))["version"] == data["version"]
    (out / "one.html").write_text(read(out, "one.html") + "<!-- changed -->", encoding="utf-8")
    shell.apply(store)
    assert json.loads(read(out, "offline/packs.json"))["version"] != data["version"]


def test_service_worker_and_offline_page(tmp_path):
    """@AC-site_shell-7. The worker carries the cache name, version and first files; the offline page its wording."""
    store, out = make(tmp_path, only("offline", "header"))
    rep = shell.apply(store)
    sw = read(out, "sw.js")
    version = json.loads(read(out, "offline/packs.json"))["version"]
    assert 'var CACHE = "fx-pages";' in sw and f'var VERSION = "{version}";' in sw
    assert ('var SHELL = ["index.html", "offline.html", "assets/offline.js", "manifest.webmanifest", '
            '"offline/packs.json"];') in sw and 'var OFFLINE = "offline.html";' in sw
    page = read(out, "offline.html")
    assert "<h1>Fx offline</h1>\n<p>Fx keep it.</p>" in page and "lectkit-site-header" in page
    assert ('<div id="lectkit-offline" data-cache="fx" data-saving="Fx saving {n}" data-saved="Fx saved {n}" '
            'data-removed="Fx removed" data-failed="Fx failed">') in page
    assert '<button type="button" class="lectkit-save">Fx save</button>' in page
    assert ("offline", "offline.html") in rep.did and rep.did[-1][1].startswith("manifest, service worker and 2 pack(s)")


def test_a_store_chooses_its_shell(tmp_path):
    """@AC-site_shell-8. No shell file: nothing changes. A file the kit can't use stops with an error."""
    store, out = make(tmp_path, None)
    before = read(out, "one.html")
    rep = shell.apply(store)
    assert rep.did == [] and read(out, "one.html") == before and not (out / "index.html").exists()
    for text, needle in (("- a\n", "render/shell.yaml must be a mapping"),
                         ("a: [\n", "render/shell.yaml is not valid YAML"),
                         ("fx-step: {}\n", r"names a section the kit doesn't have \(fx-step\)")):
        (store / "render/shell.yaml").write_text(text, encoding="utf-8")
        with pytest.raises(site.RenderError, match=needle):
            shell.apply(store)
    (store / "render/shell.yaml").write_text("minify: true\n", encoding="utf-8")
    assert [s for s, _ in shell.apply(store).did] == ["minify"]
    bare = tmp_path / "bare"
    (bare / "render").mkdir(parents=True)
    (bare / "render/shell.yaml").write_text("minify: true\n", encoding="utf-8")
    with pytest.raises(site.RenderError, match="nothing is rendered yet"):
        shell.apply(bare)


def test_render_command_applies_the_shell(tmp_path):
    """@AC-site_shell-9. The render command writes the pages, applies the shell and prints what each step did."""
    store = tmp_path / "fx-open"
    (store / "render/pages").mkdir(parents=True)
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [Stage("one", "CREATE TABLE t1 (v TEXT, tier TEXT NOT NULL);", lambda ctx: None)])
    (store / "render/shell.yaml").write_text(yaml.safe_dump(
        {"landing": {"title": "Fx title", "groups": [{"heading": "g", "pages": [{"file": "gone.html"}]}]},
         "header": {"home": {"text": "FX", "href": "index.html"}}}), encoding="utf-8")
    (store / "renderings").mkdir()
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "render.py"), "--store", str(store)],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert "[SHELL] landing: index.html\n[SHELL] header: 1 page(s)\n" in r.stdout
    assert "[COUNT] shell: landing: listed pages that weren't rendered: 1" in r.stdout
    assert "lectkit-site-header" in (store / "renderings/index.html").read_text(encoding="utf-8")


def test_steps_a_store_asks_for_with_their_own_files(tmp_path, monkeypatch):
    """@AC-site_shell-10. A step with its own file runs with no shell file, after the header and
    before the pages are made smaller."""
    from lectkit import sound
    store, out = make(tmp_path, conf=None)
    ran = []
    monkeypatch.setattr(sound, "load_config", lambda s: {})
    monkeypatch.setattr(sound, "apply", lambda s, o, rep: ran.append((s, o)) or rep.did.append(("sound", "ran")))
    assert shell.apply(store).did == [("sound", "ran")] and ran == [(store, out)]
    store2, out2 = make(tmp_path / "two", conf={"header": {"home": {"text": "Fx", "href": "index.html"}},
                                                "minify": True})
    assert [step for step, _ in shell.apply(store2).did] == ["header", "sound", "minify"]


# --- search, the edition chooser, the walkthrough and PNG icons -----------------------------

SEARCH = {"index": "fx-dict/index.json", "link": "dict.html#{id}", "label": "Fx find", "placeholder": "Fx type",
          "loading": "Fx loading", "none": "Fx nothing", "failed": "Fx failed", "maximum": 3, "title": "fx_title",
          "search": ["fx_other", "fx_gloss"], "show": ["fx_gloss", "fx_where"], "fold": [["[-.]", ""], ["(", "x"]]}
INDEX = [{"id": "e1", "fx_title": "te-ko", "fx_gloss": "Gloss one", "fx_where": "[A]"},
         {"id": "e 2", "fx_title": "moteko", "fx_other": ["te.kos", {"form": "sss"}], "fx_gloss": "Gloss two"},
         {"id": "e3", "fx_title": "tekom", "fx_gloss": "teko gloss"},
         {"id": "e4", "fx_title": "pokos", "fx_gloss": "has teko inside"},
         {"id": "e5", "fx_title": "ketes", "fx_gloss": "also teko"}]
GUIDES = {"families": [{"name": "fx-dict", "kind": "dictionary"}, "fx-text", {"name": "fx-course", "kind": "chapters", "editions": [
    {"code": "ea", "suffix": "_ea", "folder": "ea", "contents": "toc_ea"},
    {"code": "eb", "suffix": "_eb", "contents": "toc_eb"}, {"code": "ec", "contents": "toc_ec"}]}]}
EDITIONS = {"family": "fx-course", "label": "Fx edition", "key": "fx.edition", "navigation": "read"}


def course(tmp_path: Path, conf: dict, walk: dict | None = None) -> tuple[Path, Path]:
    """A site with two editions' contents pages and chapters, and a list of entries."""
    store, out = make(tmp_path, conf)
    link = '<p><a href="{0}">x</a></p>'
    for rel, body in {
            "toc_ea.html": link.format("ea/c1_ea.html") + link.format("ea/c2_ea.html") + link.format("ea/gone.html"),
            "toc_eb.html": link.format("eb/c1_eb.html"), "ea/c1_ea.html": "fx plain", "ea/c2_ea.html": "fx-marker here",
            "eb/c1_eb.html": "fx-marker too", "dict.html": '<p data-edition="ea">A</p><p data-edition="eb">B</p>'}.items():
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text(PAGE.format(t=rel).replace("</body>", body + "</body>"), encoding="utf-8")
    (out / "fx-dict").mkdir()
    (out / "fx-dict/index.json").write_text(json.dumps(INDEX), encoding="utf-8")
    (store / "render/guides.yaml").write_text(yaml.safe_dump(GUIDES), encoding="utf-8")
    (store / "render/pages").mkdir()
    (store / "render/pages/fx-course.yaml").write_text("edition_labels: {ea: Fx A}\n", encoding="utf-8")
    if walk is not None:
        (store / "render/walkthrough.yaml").write_text(yaml.safe_dump(walk), encoding="utf-8")
    return store, out


def test_landing_search_box(tmp_path):
    """@AC-site_shell-11. The mount with the rule's fields and words, the script, no entry in the page; no box and a count where the site has no index."""
    store, out = course(tmp_path, {"landing": {**CONF["landing"], "search": SEARCH}})
    shell.apply(store)
    page = read(out, "index.html")
    assert ('<div class="lectkit-search" data-index="fx-dict/index.json" data-link="dict.html#{id}" data-loading="Fx loading" '
            'data-none="Fx nothing" data-failed="Fx failed" data-title="fx_title" '
            'data-search="[&quot;fx_other&quot;, &quot;fx_gloss&quot;]"') in page
    assert 'data-max="3"><label for="lectkit-query">Fx find</label><input id="lectkit-query" type="search" autocomplete="off" placeholder="Fx type">' in page
    assert '<script src="assets/lk_search.js" defer></script>' in page and "Gloss one" not in page
    assert read(out, "assets/lk_search.js") == (shell.ASSETS / "lk_search.js").read_text(encoding="utf-8")
    (out / "fx-dict/index.json").unlink()
    rep = shell.apply(store)
    assert 'class="lectkit-search"' not in read(out, "index.html")
    assert rep.counts["landing: search left out: the site has no such index"] == 1


def _playwright() -> bool:
    import shutil
    return shutil.which("node") is not None and subprocess.run(
        ["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


browser = pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")


def drive(out: Path, page: str, steps: list, refuse: bool = False) -> dict:
    done = subprocess.run(["node", str(ROOT / "tests/js/shell_browser.js"), str(out), page, "fx.edition",
                           json.dumps(steps)] + (["refuse"] if refuse else []),
                          capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert got["errors"] == []
    return got


@browser
def test_a_reader_searches(tmp_path):
    """@AC-site_shell-12. In a browser: the index fetched once and only when used, ranked results with their shown fields and links, folding, the words for nothing found, nothing kept."""
    store, out = course(tmp_path, {"landing": {**CONF["landing"], "search": SEARCH}})
    shell.apply(store)
    got = drive(out, "index.html", [{"focus": "#lectkit-query"}, {"fill": "#lectkit-query", "value": "TEKO"}, {"fill": "#lectkit-query", "value": "tek-os"},
                                    {"fill": "#lectkit-query", "value": "fx-none"}, {"fill": "#lectkit-query", "value": ""}])
    snaps = got["snaps"]
    assert got["fetched"] == ["/fx-dict/index.json"] and snaps[0]["results"] == []
    assert snaps[2]["results"] == [["te-ko", "dict.html#e1", "Gloss one", "[A]"], ["tekom", "dict.html#e3", "teko gloss"],
                                   ["moteko", "dict.html#e%202", "Gloss two"]]       # the title, a title starting with it, then the rest, three at most
    assert snaps[3]["results"] == [["moteko", "dict.html#e%202", "Gloss two"]]         # folded on both sides
    assert (snaps[4]["results"], snaps[4]["status"]) == ([], "Fx nothing") and snaps[5]["results"] == []
    assert {s["kept"] for s in snaps} == {None}
    (out / "fx-dict/index.json").unlink()
    gone = drive(out, "index.html", [{"fill": "#lectkit-query", "value": "teko"}])
    assert gone["snaps"][1]["status"] == "Fx failed" and gone["snaps"][1]["results"] == []


def test_header_offers_editions(tmp_path):
    """@AC-site_shell-13. A chooser of the editions with a contents page, by the family's labels; a page's own edition and chapter; the nav item that follows; none for an unknown family or no contents page."""
    store, out = course(tmp_path, {"header": {**CONF["header"], "editions": EDITIONS}})
    shell.apply(store)
    one = read(out, "one.html")
    assert ('<li class="lectkit-edition"><select aria-label="Fx edition" data-key="fx.edition" data-up="" data-here="" data-page="">'
            '<option value="">Fx edition</option>'
            '<option value="ea" data-contents="toc_ea.html" data-folder="ea" data-suffix="_ea">Fx A</option>'
            '<option value="eb" data-contents="toc_eb.html" data-folder="eb" data-suffix="_eb">eb</option></select></li>') in one
    assert '<a href="one.html" data-lectkit-edition-link>Fx read</a>' in one and one.count("data-lectkit-edition-link") == 1
    chapter = read(out, "ea/c2_ea.html")
    assert 'data-up="../" data-here="ea" data-page="c2"' in chapter and 'data-contents="../toc_eb.html"' in chapter
    assert 'data-here="eb" data-page=""' in read(out, "toc_eb.html")
    assert "lectkit-edition" in read(out, "assets/site_header.css") and "data-lectkit-edition" in read(out, "assets/site_header.js")
    for change in ({"family": "fx-none"}, {"family": "fx-dict"}):
        other, there = course(tmp_path / change["family"], {"header": {**CONF["header"], "editions": {**EDITIONS, **change}}})
        shell.apply(other)
        assert "lectkit-edition" not in read(there, "one.html")
    (store / "render/guides.yaml").write_text("fx: [", encoding="utf-8")
    with pytest.raises(site.RenderError, match="render/guides.yaml is not valid YAML"):
        shell.apply(store)
    (store / "render/guides.yaml").write_text("- fx\n", encoding="utf-8")
    shell.apply(store)
    (store / "render/guides.yaml").unlink()
    shell.apply(store)
    assert "lectkit-edition" not in read(out, "one.html")


@browser
def test_a_reader_chooses_an_edition(tmp_path):
    """@AC-site_shell-14. In a browser: the link and the marked parts follow the choice, which is kept and met again; a chapter page leads to the same chapter or the contents page; storage refused."""
    store, out = course(tmp_path, {"header": {**CONF["header"], "editions": EDITIONS}})
    shell.apply(store)
    snaps = drive(out, "dict.html", [{"choose": "eb"}, {"goto": "one.html"}, {"goto": "ea/c1_ea.html"}, {"choose": "eb"},
                                     {"goto": "ea/c2_ea.html"}, {"choose": "eb"}, {"choose": "ea"}])["snaps"]
    assert (snaps[0]["edition"], snaps[0]["options"], snaps[0]["link"], snaps[0]["kept"]) == ("", ["Fx edition", "Fx A", "eb"], "one.html", None)
    assert snaps[0]["shown"] == [["ea", True], ["eb", True]]
    assert (snaps[1]["edition"], snaps[1]["link"], snaps[1]["marked"], snaps[1]["kept"]) == ("eb", "toc_eb.html", "eb", "eb")
    assert snaps[1]["shown"] == [["ea", False], ["eb", True]]
    assert (snaps[2]["path"], snaps[2]["edition"], snaps[2]["link"]) == ("/one.html", "eb", "toc_eb.html")
    assert (snaps[3]["edition"], snaps[3]["link"], snaps[3]["kept"]) == ("ea", "../toc_ea.html", "eb")   # the page's own edition
    assert snaps[4]["path"] == "/eb/c1_eb.html" and snaps[4]["edition"] == "eb"
    assert snaps[6]["path"] == "/toc_eb.html"                   # no such chapter there
    assert snaps[7]["path"] == "/toc_ea.html" and snaps[7]["kept"] == "ea"
    closed = drive(out, "dict.html", [{"choose": "ea"}, {"goto": "one.html"}], refuse=True)["snaps"]
    assert (closed[1]["edition"], closed[1]["link"], closed[1]["kept"]) == ("ea", "toc_ea.html", "refused")
    assert closed[2]["edition"] == ""


WALK = {
    "file": "walk.html", "title": "Fx walk", "intro": ["Fx walk intro."], "labels": {"who": "Fx for:", "try": "Fx try:", "go": "Fx open"},
    "editions": {"family": "fx-course"},
    "targets": {"fx-contents": {"contents": True}, "fx-marked": {"match": "*/c*", "contains": "fx-marker"},
                "fx-nowhere": {"contains": "fx-never"}, "fx-bad": "fx-text"},
    "doors": [
        {"key": "fx-a", "heading": "Fx door A", "blurb": "Fx blurb A", "features": [
            {"target": "one.html", "title": "Fx one", "who": "Fx anyone", "what": "Fx <what>", "try": "Fx this"},
            {"target": "fx-contents", "title": "Fx guide", "who": "w", "what": "x", "try": "t"},
            {"target": "fx-marked", "title": "Fx chapter", "who": "w", "what": "x", "try": "t"},
            {"target": "gone.html", "title": "Fx gone"}, {"target": "fx-nowhere", "title": "Fx nowhere"},
            {"target": "fx-bad", "title": "Fx bad"}]},
        {"key": "fx-b", "heading": "Fx door B", "features": [{"target": "gone.html", "title": "Fx gone"}]}],
}


def test_walkthrough_page(tmp_path):
    """@AC-site_shell-15. Doors and features with their links, one for each edition for a named place; what isn't on the site left out and counted; the landing page's link; no file, no page."""
    conf = {"landing": {**CONF["landing"], "walk": {"text": "Fx new here"}}, "header": CONF["header"]}
    store, out = course(tmp_path, conf, WALK)
    rep = shell.apply(store)
    page = read(out, "walk.html")
    assert "<title>Fx walk</title>" in page and "<h1>Fx walk</h1>\n<p>Fx walk intro.</p>" in page
    assert '<nav class="lectkit-doors"><a href="#fx-a">Fx door A</a></nav>' in page and "Fx door B" not in page
    assert ('<div class="lectkit-feature"><h3>Fx one</h3>\n<p class="lectkit-who">Fx for: Fx anyone</p>\n<p>Fx &lt;what&gt;</p>\n'
            '<p class="lectkit-try">Fx try: Fx this</p>\n<p class="lectkit-go"><a href="one.html">Fx open</a></p></div>') in page
    assert ('<a href="toc_ea.html" data-edition="ea">Fx open Fx A</a><a href="toc_eb.html" data-edition="eb">Fx open eb</a>') in page
    assert '<a href="ea/c2_ea.html" data-edition="ea">Fx open Fx A</a><a href="eb/c1_eb.html" data-edition="eb">Fx open eb</a>' in page
    assert "Fx gone" not in page and "Fx nowhere" not in page and "Fx bad" not in page
    assert rep.counts["walkthrough: features left out: the page isn't on the site"] == 4
    assert ("walkthrough", "walk.html") in rep.did and "lectkit-site-header" in page        # a reading page like any other
    home = read(out, "index.html")
    assert '<p class="lectkit-walk"><a href="walk.html">Fx new here</a></p>' in home and home.count("walk.html") == 1
    alone, there = course(tmp_path / "alone", None, WALK)                           # the file is enough
    assert ("walkthrough", "walk.html") in shell.apply(alone).did and (there / "walk.html").is_file()
    plain, where = course(tmp_path / "plain", conf)
    shell.apply(plain)
    assert not (where / "walk.html").exists() and "lectkit-walk" not in read(where, "index.html")
    (plain / "render/walkthrough.yaml").write_text("- fx\n", encoding="utf-8")
    shell.apply(plain)
    assert not (where / "walk.html").exists()


def test_png_icons(tmp_path):
    """@AC-site_shell-16. Each size a PNG in the icon's colours with its letters or a disc, maskable inside the middle, the manifest and the touch icon, the same bytes twice, the store's own file used."""
    import struct
    import zlib
    from lectkit import icons

    def pixels(data: bytes) -> tuple[int, list[bytes]]:
        assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR" and data[-8:-4] == b"IEND"
        w, h, depth, kind = struct.unpack(">IIBB", data[16:26])
        assert (w, depth, kind) == (h, 8, 2)
        at, raw = 8, b""
        while at < len(data):
            n, name = struct.unpack(">I", data[at:at + 4])[0], data[at + 4:at + 8]
            assert zlib.crc32(name + data[at + 8:at + 8 + n]) == struct.unpack(">I", data[at + 8 + n:at + 12 + n])[0]
            raw += data[at + 8:at + 8 + n] if name == b"IDAT" else b""
            at += 12 + n
        raw = zlib.decompress(raw)
        return w, [raw[y * (3 * w + 1) + 1:(y + 1) * (3 * w + 1)] for y in range(h)]

    icon = {"text": "fx", "foreground": "#fff", "background": "#123456", "png": [64, 180], "maskable": [64], "apple": 180}
    store, out = make(tmp_path, {"offline": {**CONF["offline"], "icon": icon, "icons": []}})
    (store / "render/icons/icon-180.png").write_bytes(b"fx-own")
    rep = shell.apply(store)
    size, rows = pixels((out / "icons/icon-64.png").read_bytes())
    fg, bg = b"\xff\xff\xff", b"\x12\x34\x56"
    assert size == 64 and len(rows) == 64 and {rows[0], rows[-1]} == {bg * 64}
    inked = [y for y, row in enumerate(rows) if fg in row]
    cols = [x for x in range(64) for row in rows if row[3 * x:3 * x + 3] == fg]
    assert len(inked) == 28 and (min(cols), max(cols)) == (10, 53)                 # two letters, four pixels a cell
    assert rows[inked[0]] == bg * 10 + fg * 20 + bg * 4 + fg * 4 + bg * 12 + fg * 4 + bg * 10     # the top rows of F and X
    assert {row[3 * x:3 * x + 3] for row in rows for x in range(64)} == {fg, bg}
    _, masked = pixels((out / "icons/maskable-64.png").read_bytes())
    wide = [x for x in range(64) for row in masked if row[3 * x:3 * x + 3] == fg]
    assert 16 <= min(wide) and max(wide) < 48
    assert (out / "icons/icon-180.png").read_bytes() == b"fx-own"
    assert rep.counts["offline: icons drawn"] == 2 and rep.counts["offline: icons the store keeps"] == 1
    listed = json.loads(read(out, "manifest.webmanifest"))["icons"]
    assert listed[1:] == [{"src": "icons/icon-64.png", "sizes": "64x64", "type": "image/png", "purpose": "any"},
                          {"src": "icons/icon-180.png", "sizes": "180x180", "type": "image/png", "purpose": "any"},
                          {"src": "icons/maskable-64.png", "sizes": "64x64", "type": "image/png", "purpose": "maskable"}]
    assert '<link rel="apple-touch-icon" href="../icons/icon-180.png">' in read(out, "sub/three.html")
    assert "icons/icon-64.png" in read(out, "offline/packs.json")
    assert icons.png(64, "fx", "#fff", "#123456") == (out / "icons/icon-64.png").read_bytes()
    # a character the alphabet lacks, no text, or too many letters: a disc
    _, disc = pixels(icons.png(32, "f-x", "#ffffff", "bad colour"))
    assert disc[0] == icons.colour(None, "#444444") * 32 and disc[16].count(fg) > 15 and disc[16][:3] != fg
    assert icons.png(32, "", "#fff", "#000") == icons.png(32, "FXFXF", "#fff", "#000") != icons.png(32, "F", "#fff", "#000")
    assert icons.colour("#abc", "#000") == b"\xaa\xbb\xcc"


def test_the_shells_scripts_hold_no_words():
    """@AC-site_shell-17. Outside their comments the search and header scripts show no text of their own, and they parse."""
    import re
    import shutil
    for name in ("lk_search.js", "site_header.js"):
        code = re.sub(r"/\*.*?\*/", "", (ROOT / "lectkit/assets" / name).read_text(encoding="utf-8"), flags=re.S)
        shown = [x for x in re.findall(r'"((?:[^"\\]|\\.)*)"', code) if " " in x.strip() and re.search(r"[A-Za-z]{3}", x)]
        assert [x for x in shown if not x.startswith(("use strict", ".lectkit-", "a[data-"))] == [], name
        if shutil.which("node"):
            assert subprocess.run(["node", "--check", str(ROOT / "lectkit/assets" / name)]).returncode == 0


ALSO = {"file": "assets/fx-site.json", "maximum": 2, "groups": [
    {"kind": "chapters", "family": "fx-course", "heading": "Fx chapters", "levels": [2, 3], "drop": ["^Fx drill$"]},
    {"kind": "paradigm", "pages": ["fx-table.html", "fx-gone.html"], "heading": "Fx tables"},
    {"kind": "sections", "pages": ["fx-core.html"], "heading": "Fx core"},
    {"kind": "sections", "pages": ["one.html"], "heading": "Fx empty"}]}


def site_course(tmp_path: Path, also: dict = ALSO, index: bool = True) -> tuple[Path, Path]:
    """The course of the search tests, with headings in its chapters, a paradigm page and a
    page of sections."""
    store, out = course(tmp_path, {"landing": {**CONF["landing"], "search": {**SEARCH, "heading": "Fx words", "also": also}},
                                   "header": {**CONF["header"], "editions": EDITIONS}})
    heads = {"ea/c1_ea.html": '<h1 class="x">Fx <em>teko</em> first</h1><h2 id="a1">Fx motel</h2><h3 id="a2">Fx drill</h3>'
                              '<h4 id="a3">Fx deep</h4><h2 id="a4"></h2>',
             "ea/c2_ea.html": '<h1>Fx second</h1><h2 id="b1">Fx teko again</h2>',
             "eb/c1_eb.html": '<h1>Fx teko first</h1>'}
    for rel, h in heads.items():
        (out / rel).write_text(read(out, rel).replace("<main>", "<main>" + h), encoding="utf-8")
    data = json.dumps({"lex": [["fx l1", "tekoba", "fx walking, slowly"], ["l2", "mosu", "teko-like"], ["l3", "kasu", "mosu"]]})
    (out / "fx-table.html").write_text(PAGE.format(t="t").replace(
        "</main>", f'<script type="application/json" id="lkp-data">{data}</script></main>'), encoding="utf-8")
    (out / "fx-core.html").write_text(PAGE.format(t="t").replace(
        "<main>", '<main><h1>Fx core page</h1><section id="s1"><h2>Fx teko table</h2></section>'
                  '<section id="s2" class="w">\n<h2>Fx other table</h2></section>'), encoding="utf-8")
    if not index:
        (out / "fx-dict/index.json").unlink()
    return store, out


def test_site_index(tmp_path):
    """@AC-site_shell-18. Chapters with their editions and headings, a paradigm page's lexemes and a page's sections; the mount; counts; an unknown kind; no dictionary index."""
    store, out = site_course(tmp_path)
    rep = shell.apply(store)
    got = json.loads(read(out, "assets/fx-site.json"))
    assert got == [
        {"t": "Fx teko first", "u": "ea/c1_ea.html", "e": "ea", "w": "Fx A", "h": [["Fx motel", "a1"]], "g": 0},
        {"t": "Fx second", "u": "ea/c2_ea.html", "e": "ea", "w": "Fx A", "h": [["Fx teko again", "b1"]], "g": 0},
        {"t": "Fx teko first", "u": "eb/c1_eb.html", "e": "eb", "w": "eb", "h": [], "g": 0},
        {"t": "tekoba", "u": "fx-table.html#fx%20l1", "l": "fx walking, slowly", "g": 1},
        {"t": "mosu", "u": "fx-table.html#l2", "l": "teko-like", "g": 1},
        {"t": "kasu", "u": "fx-table.html#l3", "l": "mosu", "g": 1},
        {"t": "Fx teko table", "u": "fx-core.html#s1", "w": "Fx core page", "g": 2},
        {"t": "Fx other table", "u": "fx-core.html#s2", "w": "Fx core page", "g": 2}]
    page = read(out, "index.html")
    assert ('data-site="assets/fx-site.json" data-heading="Fx words" data-each="2" '
            'data-kinds="[&quot;Fx chapters&quot;, &quot;Fx tables&quot;, &quot;Fx core&quot;]"') in page
    assert "tekoba" not in page and ".lectkit-kind>p" in page
    assert rep.counts["landing: search: listed pages that weren't rendered"] == 1
    assert rep.counts["landing: search: groups with nothing on the site"] == 1
    assert rep.counts["landing: search: entries in the site index"] == 8
    store, out = site_course(tmp_path / "b", {"groups": ALSO["groups"][2:]}, index=False)
    shell.apply(store)
    page = read(out, "index.html")
    assert 'data-site="assets/lk_site_index.json"' in page and "data-index" not in page and 'data-each="3"' in page
    store, out = site_course(tmp_path / "c", {"groups": ALSO["groups"][3:]}, index=False)
    rep = shell.apply(store)
    assert 'class="lectkit-search"' not in read(out, "index.html")
    assert rep.counts["landing: search left out: the site has no such index"] == 1
    store, out = site_course(tmp_path / "d", {"groups": [{"kind": "fx-kind"}]})
    with pytest.raises(site.RenderError, match="a kind the kit doesn't have"):
        shell.apply(store)
    store, out = site_course(tmp_path / "e")
    (out / "fx-table.html").write_text(PAGE.format(t="t"), encoding="utf-8")
    shell.apply(store)
    assert all(e["g"] != 1 or e["t"] != "tekoba" for e in json.loads(read(out, "assets/fx-site.json")))


@browser
def test_a_reader_searches_the_whole_site(tmp_path):
    """@AC-site_shell-19. In a browser: both files fetched once when the box is used, grouped results in order, the reader's edition, one file failing, nothing kept but the edition."""
    store, out = site_course(tmp_path)
    shell.apply(store)
    got = drive(out, "index.html", [{"focus": "#lectkit-query"}, {"fill": "#lectkit-query", "value": "teko"}, {"fill": "#lectkit-query", "value": "fx-none"}])
    assert sorted(got["fetched"]) == ["/assets/fx-site.json", "/fx-dict/index.json"]
    groups = got["snaps"][2]["groups"]
    assert [g[0] for g in groups] == ["Fx words", "Fx chapters", "Fx tables", "Fx core"]
    assert groups[0][1] == [["te-ko", "dict.html#e1", "Gloss one", "[A]"], ["tekom", "dict.html#e3", "teko gloss"],
                            ["moteko", "dict.html#e%202", "Gloss two"]]
    assert groups[1][1] == [["Fx teko first", "ea/c1_ea.html", "Fx A"], ["Fx teko first", "eb/c1_eb.html", "eb"]]
    assert groups[2][1] == [["tekoba", "fx-table.html#fx%20l1", "fx walking, slowly"], ["mosu", "fx-table.html#l2", "teko-like"]]
    assert groups[3][1] == [["Fx teko table", "fx-core.html#s1", "Fx core page"]]
    assert got["snaps"][3]["groups"] == [] and got["snaps"][3]["status"] == "Fx nothing"
    chose = drive(out, "index.html", [{"choose": "ea"}, {"fill": "#lectkit-query", "value": "fx teko"}, {"fill": "#lectkit-query", "value": "motel"}])
    assert chose["snaps"][2]["groups"][0][1] == [["Fx teko first", "ea/c1_ea.html", "Fx A"],
                                                 ["Fx teko again", "ea/c2_ea.html#b1", "Fx second", "Fx A"]]
    assert chose["snaps"][3]["groups"][0][1] == [["Fx motel", "ea/c1_ea.html#a1", "Fx teko first", "Fx A"]]
    assert {s["kept"] for s in chose["snaps"]} == {None, "ea"}
    (out / "fx-dict/index.json").unlink()
    half = drive(out, "index.html", [{"fill": "#lectkit-query", "value": "mosu"}])
    assert half["snaps"][1]["status"] == "Fx failed" and half["snaps"][1]["groups"] == [["Fx tables", [["mosu", "fx-table.html#l2", "teko-like"], ["kasu", "fx-table.html#l3", "mosu"]]]]


def test_the_shell_writes_lectkit_names_only(tmp_path):
    """@AC-renamed_names-4. Header, edition chooser, search box and offline page: every name the kit writes starts lectkit-."""
    import re
    conf = {**CONF, "header": {**CONF["header"], "editions": EDITIONS},
            "landing": {**CONF["landing"], "search": SEARCH}}
    store, out = course(tmp_path, conf)
    shell.apply(store)
    text = "".join(f.read_text(encoding="utf-8") for f in sorted(out.rglob("*.html")))
    for name in ('class="lectkit-site"', 'class="lectkit-search"', 'id="lectkit-query"', 'id="lectkit-offline"',
                 "data-lectkit-edition-link", "<!-- lectkit-site-header -->", 'class="lectkit-edition"'):
        assert name in text, name
    assert re.findall(r"""(?:class|id)="[^"]*\blk-|data-lk|<!-- /?lk-""", text) == []
