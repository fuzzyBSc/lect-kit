"""Tests for revision history, stamps and the activity page, on made-up guides in
temporary git checkouts (family fx-dict, block kind fx-key, labels fx-*)."""
from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import test_guide_pages as gp  # noqa: E402
from lectkit import revisions, site  # noqa: E402
from lectkit.pages import activity  # noqa: E402

pytestmark = pytest.mark.usefixtures("kit_schemas")

FAMILIES = "families:\n  - {name: fx-dict, kind: dictionary, guides: 'guides/entries/*.md'}\n"
RULES = r"""
families:
  - {family: fx-dict, file: fx-dict/revisions.json}
ignore:
  lines: ['^\*\*SYL']
  fields: [staged]
sections:
  heading: '^\*\*([A-Z]+)\*\*'
  first: TOP
labels:
  first: fx-new
  other: fx-other
  rules:
    - {label: fx-more, blocks: [fx-key], change: more}
    - {label: fx-fewer, blocks: [fx-key], change: fewer}
    - {label: fx-meta, frontmatter: [pos]}
    - {label: fx-prose, prose: true}
    - {label: fx-links, links: true}
    - {label: fx-text, blocks: [fx-key], change: text, unless: [fx-more, fx-fewer]}
    - {label: fx-cite, blocks: [fx-key], fields: [reel, at], unless: [fx-more, fx-fewer]}
    - {label: fx-sections, sections: true}
  descriptions: {fx-new: First appearance, fx-prose: The writing changed}
"""
ID = ["-c", "user.name=fx", "-c", "user.email=fx-tester", "-c", "core.autocrlf=false",
      "-c", "commit.gpgsign=false"]


def git(store: Path, *args: str, date: str = "2030-01-01") -> None:
    env = {**os.environ, "GIT_AUTHOR_DATE": f"{date}T12:00:00 +0000",
           "GIT_COMMITTER_DATE": f"{date}T12:00:00 +0000"}
    subprocess.run(["git", "-C", str(store), *ID, *args], check=True, capture_output=True, env=env)


def write(store: Path, files: dict[str, str | None]) -> None:
    for rel, text in files.items():
        p = store / rel
        if text is None:
            p.unlink()
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8", newline="\n")


def commit(store: Path, date: str, files: dict[str, str | None]) -> None:
    write(store, files)
    git(store, "add", "-A", "guides")
    git(store, "commit", "-q", "--no-verify", "-m", "fx change", date=date)


@pytest.fixture
def store(tmp_path):
    s = tmp_path / "fx-open"
    write(s, {"render/guides.yaml": FAMILIES, "render/revisions.yaml": RULES})
    git(s, "init", "-q")
    return s


A = "guides/entries/a.md"


def record(store: Path, rel: str = A) -> dict:
    return revisions.history(store).records[rel]


def test_no_rules_and_no_checkout(tmp_path):
    """@AC-revisions-1. No rules: no history at all. Rules without a checkout: no record, and that is counted."""
    s = tmp_path / "fx-open"
    write(s, {"render/guides.yaml": FAMILIES, A: "### a\n"})
    assert revisions.history(s) is None
    write(s, {"render/revisions.yaml": RULES})
    hist = revisions.history(s)
    assert hist.records == {} and hist.counts["the store has no change history to read"] == 1
    (s / ".git").mkdir()                       # a folder git can't read is no history either
    assert revisions.history(s).records == {}
    store = gp.make(tmp_path / "pages", {"guides/entries/stema.md": "### stemA\n"})
    gp.render(store)
    assert 'class="revision"' not in gp.out(store, "fx-dict.html")
    write(store, {"render/revisions.yaml": RULES})
    rep = gp.render(store)
    assert 'class="revision"' not in gp.out(store, "fx-dict.html")
    assert not (store / "renderings/fx-dict/revisions.json").exists()
    assert rep.counts["fx-dict"]["the store has no change history to read"] == 1


