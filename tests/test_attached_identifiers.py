"""Tests for lectkit.attached and scripts/attached_identifiers.py, on abstract fixtures only."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import attached_identifiers  # noqa: E402
from lectkit import attached, grants, scan, tiers  # noqa: E402
from lectkit.attached import Added, Attached  # noqa: E402

FX_TIERS = """\
register: 1
tiers:
  - {id: fx-open, name: Open, sees: [], store: {path: stores/fx-open, remote: allowed}}
  - id: fx-a
    name: A
    sees: [fx-open]
    store: {path: stores/fx-a, remote: allowed}
    terms: [TERMS]
  - {id: fx-b, name: B, sees: [fx-open, fx-a], store: {path: stores/fx-b, remote: none}}
"""
SCHEMAS = {
    "fx-lexicon": {"format": "fx-lexicon", "files": ["lexicon/*.yaml"],
                   "lists": {"words": {"key": "lexeme_id"}, "words/senses": {}}},
    "fx-ids": {"format": "fx-ids", "lists": {"entries": {"key": "id"}}},
}
NOUNS = "lexicon/fx-nouns.yaml"
VERBS = "lexicon/fx-verbs.yaml"
OPEN_NOUNS = """\
words:
  - {lexeme_id: stemA-lex, senses: [glossA1]}
  - {lexeme_id: stemB-lex, senses: [glossB1]}
"""


def setup(tmp_path, files, terms=()):
    """Stores from {tier: {relative path: text or bytes}}; returns the register's path."""
    reg = tmp_path / "fx-tiers.yaml"
    reg.write_text(FX_TIERS.replace("TERMS", ", ".join(terms)), encoding="utf-8")
    for name, doc in SCHEMAS.items():
        f = tmp_path / "schemas" / f"{name}.yaml"
        f.parent.mkdir(exist_ok=True)
        f.write_text(yaml.safe_dump(doc), encoding="utf-8")
    for tier, held in files.items():
        (tmp_path / "stores" / tier).mkdir(parents=True)
        for rel, text in held.items():
            f = tmp_path / "stores" / tier / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return reg


def find(tmp_path, tier):
    reg = tiers.load(tmp_path / "fx-tiers.yaml")
    assert reg.problems == []
    return attached.find(reg, tier, tmp_path / "schemas")


def run(tmp_path, capsys, tier, *extra):
    code = attached_identifiers.main(["--register", str(tmp_path / "fx-tiers.yaml"), "--tier", tier,
                                      "--schemas", str(tmp_path / "schemas"), *extra])
    io = capsys.readouterr()
    return code, io.out, io.err


def snapshot(tmp_path):
    return {p.relative_to(tmp_path).as_posix(): p.read_bytes()
            for p in sorted(tmp_path.rglob("*")) if p.is_file()}


def test_attached_and_added(tmp_path, capsys):
    """@AC-attached_identifiers-1"""
    setup(tmp_path, {"fx-open": {NOUNS: OPEN_NOUNS}, "fx-a": {NOUNS: """\
words:
  - lexeme_id: stemA-lex
    senses: [glossA2]
  - lexeme_id: stemC-lex
    senses: [glossC1]
"""}})
    rep = find(tmp_path, "fx-a")
    assert rep.attached == [Attached("fx-open", NOUNS, 2, "words", "stemA-lex")]
    assert rep.attached[0].status == "release"
    assert rep.added == [Added(NOUNS, 4, "words", "stemC-lex")]
    assert rep.proposed() == {"fx-open": ["stemA-lex"]}
    code, out, err = run(tmp_path, capsys, "fx-a")
    assert (code, err) == (0, "")
    assert out.splitlines() == [
        "fx-a: identifiers written to attach to a record of fx-open",
        "lower tier fx-open: 1 attached: 1 to release, 0 flagged, 0 released, 0 never screened",
        f"file {NOUNS}: 1 attached, 1 added",
        f"[RELEASE] fx-open: {NOUNS}:2: words: stemA-lex",
        f"[ADDED] {NOUNS}:4: words: stemC-lex",
    ]


