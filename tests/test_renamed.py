"""Tests for lectkit.renamed and the readers that ask it, on made-up settings only."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import (builder_checks, guide_checks, guide_pages, renamed, shell, site, sound,  # noqa: E402
                     stage_config, words)
from lectkit.pages import trainer  # noqa: E402
from lectkit.pipeline import Context, Source  # noqa: E402
from lectkit.site import PageContext, RenderError  # noqa: E402
from lectkit.stages import corpus, model  # noqa: E402


def _nest(where: str, leaf: dict) -> object:
    """A document with `leaf` at `where`, one item or value for each `*`."""
    doc: object = leaf
    for step in reversed(where.split(".") if where else []):
        doc = [doc] if step == "*" else {step: doc}
    return doc


CASES = [(fmt, where, old, new) for fmt, rows in renamed.RENAMED.items() for where, old, new in rows]


@pytest.mark.parametrize("fmt, where, old, new", CASES)
def test_every_old_name_is_found_where_it_lived(fmt, where, old, new):
    """@AC-renamed_names-1. Each renamed setting, written under its old name, is named with its new one."""
    doc = _nest(where, {old: 1})
    said = renamed.found(doc, fmt)
    assert len(said) == 1 and said[0].endswith(f"{old} is now {new}")
    with pytest.raises(ValueError) as e:
        renamed.check(doc, fmt, "fx/settings.yaml", ValueError)
    assert str(e.value).startswith("fx/settings.yaml: ") and f"{old} is now {new}" in str(e.value)
    assert renamed.found(_nest(where, {new: 1}), fmt) == []


def test_the_message_names_the_place_in_the_file():
    """@AC-renamed_names-1. The old name is given with the keys above it."""
    doc = {"header": {"sections": [{"match": "a"}, {"match": "b", "nav": "x"}], "nav": []},
           "landing": {"search": {"also": {"max": 2}}}}
    assert renamed.found(doc, "site-shell") == [
        "header: nav is now navigation", "header: sections: 1: nav is now navigation",
        "landing: search: also: max is now maximum"]


def test_an_old_name_elsewhere_is_the_stores_own_word():
    """@AC-renamed_names-2. A symbol, a model field and a slot that spell an old name are read as written."""
    sound_doc = {"sounds": {"f": {"formants": [1, 2, 3]}}, "measured": {"formants": [{"field": "f"}]},
                 "dip": {"semitones": 1, "classes": ["st"]}}
    assert renamed.found(sound_doc, "site-sound") == []
    page = {"kinds": [{"drills": [{"ask": ["sub"], "wording": {"subtitle": "x"}}]}], "labels": {"sub": "x"}}
    assert renamed.found(page, "page-wording") == []
    assert renamed.found({"nav": 1}, "no-such-format") == [] and renamed.found({"nav": 1}, None) == []
    assert renamed.found({"header": "not a mapping"}, "site-shell") == []
    assert renamed.found({"header": {"sections": "not a list"}}, "site-shell") == []
    renamed.check({"header": {"navigation": []}}, "site-shell", "fx", ValueError)


def _write(path: Path, doc: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")


READERS = [
    ("render/shell.yaml", {"header": {"nav": []}}, lambda s: shell.load_config(s), "header: nav is now navigation"),
    ("render/site.yaml", {"lang": "en"}, lambda s: site.locate(s), "lang is now language"),
    ("render/words.yaml", {"lang": {"default": "fx"}}, lambda s: words.load_config(s), "lang is now language"),
    ("render/sound.yaml", {"dip": {"st": 1}}, lambda s: sound.load_config(s), "dip: st is now semitones"),
    ("render/guides.yaml", {"families": [{"morphology": {"min_root": 2}}]}, lambda s: guide_pages.load_config(s),
     "families: 0: morphology: min_root is now minimum_root"),
    ("render/guides.yaml", {"families": [{"builders": {"spec": {}}}]}, lambda s: builder_checks.check(s),
     "families: 0: builders: spec is now specification"),
    (".lectkit/guides.yaml", {"needs": [{"min_words": 2}]}, lambda s: guide_checks.load_config(s),
     "needs: 0: min_words is now minimum_words"),
]


@pytest.mark.parametrize("rel, doc, read, said", READERS)
def test_each_reader_stops_on_an_old_name(tmp_path, rel, doc, read, said):
    """@AC-renamed_names-1. The shell, site, word marking, sound, guide pages and guide check readers."""
    _write(tmp_path / rel, doc)
    with pytest.raises((RenderError, guide_checks.CheckError)) as e:
        read(tmp_path)
    assert str(e.value).startswith(f"{rel}: ") and said in str(e.value)


def test_page_wording_stops_on_an_old_name(tmp_path):
    """@AC-renamed_names-1. A page's wording file, and a file of wording a page reads beside it."""
    _write(tmp_path / "render/pages/fx-page.yaml", {"file": "fx.html", "col_entry": "Entry"})
    page = site.Page("fx-page", lambda ctx: "")
    with pytest.raises(RenderError) as e:
        site.render(tmp_path, [page])
    assert "render/pages/fx-page.yaml: " in str(e.value) and "col_entry is now column_entry" in str(e.value)
    _write(tmp_path / "render/pages/fx-kind.yaml", {"kinds": [{"drills": [{"wording": {"sub": "x"}}]}]})
    ctx = PageContext(con=None, page="fx-page", wording={}, lang="en", files={}, store=tmp_path)
    with pytest.raises(RenderError) as e:
        trainer._load(ctx, "render/pages/fx-kind.yaml", "fx-kind")
    assert "kinds: 0: drills: 0: wording: sub is now subtitle" in str(e.value)


