"""Tests for lectkit.scan, on abstract fixtures only (lect id fx)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from lectkit import audience_db as adb, lexeme_forms, scan, tiers  # noqa: E402
from conftest import grant_yaml, review_yaml  # noqa: E402

FX_TIERS = """\
register: 1
tiers:
  - {id: fx-open, name: Open, sees: [], store: {path: stores/fx-open, remote: allowed}}
  - {id: fx-a, name: A, sees: [fx-open], store: {path: stores/fx-a, remote: allowed}}
  - {id: fx-c, name: C, sees: [fx-open, fx-a], store: {path: stores/fx-c, remote: none}}
"""
REL = "lexicon/fx-nouns.yaml"
OPEN_LEX = "entries:\n- id: stemA\n  senses:\n  - id: stemA-s1\n    gloss: open gloss wordone\n"
BASE = {
    "fx-open": {REL: OPEN_LEX},
    # fx-a adds a sense to fx-open's stemA. It writes only its addition: a higher tier never
    # restates, and what its copy writes, the id it attaches to included, is its material.
    "fx-a": {REL: "entries:\n- id: stemA\n  senses:\n  - id: stemA-s2\n"
                  "    gloss: alpha beta gamma delta epsilon zeta\n"},
    "fx-c": {REL: "entries:\n- id: stemB\n  fxkeyqz: 2\n  senses:\n  - id: stemB-s1\n    gloss: glossqy\n"},
}
# The field names fx-c's new record shares with the stores below: decided once by a person.
FIELD_NAMES = {"fx-open": {"entries", "senses", "gloss"}, "fx-a": {"entries", "senses", "gloss"}}
# fx-a's new sense uses the field name `gloss` too; fx-a decides that for itself.
# The container names and the id it attaches with are fx-a's material too, released to fx-open.
A_FIELD_NAMES = {"fx-open": {"gloss", "entries", "senses", "stemA"}}


def with_files(**extra):
    files = {t: dict(fs) for t, fs in BASE.items()}
    for t, fs in extra.items():
        files[t].update(fs)
    return files


def setup(tmp_path, files):
    reg_file = tmp_path / "fx-tiers.yaml"
    reg_file.write_text(FX_TIERS, encoding="utf-8")
    for t, fs in files.items():
        for rel, body in fs.items():
            f = tmp_path / "stores" / t / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(body, bytes):
                f.write_bytes(body)
            else:
                f.write_text(body, encoding="utf-8")
    reg = tiers.load(reg_file)
    assert reg.problems == []
    out = tmp_path / "build" / "fx-c.sqlite"
    adb.build(reg, "fx-c", out)
    return reg, reg_file, out


def run(tmp_path, files, accepted=FIELD_NAMES):
    """`accepted` is fx-c's decisions, {lower tier: texts}: fx-c's material is what matches."""
    reg, _, out = setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        return scan.scan(db, reg, {"fx-c": accepted, "fx-a": A_FIELD_NAMES})


def where(rep):
    return {(f.tier, f.rel, f.line) for f in rep.open_findings}


def find(rep, tier, rel, line):
    return next(f for f in rep.findings if (f.tier, f.rel, f.line) == (tier, rel, line))


def test_clean_stores_have_no_open_findings(tmp_path):
    """@AC-cross_tier_scan-1. Clean lower stores give no findings."""
    rep = run(tmp_path, BASE)
    assert rep.scanned == ["fx-open", "fx-a"]
    assert where(rep) == set()


def test_field_names_need_a_decision(tmp_path):
    """@AC-cross_tier_scan-6. Shared field names aren't exempted on their own."""
    rep = run(tmp_path, BASE, accepted={})
    assert ("fx-open", REL, 3) in where(rep)          # `senses` is also a key in fx-c's new record
    assert ("fx-open", REL, 1) in where(rep)          # `entries`: fx-c writes it, so it's fx-c's


def test_exact_value(tmp_path):
    """@AC-cross_tier_scan-2. A whole line equal to hidden material is a value match."""
    rep = run(tmp_path, with_files(**{"fx-open": {"fx-notes.md": "nothing here\nglossqy\n"}}))
    assert where(rep) == {("fx-open", "fx-notes.md", 2)}
    assert find(rep, "fx-open", "fx-notes.md", 2).matches == ("value",)


def test_a_restricted_id_inside_a_longer_line(tmp_path):
    """@AC-cross_tier_scan-3. A hidden id inside a longer line is a token match."""
    rep = run(tmp_path, with_files(**{"fx-open": {"fx-notes.md": "see stemB-s1 here\n"}}))
    f = find(rep, "fx-open", "fx-notes.md", 1)
    assert f.matches == ("token",) and f.hidden == ("fx-c",) and not f.accepted


def test_a_passage_split_across_lines(tmp_path):
    """@AC-cross_tier_scan-4. A wrapped five-word passage matches on its first line."""
    rep = run(tmp_path, with_files(**{"fx-open": {"fx-notes.md": "it said alpha beta gamma\ndelta epsilon, then\n"}}))
    f = find(rep, "fx-open", "fx-notes.md", 1)
    assert f.matches == ("passage",) and f.hidden == ("fx-a",)


def test_the_lower_store_cant_exempt_a_restricted_key_by_using_it(tmp_path):
    """@AC-cross_tier_scan-7. A lower store can't exempt a key by using it."""
    rep = run(tmp_path, with_files(**{"fx-open": {"fx-planted.yaml": "fxkeyqz: 1\n",
                                                  "fx-notes.md": "fxkeyqz\n"}}))
    assert {("fx-open", "fx-planted.yaml", 1), ("fx-open", "fx-notes.md", 1)} <= where(rep)


def test_every_hidden_tier_is_named_most_restrictive_first(tmp_path):
    """@AC-cross_tier_scan-8. Every hidden tier is named, most restrictive first."""
    # An fx-a passage and an fx-c id on one line: two tiers' material, most restrictive first.
    files = with_files(**{"fx-open": {"fx-notes.md": "alpha beta gamma delta epsilon zeta stemB-s1\n"}})
    f = find(run(tmp_path, files), "fx-open", "fx-notes.md", 1)
    assert f.hidden == ("fx-c", "fx-a")


def test_a_lower_stores_kit_folder_is_read(tmp_path):
    """@AC-cross_tier_scan-9. A lower store's kit folder is scanned."""
    rep = run(tmp_path, with_files(**{"fx-open": {".lectkit/fx-hidden.md": "glossqy\n"}}))
    assert ("fx-open", ".lectkit/fx-hidden.md", 1) in where(rep)


def test_accepting_one_match_doesnt_accept_another_on_the_line(tmp_path):
    """@AC-scan_review-3. An acceptance covers only its text and lower tier."""
    files = with_files(**{"fx-open": {"fx-notes.md": "glossqy and stemB here\n"}})
    rep = run(tmp_path, files, accepted={**FIELD_NAMES, "fx-open": FIELD_NAMES["fx-open"] | {"glossqy"}})
    assert ("fx-open", "fx-notes.md", 1) in where(rep)          # stemB is still open
    rep = run(tmp_path, files, accepted={**FIELD_NAMES,
                                         "fx-open": FIELD_NAMES["fx-open"] | {"glossqy", "stemB"}})
    assert ("fx-open", "fx-notes.md", 1) not in where(rep)
    # A decision for a tier covers the tiers that see it (fx-a sees fx-open), never one below.
    files = with_files(**{"fx-a": {"fx-a-notes.md": "glossqy\n"}})
    rep = run(tmp_path, files, accepted={**FIELD_NAMES, "fx-open": FIELD_NAMES["fx-open"] | {"glossqy"}})
    assert ("fx-a", "fx-a-notes.md", 1) not in where(rep)
    files = with_files(**{"fx-open": {"fx-notes.md": "glossqy\n"}})
    rep = run(tmp_path, files, accepted={**FIELD_NAMES, "fx-a": FIELD_NAMES["fx-a"] | {"glossqy"}})
    assert ("fx-open", "fx-notes.md", 1) in where(rep)


def test_a_decision_lives_with_the_material_it_is_about(tmp_path):
    """@AC-scan_review-1. fx-a's material matched in fx-open is decided in fx-a's store, and fx-c, which reads
    fx-a's store, honours it. fx-c's own accept file doesn't cover fx-a's material."""
    files = with_files(**{"fx-open": {"fx-notes.md": "see stemA-s2 here\n"}})
    reg, _, out = setup(tmp_path, files)
    kit = tmp_path / "stores" / "fx-a" / scan.ACCEPT_FILE
    kit.parent.mkdir(parents=True)
    kit.write_text(grant_yaml([(x, "fx-open", "shared") for x in
                               ("stemA-s2", *sorted(A_FIELD_NAMES["fx-open"]))]), encoding="utf-8")
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES})
    assert ("fx-open", "fx-notes.md", 1) not in {(f.tier, f.rel, f.line) for f in rep.open_findings}
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES | {"fx-open": {"stemA-s2"}}, "fx-a": {}})
    assert ("fx-open", "fx-notes.md", 1) in where(rep)


def test_a_changed_store_refuses_the_scan(tmp_path):
    """@AC-cross_tier_scan-12. A changed lower file refuses the scan."""
    reg, _, out = setup(tmp_path, BASE)
    (tmp_path / "stores" / "fx-open" / REL).write_text(OPEN_LEX + "# changed\n", encoding="utf-8")
    with adb.AudienceDB(out) as db, pytest.raises(scan.ScanError, match="changed since"):
        scan.scan(db, reg)


def test_a_changed_lower_kit_folder_also_refuses_the_scan(tmp_path):
    """@AC-cross_tier_scan-12. A changed lower kit folder refuses the scan."""
    reg, _, out = setup(tmp_path, BASE)
    kit = tmp_path / "stores" / "fx-open" / ".lectkit" / "x.md"
    kit.parent.mkdir(parents=True)
    kit.write_text("x\n", encoding="utf-8")
    with adb.AudienceDB(out) as db, pytest.raises(scan.ScanError, match="changed since"):
        scan.scan(db, reg)


def accept_in(tmp_path, tier, low, texts):
    kit = tmp_path / "stores" / tier / scan.ACCEPT_FILE
    kit.parent.mkdir(parents=True, exist_ok=True)
    kit.write_text(grant_yaml([(t, low, "field name") for t in sorted(texts)]), encoding="utf-8")


def test_decisions_are_read_from_the_stores(tmp_path):
    """@AC-scan_review-2. Each tier's own accept file decides for its material."""
    reg, _, out = setup(tmp_path, BASE)
    accept_in(tmp_path, "fx-c", "fx-open", {"gloss"})
    accept_in(tmp_path, "fx-a", "fx-open", {"gloss"})
    adb.build(reg, "fx-c", out)          # fx-a's kit folder is part of fx-a's store
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg)
    assert ("fx-open", REL, 5) not in where(rep)      # gloss accepted by both tiers
    assert ("fx-open", REL, 3) in where(rep)          # senses not


