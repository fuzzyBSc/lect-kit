"""Tests for a term register's own exceptions: an entry's name as a term, an entry that is
listed and not blocked, a name restricted in one case only, and the uses those let through.
Abstract fixture stores; every term is made up."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import scan_tiers  # noqa: E402
from lectkit import audience_db as adb, denylist, proposal, scan  # noqa: E402
import test_proposal as tp  # noqa: E402
from test_scan import A_FIELD_NAMES, FIELD_NAMES, term_setup, with_files  # noqa: E402

REGISTER = """\
tier: fx-c
entries:
- {id: Fxcapq, register_name: Fxnameq, label: fx one, case_sensitive: true, variants: [Fxvarq]}
- {id: fxopenq, label: fx two, enforced: false, variants: [fxletq], pattern: 'fxpat[a-z]q'}
- {id: fxplainq, register_name: fx-plain-name, label: fx three, variants: [fxotherq], variant_of: Fxcapq}
- {id: '12345', label: fx four, variants: [fxnumq]}
"""
NOTES = "\n".join([
    "it says Fxcapq here",            # 1  the name as restricted: a rule
    "the fxcapq grows by the river",  # 2  the same letters in another case: allowed
    "and FXNAMEQ and fxvarq too",     # 3  allowed (two entries' terms, one line)
    "fxletq is listed, not blocked",  # 4  allowed
    "fxpatzq as well",                # 5  allowed
    "fxplainq is a rule",             # 6  an entry's id is a term
    "fx-plain-name is a rule too",    # 7  and so is its name
    "12345 names nothing",            # 8
    "Fxcapq beside fxcapq",           # 9  a rule holds the line: no allowed use beside it
    "nothing here",                   # 10
]) + "\n"


def scanned(tmp_path):
    files = with_files(**{"fx-c": {"knowledge/fx-c-terms.yaml": REGISTER}, "fx-open": {"fx-notes.md": NOTES}})
    reg, out = term_setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        return scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES}), reg, out, db


def test_an_entrys_names_are_terms_under_its_own_options(tmp_path):
    """@AC-cross_tier_scan-61. An id and a register name are rules of their entry; a case-sensitive one matches in its case only."""
    rep, _, _, _ = scanned(tmp_path)
    held = {f.line for f in rep.open_findings if f.rel == "fx-notes.md"}
    assert held == {1, 6, 7, 9}
    assert all(f.matches == ("term",) for f in rep.open_findings if f.rel == "fx-notes.md")
    terms, regexes, allowed = denylist.load_rules(tmp_path / "stores/fx-c/knowledge/fx-c-terms.yaml")
    assert terms == set() and not any("12345" in rx.pattern for rx in regexes + allowed)
    assert not any("fxletq" in rx.pattern or "fxpat" in rx.pattern for rx in regexes)   # not enforced: no rule
    assert denylist.load_deny(tmp_path / "stores/fx-c/knowledge/fx-c-terms.yaml") == (terms, regexes)


def test_an_entrys_names_arent_its_tiers_material(tmp_path):
    """@AC-audience_db-41. A register's ids, names and references to its own entries are format; labels stay material."""
    _, _, out, _ = scanned(tmp_path)
    with adb.AudienceDB(out) as db:
        for text in ("Fxcapq", "Fxnameq", "fxopenq", "fxplainq", "fx-plain-name", "12345", "Fxvarq"):
            assert "fx-c" not in db.model_tiers(text), text
        assert "fx-c" in db.model_tiers("fx three")


def test_an_allowed_use_holds_nothing_and_is_counted(tmp_path, capsys):
    """@AC-cross_tier_scan-62. A use an entry's exception lets through is a finding of its own that holds nothing until read."""
    rep, reg, out, _ = scanned(tmp_path)
    uses = {f.line: f for f in rep.unread_uses if f.rel == "fx-notes.md"}
    assert set(uses) == {2, 3, 4, 5}
    assert all(f.allowed_use and f.hidden == ("fx-c",) and not f.cleared for f in uses.values())
    assert not {f.line for f in rep.open_findings} & set(uses)
    held = next(f for f in rep.open_findings if f.rel == "fx-notes.md")
    with pytest.raises(scan.ScanError, match="a review is recorded for a person"):
        scan.record_review(reg, held, "read", "agent:fx-reader", "2026-01-01T00:00:00+00:00")
    with pytest.raises(scan.ScanError, match="a review is recorded for a person"):
        scan.record_review(reg, uses[3], "read", "fx-reader", "2026-01-01T00:00:00+00:00")
    scan.record_review(reg, uses[2], "read: the ordinary word", "agent:fx-reader", "2026-01-01T00:00:00+00:00")
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        again = scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})
    assert {f.line for f in again.unread_uses if f.rel == "fx-notes.md"} == {3, 4, 5}
    assert next(f for f in again.findings if f.allowed_use and f.line == 2).reviewed
    args = ["--register", str(tmp_path / "fx-tiers.yaml"), "--db", str(out)]
    scan_tiers.main(args)
    said = capsys.readouterr().out
    assert "[USE]" not in said and "allowed use(s) not yet read (--uses lists them)" in said
    scan_tiers.main([*args, "--uses", "--show-accepted"])
    said = capsys.readouterr().out
    assert said.count("[USE]") == len(again.unread_uses) and "fx-notes.md:3: a use fx-c allows" in said
    assert "[READ]" in said and "fxcapq" not in said.lower()


