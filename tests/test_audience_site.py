"""Tests for a site rendered and checked for an audience that reads several stores.

Abstract fixture stores (tiers fx-open, fx-a, fx-b), made-up pages and made-up wording.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from lectkit import (audience, audience_checks, audience_db, db, pipeline, shell, site,  # noqa: E402
                     site_checks, tiers)
from lectkit.pipeline import Stage  # noqa: E402
from lectkit.site import Page  # noqa: E402
from lectkit.stages import corpus  # noqa: E402

REG = """\
register: 1
tiers:
  - {id: fx-open, name: Open, sees: [], store: {path: stores/fx-open, remote: allowed}}
  - {id: fx-a, name: Tier A, sees: [fx-open], store: {path: stores/fx-a, remote: none}}
  - {id: fx-b, name: Tier B, sees: [fx-open], store: {path: stores/fx-b, remote: none}}
"""
T1 = "CREATE TABLE t1 (v TEXT, tier TEXT NOT NULL);"
ROW = Stage("one", T1, lambda ctx: ctx.con.execute(
    "INSERT INTO t1 VALUES (?, ?)", (f"row-{ctx.audience}", ctx.sources[-1].tier)))


def _one(ctx):
    ctx.add_file("frag/part.html", "<p>a part</p>\n")
    return ctx.shell(f"<p>{ctx.con.execute('SELECT v FROM t1').fetchone()[0]}</p>")


PAGES = [Page("one", _one), Page("two", lambda ctx: ctx.shell("<p>second</p>")),
         Page("three", lambda ctx: ctx.shell("<p>third</p>"))]
ONE = "file: one.html\ntitle: Page one\nlinks:\n  - {page: two, text: To two}\n"
SHELL = "landing: {title: Fx title}\nheader: {home: {text: FX, href: index.html}}\n"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def setup(tmp_path: Path, present=("fx-open", "fx-a", "fx-b"), built=("fx-open", "fx-a")) -> Path:
    """A register, its stores, the open tier's site, and a database for each audience built."""
    write(tmp_path / "fx-tiers.yaml", REG)
    for t in present:
        (tmp_path / "stores" / t).mkdir(parents=True)
    low = tmp_path / "stores/fx-open"
    if "fx-open" in present:
        write(low / "render/site.yaml", "prefix: fxsite\nlanguage: ja\n")
        write(low / "render/pages/one.yaml", ONE)
        write(low / "render/pages/two.yaml", "file: two.html\ntitle: Page two\n")
    for t in built:
        pipeline.build(tiers.load(tmp_path / "fx-tiers.yaml"), t, [ROW])
    return tmp_path / "fx-tiers.yaml"


def store(reg: Path, tier: str) -> Path:
    return reg.parent / "stores" / tier


def view(reg: Path, tier: str = "fx-a") -> Path:
    return audience.compose_view(tiers.load(reg), tier)


def render(reg: Path, tier: str = "fx-a") -> Path:
    """Render the audience's site and return the folder it is in."""
    v = view(reg, tier)
    site.render(v, PAGES)
    shell.apply(v)
    return store(reg, tier) / "renderings/fxsite"


def cli(script: str, *args: object) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / script), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8")


def test_a_higher_tier_adds_to_the_wording(tmp_path):
    """@AC-audience_site-1. The page has the lower tier's title and both tiers' links, in the audience's own store."""
    reg = setup(tmp_path)
    write(store(reg, "fx-a") / "render/pages/one.yaml", "links:\n  - {page: three, text: To three}\n")
    write(store(reg, "fx-a") / "render/pages/three.yaml", "file: three.html\ntitle: Page three\n")
    before = audience_checks._state(store(reg, "fx-open"))
    out = render(reg)
    text = (out / "one.html").read_text(encoding="utf-8")
    assert '<html lang="ja">' in text and "<h1>Page one</h1>" in text
    assert '<a href="two.html">To two</a><a href="three.html">To three</a>' in text
    assert (out / "three.html").is_file() and (out / "frag/part.html").is_file()
    assert audience_checks._state(store(reg, "fx-open")) == before
    assert not (store(reg, "fx-open") / "renderings").exists()


