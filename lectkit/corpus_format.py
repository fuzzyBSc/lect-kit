"""What on a line of a corpus document is its format, and what is left when that is taken out.

Carries out knowledge/spec_classification.md, "Corpus documents are read by their format".
A store's corpus map (.lectkit/corpus.yaml) and speakers file (corpus/speakers.yaml) say how
its corpus documents are written: which reader a file gets, how a unit names its anchor and
its speaker, and how the project's own section is marked and tabled. Those marks are the
documents' format, as a field name is a YAML file's. A tier's material in a corpus document
is what its lines say once the format is taken out.

Only what the map or the speakers file declares is format. Anything this module doesn't
recognise stays on the line, so a document the map doesn't describe is read whole.

Format here:

- the lines that open and close the project section, and inside it the heading of a table
  the map names, the cells of a header row that are column headers the map names, and the
  cells of the column that names a row's unit;
- in a row of the section's tables, the fixed words of a cell that is, whole, a sentence
  the tier's own structure file declares as generated: what is filled in at its places
  stays (`audience_db.generated_cells`);
- the text that opens an analysis block, the names of the block's fields the map names, and
  the line that names the block's unit;
- in a document a `transcript` rule claims: a unit line's anchor, a speaker attribution
  whose every name the speakers file holds, and a caret anchor at the line's end where the
  line's code gives no time;
- in a document a `units` rule claims: a caret anchor at a line's end, the cells of a header
  row the rule's `columns` name, and a line that is only a label the rule's `parts` name.
  Where a line names a lower document's header row by its code (lectkit/heading_refs.py),
  the rows straight under it are the table's rows, and none of them is read as a header;
- in a document a `record` rule claims: the translation label and the analysis heading.
"""
from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field

from lectkit import formats, heading_refs, layers, yamlio
from lectkit.corpus_layers import _BLOCK_LINE, _TABLE_HEADING, Layers
from lectkit.corpus_readers import (_ALONE, _ANCHORED, _BULLET, _FRONT, _HEADING, _LABEL, _NAMED,
                                    _RULE_ROW, _UNIT, MAP_REL, SPEAKERS_REL, _patterns, _which)

UNIT = "unit"                   # the column role that names a row's unit
_FIELD = re.compile(r"^([A-Za-z_]+):\s*(.*)$")


@dataclass
class _Rule:
    files: list[str]
    reader: str
    anchor_parts: re.Pattern | None = None
    columns: dict = field(default_factory=dict)
    parts: dict = field(default_factory=dict)
    label: re.Pattern | None = None
    heading: str = ""


def _cells(line: str) -> list[str] | None:
    s = line.strip()
    return [c.strip() for c in s.strip("|").split("|")] if s.startswith("|") else None


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