TIERS = tp.FX_TIERS.replace("store: {path: stores/fx-a, remote: none}}",
                            "store: {path: stores/fx-a, remote: none},\n     terms: [stores/fx-a/knowledge/fx-a-terms.yaml]}")
A_TERMS = "entries:\n- {id: Fxcapq, label: fx one, case_sensitive: true}\n"


def screened(reg, low):
    return {v["screened_for"]: v for v in proposal.run(reg, "fx-open", low).verdicts}["fx-a"]


def test_a_commit_holds_a_new_allowed_use_until_the_tier_has_read_it(tmp_path):
    """@AC-proposal_scan-27. A new line with an allowed use holds the commit; a line already committed doesn't; a review clears it."""
    assert TIERS != tp.FX_TIERS
    reg, low = tp.setup(tmp_path)
    reg.write_text(TIERS, encoding="utf-8")
    terms = tmp_path / "stores/fx-a/knowledge/fx-a-terms.yaml"
    terms.parent.mkdir(parents=True)
    terms.write_text(A_TERMS, encoding="utf-8")
    tp.stage(low, "fx-notes.md", "the fxcapq grows here\nfine\n")
    tp.stage(low, "fxcapq-notes/fx-old.md", "fine\n")
    v = screened(reg, low)
    assert v["outcome"] == "hold" and v["causes"] == {"use": 3}       # the line, a file's name and its path
    assert {"rel": "fx-notes.md", "line": 1} in v["locations"]
    tp.git(low, "-c", "user.name=fx", "-c", "user.email=fx@fx.invalid", "commit", "-q", "-m", "fx")
    assert screened(reg, low)["outcome"] == "no_match"                # committed: no longer new
    tp.stage(low, "fx-notes.md", "fine\n\n  the   fxcapq grows here  \nand a second fxcapq line\n")
    v = screened(reg, low)                                            # moved and respaced: not new; the other is
    assert v["locations"] == [{"rel": "fx-notes.md", "line": 4}] and v["causes"] == {"use": 1}
    view = proposal.tiers.with_store(proposal.tiers.load(reg), "fx-open", low)
    out = tmp_path / "fx-a.sqlite"
    adb.build(view, "fx-a", out)
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, view)
    f = next(f for f in rep.unread_uses if f.rel == "fx-notes.md" and f.line == 4)
    scan.record_review(view, f, "read: the ordinary word", "agent:fx-reader", "2026-01-01T00:00:00+00:00")
    assert screened(reg, low)["outcome"] == "no_match"                # read by the tier that owns the term
    with pytest.raises(proposal.ProposalError):
        proposal.accept_verdict(json.dumps({**v, "causes": {"fxcapq": 1}}), "fx-a", v["tree"])


def test_what_is_new_in_a_commit(tmp_path):
    """@AC-proposal_scan-27. A line, a name and a path are new when the last commit lacks them; a file that isn't text, when it changed."""
    low = tmp_path / "low"
    low.mkdir()
    tp.git(low, "init", "-q")
    (low / "a.md").write_text("one\ntwo\n", encoding="utf-8")
    (low / "b.bin").write_bytes(b"\xff\xfe\x00")
    tp.git(low, "add", "-A")
    tp.git(low, "-c", "user.name=fx", "-c", "user.email=fx@fx.invalid", "commit", "-q", "-m", "fx")
    export = tmp_path / "export"
    export.mkdir()
    (export / "a.md").write_text("two\n three \n", encoding="utf-8")
    (export / "b.bin").write_bytes(b"\xff\xfe\x00")
    (export / "c.md").write_text("one\n", encoding="utf-8")
    (export / proposal.PATHS_REL).write_text("a.md\nc.md\n", encoding="utf-8")
    before = proposal._Before(low)
    assert [before.new(export, "a.md", n) for n in (0, 1, 2, 9)] == [False, False, True, True]
    assert before.new(export, "c.md", 0) and before.new(export, "c.md", 1)
    assert not before.new(export, "b.bin", 1)
    (export / "b.bin").write_bytes(b"\xff\xfe\x01")
    assert before.new(export, "b.bin", 1)
    assert [before.new(export, proposal.PATHS_REL, n) for n in (1, 2, 5)] == [False, True, True]
    assert proposal._Before(tmp_path / "nowhere").new(export, "a.md", 1)
    assert proposal._Before(None).new(export, "a.md", 1)


