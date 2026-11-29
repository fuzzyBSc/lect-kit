"""Tests for lectkit.hgrep, on the Japanese demo and abstract fixtures."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import hgrep  # noqa: E402

DEMO = ROOT / "examples" / "demo" / "japanese" / "paradigm"

FX_ORTH = """\
graphemes: [{grapheme: a}, {grapheme: b}, {grapheme: ab}]
break_marker: "."
fold: {case: true, marks: true}
"""
FX_REG = """\
grapheme_rules:
  - {id: ab_x, historical: [x], modern: [ab]}
  - {id: a_y, historical: [y], modern: [a]}
"""


@pytest.fixture
def jp(tmp_path, monkeypatch):
    """A project holding the demo paradigm, with files written under corpus/."""
    shutil.copytree(DEMO, tmp_path / "paradigm")
    monkeypatch.chdir(tmp_path)

    def write(rel: str, text: str) -> Path:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p
    return write


@pytest.fixture
def fx(tmp_path, monkeypatch):
    (tmp_path / "paradigm").mkdir()
    (tmp_path / "paradigm" / "orthography.yaml").write_text(FX_ORTH, encoding="utf-8")
    (tmp_path / "paradigm" / "historical_spelling_fx.yaml").write_text(FX_REG, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run(capsys, *argv):
    code = hgrep.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_a_grapheme_rule_finds_a_historical_spelling(jp, capsys):
    """@AC-hgrep-1"""
    jp("corpus/kyukana1905/a.md", "いふ\n")
    code, out, _ = run(capsys, "いう", "corpus/kyukana1905")
    assert code == 0 and "いふ" in out


def test_the_modern_spelling_is_still_found(jp, capsys):
    """@AC-hgrep-2"""
    jp("corpus/kyukana1905/a.md", "いう\n")
    assert "いう" in run(capsys, "いう", "corpus/kyukana1905")[1]


def test_a_rule_can_map_a_sequence(jp, capsys):
    """@AC-hgrep-3"""
    jp("corpus/kyukana1905/a.md", "けふ\n")
    assert "けふ" in run(capsys, "きょう", "corpus/kyukana1905")[1]


def test_a_word_list_row_finds_what_the_rules_dont_build(jp, capsys):
    """@AC-hgrep-4"""
    jp("corpus/kyukana1905/a.md", "てふてふ\n")
    assert "てふてふ" in run(capsys, "ちょうちょう", "corpus/kyukana1905")[1]


def test_graphemes_come_from_the_orthography_longest_first(jp, capsys):
    """@AC-hgrep-5"""
    orth = hgrep.load_paradigm({"": Path("paradigm")}).orthography
    assert orth.tokenize("きょう") == ("きょ", "う")
    jp("corpus/kyukana1905/a.md", "\n")
    _, _, err = run(capsys, "--show-regex", "きょう", "corpus/kyukana1905")
    assert "(?:きょ)" in err and "けふ" in err


def test_a_break_marker_splits_a_would_be_digraph(fx, capsys):
    """@AC-hgrep-6"""
    (fx / "t.md").write_text("\n", encoding="utf-8")
    _, _, err = run(capsys, "--show-regex", "a.b", "t.md")
    assert "y" in err and "x" not in err
    _, _, err = run(capsys, "--show-regex", "ab", "t.md")
    assert "x" in err


def test_a_segment_marker_may_sit_between_graphemes(jp, capsys):
    """@AC-hgrep-7"""
    jp("corpus/kyukana1905/a.md", "い-ふ\n")
    assert "い-ふ" in run(capsys, "いう", "corpus/kyukana1905")[1]
    assert run(capsys, "--separator", "", "いう", "corpus/kyukana1905")[0] == 1


def test_folding_follows_the_orthography(fx, capsys):
    """@AC-hgrep-8"""
    (fx / "t.md").write_text("ā\n", encoding="utf-8")
    assert run(capsys, "a", "t.md")[0] == 0
    assert run(capsys, "--keep-diacritics", "a", "t.md")[0] == 1
    (fx / "c.md").write_text("A\n", encoding="utf-8")
    assert run(capsys, "a", "c.md")[0] == 0
    assert run(capsys, "-s", "a", "c.md")[0] == 1


def test_kana_voicing_marks_are_not_folded(jp, capsys):
    """@AC-hgrep-8"""
    jp("corpus/notes/a.md", "がう\n")
    code, out, _ = run(capsys, "かう", "corpus/notes")
    assert code == 1 and out == ""


def test_each_file_is_searched_with_its_folders_register(jp, capsys):
    """@AC-hgrep-9"""
    shutil.copy("paradigm/historical_spelling_kyukana.yaml",
                "paradigm/historical_spelling_kyukana1946.yaml")
    for d in ("kyukana1905", "kyukana1946", "notes"):
        jp(f"corpus/{d}/a.md", "いふ\n")
    _, out, _ = run(capsys, "-l", "--show-system", "いう", "corpus")
    assert "[kyukana] corpus/kyukana1905/a.md" in out
    assert "[kyukana1946] corpus/kyukana1946/a.md" in out
    assert "[ALL] corpus/notes/a.md" in out


def test_a_forced_register_overrides_the_folder(jp, capsys):
    """@AC-hgrep-10"""
    jp("corpus/notes/a.md", "いふ\n")
    _, out, _ = run(capsys, "--system", "kyukana", "--show-system", "いう", "corpus/notes")
    assert "[kyukana]" in out and "いふ" in out
    assert "いふ" in run(capsys, "--system", "all", "いう", "corpus/notes")[1]
    with pytest.raises(SystemExit):
        hgrep.main(["--system", "nosuch", "いう", "corpus/notes"])
    assert "--list-systems" in capsys.readouterr().err


TIERS = """\
register: 1
tiers:
  - {id: jp-open, name: Open, sees: [], store: {path: stores/jp-open, remote: allowed}}
  - {id: jp-a, name: A, sees: [jp-open], store: {path: stores/jp-a, remote: allowed}}