@pytest.mark.parametrize("body", [
    "- {text: x}\n", "a: 1\n",
    "- {text: x, tier: fx-open, reason: r, by: 'human:b', at: t}\n",          # the old row shape
    "grants:\n- {batch: b, to: fx-open, reason: english, by: 'human:b', at: t, items: [x]}\n",  # retired
    "fx-z: [x]\n",                                                              # an unknown tier
    "fx-open: [1]\n", "fx-open: x\n"])
def test_bad_accept_file(tmp_path, body):
    """@AC-cross_tier_scan-23. A malformed accept file is refused."""
    reg, _, _ = setup(tmp_path, BASE)
    f = tmp_path / "fx-accepted.yaml"
    f.write_text(body, encoding="utf-8")
    with pytest.raises(scan.ScanError):
        scan.load_accepted(f, reg)


@pytest.mark.parametrize("owner,grantee", [("fx-a", "fx-c"), ("fx-a", "fx-a"), ("fx-open", "fx-a")])
def test_a_grant_goes_only_to_a_tier_below(tmp_path, owner, grantee):
    """@AC-cross_tier_scan-27. A tier's grant or review names only a tier it sees."""
    reg, _, _ = setup(tmp_path, BASE)
    f = tmp_path / "fx-accepted.yaml"
    f.write_text(grant_yaml([("x", grantee, "r")]), encoding="utf-8")
    with pytest.raises(scan.ScanError):
        scan.load_accepted(f, reg, owner=owner)
    r = tmp_path / "fx-reviewed.yaml"
    r.write_text(review_yaml([{"tier": grantee, "rel": "x", "entry": "e", "matched": ["m"],
                               "nth": 1}]), encoding="utf-8")
    with pytest.raises(scan.ScanError):
        scan.load_reviews(r, reg, owner=owner)
    f.write_text(grant_yaml([("x", "fx-open", "r")]), encoding="utf-8")
    assert scan.load_accepted(f, reg, owner="fx-c") == {"fx-open": {"x"}}


def test_a_grant_to_a_tier_holds_for_every_tier_that_sees_it(tmp_path):
    """@AC-cross_tier_scan-28. What fx-c releases to fx-open, fx-a already sees, so it holds nothing in fx-a."""
    files = with_files(**{"fx-a": {"fx-a-notes.md": "nothing here\nglossqy\n"}})
    reg, _, out = setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        held = where(scan.scan(db, reg, {"fx-c": {}, "fx-a": A_FIELD_NAMES}))
        assert ("fx-a", "fx-a-notes.md", 2) in held
        granted = where(scan.scan(db, reg, {"fx-c": {"fx-open": {"glossqy"}}, "fx-a": A_FIELD_NAMES}))
    assert ("fx-a", "fx-a-notes.md", 2) not in granted


def test_cli(tmp_path, capsys):
    """@AC-cross_tier_scan-20, @AC-cross_tier_scan-21. The printed report names where, never what, and never goes lower."""
    import scan_tiers as cli
    files = with_files(**{"fx-open": {"fx-notes.md": "nothing\nsee stemB-s1 here\n"}})
    _, reg_file, out = setup(tmp_path, files)
    args = ["--register", str(reg_file), "--db", str(out)]
    assert cli.main(args) == 1
    printed = capsys.readouterr().out
    import re as _re
    assert _re.search(r"\[MATCH\] [0-9a-f]{12} fx-open: fx-notes.md:2: token matches fx-c material",
                      printed)
    for word in ("glossqy", "alpha", "stemb", "stemB", "fxkeyqz"):
        assert word not in printed
    # A report goes under the scanning tier's .lectkit/reports/ or outside every store: never
    # lower, and nowhere else in its own store, where it would be its material.
    assert cli.main(args + ["--out", str(tmp_path / "stores" / "fx-c" / ".lectkit"
                                         / "fx-report.txt")]) == 3
    assert cli.main(args + ["--out", str(tmp_path / "stores" / "fx-open" / "fx-report.txt")]) == 3
    assert not (tmp_path / "stores" / "fx-open" / "fx-report.txt").exists()
    assert cli.main(args + ["--out", str(tmp_path / "stores" / "fx-c" / "fx-report.txt")]) == 3
    assert cli.main(args + ["--out", str(tmp_path / "stores" / "fx-c" / ".lectkit" / "reports"
                                         / "fx-report.txt")]) == 1
    assert cli.main(args + ["--out", str(tmp_path / "reports" / "fx-report.txt")]) == 1


# --- reviews of exact entries ---------------------------------------------------------

def scan_with_reviews(tmp_path, files):
    reg, _, out = setup(tmp_path, files)
    store = tmp_path / "stores" / "fx-c"
    with adb.AudienceDB(out) as db:
        return scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES}), reg, store


def review(reg, f):
    scan.record_review(reg, f, "checked: shared word in this note", "human:fx-reviewer",
                       "2026-01-01T00:00:00+00:00")


def notes(text):
    return with_files(**{"fx-open": {"fx-notes.md": text}})


def test_a_reviewed_entry_stays_cleared_while_it_doesnt_change(tmp_path):
    """@AC-scan_review-4. A reviewed entry stays cleared."""
    rep, reg, store = scan_with_reviews(tmp_path, notes("see stemB-s1 here\n"))
    f = find(rep, "fx-open", "fx-notes.md", 1)
    assert not f.cleared
    review(reg, f)
    rep, _, _ = scan_with_reviews(tmp_path, notes("see stemB-s1 here\n"))
    assert find(rep, "fx-open", "fx-notes.md", 1).reviewed
    assert where(rep) == set()


def test_moving_the_entry_keeps_the_review(tmp_path):
    """@AC-scan_review-5. A review follows its entry to another line."""
    rep, reg, store = scan_with_reviews(tmp_path, notes("see stemB-s1 here\n"))
    review(reg, find(rep, "fx-open", "fx-notes.md", 1))
    rep, _, _ = scan_with_reviews(tmp_path, notes("a new first line\nsee stemB-s1 here\n"))
    assert find(rep, "fx-open", "fx-notes.md", 2).reviewed


def test_changing_the_entry_needs_a_new_review(tmp_path):
    """@AC-scan_review-6. Changed lower text reopens the finding."""
    rep, reg, store = scan_with_reviews(tmp_path, notes("see stemB-s1 here\n"))
    review(reg, find(rep, "fx-open", "fx-notes.md", 1))
    rep, _, _ = scan_with_reviews(tmp_path, notes("see stemB-s1 there\n"))
    assert ("fx-open", "fx-notes.md", 1) in where(rep)


def test_a_new_hidden_match_on_the_entry_needs_a_new_review(tmp_path):
    """@AC-scan_review-8. A new hidden match reopens the finding."""
    rep, reg, store = scan_with_reviews(tmp_path, notes("see stemB-s1 here\n"))
    review(reg, find(rep, "fx-open", "fx-notes.md", 1))
    files = notes("see stemB-s1 here\n")
    files["fx-c"]["fx-c-more.yaml"] = "entries:\n- id: fxsee\n  w: see stemB-s1 here\n"
    rep, _, _ = scan_with_reviews(tmp_path, files)
    assert ("fx-open", "fx-notes.md", 1) in where(rep)


def test_the_same_text_in_another_file_isnt_covered(tmp_path):
    """@AC-scan_review-11. A review doesn't cover another file."""
    rep, reg, store = scan_with_reviews(tmp_path, notes("see stemB-s1 here\n"))
    review(reg, find(rep, "fx-open", "fx-notes.md", 1))
    files = notes("see stemB-s1 here\n")
    files["fx-open"]["fx-other.md"] = "see stemB-s1 here\n"
    rep, _, _ = scan_with_reviews(tmp_path, files)
    assert where(rep) == {("fx-open", "fx-other.md", 1)}


def test_a_review_names_a_person(tmp_path):
    """@AC-scan_review-12. A review needs a person and a reason."""
    rep, reg, store = scan_with_reviews(tmp_path, notes("see stemB-s1 here\n"))
    f = find(rep, "fx-open", "fx-notes.md", 1)
    with pytest.raises(scan.ScanError, match="person"):
        scan.record_review(reg, f, "fine", "agent:fx-model", "2026-01-01T00:00:00+00:00")
    with pytest.raises(scan.ScanError, match="reason"):
        scan.record_review(reg, f, " ", "human:fx-reviewer", "2026-01-01T00:00:00+00:00")


def test_review_cli(tmp_path, capsys):
    """@AC-scan_review-4, @AC-scan_review-16. review_finding.py records a review; an unknown id is refused."""
    import re as _re
    import review_finding
    import scan_tiers as cli
    _, reg_file, out = setup(tmp_path, notes("see stemB-s1 here\n"))
    kit = tmp_path / "stores" / "fx-c" / scan.ACCEPT_FILE
    kit.parent.mkdir(parents=True, exist_ok=True)
    kit.write_text(grant_yaml([(t, low, "field name") for low, ts in FIELD_NAMES.items()
                               for t in sorted(ts)]), encoding="utf-8")
    accept_in(tmp_path, "fx-a", "fx-open", A_FIELD_NAMES["fx-open"])
    adb.build(tiers.load(reg_file), "fx-c", out)
    args = ["--register", str(reg_file), "--db", str(out)]
    assert cli.main(args) == 1
    fid = _re.search(r"\[MATCH\] (\w+) fx-open: fx-notes.md:1", capsys.readouterr().out).group(1)
    assert review_finding.main(args + ["--id", fid, "--reason", "shared", "--by", "human:fx-reviewer"]) == 0
    assert cli.main(args) == 3          # the review is fx-c's material, so its database is rebuilt
    capsys.readouterr()
    adb.build(tiers.load(reg_file), "fx-c", out)
    assert cli.main(args) == 0
    assert "1 reviewed" in capsys.readouterr().out
    assert review_finding.main(args + ["--id", "nope", "--reason", "x", "--by", "human:x"]) == 3


def test_review_cli_takes_several_ids(tmp_path, capsys):
    """@AC-scan_review-18. Several ids are recorded from one scan, or none of them is."""
    import re as _re
    import review_finding
    import scan_tiers as cli
    _, reg_file, out = setup(tmp_path, notes("see stemB-s1 here\nand stemB-s1 there\n"))
    kit = tmp_path / "stores" / "fx-c" / scan.ACCEPT_FILE
    kit.parent.mkdir(parents=True, exist_ok=True)
    kit.write_text(grant_yaml([(t, low, "field name") for low, ts in FIELD_NAMES.items()
                               for t in sorted(ts)]), encoding="utf-8")
    accept_in(tmp_path, "fx-a", "fx-open", A_FIELD_NAMES["fx-open"])
    adb.build(tiers.load(reg_file), "fx-c", out)
    args = ["--register", str(reg_file), "--db", str(out)]
    assert cli.main(args) == 1
    ids = _re.findall(r"\[MATCH\] (\w+) fx-open: fx-notes.md:", capsys.readouterr().out)
    assert len(ids) == 2
    both = [x for fid in ids for x in ("--id", fid)]
    reviews = tmp_path / "stores" / "fx-c" / scan.REVIEW_FILE
    assert review_finding.main(args + both + ["--id", "nope", "--reason", "x", "--by", "human:x"]) == 3
    assert review_finding.main(args + both + ["--reason", "x", "--by", "agent:x"]) == 3
    assert not reviews.exists()
    assert review_finding.main(args + both + ["--id", ids[0], "--reason", "shared", "--by", "human:fx-reviewer"]) == 0
    assert capsys.readouterr().out.count("[REVIEWED]") == 2
    adb.build(tiers.load(reg_file), "fx-c", out)
    assert cli.main(args) == 0
    assert "2 reviewed" in capsys.readouterr().out
    assert review_finding.main(args + both + ["--reason", "shared", "--by", "human:fx-reviewer"]) == 0
    assert capsys.readouterr().out.count("[NOTE]") == 2