def test_a_higher_tier_cannot_change_the_wording(tmp_path):
    """@AC-audience_site-2. A changed value stops the render, naming the file."""
    reg = setup(tmp_path)
    write(store(reg, "fx-a") / "render/pages/one.yaml", "title: Another title\n")
    with pytest.raises(audience.AudienceError, match=r"^render/pages/one\.yaml: title: a fx-a layer can't change"):
        render(reg)
    assert not (store(reg, "fx-a") / "renderings").exists()
    write(store(reg, "fx-a") / "render/pages/one.yaml", "title: [\n")
    with pytest.raises(audience.AudienceError, match=r"render/pages/one\.yaml: a store's copy is not valid YAML"):
        view(reg)


def test_a_file_two_stores_hold_with_no_format(tmp_path, kit_schemas):
    """@AC-audience_site-3. A file no format claims that two stores hold is an error naming both."""
    reg = setup(tmp_path)
    for name in ("fx-icon.txt", "fx-extra.yaml"):
        for t in ("fx-open", "fx-a"):
            write(store(reg, t) / "render" / name, "a: 1\n")
        with pytest.raises(audience.AudienceError, match=rf"render/{name}: held by several stores \(fx-open, fx-a\)"):
            view(reg)
        (store(reg, "fx-a") / "render" / name).unlink()
    # A project's own format lets its own file compose; a mapping that contradicts the kit's doesn't.
    for t, body in (("fx-open", "links:\n  - {page: one, text: First}\n"), ("fx-a", "links:\n  - {page: two, text: Second}\n")):
        write(store(reg, t) / "guides/fx-plan.yaml", body)
    write(store(reg, "fx-open") / ".lectkit/formats.yaml", "files:\n  - {path: guides/fx-plan.yaml, format: page-wording}\n")
    assert "Second" in (view(reg) / "guides/fx-plan.yaml").read_text(encoding="utf-8")
    write(store(reg, "fx-a") / ".lectkit/formats.yaml", "files:\n  - {path: render/site.yaml, format: page-wording}\n")
    write(store(reg, "fx-a") / "render/site.yaml", "language: ja\n")
    with pytest.raises(audience.AudienceError, match=r"^render/site\.yaml: render/site\.yaml: the project maps it"):
        view(reg)
    write(store(reg, "fx-a") / ".lectkit/formats.yaml", "files:\n  - {path: fx.yaml, format: fx-none}\n")
    with pytest.raises(audience.AudienceError, match=r"^\.lectkit/formats\.yaml: .*no format 'fx-none'"):
        view(reg)


def test_an_absent_store_stops_every_consumer(tmp_path):
    """@AC-audience_site-4. Each consumer command exits 1 naming the tier whose store isn't there."""
    reg = setup(tmp_path, present=("fx-a",), built=())
    for script in ("render.py", "check_guides.py", "check_site.py"):
        r = cli(script, "--register", reg, "--audience", "fx-a")
        assert r.returncode == 1 and "[ERROR] stores not on this machine: fx-open" in r.stderr, script


def test_the_database_is_the_audiences_own(tmp_path):
    """@AC-audience_site-5. Pages show the audience's database, and another audience's database stops the render."""
    reg = setup(tmp_path)
    assert "<p>row-fx-a</p>" in (render(reg) / "one.html").read_text(encoding="utf-8")
    assert db.live_path(view(reg)) == store(reg, "fx-a") / "data/lect.db"
    alone, name = pipeline.single_store(store(reg, "fx-a"), "fx-other")
    pipeline.build(alone, name, [ROW])
    with pytest.raises(site.RenderError, match="wasn't built for fx-a; run the build for this audience"):
        render(reg)


