"""The project's layer in a corpus document: what a project says about a recorded unit,
kept beside the record and never written over it.

Carries out knowledge/spec_workflow.md, "1. Corpus": a correction to a recorder's gloss,
spelling or word division goes next to the original. Two shapes are read, and the corpus
map (`layers` in .lectkit/corpus.yaml) says how a store marks each:

- A **block**: a line that opens with the store's block marker and a date in brackets,
  followed by `field: value` lines. It covers the file (`scope: file`), the unit it
  names (`unit:`), or else the section it sits under. The map says which of its fields
  are the reading, the gloss, the morphemes and the lect.
- A **table** inside the store's project section, under a heading `<Layer> — unit` or
  `<Layer> — token`. A unit row names an anchor; a token row names an anchor and one
  word as written. The map says which layer names are readings, lexeme identifications
  and roles, and which column header carries what. A project keeps other tables there
  too (a commentary, an alignment). The map names such a layer `unread`: the kit reads
  nothing from its rows, and its heading is the documents' format like any table's.

Nothing here applies a record. The readers do (lectkit/corpus_readers.py), and each record
counts the rows it reached so the build can say which records reached nothing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from lectkit import yamlio

_HEADING = re.compile(r"^#+\s+(.*?)\s*$")
_TABLE_HEADING = re.compile(r"^#+\s+(\w+)\s*[—–-]\s*(unit|token)\s*$", re.I)
_DATED = re.compile(r"\(([^)]+)\)")
_RULE_ROW = re.compile(r":?-{2,}:?")
_BLOCK_LINE = re.compile(r"^(?:[A-Za-z_]+:|\s|$)")    # a field, a continuation, or blank

BLOCK_FIELDS = ("text", "gloss", "morphemes", "lect")     # what a block may say of a unit
TABLE_ROLES = ("reading", "lexeme", "role")               # what a table's rows may be
UNREAD = "unread"                                         # a table the kit reads nothing from
TABLE_KINDS = (*TABLE_ROLES, UNREAD)                      # what the map may call a table
MARKS = ("unresolved", "other-lect")                      # what a reading may mark a word as


def unit_key(unit: object) -> str:
    """Anchors compare without case, spacing or a leading caret."""
    return " ".join(str(unit or "").strip().lstrip("^").split()).lower()


def loose(word: object) -> str:
    """A word as written, reduced to its letters, for finding it on its line."""
    return "".join(c for c in str(word or "").casefold() if c.isalpha())


@dataclass
class Record:
    line: int
    kind: str                      # "block", or the table's layer name in lower case
    role: str | None               # "block" | "reading" | "lexeme" | "role"; None: nothing reads it
    scope: str                     # file | section | unit | token
    unit: str | None = None
    section: str | None = None
    written: str | None = None
    fields: dict = field(default_factory=dict)
    confidence: str | None = None
    dated: str | None = None
    mark: str | None = None        # a reading that marks the word and gives no spelling
    readable: bool = True
    settled: bool = True
    reached: int = 0
    twins: list = field(default_factory=list)   # rows that say the same of the same word
    elsewhere: str | None = None   # the neighbouring document that holds the unit it names

    def reach(self) -> None:
        for r in (self, *self.twins):
            r.reached += 1

    @staticmethod
    def by_word(records: list, found) -> dict:
        """{word as found on a line: its first record}, later rows of a word as twins."""
        out: dict = {}
        for r in records:
            first = out.setdefault(found(r.written), r)
            if first is not r and r not in first.twins:
                first.twins.append(r)
        return out

    @property
    def usable(self) -> bool:
        return self.readable and self.role is not None and (self.settled or bool(self.mark))


@dataclass
class Layers:
    """How a store writes its project layer."""
    block: str = ""
    block_fields: dict = field(default_factory=dict)      # field name -> one of BLOCK_FIELDS
    start: str = ""
    end: str = ""
    tables: dict = field(default_factory=dict)            # layer name -> one of TABLE_KINDS
    columns: dict = field(default_factory=dict)           # header -> what the column carries
    marks: dict = field(default_factory=dict)             # reading -> one of MARKS
    unsettled: frozenset = frozenset()
    no_lect: frozenset = frozenset()                      # lect values that withhold the lect
    labels: dict = field(default_factory=dict)            # the corpus map's lect labels

    @classmethod
    def from_doc(cls, conf: object) -> "Layers":
        conf = conf if isinstance(conf, dict) else {}

        def lower(name: str) -> dict:
            return {str(k).strip().lower(): str(v) for k, v in (conf.get(name) or {}).items()}
        section = [str(s) for s in conf.get("section") or ["", ""]]
        return cls(str(conf.get("block") or ""), lower("block_fields"), section[0], section[-1],
                   lower("tables"),
                   {k.replace(" ", "_"): v for k, v in lower("columns").items()}, lower("marks"),
                   frozenset(str(v).lower() for v in conf.get("unsettled") or []),
                   frozenset(str(v).lower() for v in conf.get("no_lect") or []))

    def body(self, text: str) -> str:
        """`text` without its project section, which is no part of the record."""
        at = text.find(self.start) if self.start else -1
        return text if at < 0 else text[:at]

    def _settled(self, confidence: str | None) -> bool:
        return (confidence or "").strip().lower() not in self.unsettled

    def parse(self, text: str) -> "DocLayer":
        lines = text.splitlines()
        out: list[Record] = []
        section = None
        inside = False
        table: tuple[str, str] | None = None
        header: list[str] = []
        i = 0
        while i < len(lines):
            s = lines[i].strip()
            i += 1
            if self.start and s == self.start:
                inside = True
            elif self.end and s == self.end:
                inside, table = False, None
            elif s.startswith("#"):
                m = _TABLE_HEADING.match(s) if inside else None
                table, header = ((m.group(1).lower(), m.group(2).lower()) if m else None), []
                if not inside:
                    section = _HEADING.match(s).group(1) if _HEADING.match(s) else section
            elif self.block and s.startswith(self.block):
                j = i
                while j < len(lines) and _BLOCK_LINE.match(lines[j]):
                    j += 1
                out += self._block(i, s, "\n".join(lines[i:j]), section)
                i = j
            elif inside and table and s.startswith("|"):
                cells = [c.strip() for c in s.strip("|").split("|")]
                names = [c.lower().replace(" ", "_") for c in cells]
                if all(_RULE_ROW.fullmatch(c) for c in cells) or names == header:
                    continue
                if not header:
                    header = names
                    continue
                out += self._row(i, table, dict(zip(header, cells)))
        return DocLayer(self, out)

    def _block(self, line: int, head: str, body: str, section: str | None) -> list[Record]:
        dated = _DATED.search(head)
        rec = Record(line, "block", "block", "section", section=section,
                     dated=dated.group(1) if dated else None)
        try:
            doc = yamlio.load(body)
        except yamlio.YamlError:
            doc = None
        if not isinstance(doc, dict):
            rec.readable = False
            return [rec]
        for name, value in doc.items():
            what = self.block_fields.get(str(name).lower())
            if what in BLOCK_FIELDS and value is not None:
                rec.fields[what] = " ".join(str(value).split())
        if doc.get("unit") is not None:
            rec.scope, rec.unit = "unit", str(doc["unit"])
        elif str(doc.get("scope")).strip().lower() == "file":
            rec.scope = "file"
        return [rec] if rec.fields else []

    def _row(self, line: int, table: tuple[str, str], row: dict) -> list[Record]:
        f = {self.columns[k]: v for k, v in row.items() if k in self.columns and v}
        if not f.get("unit") or (table[1] == "token" and not f.get("written")):
            return []
        role = self.tables.get(table[0])
        rec = Record(line, table[0], role if role in TABLE_ROLES else None, table[1],
                     unit=f["unit"], written=f.get("written"), fields=f,
                     confidence=f.get("confidence"))
        rec.settled = self._settled(rec.confidence)
        mark = self.marks.get(f.get("reading", "").strip().lower())
        rec.mark = mark if mark in MARKS and rec.role == "reading" else None
        return [rec]


@dataclass
class DocLayer:
    """One document's records, asked a unit at a time."""
    conf: Layers
    records: list[Record] = field(default_factory=list)

    def of_unit(self, anchor: str | None, section: str | None, whole: bool = False) -> dict:
        """What blocks and unit readings say of one unit: text, gloss, morphemes, lect and
        the date of the latest block. `whole` is for a document that is one unit."""
        key, out = unit_key(anchor), {}
        for r in self.records:
            if not r.usable:
                continue
            if r.role == "block" and (
                    r.scope == "file" or (whole and r.scope == "section")
                    or (r.scope == "section" and section is not None and r.section == section)
                    or (r.scope == "unit" and unit_key(r.unit) == key)):
                out.update(r.fields)
                out["dated"] = r.dated or out.get("dated")
                r.reached += 1
            elif r.role == "reading" and r.scope == "unit" and unit_key(r.unit) == key \
                    and r.fields.get("reading") and not r.mark:
                out["text"] = r.fields["reading"]
                r.reached += 1
        if "lect" in out:       # a label the map holds names a lect
            said = out["lect"].lower()
            out["withheld"] = said in self.conf.no_lect
            out["lect"] = None if out["withheld"] else self.conf.labels.get(said, said)
        return out

    def of_tokens(self, anchor: str | None, role: str) -> list[Record]:
        key = unit_key(anchor)
        return [r for r in self.records if r.usable and r.role == role and r.scope == "token"
                and unit_key(r.unit) == key]

    def names(self, anchor: str | None) -> bool:
        """True when a usable record is about this one unit: someone has read it."""
        key = unit_key(anchor)
        return any(r.usable and r.scope in ("unit", "token") and unit_key(r.unit) == key
                   for r in self.records)

    def status(self, r: Record, anchors: set[str]) -> str:
        if not r.readable:
            return "unreadable"
        if r.role is None:
            return "not-read"
        if not r.usable:
            return "unsettled"
        if r.reached:
            return "applied"
        seen = r.scope in ("unit", "token") and unit_key(r.unit) in anchors
        return "token-not-found" if seen and r.scope == "token" else "unit-not-found"
