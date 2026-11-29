"""Tests for braille, on made-up graphemes, made-up cells and made-up pages.

No cell below is a cell of any braille code: the dot numbers are arbitrary. The browser's
engine runs under Node against a stand-in document (tests/js/braille_run.js); those tests
are skipped where there is no Node.
"""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import braille, shell, site  # noqa: E402
from lectkit.hgrep import Orthography  # noqa: E402

RUNNER = ROOT / "tests/js/braille_run.js"
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="no Node here")

LETTERS = {"a": [[2]], "b": [[2, 3]], "e": [[2, 6]], "h": [[2, 3, 6]], "q": [[1, 6]], "x": [[3, 5]],
           "f": [[4]], "n": [[4, 5]], "o": [[5]], "t": [[5, 6]], "s": [[1, 4]], "m": [[3]]}
IND = {"capital": [[1, 2, 3]], "capital_word": [[1, 2, 3], [1, 2, 3]], "number": [[4, 5, 6]],
       "grade1": [[1, 5]], "note_open": [[1, 2, 4]], "note_close": [[1, 2, 5]]}
TABLE = "".join(chr(0x30 + n) for n in range(64)).replace("0", " ", 1)
WORDING = {"page": "Fx page", "collection": "Fx collection", "building": "Fx {n} of {total}",
           "done": "Fx {pages} pages", "failed": "Fx {n} failed", "error": "Fx error {error}",
           "nothing": "Fx nothing", "file": "{title}.fx", "collection_file": "{title}-all.fx"}
RULES = {
    "geometry": {"cells": 12, "lines": 4},
    "output": {"encoding": "brf", "table": TABLE, "line_end": "\n", "page_break": "\f"},
    "print": {
        "letters": LETTERS,
        "digits": {"1": [[2]], "2": [[2, 3]], "3": [[1]]},
        "punctuation": {".": [[6]], ",": [[1, 2]], "-": [[3, 6]], "+": [[4, 6]], "(": [[3, 4]], ")": [[3, 4, 5]]},
        "indicators": IND,
        "number_marks": ["."],
        "modifiers": {"\u0301": [[1, 3]]},
        "alphabets": [{"indicator": [[1, 3, 4]], "letters": {"\u03bb": "a"}}],
        "subscripts": {"indicator": [[1, 3, 5]], "digits": {"\u2082": "2"}},
        "quotes": {'"': {"open": [[1, 2, 6]], "close": [[1, 3, 6]]}},
        "named": {"\u014b": "fx one", "\u0323": "fx dot"},
        "drop": ["`"],
        "drop_categories": ["So"],
        "runs": [{"ranges": [["\u2160", "\u216b"]], "say": "fx run"}],
        "unknown": "fx {code}",
    },
    "lect": {
        "graphemes": {"qh": [[1, 2, 3, 4, 5, 6]]},
        "break_marker": "none",
        "segment_markers": {"-": [[3, 6]], "\u00b7": [[2, 5], [2, 5]]},
        "syllable_marker": "\u00b7",
        "word": [[4, 5, 6], [1]],
        "passage": {"open": [[4, 5, 6], [2]], "close": [[4, 5, 6], [3]], "from": 3},
        "capital": "indicator",
    },
    "cover": [{"heading": "Fx", "level": 1}, {"text": "See {qha} now."}],
    "wording": WORDING,
    "pages": {"skip": ["skipped.html"], "collections": [{"page": "one.html", "links": "sub/*.html", "label": "Fx <all>"}]},
    "walk": {"root": ["main"], "place": ["h1"], "skip": [".fx-skip", "nav"],
             "table": {"cell": "{header}: {value}", "between": "; "},
             "indent": {"heading": [0, 2], "paragraph": [2, 0], "item": [0, 2], "pre": [0, 1]}, "centre": 1},
}
TABLES = {"orthography": {"graphemes": ["q", "h", "qh", "x", "a", "e"], "break_marker": ".",
                          "segment_markers": ["-", "\u00b7"], "fold": {"case": True, "marks": True}},
          "syllable_marker": "\u00b7", "placeholder": "_"}
ORTH = Orthography(["qh", "a", "e", "h", "q", "x"], ".", ["-", "\u00b7"])
PAGE = ('<!DOCTYPE html>\n<html lang="en"><head><title>{t}</title></head>\n'
        '<body class="fx"><main>\n<h1>{t}</h1>\n{body}\n</main></body></html>\n')
BL = braille.BLANK


def br(sign: list) -> str:
    return "".join(chr(0x2800 + sum(1 << (d - 1) for d in cell)) for cell in sign)


def L(text: str) -> str:
    """Letters in the fixture's print code."""
    return "".join(br(LETTERS[c]) for c in text)


QH, HY, SYL = br([[1, 2, 3, 4, 5, 6]]), br([[3, 6]]), br([[2, 5], [2, 5]])
CAP, NUM, G1, NO, NC = (br(IND[k]) for k in ("capital", "number", "grade1", "note_open", "note_close"))
WORD, OPEN, CLOSE = br([[4, 5, 6], [1]]), br([[4, 5, 6], [2]]), br([[4, 5, 6], [3]])


def changed(*drop: str, **put: object) -> dict:
    """The fixture rules with `a/b` keys set or dropped."""
    c = copy.deepcopy(RULES)
    for path in drop:
        *up, last = path.split("/")
        d = c
        for k in up:
            d = d[k]
        d.pop(last)
    for path, value in put.items():
        *up, last = path.split("/")
        d = c
        for k in up:
            d = d.setdefault(k, {})
        d[last] = value
    return c


def rules(*drop: str, **put: object) -> braille.Rules:
    return braille.Rules(changed(*drop, **put), ORTH)