THREE = {
    "fx-open": {NOUNS: OPEN_NOUNS},
    "fx-a": {NOUNS: "words:\n  - {lexeme_id: stemA-lex, senses: [glossA2]}\n"
                    "  - {lexeme_id: stemC-lex, senses: [glossC1]}\n"},
    "fx-b": {NOUNS: "words:\n  - {lexeme_id: stemC-lex, senses: [glossC2]}\n"
                    "  - {lexeme_id: stemA-lex, senses: [glossA3]}\n"
                    "  - {lexeme_id: stemD-lex}\n"},
}


def test_lowest_holding_tier_is_named(tmp_path):
    """@AC-attached_identifiers-2"""
    setup(tmp_path, THREE)
    rep = find(tmp_path, "fx-b")
    assert rep.lower == ["fx-open", "fx-a"]
    assert [(a.lower, a.identifier, a.line) for a in rep.attached] == [
        ("fx-open", "stemA-lex", 3), ("fx-a", "stemC-lex", 2)]
    assert [a.identifier for a in rep.added] == ["stemD-lex"]
    assert rep.proposed() == {"fx-open": ["stemA-lex"], "fx-a": ["stemC-lex"]}


def test_renamed_record_attaches_through_old_identifier(tmp_path):
    """@AC-attached_identifiers-3"""
    setup(tmp_path, {
        "fx-open": {NOUNS: "words:\n  - {lexeme_id: stemN-lex, replaces: [stemA-lex]}\n"},
        "fx-a": {NOUNS: "words:\n  - {lexeme_id: stemA-lex, senses: [glossA2]}\n"}})
    rep = find(tmp_path, "fx-a")
    assert rep.attached == [Attached("fx-open", NOUNS, 2, "words", "stemA-lex")]
    assert rep.added == []


def test_words_also_written_as_content_are_flagged(tmp_path, capsys):
    """@AC-attached_identifiers-4"""
    letters = "ABDEFGHI"
    open_nouns = "words:\n" + "".join(f"  - {{lexeme_id: stem{x}-lex}}\n" for x in letters)
    own = "notes/fx-own.yaml"
    setup(tmp_path, {
        "fx-open": {NOUNS: open_nouns, VERBS: "words:\n  - {lexeme_id: stemI-lex}\n"},
        "fx-a": {
            NOUNS: "words:\n" + "".join(f"  - {{lexeme_id: stem{x}-lex, senses: [gloss{x}2]}}\n"
                                        for x in letters)
            + "  - {lexeme_id: stemC-lex, see: STEMA  LEX, note: about stemH-lex here}\n",
            VERBS: "words:\n  - {lexeme_id: stemI-lex, senses: [glossI3]}\n"
                   "  - {lexeme_id: stemB-lex}\n",
            own: "# stemE-lex\nstemD-lex: {held: &v glossD9, again: *v}\n",
            "notes/fx-own.md": "a first line\n## stemF lex\n",
            "terms/fx-terms.txt": "stemG-lex\n",
            "terms/fx-terms.yaml": "- {term: stemZ-lex, label: glossZ}\n",
            "media/fx-sound.wav": b"\xff\xfe\x00\x81",
        }}, terms=["stores/fx-a/terms/fx-terms.txt", "stores/fx-a/terms/fx-terms.yaml"])
    rep = find(tmp_path, "fx-a")
    by_id = {a.identifier: a for a in rep.attached if a.rel == NOUNS}
    assert by_id["stemA-lex"].reasons == (("value", NOUNS, 10),)
    assert by_id["stemB-lex"].reasons == (("added", VERBS, 3),)
    assert by_id["stemD-lex"].reasons == (("key", own, 2),)
    assert by_id["stemE-lex"].reasons == (("comment", own, 1),)
    assert by_id["stemF-lex"].reasons == (("line", "notes/fx-own.md", 2),)
    assert by_id["stemG-lex"].reasons == (("term", "", 0),)
    assert by_id["stemH-lex"].reasons == () and by_id["stemI-lex"].reasons == ()
    assert {a.status for a in rep.attached if a.reasons} == {"flagged"}
    assert rep.proposed() == {"fx-open": ["stemH-lex", "stemI-lex"]}
    code, out, _ = run(tmp_path, capsys, "fx-a")
    assert code == 0
    assert "lower tier fx-open: 9 attached: 3 to release, 6 flagged, 0 released, 0 never screened" in out
    assert (f"[FLAGGED] fx-open: {NOUNS}:2: words: stemA-lex: this tier also writes the same "
            f"words as a value ({NOUNS}:10)") in out.splitlines()
    assert (f"[FLAGGED] fx-open: {NOUNS}:7: words: stemG-lex: a term register of this tier "
            f"matches it") in out.splitlines()


