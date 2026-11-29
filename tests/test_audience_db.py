"""Tests for lectkit.audience_db, on abstract fixtures only (lect id fx)."""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from lectkit import audience_db as adb, tiers  # noqa: E402

FX_TIERS = """\
register: 1
tiers:
  - {id: fx-open, name: Open, sees: [], store: {path: stores/fx-open, remote: allowed}}
  - {id: fx-a, name: A, sees: [fx-open], store: {path: stores/fx-a, remote: allowed}}
  - {id: fx-c, name: C, sees: [fx-open, fx-a], store: {path: stores/fx-c, remote: none}}
  - {id: fx-p, name: P, sees: [fx-open], store: {path: stores/fx-p, remote: none}}
"""
REL = "lexicon/fx-nouns.yaml"
FILES = {
    "fx-open": {REL: "entries:\n- id: stemA\n  senses:\n  - id: stemA-s1\n    gloss: open gloss wordone\n",
                "fx-readme.md": "A shared line held in the open store.\n"},
    "fx-a": {REL: "entries:\n- id: stemA\n  senses:\n  - id: stemA-s1\n    gloss: open gloss wordone\n"
                  "  - id: stemA-s2\n    gloss: glossqz added at tier a here\n"},
    "fx-c": {REL: "# a comment fxcomment held at c\nentries:\n- id: stemB\n  count: 42\n"
                  "  senses:\n  - id: stemB-s1\n    gloss: glossqy\n",
             "fx-note.md": "A short note: fxnote.\n",
             "fx-image.png": b"\x89PNG\r\n\x1a\n\xff\x00"},
    "fx-p": {REL: "entries:\n- id: stemP\n"},
}


def setup(tmp_path: Path, files=FILES):
    reg_file = tmp_path / "fx-tiers.yaml"
    reg_file.write_text(FX_TIERS, encoding="utf-8")
    for t, fs in files.items():
        for rel, body in fs.items():
            f = tmp_path / "stores" / t / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(body, bytes):
                f.write_bytes(body)
            else:
                f.write_text(body, encoding="utf-8")
    reg = tiers.load(reg_file)
    assert reg.problems == []
    return reg, reg_file


def build(tmp_path, audience="fx-c"):
    reg, _ = setup(tmp_path)
    out = tmp_path / "build" / f"{audience}.sqlite"
    rep = adb.build(reg, audience, out)
    return adb.AudienceDB(out), rep


def test_model_tiers_come_from_location(tmp_path):
    """@AC-audience_db-1, @AC-audience_db-4, @AC-audience_db-5, @AC-audience_db-6. Material keeps the tier that added it."""
    db, rep = build(tmp_path)
    with db:
        assert rep.tiers == ["fx-open", "fx-a", "fx-c"]
        # A higher tier never restates: what its copy writes is its material.
        assert db.model_tiers("open gloss wordone") == {"fx-open", "fx-a"}   # written again at fx-a
        assert db.model_tiers("glossqz added at tier a here") == {"fx-a"}
        assert db.model_tiers("GLOSSQY") == {"fx-c"}
        assert db.model_tiers("42") == {"fx-c"}                       # numbers are content
        assert db.model_tiers("count") == {"fx-c"}     # keys are recorded at their tier
        assert db.model_tiers("stemB") == {"fx-c"}                    # ids
        assert db.model_tiers("a comment fxcomment held at c") == {"fx-c"}
        assert db.model_tiers("A short note: fxnote.") == {"fx-c"}    # short notes too


def test_source_values_keep_store_file_and_line(tmp_path):
    """@AC-audience_db-3. Source rows keep store, file and line."""
    db, _ = build(tmp_path)
    with db:
        rows = set(db.con.execute(
            "SELECT tier, rel, line, kind FROM source_value WHERE norm = 'glossqy'"))
        assert rows == {("fx-c", REL, 7, "scalar")}
        rows = set(db.con.execute(
            "SELECT tier, line FROM source_value WHERE norm = 'open gloss wordone' AND kind='scalar'"))
        assert rows == {("fx-open", 5), ("fx-a", 5)}


def test_peer_store_is_not_read(tmp_path):
    """@AC-audience_db-1. A peer store isn't read."""
    db, _ = build(tmp_path)
    with db:
        assert db.model_tiers("stemP") == set()
        assert db.con.execute("SELECT count(*) FROM source_value WHERE tier = 'fx-p'").fetchone() == (0,)


