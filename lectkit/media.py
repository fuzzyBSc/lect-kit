"""Recorded and synthesised clips, and pictures: which may be published, and where they
go (features/media.feature; knowledge/spec_build.md, "Recorded media").

A consumer. The store's media/manifest.yaml (format media-manifest) is the only way an
audio file or a picture of the store's reaches a rendered site:

    voices   [{id, name, publish}]: a person whose voice was recorded. `publish: true` is
             that person's word that their voice may be heard on a published site
    clips    [{id, file, kind, tier, text, and
               kind: recorded     voice: a voice's id
               kind: synthesised  engine: what made the sound
               gloss, lect, withheld: true (this one clip is held back)}]
    pictures [{id, file, tier, credit, withheld: true}]: `credit` says who made the
             picture or where it came from.
             `file` is a path under media/ in the store.

A clip answers to two names: its id, and the name of its file (the last part of `file`),
which is how a flashcard program's field names a sound. No name may be two clips'.

A clip is published where the audience reads its tier, its file is held, it isn't
withheld and, for a recording, its voice is publishable. Published recordings are copied
to media/recorded/<id> and synthesised clips to media/synthesised/<id>, so the two never
share a folder; neither do their files in the store. The recordings page owns those two
folders: when it renders, a file there that is no allowed clip's is removed. A page of
cards or slides adds the allowed clips and owns neither folder.

A picture answers to its id and to its file's name in the same way. It is published where
the audience reads its tier, its file is held, it isn't withheld, and the file carries a
description in its own metadata (lectkit/image_text.py): the words a screen read in the
picture's place are the words a reader who can't see it is given. Published pictures are
copied to media/pictures/<id>. The cards page asks for them and owns that folder.

`check` holds a rendered site to the manifest. Messages name a file or an id, never a
clip's text or a picture's description.
"""
from __future__ import annotations

import hashlib
import json
import posixpath
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass
from html import escape
from pathlib import Path

from lectkit import audience_db, db, image_text, site, yamlio
from lectkit.site import Page, PageContext, RenderError, one_line
from lectkit.site_checks import Finding

MANIFEST_REL = "media/manifest.yaml"
SOURCE_DIR = "media"
OUT_DIR = "media"
KINDS = ("recorded", "synthesised")
AUDIO = audience_db.AUDIO_SUFFIXES   # one list: every clip here is a media file to a screen
IMAGES = audience_db.IMAGE_SUFFIXES
PICTURES = "pictures"
PICTURES_OUT = f"{OUT_DIR}/{PICTURES}"
LIST_REL = f"{OUT_DIR}/clips.json"
_ID = re.compile(r"^[A-Za-z_-][A-Za-z0-9_-]*$")
CSS = """
ul.clips{list-style:none;padding:0}ul.clips li{margin:.5rem 0;display:flex;flex-wrap:wrap;
gap:.3rem 1rem;align-items:center}
.clip-gloss{color:var(--mute)}audio{max-width:100%;height:2rem}
"""


@dataclass(frozen=True)
class Clip:
    id: str
    kind: str
    file: str            # under media/ in the store
    tier: str
    text: str
    voice: str = ""
    engine: str = ""
    gloss: str = ""
    lect: str = ""
    withheld: bool = False

    @property
    def name(self) -> str:
        """The clip's file name: its other name, and its file's name in a package."""
        return posixpath.basename(self.file)

    @property
    def out(self) -> str:
        """Where the clip sits on a site."""
        return f"{OUT_DIR}/{self.kind}/{self.id}{posixpath.splitext(self.file)[1].lower()}"


@dataclass(frozen=True)
class Picture:
    id: str
    file: str            # under media/ in the store
    tier: str
    credit: str = ""
    withheld: bool = False

    @property
    def name(self) -> str:
        return posixpath.basename(self.file)

    @property
    def out(self) -> str:
        return f"{PICTURES_OUT}/{self.id}{posixpath.splitext(self.file)[1].lower()}"


def _file(c: dict, endings: tuple[str, ...]) -> str:
    """A row's file as a path under media/, or "" where it isn't one with these endings."""
    file = str(c.get("file") or "").replace("\\", "/")
    ok = file and not file.startswith("/") and ":" not in file and ".." not in file.split("/") \
        and file.lower().endswith(endings)
    return file if ok else ""