def test_guides_are_found_across_the_stores(tmp_path):
    """@AC-audience_site-6. The guide check reads both stores' guides under their composed rules."""
    from test_check_guides import CORPUS, CORPUS_MAP, ORTH, SPEAKERS, block
    reg = setup(tmp_path, built=())
    low, high = store(reg, "fx-open"), store(reg, "fx-a")
    for rel, text in {**CORPUS, ".lectkit/corpus.yaml": CORPUS_MAP, "corpus/speakers.yaml": SPEAKERS,
                      "paradigm/orthography.yaml": ORTH,
                      ".lectkit/guides.yaml": "citing: {fx-key: }\ncite_by: [{source: reel, time: at}]\n",
                      "guides/entries/stemA.md": block("fx-key", reel="T1", at="12s")}.items():
        write(low / rel, text)
    write(high / "guides/entries/stemB.md", block("fx-quote", reel="T1", at="999s"))
    pipeline.build(tiers.load(reg), "fx-a", [corpus.STAGE])
    r = cli("check_guides.py", "--register", reg, "--audience", "fx-a")
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[-1] == "2 guide(s), 1 citing block(s), 0 error(s), 0 warning(s)"
    write(high / ".lectkit/guides.yaml", "citing: {fx-quote: }\n")
    r = cli("check_guides.py", "--register", reg, "--audience", "fx-a")
    assert r.returncode == 1
    assert r.stdout.splitlines()[-1] == "2 guide(s), 2 citing block(s), 1 error(s), 0 warning(s)"
    assert "[ERROR] guides/entries/stemB.md:1:" in r.stdout


def marks(folder: Path) -> dict[str, int]:
    return {f.relative_to(folder).as_posix(): f.read_text(encoding="utf-8").count(shell.MARK[0])
            for f in sorted(folder.rglob("*.html"))}


def test_every_page_says_whose_the_site_is(tmp_path):
    """@AC-audience_site-7. Each whole page starts with the audience's mark, once, in the store's words or the register's."""
    reg = setup(tmp_path)
    out = render(reg)                                   # no wording, and no shell file at all
    text = (out / "one.html").read_text(encoding="utf-8")
    assert '<body>\n<!-- lectkit-audience --><div class="lectkit-audience" role="note" data-audience="fx-a"' in text
    assert ">Tier A</div><!-- /lectkit-audience -->" in text
    write(store(reg, "fx-open") / "render/shell.yaml", SHELL)
    write(store(reg, "fx-a") / "render/site.yaml",
          "audiences:\n  - {tier: fx-a, label: For <A> readers, note: Not the open site}\n")
    out = render(reg)
    assert marks(out) == {"frag/part.html": 0, "index.html": 1, "one.html": 1, "two.html": 1}
    text = (out / "index.html").read_text(encoding="utf-8")
    assert '>For &lt;A&gt; readers <span style="font-weight:400">Not the open site</span></div>' in text
    assert text.index("lectkit-audience") < text.index("lectkit-site-header")
    done = shell.apply(view(reg))                       # a second run replaces the mark
    assert marks(out)["index.html"] == 1 and ("audience", "3 page(s) marked for fx-a") in done.did


def test_the_render_records_the_audience(tmp_path):
    """@AC-audience_site-8. audience.json names the audience, the tiers read and each store's commit."""
    reg = setup(tmp_path)
    doc = json.loads((render(reg) / "audience.json").read_text(encoding="utf-8"))
    assert doc == {"audience": "fx-a", "name": "Tier A", "tiers": ["fx-open", "fx-a"],
                   "commits": {"fx-open": "", "fx-a": ""}}


def test_the_sites_own_tier_renders_the_same_either_way(tmp_path):
    """@AC-audience_site-9. With the store or with the register, the open tier's files are the same and unmarked."""
    reg = setup(tmp_path)
    low = store(reg, "fx-open")
    write(low / "render/shell.yaml", SHELL)
    (store(reg, "fx-open") / "renderings/fxsite").mkdir(parents=True)   # the kit has none of these made-up pages
    assert cli("render.py", "--store", low).returncode == 0
    alone = audience_checks.hashes(low / "renderings")
    r = cli("render.py", "--register", reg, "--audience", "fx-open")
    assert r.returncode == 0 and "[SHELL] audience" not in r.stdout
    assert audience_checks.hashes(low / "renderings") == alone and "fxsite/index.html" in alone
    assert not any(marks(low / "renderings").values())
    assert not (low / "renderings/fxsite/audience.json").exists()
    assert audience.info(low) is None and audience.info(view(reg, "fx-open"))["marked"] is False
    r = cli("render.py", "--register", reg, "--audience", "fx-a")
    assert r.returncode == 0 and "[SHELL] audience: 1 page(s) marked for fx-a" in r.stdout