def test_each_change_is_a_revision(store):
    """@AC-revisions-2. Three commits that change the guide are three numbered, dated revisions."""
    commit(store, "2030-01-05", {A: "### a\none\n"})
    commit(store, "2030-02-06", {A: "### a\ntwo\n"})
    commit(store, "2030-03-07", {A: "### a\nthree\n", "guides/entries/b.md": "### b\n"})
    rec = record(store)
    assert [(r["rev"], r["date"]) for r in rec["revisions"]] == [
        (1, "2030-01-05"), (2, "2030-02-06"), (3, "2030-03-07")]
    assert (rec["first"], rec["last"], rec["count"]) == ("2030-01-05", "2030-03-07", 3)
    assert record(store, "guides/entries/b.md")["count"] == 1
    assert revisions.history(store) is revisions.history(store)      # read once for a state


def test_ignored_changes_are_no_revision(store):
    """@AC-revisions-3. Ignored lines and fields, blank lines and trailing spaces don't count."""
    commit(store, "2030-01-05", {A: "---\npos: x\nstaged:\n  - one\n---\n### a\n**SYL** a.b\ntext\n"
                                    "```fx-key\ntext: t\nstaged: |\n  held\n  text\n```\n"})
    commit(store, "2030-01-09", {A: "---\npos: x\nstaged:\n  - two\n\n  - three\n---\n### a\r\n\n**SYL** ab\ntext  \n"
                                    "```fx-key\ntext: t\nstaged: other\n```\n"})
    assert record(store)["count"] == 1 and record(store)["last"] == "2030-01-05"


V = ["---\npos: p1\n---\n### a\nprose one\n**ONE**\n```fx-key\nreel: T1\nat: 1\ntext: x\n```\n",
     "---\npos: p1\n---\n### a\nprose one\n**ONE**\n```fx-key\nreel: T1\nat: 1\ntext: x\n```\n```fx-key\nreel: T2\n```\n",
     "---\npos: p1\n---\n### a\nprose one\n**ONE**\n```fx-key\nreel: T1\nat: 1\ntext: x\n```\n",
     "---\npos: p2\n---\n### a\nprose one\n**ONE**\n```fx-key\nreel: T1\nat: 1\ntext: x\n```\n",
     "---\npos: p2\n---\n### a\nprose two [[b|B]]\n**ONE**\n```fx-key\nreel: T1\nat: 1\ntext: x\n```\n",
     "---\npos: p2\n---\n### a\nprose two [[b|B]]\n**ONE**\n```fx-key\nreel: T1\nat: 1\ntext: y\n```\n",
     "---\npos: p2\n---\n### a\nprose two [[b|B]]\n**ONE**\n```fx-key\nreel: T1\nat: 2\ntext: y\n```\n",
     "---\npos: p2\n---\n### a\nprose two [[b|B]]\n**ONE**\n```fx-key\nreel: T1\nat: 2\ntext: y\n```\n**TWO**\n",
     "---\npos: p2\nmore:\n  - x\n---\n### a\nprose two [[b|B]]\n**ONE**\n```fx-key\nreel: T1\nat: 2\ntext: y\n```\n**TWO**\n"]


def test_labels_follow_the_shape_of_the_change(store):
    """@AC-revisions-4. Each rule's label where it fits, in order; unless holds one back; the other label where none fits."""
    for n, text in enumerate(V):
        commit(store, f"2030-01-{n + 1:02d}", {A: text})
    assert [r["labels"] for r in record(store)["revisions"]] == [
        ["fx-new"], ["fx-more"], ["fx-fewer"], ["fx-meta"], ["fx-prose", "fx-links"], ["fx-text"],
        ["fx-text", "fx-cite"], ["fx-sections"], ["fx-other"]]