def test_identifier_that_cannot_be_a_release_item_is_flagged(tmp_path):
    """@AC-attached_identifiers-5"""
    setup(tmp_path, {
        "fx-open": {NOUNS: "words:\n  - {lexeme_id: stemA-}\n  - {lexeme_id: 'lexeme:stemB'}\n"},
        "fx-a": {NOUNS: "words:\n  - {lexeme_id: stemA-, senses: [glossA2]}\n"
                        "  - {lexeme_id: 'lexeme:stemB', senses: [glossB2]}\n"}})
    rep = find(tmp_path, "fx-a")
    assert [(a.identifier, a.reasons, a.status) for a in rep.attached] == [
        ("stemA-", (("bound", "", 0),), "flagged"),
        ("lexeme:stemB", (("lexeme", "", 0),), "flagged")]
    assert rep.proposed() == {}


def test_already_released_is_marked_and_left_out(tmp_path, capsys):
    """@AC-attached_identifiers-6"""
    files = {t: dict(held) for t, held in THREE.items()}
    files["fx-open"][NOUNS] += "  - {lexeme_id: stemE-lex}\n"
    files["fx-b"][NOUNS] += "  - {lexeme_id: stemE-lex, senses: [glossE2]}\n"
    files["fx-b"][scan.ACCEPT_FILE] = grants.dump(
        {"fx-open": ["stemA-lex", "StemC lex", "lexeme:stemE-lex"]})
    setup(tmp_path, files)
    rep = find(tmp_path, "fx-b")
    assert [(a.lower, a.identifier, a.status) for a in rep.attached] == [
        ("fx-open", "stemA-lex", "released"), ("fx-open", "stemE-lex", "release"),
        ("fx-a", "stemC-lex", "released")]
    assert rep.proposed() == {"fx-open": ["stemE-lex"]}
    _, out, _ = run(tmp_path, capsys, "fx-b")
    assert f"[RELEASED] fx-a: {NOUNS}:2: words: stemC-lex" in out.splitlines()
    assert "lower tier fx-open: 2 attached: 1 to release, 0 flagged, 1 released, 0 never screened" in out


def test_list_that_stacks_by_value_contributes_nothing(tmp_path):
    """@AC-attached_identifiers-7"""
    setup(tmp_path, {
        "fx-open": {NOUNS: "words:\n  - lexeme_id: stemA-lex\n"
                           "    senses: [{gloss: glossA1}, glossA4]\n"},
        "fx-a": {NOUNS: "words:\n  - lexeme_id: stemA-lex\n"
                        "    senses: [{gloss: glossA1}, {gloss: glossA2}, glossA4, glossA5]\n"}})
    rep = find(tmp_path, "fx-a")
    assert [a.identifier for a in rep.attached] == ["stemA-lex"]
    assert rep.added == []