# --- second review ------------------------------------------------------------------

def test_a_hidden_item_changing_tier_needs_a_new_review(tmp_path):
    """@AC-scan_review-9. A matched item moving tier reopens the finding."""
    files = notes("fxshiftq here\n")
    files["fx-a"]["fx-a-more.yaml"] = "entries:\n- id: fxa1\n  w: fxshiftq\n"
    rep, reg, store = scan_with_reviews(tmp_path, files)
    f = find(rep, "fx-open", "fx-notes.md", 1)
    assert f.hidden == ("fx-a",)
    review(reg, f)
    (tmp_path / "stores" / "fx-a" / "fx-a-more.yaml").unlink()    # it leaves fx-a ...
    files = notes("fxshiftq here\n")
    files["fx-c"]["fx-c-more.yaml"] = "entries:\n- id: fxc1\n  w: fxshiftq\n"   # ... for fx-c
    rep, _, _ = scan_with_reviews(tmp_path, files)
    assert ("fx-open", "fx-notes.md", 1) in where(rep)


def test_a_passage_review_covers_every_line_it_spans(tmp_path):
    """@AC-scan_review-7. A passage review covers every line it spans."""
    files = notes("it said alpha beta gamma\ndelta epsilon, then\n")
    rep, reg, store = scan_with_reviews(tmp_path, files)
    review(reg, find(rep, "fx-open", "fx-notes.md", 1))
    rep, _, _ = scan_with_reviews(tmp_path, notes("it said alpha beta gamma\ndelta epsilon, and more\n"))
    assert ("fx-open", "fx-notes.md", 1) in where(rep)       # line 2 changed under the passage


def test_a_copied_line_is_a_new_finding(tmp_path):
    """@AC-scan_review-10. A copied line is a new finding."""
    rep, reg, store = scan_with_reviews(tmp_path, notes("see stemB-s1 here\n"))
    review(reg, find(rep, "fx-open", "fx-notes.md", 1))
    rep, _, _ = scan_with_reviews(tmp_path, notes("see stemB-s1 here\nsee stemB-s1 here\n"))
    assert where(rep) == {("fx-open", "fx-notes.md", 2)}


def test_ids_and_review_digests_are_keyed_by_the_scanning_tier(tmp_path):
    """@AC-scan_review-15. Finding ids are keyed."""
    rep, reg, store = scan_with_reviews(tmp_path, notes("see stemB-s1 here\n"))
    f = find(rep, "fx-open", "fx-notes.md", 1)
    key = bytes.fromhex((store / scan.KEY_FILE).read_text(encoding="ascii").strip())
    assert len(key) == 32
    # Someone without the key can't reproduce the id from the line and a guessed word.
    guess = scan._digest(f.tier, f.rel, f.entry, str(f.nth), "fx-c\x1fstemb s1")[:12]
    assert f.id != guess and "stemb" not in f.id
    # The key never enters the database or any lower store.
    assert not list((tmp_path / "stores" / "fx-open").rglob("scan_key"))


def test_recording_a_review_keeps_the_file_valid(tmp_path):
    """@AC-scan_review-14. Recording a review keeps the file valid."""
    rep, reg, store = scan_with_reviews(tmp_path, notes("see stemB-s1 here\nglossqy\n"))
    path = store / scan.REVIEW_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}", encoding="utf-8")   # flow style, no trailing newline
    review(reg, find(rep, "fx-open", "fx-notes.md", 1))
    review(reg, find(rep, "fx-open", "fx-notes.md", 2))
    assert len(scan.load_reviews(path, reg)) == 2


def test_prose_lines_arent_looked_for_inside_lines(tmp_path):
    """@AC-cross_tier_scan-5. Prose matches whole, not inside other lines."""
    files = with_files(**{"fx-c": {"fx-c-notes.md": "fxheadq rules\n"},
                          "fx-open": {"fx-notes.md": "the fxheadq rules apply here\n"}})
    rep = run(tmp_path, files)
    assert ("fx-open", "fx-notes.md", 1) not in where(rep)
    files["fx-open"]["fx-notes.md"] = "fxheadq rules\n"           # the whole line still matches
    assert ("fx-open", "fx-notes.md", 1) in where(run(tmp_path, files))


def test_a_tiers_grant_file_is_not_its_material(tmp_path):
    """@AC-cross_tier_scan-11. fx-a's grant file isn't fx-a material, so the line it grants, which
    nothing else of fx-a's holds, is no finding at all."""
    files = with_files(**{"fx-a": {".lectkit/accepted_matches.yaml":
                                   grant_yaml([("fxkitq shared phrase line", "fx-open", "r")])},
                          "fx-open": {"fx-notes.md": "fxkitq shared phrase line\n"}})
    reg, _, out = setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES})      # fx-a's grants come from its store
    assert ("fx-open", "fx-notes.md", 1) not in where(rep)


def test_recording_a_review_below_is_saved_with_its_material(tmp_path):
    """@AC-scan_review-13. A review is saved with the material it is about."""
    files = with_files(**{"fx-open": {"fx-notes.md": "see stemA-s2 here\n"}})   # fx-a material
    reg, _, out = setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})
        f = find(rep, "fx-open", "fx-notes.md", 1)
        assert f.hidden == ("fx-a",)
        written = scan.record_review(reg, f, "shared", "human:fx-reviewer", "t", scanning="fx-c")
        assert [p.parts[-3] for p in written] == ["fx-a"]
        assert "fx-notes.md" not in written[0].read_text(encoding="utf-8")   # the path is a hash
        with pytest.raises(scan.ScanError, match="rebuild"):    # a review is fx-a material now
            scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})
    assert find(rep, "fx-open", "fx-notes.md", 1).reviewed
    text = written[0].read_text(encoding="utf-8")
    assert "stema" not in text.lower() and "id:" not in text.split("tier:")[0]


def test_a_grant_files_tier_keys_are_its_format(tmp_path):
    """@AC-cross_tier_scan-48. A top-level key naming a tier in a grant, review or draft file
    is format, nothing in such a file is its tier's material, and the file is still source."""
    grant = "fx-open: [entries, gloss, senses]\nfx-a: [entries, gloss, senses]\n"
    files = with_files(**{"fx-c": {".lectkit/accepted_matches.yaml": grant,
                                   ".lectkit/proposed_grants.yaml": "fx-open: [fxdraftq]\n"
                                                                    "fxnotatierq: [x]\n"},
                          "fx-open": {"fx-notes.md": "fx-open\nfxdraftq\nfxnotatierq\n"}})
    reg, _, out = setup(tmp_path, files)
    accept_in(tmp_path, "fx-a", "fx-open", A_FIELD_NAMES["fx-open"])
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        assert "fx-c" not in db.model_tiers("fx-open") | db.model_tiers("fx-a")
        assert "fx-c" not in db.model_tiers("fxdraftq") | db.model_tiers("fxnotatierq")
        assert db.con.execute("SELECT kind FROM source_value WHERE tier = 'fx-a' AND rel = ? AND "
                              "line = 1 AND kind <> 'line'", (scan.ACCEPT_FILE,)).fetchall() == [
                                  ("format",)]
        rep = scan.scan(db, reg)
    assert ("fx-a", scan.ACCEPT_FILE, 1) not in where(rep)
    assert not {("fx-open", "fx-notes.md", 2), ("fx-open", "fx-notes.md", 3)} & where(rep)


def test_other_kit_files_are_still_model_material(tmp_path):
    """@AC-cross_tier_scan-10. A higher tier's other kit files are its material."""
    files = with_files(**{"fx-a": {".lectkit/fx-a-note.md": "fxkitq phrase line\n"},
                          "fx-open": {"fx-notes.md": "fxkitq phrase line\n"}})
    assert ("fx-open", "fx-notes.md", 1) in where(run(tmp_path, files))


def test_decision_arguments_are_checked(tmp_path):
    """@AC-cross_tier_scan-23. Decisions in the wrong shape are refused."""
    reg, _, out = setup(tmp_path, BASE)
    with adb.AudienceDB(out) as db, pytest.raises(scan.ScanError, match="accepted must be"):
        scan.scan(db, reg, {"fx-open": {"gloss"}})


def test_text_held_at_two_tiers_names_both(tmp_path):
    """@AC-cross_tier_scan-8. No tier decides for another: the same text held at two tiers needs both decisions,
    since one spelling can carry a different meaning at each."""
    files = with_files(**{"fx-a": {"fx-a-notes.md": "fxsharedq line held twice\n"},
                          "fx-c": {"fx-c-notes.md": "intro\nfxsharedq line held twice\nmore\n"},
                          "fx-open": {"fx-notes.md": "fxsharedq line held twice\n"}})
    f = find(run(tmp_path, files), "fx-open", "fx-notes.md", 1)
    assert f.hidden == ("fx-c", "fx-a")


def test_a_tier_decides_which_of_its_files_arent_material(tmp_path):
    """@AC-cross_tier_scan-13. Only a higher tier excludes its own files."""
    files = with_files(**{"fx-c": {"fx-readme.md": "fxinfraq repository boilerplate line\n",
                                   "lexicon/fx-c-notes.md": "fxcontentq material line\n",
                                   ".lectkit/not_material.txt": "fx-readme.md\n"},
                          "fx-open": {"fx-notes.md": "fxinfraq repository boilerplate line\n"
                                                     "fxcontentq material line\n",
                                      ".lectkit/not_material.txt": "fx-notes.md\n"}})
    rep = run(tmp_path, files)
    hit_lines = {f.line for f in rep.open_findings if f.rel == "fx-notes.md"}
    # fx-c's README isn't its material; its lexicon is. fx-open excluding its own file
    # changes nothing: a lower store is screened whole, and only a higher tier decides.
    assert hit_lines == {2}


TERM_TIERS = """\
register: 1
tiers:
  - {id: fx-open, name: Open, sees: [], store: {path: stores/fx-open, remote: allowed}}
  - {id: fx-a, name: A, sees: [fx-open], store: {path: stores/fx-a, remote: allowed}}
  - {id: fx-c, name: C, sees: [fx-open, fx-a], store: {path: stores/fx-c, remote: none},
     terms: [stores/fx-c/knowledge/fx-c-terms.yaml]}
"""


def term_setup(tmp_path, files):
    reg, reg_file, out = setup(tmp_path, files)
    reg_file.write_text(TERM_TIERS, encoding="utf-8")
    reg = tiers.load(reg_file)
    adb.build(reg, "fx-c", out)
    return reg, out


