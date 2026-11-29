"""The shell around a rendered site (features/site_shell.feature).

Consumers that run after the pages are written (knowledge/spec_build.md, "The site
shell"). They read only renderings/ and the store's render/shell.yaml, whose sections are
the steps a store wants:

    header   home ({text, label, href}), menu (the menu button's label), navigation
             ([{key, text, href, small_only}]), sections ([{match, navigation, crumb: {text,
             href}}]: the first whose pattern fits a page's path names its current
             navigation item and its crumb), skip (path patterns of pages that get no
             header), editions ({family, label, key, navigation}: a chooser of the
             editions of that chapters family of render/guides.yaml, named by the
             family's own `edition_labels` wording. The choice is kept in the reader's
             browser under `key`, the navigation item `navigation` then leads to the
             chosen edition's contents page, and on a page of one edition the chooser
             leads to the same chapter of another)
    landing  file, title, heading, intro ([paragraphs]), groups ([{key, heading, blurb, pages:
             [{file, title, purpose}]}]), other ({heading}: where rendered top-level pages
             no group lists are shown), unlisted (patterns never listed), footer, search
             ({index, link, label, placeholder, loading, none, failed, maximum, title, search,
             show, fold}: a box that searches a JSON list of entries the site holds, such
             as a dictionary family's index. `link` is an entry's address with "{id}" for
             its id; `title` names the field shown as the link, `search` the fields
             searched and `show` those shown after it; `fold` is [[pattern, replacement]]
             applied to both sides before they are compared; `heading` heads the
             dictionary's results where `also` is set; `also` ({file, maximum, groups:
             [{kind, heading, family, pages, levels, drop}]}) is an index of the site
             itself that the shell writes to `file` and the box searches beside the list:
             `chapters` takes each chapter a contents page of the chapters family
             `family` links (title, edition, the headings of `levels`, less those a
             `drop` pattern finds), `paradigm` the lexemes of the paradigm `pages`, and
             `sections` the headings with an anchor of `pages` at `levels`. Results are
             grouped under each group's heading, `maximum` at most in each), walk ({text}: a
             link to the walkthrough page above the groups, where there is one)
    minify   true: inline styles and scripts, and the files in assets/, are made smaller
    offline  name, short_name, description, theme, background, start (the start page),
             cache (the name the browser's caches go by; a build above the tier the site
             belongs to adds the audience to it, so two audiences' sites kept on one
             device never share a cache), icon ({text, foreground,
             background, png: [sizes], maskable: [sizes], apple: size}: the SVG icon, and
             PNG icons drawn by lectkit/icons.py as icons/icon-<size>.png and
             icons/maskable-<size>.png. A PNG the store keeps under render/icons/ by that
             name is used instead. `apple` is the size pages name as their touch icon),
             icons ([{file (under render/), sizes, purpose}]), page ({file,
             title, intro ([paragraphs]), save, remove, saving, saved, removed, failed}),
             packs ([{id, label, description, match: [patterns], always}]: the pack with no
             match takes the rest), exclude (patterns no pack takes)

A store with a render/walkthrough.yaml (format `site-walkthrough`) also gets a page that
walks a reader through the site, written before the landing page:

    file, title, heading, intro ([paragraphs]), labels ({who, try, go}), editions
    ({family}: as the header's), targets ({name: {match, contains, contents}}: a named
    place worked out from the site. For each edition it is the edition's contents page
    (`contents: true`), or the first page the contents page links to whose path fits
    `match` and whose text holds `contains`), doors ([{key, heading, blurb, features:
    [{target, title, who, what, try}]}]: `target` is a page's path or a target's name)

A feature whose page isn't on the site is left out and counted, and a door with none
left is left out. A feature's link to a named target is one link for each edition.

All hrefs and patterns are paths from the top of the site. Three further steps run after
the header where the store has their own files: the page's sound (render/sound.yaml,
lectkit/sound.py), read-aloud (render/read_aloud.yaml, lectkit/read_aloud.py) and braille
downloads (render/braille.yaml, lectkit/braille.py).

A build above the tier the site belongs to (lectkit/audience.py) gets one more step,
whatever the store's files ask for: every whole page starts with a mark saying whose the
site is. Its words are the `label` and `note` render/site.yaml gives the audience under
`audiences`, or the name the register gives the tier.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import posixpath
import re
import shutil
from collections import Counter
from dataclasses import dataclass, field
from html import escape, unescape
from pathlib import Path
from urllib.parse import quote

from lectkit import audience, icons, renamed, site, yamlio
from lectkit.site import RenderError, one_line

CONF_REL = "render/shell.yaml"
WALK_REL = "render/walkthrough.yaml"
GUIDES_REL = "render/guides.yaml"
STEPS = ("header", "landing", "minify", "offline")
ASSETS = Path(__file__).resolve().parent / "assets"
BODY = ("<!-- lectkit-site-header -->", "<!-- /lectkit-site-header -->")
HEAD = ("<!-- lectkit-site-head -->", "<!-- /lectkit-site-head -->")
MARK = ("<!-- lectkit-audience -->", "<!-- /lectkit-audience -->")
MARK_STYLE = ("background:#7a1f1f;color:#fff;padding:.5rem 16px;text-align:center;"
              "font:600 .95rem/1.4 system-ui,sans-serif")
OWN_FOLDERS = ("assets", "icons", "offline")
_BODY_TAG = re.compile(r"<body[^>]*>")
_STYLE = re.compile(r"<style>(.*?)</style>", re.S)
_SCRIPT = re.compile(r"<script>(.*?)</script>", re.S)

LANDING_CSS = """
section.group{margin-top:2rem}section.group h2{margin:0 0 .2rem}
ul.pages{list-style:none;padding:0}ul.pages li{margin:.5rem 0}
ul.pages a{font-weight:600}ul.pages span{color:var(--mute);display:block;font-size:.9rem}
footer{margin-top:3rem;color:var(--mute);font-size:.85rem}
.lectkit-search label{display:block;font-weight:600}.lectkit-search input{font:inherit;padding:.4rem;width:100%;max-width:28rem}
.lectkit-results{list-style:none;padding:0}.lectkit-results li{margin:.4rem 0}.lectkit-results span{color:var(--mute);margin-left:.5rem}
.lectkit-door{margin-top:2rem}.lectkit-feature{border-top:1px solid var(--line);padding:.6rem 0}.lectkit-feature h3{margin:0 0 .2rem}
.lectkit-feature p{margin:.2rem 0}.lectkit-who{color:var(--mute);font-size:.9rem}.lectkit-go a{font-weight:600;margin-right:.6rem}
nav.lectkit-doors a{display:inline-block;margin:0 .7rem .4rem 0}
.lectkit-packs label{display:block;margin:.4rem 0}.lectkit-status{color:var(--mute)}
"""


@dataclass
class ShellReport:
    did: list[tuple[str, str]] = field(default_factory=list)       # (step, what it did)
    counts: Counter = field(default_factory=Counter)


def load_config(store: Path) -> dict | None:
    p = Path(store) / CONF_REL
    if not p.is_file():
        return None
    try:
        conf = yamlio.load_file(p)
    except yamlio.YamlError:
        raise RenderError(f"{CONF_REL} is not valid YAML") from None
    if not isinstance(conf, dict):
        raise RenderError(f"{CONF_REL} must be a mapping")
    renamed.check(conf, "site-shell", CONF_REL, RenderError)
    for key in conf:
        if key not in STEPS:
            raise RenderError(f"{CONF_REL}: names a section the kit doesn't have ({key})")
    return conf


def _fits(rel: str, patterns: object) -> bool:
    return any(fnmatch.fnmatchcase(rel, str(p)) for p in patterns or [])


def _text(d: object, key: str) -> str:
    return escape(one_line(d.get(key) if isinstance(d, dict) else None))


def _paras(d: dict, key: str) -> str:
    v = d.get(key) or []
    return "".join(f"<p>{escape(one_line(p))}</p>\n" for p in (v if isinstance(v, list) else [v]))


def pages(out: Path) -> list[str]:
    """The site's HTML files, as paths from its top."""
    return sorted(f.relative_to(out).as_posix() for f in out.rglob("*.html"))


