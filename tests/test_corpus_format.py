"""Tests for reading a corpus document's material by the format its corpus map declares.
Abstract fixture stores; every word is made up."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import audience_db as adb, corpus_format, heading_refs, material_cache  # noqa: E402
from test_audience_db import FILES, setup  # noqa: E402

MAP = """\
layers:
  block: "**Fxblock**"
  block_fields: {fxreading: text}
  section: ["<!-- fx-section:start -->", "<!-- fx-section:end -->"]
  tables: {fxtable: reading, fxkept: unread}
  columns: {fxline: unit, fx written: written, fx reading: reading}
notations: []
documents:
  - {id: fx-tapes, files: ["corpus/fx-tapes/*.md"], reader: transcript, anchor_parts: '(?P<source>\\S+) (?P<time>[\\d.]+)'}
  - {id: fx-written, files: ["corpus/fx-written/*.md"], reader: units, columns: {text: "fx printed"}, parts: {translation: "fx english"}}
  - {id: fx-records, files: ["corpus/fx-records/*.md"], reader: record, translation_label: Fxtranslation, analysis_heading: Fxanalysis}
"""
SPEAKERS = "speakers:\n- {id: fxs, name: Fx Speaker One, role: speaker, names: [Fxone]}\n"
TAPE = "corpus/fx-tapes/fx-tape.md"
DOC = """\
---
title: fxtitleq
---
## fxheadq

- `fxtape 1.0` **Fx Speaker One:** fxaq fxbq fxcq fxdq fxeq fxfq
- `fxtape 2.0` **Fx Stranger:** fxgq fxhq fxiq
- `fxtape 3.0`
- **Fxone / Fx Speaker One:** fxjq fxkq
- `fxcode` fxlq fxmq ^ab12
fxloose line fxnq

**Fxblock** (2026-01-01)
unit: fxtape 1.0
fxreading: fxoq fxpq
fxother: fxqq

<!-- fx-section:start -->
### Fxtable — token

| Fxline | Fx written | Fx reading | Fxwhy |
|---|---|---|---|
| fxtape 1.0 | fxaq | fxrq | fxsq fxtq fxuq fxvq fxwq fxxq |

### Fxunknown — token

### Fxkept — unit