@dataclass
class CorpusFormat:
    layers: Layers = field(default_factory=Layers)
    rules: list[_Rule] = field(default_factory=list)
    names: frozenset = frozenset()          # every way the speakers file writes a speaker
    cells: list = field(default_factory=list)   # the tier's declared generated cells

    @classmethod
    def from_docs(cls, map_doc: object, speakers_doc: object) -> "CorpusFormat":
        out = cls()
        doc = map_doc if isinstance(map_doc, dict) else {}
        out.layers = Layers.from_doc(doc.get("layers"))
        for r in doc.get("documents") or []:
            if not isinstance(r, dict):
                continue
            rule = _Rule([str(f) for f in r.get("files") or []], str(r.get("reader")))
            try:
                if r.get("anchor_parts"):
                    rule.anchor_parts = re.compile(str(r["anchor_parts"]), re.I)
                if rule.reader == "record":
                    label = re.escape(str(r.get("translation_label", "Translation")))
                    rule.label = re.compile(rf"^\*\*{label}:\*\*\s*")
                    rule.heading = f"## {r.get('analysis_heading', 'Analysis')}"
                rule.columns, rule.parts = _patterns(r.get("columns")), _patterns(r.get("parts"))
            except (re.error, AttributeError, TypeError):
                rule.reader = ""            # a rule that can't be read names no format
            out.rules.append(rule)
        who = speakers_doc.get("speakers") if isinstance(speakers_doc, dict) else None
        out.names = frozenset(str(n) for r in who or [] if isinstance(r, dict)
                              for n in [r.get("name"), *(r.get("names") or [])] if n)
        return out

    def _named(self, rest: str) -> str:
        """A unit line's text without its speaker attribution, where the speakers file
        holds every name it gives."""
        m = _NAMED.match(rest)
        if m and all(n.strip() in self.names for n in m["names"].split("/")):
            return m["text"]
        return rest

    def _cell(self, cell: str) -> str:
        """A cell of an analysis row: where it is, whole, a sentence the tier declares as
        generated, only what is filled in at the sentence's places."""
        for rx in self.cells:
            m = rx.fullmatch(cell)
            if m:
                return " ".join(m.groups())
        return cell

    def content(self, rel: str, lines: list[str]) -> list[str]:
        """`lines` with their format taken out: a line that is only format comes back empty,
        and the others keep everything else they hold, in place."""
        out = list(lines)
        rule = next((r for r in self.rules
                     if any(fnmatch.fnmatchcase(rel, pat) for pat in r.files)), None)
        reader = rule.reader if rule else ""
        L = self.layers
        front = _FRONT.match("\n".join(lines))
        first = front.group(0).count("\n") if front else 0
        inside = False                      # in the project section
        table, header = False, None         # in a table of the section; its header's names
        block = False                       # in an analysis block
        carry = None                        # a transcript anchor that stood alone on its line
        unit_header = None                  # a units document's table header
        for i in range(first, len(lines)):
            line = lines[i]
            s = line.strip()
            if L.start and s == L.start:
                inside, block, out[i] = True, False, ""
                continue
            if L.end and s == L.end:
                inside, table, block, out[i] = False, False, False, ""
                continue
            if block:
                if _BLOCK_LINE.match(line):
                    m = _FIELD.match(line)
                    if m and m.group(1).lower() == UNIT:
                        out[i] = ""
                    elif m and m.group(1).lower() in L.block_fields:
                        out[i] = m.group(2)
                    continue
                block = False
            if s.startswith("#"):
                m = _TABLE_HEADING.match(s) if inside else None
                table, header, unit_header = bool(m), None, None
                if m and m.group(1).lower() in L.tables:
                    out[i] = ""
                elif reader == "record" and s == rule.heading:
                    out[i] = ""
                continue
            if L.block and s.startswith(L.block):
                block, out[i] = True, s[len(L.block):]
                continue
            if inside:
                cells = _cells(line) if table else None
                if cells is None or all(_RULE_ROW.fullmatch(c) for c in cells):
                    continue
                names = [c.lower().replace(" ", "_") for c in cells]
                if header is None or names == header:
                    header = names
                    out[i] = _row(["" if n in L.columns else c for n, c in zip(names, cells)])
                else:
                    out[i] = _row(["" if L.columns.get(n) == UNIT else self._cell(c)
                                   for n, c in zip(header + [""] * len(cells), cells)])
                continue
            if reader == "transcript":
                m = _ANCHORED.match(line)
                if m and _ALONE.match(m["rest"]):
                    carry, out[i] = m["anchor"], ""
                    continue
                b = m or (_BULLET.match(line) if carry else None)
                if not b:
                    continue
                text = self._named(b["rest"])
                anchor = m["anchor"] if m else carry
                own = _UNIT.match(text) if rule.anchor_parts \
                    and not rule.anchor_parts.match(anchor) else None
                out[i] = own["text"] if own else text
            elif reader == "units":
                anchored = _UNIT.match(line)
                text = anchored["text"] if anchored else line
                cells = _cells(text)
                if cells is None:
                    # Rows under a named header row are rows: the header is the lower tier's.
                    unit_header = [] if heading_refs.named(s) else None
                    label = _LABEL.match(s)
                    if label and _which(rule.parts, label.group(1)):
                        text = ""
                elif all(_RULE_ROW.fullmatch(c) for c in cells):
                    pass
                elif unit_header is None and not anchored:
                    unit_header = cells
                    text = _row(["" if _which(rule.columns, c) else c for c in cells])
                out[i] = text
            elif reader == "record" and rule.label:
                out[i] = rule.label.sub("", line)
        return out


def load(reg, tier: str, texts: dict) -> CorpusFormat | None:
    """The corpus format tier `tier` reads its documents by: the corpus map and the speakers
    file composed from the stores it reads, `texts` being {rel: {tier: text}}. None when
    there is no map, or it can't be composed: then nothing is format."""
    schemas = formats.load_schemas()
    docs = {}
    try:
        for rel, schema in ((MAP_REL, "corpus-map"), (SPEAKERS_REL, "speakers")):
            held = {t: yamlio.load(texts[rel][t]) for t in layers.order(reg, tier)
                    if t in texts.get(rel, {})}
            docs[rel] = layers.compose(held, tier, reg, schemas.get(schema)).doc if held else None
    except (yamlio.YamlError, layers.LayerError):
        return None
    if docs[MAP_REL] is None:
        return None
    return CorpusFormat.from_docs(docs[MAP_REL], docs[SPEAKERS_REL])


def inputs(reg, tier: str) -> list:
    """The files, in the stores `tier` reads, that its corpus format is composed from."""
    return [reg.tiers[t].store_path / rel for t in layers.order(reg, tier)
            for rel in (MAP_REL, SPEAKERS_REL) if reg.tiers[t].store_path is not None]