def test_sections_carry_their_last_date(store):
    """@AC-revisions-5. A revision lists the sections it changed; each present section has its last date."""
    commit(store, "2030-01-05", {A: "### a\ntop\n**ONE** starts here\none\n**TWO**\ntwo\n**NONE**\n"})
    commit(store, "2030-02-06", {A: "### a\ntop\n**ONE** starts here\none\n**TWO**\ntwo changed\n**NONE**\n"})
    rec = record(store)
    assert [r["sections"] for r in rec["revisions"]] == [["ONE", "TOP", "TWO"], ["TWO"]]
    assert rec["section_last"] == {"TOP": "2030-01-05", "ONE": "2030-01-05", "TWO": "2030-02-06"}
    assert rec["revisions"][1]["labels"] == ["fx-prose"]


def test_renames_deletions_and_uncommitted_guides(store):
    """@AC-revisions-6. A rename keeps the history, a deletion ends it, an uncommitted guide has none and is counted."""
    commit(store, "2030-01-05", {"guides/entries/old.md": "### a\none\ntwo\nthree\n",
                                 "guides/entries/gone.md": "### g\n", "guides/other/x.md": "### x\n",
                                 "guides/entries/back.md": "### first life\n"})
    git(store, "mv", "guides/entries/old.md", A)
    commit(store, "2030-02-06", {"guides/entries/gone.md": None, "guides/entries/back.md": None})
    commit(store, "2030-03-07", {A: "### a\none\ntwo\nthree\nfour\n",
                                 "guides/entries/back.md": "### second life\n"})
    write(store, {"guides/entries/new.md": "### n\n"})
    hist = revisions.history(store)
    assert sorted(hist.records) == [A, "guides/entries/back.md"]
    assert [r["date"] for r in hist.records[A]["revisions"]] == ["2030-01-05", "2030-03-07"]
    assert hist.records["guides/entries/back.md"]["first"] == "2030-03-07"
    assert hist.counts["guides in no commit yet"] == 1


def test_public_record_can_start_late_or_redact(store):
    """@AC-revisions-7. Revisions before `since` and redacted ones are counted, not listed; one always is."""
    for n in (1, 2, 3):
        commit(store, f"2030-0{n}-05", {A: f"### a\n{n}\n", "guides/entries/b.md": f"### b\n{min(n, 2)}\n"})
    conf = yaml.safe_load(RULES)
    conf["since"] = "2030-02-01"
    conf["redactions"] = {A: ["2030-03-05"]}
    write(store, {"render/revisions.yaml": yaml.safe_dump(conf)})
    hist = revisions.history(store)
    pub = hist.public(A)
    assert [r["date"] for r in pub["revisions"]] == ["2030-02-05"]
    assert (pub["count"], pub["first"], pub["last"]) == (3, "2030-01-05", "2030-03-05")
    conf["since"] = "2031-01-01"
    write(store, {"render/revisions.yaml": yaml.safe_dump(conf)})
    hist = revisions.history(store)
    assert [r["rev"] for r in hist.public("guides/entries/b.md")["revisions"]] == [2]
    assert hist.public("guides/entries/none.md") is None


def test_seed_carries_earlier_history_forward(store):
    """@AC-revisions-8. The seed's revisions come first; the commit that brings the guide in is not one."""
    write(store, {"render/revision_seed.yaml": yaml.safe_dump({"entries": [
        {"guide": A, "revisions": [{"date": "2029-01-05", "labels": ["fx-new"], "sections": ["TOP", "ONE"]},
                                   {"date": "2029-06-01", "labels": ["fx-prose"], "sections": ["ONE"]}]},
        {"guide": "guides/entries/absent.md", "revisions": [{"date": "2029-01-05"}]}]})})
    commit(store, "2030-01-05", {A: "### a\n**ONE**\none\n**TWO**\ntwo\n", "guides/entries/b.md": "### b\n"})
    hist = revisions.history(store)
    assert hist.records[A]["count"] == 2 and hist.records[A]["last"] == "2029-06-01"
    assert hist.records[A]["section_last"] == {"TOP": "2029-01-05", "ONE": "2029-06-01", "TWO": "2029-01-05"}
    commit(store, "2030-02-06", {A: "### a\n**ONE**\none\n**TWO**\ntwo changed\n"})
    hist = revisions.history(store)
    assert [(r["rev"], r["date"], r["labels"]) for r in hist.records[A]["revisions"]] == [
        (1, "2029-01-05", ["fx-new"]), (2, "2029-06-01", ["fx-prose"]), (3, "2030-02-06", ["fx-prose"])]
    assert hist.records["guides/entries/b.md"]["revisions"][0]["labels"] == ["fx-new"]
    assert hist.counts["seeded guides the store doesn't hold"] == 1
    assert hist.counts["guides with history carried forward from the seed"] == 1