def test_a_term_register_is_applied_as_rules(tmp_path):
    """@AC-cross_tier_scan-17, @AC-cross_tier_scan-18. A term register is applied as rules; labels stay material."""
    files = with_files(**{
        "fx-c": {"knowledge/fx-c-terms.yaml":
                 "tier: fx-c\nentries:\n- {id: t1, label: a label phrase here, variants: [fxtermq]}\n"
                 "- {id: t2, label: other, pattern: 'fxpat[a-z]+q'}\n"},
        "fx-open": {"fx-notes.md": "it says fxtermq here\nfxpatzzq too\na label phrase here\n"}})
    reg, out = term_setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})
        assert "fx-c" in db.model_tiers("a label phrase here")       # labels stay material
        assert "fx-c" not in db.model_tiers("fxpat[a-z]+q")          # a pattern is a rule only
    got = {(f.line, f.matches) for f in rep.open_findings if f.rel == "fx-notes.md"}
    assert got == {(1, ("term",)), (2, ("term",)), (3, ("value",))}


def test_structure_fields_are_pre_cleared(tmp_path):
    """@AC-cross_tier_scan-14. Short structure values aren't material."""
    files = with_files(**{
        "fx-c": {".lectkit/structure.yaml": "fields: [status, type, tags]\n",
                 "fx-c-more.yaml": "entries:\n- id: fxs1\n  status: fxdraftq\n  w: fxkeepq\n",
                 "fx-c-note.md": "---\ntype: fxnoteq\ntitle: fxtitleq\n---\nbody\n"},
        "fx-open": {"fx-notes.md": "fxdraftq\nfxkeepq\ntype: fxnoteq\ntitle: fxtitleq\n"}})
    rep = run(tmp_path, files)
    lines = {f.line for f in rep.open_findings if f.rel == "fx-notes.md"}
    assert lines == {2, 4}     # the status value and the type line are structure; the rest isn't



def test_structure_fields_clear_only_short_values_under_their_own_key(tmp_path):
    """@AC-cross_tier_scan-15. Long structure values and unclosed frontmatter are material."""
    files = with_files(**{
        "fx-c": {".lectkit/structure.yaml": "fields: [type, tags]\n",
                 "fx-c-more.yaml": "entries:\n- id: fxs2\n  type: fxenumq\n"
                                   "  tags: [fxtagq]\n"
                                   "  examples:\n  - {type: fxlong sentence here held q}\n",
                 "fx-c-open.md": "---\ntype: fxunclosedq\nbody line\n"},
        "fx-open": {"fx-notes.md": "fxenumq\nfxtagq\nfxlong sentence here held q\ntype: fxunclosedq\n"}})
    rep = run(tmp_path, files)
    lines = {f.line for f in rep.open_findings if f.rel == "fx-notes.md"}
    assert lines == {3, 4}    # a long value under `type` is content; an unclosed fence isn't frontmatter


def test_a_lower_stores_structure_list_doesnt_change_its_screening(tmp_path):
    """@AC-cross_tier_scan-16. A lower store's structure list changes nothing."""
    files = with_files(**{
        "fx-open": {".lectkit/structure.yaml": "fields: [w]\n", "fx-notes.md": "w: glossqy\n"}})
    assert ("fx-open", "fx-notes.md", 1) in where(run(tmp_path, files))


def test_a_declared_body_field_line_holds_no_lower_line(tmp_path):
    """@AC-cross_tier_scan-66."""
    doc = "# fxheadq\n\nfxkind: fxnounq\nfxother: fxvalq\n"
    lower = "fxkind: fxnounq\nfxother: fxvalq\n"
    (tmp_path / "a").mkdir()
    rep = run(tmp_path / "a", with_files(**{
        "fx-c": {".lectkit/structure.yaml": "body_fields: [fxkind]\n", "fx-c-doc.md": doc},
        "fx-open": {"fx-notes.md": lower}}))
    assert {f.line for f in rep.open_findings if f.rel == "fx-notes.md"} == {2}
    (tmp_path / "b").mkdir()
    rep = run(tmp_path / "b", with_files(**{
        "fx-c": {"fx-c-doc.md": doc},
        "fx-open": {".lectkit/structure.yaml": "body_fields: [fxkind]\n", "fx-notes.md": lower}}))
    assert {f.line for f in rep.open_findings if f.rel == "fx-notes.md"} == {1, 2}


def test_structure_and_exclusion_lists_are_digested(tmp_path):
    """@AC-cross_tier_scan-12. A changed structure list refuses the scan."""
    reg, _, out = setup(tmp_path, BASE)
    kit = tmp_path / "stores" / "fx-a" / ".lectkit" / "structure.yaml"
    kit.parent.mkdir(parents=True, exist_ok=True)
    kit.write_text("fields: [type]\n", encoding="utf-8")
    with adb.AudienceDB(out) as db, pytest.raises(scan.ScanError, match="changed since"):
        scan.scan(db, reg)


def test_a_missing_term_register_stops_the_scan(tmp_path):
    """@AC-cross_tier_scan-19. A missing term register stops the scan."""
    reg, reg_file, out = setup(tmp_path, BASE)
    reg_file.write_text(TERM_TIERS, encoding="utf-8")
    reg = tiers.load(reg_file)
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db, pytest.raises(scan.ScanError, match="missing"):
        scan.scan(db, reg)


def test_a_suffix_guard_is_part_of_a_rule(tmp_path):
    """@AC-cross_tier_scan-18. A suffix guard is a rule, not material."""
    files = with_files(**{
        "fx-c": {"knowledge/fx-c-terms.yaml":
                 "entries:\n- {id: t1, label: x, variants: [fxtermq], suffix_guard: '(?!-[a-z])'}\n"},
        "fx-open": {"fx-notes.md": "re.compile('[A-Z]')\n"}})
    reg, out = term_setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        assert "fx-c" not in db.model_tiers("(?!-[a-z])")


def test_a_term_registers_keys_are_its_format(tmp_path):
    """@AC-cross_tier_scan-18. A register's keys aren't material; its labels are."""
    files = with_files(**{
        "fx-c": {"knowledge/fx-c-terms.yaml": "entries:\n- {id: t1, fxregkeyq: x, label: fxlabelq phrase}\n"},
        "fx-open": {"fx-notes.md": "fxregkeyq\n"}})
    reg, out = term_setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        assert "fx-c" not in db.model_tiers("fxregkeyq")
        assert "fx-c" in db.model_tiers("fxlabelq phrase")


def test_cli_lists_accepted_on_request_and_refuses_what_it_cant_scan(tmp_path, capsys):
    """@AC-cross_tier_scan-22, @AC-cross_tier_scan-12, @AC-cross_tier_scan-23. Accepted
    findings are counted and shown with --show-accepted; a stale database or a bad accept
    file exits 3."""
    import scan_tiers as cli
    reg, reg_file, out = setup(tmp_path, BASE)
    kit = tmp_path / "stores" / "fx-c" / scan.ACCEPT_FILE
    kit.parent.mkdir(parents=True, exist_ok=True)
    kit.write_text(grant_yaml([(t, low, "field name") for low, ts in FIELD_NAMES.items()
                               for t in sorted(ts)]), encoding="utf-8")
    accept_in(tmp_path, "fx-a", "fx-open", A_FIELD_NAMES["fx-open"])
    adb.build(reg, "fx-c", out)
    args = ["--register", str(reg_file), "--db", str(out)]
    assert cli.main(args) == 0
    printed = capsys.readouterr().out
    assert "[ACCEPTED]" not in printed and "0 finding(s)" in printed
    assert " 0 accepted" not in printed
    assert cli.main(args + ["--show-accepted"]) == 0
    assert "[ACCEPTED]" in capsys.readouterr().out
    kit.write_text("- {text: x}\n", encoding="utf-8")      # fx-c's own kit folder: not stale
    assert cli.main(args) == 3
    kit.unlink()
    (tmp_path / "stores" / "fx-open" / REL).write_text(OPEN_LEX + "# changed\n", encoding="utf-8")
    assert cli.main(args) == 3


def test_a_term_match_can_be_accepted(tmp_path):
    """@AC-cross_tier_scan-17. A term match is accepted by the text the scan reports for it."""
    files = with_files(**{
        "fx-c": {"knowledge/fx-c-terms.yaml":
                 "tier: fx-c\nentries:\n- {id: t1, label: other, variants: [fxtermq]}\n"},
        "fx-open": {"fx-notes.md": "it says fxtermq here\n"}})
    reg, out = term_setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})
        f = next(f for f in rep.open_findings if f.rel == "fx-notes.md")
        acc = {"fx-c": {**FIELD_NAMES, "fx-open": FIELD_NAMES.get("fx-open", set()) | {t for _, t in f.items}},
               "fx-a": A_FIELD_NAMES}
        rep = scan.scan(db, reg, acc)
    assert not [f for f in rep.open_findings if f.rel == "fx-notes.md"]


def test_granting_a_shared_list_releases_the_reference_too(tmp_path, monkeypatch):
    """@AC-cross_tier_scan-31. fx-a's grant file names a list; fx-open writing the same line isn't held."""
    from lectkit import shared_lists
    ld = tmp_path / "lists"; ld.mkdir()
    (ld / "fxwords-v1.txt").write_text("ordinaryqz\n", encoding="utf-8")
    monkeypatch.setattr(shared_lists, "LIST_DIR", ld)
    grant = "fx-open: ['list:fxwords-v1', gloss, entries, senses, stemA]\n"
    files = with_files(**{"fx-a": {".lectkit/accepted_matches.yaml": grant},
                          "fx-open": {"refs.md": "list:fxwords-v1\n"}})
    reg, _, out = setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES})
    assert ("fx-open", "refs.md", 1) not in where(rep)


def test_a_run_of_single_letters_is_never_a_token_match(tmp_path):
    """@AC-cross_tier_scan-34. Single-letter runs don't match as tokens; whole values still do."""
    files = with_files(**{"fx-c": {"fx-pairs.yaml": "pairs:\n- id: nipair\n  seq: n i\n"},
                          "fx-open": {"code.py": 'x = out.index(b"\n", i)\n', "pair.md": "n i\n"}})
    rep = run(tmp_path, files, accepted={**FIELD_NAMES, "fx-open": FIELD_NAMES["fx-open"] | {"pairs", "seq"}})
    assert ("fx-open", "code.py", 1) not in where(rep)
    assert ("fx-open", "pair.md", 1) in where(rep)


def test_hashes_and_date_times_are_format(tmp_path):
    """@AC-cross_tier_scan-35. The format mask takes out hashes, date-times and git timestamps only."""
    files = with_files(**{"fx-c": {"fx-nums.yaml": "nums:\n- id: fxn1\n  v: '0930'\n  w: fxzone\n"},
                          "fx-open": {"log.md": "author fx <fx@fx.test> 1794302574 +0930\n"
                                                "tree e4424073fae80d1c7d588c41c4cea9f8dc57d8a0 at 2026-11-10T09:15:00+10:00\n"
                                                "0930\n"
                                                "fxzone a579a65\n"}})
    acc = {**FIELD_NAMES, "fx-open": FIELD_NAMES["fx-open"] | {"nums", "v", "w"}}
    found = {(r, n) for t, r, n in where(run(tmp_path, files, accepted=acc)) if r == "log.md"}
    assert found == {("log.md", 4)}          # line 3 is a bare number, never screened


