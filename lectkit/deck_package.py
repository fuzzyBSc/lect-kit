"""Writing a deck of flashcards as a package a flashcard program imports
(features/cards.feature; knowledge/spec_build.md, "Flashcards").

The package is a zip: `collection.anki2`, a SQLite file in the long-standing schema that
flashcard programs of the Anki family import by merging; `media`, a JSON map of numbered
entries to file names; and the numbered media files. It is an export made from the
store's plain-text cards on every render, never a source and never the pipeline's
database: this module opens only a scratch file it has just created, and nothing in a
store. It is the one place outside lectkit/db.py and lectkit/audience_db.py that calls
sqlite3.connect.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
import tempfile
import zipfile
from pathlib import Path

SCHEMA = """
CREATE TABLE col (id integer primary key, crt integer not null, mod integer not null,
  scm integer not null, ver integer not null, dty integer not null, usn integer not null,
  ls integer not null, conf text not null, models text not null, decks text not null,
  dconf text not null, tags text not null);
CREATE TABLE notes (id integer primary key, guid text not null, mid integer not null,
  mod integer not null, usn integer not null, tags text not null, flds text not null,
  sfld integer not null, csum integer not null, flags integer not null, data text not null);
CREATE TABLE cards (id integer primary key, nid integer not null, did integer not null,
  ord integer not null, mod integer not null, usn integer not null, type integer not null,
  queue integer not null, due integer not null, ivl integer not null, factor integer not null,
  reps integer not null, lapses integer not null, left integer not null, odue integer not null,
  odid integer not null, flags integer not null, data text not null);
CREATE TABLE revlog (id integer primary key, cid integer not null, usn integer not null,
  ease integer not null, ivl integer not null, lastIvl integer not null, factor integer not null,
  time integer not null, type integer not null);
CREATE TABLE graves (usn integer not null, oid integer not null, type integer not null);
CREATE INDEX ix_notes_usn on notes (usn);
CREATE INDEX ix_cards_usn on cards (usn);
CREATE INDEX ix_revlog_usn on revlog (usn);
CREATE INDEX ix_cards_nid on cards (nid);
CREATE INDEX ix_cards_sched on cards (did, queue, due);
CREATE INDEX ix_revlog_cid on revlog (cid);
CREATE INDEX ix_notes_csum on notes (csum);
"""
_TAG = re.compile(r"<[^>]+>")
_DECK_CONF = {"id": 1, "name": "Default", "mod": 0, "usn": 0, "maxTaken": 60, "autoplay": True,
              "timer": 0, "replayq": True, "dyn": False,
              "new": {"bury": True, "delays": [1, 10], "initialFactor": 2500, "ints": [1, 4, 7],
                      "order": 1, "perDay": 20, "separate": True},
              "lapse": {"delays": [10], "leechAction": 0, "leechFails": 8, "minInt": 1, "mult": 0},
              "rev": {"bury": True, "ease4": 1.3, "fuzz": 0.05, "ivlFct": 1, "maxIvl": 36500,
                      "minSpace": 1, "perDay": 100}}
_CONF = {"nextPos": 1, "estTimes": True, "activeDecks": [1], "sortType": "noteFld", "timeLim": 0,
         "sortBackwards": False, "addToCur": True, "curDeck": 1, "newBury": True, "newSpread": 0,
         "dueCounts": True, "collapseTime": 1200}


def stable_id(text: str) -> int:
    """A thirteen-digit number that depends only on `text`, for a record the store gives no
    number of its own."""
    return 10 ** 12 + int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:12], 16) % (9 * 10 ** 12)


def _deck(did: int, name: str, mod: int) -> dict:
    return {"id": did, "name": name, "mod": mod, "usn": -1, "desc": "", "dyn": 0, "conf": 1,
            "collapsed": False, "extendNew": 10, "extendRev": 50, "newToday": [0, 0],
            "revToday": [0, 0], "lrnToday": [0, 0], "timeToday": [0, 0]}


def _model(t: dict, did: int, mod: int) -> dict:
    return {"id": t["id"], "name": t["name"], "type": 0, "mod": mod, "usn": -1, "sortf": 0,
            "did": did, "css": t.get("css") or "", "latexPre": "", "latexPost": "", "tags": [],
            "vers": [],
            "flds": [{"name": f, "ord": i, "sticky": False, "rtl": False, "font": "Arial", "size": 20,
                      "media": []} for i, f in enumerate(t["fields"])],
            "tmpls": [{"name": x["name"], "ord": i, "qfmt": x["front"], "afmt": x["back"], "did": None,
                       "bqfmt": "", "bafmt": ""} for i, x in enumerate(t["templates"])],
            "req": [[i, "any", list(range(len(t["fields"])))] for i in range(len(t["templates"]))]}


def build(deck: dict, types: list[dict], notes: list[dict], media: dict[str, bytes]) -> bytes:
    """The package's bytes.

    deck   {id: number, name}
    types  [{id: number, name, fields: [name], templates: [{name, front, back}], css}]
    notes  [{guid, type: a type's name, fields: [value, in the type's order], tags: [tag],
             modified: seconds, cards: [template number]}]
    media  {file name: its bytes}
    The same input gives the same bytes."""
    mod = max([n["modified"] for n in notes] or [0])
    by_name = {t["name"]: t for t in types}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "collection.anki2"
        con = sqlite3.connect(path)
        try:
            con.executescript(SCHEMA)
            con.execute(
                "INSERT INTO col VALUES (1, 0, ?, ?, 11, 0, 0, 0, ?, ?, ?, ?, '{}')",
                (mod * 1000, mod * 1000, json.dumps({**_CONF, "curModel": str(types[0]["id"])}),
                 json.dumps({str(t["id"]): _model(t, deck["id"], mod) for t in types}),
                 json.dumps({"1": _deck(1, "Default", 0), str(deck["id"]): _deck(deck["id"], deck["name"], mod)}),
                 json.dumps({"1": _DECK_CONF})))
            due = 0
            for n in notes:
                nid = stable_id("note " + n["guid"])
                first = _TAG.sub("", n["fields"][0]).strip()
                con.execute(
                    "INSERT INTO notes VALUES (?, ?, ?, ?, -1, ?, ?, ?, ?, 0, '')",
                    (nid, n["guid"], by_name[n["type"]]["id"], n["modified"],
                     f" {' '.join(n['tags'])} " if n["tags"] else "", "\x1f".join(n["fields"]), first,
                     int(hashlib.sha1(first.encode("utf-8")).hexdigest()[:8], 16)))
                for ord_ in n["cards"]:
                    due += 1
                    con.execute(
                        "INSERT INTO cards VALUES (?, ?, ?, ?, ?, -1, 0, 0, ?, 0, 0, 0, 0, 0, 0, 0, 0, '')",
                        (stable_id(f"card {n['guid']} {ord_}"), nid, deck["id"], ord_, n["modified"], due))
            con.commit()
        finally:
            con.close()
        collection = path.read_bytes()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def put(name: str, data: bytes) -> None:
            z.writestr(zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0)), data)
        put("collection.anki2", collection)
        names = sorted(media)
        put("media", json.dumps({str(i): name for i, name in enumerate(names)}).encode("utf-8"))
        for i, name in enumerate(names):
            put(str(i), media[name])
    return buf.getvalue()
