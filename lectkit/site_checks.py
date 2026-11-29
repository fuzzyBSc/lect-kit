"""Checking a rendered site (features/check_site.feature).

A consumer that reads only renderings/ and the `checks` section of render/site.yaml:

    page_kb    the most a page may weigh, compressed (100 unless given)
    elements   the most elements a page may have (1500 unless given)
    strict     true: an over-weight or over-full page is an error, not a warning
    skip       path patterns of files no check reads
    patterns   [{name, regex}]: the store's own marks that must not reach a reader
    exempt     path patterns of pages the marks check leaves out

A finding names a file and what was found. It never quotes the page.

It also holds the site to its audience (lectkit/audience.py). In a build above the tier the
site belongs to, a whole page with no mark, a mark naming another audience and a missing or
mistaken audience.json are errors. In any other build a mark or an audience.json is.
"""
from __future__ import annotations

import fnmatch
import gzip
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

from lectkit import audience, shell, site

_HIDDEN = re.compile(r"<(code|pre|script|style)\b[^>]*>.*?</\1>", re.S)
_SCRIPTS = re.compile(r"<script\b[^>]*>.*?</script>", re.S)
_TAG = re.compile(r"<[^>]+>")
_HREF = re.compile(r'href="([^"]+)"')
_AUDIENCE = re.compile(r'<div class="lectkit-audience"[^>]*\bdata-audience="([^"]*)"')
_ID = re.compile(r'\b(?:id|name)="([^"]*)"')
MARKS = (
    ("a double-bracket link", re.compile(r"\[\[[^\]\n]{1,80}\]\]")),
    ("unconverted emphasis marks", re.compile(r"\*\*\w|\w\*\*")),
    ("an escaped tag", re.compile(r"&lt;/?[a-zA-Z][a-zA-Z0-9]*(?:\s|/?&gt;)")),
    ("a code fence", re.compile(r"```")),
    ("a backtick span", re.compile(r"`[^`\n]{1,120}`")),
    ("an attribute written out", re.compile(r'(?:\bdata-[a-z-]+|\bclass)="')),
)


@dataclass(frozen=True)
class Finding:
    level: str          # ERROR | WARN
    path: str
    message: str

    def __str__(self) -> str:
        return f"[{self.level}] {self.path}: {self.message}"


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    pages: int = 0

    def count(self, level: str) -> int:
        return sum(1 for f in self.findings if f.level == level)


class _Counter(HTMLParser):
    """Counts elements, and nothing inside template or noscript."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.n, self.inside = 0, 0

    def handle_starttag(self, tag, attrs):
        self.n += not self.inside
        self.inside += tag in ("template", "noscript")

    def handle_startendtag(self, tag, attrs):
        self.n += not self.inside

    def handle_endtag(self, tag):
        self.inside -= tag in ("template", "noscript") and self.inside > 0


def _fits(rel: str, patterns: object) -> bool:
    return any(fnmatch.fnmatchcase(rel, str(p)) for p in patterns or [])


def check(store: Path) -> Report:
    info, out = site.locate(store)
    conf = info.get("checks") if isinstance(info.get("checks"), dict) else {}
    if not out.is_dir():
        raise site.RenderError("nothing is rendered yet")
    rep = Report()
    texts = {f.relative_to(out).as_posix(): f.read_text(encoding="utf-8")
             for f in sorted(out.rglob("*.html"))}
    texts = {rel: t for rel, t in texts.items() if not _fits(rel, conf.get("skip"))}
    rep.pages = len(texts)
    marks = list(MARKS) + [(str(p.get("name")), re.compile(str(p.get("regex"))))
                           for p in conf.get("patterns") or [] if isinstance(p, dict)]
    level = "ERROR" if conf.get("strict") else "WARN"
    budget = int(conf.get("page_kb") or 100) * 1024
    limit = int(conf.get("elements") or 1500)
    ids: dict[str, set[str]] = {}

    def ids_of(rel: str) -> set[str]:
        if rel not in ids:
            ids[rel] = set(_ID.findall(texts[rel])) if rel in texts else \
                set(_ID.findall((out / rel).read_text(encoding="utf-8")))
        return ids[rel]
    view = audience.marked(store)
    whose = out / audience.MANIFEST
    if view is None and whose.is_file():
        rep.findings.append(Finding("ERROR", audience.MANIFEST, "is there, in a site that is no "
                                    "higher audience's"))
    elif view is not None and (not whose.is_file() or json.loads(
            whose.read_text(encoding="utf-8")).get("audience") != view["audience"]):
        rep.findings.append(Finding("ERROR", audience.MANIFEST, f"doesn't say the site is "
                                    f"{view['audience']}'s"))
    for rel, text in texts.items():
        def err(message: str, lvl: str = "ERROR") -> None:
            rep.findings.append(Finding(lvl, rel, message))
        if not _fits(rel, conf.get("exempt")):
            seen = _TAG.sub("\n", _HIDDEN.sub("", text)).replace("&amp;", "&").replace("&quot;", '"')
            for name, rx in marks:
                if rx.search(seen):
                    err(f"shows {name}")
        whole = "<html" in text[:2000].lower()
        named = _AUDIENCE.findall(text)
        if view is None and (named or shell.MARK[0] in text):
            err("carries an audience's mark, in a site that is no higher audience's")
        elif view is not None and shell._BODY_TAG.search(text) and named != [view["audience"]]:
            err(f"isn't marked as {view['audience']}'s")
        base = Path(rel).parent.as_posix() if whole else "."
        missing, unanchored = set(), set()
        for href in _HREF.findall(_SCRIPTS.sub("", text)):
            if re.match(r"(?:[a-z][a-z0-9+.-]*:|//|#)", href, re.I) or "${" in href or "' +" in href \
                    or '" +' in href:
                continue
            target, _, frag = href.partition("#")
            target = target.split("?")[0]
            path = Path(base, unquote(target)).as_posix() if target else rel
            path = "/".join(_normal(path.split("/")))
            if not (out / path).is_file():
                missing.add(path)
            elif frag and path.endswith(".html") and unquote(frag) not in ids_of(path):
                unanchored.add(path)
        for path in sorted(missing):
            err(f"links {path}, which isn't there")
        for path in sorted(unanchored):
            err(f"links a place in {path} that page doesn't have")
        size = len(gzip.compress(text.encode("utf-8"), 9))
        if size > budget:
            err(f"is {size // 1024 + 1} KB compressed, over the {budget // 1024} KB a page may be", level)
        counter = _Counter()
        counter.feed(text)
        if counter.n > limit:
            err(f"has {counter.n} elements, over the {limit} a page may have", level)
    return rep


def _normal(parts: list[str]) -> list[str]:
    out: list[str] = []
    for p in parts:
        if p == "..":
            out[-1:] = []
        elif p not in ("", "."):
            out.append(p)
    return out