<!-- fx-section:end -->
"""
WRITTEN = "| Fx printed | Fxnote |\n|---|---|\n| fxyq fxzq | fxnoteq | ^cd34\n\n**Fx english:**\nfxlineq words ^ef56\n"
RECORD = "# fxheadlineq\n\n**Fxtranslation:** fxglossq words\n\n## Fxanalysis\n\n- **fxheadlineq** fxpartq\n"


def built(tmp_path, open_files=None, c_files=None):
    files = {**FILES,
             "fx-open": {**FILES["fx-open"], ".lectkit/corpus.yaml": MAP, "corpus/speakers.yaml": SPEAKERS,
                         **(open_files or {})},
             "fx-c": {TAPE: DOC, "corpus/fx-written/fx-w.md": WRITTEN, "corpus/fx-records/fx-r.md": RECORD,
                      "notes/fx-tape.md": DOC, **(c_files or {})}}
    tmp_path.mkdir(exist_ok=True)
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    return reg, adb.AudienceDB(out)


def held(db, rel):
    return [r[0] for r in db.con.execute(
        "SELECT text FROM model_value WHERE tier = 'fx-c' AND rel = ? AND kind = 'line' ORDER BY line", (rel,))]


def passages(db, rel):
    return {r[0] for r in db.con.execute(
        "SELECT p.norm FROM model_passage p JOIN model_value v ON v.id = p.value_id WHERE v.rel = ?", (rel,))}


def test_a_corpus_documents_material_is_what_its_lines_say(tmp_path):
    """@AC-audience_db-42. The format the corpus map declares is no material; everything else is."""
    _, db = built(tmp_path)
    with db:
        lines, ps = held(db, TAPE), passages(db, TAPE)
        # Only format: the section's marks, a table heading the map names, an anchor alone, the block's unit.
        for gone in ("<!-- fx-section:start -->", "<!-- fx-section:end -->", "### Fxtable — token", "### Fxkept — unit",
                     "- `fxtape 3.0`", "unit: fxtape 1.0"):
            assert gone not in lines
        # A unit line is held as written, and its passages are cut from what it says.
        assert "- `fxtape 1.0` **Fx Speaker One:** fxaq fxbq fxcq fxdq fxeq fxfq" in lines
        assert {"fxaq fxbq fxcq fxdq fxeq", "fxbq fxcq fxdq fxeq fxfq"} <= ps
        assert not any(w in p.split() for p in ps for w in ("fxtape", "speaker", "fxone", "fxcode", "ab12"))
        # A row is its cells without the unit; a header row is the names the map doesn't declare.
        assert "|  | fxaq | fxrq | fxsq fxtq fxuq fxvq fxwq fxxq |" in lines and "|  |  |  | Fxwhy |" in lines
        assert "fxsq fxtq fxuq fxvq fxwq" in ps
        # Not format: a name the speakers file doesn't hold, a heading, a loose line, an unnamed field or table.
        for kept in ("- `fxtape 2.0` **Fx Stranger:** fxgq fxhq fxiq", "## fxheadq", "fxloose line fxnq",
                     "fxother: fxqq", "### Fxunknown — token", "fxreading: fxoq fxpq"):
            assert kept in lines
        said = corpus_format.load(_, "fx-c", {
            ".lectkit/corpus.yaml": {"fx-open": MAP}, "corpus/speakers.yaml": {"fx-open": SPEAKERS}})
        out = said.content(TAPE, DOC.splitlines())
        assert out[DOC.splitlines().index("- `fxtape 2.0` **Fx Stranger:** fxgq fxhq fxiq")] == "**Fx Stranger:** fxgq fxhq fxiq"
        assert "fxjq fxkq" in out and "fxlq fxmq" in out and "fxoq fxpq" in out and " (2026-01-01)" in out
        assert out[:3] == DOC.splitlines()[:3]                  # frontmatter is read by its own shape
        # The other readers.
        w = said.content("corpus/fx-written/fx-w.md", WRITTEN.splitlines())
        assert w == ["|  | Fxnote |", "|---|---|", "| fxyq fxzq | fxnoteq |", "", "", "fxlineq words"]
        r = said.content("corpus/fx-records/fx-r.md", RECORD.splitlines())
        assert r[2] == "fxglossq words" and r[4] == "" and r[0] == "# fxheadlineq" and r[6] == RECORD.splitlines()[6]
        # Outside corpus/, and in a file no rule claims, a line is material as written.
        assert "<!-- fx-section:start -->" in held(db, "notes/fx-tape.md")
        assert any("fxtape 1 0 fx speaker" in p for p in passages(db, "notes/fx-tape.md"))
        assert said.content("corpus/fx-other/fx.md", ["- `fxtape 1.0` fxaq"]) == ["- `fxtape 1.0` fxaq"]


def test_a_map_that_cant_be_read_declares_no_format(tmp_path):
    """@AC-audience_db-42. With no corpus map, or one that isn't valid, every line is material as written."""
    files = {**FILES, "fx-c": {TAPE: DOC}}
    reg, _ = setup(tmp_path, files)
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        assert "<!-- fx-section:start -->" in held(db, TAPE)
        assert any(p.startswith("fxtape 1 0") for p in passages(db, TAPE))
    assert corpus_format.load(reg, "fx-c", {".lectkit/corpus.yaml": {"fx-open": "a: [b\n"}}) is None
    assert corpus_format.load(reg, "fx-c", {}) is None
    odd = corpus_format.CorpusFormat.from_docs(
        {"documents": ["fx", {"files": ["corpus/*.md"], "reader": "transcript", "anchor_parts": "("}]}, None)
    assert odd.content("corpus/fx.md", ["- `fxtape 1.0` fxaq"]) == ["- `fxtape 1.0` fxaq"]


