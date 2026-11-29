"""Rendering a store's pages from its database (knowledge/spec_build.md, "Rendering pages").

A consumer: it reads the database through `db.connect_ro` and writes files under
`renderings/`. The store's `render/` folder holds every word of page wording.

For an audience that reads several stores, `store` is the audience's view
(lectkit/audience.py): the wording is composed across those stores, and the database and
the renderings are the audience's own. A build above the tier the site belongs to also
writes `audience.json` beside its pages: the audience, the tiers read and each store's
commit as the database records it. The wording for the mark on its pages is the `audiences`
list of render/site.yaml, `{tier, label, note}`, one row for each audience that has its own.
"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from typing import Callable

from lectkit import audience, db, renamed, yamlio

SITE_REL = "render/site.yaml"
PAGES_REL = "render/pages"
OUT_REL = "renderings"

CSS = """
:root{--bg:#fbfaf7;--fg:#1d1c1a;--mute:#6b675f;--line:#dedad2;--head:#f0ede6;
--att:#1f6f43;--attbg:#e6f3ea;--pred:#6b675f;--accent:#8a4b1f}
@media (prefers-color-scheme:dark){:root{--bg:#171614;--fg:#ebe8e2;--mute:#9d988e;
--line:#34312c;--head:#221f1c;--att:#7fd1a0;--attbg:#18301f;--pred:#9d988e;--accent:#e0a36f}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 system-ui,sans-serif}
main{max-width:1100px;margin:0 auto;padding:2rem 16px 4rem}
h1{font-size:1.8rem;margin:0 0 .3rem}
h2{margin-top:2.6rem;border-bottom:2px solid var(--line);padding-bottom:.3rem}
p.lede{color:var(--mute);max-width:70ch}
p.note{color:var(--mute);font-size:.85rem;max-width:75ch}
nav.toc,nav.links{display:flex;flex-wrap:wrap;gap:.4rem 1rem;margin:1rem 0;font-size:.9rem}
a{color:var(--accent)}
.scroll{overflow-x:auto}
table{border-collapse:collapse;font-size:.88rem}
th,td{border:1px solid var(--line);padding:.3rem .55rem;text-align:left;vertical-align:top}
thead th{background:var(--head);font-weight:600}
td.num{text-align:right}
.mute{color:var(--mute)}
"""


class RenderError(ValueError):
    pass


def one_line(value: object) -> str:
    return " ".join(str(value if value is not None else "").split())


@dataclass
class PageContext:
    con: sqlite3.Connection
    page: str
    wording: dict
    lang: str
    files: dict[str, str]          # page name -> file name, for the pages being published
    store: Path | None = None      # for a page that reads the store's guides
    more: dict[str, str] = field(default_factory=dict)     # further files: path -> text
    binary: dict[str, bytes] = field(default_factory=dict)  # further files that aren't text
    owned: set[str] = field(default_factory=set)           # folders this page alone fills
    counts: Counter = field(default_factory=Counter)       # what the page reports
    tagger: object | None = None   # the site's word marking, where the store has it on

    def mark(self, text: object, lect: object = None) -> tuple[str, str] | None:
        """(language tag, data-syl) of a form the page's script will draw, as the site's
        word marking gives them for a form printed on a page; None where the marking is
        off or the text holds no word of the lect it can divide."""
        t = self.tagger
        if t is None or not text:
            return None
        entries = t.entries(str(text))
        return (self.mark_lang(lect), entries) if entries else None

    def mark_lang(self, lect: object = None) -> str:
        """The language tag the marking gives a lect's words, or its default tag."""
        return self.tagger.langs.get(str(lect), self.tagger.default)

    def _claim(self, rel: str) -> None:
        parts = rel.split("/")
        if not rel or rel.startswith("/") or "\\" in rel or ":" in rel \
                or any(p in ("", ".", "..") or p.startswith(".") for p in parts):
            raise RenderError(f"page {self.page}: {rel!r} isn't a path inside the site")
        if rel in self.more or rel in self.binary or rel in self.files.values():
            raise RenderError(f"page {self.page}: {rel!r} is written twice")

    def add_file(self, rel: str, text: str) -> None:
        """A further file of this page, at a path under the site's folder."""
        self._claim(rel)
        self.more[rel] = text

    def add_binary(self, rel: str, data: bytes) -> None:
        """A further file that isn't text, such as a clip or a package, written as it is."""
        self._claim(rel)
        self.binary[rel] = data

    def own_folder(self, rel: str) -> None:
        """Say a folder holds this page's files only. After the render, a file in it that
        this render didn't write is removed, so a withdrawn guide leaves nothing behind."""
        self.owned.add(rel.strip("/"))

    def text(self, key: str) -> str:
        """A wording value the page can't do without, escaped."""
        v = self.wording.get(key)
        if not isinstance(v, str) or not v.strip():
            raise RenderError(f"page {self.page}: its wording needs {key!r}")
        return escape(one_line(v))

    def opt(self, key: str) -> str:
        """A wording value the page can do without, escaped; empty when absent."""
        return escape(one_line(self.wording.get(key)))

    def links(self) -> str:
        """The wording's links to other published pages, as a nav element."""
        out = []
        for row in self.wording.get("links") or []:
            target = self.files.get(str(row.get("page", ""))) if isinstance(row, dict) else None
            if target and row.get("text"):
                out.append(f'<a href="{escape(target)}">{escape(one_line(row["text"]))}</a>')
        return f'<nav class="links">{"".join(out)}</nav>' if out else ""

    def shell(self, body: str, css: str = "") -> str:
        """A whole page around `body`, with the wording's title and lede."""
        lede = self.opt("lede")
        return document(self.lang, self.text("title"), f'<h1>{self.text("title")}</h1>\n'
                        + (f'<p class="lede">{lede}</p>\n' if lede else "")
                        + self.links() + "\n" + body, css)


def document(lang: str, title: str, inner: str, css: str = "") -> str:
    """An HTML document around `inner`. `title` is already escaped."""
    return (f'<!DOCTYPE html>\n<html lang="{escape(lang)}"><head><meta charset="UTF-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
            f'<title>{title}</title><style>{CSS}{css}</style></head>\n'
            f'<body><main>\n{inner}\n</main></body></html>\n')


@dataclass(frozen=True)
class Page:
    name: str
    render: Callable[[PageContext], str | None]    # None: the store has nothing for it to show


@dataclass
class RenderReport:
    out: Path
    written: list[tuple[str, str]] = field(default_factory=list)   # (page, file)
    skipped: list[str] = field(default_factory=list)
    unwritten: list[str] = field(default_factory=list)             # pages with nothing to show
    more: dict[str, list[str]] = field(default_factory=dict)       # page -> its further files
    removed: list[str] = field(default_factory=list)               # stale files taken away
    counts: dict[str, Counter] = field(default_factory=dict)       # page -> what it reported
    forms: int | None = None                                       # distinct lect forms marked


def _load(path: Path, what: str) -> dict:
    try:
        doc = yamlio.load_file(path)
    except yamlio.YamlError:
        raise RenderError(f"{what} is not valid YAML") from None
    if not isinstance(doc, dict):
        raise RenderError(f"{what} must be a mapping")
    return doc


def _folderless(name: object) -> bool:
    return isinstance(name, str) and bool(name.strip()) and "/" not in name \
        and "\\" not in name and not name.startswith(".")


def locate(store: Path) -> tuple[dict, Path]:
    """(the store's site file, the folder its site is rendered in)."""
    store = Path(store)
    site = _load(store / SITE_REL, SITE_REL) if (store / SITE_REL).is_file() else {}
    renamed.check(site, "site", SITE_REL, RenderError)
    prefix = site.get("prefix") or ""
    if prefix and not _folderless(prefix):
        raise RenderError(f"{SITE_REL}: prefix must be one folder name")
    home = db.home(store)
    return site, (home / OUT_REL / prefix if prefix else home / OUT_REL)


def manifest(con: sqlite3.Connection, view: dict) -> str:
    """What audience.json holds for a build above the site's own tier. The render stops
    if the database is another audience's."""
    build = {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM build")}
    if build.get("audience") != view["audience"]:
        raise RenderError(f"the database at {db.DB_REL} wasn't built for {view['audience']}; "
                          f"run the build for this audience")
    return json.dumps({"audience": view["audience"], "name": view["name"],
                       "tiers": view["tiers"],
                       "commits": {t: build.get(f"commit:{t}", "") for t in view["tiers"]}},
                      ensure_ascii=False, indent=1) + "\n"


def _sweep(out: Path, files: list[str], folders: set[str], keep: set[str], rep: RenderReport) -> None:
    """Remove the named files, and every file of the folders that isn't one to keep."""
    stale = [out / rel for rel in files] \
        + [f for d in sorted(folders) for f in sorted((out / d).rglob("*"))]
    for f in stale:
        rel = f.relative_to(out).as_posix()
        if f.is_file() and rel not in keep:
            f.unlink()
            rep.removed.append(rel)


def render(store: Path, pages: list[Page], only: str | None = None) -> RenderReport:
    store = Path(store)
    if only is not None and only not in {p.name for p in pages}:
        raise RenderError(f"the kit has no page {only!r}")
    site, out = locate(store)
    rep = RenderReport(out=out)
    wording: dict[str, dict] = {}
    for p in pages:
        rel = f"{PAGES_REL}/{p.name}.yaml"
        if not (store / rel).is_file():
            rep.skipped.append(p.name)
            continue
        w = _load(store / rel, rel)
        renamed.check(w, "page-wording", rel, RenderError)
        if not _folderless(w.get("file")):
            raise RenderError(f"page {p.name}: its wording needs 'file', a file name with "
                              f"no folder")
        wording[p.name] = w
    files = {n: w["file"] for n, w in wording.items()}
    try:
        con = db.connect_ro(store)
    except db.DbError as e:
        raise RenderError(str(e)) from None
    try:
        view = audience.info(store)
        whose = manifest(con, view) if view else None
        from lectkit import words          # it reads this module's errors and paths
        tagger = words.Tagger.open(con, store)
        for p in pages:
            if p.name not in wording or (only is not None and p.name != only):
                continue
            ctx = PageContext(con=con, page=p.name, wording=wording[p.name],
                              lang=str(site.get("language") or "en"), files=files, store=store,
                              tagger=tagger)
            text = p.render(ctx)
            if text is None:               # and what an earlier render wrote for it goes
                rep.unwritten.append(p.name)
                rep.counts[p.name] = ctx.counts
                _sweep(out, [files[p.name]], ctx.owned, set(), rep)
                continue
            out.mkdir(parents=True, exist_ok=True)
            if tagger is not None:         # the words of the lect, marked the same on every page
                tagger.counts.clear()
                text = tagger.page(files[p.name], text)
                for rel in [r for r in ctx.more if r.endswith(".html")]:
                    ctx.more[rel] = tagger.page(rel, ctx.more[rel])
                ctx.counts.update(tagger.counts)
            (out / files[p.name]).write_text(text, encoding="utf-8", newline="\n")
            rep.written.append((p.name, files[p.name]))
            for rel, more in ctx.more.items():
                (out / rel).parent.mkdir(parents=True, exist_ok=True)
                (out / rel).write_text(more, encoding="utf-8", newline="\n")
            for rel, data in ctx.binary.items():
                (out / rel).parent.mkdir(parents=True, exist_ok=True)
                (out / rel).write_bytes(data)
            _sweep(out, [], ctx.owned, {*ctx.more, *ctx.binary}, rep)
            rep.more[p.name] = sorted({*ctx.more, *ctx.binary})
            rep.counts[p.name] = ctx.counts
        if tagger is not None and rep.written:
            from lectkit import sound      # the model the page's sound is made from
            for rel, more in {**tagger.files(), **sound.files(con, store)}.items():
                (out / rel).parent.mkdir(parents=True, exist_ok=True)
                (out / rel).write_text(more, encoding="utf-8", newline="\n")
            rep.forms = len(tagger.forms)
        if view and view["marked"]:        # nobody can take this site for the open one
            out.mkdir(parents=True, exist_ok=True)
            (out / audience.MANIFEST).write_text(whose, encoding="utf-8", newline="\n")
    finally:
        con.close()
    return rep