def make(tmp_path: Path, conf: object = RULES, pages: dict | None = None, tables: object = TABLES) -> tuple[Path, Path]:
    store = tmp_path / "fx-open"
    out = store / "renderings"
    files = {"one.html": PAGE.format(t="one", body="<p>Fx text.</p>"),
             "skipped.html": PAGE.format(t="skipped", body=""),
             "sub/three.html": PAGE.format(t="three", body="")} if pages is None else pages
    for rel, text in files.items():
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text(text, encoding="utf-8")
    (out / "sub").mkdir(exist_ok=True)
    (out / "sub/fragment.html").write_text("<section><p>fx</p></section>\n", encoding="utf-8")
    (out / "assets").mkdir()
    if tables is not None:
        (out / "assets/words.json").write_text(tables if isinstance(tables, str) else json.dumps(tables), encoding="utf-8")
    (store / "render").mkdir(parents=True)
    if conf is not None:
        (store / "render/braille.yaml").write_text(
            conf if isinstance(conf, str) else yaml.safe_dump(conf, allow_unicode=True), encoding="utf-8")
    return store, out


def read(out: Path, rel: str) -> str:
    return (out / rel).read_text(encoding="utf-8")


def run(tmp_path: Path, steps: list, body: str = "", conf: dict | None = None, **job: object) -> list:
    job.update(rules=braille.browser_rules(RULES if conf is None else conf), tables=TABLES, html=body, steps=steps)
    f = tmp_path / "job.json"
    f.write_text(json.dumps(job), encoding="utf-8")
    done = subprocess.run(["node", str(RUNNER), str(f)], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def lect(text: str, syl: str, tag: str = "span") -> str:
    return f'<{tag} lang="fx1" data-syl="{syl}">{text}</{tag}>'


# -- the configuration --

def test_no_file_no_braille(tmp_path):
    """@AC-braille-1. With no file nothing is written, changed, reported or checked."""
    store, out = make(tmp_path, None)
    before = read(out, "one.html")
    rep = shell.ShellReport()
    assert braille.load_config(store) is None
    braille.apply(store, out, rep)
    assert read(out, "one.html") == before and not (out / "braille").exists()
    assert not (out / "assets/lk_braille.js").exists() and rep.did == [] and not rep.counts
    assert braille.check(store) == []


@pytest.mark.parametrize("conf, message", [
    ("a: [1", "render/braille.yaml is not valid YAML"),
    ("- a\n", "render/braille.yaml must be a mapping"),
    (changed(fx=1), "render/braille.yaml: names a section the kit doesn't have (fx)"),
    (changed(cover="x"), "render/braille.yaml: cover: is not the shape the kit reads"),
    (changed("lect"), "render/braille.yaml: lect: is needed"),
    (changed("wording/file"), "render/braille.yaml: wording: file: is needed"),
    (changed(**{"pages/collections": [{"page": "a.html"}]}), "render/braille.yaml: pages: collections: 1: needs page and links"),
    (changed(**{"geometry/cells": "wide"}), "render/braille.yaml: geometry: cells: must be a whole number"),
    (changed(**{"geometry/lines": 0}), "render/braille.yaml: geometry: lines: must be a whole number"),
    (changed(**{"output/encoding": "fx"}), "render/braille.yaml: output: encoding: must be brf or unicode"),
    (changed("output/table"), "render/braille.yaml: output: table: must be the 64 different characters that stand for the six-dot cells"),
    (changed(**{"output/table": "ab" * 32}), "render/braille.yaml: output: table: must be the 64 different characters that stand for the six-dot cells"),
    (changed(**{"output/line_end": 1}), "render/braille.yaml: output: line_end: must be text"),
    (changed(**{"print/letters": ["a"]}), "render/braille.yaml: print: letters: must map each character to its cells"),
    (changed(**{"print/letters": {"a": [1]}}), "render/braille.yaml: print: letters: a: must be a list of cells, each a list of dot numbers from 1 to 6"),
    (changed(**{"print/digits": {1: [[7]]}}), "render/braille.yaml: print: digits: 1: must be a list of cells, each a list of dot numbers from 1 to 6"),
    (changed(**{"print/punctuation": {".": [[1, 1]]}}), "render/braille.yaml: print: punctuation: .: must be a list of cells, each a list of dot numbers from 1 to 6"),
    (changed(**{"print/modifiers": {"x": []}}), "render/braille.yaml: print: modifiers: x: must be a list of cells, each a list of dot numbers from 1 to 6"),
    (changed(**{"output/encoding": "unicode", "lect/word": [[9]]}), "render/braille.yaml: lect: word: must be a list of cells, each a list of dot numbers from 1 to 8"),
    (changed("print/indicators"), "render/braille.yaml: print: indicators: is needed"),
    (changed(**{"print/indicators": {"capital": [[True]]}}), "render/braille.yaml: print: indicators: capital: must be a list of cells, each a list of dot numbers from 1 to 6"),
    (changed(**{"print/alphabets": [{"indicator": [[1]]}]}), "render/braille.yaml: print: alphabets: 1: needs an indicator and letters"),
    (changed(**{"print/alphabets": [{"letters": {}}]}), "render/braille.yaml: print: alphabets: 1: indicator: must be a list of cells, each a list of dot numbers from 1 to 6"),
    (changed(**{"print/subscripts": {"digits": {}}}), "render/braille.yaml: print: subscripts: indicator: must be a list of cells, each a list of dot numbers from 1 to 6"),
    (changed(**{"print/quotes": {'"': "x"}}), 'render/braille.yaml: print: quotes: ": needs open and close'),
    (changed(**{"print/quotes": {'"': {"open": [[1]]}}}), 'render/braille.yaml: print: quotes: ": close: must be a list of cells, each a list of dot numbers from 1 to 6'),
    (changed(**{"print/runs": [{"ranges": [["a"]], "say": "x"}]}), "render/braille.yaml: print: runs: 1: needs ranges, each a first and a last character, and say"),
    (changed(**{"print/runs": ["x"]}), "render/braille.yaml: print: runs: 1: needs ranges, each a first and a last character, and say"),
    (changed(**{"lect/break_marker": "dot"}), "render/braille.yaml: lect: break_marker: must be a list of cells, each a list of dot numbers from 1 to 6"),
    (changed(**{"lect/segment_markers": {"--": [[1]]}}), "render/braille.yaml: lect: segment_markers: each marker must be one character"),
    (changed(**{"lect/passage": {"open": [[1]], "close": [[2]], "from": "three"}}), "render/braille.yaml: lect: passage: from: must be a whole number"),
    (changed(**{"lect/capital": "loud"}), "render/braille.yaml: lect: capital: must be indicator or none"),
    (changed(**{"walk/indent": {"item": [0, 12]}}), "render/braille.yaml: walk: indent: item: must be two whole numbers smaller than the line"),
    (changed(**{"walk/indent": {"pre": 2}}), "render/braille.yaml: walk: indent: pre: must be two whole numbers smaller than the line"),
    (changed(**{"walk/centre": "all"}), "render/braille.yaml: walk: centre: must be a heading level"),
    (changed(cover=[{"level": 1}]), "render/braille.yaml: cover: 1: needs heading or text"),
    (changed(cover=["Fx"]), "render/braille.yaml: cover: 1: needs heading or text"),
])
def test_a_malformed_file_names_the_file_and_the_key(tmp_path, conf, message):
    """@AC-braille-2. The error names the file and the key at fault."""
    store, _ = make(tmp_path, conf)
    with pytest.raises(site.RenderError) as e:
        braille.load_config(store)
    assert str(e.value) == message


def test_a_file_with_little_said_loads(tmp_path):
    """@AC-braille-2 @AC-braille-11. Optional parts may be left out: a Unicode output needs no table and takes eight-dot cells."""
    conf = {"geometry": {"cells": 10, "lines": 3}, "output": {"encoding": "unicode"},
            "print": {"letters": {"q": [[1, 7]], "a": [[8]]}, "indicators": {}}, "lect": {}, "wording": WORDING}
    store, _ = make(tmp_path, conf)
    r = braille.Rules(braille.load_config(store), Orthography(["a", "q"], "", []))
    assert r.cells("qa") == br([[1, 7], [8]]) and r.round_trip("Qa") == (True, "qa")
    assert r.transcribe([{"text": "qa", "lect": True}, {"text": " Aq 1 ?"}]) == [[br([[1, 7], [8]]), br([[8], [1, 7]])]]
    pages = r.document([{"kind": "para", "segs": [{"text": "aq"}]}, {"kind": "heading", "segs": [{"text": "q"}]}])
    assert pages == [[BL * 2 + br([[8], [1, 7]]), "", br([[1, 7]])]]
    assert r.encode(pages) == BL * 2 + br([[8], [1, 7]]) + "\n\n" + br([[1, 7]]) + "\n"


# -- lect words --

def test_a_lect_word_is_written_grapheme_by_grapheme(tmp_path):
    """@AC-braille-3. A grapheme with a sign takes it, the others their letters, a marker its cells."""
    r = rules()
    assert r.cells("xa-qh") == L("xa") + HY + QH
    assert r.cells("a\u00b7xe") == L("a") + SYL + L("xe")
    assert r.cells("-qha") == HY + QH + L("a") and r.back(HY + QH + L("a")) == "-qha"
    assert r.cells("fx") is None and r.cells("-") is None and r.spelling("f") is None


def test_the_break_marker_has_no_cell_and_comes_back(tmp_path):
    """@AC-braille-4. The cells carry the difference, and the marker comes back where the key has it."""
    r = rules()
    assert r.cells("q.ha") == L("qha") and r.cells("qha") == QH + L("a")
    assert r.back(L("qha")) == "q.ha" and r.back(QH + L("a")) == "qha"
    assert r.round_trip("q.ha") == (True, "q.ha") and r.round_trip("qha") == (True, "qha")
    assert r.spelling("x.a") == "xa" and r.round_trip("x.a") == (True, "xa")
    assert r.round_trip("xaq-ha") == (True, "xaq-ha") and r.matcher.key("xaq-ha") == "xaq.ha"


def test_a_word_that_comes_back_as_another_fails(tmp_path):
    """@AC-braille-5. Two words with the same cells: the one with the break marker fails, and says what came back."""
    r = rules("lect/graphemes")
    assert r.cells("q.ha") == r.cells("qha") == L("qha")
    assert r.round_trip("q.ha") == (False, "qha") and r.round_trip("qha") == (True, "qha")
    assert r.back(NUM + L("a")) is None and r.round_trip("fx") == (False, None)
    marked = rules("lect/graphemes", **{"lect/break_marker": [[1, 2, 3, 4]]})
    assert marked.cells("q.ha") == L("q") + br([[1, 2, 3, 4]]) + L("ha")
    assert marked.round_trip("q.ha") == (True, "q.ha") and marked.round_trip("x.a") == (True, "xa")


def test_a_capital_in_a_lect_word(tmp_path):
    """@AC-braille-6. The capital indicator stands before the cell; the word comes back in lower case."""
    r = rules()
    assert r.cells("Qha-Xa") == CAP + QH + L("a") + HY + CAP + L("x") + L("a")
    assert r.round_trip("Qha-Xa") == (True, "qha-xa") and r.round_trip("q.Ha") == (True, "q.ha")
    plain = rules(**{"lect/capital": "none"})
    assert plain.cells("Qha") == QH + L("a") and plain.back(CAP + QH) is None


def test_the_lect_rules_must_cover_the_orthography(tmp_path):
    """@AC-braille-15. A grapheme or marker with no cells, or two with the same cells, stops the rules."""
    for conf, message in [
        (changed("print/letters/x"), "render/braille.yaml: lect: graphemes: 'x' has no cells"),
        (changed("lect/segment_markers/-"), "render/braille.yaml: lect: segment_markers: '-' has no cells"),
        (changed(**{"lect/graphemes": {"qh": [[2]]}}), "render/braille.yaml: lect: 'qh' and 'a' have the same cells"),
    ]:
        with pytest.raises(site.RenderError) as e:
            braille.Rules(conf, ORTH)
        assert str(e.value) == message


# -- text that is not lect material --

def test_text_in_the_print_code(tmp_path):
    """@AC-braille-7. Capitals, a word in capitals, numbers with a point, and a letter after a number."""
    r = rules()
    assert r.print_word("Ab") == CAP + L("ab") and r.print_word("AB") == CAP + CAP + L("ab")
    assert r.print_word("12.3,") == NUM + br([[2], [2, 3], [6], [1]]) + br([[1, 2]])
    assert r.print_word("1.") == NUM + br([[2], [6]])
    assert r.print_word("1a") == NUM + br([[2]]) + G1 + L("a") and r.print_word("1x") == NUM + br([[2]]) + L("x")
    assert r.print_word("a-1+1") == L("a") + HY + NUM + br([[2]]) + br([[4, 6]]) + NUM + br([[2]])
    one_case = rules("print/indicators/capital_word")
    assert one_case.print_word("AB") == CAP + L("a") + CAP + L("b")


def test_marks_alphabets_and_symbols(tmp_path):
    """@AC-braille-8. Modifiers, a second alphabet, subscripts, quotes, dropped characters and the three kinds of note."""
    r = rules()
    note = lambda *words: NO + BL.join(words) + NC  # noqa: E731
    assert r.print_word("\u00e1") == br([[1, 3]]) + L("a")
    assert r.print_word("A\u0301\u0323") == br([[1, 3]]) + CAP + L("a") + note(L("f") + L("x"), L("ot"))
    assert r.print_word("\u03bb\u039b") == br([[1, 3, 4]]) + L("a") + br([[1, 3, 4]]) + CAP + L("a")
    assert r.print_word("x\u2082a") == L("x") + br([[1, 3, 5]]) + NUM + br([[2, 3]]) + L("a")
    assert r.print_word('"a"') == br([[1, 2, 6]]) + L("a") + br([[1, 3, 6]])
    assert r.print_word("a`\u2605b") == L("ab")
    assert r.print_word("\u014b") == note(L("f") + L("x"), L("one"))
    assert r.print_word("a\u2160\u2161\u216bb") == L("a") + note(L("f") + L("x"), L("n")) + L("b")
    assert r.print_word("\u2213") == note(L("f") + L("x"), NUM + br([[2, 3], [2, 3], [2], [1]]))
    assert r.note("fx \u014b\u2160\u2213 a") == note(L("f") + L("x"), "", L("a"))
    silent = rules("print/unknown")
    assert silent.print_word("a\u2213") == L("a")


def test_lect_words_are_marked(tmp_path):
    """@AC-braille-9. One word takes the word indicator, a run the passage indicators, and a word outside the orthography neither."""
    r = rules()
    w = lambda t: {"text": t, "lect": True}  # noqa: E731
    report: dict = {}
    got = r.transcribe([{"text": "see "}, w("qha"), {"text": ", "}, w("xa"), {"text": "\u00a0"}, w("fx"), {"br": True},
                        {"text": "("}, w("xa"), {"text": " "}, w("a-xa"), {"text": " "}, w("qhe"), {"text": ") a1 "},
                        w("xa"), {"text": "a"}], report)
    assert got == [[L("see"), WORD + QH + L("a") + br([[1, 2]]), WORD + L("xa"), L("f") + L("x")],
                   [br([[3, 4]]) + OPEN + L("xa"), L("a") + HY + L("xa"), QH + L("e") + CLOSE + br([[3, 4, 5]]),
                    L("a") + NUM + br([[2]]),
                    WORD + L("xa") + L("a")]]
    assert report == {"outside": 1}
    one = rules(**{"lect/passage": {"open": [[4, 5, 6], [2]], "close": [[4, 5, 6], [3]], "from": 1}})
    assert one.transcribe([w("xa"), {"text": " a "}, w("xa"), {"text": " "}, w("xa")]) == \
        [[OPEN + L("xa") + CLOSE, L("a"), OPEN + L("xa"), L("xa") + CLOSE]]
    bare = rules("lect/passage", "lect/word")
    assert bare.transcribe([w("xa"), {"text": " "}, w("xa"), {"text": " "}, w("xa"), {}]) == [[L("xa")] * 3]
    failing: dict = {}
    assert rules("lect/graphemes").transcribe([w("q.ha"), {"text": " "}, w("q.ha")], failing) == [[WORD + L("qha")] * 2]
    assert failing == {"failures": ["q.ha", "q.ha"]}


# -- layout and the file --

def test_blocks_are_laid_out_on_pages(tmp_path):
    """@AC-braille-10. Centred and margin headings, indents, a split word, page breaks and the page length."""
    r = rules()
    t = lambda s: [{"text": s}]  # noqa: E731
    pages = r.layout([
        {"kind": "heading", "level": 1, "segs": t("ab")},
        {"kind": "para", "segs": t("ab ab ab ab ab")},
        {"kind": "heading", "level": 2, "segs": t("ba ba ba ba ba")},
        {"kind": "item", "segs": t("abababababababab a") + [{"br": True}] + t("b")},
        {"kind": "page"}, {"kind": "page"},
        {"kind": "heading", "level": 1, "segs": t("ab ab ab ab ab")},
        {"kind": "heading", "level": 1, "segs": t("`")},
        {"kind": "pre", "text": "a  b\n\nababababababab\n"},
        {"kind": "para", "segs": t("a") + [{"br": True}, {"br": True}] + t("b")},
    ])
    ab, ba = L("ab"), L("ba")
    assert pages == [
        [BL * 5 + ab, "", BL * 2 + BL.join([ab] * 3), BL.join([ab] * 2)],
        [BL.join([ba] * 4), BL * 2 + ba, ab * 6, BL * 2 + ab * 2 + BL + L("a")],
        [L("b")],
        [BL.join([ab] * 4), BL * 2 + ab, L("a") + BL + L("b"), ""],
        [ab * 6, BL + ab, BL * 2 + L("a"), L("b")],
    ]
    assert all(len(p) <= 4 and all(len(line) <= 12 for line in p) for p in pages)
    assert r.layout([{"kind": "para", "segs": t("ab " * 15 + "ab")}]) == [[BL * 2 + BL.join([ab] * 3)] + [BL.join([ab] * 4)] * 3,
                                                                         [ab]]
    assert r.layout([{"kind": "para", "segs": t("abababababab")}]) == [[BL * 2 + ab * 5, ab]]


def test_the_file_is_written_in_the_stores_encoding(tmp_path):
    """@AC-braille-11. BRF by the store's table, line end and page break; Unicode as the cells stand."""
    pages = [[BL * 2 + L("ab"), "", L("q")], [QH]]
    assert rules().encode(pages) == "  " + TABLE[2] + TABLE[6] + "\n\n" + TABLE[33] + "\n\f" + TABLE[63] + "\n"
    crlf = rules(**{"output/line_end": "\r\n", "output/page_break": "<fx>"})
    assert crlf.encode(pages).endswith(TABLE[33] + "\r\n<fx>" + TABLE[63] + "\r\n")
    assert rules(**{"output/encoding": "unicode"}).encode(pages) == BL * 2 + L("ab") + "\n\n" + L("q") + "\n\f" + QH + "\n"


def test_the_cover_page_comes_first(tmp_path):
    """@AC-braille-12. The cover's blocks, its braced words as lect words, then the page on a new page."""
    r = rules(cover=[{"heading": "Fx", "level": 1}, {"text": "See {qha} {xa a} on."}, {"heading": "ab"}])
    assert r.cover_blocks() == [
        {"kind": "heading", "level": 1, "segs": [{"text": "Fx"}]},
        {"kind": "para", "segs": [{"text": "See "}, {"text": "qha", "lect": True}, {"text": " "},
                                  {"text": "xa", "lect": True}, {"text": " "}, {"text": "a", "lect": True},
                                  {"text": " on."}]},
        {"kind": "heading", "level": 1, "segs": [{"text": "ab"}]}]
    pages = r.document([{"kind": "para", "segs": [{"text": "ab"}]}])
    assert pages == [[BL * 4 + CAP + L("f") + L("x"), "", BL * 2 + CAP + L("see") + BL + OPEN + QH + L("a"),
                      L("xa") + BL + L("a") + CLOSE + BL + L("on") + br([[6]])],
                     [BL * 5 + L("ab"), ""], [BL * 2 + L("ab")]]
    assert rules("cover").document([{"kind": "para", "segs": [{"text": "ab"}]}]) == [[BL * 2 + L("ab")]]


# -- the step that puts the control on the pages --

def test_mount_script_and_rules_on_reading_pages(tmp_path):
    """@AC-braille-13. Each allowed reading page gets one mount and the script; the rules are published for the browser."""
    store, out = make(tmp_path)
    rep = shell.ShellReport()
    braille.apply(store, out, rep)
    three = read(out, "sub/three.html")
    assert ('<!-- lectkit-braille --><div class="lectkit-braille" data-rules="../braille/rules.json" '
            'data-words="../assets/words.json" data-finder="../assets/lk_words.js"></div>'
            '<script src="../assets/lk_braille.js" defer></script><!-- /lectkit-braille -->\n</body>') in three
    published = json.loads(read(out, "braille/rules.json"))
    assert published == {k: v for k, v in RULES.items() if k != "pages"} and "pages" in RULES
    assert "LKBraille" in read(out, "assets/lk_braille.js") and ".lectkit-braille" in read(out, "assets/lk_braille.css")
    assert rep.did == [("braille", "2 page(s)")]
    assert +rep.counts == {"braille: pages with the control": 2, "braille: collection pages": 1}


def test_skipped_pages_a_second_run_and_a_collection(tmp_path):
    """@AC-braille-14. Skipped pages and fragments keep their bytes, a second run adds nothing, a collection page says so."""
    store, out = make(tmp_path)
    before = {rel: read(out, rel) for rel in ("skipped.html", "sub/fragment.html")}
    braille.apply(store, out, shell.ShellReport())
    first = read(out, "one.html")
    braille.apply(store, out, shell.ShellReport())
    assert {rel: read(out, rel) for rel in before} == before
    assert read(out, "one.html") == first and first.count("lectkit-braille -->") == 2
    assert 'data-finder="assets/lk_words.js" data-links="sub/*.html" data-label="Fx &lt;all&gt;"></div>' in first
    assert "data-links" not in read(out, "sub/three.html")


def test_the_step_holds_the_rules_to_the_sites_orthography(tmp_path):
    """@AC-braille-15. With the site's word tables there, rules that don't cover them stop the step; without them it goes on."""
    more = json.loads(json.dumps(TABLES))
    more["orthography"]["graphemes"].append("z")
    store, out = make(tmp_path, tables=more)
    with pytest.raises(site.RenderError) as e:
        braille.apply(store, out, shell.ShellReport())
    assert str(e.value) == "render/braille.yaml: lect: graphemes: 'z' has no cells"
    assert not (out / "braille").exists()
    for bad in ("{not json", '{"orthography": {"graphemes": 3}}', '["x"]'):
        store, out = make(tmp_path / str(len(bad)), tables=bad)
        with pytest.raises(site.RenderError) as e:
            braille.apply(store, out, shell.ShellReport())
        assert str(e.value) == "assets/words.json isn't the word tables the kit writes"
    store, out = make(tmp_path / "none", tables=None)
    rep = shell.ShellReport()
    braille.apply(store, out, rep)
    assert rep.did == [("braille", "2 page(s)")]


# -- the check --

def page(*parts: str) -> str:
    return PAGE.format(t="fx", body="<p>" + " ".join(parts) + "</p>")


def found(store: Path) -> list[tuple[str, str, str]]:
    return [(f.level, f.path, f.message) for f in braille.check(store)]


def test_the_check_reports_forms_that_dont_survive(tmp_path):
    """@AC-braille-16. A page with words that come back changed is an error with a count; a clean page isn't reported."""
    pages = {"a.html": page(lect("q.ha, qha and Q.ha", "q\u00b7ha qha _ q\u00b7ha"), lect("xa", "xa", "code")),
             "sub/b.html": page(lect("xa-qh", "xa\u00b7qh"), lect("a &amp; e", "a e"))}
    store, _ = make(tmp_path, changed("lect/graphemes"), pages)
    assert found(store) == [("ERROR", "a.html", "2 tagged form(s) don't survive braille and back")]
    assert not any("q" in m for _, _, m in found(store))
    store, _ = make(tmp_path / "good", RULES, pages)
    assert found(store) == []


def test_the_check_says_when_it_had_nothing_to_check(tmp_path):
    """@AC-braille-17. No tagged word, or no words file, is one warning; nothing rendered is an error to the caller."""
    store, _ = make(tmp_path, RULES, {"a.html": page("plain"), "b.html": page(lect("and", "_"))})
    assert found(store) == [("WARN", "render/braille.yaml", "no tagged form was checked in 3 page(s)")]
    store, _ = make(tmp_path / "bare", RULES, {"a.html": page(lect("xa", "xa"))}, tables=None)
    assert found(store) == [("WARN", "assets/words.json", "isn't there, so no tagged form was checked in 2 page(s)")]
    empty = tmp_path / "empty"
    (empty / "render").mkdir(parents=True)
    (empty / "render/braille.yaml").write_text(yaml.safe_dump(RULES, allow_unicode=True), encoding="utf-8")
    with pytest.raises(site.RenderError) as e:
        braille.check(empty)
    assert str(e.value) == "nothing is rendered yet"


def test_the_check_counts_what_it_cant_read_as_tagged(tmp_path):
    """@AC-braille-18. Entries that don't number the words, and tagged words outside the orthography, are warnings with counts."""
    pages = {"a.html": page(lect("xa xa", "xa"), lect("fx xa", "fx xa"), lect("fa", "fa"))}
    store, _ = make(tmp_path, RULES, pages)
    assert found(store) == [("WARN", "a.html", "2 tagged word(s) aren't in the orthography"),
                            ("WARN", "a.html", "1 tagged element(s) whose entries don't match their words")]


# -- the browser's engine --

WORDS = ["qha", "q.ha", "Qha-Xa", "xa-qh", "a\u00b7xe", "x.a", "fx", "-", "xaq-ha", "\u00e1q.h\u00c9"]
BLOCKS = [
    {"kind": "heading", "level": 1, "segs": [{"text": "Ab"}]},
    {"kind": "para", "segs": [{"text": "See "}, {"text": "qha", "lect": True}, {"text": ", 12.3 1a AB "},
                              {"text": "fx", "lect": True}, {"br": True}, {"text": "("},
                              {"text": "xa", "lect": True}, {"text": " "}, {"text": "q.ha", "lect": True},
                              {"text": "\u00a0"}, {"text": "Qhe", "lect": True}, {"text": ') "a" \u00e1\u0323 \u03bb x\u2082'}]},
    {"kind": "heading", "level": 2, "segs": [{"text": "ba ba ba ba ba ba"}]},
    {"kind": "item", "segs": [{"text": "abababababababab \u014b \u2160\u2161 \u2213 `\u2605"}]},
    {"kind": "page"},
    {"kind": "pre", "text": "a  b\n\nababababababab\n"},
    {"kind": "heading", "level": 1, "segs": [{"text": "`"}]},
    {"kind": "para", "segs": [{"text": "ab " * 20}]},
]


@needs_node
@pytest.mark.parametrize("conf", [RULES, changed("lect/graphemes", **{"lect/break_marker": [[1, 2, 3, 4]]}),
                                  changed("lect/graphemes", "cover", "print/unknown", "lect/passage", "lect/word",
                                          **{"lect/capital": "none", "output/encoding": "unicode"})])
def test_the_browsers_engine_writes_what_the_reference_writes(tmp_path, conf):
    """@AC-braille-19. Cells, back-translations, verdicts and the encoded file are the same in both engines."""
    r = braille.Rules(conf, ORTH)
    report: dict = {}
    pages = r.document(BLOCKS, report)
    want_words = []
    for w in WORDS:
        cells = r.cells(w)
        ok, came = r.round_trip(w)
        want_words.append({"cells": cells, "spelling": r.spelling(w), "back": None if cells is None else r.back(cells),
                           "ok": ok, "came": came})
    got = run(tmp_path, [["engine"], ["words", WORDS], ["document", BLOCKS], ["cover"], ["back", NUM],
                         ["print", "A\u0301b 1a"]], conf=conf)
    assert got[1] == want_words
    assert got[2] == {"pages": pages, "text": r.encode(pages), "report": report}
    assert got[3] == r.cover_blocks() and got[4] is None and got[5] == r.print_word("A\u0301b 1a")


WALK = ('<main><h1>Fx title</h1><div class="lectkit-braille" data-rules="braille/rules.json" data-words="assets/words.json" '
        'data-finder="assets/lk_words.js"></div><nav>never</nav><p class="fx-skip">never</p><script>never()</script>'
        '<p hidden>never</p>loose <em>text</em> ' + lect("xa", "xa") + '<br>more'
        '<p>See ' + lect("(qha) and", "qha _") + ' <b>now<br>then</b> ' + lect("xa xa", "xa") + '</p>'
        '<ul><li>one</li><li><p>two</p><p>three</p></li></ul><hr><pre>a  b\n</pre>'
        '<table><thead><tr><th>Fx a</th><th></th></tr></thead><tbody><tr><td>x</td><td>' + lect("xa", "xa")
        + '</td></tr></tbody></table><table><tr><td>plain</td><td>cells</td></tr><tr></tr></table>'
        '<section><h2>Sub</h2></section><div>last</div></main>')


@needs_node
def test_the_browser_walks_a_page_into_blocks(tmp_path):
    """@AC-braille-20. Headings, paragraphs, items, preformatted text and table rows in order, lect words marked, skipped elements left out."""
    got = run(tmp_path, [["engine"], ["blocks", "main"]], WALK)
    t = lambda s: {"text": s}  # noqa: E731
    w = lambda s: {"text": s, "lect": True}  # noqa: E731
    assert got[1]["blocks"] == [
        {"kind": "heading", "level": 1, "segs": [t("Fx title")]},
        {"kind": "para", "segs": [t("loose "), t("text"), t(" "), t(""), w("xa"), t(""), {"br": True}, t("more")]},
        {"kind": "para", "segs": [t("See "), t("("), w("qha"), t(") and"), t(" "), t("now"), {"br": True}, t("then"),
                                  t(" "), t("xa xa")]},
        {"kind": "item", "segs": [t("one")]},
        {"kind": "para", "segs": [t("two")]}, {"kind": "para", "segs": [t("three")]},
        {"kind": "pre", "text": "a  b\n"},
        {"kind": "item", "segs": [t("Fx a"), t(": "), t("x"), t("; "), t(""), w("xa"), t("")]},
        {"kind": "item", "segs": [t("plain"), t("; "), t("cells")]},
        {"kind": "heading", "level": 2, "segs": [t("Sub")]},
        {"kind": "para", "segs": [t("last")]}]
    assert got[1]["report"] == {"uneven": 1}


@needs_node
def test_the_browser_refuses_a_file_in_which_a_word_changed(tmp_path):
    """@AC-braille-21. A failing word is listed and no file is made; with every word surviving the file is there."""
    body = "<main><p>" + lect("q.ha xa", "q\u00b7ha xa") + " " + lect("a fx", "a") + " " + lect("fx", "fx") + "</p></main>"
    bad = run(tmp_path, [["engine"], ["build", "main"]], body, conf=changed("lect/graphemes"))[1]
    assert bad == {"brf": None, "pages": 2, "failures": ["q.ha"], "outside": 1, "uneven": 1}
    good = run(tmp_path, [["engine"], ["build", "main"]], body)[1]
    r = rules()
    pages = r.document([{"kind": "para", "segs": [{"text": "q.ha", "lect": True}, {"text": " "},
                                                  {"text": "xa", "lect": True}, {"text": " a fx fx"}]}])
    assert good == {"brf": r.encode(pages), "pages": 2, "failures": [], "outside": 1, "uneven": 1}


SITE = {"braille/rules.json": braille.browser_rules(RULES), "assets/words.json": TABLES}
CHAPTER = "<html><head><title>x</title></head><body><nav>never</nav><main><h1>{t}</h1><p>{body}</p></main></body></html>"


@needs_node
def test_the_control_saves_a_page_and_a_collection(tmp_path):
    """@AC-braille-21 @AC-braille-13. The control's labels are the store's; a page and a collection are saved as files, with the store's status."""
    body = (WALK.replace('data-finder="assets/lk_words.js"', 'data-finder="assets/lk_words.js" data-links="sub/*.html" data-label="Fx all"')
            .replace("<div>last</div>", '<div><a href="sub/a.html#x">a</a> <a href="sub/a.html">again</a> '
                                        '<a href="sub/b.html">b</a> <a href="other.html">o</a> <a href="sub/c.txt">c</a> <a href="sub/dxhtml">d</a></div>'))
    files = dict(SITE, **{"sub/a.html": CHAPTER.format(t="A", body="ab " + lect("xa", "xa")),
                          "sub/b.html": CHAPTER.format(t="B", body="ba")})
    got = run(tmp_path, [["boot"], ["snapshot"], ["ready"], ["snapshot"],
                         ["press", ".lectkit-braille-button", 0], ["snapshot"],
                         ["press", ".lectkit-braille-button", 1], ["flush", 1], ["snapshot"], ["flush", 30], ["snapshot"],
                         ["call", "cells", "qha"], ["call", "back", QH], ["call", "roundTrip", "q.ha"],
                         ["call", "build", "@root", "h1"]],
              body, files=files, title="Fx Title 1!", script_src="assets/lk_braille.js", slow=True)
    early, ready, one, busy, all_ = got[1], got[3], got[5], got[8], got[10]
    assert got[0] is True and early["buttons"] == [] and early["api"] == ["back", "build", "cells", "ready", "roundTrip"]
    assert early["links"] == ["assets/lk_braille.css"]
    assert got[2] is True and ready["buttons"] == [{"text": "Fx page", "disabled": False}, {"text": "Fx all", "disabled": False}]
    assert ready["mount_after"] == "H1" and ready["mount_in"] == "MAIN" and ready["live"] == "polite"
    assert ready["fetched"] == ["braille/rules.json", "assets/words.json"]
    r = rules()
    walked = run(tmp_path, [["engine"], ["blocks", "main"]], body)[1]["blocks"]
    whole = r.document(walked)
    assert one["status"] == f"Fx {len(whole)} pages" and [s["name"] for s in one["saved"]] == ["fx-title-1.fx"]
    assert one["saved"][0]["text"] == r.encode(whole) and len(whole) > 2
    assert busy["buttons"][1]["disabled"] is True and busy["status"] == "Fx 2 of 2"
    assert all_["buttons"][1]["disabled"] is False and all_["status"] == "Fx 3 pages"
    assert all_["fetched"][2:] == ["sub/a.html", "sub/b.html"] and all_["saved"][1]["name"] == "fx-title-1-all.fx"
    want = r.document([{"kind": "heading", "level": 1, "segs": [{"text": "A"}]},
                       {"kind": "para", "segs": [{"text": "ab "}, {"text": "xa", "lect": True}]}, {"kind": "page"},
                       {"kind": "heading", "level": 1, "segs": [{"text": "B"}]}, {"kind": "para", "segs": [{"text": "ba"}]}])
    assert all_["saved"][1]["text"] == r.encode(want)
    assert got[11] == QH + L("a") and got[12] == "qh" and got[13] == {"ok": True, "back": "q.ha"}
    assert got[14]["pages"] == 2 and got[14]["failures"] == []


@needs_node
def test_the_control_says_what_went_wrong(tmp_path):
    """@AC-braille-21. A failing word, a page that can't be fetched and a collection with no links each show the store's wording, and nothing is saved."""
    mount = '<div class="lectkit-braille" data-rules="braille/rules.json" data-words="assets/words.json" data-finder="assets/lk_words.js"{more}></div>'
    failing = dict(SITE, **{"braille/rules.json": braille.browser_rules(changed("lect/graphemes", "walk/place", "walk/root"))})
    body = "<p>" + lect("q.ha", "q\u00b7ha") + '</p><a href="sub/gone.html">x</a>' + mount.format(more=' data-links="sub/*"')
    got = run(tmp_path, [["boot"], ["ready"], ["press", ".lectkit-braille-button", 0], ["snapshot"],
                         ["press", ".lectkit-braille-button", 1], ["flush", 20], ["snapshot"]], body, files=failing, finder_on_page=True)
    assert got[3]["status"] == "Fx 1 failed" and got[3]["saved"] == []
    assert got[3]["buttons"][1]["text"] == "Fx collection" and got[3]["mount_in"] == "BODY" and got[3]["mount_after"] is None
    assert got[6]["status"] == "Fx error sub/gone.html" and got[6]["saved"] == [] and got[6]["buttons"][1]["disabled"] is False
    none = run(tmp_path, [["boot"], ["ready"], ["press", ".lectkit-braille-button", 1], ["flush"], ["snapshot"]],
               "<p>x</p>" + mount.format(more=' data-links="sub/*"'), files=SITE)
    assert none[4]["status"] == "Fx nothing" and none[4]["saved"] == []


@needs_node
@pytest.mark.parametrize("files, job", [({"assets/words.json": TABLES}, {}), (SITE, {"finder": "fails"}),
                                        (SITE, {"finder": "empty"})])
def test_no_rules_or_no_finder_means_no_control(tmp_path, files, job):
    """@AC-braille-21. Without the rules, the tables or the word finder there is no control, and nothing is transcribed."""
    body = '<div class="lectkit-braille" data-rules="braille/rules.json" data-words="assets/words.json" data-finder="assets/lk_words.js"></div>'
    got = run(tmp_path, [["boot"], ["ready"], ["snapshot"], ["call", "cells", "qha"], ["call", "back", "x"],
                         ["call", "roundTrip", "qha"], ["call", "build"]], body, files=files, **job)
    assert got[1] is False and got[2]["buttons"] == [] and got[2]["status"] is None
    assert got[3:] == [None, None, {"ok": False, "back": None}, None]
    assert run(tmp_path, [["boot"], ["snapshot"], ["fill", "{a} {b}", {"a": 1}]], "<p>x</p>")[1:] == \
        [{**got[2], "fetched": [], "mount_in": None, "api": None}, "1 {b}"]


@needs_node
def test_a_page_of_parts_offers_each_part(tmp_path):
    """@AC-braille-22. Each part has its own button and file; the page has none for the whole, and keeps its collection."""
    conf = changed(**{"walk/parts": {"each": ["section.fx-part", ".fx-part"], "place": ["h2"]},
                      "wording/part": "Fx part", "wording/part_file": "{id}-{title}.fx"})
    body = ('<main><h1>Fx title</h1><div class="lectkit-braille" data-rules="braille/rules.json" data-words="assets/words.json" '
            'data-finder="assets/lk_words.js" data-links="sub/*.html" data-label="Fx all"></div>'
            '<section class="fx-part" id="Fx One"><h2>One</h2><p>ab</p></section>'
            '<section class="fx-part" id="fx-two"><p>ba</p></section></main>')
    files = {"braille/rules.json": braille.browser_rules(conf), "assets/words.json": TABLES}
    got = run(tmp_path, [["boot"], ["ready"], ["snapshot"], ["press", ".lectkit-braille-part", 1], ["snapshot"]],
              body, conf, files=files, title="Fx T", script_src="assets/lk_braille.js")
    ready, one = got[2], got[4]
    assert [b["text"] for b in ready["buttons"]] == ["Fx all", "Fx part", "Fx part"]
    assert [s["name"] for s in one["saved"]] == ["fx-two-fx-t.fx"]
    r = braille.Rules(conf, ORTH)
    assert one["saved"][0]["text"] == r.encode(r.document([{"kind": "para", "segs": [{"text": "ba"}]}]))
    where = run(tmp_path, [["boot"], ["ready"], ["where", ".lectkit-braille-part"]], body, conf, files=files,
                script_src="assets/lk_braille.js")[2]
    assert where == [["H2", "SECTION"], [None, "SECTION"]]


@pytest.mark.parametrize("conf, message", [
    (changed(**{"walk/parts": {"each": ["section"]}}), "render/braille.yaml: wording: part: is needed where the walk has parts"),
    (changed(**{"walk/parts": {"each": ["section"]}, "wording/part": "Fx"}),
     "render/braille.yaml: wording: part_file: is needed where the walk has parts"),
    (changed(**{"walk/parts": {"place": ["h2"]}}), "render/braille.yaml: walk: parts: each: must be a list of selectors"),
    (changed(**{"walk/parts": {"each": ["section"], "place": "h2"}}), "render/braille.yaml: walk: parts: place: must be a list of selectors"),
    (changed(**{"walk/parts": ["section"]}), "render/braille.yaml: walk: parts: each: must be a list of selectors"),
])
def test_parts_need_their_wording(tmp_path, conf, message):
    """@AC-braille-22. Parts with no label or file name, or selectors that aren't a list, are an error naming the key."""
    store, _ = make(tmp_path, conf)
    with pytest.raises(site.RenderError) as e:
        braille.load_config(store)
    assert str(e.value) == message
    ok = changed(**{"walk/parts": {"each": ["section"]}, "wording/part": "Fx", "wording/part_file": "{id}.fx"})
    store, _ = make(tmp_path / "ok", ok)
    assert braille.load_config(store)["walk"]["parts"] == {"each": ["section"]}