def audience_tiers(con: sqlite3.Connection) -> set[str]:
    """The tiers the audience of this database reads, from its build record."""
    row = con.execute("SELECT value FROM build WHERE key = 'tiers'").fetchone()
    return set(str(row[0]).split())


def _bad(text: str) -> RenderError:
    return RenderError(f"{MANIFEST_REL}: {text}")


class Library:
    """The store's clips, and which of them this audience may hear."""

    def __init__(self, store: Path, tiers: set[str]):
        self.store, self.tiers = Path(store), set(tiers)
        self.voices: dict[str, dict] = {}
        self.clips: dict[str, Clip] = {}
        self.names: dict[str, str] = {}     # a clip's id or its file's name -> the clip's id
        self.pictures: dict[str, Picture] = {}
        self.picture_names: dict[str, str] = {}
        self._said: dict[str, str | None] = {}
        p = self.store / MANIFEST_REL
        if not p.is_file():
            return
        try:
            doc = yamlio.load_file(p)
        except yamlio.YamlError:
            raise _bad("not valid YAML") from None
        if not isinstance(doc, dict) or set(doc) - {"voices", "clips", PICTURES}:
            raise _bad("expected a mapping with voices, clips and pictures")
        for v in doc.get("voices") or []:
            if not isinstance(v, dict) or not _ID.match(str(v.get("id") or "")) or not v.get("name"):
                raise _bad("each voice needs an id and a name")
            if v["id"] in self.voices:
                raise _bad(f"the voice {v['id']} is listed twice")
            self.voices[v["id"]] = v
        folders: dict[str, str] = {}
        for c in doc.get("clips") or []:
            if not isinstance(c, dict) or not _ID.match(str(c.get("id") or "")):
                raise _bad("each clip needs an id of letters, digits, hyphens and underscores")
            self._add(c, folders)
        for p in doc.get(PICTURES) or []:
            if not isinstance(p, dict) or not _ID.match(str(p.get("id") or "")):
                raise _bad("each picture needs an id of letters, digits, hyphens and underscores")
            self._add_picture(p, folders)

    def _add_picture(self, p: dict, folders: dict[str, str]) -> None:
        pid = p["id"]

        def bad(text: str) -> RenderError:
            return _bad(f"picture {pid}: {text}")
        if pid in self.pictures:
            raise bad("its id is used twice")
        file = _file(p, IMAGES)
        if not file:
            raise bad("its file must be a picture file under media/")
        if not isinstance(p.get("tier"), str) or not p["tier"].strip():
            raise bad("it needs tier")
        if folders.setdefault(posixpath.dirname(file), PICTURES) != PICTURES:
            raise bad("pictures and clips can't share a folder")
        for name in (pid, posixpath.basename(file)):
            if self.picture_names.setdefault(name, pid) != pid:
                raise bad(f"the name {name} is picture {self.picture_names[name]}'s as well: a picture "
                          f"is named by its id and by its file's name, and no name is two pictures'")
        self.pictures[pid] = Picture(id=pid, file=file, tier=p["tier"].strip(),
                                     credit=one_line(p.get("credit")), withheld=p.get("withheld") is True)

    def _add(self, c: dict, folders: dict[str, str]) -> None:
        cid = c["id"]

        def bad(text: str) -> RenderError:
            return _bad(f"clip {cid}: {text}")
        if cid in self.clips:
            raise bad("its id is used twice")
        if c.get("kind") not in KINDS:
            raise bad(f"its kind is one of {', '.join(KINDS)}")
        file = _file(c, AUDIO)
        if not file:
            raise bad("its file must be an audio file under media/")
        for key in ("tier", "text"):
            if not isinstance(c.get(key), str) or not c[key].strip():
                raise bad(f"it needs {key}")
        if c["kind"] == "recorded" and c.get("voice") not in self.voices:
            raise bad("a recording names one of the manifest's voices")
        if c["kind"] == "synthesised" and (c.get("voice") or not c.get("engine")):
            raise bad("a synthesised clip names what made it, and no voice")
        if folders.setdefault(posixpath.dirname(file), c["kind"]) != c["kind"]:
            raise bad("recorded and synthesised files can't share a folder")
        for name in (cid, posixpath.basename(file)):
            if self.names.setdefault(name, cid) != cid:
                raise bad(f"the name {name} is clip {self.names[name]}'s as well: a clip is named "
                          f"by its id and by its file's name, and no name is two clips'")
        self.clips[cid] = Clip(
            id=cid, kind=c["kind"], file=file, tier=c["tier"].strip(), text=one_line(c["text"]),
            voice=str(c.get("voice") or ""), engine=one_line(c.get("engine")),
            gloss=one_line(c.get("gloss")), lect=one_line(c.get("lect")),
            withheld=c.get("withheld") is True)

    @classmethod
    def open(cls, store: Path, con: sqlite3.Connection) -> "Library":
        return cls(store, audience_tiers(con))

    def source(self, clip: Clip | Picture) -> Path:
        return self.store / SOURCE_DIR / clip.file

    def held_back(self, clip: Clip) -> str | None:
        """Why this audience doesn't hear the clip, or None where it does."""
        if clip.tier not in self.tiers:
            return "of a tier this audience doesn't read"
        if clip.withheld:
            return "withheld"
        if clip.kind == "recorded" and self.voices[clip.voice].get("publish") is not True:
            return "of a voice not marked as publishable"
        if not self.source(clip).is_file():
            return "whose file isn't held"
        return None

    def allowed(self) -> dict[str, Clip]:
        """{site path: clip} of the clips this audience may hear."""
        return {c.out: c for c in self.clips.values() if self.held_back(c) is None}

    def find(self, name: object) -> Clip | None:
        """The clip of this id or of this file name, published or not."""
        return self.clips.get(self.names.get(str(name), ""))

    def url(self, name: object) -> str | None:
        """The site path of the clip of this id or file name, where this audience may hear
        it, else None."""
        clip = self.find(name)
        return clip.out if clip is not None and self.held_back(clip) is None else None

    def described(self, picture: Picture) -> str | None:
        """What the picture's own file says it shows, or None."""
        if picture.id not in self._said:
            f = self.source(picture)
            self._said[picture.id] = image_text.description(f.read_bytes()) if f.is_file() else None
        return self._said[picture.id]

    def picture_held_back(self, picture: Picture) -> str | None:
        """Why this audience doesn't see the picture, or None where it does."""
        if picture.tier not in self.tiers:
            return "of a tier this audience doesn't read"
        if picture.withheld:
            return "withheld"
        if not self.source(picture).is_file():
            return "whose file isn't held"
        if not self.described(picture):
            return "whose file carries no description"
        return None

    def allowed_pictures(self) -> dict[str, Picture]:
        """{site path: picture} of the pictures this audience may see."""
        return {p.out: p for p in self.pictures.values() if self.picture_held_back(p) is None}

    def find_picture(self, name: object) -> Picture | None:
        """The picture of this id or of this file name, where this audience may see it."""
        p = self.pictures.get(self.picture_names.get(str(name), ""))
        return p if p is not None and self.picture_held_back(p) is None else None

    def picture_counts(self) -> Counter:
        """How many pictures are published, and how many are held back for each reason."""
        counts: Counter = Counter()
        for p in self.pictures.values():
            why = self.picture_held_back(p)
            counts["pictures published" if why is None else f"pictures held back: {why}"] += 1
        return counts

    def publish_pictures(self, ctx: PageContext) -> None:
        """Hand the page's render every picture this audience may see, as files of the site."""
        for rel, p in self.allowed_pictures().items():
            ctx.add_binary(rel, self.source(p).read_bytes())

    def voice_name(self, clip: Clip) -> str:
        return one_line(self.voices[clip.voice]["name"]) if clip.voice else ""

    def counts(self) -> Counter:
        """How many clips are published, and how many are held back for each reason."""
        counts: Counter = Counter()
        for c in self.clips.values():
            why = self.held_back(c)
            counts["clips published" if why is None else f"clips held back: {why}"] += 1
        return counts

    def publish(self, ctx: PageContext) -> None:
        """Hand the page's render every clip this audience may hear, as files of the site."""
        for rel, clip in self.allowed().items():
            ctx.add_binary(rel, self.source(clip).read_bytes())