def test_the_ruling_citation_formula_is_format(tmp_path):
    """@AC-cross_tier_scan-67. "project custodian's ruling(s)" is masked like a date; other words still match."""
    files = with_files(**{"fx-c": {"fx-c-cite.md": "fxa fxb fxc project custodian's ruling fxd fxe fxf\n\n"
                                                   "fxp fxq fxr fxs fxt\n"},
                          "fx-open": {"cite.md": "fxa fxb fxc project custodian’s rulings fxd fxe fxf\n",
                                      "plain.md": "fxp fxq fxr fxs fxt\n"}})
    found = {r for t, r, n in where(run(tmp_path, files)) if r in ("cite.md", "plain.md")}
    assert found == {"plain.md"}


def test_a_passage_never_runs_across_table_cells(tmp_path):
    """@AC-cross_tier_scan-36. Cell borders break passages on both sides; a run inside a cell matches."""
    files = with_files(**{"fx-c": {"fx-table.md": "| fxvar | alpha beta gamma delta | eps zeta eta theta iota |\n"},
                          "fx-open": {"cross.md": "fxvar alpha beta gamma delta\n",
                                      "inside.md": "eps zeta eta theta iota\n",
                                      "cells.md": "| eps zeta | eta theta iota |\n"}})
    found = {r for t, r, n in where(run(tmp_path, files)) if r.endswith(".md") and r != "fx-notes.md"}
    assert found == {"inside.md"}


def test_a_key_or_short_structure_value_isnt_a_copy_of_a_prose_line(tmp_path):
    """@AC-cross_tier_scan-37. Structure in a lower YAML file against a hidden line of prose."""
    conf = ["fxrows:",
            "- fxfileq: 1",                          # 2: a key against a line of prose
            "- sort: fxkindq",                       # 3: a short value of a structure field
            "- other: fxkindq",                      # 4: the field isn't one fx-c lists
            "- sort: [fxlooseq, fx two words]",      # 5: short values in a list under the field
            "- fxone fxtwo fxthree fxfour: 1",       # 6: a key longer than structure is
            "- fxheldvalq: 1",                       # 7: a key fx-c holds as a value
            "- sort: fxheldidq",                     # 8: a structure value fx-c holds as an id
            "- fxheldkeyq: 1",                       # 9: a key fx-c holds as a key
            "- sort: fxpa fxpb fxpc fxpd fxpe"]      # 10: a passage
    files = with_files(**{
        "fx-c": {".lectkit/structure.yaml": "fields: [sort]\n",
                 "fx-c-note.md": "fxfileq\n\nfxkindq\n\nfxlooseq\n\nfx two words\n\n"
                                 "fxone fxtwo fxthree fxfour\n\n"
                                 "fxpa fxpb fxpc fxpd fxpe fxpf\n",
                 "fx-c-more.yaml": "entries:\n- id: fxheldidq\n  w: fxheldvalq\n  fxheldkeyq: 1\n"},
        "fx-open": {"fx-conf.yaml": "\n".join(conf) + "\n",
                    "fx-notes.md": "fxfileq\n\nfxkindq\n"}})    # prose against prose
    rep = run(tmp_path, files)
    got = {f.line: f.matches for f in rep.open_findings if f.rel == "fx-conf.yaml"}
    assert got == {4: ("value",), 6: ("value",), 7: ("value",), 8: ("value",), 9: ("value",),
                   10: ("passage",)}
    assert {f.line for f in rep.open_findings if f.rel == "fx-notes.md"} == {1, 3}


def test_a_term_is_still_found_in_a_key_or_structure_value(tmp_path):
    """@AC-cross_tier_scan-37. The term register is applied to keys and structure values as before."""
    reg, out = term_setup(tmp_path, with_files(**{
        "fx-c": {".lectkit/structure.yaml": "fields: [sort]\n",
                 "knowledge/fx-c-terms.yaml":
                 "tier: fx-c\nentries:\n- {id: t1, label: fxlabelq, variants: [fxterma]}\n"},
        "fx-open": {"fx-conf.yaml": "fxrows:\n- fxterma: 1\n- sort: fxterma\n"}}))
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})
    got = {f.line: f.matches for f in rep.open_findings if f.rel == "fx-conf.yaml"}
    assert got == {2: ("term",), 3: ("term",)}


@pytest.mark.parametrize("item", ["stemA-", "-sfx", " stemA- "])
def test_an_item_written_as_a_bound_form_is_refused(tmp_path, item):
    """@AC-cross_tier_scan-40. A hyphen-edged item is an error wherever items are read."""
    from lectkit import grants, shared_lists
    reg, _, out = setup(tmp_path, BASE)
    kit = tmp_path / "stores" / "fx-c" / ".lectkit"
    kit.mkdir(parents=True, exist_ok=True)
    body = "fx-open:\n- stemA\n- stemA-sfx\n- '" + item + "'\n"
    for name, load in (("accepted_matches.yaml", grants.load_grants),
                       ("proposed_grants.yaml", grants.load_drafts)):
        (kit / name).write_text(body, encoding="utf-8")
        with pytest.raises(grants.GrantError, match=name.replace(".", "[.]") + ":4: "):
            load(kit / name)
    with pytest.raises(scan.ScanError, match="accepted_matches.yaml:4"):
        scan.load_accepted(kit / "accepted_matches.yaml", reg, owner="fx-c")
    (kit / "accepted_matches.yaml").write_text("fx-open: [stemA, stemA-sfx]\n", encoding="utf-8")
    assert scan.load_accepted(kit / "accepted_matches.yaml", reg)["fx-open"] == {"stema", "stema sfx"}
    lists = tmp_path / "lists"
    lists.mkdir()
    (lists / "fxbound-v1.txt").write_text("# words\nstemB\n" + item + "\n", encoding="utf-8")
    with pytest.raises(shared_lists.ListError, match="fxbound-v1.txt:3"):
        shared_lists.load("fxbound-v1", lists)
    adb.build(reg, "fx-c", out)              # fx-c's kit files are its material
    with adb.AudienceDB(out) as db:
        with pytest.raises(scan.ScanError, match="hyphen"):
            scan.scan(db, reg, {"fx-c": {"fx-open": {item}}})


def test_a_shared_list_cant_hand_the_scan_a_bound_form(tmp_path, monkeypatch):
    """@AC-cross_tier_scan-40. Whatever a list expands to is checked again as it is granted."""
    from lectkit import shared_lists
    reg, _, _ = setup(tmp_path, BASE)
    f = tmp_path / "stores" / "fx-c" / ".lectkit" / "accepted_matches.yaml"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("fx-open: ['list:fxbound-v1']\n", encoding="utf-8")
    monkeypatch.setattr(shared_lists, "expand", lambda items: [*items, "stemB-"])
    with pytest.raises(scan.ScanError, match="shared list"):
        scan.load_accepted(f, reg, owner="fx-c")


# --- releasing a lexeme's forms ---------------------------------------------------------------

LP = "paradigm/lects/fx1/"
LEX_OPEN = {
    "paradigm/lects.yaml": "lects:\n  - {id: fx1, name: Lect One, model: lects/fx1}\n",
    LP + "phonology.yaml": "lect: fx1\northography: {graphemes: [s, t, e, m, a, f, x, b, c, l, o]}\n"
                           "vowels: [e, a, o]\n",
    # stemA-lex builds stemasfx and stemale and never the bare stem; stemB-lex, fx-open's own,
    # builds stemasfx too; stemD-lex takes no slot, so it has no form.
    LP + "lexicon.yaml": "lect: fx1\nwords:\n  - {id: stemA-lex, headword: stema, pos: verb}\n"
                         "  - {id: stemB-lex, headword: stemas, pos: noun}\n"
                         "  - {id: stemD-lex, headword: stemo, pos: fxnone}\n",
    LP + "inflection.yaml": "lect: fx1\nslots:\n  - {id: s-one, pos: verb, allomorphs: [{form: sfx}]}\n"
                            "  - {id: s-two, pos: verb, allomorphs: [{form: le}]}\n"
                            "  - {id: s-n, pos: noun, allomorphs: [{form: fx}]}\n"
                            "  - {id: s-c, pos: fxpart, allomorphs: [{form: e}]}\n",
}
# fx-c holds the stem as a value, a passage, and a lexeme of its own that builds stemale too.
LEX_C = {
    "notes/fx-c.yaml": "root: stemA\nsaid: fxone fxtwo fxthree fxfour fxfive\n",
    LP + "lexicon.yaml": "words:\n  - {id: stemC-lex, headword: stemal, pos: fxpart}\n",
}
LEX_NOTES = "\n".join([
    "stemA-sfx",                                   # 1  a form, with its segment marker
    "it says STEMA-SFX here",                      # 2  in another letter case, inside a line
    "stemA",                                       # 3  the free word
    "stemA-cs",                                    # 4  the free word with a suffix the lexeme doesn't take
    "stemA-sfx-cs",                                # 5  a longer word that begins with a form
    "stemA sfx",                                   # 6  two words
    "stemA-le",                                    # 7  a form fx-c's own lexeme builds too
    "stemA-sfx glossqy",                           # 8  a form beside another item of fx-c's
    "stemA-sfx fxone fxtwo fxthree fxfour fxfive",  # 9  a form beside a passage of fx-c's
    "stemA-sfx and stemA",                         # 10 a form and the free word
    "stemİ stemA-sfx",                        # 11 a line whose words can't be lined up
]) + "\n"
RELEASE = {"fx-open": FIELD_NAMES["fx-open"] | {"lexeme:stemA-lex"}, "fx-a": FIELD_NAMES["fx-a"]}


def lex_files(**extra):
    files = with_files(**{"fx-open": {**LEX_OPEN, "fx-notes.md": LEX_NOTES}, "fx-c": LEX_C})
    for t, fs in extra.items():
        files[t].update(fs)
    return files


def held(rep, rel="fx-notes.md"):
    return sorted(f.line for f in rep.open_findings if f.rel == rel and f.tier == "fx-open")


def lex_scan(tmp_path, files, c=RELEASE, a=A_FIELD_NAMES, cache=None):
    tmp_path.mkdir(exist_ok=True)
    reg, _, out = setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        return scan.scan(db, reg, {"fx-c": c, "fx-a": a}, cache=cache)


def test_a_lexeme_release_clears_a_whole_word_that_is_a_form(tmp_path):
    """@AC-cross_tier_scan-41 @AC-cross_tier_scan-42 @AC-cross_tier_scan-43. A form clears with
    or without its marker's case; the free word, another suffix, a longer word, two words, a
    form another hidden lexeme builds, and a line with anything else of fx-c's stay held."""
    files = lex_files()
    assert held(lex_scan(tmp_path / "plain", files, c=FIELD_NAMES)) == list(range(1, 12))
    rep = lex_scan(tmp_path / "released", files)
    assert held(rep) == [3, 4, 5, 6, 7, 8, 9, 10, 11]
    assert find(rep, "fx-open", "fx-notes.md", 1).accepted and rep.unapplied == []
    # fx-open's own lexicon line holds the bare stem, which is no form: still held.
    assert 3 in held(rep, LP + "lexicon.yaml")


