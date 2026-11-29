"""Tests for a guide a higher tier adds to, on abstract fixture stores (tiers fx-open,
fx-a, fx-c). Every heading, word and field value is made up."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import heading_refs, audience, guide_layers, guides, tiers  # noqa: E402
from test_audience_site import setup, store, view, write  # noqa: E402

pytestmark = pytest.mark.usefixtures("kit_schemas")

REL = "guides/entries/stemA.md"
BOLD = "sections:\n  heading: '^\\*\\*([A-Z][A-Z ]+)\\*\\*'\n"
LOW = """\
---
headword: stemA
variants: [fx-va]
---
### stemA

Fx opening.

**FX ONE**

Fx low one.

```fx-block
**FX TWO**
x: 1
```

**FX TWO**

Fx low two.
"""
HIGH = """\
---
variants: [fx-va, fx-vb]
fx-note: more
---
Fx more opening.

**FX ONE**

```fx-block
y: 2
```

**FX NEW**

Fx new text.
"""
BOTH = """\
---
headword: stemA
variants:
- fx-va
- fx-vb
fx-note: more
---
### stemA

Fx opening.

Fx more opening.

**FX ONE**

Fx low one.

```fx-block
**FX TWO**
x: 1
```

```fx-block
y: 2
```

**FX TWO**

Fx low two.

**FX NEW**

Fx new text.
"""


def two(tmp_path: Path, low: str = LOW, high: str = HIGH, conf: str | None = BOLD) -> Path:
    reg = setup(tmp_path)
    write(store(reg, "fx-open") / REL, low)
    write(store(reg, "fx-a") / REL, high)
    if conf:
        write(store(reg, "fx-open") / ".lectkit/guides.yaml", conf)
    return reg


def test_additions_go_to_the_end_of_the_section_they_name(tmp_path):
    """@AC-guide_layers-1. The lower guide's lines keep their order; each addition ends the section it names; a new section comes last."""
    reg = two(tmp_path)
    got = (view(reg) / REL).read_text(encoding="utf-8")
    assert got == BOTH
    assert got.count("**FX TWO**") == 2 and guides.parse(got).blocks[-1].data == {"y": 2}
    assert (store(reg, "fx-open") / REL).read_text(encoding="utf-8") == LOW
    assert (view(reg, "fx-open") / REL).read_text(encoding="utf-8") == LOW


def test_a_layers_frontmatter_only_adds(tmp_path):
    """@AC-guide_layers-2. Added fields and list items join the lower tier's; a changed value stops the consumer."""
    reg = two(tmp_path)
    assert guides.parse((view(reg) / REL).read_text(encoding="utf-8")).frontmatter == {
        "headword": "stemA", "variants": ["fx-va", "fx-vb"], "fx-note": "more"}
    write(store(reg, "fx-a") / REL, "---\nheadword: stemB\n---\n")
    with pytest.raises(audience.AudienceError,
                       match=r"^guides/entries/stemA\.md: frontmatter: headword: a fx-a layer can't change it$"):
        view(reg)


def test_the_store_says_which_line_opens_a_section(tmp_path):
    """@AC-guide_layers-3. The store's pattern names the sections; with none, a markdown heading does."""
    reg = two(tmp_path, "# Fx\n\n## One\n\nlow\n\n**FX ONE**\n\nmore low\n", "## One\n\nhigh\n\n**FX ONE**\n\nhigher\n",
              conf=None)
    assert (view(reg) / REL).read_text(encoding="utf-8") == \
        "# Fx\n\n## One\n\nlow\n\n**FX ONE**\n\nmore low\n\nhigh\n\n**FX ONE**\n\nhigher\n"
    write(store(reg, "fx-open") / ".lectkit/guides.yaml", BOLD)
    assert (view(reg) / REL).read_text(encoding="utf-8") == \
        "# Fx\n\n## One\n\nlow\n\n## One\n\nhigh\n\n**FX ONE**\n\nmore low\n\nhigher\n"
    for bad, said in (("'('", "is not a pattern"), ("'^x'", "needs a group that names the section")):
        write(store(reg, "fx-open") / ".lectkit/guides.yaml", f"sections:\n  heading: {bad}\n")
        with pytest.raises(audience.AudienceError, match=rf"^\.lectkit/guides\.yaml: sections: heading {said}"):
            view(reg)
    # A pattern for some guides only: the first that matches a guide is used, and a guide none matches has none.
    listed = "sections:\n- {{guides: 'guides/{}/*.md', heading: '^\\*\\*([A-Z][A-Z ]+)\\*\\*'}}\n- {{heading: '^(low)$'}}\n"
    write(store(reg, "fx-open") / ".lectkit/guides.yaml", listed.format("entries"))
    assert "low\n\n## One\n\nhigh\n\n**FX ONE**" in (view(reg) / REL).read_text(encoding="utf-8")
    write(store(reg, "fx-open") / ".lectkit/guides.yaml", listed.format("other"))
    assert (view(reg) / REL).read_text(encoding="utf-8").startswith("# Fx\n\n## One\n\n## One\n\nhigh\n")
    assert guide_layers.heading_for(guide_layers.heading_rules([{"guides": "guides/x/*", "heading": "(a)"}], ""), REL) is None
    for bad in ("sections: fx\n", "sections:\n- {guides: x}\n", "sections: {heading: '(a)', fx: 1}\n"):
        write(store(reg, "fx-open") / ".lectkit/guides.yaml", bad)
        with pytest.raises(audience.AudienceError, match=r"^\.lectkit/guides\.yaml: sections is "):
            view(reg)
    write(store(reg, "fx-open") / ".lectkit/guides.yaml", "sections: [\n")
    with pytest.raises(audience.AudienceError, match=r"^\.lectkit/guides\.yaml: fx-open's copy is not valid YAML$"):
        view(reg)


