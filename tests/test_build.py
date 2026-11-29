"""Tests for lectkit.pipeline and lectkit.db, on abstract fixture stores (tier ids fx-*)."""
from __future__ import annotations

import ast
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import db, pipeline, tiers  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402

T1 = "CREATE TABLE t1 (v TEXT, tier TEXT NOT NULL);"
T2 = "CREATE TABLE t2 (v TEXT, tier TEXT NOT NULL);"


def fill(table: str, *values: str):
    def run(ctx):
        ctx.con.executemany(f"INSERT INTO {table} VALUES (?, ?)",
                            [(v, ctx.sources[-1].tier) for v in values])
    return run


@pytest.fixture
def store(tmp_path):
    s = tmp_path / "fx-open"
    s.mkdir()
    return s


def build(store: Path, stages: list[Stage]):
    reg, audience = pipeline.single_store(store)
    return pipeline.build(reg, audience, stages)


def rows(store: Path, sql: str) -> list[tuple]:
    con = db.connect_ro(store)
    try:
        return [tuple(r) for r in con.execute(sql)]
    finally:
        con.close()


def leftovers(store: Path) -> list[str]:
    return sorted(p.name for p in (store / "data").iterdir() if p.name != "lect.db")


def test_build_writes_the_database(store):
    """@AC-build-1. The stage's rows are in data/lect.db and nothing else is left."""
    rep = build(store, [Stage("one", T1, fill("t1", "a", "b"))])
    assert rep.stages == [("one", 2)]
    assert rows(store, "SELECT v, tier FROM t1 ORDER BY v") == [("a", "fx-open"), ("b", "fx-open")]
    assert leftovers(store) == []


def test_failed_stage_keeps_the_last_database(store):
    """@AC-build-2. An error in a stage names it and leaves the earlier database alone."""
    build(store, [Stage("one", T1, fill("t1", "a"))])

    def boom(ctx):
        raise RuntimeError("stopped")
    with pytest.raises(pipeline.BuildError, match="stage two: RuntimeError: stopped"):
        build(store, [Stage("one", T1, fill("t1", "z")), Stage("two", T2, boom)])
    assert rows(store, "SELECT v FROM t1") == [("a",)]
    assert leftovers(store) == []


def test_stage_cannot_write_anothers_table(store):
    """@AC-build-3. An insert into a table another stage owns is refused."""
    with pytest.raises(pipeline.BuildError, match="stage two"):
        build(store, [Stage("one", T1, fill("t1", "a")), Stage("two", T2, fill("t1", "b"))])


def test_stage_cannot_create_tables_while_running(store):
    """@AC-build-4. Creating a table inside a stage's function is refused."""
    def create(ctx):
        ctx.con.execute("CREATE TABLE extra (v TEXT, tier TEXT NOT NULL)")
    with pytest.raises(pipeline.BuildError, match="stage one"):
        build(store, [Stage("one", T1, create)])


@pytest.mark.parametrize("schema", ["CREATE TABLE bare (v TEXT);",
                                    "CREATE TABLE bare (v TEXT, tier TEXT);"])
def test_every_table_needs_a_tier_column(store, schema):
    """@AC-build-5. A table with no tier column, or one that may be empty, stops the build."""
    with pytest.raises(pipeline.BuildError, match="table bare"):
        build(store, [Stage("one", schema, lambda ctx: None)])


def test_rows_carry_a_tier_the_audience_reads(store):
    """@AC-build-6. A row of a tier the audience doesn't read stops the build."""
    def run(ctx):
        ctx.con.execute("INSERT INTO t1 VALUES ('a', 'fx-other')")
    with pytest.raises(pipeline.BuildError, match="table t1"):
        build(store, [Stage("one", T1, run)])


def test_two_stages_cannot_share_a_table_or_a_name(store):
    """@AC-build-7. A table created twice, or a stage name used twice, stops the build."""
    with pytest.raises(pipeline.BuildError, match="stage two"):
        build(store, [Stage("one", T1, fill("t1")), Stage("two", T1, fill("t1"))])
    with pytest.raises(pipeline.BuildError, match="share a name"):
        build(store, [Stage("one", T1, fill("t1")), Stage("one", T2, fill("t2"))])


def test_later_stage_reads_earlier_tables(store):
    """@AC-build-8. A stage can select from a table an earlier stage wrote."""
    def copy(ctx):
        ctx.con.execute("INSERT INTO t2 SELECT upper(v), tier FROM t1")
    build(store, [Stage("one", T1, fill("t1", "a", "b")), Stage("two", T2, copy)])
    assert rows(store, "SELECT v FROM t2 ORDER BY v") == [("A",), ("B",)]