def _ctx(tmp_path: Path, rel: str, docs: dict) -> Context:
    sources = []
    for tier in ("fx-open", "fx-a"):
        if tier in docs:
            _write(tmp_path / tier / rel, docs[tier])
        (tmp_path / tier).mkdir(parents=True, exist_ok=True)
        sources.append(Source(tier, tmp_path / tier))
    return Context(con=None, audience="fx-a", sources=sources)


def test_a_layered_file_names_the_store_that_writes_the_old_name(tmp_path):
    """@AC-renamed_names-3. Derived and corpus settings, layered: the error names the file and the tier."""
    rel = ".lectkit/derived.yaml"
    c = _ctx(tmp_path, rel, {"fx-open": {"meanings": {"maximum": 2}}, "fx-a": {"meanings": {"max": 3}}})
    with pytest.raises(stage_config.SettingsError) as e:
        stage_config.composed(c, rel, "derived-settings")
    assert str(e.value).startswith(f"{rel} in fx-a: ") and "meanings: max is now maximum" in str(e.value)
    rel = ".lectkit/corpus.yaml"
    c = _ctx(tmp_path / "c", rel, {"fx-a": {"notations": [{"id": "n", "min_length": 2}]}})
    with pytest.raises(corpus.CorpusError) as e:
        corpus._composed(c, corpus._register(c), rel, "corpus-map")
    assert str(e.value).startswith(f"{rel} in fx-a: ") and "notations: 0: min_length is now minimum_length" in str(e.value)


def test_a_generation_file_with_an_old_name_stops_the_model_stage(tmp_path):
    """@AC-renamed_names-1. The model stage reads a generation file's operations under their new name."""
    import sqlite3
    store = tmp_path / "fx-open"
    _write(store / "paradigm/generation-fx.yaml", {"build": [{"operation": "slots"}, {"op": "rows"}]})
    con = sqlite3.connect(":memory:")
    con.executescript(model.SCHEMA)
    with pytest.raises(model.ModelError) as e:
        model.run(Context(con=con, audience="fx-open", sources=[Source("fx-open", store)]))
    assert str(e.value).startswith("paradigm/generation-fx.yaml in fx-open: ")
    assert "build: 1: op is now operation" in str(e.value)


_OLD_CLASS = re.compile(r"""(?:class=|className\s*=|classList\.\w+\(|querySelector(?:All)?\(|getElementById\(|["'\s.#])lk-[a-z]""")


def test_the_kit_writes_no_lk_class():
    """@AC-renamed_names-4. The kit's code and page scripts write lectkit- names, and none starting lk-."""
    held = []
    for p in [*(ROOT / "lectkit").rglob("*.py"), *(ROOT / "lectkit" / "assets").glob("*.js"),
              *(ROOT / "lectkit" / "assets").glob("*.css")]:
        text = p.read_text(encoding="utf-8")
        held += [f"{p.name}: {m.group(0)}" for m in _OLD_CLASS.finditer(text)]
        held += [f"{p.name}: {m.group(0)}" for m in re.finditer(r"data-lk-|<!--\s*/?lk-|lk-ra-", text)]
    assert held == []
    assert "lectkit-read-aloud-start" in (ROOT / "lectkit/assets/lk_read_aloud.js").read_text(encoding="utf-8")
