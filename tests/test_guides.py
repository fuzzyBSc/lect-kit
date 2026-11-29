"""Tests for lectkit.guides, on made-up block kinds and abstract labels."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import guides  # noqa: E402

F = "```"


def test_frontmatter_is_data():
    """@AC-guides-1. Frontmatter is a mapping and the body starts after it."""
    g = guides.parse("---\nheadword: stemA\nlanguage: {fx1: confirmed}\n---\n\n# stemA\n", "g.md")
    assert g.frontmatter == {"headword": "stemA", "language": {"fx1": "confirmed"}}
    assert g.body == "\n# stemA\n" and g.body_line == 5 and g.problems == []


def test_no_frontmatter():
    """@AC-guides-2. No frontmatter, or an unclosed or broken one, leaves it empty."""
    g = guides.parse("# stemA\ntext\n")
    assert g.frontmatter == {} and g.body == "# stemA\ntext\n" and g.problems == []
    g = guides.parse("---\nheadword: stemA\n# never closed\n")
    assert g.frontmatter == {} and g.body.startswith("---") and g.problems[0][0] == 1
    g = guides.parse("---\nheadword: [\n---\nbody\n")
    assert g.frontmatter == {} and g.body == "body\n" and "valid YAML" in g.problems[0][1]
    assert guides.parse("---\n- a\n---\nbody\n").frontmatter == {}


def test_block_is_data_with_its_line():
    """@AC-guides-3. A fenced block with a kind is read as a mapping, with the fence's file line."""
    g = guides.parse(f"---\nheadword: stemA\n---\ntext\n{F}fx-example\ntext: stemA sfx\nscene: 3\n{F}\n")
    assert [(b.kind, b.line, b.data) for b in g.blocks] == \
        [("fx-example", 5, {"text": "stemA sfx", "scene": 3})]
    assert g.blocks[0].items == [{"text": "stemA sfx", "scene": 3}]
    assert g.of_kind("fx-example") == g.blocks and g.of_kind("fx-other") == []


def test_block_list_items():
    """@AC-guides-4. A block holding a list gives its entries as items."""
    g = guides.parse(f"{F}fx-example\n- {{text: one}}\n- {{text: two}}\n{F}\n")
    assert g.blocks[0].items == [{"text": "one"}, {"text": "two"}]


def test_plain_fence_is_code():
    """@AC-guides-5. A fence with no kind holds code, and a fence line inside it doesn't open a block."""
    g = guides.parse(f"{F}\ntext: stemA\n{F}fx-example\nstill: code\n{F}\nafter [[stemA]]\n")
    assert g.blocks == [] and g.problems == []
    assert [x.target for x in g.links] == ["stemA"]


def test_bad_block_is_a_problem():
    """@AC-guides-6. Invalid YAML or a bare word in a block is recorded with its line."""
    g = guides.parse(f"one\n{F}fx-example\ntext: [\n{F}\ntwo\n{F}fx-example\njustaword\n{F}\n")
    assert g.blocks == []
    assert g.problems == [(2, "the fx-example block isn't valid YAML"),
                          (6, "the fx-example block holds no mapping or list")]


def test_links_outside_blocks():
    """@AC-guides-7. Links in prose are found with label and line; links inside a block aren't."""
    g = guides.parse(f"see [[stemA]] and [[stemB|a label]]\n{F}fx-example\ntext: '[[stemC]]'\n{F}\n")
    assert [(x.target, x.label, x.line) for x in g.links] == \
        [("stemA", None, 1), ("stemB", "a label", 1)]


def test_prose_keeps_line_numbers():
    """@AC-guides-8. The prose-only text blanks block lines and keeps the line count."""
    body = f"first\n{F}fx-example\ntext: one\n{F}\nlast\n"
    g = guides.parse(body)
    assert g.prose.split("\n") == ["first", "", "", "", "last", ""]
    assert len(g.prose.split("\n")) == len(g.body.split("\n"))


def test_find_guides(tmp_path):
    """@AC-guides-9. Guides are listed across stores with tier and relative path, in path order."""
    for tier, rel in (("fx-open", "guides/fx/b.md"), ("fx-a", "guides/fx/a.md"),
                      ("fx-a", "guides/fx/notes.txt")):
        f = tmp_path / tier / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("---\nheadword: stemA\n---\n", encoding="utf-8")
    (tmp_path / "fx-none").mkdir()
    got = list(guides.find([("fx-open", tmp_path / "fx-open"), ("fx-a", tmp_path / "fx-a"),
                            ("fx-none", tmp_path / "fx-none")]))
    assert [(t, rel) for t, _f, rel in got] == [("fx-a", "guides/fx/a.md"), ("fx-open", "guides/fx/b.md")]
    assert guides.read(got[0][1], got[0][2]).frontmatter == {"headword": "stemA"}
    assert guides.read(got[0][1]).path == "a.md"


def test_same_path_in_two_stores(tmp_path):
    """@AC-guides-10. A guide path held by two stores is an error naming it."""
    for tier in ("fx-open", "fx-a"):
        f = tmp_path / tier / "guides/fx/one.md"
        f.parent.mkdir(parents=True)
        f.write_text("x\n", encoding="utf-8")
    with pytest.raises(guides.GuideError, match="guides/fx/one.md: held by two stores"):
        list(guides.find([("fx-open", tmp_path / "fx-open"), ("fx-a", tmp_path / "fx-a")]))