def test_the_general_build_test(tmp_path, monkeypatch):
    """@AC-audience_site-10. The open tier rendered alone and as the register's audience must match; a difference is named by path."""
    import check_audience_site
    reg = setup(tmp_path)
    write(store(reg, "fx-open") / "render/shell.yaml", SHELL)
    (store(reg, "fx-open") / "renderings/fxsite").mkdir(parents=True)   # the kit has none of these made-up pages
    r = cli("check_audience_site.py", "--register", reg, "--audience", "fx-open")
    assert r.returncode == 0, r.stderr
    assert r.stdout == ("general-build test: fx-open rendered alone and as the register's audience, "
                        "3 file(s) compared, 0 differ\n")

    def leaky(folder: Path) -> None:
        write(db.home(folder) / "renderings/fxsite/one.html", f"secret text {audience.info(folder) is None}")
    rep = audience_checks.general_build(tiers.load(reg), "fx-open", leaky)
    assert (rep.differ, rep.absent) == (["fxsite/one.html"], [])
    real = audience_checks.general_build
    monkeypatch.setattr(audience_checks, "general_build", lambda reg, tier: real(reg, tier, leaky))
    assert check_audience_site.main(["--register", str(reg), "--audience", "fx-open"]) == 1
    with pytest.raises(audience_checks.CheckError, match=r"fx-a is above the tier its site belongs to \(fx-open\)"):
        real(tiers.load(reg), "fx-a")


def test_the_general_build_test_wants_every_store(tmp_path, capsys):
    """@AC-audience_site-10. With a store of the register absent the test names it and exits 2; a bad register or audience exits 1."""
    import check_audience_site
    reg = setup(tmp_path, present=("fx-open", "fx-a"))
    write(store(reg, "fx-open") / "render/shell.yaml", SHELL)
    (store(reg, "fx-open") / "renderings/fxsite").mkdir(parents=True)   # the kit has none of these made-up pages
    assert check_audience_site.main(["--register", str(reg), "--audience", "fx-open"]) == 2
    assert "[ABSENT] fx-b: store not on this machine" in capsys.readouterr().out
    assert check_audience_site.main(["--register", str(reg), "--audience", "fx-none"]) == 1
    assert "unknown tier 'fx-none'" in capsys.readouterr().err
    write(reg, "register: 1\ntiers: []\n")
    assert check_audience_site.main(["--register", str(reg), "--audience", "fx-open"]) == 1
    assert "[ERROR] register: tiers: must be a non-empty list" in capsys.readouterr().err


def test_a_higher_render_stays_in_its_own_store(tmp_path, monkeypatch, capsys):
    """@AC-audience_site-11. A higher audience's render changes nothing below it; a file it writes there is named."""
    import check_audience_site
    reg = setup(tmp_path)
    r = cli("check_audience_site.py", "--register", reg, "--audience", "fx-a")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "containment: fx-a rendered, 0 file(s) changed in the stores below it\n"
    assert (store(reg, "fx-a") / "renderings/fxsite/audience.json").is_file()

    def stray(folder: Path) -> None:
        write(store(reg, "fx-open") / "renderings/fx-stray.html", "x")
        (store(reg, "fx-open") / "render/pages/two.yaml").unlink()
    real = audience_checks.contained
    monkeypatch.setattr(audience_checks, "contained", lambda reg, tier: real(reg, tier, stray))
    assert check_audience_site.main(["--register", str(reg), "--audience", "fx-a"]) == 1
    assert capsys.readouterr().out == ("[OUTSIDE] fx-open: render/pages/two.yaml\n"
                                       "[OUTSIDE] fx-open: renderings/fx-stray.html\n"
                                       "containment: fx-a rendered, 2 file(s) changed in the stores below it\n")