def picture(lib: Library, p: Picture, src: str) -> str:
    """The picture as an element, with its description for a reader who can't see it."""
    credit = f' title="{escape(p.credit)}"' if p.credit else ""
    return f'<img src="{escape(src)}" alt="{escape(lib.described(p) or "")}"{credit}>'


def player(src: str) -> str:
    return f'<audio controls preload="none" src="{escape(src)}"></audio>'


def _item(clip: Clip) -> str:
    lang = f' lang="{escape(clip.lect)}"' if clip.lect else ""
    gloss = f' <span class="clip-gloss">{escape(clip.gloss)}</span>' if clip.gloss else ""
    return (f'<li id="clip-{escape(clip.id)}"><span class="w"{lang}>{escape(clip.text)}</span>{gloss} '
            f"{player(clip.out)}</li>")


def render(ctx: PageContext) -> str | None:
    """The recordings page: every published clip, by voice, then the synthesised ones."""
    for kind in KINDS:          # this page's folders: a clip no longer allowed leaves the site
        ctx.own_folder(f"{OUT_DIR}/{kind}")
    lib = Library.open(ctx.store, ctx.con)
    if not lib.clips:
        ctx.counts["stores with no clip in a media manifest"] += 1
        return None
    ctx.counts.update(lib.counts())
    lib.publish(ctx)
    shown = sorted(lib.allowed().values(), key=lambda c: c.id)
    if not shown:
        return None
    sections = []
    for vid, voice in lib.voices.items():
        mine = [c for c in shown if c.voice == vid]
        if mine:
            sections.append(f'<section class="voice" id="voice-{escape(vid)}">'
                            f'<h2>{escape(one_line(voice["name"]))}</h2>\n<ul class="clips">'
                            + "".join(_item(c) for c in mine) + "</ul></section>")
    made = [c for c in shown if c.kind == "synthesised"]
    if made:
        sections.append(f'<section class="made" id="synthesised"><h2>{ctx.text("synthesised_heading")}</h2>\n'
                        f'<p class="note">{ctx.text("synthesised_note")}</p>\n<ul class="clips">'
                        + "".join(_item(c) for c in made) + "</ul></section>")
    ctx.add_file(LIST_REL, json.dumps({"clips": [
        {"id": c.id, "file": c.out, "kind": c.kind, "text": c.text,
         **({"voice": lib.voice_name(c)} if c.voice else {"engine": c.engine})} for c in shown]},
        ensure_ascii=False) + "\n")
    return ctx.shell("\n".join(sections), CSS)


