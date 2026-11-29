"""The flashcard browser and its decks (features/cards.feature; knowledge/spec_build.md,
"Flashcards").

A consumer. The cards are the store's own plain text, under cards/:

    cards/types.yaml     (format card-types)
        types   [{name, number, fields: [name], templates: [{name, front, back}], css}]
                A template is text with {{Field}}, {{FrontSide}} (on a back), {{#Field}}
                ...{{/Field}} (kept where the field has content), {{^Field}}...{{/Field}}
                (kept where it has none) and {{filter:Field}} (`text:` gives the value
                without markup; any other filter gives the value). `number` is the type's
                number in a package, where the store keeps one from a flashcard program.
    cards/notes/*.yaml   (format card-notes)
        type, tier, modified   what a note of the file has where it doesn't say
        notes   [{id, type, tier, decks: [deck id], tags: [tag], modified: yyyy-mm-dd,
                  fields: {name: value}}]. A value is a fragment of HTML. [sound:CLIP]
                names a clip of the media manifest (lectkit/media.py) by its id or by
                its file's name, as a flashcard program writes it.
    cards/decks.yaml     (format card-decks)
        decks   [{id, name, description, publish: true, package: true, number,
                  chapters: [chapter id], unpublished_audio: drop | silent}]

A note is rendered where the audience reads its tier. A note that names a clip this
audience may not hear is left out of a deck (`drop`, the default), or keeps its cards
without the sound (`silent`). An image element is kept where its `src` names a picture of
the media manifest this audience may see, by the picture's id or its file's name, and is
then written with the picture's site file and its description; any other image element is
left out and counted. The page's wording gives every word: count ("{cards}"), show_answer, again, good,
previous, next, finished, restart, and package where a deck has one.

Written: the cards page (the list of decks), decks/<id>.html, decks/chapters.json,
assets/lk_cards.js, and apkg/<id>.apkg (lectkit/deck_package.py).
"""
from __future__ import annotations

import calendar
import json
import re
from dataclasses import dataclass, field
from html import escape, unescape
from pathlib import Path

from lectkit import deck_package, media, yamlio
from lectkit.site import Page, PageContext, RenderError, document, one_line