def test_a_one_word_value_is_found_only_where_its_parts_are_joined(tmp_path):
    """@AC-cross_tier_scan-64. A mark inside a value's word isn't a space; an id's may be."""
    words = "entries:\n- id: fxab-fxcd\n  variants: [fxef.fxgh, fxij-fxkl, fxmn fxop]\n"
    notes = "\n".join([
        "it is fxef.fxgh here",            # 1  the word as written
        "it is fxef-fxgh here",            # 2  joined by another mark
        "word-fxef fxgh-word",             # 3  the end of one word and the start of the next
        "say fxij fxkl now",               # 4  two words, where fx-c writes one
        "say fxmn fxop now",               # 5  fx-c writes this value as two words
        "say fxmn-fxop now",               # 6  and it is found joined as well
        "an fxab fxcd label",              # 7  an id: its hyphen may stand for a space
        "an fxab-fxcd label",              # 8
    ]) + "\n"
    files = with_files(**{"fx-c": {"lexicon/fx-c-words.yaml": words}, "fx-open": {"fx-notes.md": notes}})
    (tmp_path / "one").mkdir()
    rep = run(tmp_path / "one", files)
    assert held(rep) == [1, 2, 5, 6, 7, 8]
    assert all(f.matches == ("token",) for f in rep.open_findings if f.rel == "fx-notes.md")
    # fx-a writes the same parts as two words: it holds the spaced lines, and fx-c still doesn't.
    files["fx-a"]["lexicon/fx-a-words.yaml"] = "entries:\n- variants: [fxef fxgh]\n"
    (tmp_path / "two").mkdir()
    rep = run(tmp_path / "two", files)
    by_line = {f.line: f.hidden for f in rep.findings if f.rel == "fx-notes.md" and f.tier == "fx-open"}
    assert by_line[3] == ("fx-a",) and set(by_line[1]) == {"fx-a", "fx-c"} and 4 not in by_line
    assert scan._spaced("a.b c  d'e") == (False, True, True, False) and scan._spaced("abc") == ()


def test_a_form_that_names_a_file_is_a_word_without_the_suffix():
    """@AC-cross_tier_scan-63. A text file's suffix is no part of the written word before it."""
    from lectkit.hgrep import Orthography
    forms = lexeme_forms.Forms([Orthography(list("stemafx"), ".", ["-", "."], True, False)], {}, {})

    def written(text):
        return forms.written(text, [w.casefold() for w in re.findall(r"\w+", text)])
    assert written("fxdir/stemA-sfx.md") == ([0, 1, 1, 2], ["fxdir", "stemA-sfx", ".md"])
    assert written("see stemA-sfx.YAML.")[1] == ["see", "stemA-sfx", ".YAML"]
    assert written("stemA-sfx.mdx")[1] == ["stemA-sfx.mdx"] and written("stemA.sfx")[1] == ["stemA.sfx"]
    assert written(".md here")[1] == [".md", "here"]


def test_a_lexeme_release_is_one_tiers_and_never_clears_a_term(tmp_path):
    """@AC-cross_tier_scan-43. A term on the line still holds it, and so does the same word
    matched against a tier that hasn't released the lexeme."""
    files = lex_files(**{"fx-c": {"knowledge/fx-c-terms.yaml":
                                  "tier: fx-c\nentries:\n- {id: t1, variants: [fxtermq]}\n"},
                         "fx-open": {"fx-terms.md": "stemA-sfx\nstemA-sfx fxtermq\n"}})
    reg, out = term_setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": RELEASE, "fx-a": A_FIELD_NAMES})
        assert held(rep, "fx-terms.md") == [2]
        assert find(rep, "fx-open", "fx-terms.md", 2).matches == ("term", "token")
        # fx-a holds the stem too (the id its layer attaches with) and hasn't released it.
        rep = scan.scan(db, reg, {"fx-c": RELEASE, "fx-a": {"fx-open": {"gloss", "entries", "senses"}}})
        assert held(rep, "fx-terms.md") == [1, 2]
        assert find(rep, "fx-open", "fx-terms.md", 1).hidden == ("fx-c", "fx-a")


def test_which_words_a_release_clears(tmp_path):
    """@AC-cross_tier_scan-41 @AC-cross_tier_scan-42. Whole words by the matching key: fused,
    marked and in capitals clear; a prefix, a longer word and a hidden lexeme's form don't; a
    form shared with a lexeme of the lower store's own does."""
    from lectkit import lexeme_forms
    reg, _, _ = setup(tmp_path, lex_files())
    forms = lexeme_forms.generate(reg, "fx-c", {"stemA-lex"}, {"fx-a", "fx-c"})
    assert set(forms.tier) == {"stemA-lex", "stemC-lex"}        # the released, and what is hidden
    rel = lexeme_forms.Releases(forms, {"fx-c": {"stemA-lex"}}, {"fx-a", "fx-c"}, reg)
    assert [w for w in ("stemasfx", "stemA-sfx", "STEMA-SFX", "stemas-fx") if rel.clears("fx-c", w)] \
        == ["stemasfx", "stemA-sfx", "STEMA-SFX", "stemas-fx"]
    assert not [w for w in ("stema", "stemAcs", "stemA-cs", "stemasfxcs", "stemasf", "stemale",
                            "stemA-le", "stemİ") if rel.clears("fx-c", w)]
    assert not rel.clears("fx-a", "stemasfx")                   # fx-a released nothing
    assert rel.counts("fx-c", "stemA-lex") == (1, 1)            # one form covered, one collides
    # With nothing hidden building it, the second form is released too.
    open_only = lexeme_forms.Releases(forms, {"fx-c": {"stemA-lex"}}, set(), reg)
    assert open_only.clears("fx-c", "stemale") and open_only.counts("fx-c", "stemA-lex") == (2, 0)
    # A stored copy reads back the same.
    again = lexeme_forms.Forms.from_doc(forms.to_doc())
    assert (again.tier, again.keys, again.word.pattern) == (forms.tier, forms.keys, forms.word.pattern)


@pytest.mark.parametrize("item, why", [("lexeme:stemZ-lex", "unknown"), ("lexeme:stemD-lex", "formless")])
def test_a_lexeme_release_that_cant_be_worked_out_releases_nothing(tmp_path, capsys, item, why):
    """@AC-cross_tier_scan-44. An unknown lexeme and one with no form release nothing; the
    report names the tier, the file, the line and why."""
    files = lex_files()
    reg, _, out = setup(tmp_path, files)
    accept_in(tmp_path, "fx-c", "fx-open", sorted(FIELD_NAMES["fx-open"]) + [item])
    adb.build(reg, "fx-c", out)
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-a": A_FIELD_NAMES})
        line = (tmp_path / "stores/fx-c" / scan.ACCEPT_FILE).read_text(encoding="utf-8").splitlines().index(
            f"- {item}") + 1
        assert rep.unapplied == [("fx-c", line, why)] and 1 in held(rep)
        said = rep.unapplied_lines()
        assert said == [f"fx-c: .lectkit/accepted_matches.yaml:{line}: a lexeme release applies to "
                        f"nothing: {scan.UNAPPLIED[why]}"]
        assert "stem" not in said[0]                     # never the item or a form
        # Handed to the scan instead of read from the file, it has no line.
        rep = scan.scan(db, reg, {"fx-c": {"fx-open": {item}}, "fx-a": A_FIELD_NAMES})
        assert rep.unapplied == [("fx-c", 0, why)] and "handed to the scan" in rep.unapplied_lines()[0]
    import scan_tiers as cli
    cli.main(["--register", str(tmp_path / "fx-tiers.yaml"), "--db", str(out)])
    assert f"[UNAPPLIED] {said[0]}\n" in capsys.readouterr().out


def test_a_tier_cant_release_a_lexeme_it_doesnt_see(tmp_path):
    """@AC-cross_tier_scan-44. fx-a releasing fx-c's lexeme releases nothing: to fx-a it is unknown."""
    rep = lex_scan(tmp_path, lex_files(), a={"fx-open": A_FIELD_NAMES["fx-open"] | {"lexeme:stemC-lex"}})
    assert rep.unapplied == [("fx-a", 0, "unknown")]


def test_a_paradigm_that_cant_be_generated_releases_nothing(tmp_path, monkeypatch):
    """@AC-cross_tier_scan-44. With no sound file the cells can't be built: every lexeme
    release clears nothing and is reported; with no lexeme release nothing is generated."""
    from lectkit import lexeme_forms
    files = lex_files()
    del files["fx-open"][LP + "phonology.yaml"]
    rep = lex_scan(tmp_path / "broken", files)
    assert rep.unapplied == [("fx-c", 0, "ungenerated")] and held(rep) == list(range(1, 12))
    with pytest.raises(lexeme_forms.FormsError):
        reg = tiers.load(tmp_path / "broken" / "fx-tiers.yaml")
        lexeme_forms.generate(reg, "fx-c", {"stemA-lex"}, {"fx-c"})
    monkeypatch.setattr(lexeme_forms, "generate", lambda *a: 1 / 0)
    rep = lex_scan(tmp_path / "none", files, c=FIELD_NAMES)
    assert rep.unapplied == [] and held(rep) == list(range(1, 12))


def test_a_lexeme_release_is_written_with_its_id(tmp_path):
    """@AC-cross_tier_scan-45. lexeme:<id> is read in accepted matches and drafts and releases
    no word of its own; with no id or with a space it is an error naming the file and line."""
    from lectkit import grants
    reg, _, out = setup(tmp_path, lex_files())
    kit = tmp_path / "stores" / "fx-c" / ".lectkit"
    kit.mkdir(parents=True, exist_ok=True)
    for name, load in (("accepted_matches.yaml", grants.load_grants),
                       ("proposed_grants.yaml", grants.load_drafts)):
        (kit / name).write_text("fx-open:\n- stemB\n- lexeme:stemA-lex\n", encoding="utf-8")
        assert load(kit / name) == {"fx-open": ["stemB", "lexeme:stemA-lex"]}
        for bad in ("'lexeme:'", "'lexeme: stemA-lex'", "lexeme:stemA lex"):
            (kit / name).write_text(f"fx-open:\n- stemB\n- {bad}\n", encoding="utf-8")
            with pytest.raises(grants.GrantError, match=name.replace(".", "[.]") + ":3: a lexeme release"):
                load(kit / name)
        (kit / name).write_text("fx-open:\n- lexeme:stemA-\n", encoding="utf-8")
        with pytest.raises(grants.GrantError, match=":2: an item can't begin or end with a hyphen"):
            load(kit / name)
    (kit / "accepted_matches.yaml").write_text("fx-open: [stemB, 'lexeme:stemA-lex']\n", encoding="utf-8")
    assert scan.load_accepted(kit / "accepted_matches.yaml", reg, owner="fx-c")["fx-open"] == {
        "stemb", "lexeme:stemA-lex"}
    assert grants.lexeme_id(" lexeme:stemA-lex ") == "stemA-lex" and grants.lexeme_id("stemA") is None
    assert grants.item_line(kit / "absent.yaml", grants.hyphen_edged) == 0
    adb.build(reg, "fx-c", out)              # fx-c's kit files are its material
    with adb.AudienceDB(out) as db:
        with pytest.raises(scan.ScanError, match="lexeme:<id>"):
            scan.scan(db, reg, {"fx-c": {"fx-open": {"lexeme: stemA-lex"}}})
        # The item's own words are released to nobody: "lexeme stema lex" isn't an accepted text.
        rep = scan.scan(db, reg, {"fx-c": {"fx-open": {"lexeme:stemA-lex"}}, "fx-a": A_FIELD_NAMES})
        assert 3 in held(rep) and 1 not in held(rep)