def reading_pages(out: Path, conf: dict) -> list[str]:
    """The pages a person reads: whole documents, outside the shell's own folders, that the
    header's skip patterns don't name."""
    skip = (conf.get("header") or {}).get("skip")
    return [rel for rel in pages(out) if rel.split("/")[0] not in OWN_FOLDERS
            and not _fits(rel, skip) and "<body" in (out / rel).read_text(encoding="utf-8")]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _between(text: str, marks: tuple[str, str], block: str, before: str | None, after: re.Pattern | None) -> str:
    """`text` with `block` between its marks: in place of the block already there, else
    just before `before`, else just after the first match of `after`."""
    whole = f"{marks[0]}{block}{marks[1]}"
    if marks[0] in text and marks[1] in text:
        return text[:text.index(marks[0])] + whole + text[text.index(marks[1]) + len(marks[1]):]
    if before is not None:
        at = text.find(before)
        return text[:at] + whole + "\n" + text[at:] if at >= 0 else text
    m = after.search(text)
    return text[:m.end()] + "\n" + whole + text[m.end():]


def _yaml(store: Path, rel: str) -> dict:
    p = Path(store) / rel
    try:
        doc = yamlio.load_file(p) if p.is_file() else {}
    except yamlio.YamlError:
        raise RenderError(f"{rel} is not valid YAML") from None
    return doc if isinstance(doc, dict) else {}