@pytest.mark.parametrize("low, high, said", [
    ("**FX ONE**\n\na\n\n**FX ONE**\n\nb\n", "**FX ONE**\n\nfx-secret\n",
     "a fx-a layer adds to a section the guide has 2 of, so nothing says which"),
    (LOW, "---\n: [\n---\nfx-secret\n", "the frontmatter of fx-a's copy isn't valid YAML"),
    (LOW, "---\n- fx-secret\n---\n", "the frontmatter of fx-a's copy isn't a mapping"),
    (LOW, "---\nfx-note: fx-secret\n", "the frontmatter of fx-a's copy is never closed"),
])
def test_a_layer_that_cant_be_placed_stops_the_consumer(tmp_path, low, high, said):
    """@AC-guide_layers-4. The error names the guide and the tier, and none of the text."""
    reg = two(tmp_path, low, high)
    with pytest.raises(audience.AudienceError, match=r"^guides/entries/stemA\.md: " + re.escape(said)) as e:
        view(reg)
    assert "fx-secret" not in str(e.value) and "FX ONE" not in str(e.value)


def test_a_restated_value_adds_nothing():
    """@AC-guide_layers-2. A frontmatter value written again as it is changes nothing; a new section follows the last line."""
    assert guide_layers.compose([("fx-open", "---\na: 1\n---\n## One\nopen"),
                                 ("fx-a", "---\na: 1\nb: 2\n---\n## Two\nnew\n")], None, REL) == \
        "---\na: 1\nb: 2\n---\n## One\nopen\n\n## Two\nnew\n"


def test_three_tiers_add_in_register_order():
    """@AC-guide_layers-5. Each section holds the lowest tier's lines, then each higher tier's in order."""
    low, a, c = "## One\n\nopen\n", "## One\n\nfrom a\n", "top\n\n## One\n\nfrom c\n"
    assert guide_layers.compose([("fx-open", low), ("fx-a", a), ("fx-c", c)], None, REL) == \
        "top\n\n## One\n\nopen\n\nfrom a\n\nfrom c\n"
    assert guide_layers.compose([("fx-open", low), ("fx-a", a)], None, REL) == "## One\n\nopen\n\nfrom a\n"


def test_a_layer_names_a_section_by_its_headings_code(tmp_path):
    """@AC-guide_layers-6. The code opens the lower section; the heading isn't written again."""
    high = f"{heading_refs.line('FX TWO')}\n\nFx high two.\n\n```fx-block\n{heading_refs.line('FX ONE')}\n```\n"
    reg = two(tmp_path, high=high)
    got = (view(reg) / REL).read_text(encoding="utf-8")
    assert got == LOW + "\nFx high two.\n\n```fx-block\n" + heading_refs.line("FX ONE") + "\n```\n"
    assert guide_layers.compose([("fx-open", "## One\n\nopen\n\n## Two  words\n\nmore\n"),
                                 ("fx-a", heading_refs.MARK + heading_refs.code("Two words") + "\n\nfrom a\n")],
                                None, REL) == "## One\n\nopen\n\n## Two  words\n\nmore\n\nfrom a\n"
    with pytest.raises(guides.GuideError) as e:
        guide_layers.compose([("fx-open", "## One\nopen\n"),
                              ("fx-a", heading_refs.line("Fx gone") + "\nfrom a\n")], None, REL)
    assert str(e.value) == f"{REL}: a fx-a layer names a section the guide doesn't have"