def git(store: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(store), "-c", "user.name=fx", "-c",
                           "user.email=fx", *args],
                          capture_output=True, text=True, check=True).stdout.strip()


def test_build_record(store):
    """@AC-build-9. The build table names schema, audience, tiers, commit and seal; stages are listed."""
    (store / ".gitignore").write_text("data/\n", encoding="utf-8")
    (store / "note.md").write_text("one\n", encoding="utf-8")
    git(store, "init", "-q")
    git(store, "add", "-A")
    git(store, "commit", "-q", "-m", "first")
    head = git(store, "rev-parse", "HEAD")
    stages = [Stage("one", T1, fill("t1", "a")), Stage("two", T2, fill("t2", "b", "c"))]
    build(store, stages)
    rec = dict(rows(store, "SELECT key, value FROM build"))
    assert rec["schema"] == pipeline.SCHEMA_VERSION
    assert rec["audience"] == "fx-open" and rec["tiers"] == "fx-open"
    assert rec["commit:fx-open"] == head and rec["sealed"] == "1" and rec["built_at"]
    assert rows(store, "SELECT ord, name, rows FROM build_stage ORDER BY ord") == \
        [(1, "one", 1), (2, "two", 2)]
    (store / "note.md").write_text("two\n", encoding="utf-8")
    build(store, stages)
    assert dict(rows(store, "SELECT key, value FROM build"))["commit:fx-open"] == head + "+changes"


def test_store_outside_git_records_no_commit(store):
    """@AC-build-9. A store that isn't a git checkout of its own records an empty commit."""
    build(store, [])
    assert dict(rows(store, "SELECT key, value FROM build"))["commit:fx-open"] == ""


def test_consumer_cannot_write(store):
    """@AC-build-10. A write through a consumer's connection is refused by SQLite."""
    build(store, [Stage("one", T1, fill("t1", "a"))])
    con = db.connect_ro(store)
    try:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            con.execute("INSERT INTO t1 VALUES ('x', 'fx-open')")
    finally:
        con.close()


def test_consumer_needs_a_sealed_database(store):
    """@AC-build-11. No database, or one with no sealed row, is an error telling the reader to build."""
    with pytest.raises(db.DbError, match="run the build first"):
        db.connect_ro(store)
    (store / "data").mkdir()
    for make in ("", "CREATE TABLE build (key TEXT, value TEXT, tier TEXT)"):
        p = db.live_path(store)
        if p.exists():
            p.unlink()
        con = sqlite3.connect(p)   # a stand-in for a file some other tool left behind
        if make:
            con.execute(make)
        else:
            con.execute("CREATE TABLE other (v)")
        con.commit()
        con.close()
        with pytest.raises(db.DbError, match="wasn't sealed"):
            db.connect_ro(store)


def test_lock_stops_a_second_build(store):
    """@AC-build-12. A held lock stops the build and stays where it is."""
    (store / "data").mkdir()
    lock = store / db.LOCK_REL
    lock.write_text("1", encoding="utf-8")
    with pytest.raises(pipeline.BuildError, match="data/build.lock"):
        build(store, [])
    assert lock.exists()


def test_sources_are_the_stores_the_audience_reads(tmp_path):
    """@AC-build-13. Sources come lowest first, the database goes in the audience's store, and an absent store stops the build."""
    for t in ("fx-open", "fx-a", "fx-b"):
        (tmp_path / t).mkdir()
    regfile = tmp_path / "fx-tiers.yaml"
    regfile.write_text(
        "register: 1\ntiers:\n"
        " - {id: fx-open, name: Open, sees: [], store: {path: fx-open, remote: allowed}}\n"
        " - {id: fx-a, name: A, sees: [fx-open], store: {path: fx-a, remote: allowed}}\n"
        " - {id: fx-b, name: B, sees: [fx-open], store: {path: fx-b, remote: allowed}}\n",
        encoding="utf-8")
    reg = tiers.load(regfile)
    seen = []

    def record(ctx):
        seen.extend((s.tier, s.path.name) for s in ctx.sources)
        ctx.con.executemany("INSERT INTO t1 VALUES (?, ?)", [("v", s.tier) for s in ctx.sources])
    rep = pipeline.build(reg, "fx-a", [Stage("one", T1, record)])
    assert seen == [("fx-open", "fx-open"), ("fx-a", "fx-a")]
    assert rep.tiers == ["fx-open", "fx-a"]
    assert db.live_path(tmp_path / "fx-a").is_file()
    assert not (tmp_path / "fx-open" / "data").exists()
    assert not (tmp_path / "fx-b" / "data").exists()
    (tmp_path / "fx-open").rmdir()
    with pytest.raises(pipeline.BuildError, match="not on this machine: fx-open"):
        pipeline.build(reg, "fx-a", [Stage("one", T1, record)])