def editions(store: Path, out: Path, rule: object) -> list[dict]:
    """The editions of the chapters family a rule names that have a contents page on the
    site: code, label (the family's own wording), contents page, folder and suffix."""
    name = one_line(rule.get("family")) if isinstance(rule, dict) else ""
    fam = next((f for f in _yaml(store, GUIDES_REL).get("families") or []
                if isinstance(f, dict) and f.get("name") == name), None)
    if fam is None:
        return []
    labels = _yaml(store, f"render/pages/{name}.yaml").get("edition_labels")
    labels = labels if isinstance(labels, dict) else {}
    found = []
    for ed in fam.get("editions") or []:
        code, contents = one_line(ed.get("code")), f"{one_line(ed.get('contents'))}.html"
        if (out / contents).is_file():
            found.append({"code": code, "label": one_line(labels.get(code) or code), "contents": contents,
                          "folder": one_line(ed.get("folder") or code), "suffix": one_line(ed.get("suffix"))})
    return found


# ── the walkthrough ──

_HREF = re.compile(r'<a\s[^>]*href="([^"#]+)')


def walkthrough(store: Path, out: Path, lang: str, rep: ShellReport) -> str | None:
    """Write the store's walkthrough page; its path, or None where the store has none."""
    c = _yaml(store, WALK_REL)
    if not c.get("file"):
        return None
    file, have = one_line(c["file"]), set(pages(out))
    eds = editions(store, out, c.get("editions"))
    labels = c.get("labels") if isinstance(c.get("labels"), dict) else {}

    def named(rule: dict) -> list[tuple[str, str, str]]:
        """(edition code, label, page) of a target for each edition that has it."""
        got = []
        for ed in eds:
            if rule.get("contents"):
                got.append((ed["code"], ed["label"], ed["contents"]))
                continue
            listed = _HREF.findall((out / ed["contents"]).read_text(encoding="utf-8"))
            page = next((rel for rel in listed if rel in have and _fits(rel, [rule.get("match") or "*"])
                         and one_line(rule.get("contains")) in (out / rel).read_text(encoding="utf-8")), None)
            if page:
                got.append((ed["code"], ed["label"], page))
        return got
    targets = {str(k): named(v) for k, v in (c.get("targets") or {}).items() if isinstance(v, dict)}
    doors, jumps = [], []
    for door in c.get("doors") or []:
        feats = []
        for f in door.get("features") or []:
            target = one_line(f.get("target"))
            links = targets.get(target) if target in targets else ([("", "", target)] if target in have else [])
            if not links:
                rep.counts["walkthrough: features left out: the page isn't on the site"] += 1
                continue
            go = "".join(f'<a href="{escape(rel)}"' + (f' data-edition="{escape(code)}"' if code else "")
                         + f'>{_text(labels, "go")}{" " + escape(label) if label else ""}</a>'
                         for code, label, rel in links)
            feats.append(f'<div class="lectkit-feature"><h3>{_text(f, "title")}</h3>\n'
                         f'<p class="lectkit-who">{_text(labels, "who")} {_text(f, "who")}</p>\n<p>{_text(f, "what")}</p>\n'
                         f'<p class="lectkit-try">{_text(labels, "try")} {_text(f, "try")}</p>\n<p class="lectkit-go">{go}</p></div>')
        if feats:
            key = _text(door, "key")
            jumps.append(f'<a href="#{key}">{_text(door, "heading")}</a>')
            doors.append(f'<section class="lectkit-door" id="{key}"><h2>{_text(door, "heading")}</h2>\n'
                         f'<p>{_text(door, "blurb")}</p>\n' + "\n".join(feats) + "</section>")
    inner = (f'<h1>{_text(c, "heading") or _text(c, "title")}</h1>\n' + _paras(c, "intro")
             + f'<nav class="lectkit-doors">{"".join(jumps)}</nav>\n' + "\n".join(doors))
    _write(out / file, site.document(lang, _text(c, "title"), inner, LANDING_CSS))
    rep.did.append(("walkthrough", file))
    return file