SENTENCE = "Fxmade from the {entry}.md fxtable for this fxline; fxrun {date}"
ROWS = """\
<!-- fx-section:start -->
### Fxtable — token

| Fxline | Fx reading | Fxwhy |
|---|---|---|
| fxtape 1.0 | fxrq | Fxmade from the fxentryq.md fxtable  for this fxline; fxrun 2026-01-01 |
| fxtape 2.0 | fxsq | Fxmade from the fxentryq.md fxtable for that fxline; fxrun 2026-01-01 |
| fxtape 3.0 | fxtq | Fxmade from the fxentryq.md fxtable for this fxline; fxrun 2026-01-01 fxmoreq |
| fxtape 4.0 | fxuq | Fxmade from the fx entryq.md fxtable for this fxline; fxrun 2026-01-01 |

<!-- fx-section:end -->
Fxmade from the fxentryq.md fxtable for this fxline; fxrun 2026-01-01
"""


def test_a_declared_generated_cell_is_format_and_its_filled_word_is_not(tmp_path):
    """@AC-audience_db-44. A cell that is a declared sentence whole is held as what is filled in; any other is material in full."""
    declared = {".lectkit/structure.yaml": "generated_cells:\n- '" + SENTENCE + "'\n"}
    _, db = built(tmp_path / "own", c_files={
        **declared, TAPE: ROWS, "corpus/fx-tapes/fx-only.md": "\n".join(ROWS.splitlines()[:6] + ROWS.splitlines()[10:11]) + "\n"})
    with db:
        lines, ps = held(db, TAPE), passages(db, TAPE)
        assert "|  | fxrq | fxentryq 2026-01-01 |" in lines
        assert "|  | fxsq | Fxmade from the fxentryq.md fxtable for that fxline; fxrun 2026-01-01 |" in lines
        assert any(x.startswith("|  | fxtq | Fxmade") and x.endswith("fxmoreq |") for x in lines)
        assert any(x.startswith("|  | fxuq | Fxmade from the fx entryq.md") for x in lines)   # a place is one run
        assert "fxtable for that fxline fxrun" in ps and "md fxtable for this fxline" in ps   # the cells kept whole
        only = "corpus/fx-tapes/fx-only.md"
        assert held(db, only) == ["|  |  | Fxwhy |", "|  | fxrq | fxentryq 2026-01-01 |"]
        assert not any("fxmade" in p or "fxtable" in p for p in passages(db, only))
        assert "Fxmade from the fxentryq.md fxtable for this fxline; fxrun 2026-01-01" in lines   # outside a table
    # A lower store's declaration is not tier C's: nothing is taken out of tier C's cells.
    _, db = built(tmp_path / "low", open_files=declared, c_files={TAPE: ROWS})
    with db:
        assert any(x.startswith("|  | fxrq | Fxmade from the fxentryq.md fxtable") for x in held(db, TAPE))
    for bad in ("generated_cells: ['{entry} fxone fxtwo']\n", "generated_cells: ['fxa fxb fxc | fxd']\n",
                "generated_cells: fxone\n", "generated_cells: [\n"):
        store = tmp_path / "bad"
        (store / ".lectkit").mkdir(parents=True, exist_ok=True)
        (store / ".lectkit/structure.yaml").write_text(bad, encoding="utf-8")
        with pytest.raises(adb.BuildError):
            adb.generated_cells(store)
    assert adb.generated_cells(tmp_path / "nowhere") == []


ONLY = "corpus/fx-tapes/fx-only.md"
LONG = "Fxbuilt for the fxrow {why...}; fxchecked against {entry}"
LONG_ROWS = """\
<!-- fx-section:start -->
### Fxtable — token

| Fxline | Fx reading | Fxwhy |
|---|---|---|
| fxtape 1.0 | fxrq | Fxbuilt for the fxrow fxaq fxbq fxcq fxdq fxeq fxfq; fxchecked against fxentryq |
| fxtape 2.0 | fxsq | Fxbuilt for the fxrow fxgq; fxchecked against fxentryq |
| fxtape 3.0 | fxtq | Fxbuilt for a fxrow fxaq fxbq fxcq fxdq fxeq fxfq; fxchecked against fxentryq |
| fxtape 4.0 | fxuq | Fxbuilt for the fxrow fxaq fxbq fxcq fxdq fxeq fxfq; fxchecked against fxentryq fxmoreq |
| fxtape 5.0 | fxvq | Fxbuilt for the fxrow ; fxchecked against fxentryq |
| fxtape 6.0 | fxwq | Fxbuilt for the fxrow fxhq fxiq; fxchecked against fx entryq |

<!-- fx-section:end -->
"""