def _rules(**change) -> str:
    conf = yaml.safe_load(RULES)
    for path, value in change.items():
        at = conf
        *keys, last = path.split("__")
        for k in keys:
            at = at[k]
        if value is None:
            at.pop(last)
        else:
            at[last] = value
    return yaml.safe_dump(conf)


SEED_OK = {"guide": A, "revisions": [{"date": "2029-01-05"}]}


@pytest.mark.parametrize("rel, text, needle", [
    ("render/revisions.yaml", "a: [", "render/revisions.yaml: not valid YAML"),
    ("render/revisions.yaml", "- a\n", "render/revisions.yaml: expected a mapping"),
    ("render/revisions.yaml", _rules(extra=1), "doesn't know \\(extra\\)"),
    ("render/revisions.yaml", _rules(families=[]), "families must list"),
    ("render/revisions.yaml", _rules(families=[{"family": "fx-none"}]), "has no family fx-none"),
    ("render/revisions.yaml", _rules(ignore=[1]), "must each be a mapping"),
    ("render/revisions.yaml", _rules(wording=[1]), "must each be a mapping"),
    ("render/revisions.yaml", _rules(ignore__lines="x"), "lines must be a list"),
    ("render/revisions.yaml", _rules(ignore__lines=["("]), "a line pattern isn't a pattern"),
    ("render/revisions.yaml", _rules(ignore__fields="x"), "ignore: fields must be a list of names"),
    ("render/revisions.yaml", _rules(sections__heading="^x"), "needs a group"),
    ("render/revisions.yaml", _rules(labels__first=None), "labels needs 'first'"),
    ("render/revisions.yaml", _rules(labels__rules="x"), "rules must be a list"),
    ("render/revisions.yaml", _rules(labels__rules=[{"prose": True}]), "each rule needs a label"),
    ("render/revisions.yaml", _rules(labels__rules=[{"label": "l", "prose": True, "odd": 1}]), "doesn't know \\(odd\\)"),
    ("render/revisions.yaml", _rules(labels__rules=[{"label": "l", "prose": True, "links": True}]), "exactly one of"),
    ("render/revisions.yaml", _rules(labels__rules=[{"label": "l", "blocks": ["k"], "change": "odd"}]), "needs fields, or a change"),
    ("render/revisions.yaml", _rules(labels__descriptions=["x"]), "descriptions must be a mapping"),
    ("render/revisions.yaml", _rules(since="soon"), "since must be a date"),
    ("render/revisions.yaml", _rules(redactions={"g": "x"}), "redactions must map"),
    ("render/revision_seed.yaml", "entries: {}\n", "expected one key, entries"),
    ("render/revision_seed.yaml", yaml.safe_dump({"entries": [{"guide": A}]}), "needs a guide and a list"),
    ("render/revision_seed.yaml", yaml.safe_dump({"entries": [SEED_OK, SEED_OK]}), "is seeded twice"),
    ("render/revision_seed.yaml", yaml.safe_dump({"entries": [{"guide": A, "revisions": ["x"]}]}), "must be a mapping"),
    ("render/revision_seed.yaml", yaml.safe_dump({"entries": [{"guide": A, "revisions": [
        {"date": "2029-02-01"}, {"date": "2029-01-01"}]}]}), "oldest first"),
])
def test_bad_rules_or_seed_stop_the_render(store, rel, text, needle):
    """@AC-revisions-9. A rules or seed file the kit can't read stops with the file and the fault."""
    write(store, {rel: text})
    with pytest.raises(site.RenderError, match=needle):
        revisions.history(store)