# ── landing ──

_TAGS = re.compile(r"<[^>]+>")
_H1 = re.compile(r"<h1\b[^>]*>(.*?)</h1>", re.S)
_TITLE = re.compile(r"<title>(.*?)</title>", re.S)
_HN = re.compile(r'<h([1-6])\b[^>]*\bid="([^"]+)"[^>]*>(.*?)</h\1>', re.S)
_SECTION = re.compile(r'<section\b[^>]*\bid="([^"]+)"[^>]*>\s*<h([1-6])>(.*?)</h\2>', re.S)
_PDATA = re.compile(r'<script type="application/json" id="lkp-data">(.*?)</script>', re.S)
INDEX_REL = "assets/lk_site_index.json"
KINDS_CSS = ".lectkit-kind>p{font-weight:600;margin:.8rem 0 .2rem}.lectkit-kind ul{list-style:none;padding:0}\n"


def _plain(html: str) -> str:
    return one_line(unescape(_TAGS.sub("", html)))


def _title(text: str) -> str:
    m = _H1.search(text) or _TITLE.search(text)
    return _plain(m.group(1)) if m else ""


def _headings(text: str, g: dict) -> list[tuple[str, str]]:
    """(text, anchor) of each heading of the group's levels with an anchor of its own, or
    opening a section with one, that no `drop` pattern finds, in the page's order."""
    levels = {int(n) for n in g.get("levels") or [2]}
    drop = [re.compile(str(p)) for p in g.get("drop") or []]
    found = sorted([(m.start(), m.group(1), m.group(2), m.group(3)) for m in _HN.finditer(text)]
                   + [(m.start(), m.group(2), m.group(1), m.group(3)) for m in _SECTION.finditer(text)])
    got = [(_plain(t), a) for _, n, a, t in found if int(n) in levels]
    return [(t, a) for t, a in got if t and not any(p.search(t) for p in drop)]


def _listed(out: Path, g: dict, rep: ShellReport) -> list[tuple[str, str]]:
    """(path, text) of each page the group lists that is on the site."""
    got = []
    for rel in g.get("pages") or []:
        rel = one_line(rel)
        if (out / rel).is_file():
            got.append((rel, (out / rel).read_text(encoding="utf-8")))
        else:
            rep.counts["landing: search: listed pages that weren't rendered"] += 1
    return got


def _chapters(store: Path, out: Path, g: dict) -> list[dict]:
    got, seen = [], set()
    for ed in editions(store, out, g):
        top = posixpath.dirname(ed["contents"])
        for href in _HREF.findall((out / ed["contents"]).read_text(encoding="utf-8")):
            rel = posixpath.normpath(posixpath.join(top, href))
            if rel in seen or not rel.startswith(ed["folder"] + "/") or not (out / rel).is_file():
                continue
            seen.add(rel)
            text = (out / rel).read_text(encoding="utf-8")
            got.append({"t": _title(text), "u": rel, "e": ed["code"], "w": ed["label"],
                        "h": [list(h) for h in _headings(text, g)]})
    return got


def _lexemes(out: Path, g: dict, rep: ShellReport) -> list[dict]:
    got = []
    for rel, text in _listed(out, g, rep):
        m = _PDATA.search(text)
        for row in (json.loads(m.group(1)).get("lex") or []) if m else []:
            got.append({"t": one_line(row[1]), "u": f"{rel}#{quote(str(row[0]), safe='')}", "l": one_line(row[2])})
    return got


def _sections(out: Path, g: dict, rep: ShellReport) -> list[dict]:
    return [{"t": t, "u": f"{rel}#{a}", "w": _title(text)}
            for rel, text in _listed(out, g, rep) for t, a in _headings(text, g)]


def site_index(store: Path, out: Path, also: dict, rep: ShellReport) -> tuple[str, list[str]] | None:
    """Write the index of the site's own pages a search rule's `also` asks for: its path
    and the headings of the groups that have entries, or None where none has any."""
    entries, heads = [], []
    for g in also.get("groups") or []:
        kind = one_line(g.get("kind"))
        if kind == "chapters":
            got = _chapters(store, out, g)
        elif kind in ("paradigm", "sections"):
            got = (_lexemes if kind == "paradigm" else _sections)(out, g, rep)
        else:
            raise RenderError(f"{CONF_REL}: landing: search: also: a kind the kit doesn't have ({kind})")
        if not got:
            rep.counts["landing: search: groups with nothing on the site"] += 1
            continue
        entries += [dict(e, g=len(heads)) for e in got]
        heads.append(one_line(g.get("heading")))
    if not entries:
        return None
    file = one_line(also.get("file")) or INDEX_REL
    _write(out / file, json.dumps(entries, ensure_ascii=False, separators=(",", ":")) + "\n")
    rep.counts["landing: search: entries in the site index"] += len(entries)
    return file, heads


