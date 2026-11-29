"""Reading a rendered page aloud (features/read_aloud.feature).

A consumer that runs after the pages are written (knowledge/spec_build.md, "The site
shell"). It reads only renderings/ and the store's render/read_aloud.yaml, and gives each
reading page a mount element carrying that file's configuration and a link to the script
that reads the page (lectkit/assets/lk_read_aloud.js). The script holds no wording and no
selectors: all of it is this file's.

    wording        start, stop (the button's two labels), toolbar (the toolbar's name),
                   back, pause, resume, forward, end (its buttons), position and paused
                   (patterns with "{n}" and "{total}"); optional back_label,
                   forward_label (spoken names of those buttons) and notice (shown
                   beside the start button)
    voices         language tags of the system voice to use, most wanted first
    without_sound  say | skip: a lect word the site's sound can't play is spoken by the
                   system voice, or left out
    root           selectors: the first that matches holds what is read (else the body)
    place          selectors: the control follows the first that matches inside the root
                   (else it opens the root)
    skip           selectors of elements never read
    not_lect       selectors of elements whose text is never lect material, tagged or not
    sentences      end: the characters that end a sentence
    pauses         short, long (milliseconds), short_marks, long_marks (the characters
                   after a lect word that make each pause)
    say            [{match, say, flags}]: regular expressions, in order, and what the voice
                   says for each match. In `say`, "$1" is a matched group, "${spaced:1}"
                   its characters said one by one, "${round:1}" a number to the nearest
                   whole, "${lower:1}" lower case, "${sentence:1}" lower case after its
                   first character
    marks          within (selectors), names ({mark: words}): an element showing one mark
                   and nothing else is read as the mark's words
    tables         header_first: true reads each cell of a table after its column's header
    pages          skip: path patterns, from the top of the site, of pages with no control
    parts          each (selectors of the parts of a page that are read one at a time, such
                   as the entries of an assembled page) and place (selectors: a part's
                   control follows the first that matches inside it, else it opens the
                   part). A page with such parts has a control on each, labelled by the
                   wording's part_start, and none for the whole page
"""
from __future__ import annotations

import json
from html import escape
from pathlib import Path

from lectkit import shell, yamlio
from lectkit.site import RenderError

CONF_REL = "render/read_aloud.yaml"
MARKS = ("<!-- lectkit-read-aloud -->", "<!-- /lectkit-read-aloud -->")
ASSET_FILES = ("lk_read_aloud.js", "lk_read_aloud.css")
WORDING = ("start", "stop", "toolbar", "back", "pause", "resume", "forward", "end", "position", "paused")
SELECTOR_LISTS = ("root", "place", "skip", "not_lect")
SECTIONS = {"wording": dict, "voices": list, "without_sound": str, "root": list, "place": list,
            "skip": list, "not_lect": list, "sentences": dict, "pauses": dict, "say": list,
            "marks": dict, "tables": dict, "pages": dict, "parts": dict}
WITHOUT_SOUND = ("say", "skip")


def _bad(key: str, why: str) -> RenderError:
    return RenderError(f"{CONF_REL}: {key}: {why}")


def _texts(conf: dict, key: str, inner: str | None = None) -> None:
    """Hold a list, at `key` or at `key`/`inner`, to being text."""
    v = conf.get(key) if inner is None else (conf.get(key) or {}).get(inner)
    name = key if inner is None else f"{key}: {inner}"
    if v is not None and (not isinstance(v, list) or any(not isinstance(s, str) or not s for s in v)):
        raise _bad(name, "must be a list of text")


def load_config(store: Path) -> dict | None:
    """The store's read-aloud configuration, checked; None when the store has none."""
    p = Path(store) / CONF_REL
    if not p.is_file():
        return None
    try:
        conf = yamlio.load_file(p)
    except yamlio.YamlError:
        raise RenderError(f"{CONF_REL} is not valid YAML") from None
    if not isinstance(conf, dict):
        raise RenderError(f"{CONF_REL} must be a mapping")
    for key, value in conf.items():
        if key not in SECTIONS:
            raise RenderError(f"{CONF_REL}: names a section the kit doesn't have ({key})")
        if not isinstance(value, SECTIONS[key]):
            raise _bad(key, "is not the shape the kit reads")
    wording = conf.get("wording")
    if wording is None:
        raise _bad("wording", "is needed")
    for key in WORDING:
        if not isinstance(wording.get(key), str) or not wording[key].strip():
            raise _bad(f"wording: {key}", "is needed")
    if not conf.get("voices"):
        raise _bad("voices", "needs at least one language tag")
    for key in ("voices",) + SELECTOR_LISTS:
        _texts(conf, key)
    _texts(conf, "pages", "skip")
    _texts(conf, "marks", "within")
    if conf.get("parts") is not None:
        _texts(conf, "parts", "each")
        _texts(conf, "parts", "place")
        if not conf["parts"].get("each"):
            raise _bad("parts: each", "is needed")
        if not isinstance(wording.get("part_start"), str) or not wording["part_start"].strip():
            raise _bad("wording: part_start", "is needed where the file has parts")
    if conf.get("without_sound", "say") not in WITHOUT_SOUND:
        raise _bad("without_sound", "must be one of " + ", ".join(WITHOUT_SOUND))
    for n, rule in enumerate(conf.get("say") or [], 1):
        if not isinstance(rule, dict) or not isinstance(rule.get("match"), str) or not rule["match"] \
                or not isinstance(rule.get("say"), str):
            raise _bad(f"say: rule {n}", "needs match and say")
    for key in ("short", "long"):
        v = (conf.get("pauses") or {}).get(key)
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v < 0):
            raise _bad(f"pauses: {key}", "must be a whole number of milliseconds")
    names = (conf.get("marks") or {}).get("names")
    if names is not None and (not isinstance(names, dict)
                              or any(not isinstance(v, str) for v in names.values())):
        raise _bad("marks: names", "must map each mark to its words")
    return conf


def browser_conf(conf: dict) -> dict:
    """What the script needs: everything but which pages get the control."""
    return {k: v for k, v in conf.items() if k != "pages"}


def apply(store: Path, out: Path, rep: shell.ShellReport) -> None:
    """Give each reading page of the site in `out` the control's mount and the script."""
    conf = load_config(store)
    if conf is None:
        return
    for name in ASSET_FILES:
        shell._write(out / "assets" / name, (shell.ASSETS / name).read_text(encoding="utf-8"))
    data = escape(json.dumps(browser_conf(conf), ensure_ascii=False, separators=(",", ":")))
    n = 0
    for rel in shell.reading_pages(out, {"header": {"skip": (conf.get("pages") or {}).get("skip")}}):
        up = "../" * rel.count("/")
        text = (out / rel).read_text(encoding="utf-8")
        block = (f'<div class="lectkit-read-aloud" data-words="{up}assets/words.json" data-finder="{up}assets/lk_words.js" data-conf="{data}"></div>'
                 f'<script src="{up}assets/lk_read_aloud.js" defer></script>')
        new = shell._between(text, MARKS, block, "</body>", None)
        if new != text:
            shell._write(out / rel, new)
        n += MARKS[0] in new
    rep.did.append(("read aloud", f"{n} page(s)"))
    rep.counts["read aloud: pages with the control"] += n
