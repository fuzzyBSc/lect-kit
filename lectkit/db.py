"""The two ways to reach a store's database (knowledge/spec_build.md, "Two kinds of script").

`Staging` is the build's: a writable staging file under a lock, copied over the live
database only when the build asks. `connect_ro` is every consumer's: the live database,
opened read-only. Nothing else in the kit opens this database. `scratch` is a database no
store holds: stages run into it for a result that is read once and thrown away.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote

DB_REL = "data/lect.db"
LOCK_REL = "data/build.lock"
STAGING_SUFFIX = ".building"
VIEW_MARK = "lectkit-view.json"


class DbError(ValueError):
    pass


def home(store: Path) -> Path:
    """The store whose database and renderings a consumer given `store` uses: the store
    itself, or, for the view of an audience that reads several stores (lectkit/audience.py),
    the audience's own store, which the view sits two folders inside."""
    store = Path(store)
    return store.parent.parent if (store / VIEW_MARK).is_file() else store


def live_path(store: Path) -> Path:
    return home(store) / DB_REL


def _uri(path: Path, mode: str) -> str:
    return f"file:{quote(path.resolve().as_posix())}?mode={mode}"


def connect_ro(store: Path) -> sqlite3.Connection:
    """A consumer's read-only connection to the store's sealed database."""
    p = live_path(store)
    if not p.is_file():
        raise DbError(f"no database at {DB_REL}; run the build first")
    con = sqlite3.connect(_uri(p, "ro"), uri=True)
    con.row_factory = sqlite3.Row
    try:
        sealed = con.execute("SELECT 1 FROM build WHERE key = 'sealed'").fetchone()
    except sqlite3.DatabaseError:
        sealed = None
    if sealed is None:
        con.close()
        raise DbError(f"the database at {DB_REL} wasn't sealed; run the build again")
    return con


@contextmanager
def scratch():
    """A staging database that belongs to no store: held in memory, never a file, and gone
    when the block ends. Used by lectkit/pipeline.py only (`scratch`), for stages whose
    result is read at once, such as the forms a screen builds. It is never published."""
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
    finally:
        con.close()


class Staging:
    """The build's writable staging database. Used by lectkit/pipeline.py only."""

    def __init__(self, store: Path):
        self.store = Path(store)
        self.live = live_path(self.store)
        self.path = self.live.with_name(self.live.name + STAGING_SUFFIX)
        self.lock = self.store / LOCK_REL
        self.con: sqlite3.Connection | None = None
        self._locked = False

    def __enter__(self) -> "Staging":
        self.live.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise DbError(f"another build holds {LOCK_REL}; if none is running, delete "
                          f"the file") from None
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        self._locked = True
        if self.path.exists():
            self.path.unlink()
        self.con = sqlite3.connect(self.path)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        return self

    def publish(self) -> None:
        """Copy the finished staging database over the live one."""
        assert self.con is not None
        self.con.commit()
        dst = sqlite3.connect(self.live)
        try:
            self.con.backup(dst)
        finally:
            dst.close()

    def __exit__(self, *exc) -> None:
        if self.con is not None:
            self.con.close()
            self.con = None
        if self.path.exists():
            self.path.unlink()
        if self._locked:
            self.lock.unlink()
            self._locked = False
