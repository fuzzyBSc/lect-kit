"""The database build: stages that each own their tables, run once, in order.

Carries out knowledge/spec_build.md. A stage reads the audience's sources and the tables
earlier stages wrote, and writes only its own tables.
"""
from __future__ import annotations

import sqlite3
import subprocess
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from lectkit import db, layers
from lectkit.tiers import Register, Tier

SCHEMA_VERSION = "1"

BUILD_SCHEMA = """
CREATE TABLE build (key TEXT PRIMARY KEY, value TEXT NOT NULL, tier TEXT NOT NULL);
CREATE TABLE build_stage (
    ord INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, seconds REAL NOT NULL,
    rows INTEGER NOT NULL, tier TEXT NOT NULL);
"""

_WRITES = {sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE}
_READS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
          sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_RECURSIVE}


class BuildError(ValueError):
    pass


@dataclass(frozen=True)
class Source:
    """One store the audience reads, with the tier whose material it holds."""
    tier: str
    path: Path


@dataclass
class Context:
    con: sqlite3.Connection
    audience: str
    sources: list[Source]     # lowest tier first; the audience's own store last
    register: Register | None = None
    # The lexeme ids whose cells are wanted, or None for every lexeme. A scratch build sets
    # it, or a stage does, from the tables written before it.
    lexemes: frozenset[str] | None = None


@dataclass(frozen=True)
class Stage:
    name: str
    schema: str                       # CREATE statements for the tables and indexes it owns
    run: Callable[[Context], None]


@dataclass
class BuildReport:
    audience: str
    tiers: list[str] = field(default_factory=list)
    stages: list[tuple[str, int]] = field(default_factory=list)   # (name, rows)


def single_store(store: Path, tier: str | None = None) -> tuple[Register, str]:
    """A register of one tier, for a store that reads no other."""
    store = Path(store).resolve()
    tid = tier or store.name
    reg = Register(path=store)
    reg.tiers[tid] = Tier(tid, tid, (), store, "allowed")
    return reg, tid


def _tables(con: sqlite3.Connection) -> set[str]:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _check_tier_columns(con: sqlite3.Connection, tables: set[str]) -> None:
    for t in sorted(tables):
        cols = {r[1]: r for r in con.execute(f'PRAGMA table_info("{t}")')}
        if "tier" not in cols or not cols["tier"][3]:
            raise BuildError(f"table {t}: needs a tier column that can't be empty")


def _check_tier_values(con: sqlite3.Connection, tables: set[str], tiers: list[str]) -> None:
    marks = ",".join("?" * len(tiers))
    for t in sorted(tables):
        n = con.execute(f'SELECT count(*) FROM "{t}" WHERE tier NOT IN ({marks})',
                        tiers).fetchone()[0]
        if n:
            raise BuildError(f"table {t}: {n} row(s) carry a tier the audience doesn't read")


def _authorizer(owned: set[str]):
    def allow(action, arg1, arg2, dbname, source):
        if action in _READS:
            return sqlite3.SQLITE_OK
        if action in _WRITES and arg1 in owned:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    return allow


def _commit_of(store: Path) -> str:
    """The store's commit, with +changes when its working tree differs. Empty if the
    store isn't the top of a git checkout."""
    def git(*args):
        return subprocess.run(["git", "-C", str(store), *args], capture_output=True,
                              text=True, check=False)
    try:
        top = git("rev-parse", "--show-toplevel")
    except OSError:
        return ""
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != store.resolve():
        return ""
    head = git("rev-parse", "HEAD")
    if head.returncode != 0:
        return ""
    dirty = git("status", "--porcelain").stdout.strip()
    return head.stdout.strip() + ("+changes" if dirty else "")