def _search(out: Path, s: dict, has_index: bool = True, more: tuple[str, list[str]] | None = None) -> str:
    """The landing page's search box: every word and field name in attributes."""
    _write(out / "assets/lk_search.js", (ASSETS / "lk_search.js").read_text(encoding="utf-8"))
    keys = ("index", "link", "loading", "none", "failed", "title") if has_index else ("loading", "none", "failed")
    data = "".join(f' data-{k}="{_text(s, k)}"' for k in keys)
    lists = "".join(f' data-{k}="{escape(json.dumps(s.get(k) or [], ensure_ascii=False))}"'
                    for k in ("search", "show", "fold"))
    if more:
        each = int((s.get("also") or {}).get("maximum") or s.get("maximum") or 20)
        lists += (f' data-site="{escape(more[0])}" data-heading="{_text(s, "heading")}" data-each="{each}"'
                  f' data-kinds="{escape(json.dumps(more[1], ensure_ascii=False))}"')
    return (f'<div class="lectkit-search"{data}{lists} data-max="{int(s.get("maximum") or 20)}">'
            f'<label for="lectkit-query">{_text(s, "label")}</label>'
            f'<input id="lectkit-query" type="search" autocomplete="off" placeholder="{_text(s, "placeholder")}">'
            f'<p class="lectkit-status" role="status"></p><ul class="lectkit-results"></ul></div>\n'
            f'<script src="assets/lk_search.js" defer></script>\n')


def landing(out: Path, conf: dict, lang: str, rep: ShellReport, walk: str | None = None,
            store: Path | None = None) -> None:
    c = conf["landing"]
    file = one_line(c.get("file")) or "index.html"
    have = set(pages(out))
    listed, parts = {file, walk}, []
    for g in c.get("groups") or []:
        items = []
        for p in g.get("pages") or []:
            rel = one_line(p.get("file"))
            listed.add(rel)
            if rel.split("#")[0] not in have:
                rep.counts["landing: listed pages that weren't rendered"] += 1
                continue
            items.append(f'<li><a href="{escape(rel)}">{_text(p, "title")}</a>'
                         f'<span>{_text(p, "purpose")}</span></li>')
        if items:
            blurb = f'<p>{_text(g, "blurb")}</p>\n' if g.get("blurb") else ""
            anchor = f' id="{_text(g, "key")}"' if g.get("key") else ""
            parts.append(f'<section class="group"{anchor}><h2>{_text(g, "heading")}</h2>\n{blurb}'
                         f'<ul class="pages">\n' + "\n".join(items) + "\n</ul></section>")
    offline_file = one_line(((conf.get("offline") or {}).get("page") or {}).get("file"))
    loose = [rel for rel in sorted(have) if "/" not in rel and rel not in listed
             and rel != offline_file and not _fits(rel, c.get("unlisted"))]
    rep.counts["landing: rendered pages no group lists"] += len(loose)
    if loose and isinstance(c.get("other"), dict):
        parts.append(f'<section class="group"><h2>{_text(c["other"], "heading")}</h2>\n<ul class="pages">\n'
                     + "\n".join(f'<li><a href="{escape(r)}">{escape(Path(r).stem.replace("_", " "))}</a></li>'
                                 for r in loose) + "\n</ul></section>")
    foot = _paras(c, "footer")
    top = ""
    if walk and isinstance(c.get("walk"), dict):
        top += f'<p class="lectkit-walk"><a href="{escape(walk)}">{_text(c["walk"], "text")}</a></p>\n'
    s = c.get("search") if isinstance(c.get("search"), dict) else {}
    has_index = bool(s.get("index")) and (out / one_line(s.get("index"))).is_file()
    also = s.get("also") if isinstance(s.get("also"), dict) else None
    more = site_index(store, out, also, rep) if also else None
    if has_index or more:
        top += _search(out, s, has_index, more)
    elif c.get("search"):
        rep.counts["landing: search left out: the site has no such index"] += 1
    inner = (f'<h1>{_text(c, "heading") or _text(c, "title")}</h1>\n' + _paras(c, "intro") + top
             + "\n".join(parts) + (f"\n<footer>{foot}</footer>" if foot else ""))
    _write(out / file, site.document(lang, _text(c, "title"), inner, LANDING_CSS + (KINDS_CSS if more else "")))
    rep.did.append(("landing", file))