PAGE = Page("recordings", render)


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check(store: Path) -> list[Finding]:
    """What is wrong with the audio and the pictures folder on the rendered site. Reads
    the site, the manifest, the files it names and the database's build record."""
    _, out = site.locate(store)
    if not out.is_dir():
        raise RenderError("nothing is rendered yet")
    try:
        con = db.connect_ro(store)
    except db.DbError as e:
        raise RenderError(str(e)) from None
    try:
        lib = Library.open(store, con)
    finally:
        con.close()
    allowed = lib.allowed()
    known: dict[str, list[Clip]] = {}       # a file's content -> the clips it is
    for c in lib.clips.values():
        if lib.source(c).is_file():
            known.setdefault(_digest(lib.source(c).read_bytes()), []).append(c)
    found: list[Finding] = []
    for f in sorted(out.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in AUDIO:
            continue
        rel = f.relative_to(out).as_posix()
        clip, same = allowed.get(rel), known.get(_digest(f.read_bytes()), [])
        folder = rel.split("/")[1] if rel.startswith(f"{OUT_DIR}/") and rel.count("/") > 1 else ""
        if clip is not None and clip in same:
            continue
        if same and folder in KINDS and all(s.kind != folder for s in same):
            found.append(Finding("ERROR", rel, f"is a {same[0].kind} clip in the folder of {folder} clips"))
        elif same and all(lib.held_back(s) is not None for s in same):
            found.append(Finding("ERROR", rel, "is a clip the media manifest holds back from this site"))
        elif clip is None:
            found.append(Finding("ERROR", rel, "is an audio file no row of the media manifest allows "
                                               "on this site"))
        else:
            found.append(Finding("ERROR", rel, "isn't the file its clip of the media manifest names"))
    seen = lib.allowed_pictures()
    for f in sorted(x for x in (out / PICTURES_OUT).rglob("*") if x.is_file()):
        rel = f.relative_to(out).as_posix()
        if rel not in seen:
            found.append(Finding("ERROR", rel, "is a picture no row of the media manifest allows on this site"))
        elif f.read_bytes() != lib.source(seen[rel]).read_bytes():
            found.append(Finding("ERROR", rel, "isn't the file its picture of the media manifest names"))
    return found