"""


def test_a_higher_tiers_rules_are_used_only_for_that_tier(tmp_path, monkeypatch, capsys):
    """@AC-hgrep-11"""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "tiers.yaml").write_text(TIERS, encoding="utf-8")
    shutil.copytree(DEMO, tmp_path / "stores/jp-open/paradigm")
    a = tmp_path / "stores/jp-a/paradigm"
    a.mkdir(parents=True)
    (a / "historical_spelling_kyukana.yaml").write_text(
        "grapheme_correspondences:\n  - {id: we_to_e, historical: [ゑ], modern: [え]}\n",
        encoding="utf-8")
    c = tmp_path / "corpus/kyukana1905"
    c.mkdir(parents=True)
    (c / "a.md").write_text("こゑ\n", encoding="utf-8")
    assert "こゑ" in run(capsys, "--tiers", "tiers.yaml", "--as", "jp-a", "こえ", "corpus")[1]
    assert run(capsys, "--tiers", "tiers.yaml", "--as", "jp-open", "こえ", "corpus")[0] == 1
    assert run(capsys, "--tiers", "tiers.yaml", "こえ", "corpus")[0] == 2
    assert run(capsys, "--tiers", "tiers.yaml", "--as", "jp-z", "こえ", "corpus")[0] == 2
    (tmp_path / "bad.yaml").write_text("register: 1\ntiers:\n  - {id: x}\n", encoding="utf-8")
    assert run(capsys, "--tiers", "bad.yaml", "--as", "x", "こえ", "corpus")[0] == 2


def test_only_declared_fields_are_read(fx, capsys):
    """@AC-hgrep-12"""
    (fx / "paradigm/historical_spelling_old.yaml").write_text(
        "grapheme_rules:\n  - {id: r1, from: q, to: a}\n  - not a rule\n"
        "  - {id: r2, historical: [q], modern: null}\n", encoding="utf-8")
    (fx / "t.md").write_text("q\n", encoding="utf-8")
    code, _, err = run(capsys, "--system", "old", "a", "t.md")
    assert code == 1 and "old" in err and "r1" in err and "r2" not in err


def test_a_malformed_register_does_not_stop_the_search(fx, capsys):
    """@AC-hgrep-13"""
    (fx / "paradigm/historical_spelling_bad.yaml").write_text("a: [\n", encoding="utf-8")
    (fx / "t.md").write_text("y\n", encoding="utf-8")
    code, out, err = run(capsys, "a", "t.md")
    assert code == 0 and "y" in out and "historical_spelling_bad.yaml" in err


def test_without_an_orthography_the_tool_refuses(tmp_path, monkeypatch, capsys):
    """@AC-hgrep-14"""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "paradigm").mkdir()
    (tmp_path / "paradigm/historical_spelling_fx.yaml").write_text(FX_REG, encoding="utf-8")
    code, _, err = run(capsys, "a")
    assert code == 2 and "orthography.yaml" in err
    (tmp_path / "paradigm/orthography.yaml").write_text("graphemes: [{kind: vowel}]\n", encoding="utf-8")
    assert run(capsys, "a")[0] == 2
    (tmp_path / "paradigm/orthography.yaml").write_text("x: 1\n", encoding="utf-8")
    assert run(capsys, "a")[0] == 2
    (tmp_path / "paradigm/orthography.yaml").write_text("a: [\n", encoding="utf-8")
    assert run(capsys, "a")[0] == 2


def test_output_and_exit_status_follow_grep(jp, capsys):
    """@AC-hgrep-15"""
    jp("corpus/kyukana1905/a.md", "x\ny\nいふ\nz\n")
    jp("corpus/kyukana1905/b.md", "x\n")
    jp("corpus/kyukana1905/skip.bin", "いふ\n")
    d = "corpus/kyukana1905"
    assert "a.md:3:いふ" in run(capsys, "-n", "いう", d)[1]
    out = run(capsys, "-c", "いう", d)[1]
    assert "a.md:1" in out and "b.md:0" in out
    out = run(capsys, "-l", "いう", d)[1]
    assert "a.md" in out and "b.md" not in out
    out = run(capsys, "-L", "いう", d)[1]
    assert "b.md" in out and "a.md" not in out
    assert run(capsys, "-o", "-h", "いう", d)[1].strip() == "いふ"
    assert run(capsys, "-C", "1", "-h", "いう", d)[1].splitlines() == ["y", "いふ", "z"]
    assert run(capsys, "いう", f"{d}/a.md")[1].strip() == "いふ"
    assert run(capsys, "--include", "*.bin", "-l", "いう", d)[1].strip().endswith("skip.bin")
    assert run(capsys, "--exclude", "a.md", "いう", d)[0] == 1
    assert run(capsys, "--no-recursive", "いう", d)[0] == 1
    assert run(capsys, "いう", "corpus/nosuch")[0] == 1
    assert run(capsys, "ないもの", d)[0] == 1
    with pytest.raises(SystemExit):
        hgrep.main([])


def test_context_groups_are_separated(jp, capsys):
    """@AC-hgrep-15"""
    jp("corpus/kyukana1905/a.md", "いふ\nx\ny\nz\nいふ\nいふ\n")
    out = run(capsys, "-A", "0", "-B", "1", "-h", "いう", "corpus/kyukana1905")[1]
    assert out.splitlines() == ["いふ", "--", "z", "いふ", "いふ"]


def test_whole_word_matching(jp, capsys):
    """@AC-hgrep-16"""
    jp("corpus/kyukana1905/a.md", "いふ。\nいふこと\n")
    assert run(capsys, "-w", "-h", "いう", "corpus/kyukana1905")[1].splitlines() == ["いふ。"]


def test_the_registers_can_be_listed(jp, capsys):
    """@AC-hgrep-17"""
    out = run(capsys, "--list-systems")[1]
    assert out.splitlines()[0].startswith("kyukana") and "word-list forms" in out
    assert out.splitlines()[-1].startswith("ALL")


def test_the_script_runs(jp):
    """@AC-hgrep-1"""
    jp("corpus/kyukana1905/a.md", "いふ\n")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "hgrep.py"), "いう", "corpus"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and "いふ" in r.stdout


def test_a_marker_at_a_rule_edge_marks_a_position(jp, capsys):
    """@AC-hgrep-18"""
    Path("paradigm/historical_spelling_edge.yaml").write_text(
        'grapheme_rules:\n  - {id: e1, historical: ["-ふ"], modern: ["-う"]}\n', encoding="utf-8")
    jp("corpus/notes/a.md", "いふ\n")
    assert "いふ" in run(capsys, "--system", "edge", "いう", "corpus/notes")[1]


def test_a_register_can_name_its_own_spelling_column(fx, capsys):
    """@AC-hgrep-19"""
    reg = fx / "paradigm" / "historical_spelling_fxown.yaml"
    reg.write_text("source: {spelling_field: fx-as-written}\n"
                   "word_list:\n  - {fx-as-written: [qwz], modern: [ab]}\n", encoding="utf-8")
    (fx / "t.md").write_text("qwz\n", encoding="utf-8")
    code, out, _ = run(capsys, "ab", "t.md")
    assert code == 0 and "qwz" in out
