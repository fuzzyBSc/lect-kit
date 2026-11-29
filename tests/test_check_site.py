"""Tests for the site check, on made-up rendered pages."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import site, site_checks  # noqa: E402


def page(body: str) -> str:
    return f'<!DOCTYPE html>\n<html lang="en"><head><title>t</title></head><body>\n{body}\n</body></html>\n'


def make(tmp_path: Path, files: dict[str, str], checks: dict | None = None) -> Path:
    store = tmp_path / "fx-open"
    for rel, text in files.items():
        f = store / "renderings" / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    if checks is not None:
        (store / "render").mkdir(parents=True, exist_ok=True)
        (store / "render/site.yaml").write_text(yaml.safe_dump({"checks": checks}), encoding="utf-8")
    return store


def found(store: Path) -> list[tuple[str, str, str]]:
    return [(f.level, f.path, f.message) for f in site_checks.check(store).findings]


def test_authoring_marks_are_reported(tmp_path):
    """@AC-check_site-1. Each kind of mark a page shows is reported once; marks in code are not."""
    store = make(tmp_path, {
        "a.html": page("<p>See [[stemA]] and [[stemB]].</p><p>a **bold** word</p>"),
        "b.html": page("<p>an &lt;em&gt; tag, a ``` fence, a `span`, and class=&quot;x&quot;</p>"),
        "c.html": page("<code>[[stemA]] **b** `c`</code><pre>```</pre><script>var a = '[[x]]';</script>"
                       "<style>/* **x** */</style><p class=\"fine\">plain &amp; simple</p>")})
    assert found(store) == [
        ("ERROR", "a.html", "shows a double-bracket link"),
        ("ERROR", "a.html", "shows unconverted emphasis marks"),
        ("ERROR", "b.html", "shows an escaped tag"),
        ("ERROR", "b.html", "shows a code fence"),
        ("ERROR", "b.html", "shows a backtick span"),
        ("ERROR", "b.html", "shows an attribute written out")]


def test_a_stores_own_marks_and_exemptions(tmp_path):
    """@AC-check_site-2. The store's patterns are looked for; exempt pages and skipped folders are left out."""
    files = {"a.html": page("<p>an fx-mark here</p>"), "b.html": page("<p>fx-mark and [[x]]</p>"),
             "skip/c.html": page("<p>[[x]] <a href=\"gone.html\">x</a></p>")}
    store = make(tmp_path, files, {"patterns": [{"name": "an fx mark", "regex": "fx-mark"}, "not-a-pattern"],
                                   "exempt": ["b.html"], "skip": ["skip/*"]})
    assert found(store) == [("ERROR", "a.html", "shows an fx mark")]
    assert site_checks.check(store).pages == 2


def test_links_must_lead_somewhere(tmp_path):
    """@AC-check_site-3. A missing file and a missing place are reported; outside and script-built links are not."""
    store = make(tmp_path, {
        "a.html": page('<p id="top"><a href="gone.html">1</a> <a href="sub/b.html#nowhere">2</a> '
                       '<a href="sub/b.html?v=1#here">3</a> <a href="https://example.org/x">4</a> '
                       '<a href="#top">5</a> <a href="mailto:x">6</a> <a href="//example.org">7</a> '
                       '<a href="${made}.html">8</a> <a href="\' + made">9</a> <a href=\'" + made\'>10</a> '
                       '<a href="data.json#x">11</a> <a href="sub/../a.html#top">12</a> <a href="gone.html">13</a></p>'
                       '<script>var h = \'<a href="scripted.html">\';</script>'),
        "data.json": "{}",
        "sub/b.html": page('<p><a name="here"></a><a href="../a.html#top">up</a> <a href="./b.html">self</a></p>'),
        "sub/frag.html": '<section><a href="a.html">from the top</a> <a href="b.html">not here</a></section>'})
    assert found(store) == [
        ("ERROR", "a.html", "links gone.html, which isn't there"),
        ("ERROR", "a.html", "links a place in sub/b.html that page doesn't have"),
        ("ERROR", "sub/frag.html", "links b.html, which isn't there")]


def test_a_place_in_a_skipped_page_is_still_found(tmp_path):
    """@AC-check_site-3. A link into a file the checks skip is followed to that file."""
    store = make(tmp_path, {"a.html": page('<a href="skip/c.html#x">1</a> <a href="skip/c.html#y">2</a>'),
                            "skip/c.html": page('<p id="x">x</p>')}, {"skip": ["skip/*"]})
    assert found(store) == [("ERROR", "a.html", "links a place in skip/c.html that page doesn't have")]


def test_page_weight(tmp_path):
    """@AC-check_site-4. A page over the compressed budget is a warning, or an error when strict."""
    import random
    rng = random.Random(7)
    heavy = page("<p>" + "".join(rng.choice("abcdefghijklmnop") for _ in range(4000)) + "</p>")
    store = make(tmp_path, {"a.html": heavy, "b.html": page("<p>light</p>")}, {"page_kb": 1})
    (level, path, message), = found(store)
    assert (level, path) == ("WARN", "a.html") and message.endswith("KB compressed, over the 1 KB a page may be")
    assert found(make(tmp_path / "strict", {"a.html": heavy}, {"page_kb": 1, "strict": True}))[0][0] == "ERROR"
    assert found(make(tmp_path / "default", {"a.html": heavy})) == []


def test_element_count(tmp_path):
    """@AC-check_site-5. A page over the element limit is reported; template and noscript contents don't count."""
    body = "<p><br/><b>x</b></p><template><i>1</i><i>2</i></template><noscript><i>3</i></noscript>"
    store = make(tmp_path, {"a.html": page(body)}, {"elements": 9})
    assert found(store) == []
    store = make(tmp_path / "over", {"a.html": page(body)}, {"elements": 8})
    assert found(store) == [("WARN", "a.html", "has 9 elements, over the 8 a page may have")]
    many = make(tmp_path / "default", {"a.html": page("<i></i>" * 1500)})
    assert found(many)[0][2].startswith("has 1504 elements, over the 1500")


def cli(store: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_site.py"), "--store", str(store)],
                          capture_output=True, text=True, encoding="utf-8")


def test_check_command(tmp_path):
    """@AC-check_site-6. The command prints findings and a count, and exits 1 on an error or an unreadable store."""
    store = make(tmp_path, {"a.html": page("<p>[[x]]</p>")}, {"elements": 2})
    r = cli(store)
    assert r.returncode == 1
    assert "[ERROR] a.html: shows a double-bracket link\n" in r.stdout and "[WARN] a.html: has " in r.stdout
    assert r.stdout.endswith("1 page(s), 1 error(s), 1 warning(s)\n")
    clean = cli(make(tmp_path / "clean", {"a.html": page("<p>fine</p>")}))
    assert clean.returncode == 0 and clean.stdout == "1 page(s), 0 error(s), 0 warning(s)\n"
    (tmp_path / "empty").mkdir()
    r = cli(tmp_path / "empty")
    assert r.returncode == 1 and "nothing is rendered yet" in r.stderr
    (store / "render/site.yaml").write_text("- a\n", encoding="utf-8")
    assert "render/site.yaml must be a mapping" in cli(store).stderr
    with pytest.raises(site.RenderError):
        site_checks.check(tmp_path / "empty")