def test_built_forms_are_kept_by_what_they_were_built_from(tmp_path, monkeypatch):
    """@AC-proposal_scan-19. The forms are kept under a key of the paradigm files' content:
    a second scan doesn't build them, a changed paradigm file does, any other change doesn't,
    and a damaged copy is built again."""
    from lectkit import lexeme_forms, material_cache
    files = lex_files()
    reg, _, out = setup(tmp_path, files)
    cache = material_cache.MaterialCache(tmp_path / "kept", reg, "fx-c", "fx-register")
    built, real = [], lexeme_forms.generate
    monkeypatch.setattr(lexeme_forms, "generate", lambda *a: built.append(1) or real(*a))

    def again():
        adb.build(reg, "fx-c", out)
        with adb.AudienceDB(out) as db:
            return held(scan.scan(db, reg, {"fx-c": RELEASE, "fx-a": A_FIELD_NAMES}, cache=cache))
    key = lexeme_forms.inputs_key(reg, "fx-c")
    assert again() == [3, 4, 5, 6, 7, 8, 9, 10, 11] and len(built) == 1
    assert again() == [3, 4, 5, 6, 7, 8, 9, 10, 11] and len(built) == 1          # kept
    (tmp_path / "stores/fx-open/fx-other.md").write_text("another file\n", encoding="utf-8")
    assert again() == [3, 4, 5, 6, 7, 8, 9, 10, 11] and len(built) == 1          # not a paradigm file
    assert lexeme_forms.inputs_key(reg, "fx-c") == key
    f = tmp_path / "stores/fx-open" / (LP + "inflection.yaml")
    f.write_text(f.read_text(encoding="utf-8") + "  - {id: s-cs, pos: verb, allomorphs: [{form: cs}]}\n",
                 encoding="utf-8")
    assert again() == [3, 5, 6, 7, 8, 9, 10, 11] and len(built) == 2             # line 4 is a form now
    assert lexeme_forms.inputs_key(reg, "fx-c") != key
    (tmp_path / "stores/fx-open/.lectkit").mkdir()
    (tmp_path / "stores/fx-open/.lectkit/formats.yaml").write_text("files: []\n", encoding="utf-8")
    assert lexeme_forms.inputs_key(reg, "fx-c") not in (key, None) and again() and len(built) == 3
    kept = [p for p in (tmp_path / "kept").iterdir()]
    assert len(kept) == 1
    kept[0].write_bytes(b"not a cache file")
    assert again() and len(built) == 4                                           # damaged: built again
    assert cache.get_named("fx-other-name", "k") is None
    cache.put_named("fx-other-name", "k", {"v": 1})
    assert cache.get_named("fx-other-name", "k") == {"v": 1} and cache.get_named("fx-other-name", "k2") is None


def _verb_store(**extra_c):
    sys.path.insert(0, str(ROOT / "tests"))
    from test_cells_stage import VERB_FILES
    return lex_files(**{"fx-open": {**VERB_FILES, "fx-verbs.md": "\n".join([
        "pen.go",          # 1 a form with the break marker
        "pen-ta",          # 2 a form, hyphenated
        "PEN-TA",          # 3 in capitals
        "penta",           # 4 the same form fused
        "pen",             # 5 the free word
        "pen-ke",          # 6 the free word with a case suffix the lexeme doesn't take
        "pen-ta-ke",       # 7 a longer word
    ]) + "\n"}, "fx-c": {"notes/fx-c.yaml": "root: pen\nother: penta\n", **extra_c}})


def test_a_release_on_a_generation_files_forms(tmp_path):
    """@AC-cross_tier_scan-41. Under an orthography with a break marker: the form with the
    break marker, hyphenated, in capitals and fused clears; the free word, the free word with
    a hyphenated case suffix, and a longer word stay held."""
    files = _verb_store()
    c = {"fx-open": FIELD_NAMES["fx-open"] | {"lexeme:vB"}, "fx-a": FIELD_NAMES["fx-a"]}
    assert held(lex_scan(tmp_path / "plain", files, c=FIELD_NAMES), "fx-verbs.md") == [1, 2, 3, 4, 5, 6, 7]
    rep = lex_scan(tmp_path / "released", files, c=c)
    assert held(rep, "fx-verbs.md") == [5, 6, 7] and rep.unapplied == []


def test_a_tree_that_doesnt_compose_releases_nothing(tmp_path):
    """@AC-cross_tier_scan-44. When the paradigm doesn't compose under its formats (here fx-c's
    layer of the lexicon gives a lexeme fx-open holds another headword), the release applies to
    nothing and is reported, and the lines stay held."""
    files = _verb_store(**{"paradigm/lexicon-fxv.yaml": "words:\n  - {lexeme_id: vB, headword: pen-ka}\n"})
    c = {"fx-open": FIELD_NAMES["fx-open"] | {"lexeme:vB"}, "fx-a": FIELD_NAMES["fx-a"]}
    rep = lex_scan(tmp_path, files, c=c)
    assert rep.unapplied == [("fx-c", 0, "ungenerated")]
    assert held(rep, "fx-verbs.md") == [1, 2, 3, 4, 5, 6, 7]


def test_numbers_and_single_letters_are_never_screened():
    """@AC-cross_tier_scan-46"""
    assert scan.unscreened("1850") and scan.unscreened("4 5 6 7 8") and scan.unscreened("n")
    assert scan.unscreened("1 2 3 4 5")
    assert scan.unscreened("12s") and scan.unscreened("12s 40s") and not scan.unscreened("12st")
    assert not scan.unscreened("scene 1") and not scan.unscreened("fxq") and not scan.unscreened("ab")


FENCE = "`" * 3


def _held(rep, rel):
    return {f.line: f.matches for f in rep.open_findings if f.rel == rel}


def test_a_hidden_block_holds_by_its_values_never_its_keys_or_fence(tmp_path):
    """@AC-cross_tier_scan-50. Keys and fences are structure; the value holds until released."""
    guide = "\n".join([
        FENCE + "fx-example",             # 1
        "speaker: Other Person",          # 2
        FENCE,                            # 3
        FENCE + "fx-example",             # 4
        "speaker: Fx Speaker",            # 5
        FENCE,                            # 6
        "Fx Speaker",                     # 7
        "speaker: Other Person",          # 8
        "A note on Fx Speaker here."]) + "\n"   # 9
    files = with_files(**{
        "fx-c": {"fx-c-note.md": f"{FENCE}fx-example\nspeaker: Fx Speaker\n{FENCE}\n"},
        "fx-open": {"fx-guide.md": guide}})
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    assert _held(run(tmp_path / "a", files), "fx-guide.md") == {
        5: ("value",), 7: ("value",), 9: ("token",)}
    released = {**FIELD_NAMES, "fx-open": FIELD_NAMES["fx-open"] | {"fx speaker"}}
    assert _held(run(tmp_path / "b", files, released), "fx-guide.md") == {}


def test_no_passage_runs_across_a_block_or_between_prose_and_a_block(tmp_path):
    """@AC-cross_tier_scan-51. A passage is cut within one value, on both sides of the scan."""
    note = "\n".join([
        "fxp1 fxp2 fxp3",
        FENCE + "fx-example",
        "text: fxb1 fxb2 fxb3 fxb4 fxb5 fxb6",
        "gloss: fxc1 fxc2 fxc3 fxc4 fxc5 fxc6",
        FENCE,
        "fxq1 fxq2 fxq3 fxq4 fxq5",
        "",
        "fxr1 fxr2 fxr3 fxr4 fxr5 fxr6"]) + "\n"
    notes = "\n".join([
        "fxb5 fxb6 gloss fxc1 fxc2",          # 1: across the block's lines
        "fxp2 fxp3 fx example text",          # 2: from prose into the block
        "fxb2 fxb3 fxb4 fxb5 fxb6",           # 3: inside one value
        "fxq1 fxq2 fxq3 fxq4 fxq5"]) + "\n"   # 4: prose outside the block
    guide = "\n".join([
        FENCE + "fx-example",                 # 1
        "- fxr1 fxr2 fxr3",                   # 2: two values of a lower block
        "- fxr4 fxr5 fxr6",                   # 3
        FENCE,                                # 4
        "fxr1 fxr2",                          # 5: lower prose running into a block
        FENCE + "fx-example",                 # 6
        "- fxr3 fxr4 fxr5",                   # 7
        "- fxr2 fxr3 fxr4 fxr5 fxr6",         # 8: inside one value
        FENCE]) + "\n"
    files = with_files(**{"fx-c": {"fx-c-note.md": note},
                          "fx-open": {"fx-notes.md": notes, "fx-guide.md": guide}})
    rep = run(tmp_path, files)
    assert _held(rep, "fx-notes.md") == {3: ("passage",), 4: ("passage", "value")}
    assert _held(rep, "fx-guide.md") == {8: ("passage",)}


def test_structure_in_a_block_is_read_as_in_a_yaml_file(tmp_path):
    """@AC-cross_tier_scan-52. Rule 37 for a block's keys and short structure values."""
    guide = "\n".join([
        FENCE + "fx-example",     # 1
        "- fxfileq: 1",             # 2: a key against a line of prose
        "- sort: fxkindq",          # 3: a short structure value against a line of prose
        "- other: fxkindq",         # 4: the field isn't one fx-c lists
        "- sort: fxblockq",         # 5: fx-c's own short structure value isn't its material
        "- sort: fxheldq",          # 6: a value fx-c holds as a value
        FENCE,                    # 7
        "fxblockq",               # 8
        "fxfileq"]) + "\n"        # 9: prose against prose
    files = with_files(**{
        "fx-c": {".lectkit/structure.yaml": "fields: [sort]\n",
                 "fx-c-note.md": f"fxfileq\n\nfxkindq\n\n{FENCE}fx-example\nsort: fxblockq\n"
                                 f"fxfield: fxheldq\n{FENCE}\n"},
        "fx-open": {"fx-guide.md": guide}})
    assert _held(run(tmp_path, files), "fx-guide.md") == {
        4: ("value",), 6: ("value",), 9: ("value",)}