def found(folder: Path) -> list[tuple[str, str]]:
    return [(f.path, f.message) for f in site_checks.check(folder).findings]


def test_the_site_check_knows_whose_the_site_is(tmp_path):
    """@AC-audience_site-12. A higher audience's page without its mark, and an open page with one, are errors."""
    reg = setup(tmp_path)
    out = render(reg)
    r = cli("check_site.py", "--register", reg, "--audience", "fx-a")
    assert r.returncode == 0 and r.stdout == "3 page(s), 0 error(s), 0 warning(s)\n", r.stdout + r.stderr
    marked = (out / "one.html").read_text(encoding="utf-8")
    write(out / "one.html", marked.replace('data-audience="fx-a"', 'data-audience="fx-b"'))
    write(out / "two.html", "<html><body><p>bare</p></body></html>")
    write(out / "audience.json", '{"audience": "fx-b"}')
    assert found(view(reg)) == [("audience.json", "doesn't say the site is fx-a's"),
                                ("one.html", "isn't marked as fx-a's"), ("two.html", "isn't marked as fx-a's")]
    (out / "audience.json").unlink()
    assert found(view(reg))[0] == ("audience.json", "doesn't say the site is fx-a's")
    low = store(reg, "fx-open") / "renderings/fxsite"
    write(low / "one.html", marked)
    write(low / "two.html", "<p>a part</p>")
    write(low / "audience.json", "{}")
    for folder in (store(reg, "fx-open"), view(reg, "fx-open")):
        assert found(folder) == [("audience.json", "is there, in a site that is no higher audience's"),
                                 ("one.html", "carries an audience's mark, in a site that is no higher audience's")]


FX_LEX = "lexicon/fx-nouns.yaml"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def screened(tmp_path: Path, page: str) -> Path:
    """Stores that are checkouts of their own, each higher tier with material, and one open page."""
    write(tmp_path / "fx-tiers.yaml", REG)
    for t, gloss in (("fx-open", "open gloss wordone"), ("fx-a", "glossqy"), ("fx-b", "glossqp")):
        s = tmp_path / "stores" / t
        write(s / FX_LEX, f"entries:\n- id: stem-{t}\n  gloss: {gloss}\n")
        if t != "fx-open":                 # the field names a layer repeats aren't a leak
            write(s / ".lectkit/accepted_matches.yaml", "fx-open: [gloss, entries]\n")
        git(s, "init", "-q")
    write(tmp_path / "stores/fx-open/renderings/fxsite/one.html", page)
    return tmp_path / "fx-tiers.yaml"


def test_finished_pages_are_screened(tmp_path):
    """@AC-audience_site-13. Each higher tier screens the open pages; a hold is a file and a line, never the text."""
    reg = screened(tmp_path, "<p>fine</p>\n<p>glossqy</p>\n")
    r = cli("screen_site.py", "--register", reg, "--tier", "fx-open")
    assert r.returncode == 1, r.stderr
    assert r.stdout.splitlines() == [
        "[HOLD] screened for fx-a: 1 line(s) (1 token)", "  fxsite/one.html:2: not allowed in fx-open",
        "[NO_MATCH] screened for fx-b", "1 file(s) screened for 2 higher tier(s)"]
    assert "glossqy" not in r.stdout + r.stderr
    write(store(reg, "fx-open") / "renderings/fxsite/one.html", "<p>fine</p>\n")
    r = cli("screen_site.py", "--register", reg, "--tier", "fx-open")
    assert r.returncode == 0 and r.stdout.splitlines()[:2] == [
        "[NO_MATCH] screened for fx-a", "[NO_MATCH] screened for fx-b"]