def test_yaml_is_an_accepted_matches_file(tmp_path, capsys):
    """@AC-attached_identifiers-8"""
    files = {t: dict(held) for t, held in THREE.items()}
    files["fx-open"][NOUNS] += "  - {lexeme_id: stemE-lex}\n  - {lexeme_id: stemF-lex}\n"
    files["fx-b"][NOUNS] += ("  - {lexeme_id: stemE-lex, see: stemF-lex}\n"
                             "  - {lexeme_id: stemF-lex, senses: [glossF2]}\n"
                             "  - {lexeme_id: stemB-lex, senses: [glossB2]}\n")
    files["fx-b"][scan.ACCEPT_FILE] = grants.dump({"fx-open": ["stemE-lex"]})
    setup(tmp_path, files)
    code, out, _ = run(tmp_path, capsys, "fx-b", "--yaml")
    assert code == 0
    assert out == "fx-open:\n- stemA-lex\n- stemB-lex\nfx-a:\n- stemC-lex\n"
    f = tmp_path / "proposal.yaml"
    f.write_text(out, encoding="utf-8")
    assert grants.load_grants(f) == {"fx-open": ["stemA-lex", "stemB-lex"], "fx-a": ["stemC-lex"]}
    reg = tiers.load(tmp_path / "fx-tiers.yaml")
    assert scan.load_accepted(f, reg, owner="fx-b") == {
        "fx-open": {attached.word_key("stemA-lex"), attached.word_key("stemB-lex")},
        "fx-a": {attached.word_key("stemC-lex")}}


def test_out_goes_to_own_reports_or_outside_every_store(tmp_path, capsys):
    """@AC-attached_identifiers-9"""
    setup(tmp_path, {k: THREE[k] for k in ("fx-open", "fx-a")})
    stores = tmp_path / "stores"
    for ok in (stores / "fx-a" / ".lectkit" / "reports" / "fx-attached.txt",
               tmp_path / "elsewhere" / "fx-attached.txt"):
        code, out, _ = run(tmp_path, capsys, "fx-a", "--out", str(ok))
        assert (code, out) == (0, "")
        assert f"[RELEASE] fx-open: {NOUNS}:2: words: stemA-lex" in ok.read_text(encoding="utf-8")
    for bad in (stores / "fx-a" / "fx-attached.txt",
                stores / "fx-open" / ".lectkit" / "reports" / "fx-attached.txt"):
        code, out, err = run(tmp_path, capsys, "fx-a", "--out", str(bad))
        assert (code, out) == (1, "") and err.startswith("[ERROR] a report goes under")
        assert not bad.exists()


def test_nothing_is_written_without_out(tmp_path, capsys):
    """@AC-attached_identifiers-10"""
    setup(tmp_path, THREE)
    before = snapshot(tmp_path)
    for extra in ((), ("--yaml",)):
        assert run(tmp_path, capsys, "fx-b", *extra)[0] == 0
    assert snapshot(tmp_path) == before


def test_no_lower_tier_or_no_layered_file_is_empty(tmp_path, capsys):
    """@AC-attached_identifiers-11"""
    setup(tmp_path, {"fx-open": {NOUNS: OPEN_NOUNS},
                     "fx-a": {VERBS: "words:\n  - {lexeme_id: stemA-lex}\n",
                              "notes/fx-own.md": "stemA-lex\n"}})
    for tier, below in (("fx-open", "no lower tier"), ("fx-a", "fx-open")):
        rep = find(tmp_path, tier)
        assert (rep.attached, rep.added, rep.files, rep.proposed()) == ([], [], [], {})
        assert rep.lines()[0] == f"{tier}: identifiers written to attach to a record of {below}"
    assert run(tmp_path, capsys, "fx-open") == (
        0, "fx-open: identifiers written to attach to a record of no lower tier\n", "")
    assert run(tmp_path, capsys, "fx-a", "--yaml") == (0, "{}\n", "")


ATTACH_A = "words:\n  - {lexeme_id: stemA-lex, senses: [glossA2]}\n"