TYPES_REL = "cards/types.yaml"
NOTES_DIR = "cards/notes"
DECKS_REL = "cards/decks.yaml"
DECKS_OUT = "decks"
PACKAGES_OUT = "apkg"
CHAPTERS_REL = f"{DECKS_OUT}/chapters.json"
SCRIPT = "lk_cards.js"
ASSETS = Path(__file__).resolve().parent.parent / "assets"
CONTROLS = ("show_answer", "again", "good", "previous", "next", "finished", "restart")
_ID = re.compile(r"^[A-Za-z_-][A-Za-z0-9_-]*$")
_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_SOUND = re.compile(r"\[sound:([^\]]+)\]")
_IMG = re.compile(r"<img\b[^>]*>", re.I)
_SRC = re.compile(r"""\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.I)
_TAG = re.compile(r"<[^>]+>")
_SECTION = re.compile(r"\{\{([#^])\s*([^{}]+?)\s*\}\}((?:(?!\{\{[#^]).)*?)\{\{/\s*\2\s*\}\}", re.S)
_NAME = re.compile(r"\{\{\s*([^{}#^/][^{}]*?)\s*\}\}")
CSS = """
.deck-list li{margin:.6rem 0}.deck-count,.deck-desc{color:var(--mute);font-size:.9rem}
.card-pair{border:1px solid var(--line);border-radius:6px;margin:1rem 0;padding:.6rem 1rem}
.card-pair .back{border-top:1px dashed var(--line);margin-top:.6rem;padding-top:.6rem}
.card-pair[hidden],.card-pair .back[hidden]{display:none}
.lectkit-cards-bar{display:flex;flex-wrap:wrap;gap:.5rem;margin:1rem 0;align-items:center}
.lectkit-cards-bar button{font:inherit;padding:.4rem .9rem}
.lectkit-cards-at{color:var(--mute);font-size:.85rem}
audio{max-width:100%;height:2rem}
"""


@dataclass
class Note:
    id: str
    file: str
    type: str
    tier: str
    decks: list[str]
    tags: list[str]
    fields: dict[str, str]
    modified: int = 0


@dataclass
class Source:
    types: dict[str, dict] = field(default_factory=dict)
    decks: dict[str, dict] = field(default_factory=dict)
    notes: list[Note] = field(default_factory=list)


def _doc(store: Path, rel: str) -> dict:
    try:
        doc = yamlio.load_file(Path(store) / rel)
    except yamlio.YamlError:
        raise RenderError(f"{rel}: not valid YAML") from None
    if not isinstance(doc, dict):
        raise RenderError(f"{rel}: expected a mapping")
    return doc


def _rows(doc: dict, rel: str, key: str) -> list[dict]:
    rows = doc.get(key)
    if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
        raise RenderError(f"{rel}: {key} must be a list of mappings")
    return rows


def _seconds(rel: str, what: str, value: object) -> int:
    if value is None:
        return 0
    m = _DATE.match(str(value))
    if not m:
        raise RenderError(f"{rel}: {what}: modified must be a date written yyyy-mm-dd")
    return calendar.timegm((int(m.group(1)), int(m.group(2)), int(m.group(3)), 0, 0, 0))


def _strings(value: object) -> list[str]:
    return [str(x) for x in value] if isinstance(value, list) else []


def load(store: Path) -> Source | None:
    """The store's cards, checked, or None where it has no decks file."""
    store = Path(store)
    if not (store / DECKS_REL).is_file():
        return None
    src = Source()
    for d in _rows(_doc(store, DECKS_REL), DECKS_REL, "decks"):
        if not _ID.match(str(d.get("id") or "")) or not d.get("name"):
            raise RenderError(f"{DECKS_REL}: each deck needs an id and a name")
        if d["id"] in src.decks:
            raise RenderError(f"{DECKS_REL}: the deck {d['id']} is listed twice")
        if d.get("unpublished_audio", "drop") not in ("drop", "silent"):
            raise RenderError(f"{DECKS_REL}: deck {d['id']}: unpublished_audio is drop or silent")
        src.decks[d["id"]] = d
    if (store / TYPES_REL).is_file():
        for t in _rows(_doc(store, TYPES_REL), TYPES_REL, "types"):
            name = t.get("name")
            if not isinstance(name, str) or not name or name in src.types:
                raise RenderError(f"{TYPES_REL}: each type needs a name of its own")
            tmpls = t.get("templates")
            if not _strings(t.get("fields")) or not isinstance(tmpls, list) or not tmpls or any(
                    not isinstance(x, dict) or not all(isinstance(x.get(k), str) for k in ("name", "front", "back"))
                    for x in tmpls):
                raise RenderError(f"{TYPES_REL}: type {name}: it needs fields, and templates each "
                                  f"with a name, a front and a back")
            src.types[name] = {**t, "fields": _strings(t["fields"])}
    seen: set[str] = set()
    for f in sorted((store / NOTES_DIR).glob("*.yaml")) if (store / NOTES_DIR).is_dir() else []:
        rel = f"{NOTES_DIR}/{f.name}"
        doc = _doc(store, rel)
        for n in _rows(doc, rel, "notes"):
            nid = str(n.get("id") or "")
            if not nid or nid in seen:
                raise RenderError(f"{rel}: each note needs an id of its own")
            seen.add(nid)
            what = f"note {nid}"
            type_, tier = n.get("type") or doc.get("type"), n.get("tier") or doc.get("tier")
            if type_ not in src.types:
                raise RenderError(f"{rel}: {what}: {TYPES_REL} has no such type")
            if not isinstance(tier, str) or not tier.strip():
                raise RenderError(f"{rel}: {what}: it has no tier")
            decks = _strings(n.get("decks"))
            if any(d not in src.decks for d in decks):
                raise RenderError(f"{rel}: {what}: {DECKS_REL} has no such deck")
            fields = n.get("fields")
            if not isinstance(fields, dict) or any(k not in src.types[type_]["fields"] for k in fields):
                raise RenderError(f"{rel}: {what}: its fields must be fields of its type")
            src.notes.append(Note(
                id=nid, file=rel, type=type_, tier=tier.strip(), decks=decks, tags=_strings(n.get("tags")),
                fields={str(k): str(v if v is not None else "") for k, v in fields.items()},
                modified=_seconds(rel, what, n.get("modified", doc.get("modified")))))
    return src


def fill(template: str, fields: dict[str, str], front: str = "") -> str:
    """A template with the note's fields in it."""
    text = template
    while True:
        text, n = _SECTION.subn(
            lambda m: m.group(3) if (m.group(1) == "#") == bool(fields.get(m.group(2), "").strip()) else "",
            text)
        if not n:
            break

    def value(m: re.Match) -> str:
        *filters, name = [x.strip() for x in m.group(1).split(":")]
        if name == "FrontSide":
            return front
        v = fields.get(name, "")
        return _TAG.sub("", v) if "text" in filters else v
    return _NAME.sub(value, text)


def _visible(html: str) -> bool:
    return bool(_TAG.sub("", _SOUND.sub("x", _IMG.sub("x", html))).strip())


def _named(tag: str) -> str:
    """The name an image element gives as its source."""
    m = _SRC.search(tag)
    return unescape(next((g for g in m.groups() if g is not None), "")) if m else ""


def _pictures(html: str, lib: media.Library, show) -> tuple[str, int]:
    """`html` with each image element of a picture this audience may see written by
    `show`, and every other image element left out; and how many were left out."""
    left = 0

    def one(m: re.Match) -> str:
        nonlocal left
        p = lib.find_picture(_named(m.group(0)))
        left += p is None
        return show(p) if p is not None else ""
    return _IMG.sub(one, html), left


@dataclass
class Card:
    note: Note
    ord: int
    front: str
    back: str


@dataclass
class Deck:
    row: dict
    cards: list[Card] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)          # the notes with a card, in order
    values: dict[str, dict[str, str]] = field(default_factory=dict)   # note id -> its fields as shown