def test_code_fences_and_invalid_blocks_are_matched_as_prose(tmp_path):
    """@AC-cross_tier_scan-53. What isn't a data block is lines of prose, as before."""
    files = with_files(**{
        "fx-c": {"fx-c-note.md": f"{FENCE}\nfxcode: fxcodeval\n{FENCE}\n\n"
                                 f"{FENCE}fx-example\nfxbad: [fxunclosedq\n{FENCE}\n"},
        "fx-open": {"fx-notes.md": f"fxcode: fxcodeval\n\nfxbad: [fxunclosedq\n\n"
                                   f"{FENCE}fx-example\nfxlow: [fxlowq\n{FENCE}\n"}})
    assert _held(run(tmp_path, files), "fx-notes.md") == {
        1: ("value",), 3: ("value",), 5: ("value",)}


def test_a_term_is_still_found_inside_a_block(tmp_path):
    """@AC-cross_tier_scan-54. The term register is applied to a block's keys and values."""
    guide = "\n".join([
        "---",                     # 1
        "title: about fxterma",    # 2
        "---",                     # 3
        FENCE + "fx-example",      # 4
        "fxterma: 1",              # 5
        "sort: fxterma",           # 6
        "text: fxplainq",          # 7
        FENCE]) + "\n"
    reg, out = term_setup(tmp_path, with_files(**{
        "fx-c": {".lectkit/structure.yaml": "fields: [sort]\n",
                 "knowledge/fx-c-terms.yaml":
                 "tier: fx-c\nentries:\n- {id: t1, label: fxlabelq, variants: [fxterma]}\n"},
        "fx-open": {"fx-guide.md": guide}}))
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})
    assert _held(rep, "fx-guide.md") == {2: ("term",), 5: ("term",), 6: ("term",)}


CLIP = b"\xff\xfb\x90\x00\xff"      # not UTF-8 text: a clip's bytes are never read


def test_a_lower_file_named_for_hidden_material_is_found_at_its_name(tmp_path):
    """@AC-cross_tier_scan-55. A file's name is line 0 of the file, a clip's included."""
    files = with_files(**{
        "fx-c": {"fx-c-more.yaml": "entries:\n- id: fxm1\n  gloss: fxone fxtwo\n",
                 "knowledge/fx-c-terms.yaml": "tier: fx-c\nentries:\n- {id: t1, label: other, variants: [fxtermq]}\n"},
        "fx-open": {"fx-notes/glossqy.md": "nothing here\n", "fx-clips/fxone_fxtwo.mp3": CLIP,
                    "glossqy/fxplainq.mp3": CLIP, "fx-clips/fxtermq.mp3": CLIP,
                    "fx-clips/fxplainq.mp3": CLIP}})
    reg, out = term_setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})
        assert db.con.execute("SELECT count(*) FROM skipped_file WHERE tier = 'fx-open'").fetchone() == (4,)
    got = {(f.rel, f.line): f.matches for f in rep.open_findings}
    assert got == {("fx-notes/glossqy.md", 0): ("token",), ("fx-clips/fxone_fxtwo.mp3", 0): ("token",),
                   ("glossqy/fxplainq.mp3", 0): ("token",), ("fx-clips/fxtermq.mp3", 0): ("term",)}


def test_a_lower_store_repeating_a_higher_media_name_is_held(tmp_path):
    """@AC-cross_tier_scan-56. A higher clip's folder and file names are items; the layout's
    folder and a text file's name aren't."""
    files = with_files(**{
        "fx-c": {"media/fxfolderq/fxclip_nameq.mp3": CLIP, "fxtextnameq.md": "fxbodyq line\n"},
        "fx-open": {"fx-notes.md": "it says fxclip nameq here\nfxfolderq\nmedia\nfxtextnameq\n",
                    "fx-other/fxclip-nameq.txt": "nothing\n"}})
    rep = run(tmp_path, files)
    assert {(f.rel, f.line): f.matches for f in rep.open_findings} == {
        ("fx-notes.md", 1): ("token",), ("fx-notes.md", 2): ("value",),
        ("fx-other/fxclip-nameq.txt", 0): ("token",)}


def test_a_name_of_numbers_or_one_letter_holds_nothing(tmp_path):
    """@AC-cross_tier_scan-57. Number runs and single letters stay unscreened in a name."""
    files = with_files(**{
        "fx-c": {"fx-clips/0042.mp3": CLIP, "fx-clips/q.mp3": CLIP,
                 "fx-c-more.yaml": "entries:\n- id: fxm1\n  gloss: '0042'\n  fxw: q\n"},
        "fx-open": {"fx-notes.md": "0042\nq\n", "fx-clips/0042.mp3": CLIP,
                    "fx-clips/00_42.mp3": CLIP, "fx-clips/q.mp3": CLIP}})
    # `fx-clips`, the folder both stores use, is fx-c's item; fx-c releases it once.
    rep = run(tmp_path, files, {**FIELD_NAMES, "fx-open": FIELD_NAMES["fx-open"] | {"fx clips"}})
    assert where(rep) == set()


def test_a_release_clears_a_names_words_as_in_text(tmp_path):
    """@AC-cross_tier_scan-58. A grant covers a name's words exactly as a line's."""
    files = with_files(**{"fx-open": {"fx-clips/glossqy.mp3": CLIP, "fx-notes.md": "glossqy\n"}})
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    assert where(run(tmp_path / "a", files)) == {("fx-open", "fx-clips/glossqy.mp3", 0),
                                                 ("fx-open", "fx-notes.md", 1)}
    rep = run(tmp_path / "b", files, {**FIELD_NAMES, "fx-open": FIELD_NAMES["fx-open"] | {"glossqy"}})
    assert where(rep) == set()
    assert {(f.rel, f.accepted) for f in rep.findings if "glossqy" in f.rel or f.rel == "fx-notes.md"} == {
        ("fx-clips/glossqy.mp3", True), ("fx-notes.md", True)}


def test_no_passage_runs_from_a_name_into_the_file(tmp_path):
    """@AC-cross_tier_scan-59. A name is its own run of words."""
    files = with_files(**{"fx-open": {"alpha_beta.md": "gamma delta epsilon\n",
                                      "beta_gamma_delta_epsilon_zeta.mp3": CLIP}})
    rep = run(tmp_path, files)
    assert {(f.rel, f.line): f.matches for f in rep.open_findings} == {
        ("beta_gamma_delta_epsilon_zeta.mp3", 0): ("passage",)}


def test_a_picture_is_screened_by_its_description_and_held_without_one(tmp_path):
    """@AC-cross_tier_scan-60."""
    from test_image_text import jpeg, tiff
    files = with_files(**{
        "fx-c": {"fx-c-more.yaml": "entries:\n- id: fxm1\n  gloss: fxone fxtwo\n"},
        "fx-open": {"fx-pics/fxplainq.jpg": jpeg(tiff(b"Fx drawing that shows fxone fxtwo plainly.")),
                    "fx-pics/fxcleanq.jpg": jpeg(tiff(b"Fx drawing of nothing hidden.")),
                    "fx-pics/fxbareq.jpg": jpeg(None), "fx-pics/fxmovingq.gif": b"GIF89a\xff\x00"}})
    reg, _, out = setup(tmp_path, files)
    everything = {"fx-open": {"fxone fxtwo", "fxbareq", "fx pics fxbareq", scan.UNDESCRIBED}}
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})
        released = scan.scan(db, reg, {"fx-c": {**FIELD_NAMES, **everything}, "fx-a": A_FIELD_NAMES})
        got = {(f.rel, f.line): f.matches for f in rep.open_findings if f.rel.startswith("fx-pics/")}
        assert got == {("fx-pics/fxplainq.jpg", 1): ("token",),
                       ("fx-pics/fxbareq.jpg", 0): (scan.UNDESCRIBED,),
                       ("fx-pics/fxmovingq.gif", 0): (scan.UNDESCRIBED,)}
        bare = next(f for f in rep.open_findings if f.rel == "fx-pics/fxbareq.jpg")
        assert set(bare.hidden) == {"fx-a", "fx-c"} and bare.id and not bare.cleared
        # A release clears the described picture's line and never the picture that says nothing.
        assert {(f.rel, f.line) for f in released.open_findings if f.rel.startswith("fx-pics/")} == {
            ("fx-pics/fxbareq.jpg", 0), ("fx-pics/fxmovingq.gif", 0)}
    import sqlite3
    con = sqlite3.connect(out)
    con.execute("DROP TABLE undescribed_picture")
    con.commit()
    con.close()
    with adb.AudienceDB(out) as db, pytest.raises(scan.ScanError, match="rebuild"):
        scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})


def test_a_character_code_is_read_as_its_character(tmp_path):
    """@AC-cross_tier_scan-65. A code is no word; what it writes is still found."""
    files = with_files(**{
        "fx-c": {"fx-c-note.md": "fxqa&nbsp;&nbsp;&nbsp;fxpa fxpb fxqz fxqy fxqx\n",
                 "knowledge/fx-c-terms.yaml":
                 "tier: fx-c\nentries:\n- {id: t1, label: fxlabelq, variants: [fxt\u00e9rmq]}\n"},
        "fx-open": {"fx-notes.md": "other&nbsp;&nbsp;&nbsp;fxpa fxpb words\n"
                                   "fxpa&nbsp;fxpb&#160;fxqz&#xA0;fxqy&nbsp;fxqx\n"
                                   "it says fxt&eacute;rmq here\n"
                                   "it says fxt&eacutermq and fxt&nosuchname;rmq here\n"}})
    reg, out = term_setup(tmp_path, files)
    with adb.AudienceDB(out) as db:
        rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})
    got = {(f.line, f.matches) for f in rep.open_findings if f.rel == "fx-notes.md"}
    assert got == {(2, ("passage",)), (3, ("term",))}


def test_a_passage_is_found_alike_held_in_memory_or_looked_up(tmp_path, monkeypatch):
    """@AC-cross_tier_scan-4. A large tier's passages are asked of the database's index, a few
    runs at a time, and what is found is the same."""
    files = with_files(**{
        "fx-c": {"fx-table.md": "| fxvar | alpha beta gamma delta | eps zeta eta theta iota |\n"},
        "fx-open": {"fx-notes.md": "it said alpha beta gamma\ndelta epsilon, then\n",
                    "inside.md": "one two eps zeta eta theta iota three four five six seven\n",
                    "cells.md": "| eps zeta | eta theta iota |\n"}})
    reg, _, out = setup(tmp_path, files)

    def found():
        with adb.AudienceDB(out) as db:
            rep = scan.scan(db, reg, {"fx-c": FIELD_NAMES, "fx-a": A_FIELD_NAMES})
        return [(f.tier, f.rel, f.line, f.matches, f.hidden, f.entry, f.items) for f in rep.findings]

    held = found()
    assert {(r, n) for _, r, n, m, *_ in held if "passage" in m} == {("fx-notes.md", 1), ("inside.md", 1)}
    monkeypatch.setattr(scan, "PASSAGES_HELD", 0)
    monkeypatch.setattr(scan, "RUNS_AT_ONCE", 2)
    monkeypatch.setattr(scan, "_ASKED_AT_ONCE", 1)
    assert found() == held