def test_a_tier_that_did_not_screen_is_named(tmp_path):
    """@AC-audience_site-14. An absent or left-out higher tier is named and the exit is 2; a screen that can't run exits 3."""
    import shutil
    reg = screened(tmp_path, "<p>fine</p>\n")
    r = cli("screen_site.py", "--register", reg, "--tier", "fx-open", "--for", "fx-a")
    assert r.returncode == 2 and "[LEFT OUT] fx-b: not screened for it" in r.stdout
    shutil.rmtree(store(reg, "fx-b") / ".git", onerror=lambda f, p, e: (Path(p).chmod(0o700), f(p)))
    r = cli("screen_site.py", "--register", reg, "--tier", "fx-open")
    assert r.returncode == 2 and "[GAP] fx-b: store not on this machine" in r.stdout
    assert cli("screen_site.py", "--register", reg, "--tier", "fx-none").returncode == 3
    shutil.rmtree(store(reg, "fx-open") / "renderings")
    r = cli("screen_site.py", "--register", reg, "--tier", "fx-open")
    assert r.returncode == 3 and "[ERROR] nothing is rendered yet" in r.stderr
    write(reg, "register: 1\ntiers: []\n")
    assert cli("screen_site.py", "--register", reg, "--tier", "fx-open").returncode == 3


def test_only_a_verdict_crosses_back(tmp_path, monkeypatch):
    """@AC-audience_site-14. A screen that fails, answers with anything but a verdict, or runs while its store changes stops the command."""
    reg = screened(tmp_path, "<p>fine</p>\n")
    real = subprocess.run
    answer = {"code": 3, "out": ""}

    def fake(cmd, **kw):
        if "--tier" not in cmd:
            return real(cmd, **kw)
        out = answer["out"].replace("TREE", cmd[cmd.index("--tree") + 1])
        return subprocess.CompletedProcess(cmd, answer["code"], out, "")
    monkeypatch.setattr(audience_checks.subprocess, "run", fake)
    with pytest.raises(audience_checks.CheckError, match="fx-a: the screen couldn't run"):
        audience_checks.screen(reg, "fx-open", ["fx-a"])
    answer.update(code=0, out="some text")
    with pytest.raises(audience_checks.CheckError, match="fx-a: the screen returned something other than a verdict"):
        audience_checks.screen(reg, "fx-open", ["fx-a"])
    answer["out"] = json.dumps({"screened_for": "fx-a", "outcome": "no_match", "basis": "pattern-scan",
                                "by": "process:fx", "at": "now", "tree": "TREE", "locations": [], "causes": {},
                                "unapplied": []})
    assert not audience_checks.screen(reg, "fx-open", ["fx-a"]).held
    digests = iter("abcdef")
    monkeypatch.setattr(audience_db, "store_digest", lambda *a, **k: next(digests))
    with pytest.raises(audience_checks.CheckError, match="fx-a: the store changed while it was screening"):
        audience_checks.screen(reg, "fx-open", ["fx-a"])


@pytest.mark.parametrize("script", ["render.py", "check_guides.py", "check_site.py"])
def test_a_consumer_takes_a_store_or_an_audience(tmp_path, script):
    """@AC-audience_site-15. Neither or both is an error saying which to give; so is a bad register or an unknown audience."""
    reg = setup(tmp_path, built=())
    for args in ([], ["--store", tmp_path, "--register", reg, "--audience", "fx-a"], ["--register", reg]):
        r = cli(script, *args)
        assert r.returncode == 1 and "[ERROR] give --store, or --register with --audience" in r.stderr
    r = cli(script, "--register", reg, "--audience", "fx-none")
    assert r.returncode == 1 and "[ERROR] unknown tier 'fx-none'" in r.stderr
    write(reg, "register: 1\ntiers: []\n")
    r = cli(script, "--register", reg, "--audience", "fx-a")
    assert r.returncode == 1 and "[ERROR] register: tiers: must be a non-empty list" in r.stderr