def assemble(src: Source, lib: media.Library, tiers: set[str], counts) -> list[Deck]:
    """The published decks with their cards, in the decks file's order."""
    out = []
    for did, row in src.decks.items():
        if row.get("publish") is not True:
            counts["decks not marked for publishing"] += 1
            continue
        deck = Deck(row)
        for note in src.notes:
            if did not in note.decks:
                continue
            if note.tier not in tiers:
                counts["notes of a tier this audience doesn't read, not rendered"] += 1
                continue
            fields, quiet = {}, False
            for name, value in note.fields.items():
                value, images = _pictures(value, lib, lambda p: f'<img src="{escape(p.id)}">')
                counts["images left out of cards"] += images
                quiet = quiet or any(lib.url(c) is None for c in _SOUND.findall(value))
                fields[name] = _SOUND.sub(lambda m: m.group(0) if lib.url(m.group(1)) else "", value)
            if quiet and row.get("unpublished_audio", "drop") == "drop":
                counts["notes whose sound isn't published, left out"] += 1
                continue
            counts["notes shown without a sound that isn't published"] += 1 if quiet else 0
            made = 0
            for n, t in enumerate(src.types[note.type]["templates"]):
                front = _pictures(fill(t["front"], fields), lib, lambda p: f'<img src="{escape(p.id)}">')[0]
                if _visible(front):
                    back = _pictures(fill(t["back"], fields, front), lib, lambda p: f'<img src="{escape(p.id)}">')[0]
                    deck.cards.append(Card(note, n, front, back))
                    made += 1
            if made:
                deck.notes.append(note)
                deck.values[note.id] = fields
        out.append(deck)
    return out


def _sounds(html: str, lib: media.Library, up: str) -> str:
    html = _pictures(html, lib, lambda p: media.picture(lib, p, f"{up}/{p.out}"))[0]
    return _SOUND.sub(lambda m: media.player(f"{up}/{lib.url(m.group(1))}"), html)


def _deck_page(ctx: PageContext, src: Source, deck: Deck, lib: media.Library, here: str) -> str:
    row = deck.row
    types = list(dict.fromkeys(c.note.type for c in deck.cards))
    css = "".join(f'@scope ([data-type="{escape(t)}"]) {{{src.types[t].get("css") or ""}}}\n'
                  for t in types)
    cards = "\n".join(
        f'<article class="card-pair" id="card-{n}" data-note="{escape(c.note.id)}" '
        f'data-type="{escape(c.note.type)}">\n<div class="card front">{_sounds(c.front, lib, "..")}</div>\n'
        f'<div class="card back">{_sounds(c.back, lib, "..")}</div>\n</article>'
        for n, c in enumerate(deck.cards, 1))
    words = " ".join(f'data-{k.replace("_", "-")}="{ctx.text(k)}"' for k in CONTROLS)
    name = escape(one_line(row["name"]))
    return document(
        ctx.lang, name,
        f'<nav class="links"><a href="../{escape(here)}">{ctx.text("title")}</a></nav>\n'
        f'<h1>{name}</h1>\n<div class="lectkit-cards" data-deck="{escape(row["id"])}" {words}>\n{cards}\n</div>\n'
        f'<script src="../assets/{SCRIPT}" defer></script>', CSS + css)