# ── offline: the page, then (after everything else is final) the lists ──

def cache_name(c: dict, view: dict | None) -> str:
    """The name the browser's caches go by: the store's, and above the tier the site
    belongs to the audience after it."""
    name = one_line(c.get("cache")) or "site"
    return f"{name}-{view['audience']}" if view else name


def offline_page(out: Path, conf: dict, lang: str, rep: ShellReport, view: dict | None = None) -> None:
    c = conf["offline"]
    page = c.get("page")
    if not isinstance(page, dict) or not page.get("file"):
        return
    words = "".join(f' data-{k}="{_text(page, k)}"' for k in ("saving", "saved", "removed", "failed"))
    inner = (f'<h1>{_text(page, "title")}</h1>\n' + _paras(page, "intro")
             + f'<div id="lectkit-offline" data-cache="{escape(cache_name(c, view))}"{words}>\n'
             f'<div class="lectkit-packs"></div>\n'
             f'<button type="button" class="lectkit-save">{_text(page, "save")}</button>\n'
             f'<button type="button" class="lectkit-remove">{_text(page, "remove")}</button>\n'
             f'<p class="lectkit-status" role="status"></p>\n</div>')
    _write(out / one_line(page["file"]), site.document(lang, _text(page, "title"), inner, LANDING_CSS))
    rep.did.append(("offline", one_line(page["file"])))


def _icon_svg(icon: dict) -> str:
    text = _text(icon, "text")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
            f'<rect width="512" height="512" fill="{_text(icon, "background") or "#444"}"/>'
            f'<text x="256" y="256" font-family="sans-serif" font-weight="700" '
            f'font-size="{max(60, 420 // max(len(text), 2))}" text-anchor="middle" '
            f'dominant-baseline="central" fill="{_text(icon, "foreground") or "#fff"}">{text}</text></svg>\n')