def test_a_declared_place_for_several_words_keeps_every_word_filled_in(tmp_path):
    """@AC-audience_db-47. Only the declared sentence's fixed words are format; all that a place takes is material."""
    declared = {".lectkit/structure.yaml": "generated_cells:\n- '" + LONG + "'\n"}
    rows = LONG_ROWS.splitlines()
    _, db = built(tmp_path / "own", c_files={
        **declared, TAPE: LONG_ROWS, ONLY: "\n".join(rows[:7] + rows[11:]) + "\n"})
    with db:
        lines, ps = held(db, TAPE), passages(db, TAPE)
        assert "|  | fxrq | fxaq fxbq fxcq fxdq fxeq fxfq fxentryq |" in lines      # every word filled in is held
        assert {"fxaq fxbq fxcq fxdq fxeq", "fxbq fxcq fxdq fxeq fxfq"} <= ps       # and cut into passages
        assert "|  | fxsq | fxgq fxentryq |" in lines                               # one word fills such a place too
        whole = [x for x in lines if "Fxbuilt" in x]
        assert [x.split(" | ")[1] for x in whole] == ["fxtq", "fxuq", "fxvq", "fxwq"]
        # a word changed, text added, a place left empty, two words where one run is declared
        assert whole[0].endswith("Fxbuilt for a fxrow fxaq fxbq fxcq fxdq fxeq fxfq; fxchecked against fxentryq |")
        assert whole[1].endswith("fxentryq fxmoreq |") and whole[3].endswith("against fx entryq |")
        assert "fxbuilt for a fxrow fxaq" in ps
        # Where every cell is the sentence whole, no passage is cut from its fixed words.
        assert held(db, ONLY) == ["|  |  | Fxwhy |", "|  | fxrq | fxaq fxbq fxcq fxdq fxeq fxfq fxentryq |",
                                  "|  | fxsq | fxgq fxentryq |"]
        assert passages(db, ONLY) and not any("fxbuilt" in p or "fxchecked" in p or "fxrow" in p
                                              for p in passages(db, ONLY))
    for bad in ("generated_cells: ['{why...} fxone fxtwo']\n", "generated_cells: ['fxone {why..} fxtwo fxthree']\n"):
        store = tmp_path / "bad"
        (store / ".lectkit").mkdir(parents=True, exist_ok=True)
        (store / ".lectkit/structure.yaml").write_text(bad, encoding="utf-8")
        if "{why..}" in bad:        # not a place: its letters are fixed words, and no cell can be it by a filling
            assert adb.generated_cells(store)[0].fullmatch("fxone fxaq fxtwo fxthree") is None
        else:
            with pytest.raises(adb.BuildError):
                adb.generated_cells(store)


def test_kept_material_follows_the_corpus_map_and_speakers_file(tmp_path):
    """@AC-audience_db-43. A lower store's corpus map and speakers file are part of a higher tier's cache key."""
    reg, db = built(tmp_path)
    db.close()
    low = tmp_path / "stores" / "fx-open"

    def key():
        return material_cache.MaterialCache(tmp_path / "kept", reg, "fx-c", "fx-register").key("fx-c")
    first = key()
    (low / ".lectkit/corpus.yaml").write_text(MAP + "# changed\n", encoding="utf-8")
    second = key()
    (low / "corpus/speakers.yaml").write_text(SPEAKERS + "# changed\n", encoding="utf-8")
    assert len({first, second, key()}) == 3


def test_rows_under_a_named_header_row_are_material():
    """@AC-audience_db-45. The header is the lower tier's; the layer's first row is no header."""
    said = corpus_format.CorpusFormat.from_docs(corpus_format.yamlio.load(MAP), None)
    rel, row = "corpus/fx-written/fx-w.md", "| Fx printed | fxq |"
    ref = heading_refs.MARK + heading_refs.code("| Fx printed | Fxnote |")
    assert said.content(rel, [ref, "|---|---|", row]) == [ref, "|---|---|", row]
    assert said.content(rel, [ref, "", row]) == [ref, "", "|  | fxq |"]
    assert said.content(rel, ["## " + ref, row]) == ["## " + ref, "|  | fxq |"]