def test_a_key_added_to_a_lower_mapping_is_content(tmp_path):
    """@AC-audience_db-5. A key added above is content."""
    files = {**FILES, "fx-c": {REL: "entries:\n- id: stemA\n  fxkeyqk: 1\n"}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        assert db.model_tiers("fxkeyqk") == {"fx-c"}


def test_passages(tmp_path):
    """@AC-audience_db-8. Passages keep their value's tier."""
    db, _ = build(tmp_path)
    with db:
        hits = db.con.execute("SELECT DISTINCT v.tier FROM model_passage p JOIN model_value v "
                              "ON v.id = p.value_id WHERE p.norm = 'glossqz added at tier a'").fetchall()
        assert hits == [("fx-a",)]


def test_media_is_skipped_and_recorded(tmp_path):
    """@AC-audience_db-23. Media is counted and left out."""
    db, rep = build(tmp_path)
    with db:
        assert rep.skipped_media == 1
        assert db.con.execute("SELECT tier, rel FROM skipped_file").fetchall() == [("fx-c", "fx-image.png")]


def test_leak_query_shape(tmp_path):
    """@AC-audience_db-18. A value in fx-open's store that equals material fx-c added is a candidate leak.
    A value fx-c only restates from below isn't, and a key fx-c uses that fx-open also
    uses as a key is a field name."""
    files = {**FILES, "fx-open": {**FILES["fx-open"], "fx-leaked.md": "glossqy\nopen gloss wordone\n"}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        q = """SELECT s.rel, s.line FROM source_value s
               WHERE s.tier = 'fx-open'
                 AND EXISTS (SELECT 1 FROM model_value m WHERE m.norm = s.norm AND m.tier = 'fx-c'
                             AND NOT (m.kind = 'key' AND EXISTS (
                                 SELECT 1 FROM model_value k WHERE k.kind = 'key'
                                 AND k.norm = m.norm AND k.tier = 'fx-open')))"""
        assert db.con.execute(q).fetchall() == [("fx-leaked.md", 1)]


def test_refuses_an_output_inside_any_store(tmp_path):
    """@AC-audience_db-24. No database inside a store."""
    reg, _ = setup(tmp_path)
    for t in ("fx-open", "fx-a", "fx-c", "fx-p"):
        with pytest.raises(adb.BuildError, match="inside a store"):
            adb.build(reg, "fx-c", tmp_path / "stores" / t / "fx-db.sqlite")


def test_absent_store_stops_the_build(tmp_path):
    """@AC-audience_db-2. An absent store stops the build."""
    import shutil
    reg, _ = setup(tmp_path)
    shutil.rmtree(tmp_path / "stores" / "fx-a")
    with pytest.raises(adb.BuildError, match="not on this machine: fx-a"):
        adb.build(reg, "fx-c", tmp_path / "build" / "fx-c.sqlite")


@pytest.mark.parametrize("rel, body, msg", [
    ("fx-doc.pdf", b"%PDF\xff\xfe\x00", "can't be read as UTF-8"),
    ("fx-bad.yaml", "a: [1\n", "not valid YAML"),
    ("fx-dup.yaml", "glossqy: 1\nglossqy: 2\n", "not valid YAML"),
])
def test_unreadable_files_stop_the_build_without_showing_content(tmp_path, rel, body, msg):
    """@AC-audience_db-22. Errors name the file, not its content."""
    files = {**FILES, "fx-c": {**FILES["fx-c"], rel: body}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    with pytest.raises(adb.BuildError, match=msg) as e:
        adb.build(reg, "fx-c", out)
    assert "glossqy" not in str(e.value) and rel in str(e.value)
    assert not out.exists() and not out.with_name(out.name + ".building").exists()


def test_a_file_that_doesnt_compose_names_only_the_file(tmp_path):
    """@AC-audience_db-22. A file that doesn't compose stops the build."""
    files = {**FILES, "fx-a": {REL: "entries:\n- id: stemA\n  senses: glossqx\n"}}
    reg, _ = setup(tmp_path, files)
    with pytest.raises(adb.BuildError, match="doesn't compose") as e:
        adb.build(reg, "fx-c", tmp_path / "build" / "fx-c.sqlite")
    assert "glossqx" not in str(e.value) and "stemA" not in str(e.value)


def test_symlinks_are_refused(tmp_path):
    """@AC-audience_db-20. Symbolic links stop the build."""
    reg, _ = setup(tmp_path)
    link = tmp_path / "stores" / "fx-c" / "fx-link.md"
    try:
        os.symlink(tmp_path / "fx-tiers.yaml", link)
    except (OSError, NotImplementedError):
        pytest.skip("this machine can't create symbolic links")
    with pytest.raises(adb.BuildError, match="symbolic links"):
        adb.build(reg, "fx-c", tmp_path / "build" / "fx-c.sqlite")


def test_cli(tmp_path, capsys):
    """@AC-audience_db-25. The command prints counts only."""
    import build_audience_db as cli
    _, reg_file = setup(tmp_path)
    out = tmp_path / "build" / "fx-c.sqlite"
    assert cli.main(["--register", str(reg_file), "--audience", "fx-c", "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "[BUILT] fx-c" in printed and "glossqy" not in printed
    # Rebuilding over an open database fails cleanly on systems that lock it.
    held = sqlite3.connect(out)
    code = cli.main(["--register", str(reg_file), "--audience", "fx-c", "--out", str(out)])
    held.close()
    assert code in (0, 1)
    assert not out.with_name(out.name + ".building").exists()


def test_restricted_keys_and_files_held_only_above(tmp_path):
    """@AC-audience_db-5. Keys and files held only above."""
    files = {**FILES, "fx-c": {**FILES["fx-c"],
             REL: "entries:\n- id: stemQ\n  info:\n    fxkeyq1: true\n    fxkeyq2: null\n",
             "fx-only-c.yaml": "fxtopq:\n  fxnestq: plain\n"}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        for k in ("fxkeyq1", "fxkeyq2", "fxtopq", "fxnestq"):
            assert db.model_tiers(k) == {"fx-c"}, k
        line = db.con.execute("SELECT line FROM model_value WHERE norm = 'fxkeyq2'").fetchone()
        assert line == (5,)


def test_comments_are_read_outside_scalars(tmp_path):
    """@AC-audience_db-9. Comments are read outside scalars."""
    body = "a: x # fxcmtq\nnote: 'has # fxnotq'\nb: |\n  # fxblkq\n  y\n"
    files = {**FILES, "fx-c": {"fx-cmt.yaml": body}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        rows = db.con.execute("SELECT line, norm FROM model_value WHERE kind = 'comment'").fetchall()
        assert rows == [(1, "fxcmtq")]


def test_model_rows_point_at_the_adding_line(tmp_path):
    """@AC-audience_db-4. Model rows point at the adding line."""
    db, _ = build(tmp_path)
    with db:
        assert db.con.execute(
            "SELECT tier, line FROM model_value WHERE norm = 'glossqz added at tier a here'"
        ).fetchone() == ("fx-a", 7)


def test_wrapped_passages_in_notes(tmp_path):
    """@AC-audience_db-8. A passage wrapping across lines matches."""
    files = {**FILES, "fx-c": {"fx-wrap.md": "one two three\nfour five six\n"}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        assert db.con.execute(
            "SELECT count(*) FROM model_passage WHERE norm = 'two three four five six'"
        ).fetchone() == (1,)


def test_multiple_documents_stop_the_build(tmp_path):
    """@AC-audience_db-21. A YAML file holding more than one document stops the build."""
    files = {**FILES, "fx-c": {"fx-odd.yaml": "a: 1\n---\nb: 2\n"}}
    reg, _ = setup(tmp_path, files)
    with pytest.raises(adb.BuildError, match="more than one YAML document"):
        adb.build(reg, "fx-c", tmp_path / "build" / "fx-c.sqlite")


def test_refuses_an_output_inside_a_git_working_tree(tmp_path):
    """@AC-audience_db-24. No database inside a git working tree."""
    reg, _ = setup(tmp_path)
    (tmp_path / "fx-repo" / ".git").mkdir(parents=True)
    with pytest.raises(adb.BuildError, match="git working tree"):
        adb.build(reg, "fx-c", tmp_path / "fx-repo" / "fx-c.sqlite")


def test_every_table_and_row_carries_a_tier(tmp_path):
    """@AC-audience_db-17. Every table and row carries a tier."""
    db, rep = build(tmp_path)
    with db:
        assert db.classification == "fx-c"
        tables = [r[0] for r in db.con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        assert set(tables) == {"meta", "source_value", "model_value", "model_passage", "skipped_file",
                               "undescribed_picture"}
        for t in tables:
            cols = {r[1]: r[3] for r in db.con.execute(f"PRAGMA table_info({t})")}
            assert cols.get("tier") == 1, t          # present, and NOT NULL
            tiers_held = {r[0] for r in db.con.execute(f"SELECT DISTINCT tier FROM {t}")}
            assert tiers_held <= set(rep.tiers), t
        mismatched = db.con.execute(
            "SELECT count(*) FROM model_passage p JOIN model_value v ON v.id = p.value_id "
            "WHERE p.tier != v.tier").fetchone()[0]
        assert mismatched == 0
        assert db.con.execute("SELECT DISTINCT tier FROM model_passage WHERE norm = "
                              "'glossqz added at tier a'").fetchall() == [("fx-a",)]


@pytest.mark.parametrize("tamper", [
    "INSERT INTO source_value VALUES ('fx-p', 'x.md', 1, 'line', 'x', 'x', NULL)",
    "UPDATE model_passage SET tier = 'fx-open' WHERE tier = 'fx-c'",
])
def test_opening_a_database_checks_its_tiers(tmp_path, tamper):
    """@AC-audience_db-17. Opening a database checks its tiers."""
    reg, _ = setup(tmp_path)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    con = sqlite3.connect(out)
    con.execute(tamper)
    con.commit()
    con.close()
    with pytest.raises(adb.BuildError):
        adb.AudienceDB(out)


def test_a_git_store_is_read_by_what_git_holds(tmp_path):
    """@AC-audience_db-19. A git store is what git holds."""
    import subprocess
    reg, _ = setup(tmp_path)
    store = tmp_path / "stores" / "fx-c"
    subprocess.run(["git", "init", "-q", str(store)], check=True, capture_output=True)
    (store / ".gitignore").write_text("fx-cache/\n", encoding="utf-8")
    (store / "fx-cache").mkdir()
    (store / "fx-cache" / "fx-junk.bin").write_bytes(b"\xff\xfe\x00\x80")   # ignored: not read
    (store / "fx-new.md").write_text("fxnewq untracked but not ignored\n", encoding="utf-8")
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)                       # the ignored binary doesn't stop it
    with adb.AudienceDB(out) as db:
        assert db.model_tiers("fxnewq untracked but not ignored") == {"fx-c"}
        assert db.con.execute("SELECT count(*) FROM source_value WHERE rel LIKE 'fx-cache/%'"
                              ).fetchone() == (0,)


def test_a_text_file_is_layered_line_by_line(tmp_path):
    """@AC-audience_db-7. Text files are layered line by line."""
    files = {**FILES,
             "fx-open": {**FILES["fx-open"], "fx-shared.md": "one shared line here\n"},
             "fx-c": {**FILES["fx-c"], "fx-shared.md": "one shared line here\nfxonlyc line\n"}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        assert db.model_tiers("one shared line here") == {"fx-open", "fx-c"}   # fx-c writes it too
        assert db.model_tiers("fxonlyc line") == {"fx-c"}



@pytest.mark.parametrize("pat, rel, hit", [
    ("README.md", "README.md", True),
    ("README.md", "paradigm/README.md", True),          # a bare name matches at any depth
    ("/README.md", "README.md", True),
    ("/README.md", "paradigm/README.md", False),        # a leading slash anchors
    ("**/README.md", "notREADME.md", False),
    ("**/README.md", "a/b/README.md", True),
    ("**/README.md", "README.md", True),
    ("a/**/b.md", "a/xb.md", False),
    ("a/**/b.md", "a/b.md", True),
    ("a/**/b.md", "a/x/y/b.md", True),
    ("docs/", "docs/x/y.md", True),
    ("docs/", "docsx/y.md", False),
    ("a/**", "a/x/y.md", True),
    ("*.pyc", "a/b.pyc", True),
    ("?.md", "ab.md", False),
    ("READ*.md", "sub/READX.md", True),
])
def test_exclusion_patterns(pat, rel, hit):
    """@AC-audience_db-14. How exclusion patterns match."""
    assert adb.excluded([pat], rel) is hit


@pytest.mark.parametrize("line", ["!keep.md", "docs/a#b", "[ab].md", "a\\b.md"])
def test_unsupported_exclusion_syntax_is_an_error(line):
    """@AC-audience_db-14. Unsupported pattern syntax is an error."""
    with pytest.raises(adb.BuildError, match="unsupported"):
        adb.parse_patterns(line + "\n")


def test_exclusion_comments_and_blanks():
    """@AC-audience_db-14. Comments and blank lines in the list."""
    assert adb.parse_patterns("# a comment\n\n/README.md\n") == ["/README.md"]


def test_lines_without_letters_or_digits_arent_material(tmp_path):
    """@AC-audience_db-10. Lines without letters or digits."""
    files = {**FILES, "fx-c": {**FILES["fx-c"], "fx-c-table.md": "---\n| --- | --- |\nfxrowq cell\n"}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        assert db.model_tiers("---") == set() and db.model_tiers("| --- | --- |") == set()
        assert db.model_tiers("fxrowq cell") == {"fx-c"}
        assert db.con.execute("SELECT count(*) FROM source_value WHERE norm = '---'").fetchone()[0] >= 1


def test_a_tiers_kit_folder_is_its_material_whether_or_not_it_is_the_audience(tmp_path):
    """@AC-audience_db-11. Each tier's .lectkit/ is its material, the audience's own included;
    the audience's scan key and reports aren't read, and no tier's reports are material."""
    report = "fxreportq line\n"
    files = {**FILES, "fx-c": {**FILES["fx-c"], ".lectkit/fx-kit.md": "fxkitc line\n",
                               ".lectkit/scan_key": "ab" * 32 + "\n",
                               ".lectkit/reports/fx-report.txt": report},
             "fx-a": {**FILES["fx-a"], ".lectkit/fx-kit.md": "fxkita line\n",
                      ".lectkit/reports/fx-report.txt": report}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        assert db.model_tiers("fxkitc line") == {"fx-c"}
        assert db.model_tiers("fxkita line") == {"fx-a"}
        assert db.model_tiers("fxreportq line") == set()            # no tier's reports
        own = {r for (r,) in db.con.execute("SELECT DISTINCT rel FROM source_value WHERE tier = "
                                            "'fx-c' AND rel LIKE '.lectkit/%'")}
        assert own == {".lectkit/fx-kit.md"}                         # no key, no reports
        assert db.con.execute("SELECT count(*) FROM source_value WHERE tier = 'fx-a' AND rel = "
                              "'.lectkit/reports/fx-report.txt'").fetchone() == (2,)   # screened: its name and its line
    c = tmp_path / "stores" / "fx-c"
    before = adb.store_digest("fx-c", c, skip_kit=True)
    (c / ".lectkit" / "reports" / "fx-report.txt").write_text("another\n", encoding="utf-8")
    assert adb.store_digest("fx-c", c, skip_kit=True) == before      # a report makes nothing stale
    (c / ".lectkit" / "fx-kit.md").write_text("changed\n", encoding="utf-8")
    assert adb.store_digest("fx-c", c, skip_kit=True) != before


def test_store_digests_follow_each_store(tmp_path):
    """@AC-audience_db-12. A digest per store read, changed by a file or the exclusion list."""
    reg, _ = setup(tmp_path)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        before = db.digests
    assert set(before) == {"fx-open", "fx-a", "fx-c"}
    (tmp_path / "stores" / "fx-a" / REL).write_text("entries:\n- id: stemA\n", encoding="utf-8")
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        after = db.digests
    assert after["fx-a"] != before["fx-a"]
    assert after["fx-open"] == before["fx-open"] and after["fx-c"] == before["fx-c"]
    kit = tmp_path / "stores" / "fx-a" / ".lectkit" / "not_material.txt"
    kit.parent.mkdir(parents=True, exist_ok=True)
    kit.write_text("fx-readme.md\n", encoding="utf-8")
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        assert db.digests["fx-a"] != after["fx-a"]


def test_a_tiers_excluded_files_are_source_but_not_material(tmp_path):
    """@AC-audience_db-13. Files a tier lists as not its material are read as source only."""
    files = {**FILES,
             "fx-open": {**FILES["fx-open"], ".lectkit/not_material.txt": "fx-readme.md\n"},
             "fx-c": {**FILES["fx-c"], ".lectkit/not_material.txt": "# fx comment\nfx-note.md\n"}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        assert db.model_tiers("A short note: fxnote.") == set()
        assert db.model_tiers("glossqy") == {"fx-c"}                  # the rest is material
        assert db.con.execute("SELECT count(*) FROM source_value WHERE tier = 'fx-c' "
                              "AND rel = 'fx-note.md' AND line > 0").fetchone() == (1,)
        # A lower store's README is still read as source, so it's screened whole.
        assert db.con.execute("SELECT count(*) FROM source_value WHERE tier = 'fx-open' "
                              "AND rel = 'fx-readme.md' AND line > 0").fetchone() == (1,)
        assert db.model_tiers("fx-readme.md") == set()   # the list itself isn't material


def test_short_values_of_structure_fields_arent_material(tmp_path):
    """@AC-audience_db-15. Listed structure fields: short values and closed frontmatter lines."""
    files = {**FILES, "fx-c": {
        ".lectkit/structure.yaml": "fields: [status]\n",
        "fx-st.yaml": "entries:\n- id: fxs1\n  status: fxdraftq\n  w: fxkeepq\n"
                      "- id: fxs2\n  status: fxone fxtwo fxthree fxfour\n",
        "fx-st.md": "---\nstatus: fxmdq\ntitle: fxtitleq\n---\nfxbodyq\n",
        "fx-open.md": "---\nstatus: fxopenfenceq\n"}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        assert db.model_tiers("fxdraftq") == set()
        assert db.model_tiers("fxkeepq") == {"fx-c"}
        assert db.model_tiers("fxone fxtwo fxthree fxfour") == {"fx-c"}   # long: content
        assert db.model_tiers("status: fxmdq") == set()
        assert db.model_tiers("fxtitleq") == {"fx-c"}       # frontmatter is read by its values
        assert db.model_tiers("status: fxopenfenceq") == {"fx-c"}         # unclosed: no frontmatter
        assert db.con.execute("SELECT count(*) FROM source_value WHERE norm = 'fxdraftq'"
                              ).fetchone() == (1,)


def test_a_term_registers_rules_and_keys_arent_material(tmp_path):
    """@AC-audience_db-16. In a term register, terms and keys aren't material; labels are."""
    reg, reg_file = setup(tmp_path)
    reg_file.write_text(FX_TIERS.replace(
        "store: {path: stores/fx-c, remote: none}}",
        "store: {path: stores/fx-c, remote: none}, terms: [stores/fx-c/fx-terms.yaml]}"),
        encoding="utf-8")
    (tmp_path / "stores" / "fx-c" / "fx-terms.yaml").write_text(
        "terms:\n- term: fxtermq\n  variants: [fxvarq]\n  label: fx label words here\n",
        encoding="utf-8")
    reg = tiers.load(reg_file)
    assert reg.problems == []
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        for rule in ("fxtermq", "fxvarq", "terms", "term", "label"):
            assert db.model_tiers(rule) == set(), rule
        assert db.model_tiers("fx label words here") == {"fx-c"}
        assert db.con.execute("SELECT count(*) FROM source_value WHERE norm = 'fxtermq'"
                              ).fetchone() == (1,)



def test_an_aliased_value_is_recorded_once_at_its_anchor(tmp_path):
    """@AC-audience_db-26. An aliased value is recorded once, at its anchor's line."""
    files = {**FILES, "fx-c": {"fx-alias.yaml": "a: &x {w: fxaliasq}\nb: *x\nc: *x\n"}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        rows = db.con.execute("SELECT line FROM source_value WHERE norm = 'fxaliasq'").fetchall()
        assert rows == [(1,)]
        assert db.model_tiers("fxaliasq") == {"fx-c"}


def test_kit_files_never_layer_across_tiers(tmp_path):
    """@AC-audience_db-4. Kit folders belong to their own tier and never layer across tiers."""
    files = {**FILES,
             "fx-open": {**FILES["fx-open"], ".lectkit/fxsettings.yaml": "fxkey: [a, b]\n"},
             "fx-a": {**FILES["fx-a"], ".lectkit/fxsettings.yaml": "fxkey: {x: 1}\n"}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)                     # a layered file would differ in type here
    with adb.AudienceDB(out) as db:
        assert "fx-a" in db.model_tiers("fxkey")    # each copy is still its tier's material


def test_a_field_a_file_names_for_itself_is_a_field_name_there(tmp_path):
    """@AC-audience_db-27. `source.spelling_field` makes its field a field name in that file only."""
    reg_rel = "paradigm/historical_spelling_fx.yaml"
    files = {**FILES,
             "fx-open": {**FILES["fx-open"],
                         reg_rel: "source: {spelling_field: fxaswrittenq}\nword_list:\n- {modern: [ab]}\n"},
             "fx-a": {**FILES["fx-a"],
                      reg_rel: "word_list:\n- {fxaswrittenq: [qwz], modern: [ab]}\n",
                      "other.yaml": "fxaswrittenq: 1\n"}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        where = {r[0] for r in db.con.execute(
            "SELECT rel FROM model_value WHERE norm = 'fxaswrittenq'")}
        assert where == {"other.yaml"}


def _built(tmp_path, c_files):
    reg, _ = setup(tmp_path, {**FILES, "fx-c": c_files})
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    return adb.AudienceDB(out)


FENCE = "`" * 3
NOTE = "\n".join([
    "---",                                   # 1
    "title: fxtitleq word",                  # 2
    "fxfmkey: fxfmval",                      # 3
    "---",                                   # 4
    "Fx prose line here.",                   # 5
    "",                                      # 6
    FENCE + "fx-example",                    # 7
    "# fxcomment in block",                  # 8
    "speaker: Fx Speaker",                   # 9
    "fxkeyq:",                               # 10
    "  - fxlistval",                         # 11
    "text: alpha beta",                      # 12
    FENCE,                                   # 13
    "After prose."]) + "\n"                  # 14


def test_markdown_frontmatter_and_blocks_are_read_by_shape(tmp_path, kit_schemas):
    """@AC-audience_db-28. Fences and keys are source only; values are material under their field."""
    with _built(tmp_path, {"fx-note.md": NOTE}) as db:
        rows = {(line, kind, text, own) for line, kind, text, own in db.con.execute(
            "SELECT line, kind, text, field FROM source_value WHERE rel = 'fx-note.md' AND line > 0")}
        assert rows == {
            (1, "fence", "---", None), (2, "format", "title", None),
            (2, "scalar", "fxtitleq word", "title"), (3, "key", "fxfmkey", None),
            (3, "scalar", "fxfmval", "fxfmkey"), (4, "fence", "---", None),
            (5, "line", "Fx prose line here.", None),
            (7, "fence", FENCE + "fx-example", None), (8, "comment", " fxcomment in block", None),
            (9, "key", "speaker", None), (9, "scalar", "Fx Speaker", "speaker"),
            (10, "key", "fxkeyq", None), (11, "scalar", "fxlistval", "fxkeyq"),
            (12, "format", "text", None), (12, "scalar", "alpha beta", "text"),
            (13, "fence", FENCE, None), (14, "line", "After prose.", None)}
        model = {(kind, text, line) for kind, text, line in db.con.execute(
            "SELECT kind, text, line FROM model_value WHERE rel = 'fx-note.md'")}
        assert model == {
            ("scalar", "fxtitleq word", 2), ("scalar", "fxfmval", 3),
            ("line", "Fx prose line here.", 5), ("comment", " fxcomment in block", 8),
            ("scalar", "Fx Speaker", 9), ("scalar", "fxlistval", 11),
            ("scalar", "alpha beta", 12), ("line", "After prose.", 14)}


def test_fences_without_a_kind_and_blocks_that_arent_data_stay_prose(tmp_path):
    """@AC-audience_db-29. Code, invalid YAML, a bare sentence, an unclosed block, list frontmatter."""
    files = {
        "fx-code.md": f"{FENCE}\nfxcode: fxcodeval\n{FENCE}\n"
                      f"{FENCE}fx-example\nfxbad: [fxunclosedq\n{FENCE}\n"
                      f"{FENCE}fx-example\nfxjust a sentence\n{FENCE}\n",
        "fx-open-block.md": f"fxbefore\n{FENCE}fx-example\nfxnever: fxclosedq\n",
        "fx-list.md": "---\n- fxlistfm\n---\nfxbody\n"}
    with _built(tmp_path, files) as db:
        kinds = {r[0] for r in db.con.execute(
            "SELECT DISTINCT kind FROM source_value WHERE tier = 'fx-c' AND rel LIKE 'fx-%.md' "
            "AND line > 0")}
        assert kinds == {"line"}
        for line in ("fxcode: fxcodeval", "fxbad: [fxunclosedq", "fxjust a sentence",
                     FENCE + "fx-example", "fxnever: fxclosedq", "- fxlistfm"):
            assert db.model_tiers(line) == {"fx-c"}
        assert db.model_tiers("fxcodeval") == set()


def test_a_passage_is_cut_within_one_value_of_a_block(tmp_path):
    """@AC-audience_db-30. No passage joins two values, a key and a value, or prose and a block."""
    note = "\n".join([
        "fxp1 fxp2 fxp3",
        FENCE + "fx-example",
        "text: fxb1 fxb2",
        "gloss: fxb3 fxb4 fxb5",
        "long: fxl1 fxl2 fxl3 fxl4 fxl5 fxl6",
        FENCE,
        "fxq1 fxq2 fxq3 fxq4 fxq5",
        "fxq6"]) + "\n"
    with _built(tmp_path, {"fx-note.md": note}) as db:
        got = {r[0] for r in db.con.execute(
            "SELECT p.norm FROM model_passage p JOIN model_value v ON v.id = p.value_id "
            "WHERE v.rel = 'fx-note.md'")}
    assert got == {"fxl1 fxl2 fxl3 fxl4 fxl5", "fxl2 fxl3 fxl4 fxl5 fxl6",
                   "fxq1 fxq2 fxq3 fxq4 fxq5", "fxq2 fxq3 fxq4 fxq5 fxq6"}


def test_a_structure_fields_short_value_in_a_block_isnt_material(tmp_path):
    """@AC-audience_db-31. Blocks follow the YAML rule; a listed frontmatter line stays cleared."""
    note = "\n".join([
        "---",
        "fxstatus: fxfm1 fxfm2 fxfm3 fxfm4",
        "fxother: fxfmkeepq",
        "---",
        FENCE + "fx-example",
        "- fxstatus: fxshortq",
        "- fxstatus: [fxtagq]",
        "- fxstatus: fxone fxtwo fxthree fxfour",
        "- fxother: fxkeepq",
        FENCE]) + "\n"
    with _built(tmp_path, {".lectkit/structure.yaml": "fields: [fxstatus]\n",
                           "fx-note.md": note}) as db:
        assert db.model_tiers("fxshortq") == set() and db.model_tiers("fxtagq") == set()
        assert db.model_tiers("fxone fxtwo fxthree fxfour") == {"fx-c"}
        assert db.model_tiers("fxfm1 fxfm2 fxfm3 fxfm4") == set()
        assert db.model_tiers("fxfmkeepq") == {"fx-c"} and db.model_tiers("fxkeepq") == {"fx-c"}
        assert db.con.execute("SELECT count(*) FROM source_value WHERE norm = 'fxshortq' "
                              "AND kind = 'scalar' AND field = 'fxstatus'").fetchone() == (1,)


def test_yaml_and_other_text_files_are_read_as_before(tmp_path):
    """@AC-audience_db-32. Only a markdown file is read by frontmatter and block shape."""
    block = f"{FENCE}fx-example\nspeaker: Fx Speaker\n{FENCE}\n"
    files = {"fx-y.yaml": "fxnote: |\n" + "".join("  " + x + "\n" for x in block.splitlines()),
             "fx-t.txt": block}
    with _built(tmp_path, files) as db:
        y = [(line, kind) for line, kind in db.con.execute(
            "SELECT line, kind FROM source_value WHERE rel = 'fx-y.yaml' ORDER BY line, rowid")]
        assert y == [(0, "file name"), (1, "line"), (1, "key"), (1, "scalar"), (2, "line"),
                     (3, "line"), (4, "line")]
        assert db.model_tiers(block) == {"fx-c"} and db.model_tiers("fxnote") == {"fx-c"}
        t = [(line, kind) for line, kind in db.con.execute(
            "SELECT line, kind FROM source_value WHERE rel = 'fx-t.txt' ORDER BY line")]
        assert t == [(0, "file name"), (1, "line"), (2, "line"), (3, "line")]
        assert db.model_tiers("speaker: Fx Speaker") == {"fx-c"}
        assert db.model_tiers("Fx Speaker") == set()


CLIP = b"\xff\xfb\x90\x00\xff"      # not UTF-8 text: a clip's bytes are never read


def test_every_files_name_is_a_line_of_that_file(tmp_path):
    """@AC-audience_db-33, @AC-audience_db-23. A name is a source row at line 0, the
    extension dropped and an underscore read as a space; a clip has no other row."""
    files = {"fx-notes/fx_one-two.md": "fxbody\n", "fx-lex/fx_three.yaml": "fxk: fxv\n",
             "fx-clips/fx_sub/fx_four-five.mp3": CLIP}
    with _built(tmp_path, files) as db:
        names = {rel: (text, norm) for rel, text, norm in db.con.execute(
            "SELECT rel, text, norm FROM source_value WHERE tier = 'fx-c' AND kind = ? AND line = ?",
            (adb.NAME_KIND, adb.NAME_LINE))}
        assert names == {"fx-notes/fx_one-two.md": ("fx-notes/fx one-two",) * 2,
                         "fx-lex/fx_three.yaml": ("fx-lex/fx three",) * 2,
                         "fx-clips/fx_sub/fx_four-five.mp3": ("fx-clips/fx sub/fx four-five",) * 2}
        assert db.con.execute("SELECT count(*) FROM source_value WHERE kind = ? AND line != 0",
                              (adb.NAME_KIND,)).fetchone() == (0,)
        clip = "fx-clips/fx_sub/fx_four-five.mp3"
        assert db.con.execute("SELECT tier, rel FROM skipped_file").fetchall() == [("fx-c", clip)]
        assert db.con.execute("SELECT count(*) FROM source_value WHERE rel = ?",
                              (clip,)).fetchone() == (1,)
    assert adb.name_text(".fxdotfile") == ".fxdotfile" and adb.name_parts("fx.a/fx.b.c") == ["fx.a", "fx.b"]


def test_a_media_file_is_presumed_to_hold_what_its_name_says(tmp_path):
    """@AC-audience_db-34. A media file's folder names and its own are its tier's material;
    the kit's layout folder, a text file's name and an excluded file's aren't."""
    files = {"media/fx_clipq/fxvoiceq-one.mp3": CLIP, "media/fx_clipq/fxvoiceq-two.mp3": CLIP,
             "media/fxleftq.mp3": CLIP, "fxtextnameq.md": "fxbody\n",
             ".lectkit/not_material.txt": "fxleftq.mp3\n"}
    with _built(tmp_path, files) as db:
        rows = sorted(db.con.execute(
            "SELECT text, rel, path, line FROM model_value WHERE kind = ?", (adb.NAME_KIND,)))
        assert rows == [("fx clipq", "media/fx_clipq/fxvoiceq-one.mp3", "#name", 0),
                        ("fxvoiceq-one", "media/fx_clipq/fxvoiceq-one.mp3", "#name", 0),
                        ("fxvoiceq-two", "media/fx_clipq/fxvoiceq-two.mp3", "#name", 0)]
        assert db.model_tiers("fx clipq") == {"fx-c"} and db.model_tiers("fxvoiceq-one") == {"fx-c"}
        assert db.model_tiers("media") == set() and db.model_tiers("fxtextnameq") == set()
        assert db.model_tiers("fxleftq") == set()
        assert db.con.execute("SELECT count(*) FROM skipped_file").fetchone() == (3,)


def test_every_audio_type_of_the_media_manifest_is_media_here(tmp_path):
    """@AC-audience_db-35. One list of audio suffixes for the manifest and the database."""
    from lectkit import media
    assert media.AUDIO is adb.AUDIO_SUFFIXES and set(media.AUDIO) <= adb.MEDIA_SUFFIXES
    files = {f"fx-clips/fxclipq{i}x{ext}": CLIP for i, ext in enumerate(media.AUDIO)}
    reg, _ = setup(tmp_path, {**FILES, "fx-c": files})
    out = tmp_path / "build" / "fx-c.sqlite"
    rep = adb.build(reg, "fx-c", out)
    assert rep.skipped_media == len(media.AUDIO)
    with adb.AudienceDB(out) as db:
        assert db.con.execute("SELECT count(*) FROM model_value WHERE kind = ? AND text LIKE "
                              "'fxclipq%'", (adb.NAME_KIND,)).fetchone() == (len(media.AUDIO),)


def test_renaming_a_media_file_makes_the_digest_and_kept_material_stale(tmp_path):
    """@AC-audience_db-36. A clip's name is part of the store's digest and of the cache's key."""
    from lectkit import material_cache
    reg, _ = setup(tmp_path, {**FILES, "fx-c": {"fx-clips/fxbeforeq.mp3": CLIP}})
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        before = db.digests["fx-c"]
    c = tmp_path / "stores" / "fx-c"
    key = material_cache.MaterialCache(tmp_path / "kept", reg, "fx-c", "fx-register").key("fx-c")
    (c / "fx-clips" / "fxbeforeq.mp3").rename(c / "fx-clips" / "fxafterq.mp3")
    assert adb.store_digest("fx-c", c, True) != before
    assert material_cache.MaterialCache(tmp_path / "kept", reg, "fx-c", "fx-register").key("fx-c") != key
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        assert db.model_tiers("fxafterq") == {"fx-c"} and db.model_tiers("fxbeforeq") == set()


def test_a_syllable_display_line_is_read_as_whole_words(tmp_path):
    """@AC-audience_db-37."""
    line = "**Fxsyll:** FXA - bo / FXA / fxc - DE - fxe\n"
    declared = "syllable_displays:\n- {opens: '**Fxsyll:**', syllable: ' - ', word: ' / '}\n"

    def at(name):
        (tmp_path / name).mkdir()
        return tmp_path / name

    def words(db):
        (text,), = db.con.execute("SELECT text FROM source_value WHERE rel = 'fx-s.md' AND kind = 'line'")
        (model,), = db.con.execute("SELECT text FROM model_value WHERE rel = 'fx-s.md' AND kind = 'line'")
        assert text == model
        return text.split()[1:]

    with _built(at("a"), {".lectkit/structure.yaml": declared, "fx-s.md": line}) as db:
        assert words(db) == ["FXAbo", "FXA", "fxcDEfxe"]
    with _built(at("b"), {"fx-s.md": line}) as db:
        assert words(db) == line.split()[1:]
    for bad in ("syllable_displays: fx\n", "syllable_displays:\n- {opens: '**Fxsyll:**', syllable: ' - '}\n",
                "syllable_displays:\n- {opens: ' ', syllable: ' - ', word: ' / '}\n"):
        reg, _ = setup(at(str(len(bad))), {**FILES, "fx-c": {".lectkit/structure.yaml": bad}})
        with pytest.raises(adb.BuildError, match="syllable_displays"):
            adb.build(reg, "fx-c", tmp_path / "out.sqlite")


def test_a_picture_is_read_by_the_description_its_file_carries(tmp_path, capsys):
    """@AC-audience_db-38."""
    from test_image_text import chunk, jpeg, png, tiff
    files = {"fx-pics/fxnameq.jpg": jpeg(tiff(b"Fx drawing of a fxthingq with fxpaintq on it today.")),
             "fx-pics/fxother.png": png(chunk(b"tEXt", b"Description\x00Fx second fxpictureq.")),
             "fx-pics/fxbare.jpg": jpeg(None), "fx-pics/fxmoving.gif": b"GIF89a\xff\x00",
             "fx-clip.mp3": b"\xff\xfb\x90\x00\xff"}
    reg, reg_file = setup(tmp_path, {**FILES, "fx-c": files})
    out = tmp_path / "build" / "fx-c.sqlite"
    rep = adb.build(reg, "fx-c", out)
    assert rep.skipped_media == 5 and rep.undescribed_pictures == 2
    with adb.AudienceDB(out) as db:
        rows = db.con.execute("SELECT rel, line, kind, text FROM source_value WHERE tier = 'fx-c' "
                              "AND rel LIKE 'fx-pics/%' AND kind = 'line' ORDER BY rel").fetchall()
        assert rows == [("fx-pics/fxnameq.jpg", 1, "line", "Fx drawing of a fxthingq with fxpaintq on it today."),
                        ("fx-pics/fxother.png", 1, "line", "Fx second fxpictureq.")]
        assert db.model_tiers("Fx second fxpictureq.") == {"fx-c"}
        assert db.con.execute("SELECT count(*) FROM model_passage WHERE norm = "
                              "'fx drawing of a fxthingq'").fetchone() == (1,)
        assert db.model_tiers("fxnameq") == {"fx-c"}              # the name is still read
        assert db.con.execute("SELECT tier, rel FROM undescribed_picture ORDER BY rel").fetchall() == [
            ("fx-c", "fx-pics/fxbare.jpg"), ("fx-c", "fx-pics/fxmoving.gif")]
        assert db.con.execute("SELECT count(*) FROM source_value WHERE rel = 'fx-clip.mp3' "
                              "AND kind = 'line'").fetchone() == (0,)
    import build_audience_db
    assert build_audience_db.main(["--register", str(reg_file), "--audience", "fx-c",
                                   "--out", str(tmp_path / "build" / "again.sqlite")]) == 0
    assert "2 picture(s) carry no description" in capsys.readouterr().out


def _material(db, rel):
    return {text for (text,) in db.con.execute("SELECT text FROM model_value WHERE tier = 'fx-c' AND rel = ?", (rel,))}


def _source(db, rel):
    return {text for (text,) in db.con.execute("SELECT text FROM source_value WHERE tier = 'fx-c' AND rel = ?", (rel,))}


def test_a_declared_heading_line_is_format(tmp_path):
    """@AC-audience_db-39."""
    note = "**FX HEAD**\nfxunder the head\n\n## Fx part\n\n**FX HEAD** fxmore\n\n**FX OTHER**\n"
    declared = "headings:\n- '**FX HEAD**'\n- ' ## Fx part '\n"
    (tmp_path / "a").mkdir()
    with _built(tmp_path / "a", {".lectkit/structure.yaml": declared, "fx-h.md": note}) as db:
        held, read = _material(db, "fx-h.md"), _source(db, "fx-h.md")
        assert {"**FX HEAD**", "## Fx part"} <= read
        assert "**FX HEAD**" not in held and "## Fx part" not in held
        assert not any(x.startswith("**FX HEAD** fxunder") for x in held)      # no paragraph carries it either
        assert {"fxunder the head", "**FX HEAD** fxmore", "**FX OTHER**"} <= held
    (tmp_path / "b").mkdir()
    with _built(tmp_path / "b", {"fx-h.md": note}) as db:
        assert {"**FX HEAD**", "## Fx part"} <= _material(db, "fx-h.md")
    for n, bad in enumerate(("headings: fx\n", "headings:\n- ' '\n", "headings: [1]\n", "headings: [\n")):
        (tmp_path / f"bad{n}").mkdir()
        reg, _ = setup(tmp_path / f"bad{n}", {**FILES, "fx-c": {".lectkit/structure.yaml": bad}})
        with pytest.raises(adb.BuildError, match="structure.yaml"):
            adb.build(reg, "fx-c", tmp_path / "out.sqlite")


def test_a_body_line_of_declared_fields_is_format(tmp_path):
    """@AC-audience_db-46."""
    note = ("---\nfxkind: fxfrontq\n---\n\nfxlead words here\nfxkind: fxnounq\n"
            "**Fxkind:** fxnounq  **Fx part name:** fxone, fxtwo\n\n"
            "fxkind: fxa fxb fxc fxd\nfxother: fxnounq\n**Fxkind:** fxnounq  **Fxelse:** fxone\n"
            "  fxkind: fxinsetq\nfxstatus: fxdoneq\n")
    declared = "fields: [fxstatus]\nbody_fields: [fxkind, fx_part_name]\n"
    cleared = {"fxkind: fxnounq", "**Fxkind:** fxnounq  **Fx part name:** fxone, fxtwo"}
    (tmp_path / "a").mkdir()
    with _built(tmp_path / "a", {".lectkit/structure.yaml": declared, "fx-b.md": note}) as db:
        held, read = _material(db, "fx-b.md"), _source(db, "fx-b.md")
        assert cleared <= read and not cleared & held
        assert not any("fxlead words here fxkind" in x for x in held)       # no paragraph carries it
        assert {"fxlead words here", "fxkind: fxa fxb fxc fxd", "fxother: fxnounq",
                "**Fxkind:** fxnounq  **Fxelse:** fxone", "  fxkind: fxinsetq",
                "fxstatus: fxdoneq", "fxfrontq"} <= held
    (tmp_path / "b").mkdir()
    with _built(tmp_path / "b", {"fx-b.md": note}) as db:
        assert cleared <= _material(db, "fx-b.md")
    for n, bad in enumerate(("body_fields: fx\n", "body_fields: ['fx kind']\n", "body_fields: [1]\n",
                             "body_fields: [\n")):
        (tmp_path / f"bad{n}").mkdir()
        reg, _ = setup(tmp_path / f"bad{n}", {**FILES, "fx-c": {".lectkit/structure.yaml": bad}})
        with pytest.raises(adb.BuildError, match="structure.yaml"):
            adb.build(reg, "fx-c", tmp_path / "out.sqlite")


def test_where_a_corpus_layer_places_its_units_is_a_join_field(tmp_path):
    """@AC-audience_db-40."""
    layer = ("---\nlayer:\n  follows:\n    fxnewq 2.0: fxlowq 1.0\n  precedes:\n    fxnewq 2.0: fxnextq 3.0\n"
             "  fills:\n    g1: fxfillq\n---\n"
             "- `fxnewq 2.0` fxunitq words\n")
    with _built(tmp_path, {"corpus/fx/one.md": layer, "fx-notes/one.md": layer}) as db:
        held, read = _material(db, "corpus/fx/one.md"), _source(db, "corpus/fx/one.md")
        assert {"fxlowq 1.0", "fxnextq 3.0"} <= read and not {"fxlowq 1.0", "fxnextq 3.0"} & held
        assert "fxfillq" in held and "- `fxnewq 2.0` fxunitq words" in held
        assert "fxlowq 1.0" in _material(db, "fx-notes/one.md")


def _held(path: Path) -> dict:
    con = sqlite3.connect(path)
    try:
        return {
            "source": con.execute("SELECT * FROM source_value ORDER BY rowid").fetchall(),
            "model": con.execute("SELECT rel, path, kind, text, norm, tier, line FROM model_value "
                                 "ORDER BY id").fetchall(),
            "passage": con.execute("SELECT p.norm, v.rel, v.path, p.tier FROM model_passage p "
                                   "JOIN model_value v ON v.id = p.value_id ORDER BY p.rowid").fetchall(),
            "index": sorted(r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL")),
        }
    finally:
        con.close()


def test_rows_are_the_same_however_many_are_written_at_once(tmp_path, monkeypatch):
    """@AC-audience_db-3, @AC-audience_db-4. Writing rows in batches changes no row, and a
    build limited to some tiers writes those tiers' rows exactly as a full build does."""
    reg, _ = setup(tmp_path)
    whole = tmp_path / "build" / "whole.sqlite"
    adb.build(reg, "fx-c", whole)
    want = _held(whole)
    assert want["source"] and want["model"] and want["passage"]
    assert want["index"] == ["model_norm", "passage_norm", "source_norm"]
    monkeypatch.setattr(adb, "ROWS_AT_ONCE", 1)
    singly = tmp_path / "build" / "singly.sqlite"
    adb.build(reg, "fx-c", singly)
    assert _held(singly) == want
    part = tmp_path / "build" / "part.sqlite"
    adb.build(reg, "fx-c", part, source_tiers={"fx-open"}, model_tiers={"fx-c"})
    got = _held(part)
    assert got["source"] == [r for r in want["source"] if r[0] == "fx-open"]
    assert got["model"] == [r for r in want["model"] if r[5] == "fx-c"]
    assert got["passage"] == [r for r in want["passage"] if r[3] == "fx-c"]