WORDS = {"revision_count": "Fx rev {count}", "revision_last": "fx changed {date}",
         "revision_first": "fx first {date}", "date": "{day} {month} {year}",
         "months": [f"M{n}" for n in range(1, 13)]}
PAGES_RULES = RULES.replace("'^\\*\\*([A-Z]+)\\*\\*'", "'^\\*\\*([A-Za-z ]+)\\*\\*'")


def pages_store(tmp_path: Path, wording: dict = WORDS) -> Path:
    rules = yaml.safe_load(PAGES_RULES)
    rules["wording"] = wording
    body = "### stemA\ntop\n\n**Part One**\n\none\n\n**Part Two**\n\ntwo"
    s = gp.make(tmp_path, {"guides/entries/stema.md": body + "\n", "guides/entries/stemb.md": "### stemB\n",
                           "render/revisions.yaml": yaml.safe_dump(rules)})
    git(s, "init", "-q")
    git(s, "add", "guides")
    git(s, "commit", "-q", "--no-verify", "-m", "fx", date="2030-01-05")
    commit(s, "2030-03-07", {"guides/entries/stema.md": body + " changed\n"})
    write(s, {"guides/entries/new.md": "### new\n"})
    return s


def test_entry_carries_its_stamp(tmp_path):
    """@AC-revisions-10. An entry with a record ends with its count and dates; one without has no line."""
    s = pages_store(tmp_path)
    rep = gp.render(s)
    a = gp.out(s, "fx-dict/parts/fx-stema.html")
    assert ('<p class="revision" data-revisions="2" data-first="2030-01-05" data-last="2030-03-07">'
            '<span class="rev-count">Fx rev 2</span> · <span class="rev-last">fx changed '
            '<time datetime="2030-03-07">7 M3 2030</time></span> · <span class="rev-first">fx first '
            '<time datetime="2030-01-05">5 M1 2030</time></span></p>') in a
    b = gp.out(s, "fx-dict/parts/fx-stemb.html")
    assert "Fx rev 1" in b and "rev-last" not in b
    assert "revision" not in gp.out(s, "fx-dict/parts/fx-new.html")
    assert rep.counts["fx-dict"]["entries with a revision stamp"] == 2
    assert rep.counts["fx-dict"]["guides in no commit yet"] == 1
    rules = yaml.safe_load((s / "render/revisions.yaml").read_text(encoding="utf-8"))
    rules["wording"].pop("revision_last")
    write(s, {"render/revisions.yaml": yaml.safe_dump(rules)})
    with pytest.raises(site.RenderError, match="render/revisions.yaml: wording needs 'revision_last'"):
        gp.render(s)
    assert revisions.date_words("2030-03-07", {}) == "2030-03-07"


def test_section_headings_carry_a_date(tmp_path):
    """@AC-revisions-11. A bold heading line that names a dated section is followed by the date, in the wording's pattern."""
    s = pages_store(tmp_path, {**WORDS, "section_changed": "fx moved {date}",
                               "section_unchanged": "fx as first {date}"})
    rep = gp.render(s)
    a = gp.out(s, "fx-dict/parts/fx-stema.html")
    assert ('<p><strong>Part One</strong> <span class="section-age" data-changed="2030-01-05">fx as first '
            '<time datetime="2030-01-05">5 M1 2030</time></span>') in a
    assert '<strong>Part Two</strong> <span class="section-age" data-changed="2030-03-07">fx moved <time' in a
    assert rep.counts["fx-dict"]["section headings with a date"] == 2
    assert revisions.mark_sections("<p><strong>Other</strong></p>", revisions.history(s).public(
        "guides/entries/stema.md"), {"section_changed": "x {date}"}) == ("<p><strong>Other</strong></p>", 0)
    s2 = pages_store(tmp_path / "plain")
    gp.render(s2)
    assert "section-age" not in gp.out(s2, "fx-dict.html")