def test_short_and_unblocked_terms(tmp_path):
    """@AC-cross_tier_scan-61. A term too short to be a word is no rule; a term of an entry that isn't enforced is an allowed use only."""
    f = tmp_path / "fx-terms.yaml"
    f.write_text("entries:\n- {id: t1, term: ab, enforced: false}\n- {id: t2, terms: [fxlongq], enforced: 'no'}\n"
                 "- {id: t3, term: Fxcsq, case_sensitive: true, suffix_guard: '(?!x)'}\n", encoding="utf-8")
    terms, regexes, allowed = denylist.load_rules(f)
    assert terms == set() and [rx.pattern for rx in regexes] == [r"(?<!\w)Fxcsq(?!\w)"]
    assert sorted(rx.pattern for rx in allowed) == [r"(?<!\w)Fxcsq(?!\w)", r"(?<!\w)fxlongq(?!\w)"]
    assert denylist.allowed_matchers([f])[0].search("FXLONGQ") and not denylist.matchers([f])[0].search("fxcsq")
    # A lowercase id of a case-restricted entry is its variant in another case: no second rule.
    f.write_text("entries:\n- {id: fxsameq, register_name: FXSAMEQ, case_sensitive: true, variants: [Fxsameq]}\n"
                 "- {id: fxsameq, variants: [Fxsameq]}\n- {id: fxownq, case_sensitive: true, variants: [Fxelseq]}\n",
                 encoding="utf-8")
    terms, regexes, allowed = denylist.load_rules(f)
    cased = [rx.pattern for rx in regexes if not rx.flags & re.I]
    assert cased == [r"(?<!\w)(?:Fxsameq)(?!\w)", r"(?<!\w)fxownq(?!\w)", r"(?<!\w)(?:Fxelseq)(?!\w)"]
    rule, use = denylist.matchers([f])[0], denylist.allowed_matchers([f])[0]
    assert rule.search("a Fxsameq here") and use.search("a fxsameq here")
    f.write_text("entries:\n- {id: fxsameq, case_sensitive: true, variants: [Fxsameq]}\n", encoding="utf-8")
    assert not denylist.matchers([f])[0].search("a fxsameq here") and denylist.matchers([f])[0].search("Fxsameq")


def test_a_kept_rule_answer_changes_no_finding(tmp_path, monkeypatch):
    """@AC-cross_tier_scan-61, @AC-cross_tier_scan-62. What the rules make of a text is kept
    for texts written again; with nothing kept, every rule and allowed use is found alike."""
    def found(sub):
        (tmp_path / sub).mkdir()
        rep, _, _, _ = scanned(tmp_path / sub)
        return sorted((f.tier, f.rel, f.line, f.matches, f.hidden, f.items, f.allowed_use)
                      for f in rep.findings)
    kept = found("kept")
    assert any("term" in f[3] for f in kept) and any(f[6] for f in kept)
    monkeypatch.setattr(scan, "RULED_KEPT", 0)
    assert found("unkept") == kept


def test_a_settled_text_is_one_normalising_leaves_alone():
    """@AC-cross_tier_scan-61. A text's words are read straight from its normalised form only
    where normalising it again could change nothing."""
    for text in ("Fx  Word-one", "fx&amp;amp;lt;q", "ﬁxed STRASSE straße", "İstanbul fx", "a|b  c",
                 "fxKelvin", "plain words here", ""):
        norm = adb.normalise(text)
        if scan._settled(norm):
            assert adb.normalise(norm) == norm
            assert scan.WORD.findall(norm) == scan._words(norm) == scan._words(text)
    assert scan._settled("plain words") and not scan._settled("fx&amp;q") and not scan._settled("straße")