def test_rebuild_while_a_consumer_is_open(store):
    """@AC-build-14. A rebuild succeeds with a reader connected, and new readers see the new rows."""
    build(store, [Stage("one", T1, fill("t1", "old"))])
    held = db.connect_ro(store)
    try:
        assert held.execute("SELECT v FROM t1").fetchall()[0][0] == "old"
        build(store, [Stage("one", T1, fill("t1", "new"))])
    finally:
        held.close()
    assert rows(store, "SELECT v FROM t1") == [("new",)]


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


def test_build_command(store, tmp_path):
    """@AC-build-15. The command prints the audience and a line per stage, and refuses bad arguments."""
    r = run_cli("--store", str(store), "--tier", "fx-open")
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith("[BUILT] fx-open (fx-open)")
    built = dict(rows(store, "SELECT name, rows FROM build_stage"))
    for name, n in built.items():
        assert f"  {name}: {n} row(s)" in r.stdout
    bad = tmp_path / "bad.yaml"
    bad.write_text("register: 2\ntiers: []\n", encoding="utf-8")
    r = run_cli("--register", str(bad), "--audience", "fx-open")
    assert r.returncode == 1 and "[ERROR] register:" in r.stderr
    r = run_cli()
    assert r.returncode == 1 and "--store" in r.stderr
    locked = tmp_path / "fx-locked"
    (locked / "data").mkdir(parents=True)
    (locked / db.LOCK_REL).write_text("1", encoding="utf-8")
    r = run_cli("--store", str(locked))
    assert r.returncode == 1 and "[ERROR]" in r.stderr and not db.live_path(locked).exists()


def test_only_the_helpers_open_a_database():
    """@AC-build-16 @AC-build-17 @AC-cards-10. sqlite3.connect is called in the database helper (the scratch database is one of its three ways in), the audience database and the deck package writer (which writes an export file, never a store's database) only."""
    callers = set()
    for folder in ("lectkit", "scripts"):
        for f in (ROOT / folder).rglob("*.py"):
            for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                        and node.func.attr == "connect":
                    callers.add(f.relative_to(ROOT).as_posix())
    assert callers == {"lectkit/db.py", "lectkit/audience_db.py", "lectkit/deck_package.py"}


def test_a_scratch_build_writes_no_store(store):
    """@AC-build-17. Stages run into a database no store holds, under a build's rules; the
    store's database, staging file and lock are untouched, and a stage may choose lexemes."""
    build(store, [Stage("one", T1, fill("t1", "a"))])
    reg, audience = pipeline.single_store(store)

    def choose(ctx):
        ctx.lexemes = frozenset(r[0] for r in ctx.con.execute("SELECT v FROM t1"))

    def note(ctx):
        ctx.con.execute("INSERT INTO t2 VALUES (?, ?)",
                        (",".join(sorted(ctx.lexemes)), ctx.sources[-1].tier))
    stages = [Stage("one", T1, fill("t1", "x", "y")), Stage("choose", "", choose), Stage("two", T2, note)]
    with pipeline.scratch(reg, audience, stages) as con:
        assert [tuple(r) for r in con.execute("SELECT v, tier FROM t2")] == [("x,y", "fx-open")]
        assert [r[0] for r in con.execute("SELECT name FROM build_stage ORDER BY ord")] == [
            "one", "choose", "two"]
    with pytest.raises(sqlite3.ProgrammingError):
        con.execute("SELECT 1")                            # closed with the block
    assert rows(store, "SELECT v FROM t1") == [("a",)] and leftovers(store) == []
    with pipeline.scratch(reg, audience, [Stage("two", T2, note)], lexemes=frozenset({"k"})) as con:
        assert [r[0] for r in con.execute("SELECT v FROM t2")] == ["k"]
    with pytest.raises(pipeline.BuildError, match="stage two"):
        with pipeline.scratch(reg, audience, [Stage("one", T1, fill("t1")), Stage("two", T2, fill("t1", "b"))]):
            pass
    with pytest.raises(pipeline.BuildError, match="table t1"):
        with pipeline.scratch(reg, audience, [Stage("one", T1, lambda ctx: ctx.con.execute(
                "INSERT INTO t1 VALUES ('a', 'fx-other')"))]):
            pass
    with pytest.raises(pipeline.BuildError, match="share a name"):
        with pipeline.scratch(reg, audience, [Stage("one", T1, fill("t1")), Stage("one", T2, fill("t2"))]):
            pass
    assert rows(store, "SELECT v FROM t1") == [("a",)] and leftovers(store) == []