def test_the_view_holds_what_the_stores_hold_now(tmp_path):
    """@AC-audience_site-16. A withdrawn file leaves the view, and an unchanged one isn't written again."""
    reg = setup(tmp_path)
    write(store(reg, "fx-open") / "render/deep/fx-note.txt", "note\n")
    v = view(reg)
    assert v == store(reg, "fx-a") / "data/view"
    assert audience.checkouts(v) == [store(reg, "fx-open").resolve(), store(reg, "fx-a").resolve()]
    assert audience.checkouts(store(reg, "fx-a")) == [store(reg, "fx-a")]
    assert sorted(f.relative_to(v).as_posix() for f in v.rglob("*") if f.is_file()) == [
        "lectkit-view.json", "render/deep/fx-note.txt", "render/pages/one.yaml", "render/pages/two.yaml",
        "render/site.yaml"]
    assert (v / "render/pages/one.yaml").read_bytes() == (store(reg, "fx-open") / "render/pages/one.yaml").read_bytes()
    written = (v / "render/site.yaml").stat().st_mtime_ns
    (store(reg, "fx-open") / "render/deep/fx-note.txt").unlink()
    assert view(reg) == v and not (v / "render/deep").exists()
    assert (v / "render/site.yaml").stat().st_mtime_ns == written


def test_the_site_check_holds_audio_to_the_manifest(tmp_path):
    """@AC-check_site-7. A stray audio file is an error for a store and for an audience; with no manifest and no database the audio isn't checked."""
    reg = setup(tmp_path)
    for tier, args in (("fx-open", ["--store", store(reg, "fx-open")]),
                       ("fx-a", ["--register", reg, "--audience", "fx-a"])):
        out = render(reg, tier)
        assert cli("check_site.py", *args).returncode == 0
        (out / "fx-stray.ogg").write_bytes(b"a sound")
        r = cli("check_site.py", *args)
        assert r.returncode == 1 and "[ERROR] fx-stray.ogg: is an audio file no row" in r.stdout, r.stdout
    bare = tmp_path / "bare"
    write(bare / "renderings/a.html", "<html><body><p>fine</p></body></html>")
    (bare / "renderings/fx-stray.ogg").write_bytes(b"a sound")
    assert cli("check_site.py", "--store", bare).returncode == 0


def test_media_manifest_is_layered(tmp_path, kit_schemas):
    """@AC-audience_site-17. A higher tier's manifest adds clips to the lower tier's, and both clip files are in the view."""
    from lectkit import yamlio
    reg = setup(tmp_path)
    write(store(reg, "fx-open") / "media/manifest.yaml",
          "voices:\n  - {id: voice-1, name: Voice One, publish: true}\n"
          "clips:\n  - {id: clip-1, file: clips/one.wav, kind: recorded, voice: voice-1}\n")
    write(store(reg, "fx-open") / "media/clips/one.wav", "one")
    write(store(reg, "fx-a") / "media/manifest.yaml",
          "clips:\n  - {id: clip-2, file: clips/two.wav, kind: recorded, voice: voice-1}\n")
    write(store(reg, "fx-a") / "media/clips/two.wav", "two")
    v = view(reg)
    doc = yamlio.load_file(v / "media/manifest.yaml")
    assert [x["id"] for x in doc["voices"]] == ["voice-1"]
    assert [x["id"] for x in doc["clips"]] == ["clip-1", "clip-2"]
    assert (v / "media/clips/one.wav").is_file() and (v / "media/clips/two.wav").is_file()


def test_two_audiences_never_share_a_cache(tmp_path):
    """@AC-audience_site-18. Above the site's own tier the cache's name carries the audience."""
    reg = setup(tmp_path)
    write(store(reg, "fx-open") / "render/shell.yaml",
          "offline: {cache: fx, page: {file: offline.html, title: Fx offline}}\n")
    out = render(reg)
    assert 'var CACHE = "fx-fx-a-pages";' in (out / "sw.js").read_text(encoding="utf-8")
    assert 'data-cache="fx-fx-a"' in (out / "offline.html").read_text(encoding="utf-8")
    low = store(reg, "fx-open")
    site.render(low, PAGES)
    shell.apply(low)
    assert 'var CACHE = "fx-pages";' in (low / "renderings/fxsite/sw.js").read_text(encoding="utf-8")
    assert 'data-cache="fx"' in (low / "renderings/fxsite/offline.html").read_text(encoding="utf-8")
    assert shell.cache_name({}, None) == "site"