def package(src: Source, deck: Deck, lib: media.Library) -> bytes:
    """The deck as a package: the notes with a card on its page, as the page shows them."""
    row = deck.row
    files: dict[str, bytes] = {}

    def named(m: re.Match) -> str:
        clip = lib.find(m.group(1))     # in the package a clip keeps its file's own name
        files[clip.name] = lib.source(clip).read_bytes()
        return f"[sound:{clip.name}]"

    def shown(p: media.Picture) -> str:     # and a picture keeps its file's own name
        files[p.name] = lib.source(p).read_bytes()
        return f'<img src="{escape(p.name)}">'

    def packed(value: str) -> str:
        return _SOUND.sub(named, _pictures(value, lib, shown)[0])
    types = [src.types[t] for t in dict.fromkeys(n.type for n in deck.notes)]
    return deck_package.build(
        {"id": int(row.get("number") or deck_package.stable_id("deck " + row["id"])),
         "name": one_line(row["name"])},
        [{"id": int(t.get("number") or deck_package.stable_id("type " + t["name"])), "name": t["name"],
          "fields": t["fields"], "templates": t["templates"], "css": t.get("css") or ""} for t in types],
        [{"guid": n.id, "type": n.type, "tags": n.tags, "modified": n.modified,
          "fields": [packed(deck.values[n.id].get(f, "")) for f in src.types[n.type]["fields"]],
          "cards": [c.ord for c in deck.cards if c.note is n]} for n in deck.notes],
        files)


def render(ctx: PageContext) -> str | None:
    for folder in (DECKS_OUT, PACKAGES_OUT, media.PICTURES_OUT):    # what is withdrawn leaves the site
        ctx.own_folder(folder)
    src = load(ctx.store)
    if src is None:
        ctx.counts["stores with no decks of cards"] += 1
        return None
    lib = media.Library.open(ctx.store, ctx.con)
    here = ctx.files[ctx.page]
    decks = assemble(src, lib, media.audience_tiers(ctx.con), ctx.counts)
    items, chapters, packages = [], {}, {}
    for deck in decks:
        row, did = deck.row, deck.row["id"]
        if not deck.cards:
            ctx.counts["published decks with no card, not written"] += 1
            continue
        file = f"{DECKS_OUT}/{did}.html"
        ctx.add_file(file, _deck_page(ctx, src, deck, lib, here))
        ctx.counts["cards"] += len(deck.cards)
        count = ctx.text("count").replace("{cards}", str(len(deck.cards)))
        desc = f' <span class="deck-desc">{escape(one_line(row["description"]))}</span>' \
            if row.get("description") else ""
        link = ""
        if row.get("package") is True:
            packages[f"{PACKAGES_OUT}/{did}.apkg"] = package(src, deck, lib)
            link = f' <a class="deck-package" href="{PACKAGES_OUT}/{escape(did)}.apkg" download>{ctx.text("package")}</a>'
        items.append(f'<li><a href="{escape(file)}">{escape(one_line(row["name"]))}</a> '
                     f'<span class="deck-count">{count}</span>{desc}{link}</li>')
        for ch in _strings(row.get("chapters")):
            chapters.setdefault(ch, []).append({"deck": did, "name": one_line(row["name"]),
                                                "file": file, "cards": len(deck.cards)})
    if not items:
        return None
    for rel, data in packages.items():
        ctx.add_binary(rel, data)
    ctx.counts["packages written"] += len(packages)
    lib.publish(ctx)
    lib.publish_pictures(ctx)
    ctx.counts.update(lib.picture_counts())
    ctx.add_file(CHAPTERS_REL, json.dumps(chapters, ensure_ascii=False, sort_keys=True) + "\n")
    ctx.add_file(f"assets/{SCRIPT}", (ASSETS / SCRIPT).read_text(encoding="utf-8"))
    ctx.counts += {}
    return ctx.shell(f'<ul class="deck-list">\n' + "\n".join(items) + "\n</ul>", CSS)


PAGE = Page("cards", render)