def test_public_record_file(tmp_path):
    """@AC-revisions-12. The file has the labels' descriptions and each entry's record by anchor, and no commit id."""
    s = pages_store(tmp_path)
    gp.render(s)
    text = gp.out(s, "fx-dict/revisions.json")
    doc = json.loads(text)
    assert doc["labels"] == {"fx-new": "First appearance", "fx-prose": "The writing changed"}
    assert sorted(doc["entries"]) == ["fx-stema", "fx-stemb"]
    assert doc["entries"]["fx-stema"] == {
        "first": "2030-01-05", "last": "2030-03-07", "count": 2,
        "section_last": {"TOP": "2030-01-05", "Part One": "2030-01-05", "Part Two": "2030-03-07"},
        "revisions": [{"date": "2030-01-05", "labels": ["fx-new"], "sections": ["Part One", "Part Two", "TOP"], "rev": 1},
                      {"date": "2030-03-07", "labels": ["fx-prose"], "sections": ["Part Two"], "rev": 2}]}
    head = subprocess.run(["git", "-C", str(s), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    assert head and head not in text and head[:7] not in text


ACTIVITY = ("file: fx-activity.html\ntitle: Fx activity\n"
            "bands:\n  - {days: 0, label: Fx today}\n  - {days: 30, label: Fx lately}\n  - {label: Fx before}\n"
            "column_entry: Fx entry\ncolumn_changed: Fx when\ncolumn_revisions: Fx revs\ncolumn_labels: Fx what\n"
            "column_sections: Fx where\nlabel_names: {fx-prose: Fx writing}\n")


def test_activity_page_groups_by_age(tmp_path, monkeypatch):
    """@AC-revisions-13. Each stamped entry is listed once under the first band its age fits, with its link, date, count, labels and sections."""
    s = pages_store(tmp_path)
    write(s, {"render/pages/activity.yaml": ACTIVITY})
    monkeypatch.setattr(revisions, "today", lambda: datetime.date(2030, 3, 7))
    rep = site.render(s, [activity.PAGE] + gp.guide_pages.pages(s))
    text = gp.out(s, "fx-activity.html")
    assert text.index("Fx today") < text.index("Fx before") and "Fx lately" not in text
    today = text[text.index('id="band-1"'):text.index('id="band-3"')]
    assert ('<tr><td><a href="fx-dict.html#fx-stema">stema</a></td><td class="when"><time datetime="2030-03-07">'
            '7 M3 2030</time></td><td class="num">2</td><td>Fx writing</td><td class="mute">Part Two</td></tr>') in today
    assert "fx-stemb" not in today and text.count("fx-dict.html#fx-stemb") == 1 and "<td>fx-new</td>" in text
    assert rep.counts["activity"]["entries listed"] == 2 and "fx-new.html" not in text
    write(s, {"render/pages/activity.yaml": ACTIVITY.replace("  - {label: Fx before}\n", ""),
              "render/pages/fx-dict.yaml": None})
    rep = site.render(s, [activity.PAGE] + gp.guide_pages.pages(s))
    text = gp.out(s, "fx-activity.html")
    assert "<td>stema</td>" in text and "stemb" not in text
    assert rep.counts["activity"]["entries older than every band, not listed"] == 1
    write(s, {"render/pages/activity.yaml": ACTIVITY.replace("label: Fx today", "days_only: 1")})
    with pytest.raises(site.RenderError, match="page activity: its wording needs 'bands'"):
        site.render(s, [activity.PAGE])


def test_activity_page_with_nothing_to_show(tmp_path):
    """@AC-revisions-14. With no rules, or no history, the page is not written and that is reported."""
    s = gp.make(tmp_path, {"guides/entries/stema.md": "### stemA\n", "render/pages/activity.yaml": ACTIVITY})
    rep = site.render(s, [activity.PAGE])
    assert rep.unwritten == ["activity"] and not (s / "renderings/fx-activity.html").exists()
    assert rep.counts["activity"]["stores with no revision history to show"] == 1
    write(s, {"render/revisions.yaml": RULES})
    assert site.render(s, [activity.PAGE]).unwritten == ["activity"]


def test_git_that_cannot_answer_is_no_history(store, monkeypatch):
    """@AC-revisions-1. Where git can't be run, or can't give a guide's text, there is no record and no error."""
    commit(store, "2030-01-05", {A: "### a\n"})
    real = revisions._git
    monkeypatch.setattr(revisions, "_git", lambda s, *a, **k: None if a[0] == "cat-file" else real(s, *a, **k))
    assert revisions.history(store).records == {}
    monkeypatch.setattr(revisions, "_git", real)

    def no_git(*a, **k):
        raise OSError("no git here")
    monkeypatch.setattr(revisions.subprocess, "run", no_git)
    hist = revisions.history(store)
    assert hist.records == {} and hist.counts["the store has no change history to read"] == 1
    assert isinstance(revisions.today(), datetime.date)


def two_stores(tmp_path: Path):
    import test_audience_site as au
    reg = au.setup(tmp_path, built=())
    reg.write_text(au.REG.replace("sees: [fx-open], store: {path: stores/fx-b", "sees: [fx-open, fx-a], store: {path: stores/fx-b"),
                   encoding="utf-8")
    low, high = au.store(reg, "fx-open"), au.store(reg, "fx-a")
    write(low, {"render/guides.yaml": FAMILIES, "render/revisions.yaml": RULES})
    git(low, "init", "-q")
    commit(low, "2030-01-05", {A: "### a\none\n"})
    return au, reg, low, high


def test_history_for_an_audience_of_several_stores(tmp_path):
    """@AC-revisions-15. From a view, each guide's history is its own store's; a store that is no checkout has none."""
    au, reg, low, high = two_stores(tmp_path)
    b = "guides/entries/b.md"
    git(high, "init", "-q")
    commit(high, "2030-02-06", {b: "### b\none\n"})
    commit(high, "2030-03-07", {b: "### b\ntwo\n"})
    write(au.store(reg, "fx-b"), {"guides/entries/c.md": "### c\n"})
    hist = revisions.history(au.view(reg, "fx-b"))
    assert [r["date"] for r in hist.records[A]["revisions"]] == ["2030-01-05"]
    assert [r["date"] for r in hist.records[b]["revisions"]] == ["2030-02-06", "2030-03-07"]
    assert sorted(hist.records) == [A, b] and hist.counts["guides in no commit yet"] == 1
    commit(low, "2030-04-08", {A: "### a\ntwo\n"})
    again = revisions.history(au.view(reg, "fx-b"))
    assert again is not hist and again.records[A]["count"] == 2 and again.records[b]["count"] == 2


def test_view_of_the_lowest_tier_has_the_stores_history(tmp_path):
    """@AC-revisions-16. The open tier's history is the same read from its store and from its view."""
    au, reg, low, _ = two_stores(tmp_path)
    commit(low, "2030-02-06", {A: "### a\ntwo\n"})
    assert revisions.history(au.view(reg, "fx-open")).records == revisions.history(low).records
    assert revisions.history(low).records[A]["count"] == 2


def test_a_guide_a_higher_tier_adds_to_keeps_its_own_history(tmp_path):
    """@AC-revisions-17. A layer's commits are no part of the guide's history."""
    au, reg, low, high = two_stores(tmp_path)
    git(high, "init", "-q")
    commit(high, "2030-02-06", {A: "more\n"})
    commit(high, "2030-03-07", {A: "more still\n"})
    hist = revisions.history(au.view(reg, "fx-a"))
    assert [r["date"] for r in hist.records[A]["revisions"]] == ["2030-01-05"]
    assert revisions.history(au.view(reg, "fx-open")).records == hist.records