def offline_files(store: Path, out: Path, conf: dict, rep: ShellReport, view: dict | None = None) -> None:
    c = conf["offline"]
    listed = [{"src": "icons/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}]
    icon = c.get("icon") if isinstance(c.get("icon"), dict) else {}
    _write(out / "icons/icon.svg", _icon_svg(icon))
    for purpose, name, fill in (("any", "icon", 0.7), ("maskable", "maskable", 0.5)):
        for size in icon.get("png" if purpose == "any" else "maskable") or []:
            rel, size = f"icons/{name}-{int(size)}.png", int(size)
            own = Path(store) / "render" / rel
            data = own.read_bytes() if own.is_file() else icons.png(
                size, icon.get("text"), icon.get("foreground"), icon.get("background"), fill)
            (out / "icons").mkdir(parents=True, exist_ok=True)
            (out / rel).write_bytes(data)
            rep.counts["offline: icons the store keeps" if own.is_file() else "offline: icons drawn"] += 1
            listed.append({"src": rel, "sizes": f"{size}x{size}", "type": "image/png", "purpose": purpose})
    icons_ = listed
    for i in c.get("icons") or []:
        src = Path(store) / "render" / one_line(i.get("file"))
        if not src.is_file():
            raise RenderError(f"{CONF_REL}: offline: icons: render/{one_line(i.get('file'))} isn't there")
        (out / "icons").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, out / "icons" / src.name)
        icons_.append({"src": f"icons/{src.name}", "sizes": one_line(i.get("sizes")) or "any",
                      "type": "image/png" if src.suffix == ".png" else "image/svg+xml",
                      "purpose": one_line(i.get("purpose")) or "any"})
    start = one_line(c.get("start")) or "index.html"
    manifest = {"name": one_line(c.get("name")), "short_name": one_line(c.get("short_name")),
                "description": one_line(c.get("description")), "start_url": f"./{start}", "scope": "./",
                "display": "standalone", "background_color": one_line(c.get("background")) or "#ffffff",
                "theme_color": one_line(c.get("theme")) or "#444444", "icons": icons_}
    _write(out / "manifest.webmanifest", json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
    _write(out / "assets/offline.js", (ASSETS / "offline.js").read_text(encoding="utf-8"))

    made = {"sw.js", "offline/packs.json"}
    packs = [dict(p, files={}, bytes=0) for p in c.get("packs") or [] if isinstance(p, dict)]
    rest = next((p for p in packs if not p.get("match")), None)
    for f in sorted(x for x in out.rglob("*") if x.is_file()):
        rel = f.relative_to(out).as_posix()
        if rel in made or _fits(rel, c.get("exclude")):
            continue
        pack = next((p for p in packs if p.get("match") and _fits(rel, p["match"])), rest)
        if pack is None:
            rep.counts["offline: files in no pack"] += 1
            continue
        data = f.read_bytes()
        pack["files"][rel] = hashlib.sha1(data).hexdigest()[:12]
        pack["bytes"] += len(data)
    listed = [{"id": one_line(p.get("id")), "label": one_line(p.get("label")),
               "description": one_line(p.get("description")), "always": bool(p.get("always")),
               "bytes": p["bytes"], "files": p["files"]} for p in packs]
    version = hashlib.sha1(json.dumps(listed, sort_keys=True).encode()).hexdigest()[:12]
    _write(out / "offline/packs.json", json.dumps({"version": version, "packs": listed}, ensure_ascii=False) + "\n")
    page = one_line((c.get("page") or {}).get("file"))
    keep = [f for f in (start, page, "assets/offline.js", "manifest.webmanifest", "offline/packs.json") if f]
    sw = (ASSETS / "sw.js").read_text(encoding="utf-8")
    for mark, value in (("__CACHE__", cache_name(c, view)), ("__VERSION__", version),
                        ("__SHELL__", json.dumps(keep)), ("__OFFLINE__", page)):
        sw = sw.replace(mark, value)
    _write(out / "sw.js", sw)
    rep.did.append(("offline", f"manifest, service worker and {len(listed)} pack(s), version {version}"))


# ── header and head links ──

def header(out: Path, conf: dict, rep: ShellReport, store: Path | None = None) -> None:
    h = conf.get("header") if isinstance(conf.get("header"), dict) else None
    off = conf.get("offline") if isinstance(conf.get("offline"), dict) else None
    pick = h.get("editions") if h and isinstance(h.get("editions"), dict) else {}
    eds = editions(store, out, pick) if pick and store is not None else []
    if h:
        for name in ("site_header.css", "site_header.js"):
            _write(out / "assets" / name, (ASSETS / name).read_text(encoding="utf-8"))
    n = 0
    for rel in reading_pages(out, conf):
        up = "../" * rel.count("/")
        text = (out / rel).read_text(encoding="utf-8")
        head = ""
        if h:
            head += (f'<link rel="stylesheet" href="{up}assets/site_header.css">'
                     f'<script src="{up}assets/site_header.js" defer></script>')
        if off:
            head += (f'<link rel="manifest" href="{up}manifest.webmanifest">'
                     f'<meta name="theme-color" content="{_text(off, "theme") or "#444444"}">'
                     f'<script src="{up}assets/offline.js" defer></script>')
            apple = (off.get("icon") or {}).get("apple") if isinstance(off.get("icon"), dict) else None
            if apple:
                head += f'<link rel="apple-touch-icon" href="{up}icons/icon-{int(apple)}.png">'
        new = _between(text, HEAD, head, "</head>", None)
        if h:
            sec = next((s for s in h.get("sections") or [] if _fits(rel, [s.get("match")])), {})
            links = ""
            for i in h.get("navigation") or []:
                small = ' class="lectkit-small"' if i.get("small_only") else ""
                here = ' aria-current="page"' if i.get("key") and i.get("key") == sec.get("navigation") else ""
                led = " data-lectkit-edition-link" if eds and i.get("key") == pick.get("navigation") else ""
                links += f'<li{small}><a href="{up}{_text(i, "href")}"{here}{led}>{_text(i, "text")}</a></li>'
            if eds:
                mine = next((e for e in eds if rel == e["contents"] or rel.startswith(e["folder"] + "/")), None)
                page = Path(rel).stem.removesuffix(mine["suffix"]) if mine and rel != mine["contents"] else ""
                options = "".join(
                    f'<option value="{escape(e["code"])}" data-contents="{up}{escape(e["contents"])}" '
                    f'data-folder="{escape(e["folder"])}" data-suffix="{escape(e["suffix"])}">{escape(e["label"])}</option>'
                    for e in eds)
                links += (f'<li class="lectkit-edition"><select aria-label="{_text(pick, "label")}" '
                          f'data-key="{_text(pick, "key")}" data-up="{up}" data-here="{escape(mine["code"]) if mine else ""}" '
                          f'data-page="{escape(page)}"><option value="">{_text(pick, "label")}</option>{options}</select></li>')
            home, crumb = h.get("home") or {}, sec.get("crumb")
            block = (f'<div class="lectkit-site" role="navigation" aria-label="{_text(home, "label")}"><div class="lectkit-row">'
                     f'<button type="button" class="lectkit-menu" aria-expanded="false" aria-label="{_text(h, "menu")}">'
                     f'&#9776;</button><a class="lectkit-home" href="{up}{_text(home, "href")}">{_text(home, "text")}</a>'
                     f'<ul class="lectkit-links">{links}</ul></div>'
                     + (f'<div class="lectkit-crumb"><a href="{up}{_text(crumb, "href")}">&lsaquo; {_text(crumb, "text")}</a></div>'
                        if crumb else "") + "</div>")
            new = _between(new, BODY, block, None, _BODY_TAG)
        if new != text:
            _write(out / rel, new)
        n += 1
    rep.did.append(("header", f"{n} page(s)"))


# ── whose the site is ──

def mark(out: Path, info: dict, view: dict, rep: ShellReport) -> None:
    """Start every whole page with the audience's mark, in place of one already there."""
    row = next((r for r in info.get("audiences") or []
                if isinstance(r, dict) and r.get("tier") == view["audience"]), {})
    note = f' <span style="font-weight:400">{_text(row, "note")}</span>' if row.get("note") else ""
    block = (f'<div class="lectkit-audience" role="note" data-audience="{escape(view["audience"])}" '
             f'style="{MARK_STYLE}">{_text(row, "label") or escape(one_line(view["name"]))}{note}</div>')
    n = 0
    for rel in pages(out):
        text = (out / rel).read_text(encoding="utf-8")
        if not _BODY_TAG.search(text):
            continue
        new = _between(text, MARK, block, None, _BODY_TAG)
        if new != text:
            _write(out / rel, new)
        n += 1
    rep.did.append(("audience", f"{n} page(s) marked for {view['audience']}"))


# ── minify ──

def _css(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*([{};:,>~])\s*", r"\1", text)
    return text.replace(";}", "}").strip()


def _js(text: str) -> str:
    return re.sub(r"^[ \t]*/\*.*?\*/[ \t]*\n?", "", text, flags=re.S | re.M)


def minify(out: Path, rep: ShellReport) -> None:
    saved = 0
    for f in sorted(x for x in out.rglob("*") if x.is_file() and x.suffix in (".html", ".css", ".js")):
        text = f.read_text(encoding="utf-8")
        if f.suffix == ".html":
            new = _STYLE.sub(lambda m: f"<style>{_css(m.group(1))}</style>", text)
            new = _SCRIPT.sub(lambda m: f"<script>{_js(m.group(1))}</script>", new)
        else:
            new = _css(text) if f.suffix == ".css" else _js(text)
        if len(new) < len(text):
            saved += len(text) - len(new)
            _write(f, new)
    rep.did.append(("minify", f"{saved} character(s) fewer"))


def apply(store: Path) -> ShellReport:
    """Run the shell steps the store's render/shell.yaml asks for, over its rendered site."""
    from lectkit import braille, read_aloud, sound     # each reads this module
    rep = ShellReport()
    conf = load_config(store)
    more = [m for m in (sound, read_aloud, braille) if m.load_config(store) is not None]
    view = audience.marked(store)
    if conf is None and not more and view is None and not (Path(store) / WALK_REL).is_file():
        return rep
    conf = conf or {}
    info, out = site.locate(store)
    lang = str(info.get("language") or "en")
    if not out.is_dir():
        raise RenderError("nothing is rendered yet")
    walk = walkthrough(store, out, lang, rep)
    if isinstance(conf.get("landing"), dict):
        landing(out, conf, lang, rep, walk, store)
    if isinstance(conf.get("offline"), dict):
        offline_page(out, conf, lang, rep, view)
    if isinstance(conf.get("header"), dict) or isinstance(conf.get("offline"), dict):
        header(out, conf, rep, store)
    for m in more:              # what a store's own files ask for: sound, read-aloud, braille
        m.apply(store, out, rep)
    if view is not None:
        mark(out, info, view, rep)
    if conf.get("minify"):
        minify(out, rep)
    if isinstance(conf.get("offline"), dict):
        offline_files(store, out, conf, rep, view)
    rep.counts = +rep.counts
    return rep