@pytest.mark.parametrize("files, terms, named", [
    # the layers don't compose
    ({"fx-open": {NOUNS: "words:\n  - {lexeme_id: stemA-lex, pos: glossQ1}\n"},
      "fx-a": {NOUNS: "words:\n  - {lexeme_id: stemA-lex, pos: glossQ2}\n"}}, [], f"fx-a: {NOUNS}"),
    # a layer isn't valid YAML, in the tier's store or the lower one
    ({"fx-open": {NOUNS: OPEN_NOUNS}, "fx-a": {NOUNS: "words: [glossQ1\n"}}, [], f"fx-a: {NOUNS}"),
    ({"fx-open": {NOUNS: "words: [glossQ1\n"}, "fx-a": {NOUNS: ATTACH_A}}, [], f"fx-open: {NOUNS}"),
    ({"fx-open": {NOUNS: OPEN_NOUNS}, "fx-a": {NOUNS: b"words: \xff\xfe\n"}}, [], f"fx-a: {NOUNS}"),
    # another file of the tier isn't valid YAML
    ({"fx-open": {NOUNS: OPEN_NOUNS}, "fx-a": {NOUNS: ATTACH_A, "notes/fx-own.yaml": "a: [glossQ1\n"}},
     [], "fx-a: notes/fx-own.yaml"),
    # the format map doesn't compose, or names a format the kit lacks
    ({"fx-open": {".lectkit/formats.yaml": "files:\n  - {path: notes/fx-m.yaml, format: fx-ids}\n"},
      "fx-a": {".lectkit/formats.yaml": "files:\n  - {path: notes/fx-m.yaml, format: fx-lexicon}\n"}},
     [], "fx-a: .lectkit/formats.yaml"),
    ({"fx-open": {}, "fx-a": {".lectkit/formats.yaml":
                              "files:\n  - {path: notes/fx-m.yaml, format: fx-none}\n"}},
     [], "fx-a: .lectkit/formats.yaml"),
    # a term register the register names is missing
    ({"fx-open": {NOUNS: OPEN_NOUNS}, "fx-a": {NOUNS: ATTACH_A}}, ["stores/fx-a/fx-none.txt"], "fx-a: "),
    # the accepted matches and the exclusion list can't be read
    ({"fx-open": {NOUNS: OPEN_NOUNS}, "fx-a": {NOUNS: ATTACH_A, scan.ACCEPT_FILE: "glossQ1: glossQ2\n"}},
     [], f"fx-a: {scan.ACCEPT_FILE}"),
    ({"fx-open": {NOUNS: OPEN_NOUNS}, "fx-a": {NOUNS: ATTACH_A, ".lectkit/not_material.txt": "!glossQ1\n"}},
     [], ".lectkit/not_material.txt"),
])
def test_errors_name_tier_and_file_never_content(tmp_path, capsys, files, terms, named):
    """@AC-attached_identifiers-12"""
    setup(tmp_path, files, terms)
    code, out, err = run(tmp_path, capsys, "fx-a")
    assert (code, out) == (1, "")
    assert err.startswith("[ERROR] ") and named in err and len(err.splitlines()) == 1
    assert "glossQ" not in err and "stemA" not in err


def test_unknown_tier_and_bad_register_stop(tmp_path, capsys):
    """@AC-attached_identifiers-12"""
    setup(tmp_path, {"fx-open": {}})
    assert run(tmp_path, capsys, "fx-none") == (1, "", "[ERROR] the register has no such tier\n")
    assert run(tmp_path, capsys, "fx-a") == (1, "", "[ERROR] fx-a: store not on this machine\n")
    reg = tiers.load(tmp_path / "fx-tiers.yaml")
    reg.problems.append("fx-none: a problem")
    with pytest.raises(attached.AttachError, match="the register has problems"):
        attached.find(reg, "fx-open")
    (tmp_path / "fx-tiers.yaml").write_text("register: 1\ntiers: []\n", encoding="utf-8")
    code, out, err = run(tmp_path, capsys, "fx-open")
    assert (code, out) == (1, "") and err.startswith("[ERROR] register: ")


def test_absent_lower_store_is_reported(tmp_path, capsys):
    """@AC-attached_identifiers-13"""
    setup(tmp_path, {k: THREE[k] for k in ("fx-open", "fx-b")})
    code, out, err = run(tmp_path, capsys, "fx-b")
    assert code == 2
    assert err == "[ABSENT] fx-a: store not on this machine; the lists are incomplete\n"
    assert out.splitlines()[0] == "fx-b: identifiers written to attach to a record of fx-open"
    assert f"[ADDED] {NOUNS}:2: words: stemC-lex" in out.splitlines()


