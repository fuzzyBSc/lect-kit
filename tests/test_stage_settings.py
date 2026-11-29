"""Tests for lectkit.stage_config, on made-up settings and fixture tiers."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import stage_config  # noqa: E402
from lectkit.pipeline import Context, Source  # noqa: E402
from lectkit.stages import derived, join  # noqa: E402

REL = ".lectkit/fx-settings.yaml"


def ctx(tmp_path: Path, **files: str) -> Context:
    sources = []
    for tier in ("fx-open", "fx-a"):
        store = tmp_path / tier
        (store / ".lectkit").mkdir(parents=True, exist_ok=True)
        if tier.replace("-", "_") in files:
            (store / REL).write_text(files[tier.replace("-", "_")], encoding="utf-8")
        sources.append(Source(tier, store))
    return Context(con=None, audience="fx-a", sources=sources)


def test_higher_tier_adds_a_setting(tmp_path):
    """@AC-stage_settings-1. Settings from both stores are there."""
    c = ctx(tmp_path, fx_open="one: {depth: 3}\n", fx_a="two: [x]\n")
    assert stage_config.composed(c, REL, "fx-none") == {"one": {"depth": 3}, "two": ["x"]}


def test_higher_tier_adds_to_a_list(tmp_path):
    """@AC-stage_settings-2. A list both stores hold has both values, lowest first."""
    c = ctx(tmp_path, fx_open="kinds: [low]\n", fx_a="kinds: [high]\n")
    assert stage_config.composed(c, REL, "fx-none") == {"kinds": ["low", "high"]}


def test_no_file(tmp_path):
    """@AC-stage_settings-3. With no file in any store the settings are empty."""
    assert stage_config.composed(ctx(tmp_path), REL, "fx-none") == {}


@pytest.mark.parametrize("text", ["one: [\n", "- a\n"])
def test_unreadable_settings(tmp_path, text):
    """@AC-stage_settings-4. Invalid YAML or a list is an error naming the file."""
    with pytest.raises(stage_config.SettingsError, match=REL):
        stage_config.composed(ctx(tmp_path, fx_open=text), REL, "fx-none")


def test_stages_read_the_lower_stores_settings(tmp_path):
    """@AC-stage_settings-5. The join and derived stages take a lower store's settings, and name a bad file."""
    c = ctx(tmp_path)
    (tmp_path / "fx-open" / join.CONFIG_REL).write_text("closed_classes: [closed]\n", encoding="utf-8")
    (tmp_path / "fx-open" / derived.SETTINGS_REL).write_text("meanings: {maximum: 2}\n", encoding="utf-8")
    assert join._config(c) == {"closed_classes": ["closed"]}
    assert derived._settings(c) == {"meanings": {"maximum": 2}}
    (tmp_path / "fx-a" / join.CONFIG_REL).write_text("- a\n", encoding="utf-8")
    (tmp_path / "fx-a" / derived.SETTINGS_REL).write_text("- a\n", encoding="utf-8")
    with pytest.raises(join.JoinError, match="join.yaml"):
        join._config(c)
    with pytest.raises(derived.DerivedError, match="derived.yaml"):
        derived._settings(c)