def _plan(reg: Register, audience: str, stages: list[Stage]) -> tuple[list[str], list[Source]]:
    """The tiers the audience reads, lowest first, and their stores as sources."""
    order = layers.order(reg, audience)
    absent = [t for t in order if reg.tiers[t].store_path is None
              or not reg.tiers[t].store_path.is_dir()]
    if absent:
        raise BuildError(f"stores not on this machine: {', '.join(absent)}")
    names = [s.name for s in stages]
    if len(set(names)) != len(names):
        raise BuildError("two stages share a name")
    return order, [Source(t, reg.tiers[t].store_path) for t in order]


def _run_stages(ctx: Context, stages: list[Stage], order: list[str], rep: BuildReport) -> None:
    """Run each stage once, in order, under the rules of a build: a stage writes only the
    tables it owns, and every row carries a tier the audience reads."""
    con, base = ctx.con, order[0]
    con.executescript(BUILD_SCHEMA)
    for n, stage in enumerate(stages, 1):
        before = _tables(con)
        try:
            con.executescript(stage.schema)
        except sqlite3.Error as e:
            raise BuildError(f"stage {stage.name}: its tables couldn't be created "
                             f"({e})") from None
        owned = _tables(con) - before
        _check_tier_columns(con, owned)
        start = time.perf_counter()
        con.set_authorizer(_authorizer(owned))
        try:
            stage.run(ctx)
            con.commit()
        except sqlite3.DatabaseError as e:
            raise BuildError(f"stage {stage.name}: {e}") from None
        except Exception as e:
            raise BuildError(f"stage {stage.name}: {e.__class__.__name__}: {e}") from None
        finally:
            con.set_authorizer(None)
        _check_tier_values(con, owned, order)
        rows = sum(con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in owned)
        con.execute("INSERT INTO build_stage VALUES (?, ?, ?, ?, ?)",
                    (n, stage.name, round(time.perf_counter() - start, 3), rows, base))
        rep.stages.append((stage.name, rows))


@contextmanager
def scratch(reg: Register, audience: str, stages: list[Stage],
            lexemes: frozenset[str] | None = None):
    """Run `stages` for `audience` into a database no store holds (`db.scratch`), and give
    its connection for as long as the block lasts. Nothing is published and no store is
    written: not its database, its staging file or its lock. `lexemes` limits the cells
    built to those lexemes (Context.lexemes)."""
    order, sources = _plan(reg, audience, stages)
    with db.scratch() as con:
        ctx = Context(con=con, audience=audience, sources=sources, register=reg,
                      lexemes=lexemes)
        _run_stages(ctx, stages, order, BuildReport(audience=audience, tiers=order))
        yield con


def build(reg: Register, audience: str, stages: list[Stage]) -> BuildReport:
    """Build `audience`'s database in its own store from the stores it reads."""
    order, sources = _plan(reg, audience, stages)
    store = reg.tiers[audience].store_path
    rep = BuildReport(audience=audience, tiers=order)
    base = order[0]
    try:
        staging = db.Staging(store).__enter__()
    except db.DbError as e:
        raise BuildError(str(e)) from None
    try:
        con = staging.con
        ctx = Context(con=con, audience=audience, sources=sources, register=reg)
        _run_stages(ctx, stages, order, rep)
        bad = con.execute("PRAGMA integrity_check").fetchone()[0]
        if bad != "ok":
            raise BuildError(f"the built database failed its integrity check ({bad})")
        fk = con.execute("PRAGMA foreign_key_check").fetchone()
        if fk is not None:
            raise BuildError(f"table {fk[0]}: a row points at a record that isn't there")
        con.executemany(
            "INSERT INTO build VALUES (?, ?, ?)",
            [("schema", SCHEMA_VERSION, base), ("audience", audience, base),
             ("tiers", " ".join(order), base),
             ("built_at", datetime.now(timezone.utc).isoformat(timespec="seconds"), base),
             ("sealed", "1", base)]
            + [(f"commit:{s.tier}", _commit_of(s.path), s.tier) for s in sources])
        staging.publish()
    finally:
        staging.__exit__(None, None, None)
    return rep