def test_never_screened_identifiers_need_no_release(tmp_path, capsys):
    """@AC-attached_identifiers-14"""
    setup(tmp_path, {
        "fx-open": {NOUNS: "words:\n  - {lexeme_id: 12}\n  - {lexeme_id: x}\n"},
        "fx-a": {NOUNS: "words:\n  - {lexeme_id: 12, senses: [glossA2]}\n"
                        "  - {lexeme_id: x, senses: [glossB2]}\n"}})
    rep = find(tmp_path, "fx-a")
    assert [(a.identifier, a.status) for a in rep.attached] == [("12", "unscreened"),
                                                                ("x", "unscreened")]
    assert rep.proposed() == {}
    _, out, _ = run(tmp_path, capsys, "fx-a")
    assert f"[UNSCREENED] fx-open: {NOUNS}:2: words: 12" in out.splitlines()
    assert "lower tier fx-open: 2 attached: 0 to release, 0 flagged, 0 released, 2 never screened" in out


def test_unclaimed_file_is_listed_and_mapped_file_is_read(tmp_path, capsys):
    """@AC-attached_identifiers-15"""
    fmap, mapped = ".lectkit/formats.yaml", "notes/fx-mapped.yaml"
    setup(tmp_path, {
        "fx-open": {fmap: f"files:\n  - {{path: {mapped}, format: fx-ids}}\n",
                    mapped: "entries:\n  - {id: stemA-lex}\n",
                    "notes/fx-extra.yaml": "entries:\n  - {id: stemA-lex}\n"},
        "fx-a": {fmap: f"files:\n  - {{path: {mapped}, format: fx-ids}}\n"
                       "  - {path: notes/fx-more.yaml, format: fx-ids}\n",
                 mapped: "entries:\n  - {id: stemA-lex, extra: [glossA2]}\n  - {id: stemC-lex}\n",
                 "notes/fx-extra.yaml": "entries:\n  - {id: stemA-lex, extra: [glossA2]}\n"}})
    rep = find(tmp_path, "fx-a")
    assert rep.unread == ["notes/fx-extra.yaml"]
    assert rep.files == [fmap, mapped]
    assert rep.attached == [
        Attached("fx-open", fmap, 2, "files", mapped),
        Attached("fx-open", mapped, 2, "entries", "stemA-lex",
                 reasons=(("value", "notes/fx-extra.yaml", 2),))]
    assert rep.added == [Added(fmap, 3, "files", "notes/fx-more.yaml"),
                         Added(mapped, 3, "entries", "stemC-lex")]
    _, out, _ = run(tmp_path, capsys, "fx-a")
    assert ("[UNREAD] notes/fx-extra.yaml: a lower tier holds it too, but no format claims it"
            in out.splitlines())


def test_only_the_tiers_material_counts_as_content(tmp_path):
    """@AC-attached_identifiers-16"""
    setup(tmp_path, {
        "fx-open": {NOUNS: OPEN_NOUNS},
        "fx-a": {NOUNS: ATTACH_A,
                 ".lectkit/not_material.txt": "fx-notes.md\n",
                 "fx-notes.md": "stemA-lex\n",
                 ".lectkit/structure.yaml": "fields: [status]\n",
                 "notes/fx-own.yaml": "status: stemA-lex\n",
                 ".lectkit/proposed_grants.yaml": "fx-open: [stemA-lex]\n",
                 ".lectkit/reports/fx-report.txt": "stemA-lex\n"}})
    rep = find(tmp_path, "fx-a")
    assert rep.attached == [Attached("fx-open", NOUNS, 2, "words", "stemA-lex")]


def test_script_runs_as_a_command(tmp_path, capsys, monkeypatch):
    """@AC-attached_identifiers-1"""
    setup(tmp_path, {k: THREE[k] for k in ("fx-open", "fx-a")})
    monkeypatch.setattr(sys, "argv", ["attached_identifiers.py", "--register",
                                      str(tmp_path / "fx-tiers.yaml"), "--tier", "fx-a",
                                      "--schemas", str(tmp_path / "schemas")])
    with pytest.raises(SystemExit) as e:
        runpy.run_path(str(ROOT / "scripts" / "attached_identifiers.py"), run_name="__main__")
    assert e.value.code == 0
    assert f"[RELEASE] fx-open: {NOUNS}:2: words: stemA-lex" in capsys.readouterr().out
