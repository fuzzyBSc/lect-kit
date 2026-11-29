"""Tests for lectkit.proposal, with real git checkouts of abstract stores (lect id fx)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from lectkit import proposal  # noqa: E402

FX_TIERS = """\
register: 1
tiers:
  - {id: fx-open, name: Open, sees: [], store: {path: stores/fx-open, remote: allowed}}
  - {id: fx-a, name: A, sees: [fx-open], store: {path: stores/fx-a, remote: none}}
  - {id: fx-p, name: P, sees: [fx-open], store: {path: stores/fx-p, remote: none}}
"""
REL = "lexicon/fx-nouns.yaml"
OPEN_LEX = "entries:\n- id: stemA\n  gloss: open gloss wordone\n"
A_LEX = "entries:\n- id: stemB\n  gloss: glossqy\n"
P_LEX = "entries:\n- id: stemP\n  gloss: glossqp\n"


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def setup(tmp_path, with_p=True):
    (tmp_path / "fx-tiers.yaml").write_text(FX_TIERS, encoding="utf-8")
    stores = {"fx-open": OPEN_LEX, "fx-a": A_LEX}
    if with_p:
        stores["fx-p"] = P_LEX
    for t, body in stores.items():
        f = tmp_path / "stores" / t / REL
        f.parent.mkdir(parents=True)
        f.write_text(body, encoding="utf-8")
    # Each higher tier has decided once that the field name it shares is not a leak.
    for t in stores:
        if t != "fx-open":
            kit = tmp_path / "stores" / t / ".lectkit" / "accepted_matches.yaml"
            kit.parent.mkdir(parents=True)
            # These stores declare no schema, so the field names a layer must repeat to add
            # to a list are content until granted (in a real store the schema makes them format).
            kit.write_text("fx-open: [gloss, entries]\n", encoding="utf-8")
    for t in stores:
        if t != "fx-open":
            git(tmp_path / "stores" / t, "init", "-q")   # each store is a checkout of its own
    low = tmp_path / "stores" / "fx-open"
    git(low, "init", "-q")
    git(low, "add", "-A")
    return tmp_path / "fx-tiers.yaml", low


def stage(low, rel, body):
    f = low / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(body, encoding="utf-8")
    git(low, "add", rel)


def test_a_clean_proposal_records_evidence(tmp_path):
    """@AC-proposal_scan-1. Every higher tier screens a clean tree; evidence goes in the git directory."""
    reg, low = setup(tmp_path)
    res = proposal.run(reg, "fx-open", low)
    assert sorted(v["screened_for"] for v in res.verdicts) == ["fx-a", "fx-p"]
    assert not res.held and res.gaps == []
    f = proposal.write_evidence(low, res)
    ev = json.loads(f.read_text(encoding="utf-8"))
    assert ev["tree"] == res.tree and ev["screened_for"] == ["fx-a", "fx-p"]
    assert ".git" in f.parts                       # never in the working tree


def test_a_staged_leak_is_held_by_the_tier_it_belongs_to_only(tmp_path):
    """@AC-proposal_scan-2. Only the tier the leak belongs to holds it, by file and line."""
    reg, low = setup(tmp_path)
    stage(low, "fx-notes.md", "fine\nglossqy here\n")
    res = proposal.run(reg, "fx-open", low)
    by = {v["screened_for"]: v for v in res.verdicts}
    assert by["fx-a"]["outcome"] == "hold"
    assert by["fx-a"]["locations"] == [{"rel": "fx-notes.md", "line": 2}]
    assert by["fx-p"]["outcome"] == "no_match"
    with pytest.raises(proposal.ProposalError):
        proposal.write_evidence(low, res)


def test_the_whole_tree_is_screened_not_only_the_change(tmp_path):
    """@AC-proposal_scan-3. A leak staged earlier is caught with an unrelated change."""
    reg, low = setup(tmp_path)
    stage(low, "fx-old.md", "glossqp\n")                 # already staged earlier
    stage(low, "fx-new.md", "unrelated\n")               # the change being made now
    res = proposal.run(reg, "fx-open", low)
    assert {v["screened_for"]: v["outcome"] for v in res.verdicts}["fx-p"] == "hold"


def test_the_index_is_screened_not_the_working_copy(tmp_path):
    """@AC-proposal_scan-4. The staged version is screened, not the working copy."""
    reg, low = setup(tmp_path)
    stage(low, "fx-notes.md", "glossqy\n")
    (low / "fx-notes.md").write_text("cleaned in the working copy only\n", encoding="utf-8")
    assert proposal.run(reg, "fx-open", low).held
    (low / "fx-draft.md").write_text("glossqy\n", encoding="utf-8")   # not staged
    git(low, "add", "fx-notes.md")
    assert not proposal.run(reg, "fx-open", low).held


def test_an_absent_higher_store_is_a_gap(tmp_path):
    """@AC-proposal_scan-8. An absent higher store is a gap; the command exits 2."""
    reg, low = setup(tmp_path, with_p=False)
    res = proposal.run(reg, "fx-open", low)
    assert res.gaps == ["fx-p"] and [v["screened_for"] for v in res.verdicts] == ["fx-a"]
    with pytest.raises(proposal.ProposalError, match="wasn't screened"):
        proposal.write_evidence(low, res)
    import scan_proposal as cli
    assert cli.main(["--register", str(reg), "--tier", "fx-open", "--repo", str(low)]) == 2


def test_the_checkout_must_be_the_registered_store(tmp_path):
    """@AC-proposal_scan-12. A checkout that isn't the registered store can't be scanned."""
    reg, _ = setup(tmp_path)
    other = tmp_path / "fx-elsewhere"
    other.mkdir()
    git(other, "init", "-q")
    with pytest.raises(proposal.ProposalError, match="isn't the store"):
        proposal.run(reg, "fx-open", other)


GOOD = {"screened_for": "fx-a", "outcome": "no_match", "basis": "pattern-scan",
        "by": "process:lect-kit-scan", "at": "2026-01-01T00:00:00+00:00", "tree": "t1",
        "locations": [], "causes": {}, "unapplied": []}


@pytest.mark.parametrize("bad", [
    {**GOOD, "note": "glossqy"},                              # anything extra is refused
    {**GOOD, "screened_for": "fx-p"},
    {**GOOD, "tree": "t2"},
    {**GOOD, "outcome": "clear"},                             # a pattern scan can't clear
    {**GOOD, "outcome": "hold"},                              # a hold names locations
    {**GOOD, "locations": [{"rel": "x", "line": 1}]},
    {**GOOD, "outcome": "hold", "locations": [{"rel": "x", "line": 1, "text": "glossqy"}]},
])
def test_the_egress_filter(bad):
    """@AC-proposal_scan-10. Anything but a fixed-shape verdict is refused."""
    with pytest.raises(proposal.ProposalError):
        proposal.accept_verdict(json.dumps(bad), "fx-a", "t1")
    with pytest.raises(proposal.ProposalError):
        proposal.accept_verdict("glossqy is the problem", "fx-a", "t1")
    assert proposal.accept_verdict(json.dumps(GOOD), "fx-a", "t1") == GOOD


def test_cli(tmp_path, capsys):
    """@AC-proposal_scan-1 @AC-proposal_scan-2. The command exits 0 with evidence, 1 on a hold, without the term."""
    import scan_proposal as cli
    reg, low = setup(tmp_path)
    assert cli.main(["--register", str(reg), "--tier", "fx-open", "--repo", str(low)]) == 0
    assert "[EVIDENCE]" in capsys.readouterr().out
    stage(low, "fx-notes.md", "glossqy\n")
    assert cli.main(["--register", str(reg), "--tier", "fx-open", "--repo", str(low)]) == 1
    out = capsys.readouterr().out
    assert "fx-notes.md:1: not allowed in fx-open" in out and "glossqy" not in out


# --- review findings ------------------------------------------------------------------

def test_a_skip_worktree_file_is_still_screened(tmp_path):
    """@AC-proposal_scan-4. A skip-worktree file is screened as staged."""
    reg, low = setup(tmp_path)
    stage(low, "fx-hidden.md", "glossqy\n")
    git(low, "update-index", "--skip-worktree", "fx-hidden.md")
    (low / "fx-hidden.md").unlink()
    assert proposal.run(reg, "fx-open", low).held


def test_filters_and_line_endings_dont_change_what_is_scanned(tmp_path):
    """@AC-proposal_scan-5. Filters and autocrlf don't change what is scanned."""
    reg, low = setup(tmp_path)
    (low / ".gitattributes").write_text("*.md filter=fxhide\n", encoding="utf-8")
    git(low, "config", "filter.fxhide.smudge", "echo smudged")
    git(low, "config", "core.autocrlf", "true")
    stage(low, ".gitattributes", "*.md filter=fxhide\n")
    stage(low, "fx-notes.md", "glossqy\n")
    res = proposal.run(reg, "fx-open", low)
    by = {v["screened_for"]: v for v in res.verdicts}
    assert by["fx-a"]["locations"] == [{"rel": "fx-notes.md", "line": 1}]


def test_a_symlink_in_the_tree_is_refused(tmp_path):
    """@AC-proposal_scan-7. A symbolic link stops the scan."""
    reg, low = setup(tmp_path)
    blob = subprocess.run(["git", "-C", str(low), "hash-object", "-w", "--stdin"],
                          input=b"fx-target", capture_output=True, check=True).stdout.decode().strip()
    git(low, "update-index", "--add", "--cacheinfo", f"120000,{blob},fx-link")
    with pytest.raises(proposal.ProposalError, match="symbolic links"):
        proposal.run(reg, "fx-open", low)


def test_evidence_names_the_scanned_tree_and_the_higher_state(tmp_path):
    """@AC-proposal_scan-11. Evidence names the tree and digests; a changed store changes its digest."""
    reg, low = setup(tmp_path)
    res = proposal.run(reg, "fx-open", low)
    ev = json.loads(proposal.write_evidence(low, res).read_text(encoding="utf-8"))
    tree = subprocess.run(["git", "-C", str(low), "write-tree"], capture_output=True,
                          text=True, check=True).stdout.strip()
    assert ev["tree"] == tree
    assert set(ev["higher_digests"]) == {"fx-a", "fx-p"} and ev["register_digest"]
    # A higher store that changes gives a different digest, so a hook can see the
    # evidence is stale.
    (tmp_path / "stores" / "fx-a" / "fx-a-more.md").write_text("glossqz\n", encoding="utf-8")
    again = proposal.run(reg, "fx-open", low)
    assert again.higher_digests["fx-a"] != ev["higher_digests"]["fx-a"]


def test_no_evidence_when_nothing_was_screened(tmp_path):
    """@AC-proposal_scan-8. With no higher store present, nothing is screened and no evidence is written."""
    reg_file = tmp_path / "fx-tiers.yaml"
    reg_file.write_text(FX_TIERS, encoding="utf-8")
    low = tmp_path / "stores" / "fx-open"
    low.mkdir(parents=True)
    git(low, "init", "-q")
    stage(low, REL, OPEN_LEX)
    res = proposal.run(reg_file, "fx-open", low)
    assert res.verdicts == [] and res.gaps == ["fx-a", "fx-p"]
    with pytest.raises(proposal.ProposalError, match="no higher tier"):
        proposal.write_evidence(low, res)


def test_a_screen_that_fails_never_passes(tmp_path, monkeypatch):
    """@AC-proposal_scan-13. A screen that can't run stops the scan."""
    reg, low = setup(tmp_path)
    (tmp_path / "stores" / "fx-a" / "fx-bad.yaml").write_text("a: [1\n", encoding="utf-8")
    with pytest.raises(proposal.ProposalError, match="couldn't run"):
        proposal.run(reg, "fx-open", low)


def test_no_more_screens_run_at_once_than_the_limit(tmp_path, monkeypatch):
    """@AC-proposal_scan-1. Higher tiers past the limit wait their turn, and every one still screens."""
    import threading
    reg, low = setup(tmp_path)
    real, lock, running, most = subprocess.run, threading.Lock(), [0], [0]

    def counted(cmd, *args, **kw):
        if str(proposal.SCREENER) not in cmd:
            return real(cmd, *args, **kw)
        with lock:
            running[0] += 1
            most[0] = max(most[0], running[0])
        try:
            return real(cmd, *args, **kw)
        finally:
            with lock:
                running[0] -= 1

    monkeypatch.setattr(proposal.subprocess, "run", counted)
    monkeypatch.setattr(proposal, "SCREENS_AT_ONCE", 1)
    res = proposal.run(reg, "fx-open", low)
    assert most[0] == 1
    assert sorted(v["screened_for"] for v in res.verdicts) == ["fx-a", "fx-p"] and not res.held


def test_egress_refuses_a_location_outside_the_tree():
    """@AC-proposal_scan-10. A location must be a path in the proposed tree and a line from 1,
    or 0 for the file's name."""
    held = {**GOOD, "outcome": "hold", "locations": [{"rel": "glossqy", "line": 1}]}
    with pytest.raises(proposal.ProposalError, match="proposed tree"):
        proposal.accept_verdict(json.dumps(held), "fx-a", "t1", {"fx-notes.md"})
    held = {**GOOD, "outcome": "hold", "locations": [{"rel": "fx-notes.md", "line": -1}]}
    with pytest.raises(proposal.ProposalError):
        proposal.accept_verdict(json.dumps(held), "fx-a", "t1", {"fx-notes.md"})
    held = {**GOOD, "outcome": "hold", "locations": [{"rel": "fx-notes.md", "line": 0}]}
    assert proposal.accept_verdict(json.dumps(held), "fx-a", "t1", {"fx-notes.md"})["locations"]


def test_an_empty_folder_is_not_a_higher_store(tmp_path):
    """@AC-proposal_scan-9. An empty folder at a higher store's path is a gap."""
    reg, low = setup(tmp_path, with_p=False)
    (tmp_path / "stores" / "fx-p").mkdir()                # there, but not a checkout
    res = proposal.run(reg, "fx-open", low)
    assert res.gaps == ["fx-p"]
    import scan_proposal as cli
    assert cli.main(["--register", str(reg), "--tier", "fx-open", "--repo", str(low)]) == 2
    assert not (low / ".git" / "lectkit" / "evidence").exists()


def test_a_submodule_in_the_tree_is_refused(tmp_path):
    """@AC-proposal_scan-7. A submodule stops the scan."""
    reg, low = setup(tmp_path)
    git(low, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},fx-sub")
    with pytest.raises(proposal.ProposalError, match="submodules"):
        proposal.run(reg, "fx-open", low)


def test_cli_exits_3_when_the_scan_cant_run(tmp_path, capsys):
    """@AC-proposal_scan-12. Outside the registered store the command exits 3."""
    import scan_proposal as cli
    reg, _ = setup(tmp_path)
    other = tmp_path / "fx-elsewhere"
    other.mkdir()
    git(other, "init", "-q")
    assert cli.main(["--register", str(reg), "--tier", "fx-open", "--repo", str(other)]) == 3
    assert "isn't the store" in capsys.readouterr().err


def test_a_screen_prints_a_verdict_and_nothing_else(tmp_path, capsys):
    """@AC-proposal_scan-14. screen_for_tier prints one verdict, or nothing and exits 3."""
    import screen_for_tier
    reg, low = setup(tmp_path)
    stage(low, "fx-notes.md", "glossqy\n")
    tree = proposal.staged_tree(low)
    export = tmp_path / "fx-export"
    export.mkdir()
    proposal.export_tree(low, tree, export)
    args = ["--register", str(reg), "--lower", "fx-open", "--export", str(export), "--tree", tree]
    assert screen_for_tier.main(args + ["--tier", "fx-a"]) == 0
    v = proposal.accept_verdict(capsys.readouterr().out, "fx-a", tree)
    assert v["outcome"] == "hold" and v["locations"] == [{"rel": "fx-notes.md", "line": 1}]
    assert screen_for_tier.main(args + ["--tier", "fx-open"]) == 3     # fx-open doesn't see itself
    assert capsys.readouterr().out == ""
    (tmp_path / "stores" / "fx-a" / "fx-bad.yaml").write_text("a: [1\n", encoding="utf-8")
    r = subprocess.run([sys.executable, "-E", str(proposal.SCREENER), *args, "--tier", "fx-a"],
                       capture_output=True, text=True)
    assert r.returncode == 3 and r.stdout == ""


def test_a_held_verdict_counts_its_causes(tmp_path):
    """@AC-proposal_scan-15. A verdict counts held lines by kind of match, and says nothing else."""
    reg, low = setup(tmp_path)
    stage(low, "fx-notes.md", "fine\nglossqy here\n")
    res = proposal.run(reg, "fx-open", low)
    v = {v["screened_for"]: v for v in res.verdicts}["fx-a"]
    assert sum(v["causes"].values()) >= 1 and set(v["causes"]) <= proposal.CAUSES
    with pytest.raises(proposal.ProposalError):
        proposal.accept_verdict(json.dumps({**v, "causes": {"glossqy": 1}}), "fx-a", v["tree"])


def test_a_higher_entry_written_into_the_same_file_is_still_held(tmp_path):
    """@AC-proposal_scan-16. A higher tier never restates: all its layer writes is its material."""
    reg, low = setup(tmp_path)
    stage(low, REL, OPEN_LEX + "- id: stemB\n  gloss: glossqy\n")    # fx-a's entry, same path
    by = {v["screened_for"]: v for v in proposal.run(reg, "fx-open", low).verdicts}
    assert by["fx-a"]["outcome"] == "hold"
    assert {loc["line"] for loc in by["fx-a"]["locations"]} >= {4, 5}
    assert by["fx-p"]["outcome"] == "no_match"


def test_an_identifier_a_higher_layer_attaches_with_is_its_material(tmp_path):
    """@AC-proposal_scan-16. fx-a attaching to fx-open's stemA makes stemA fx-a's material,
    whether fx-open has only staged its record or committed it, until fx-a releases it."""
    reg, low = setup(tmp_path)
    a = tmp_path / "stores" / "fx-a" / REL
    a.write_text("entries:\n- id: stemA\n  note: noteqa\n", encoding="utf-8")
    by = {v["screened_for"]: v for v in proposal.run(reg, "fx-open", low).verdicts}
    assert by["fx-a"]["outcome"] == "hold"                 # fx-open's own stemA line
    git(low, "-c", "user.name=fx", "-c", "user.email=fx", "commit", "-q", "-m", "fx")
    by = {v["screened_for"]: v for v in proposal.run(reg, "fx-open", low).verdicts}
    assert by["fx-a"]["outcome"] == "hold"                 # holding it already is no grant
    (tmp_path / "stores" / "fx-a" / ".lectkit" / "accepted_matches.yaml").write_text(
        "fx-open: [gloss, entries, stemA]\n", encoding="utf-8")
    by = {v["screened_for"]: v for v in proposal.run(reg, "fx-open", low).verdicts}
    assert by["fx-a"]["outcome"] == "no_match"             # released by fx-a


def test_kept_material_is_never_stale_and_stays_in_the_screening_tier(tmp_path):
    """@AC-proposal_scan-17. The cache is keyed on everything material comes from."""
    reg, low = setup(tmp_path)
    stage(low, "fx-notes.md", "a line about glossqz\n")
    assert not proposal.run(reg, "fx-open", low).held                 # warms the cache
    a = tmp_path / "stores" / "fx-a"
    kept = list((a / ".git" / "lectkit" / "material").glob("*.json.gz"))
    assert kept                                                     # in fx-a's git folder
    assert not [p for p in tmp_path.rglob("*.json.gz") if ".git" not in p.parts]
    assert not list((low / ".git").rglob("*.json.gz"))              # never the lower store
    (a / REL).write_text(A_LEX + "- id: stemC\n  gloss: glossqz\n", encoding="utf-8")
    by = {v["screened_for"]: v for v in proposal.run(reg, "fx-open", low).verdicts}
    assert by["fx-a"]["locations"] == [{"rel": "fx-notes.md", "line": 1}]
    for p in (a / ".git" / "lectkit" / "material").glob("*.json.gz"):
        p.write_bytes(b"damaged")
    by = {v["screened_for"]: v for v in proposal.run(reg, "fx-open", low).verdicts}
    assert by["fx-a"]["locations"] == [{"rel": "fx-notes.md", "line": 1}]


FX_PARADIGM = {
    "paradigm/lects.yaml": "lects:\n  - {id: fx1, name: Lect One, model: lects/fx1}\n",
    "paradigm/lects/fx1/phonology.yaml": "lect: fx1\northography: {graphemes: [s, t, e, m, a, f, x]}\n"
                                         "vowels: [e, a]\n",
    "paradigm/lects/fx1/lexicon.yaml": "lect: fx1\nwords:\n  - {id: stemA-lex, headword: stema, pos: verb}\n",
    "paradigm/lects/fx1/inflection.yaml": "lect: fx1\nslots:\n"
                                          "  - {id: s-one, pos: verb, allomorphs: [{form: sfx}]}\n",
}


def test_a_screen_builds_a_released_lexemes_forms(tmp_path):
    """@AC-proposal_scan-19. The forms are built inside the screen from the staged tree, kept
    in the screening tier's git folder, and a release that applies to nothing is reported by
    tier, line and reason."""
    from lectkit import hooks
    reg, low = setup(tmp_path, with_p=False)
    a = tmp_path / "stores" / "fx-a"
    (a / "notes").mkdir()
    (a / "notes" / "fx-a.yaml").write_text("root: stemA\n", encoding="utf-8")
    (a / ".lectkit" / "accepted_matches.yaml").write_text(
        "fx-open:\n- gloss\n- entries\n- lexeme:stemA-lex\n- lexeme:stemZ-lex\n", encoding="utf-8")
    for rel, body in FX_PARADIGM.items():
        stage(low, rel, body)
    stage(low, "fx-notes.md", "stemA-sfx\nstemA\n")
    res = proposal.run(reg, "fx-open", low)
    v = res.verdicts[0]
    held = {(x["rel"], x["line"]) for x in v["locations"]}
    assert ("fx-notes.md", 2) in held and ("fx-notes.md", 1) not in held
    assert v["unapplied"] == [{"tier": "fx-a", "line": 5, "why": "unknown"}]
    said = []
    hooks._report(res, said.append, "the commit")
    assert [s for s in said if s.startswith("[NOTE]")] == [
        "[NOTE] the commit: screened for fx-a: fx-a: .lectkit/accepted_matches.yaml:5: a lexeme "
        "release applies to nothing: it names no lexeme of the paradigm its tier reads"]
    kept = {p.name: p.stat().st_mtime_ns for p in (a / ".git" / "lectkit" / "material").iterdir()}
    assert len(kept) == 2                               # fx-a's material, and the built forms
    for store in (low, a):
        assert not (store / "data").exists()            # no store's database is read or written
    proposal.run(reg, "fx-open", low)
    assert {p.name: p.stat().st_mtime_ns for p in (a / ".git" / "lectkit" / "material").iterdir()} == kept
    # The egress filter takes a tier, a line and a reason code for each, and nothing else.
    for bad in ([{"tier": "fx-a", "line": 5, "why": "stemA"}], [{"tier": "stemA", "line": 5, "why": "unknown"}],
                [{"tier": "fx-a", "line": -1, "why": "unknown"}], "stemA",
                [{"tier": "fx-a", "line": 5, "why": "unknown", "text": "stemA"}]):
        with pytest.raises(proposal.ProposalError, match="unapplied"):
            proposal.accept_verdict(json.dumps({**v, "unapplied": bad}), "fx-a", v["tree"], None, {"fx-a"})
    with pytest.raises(proposal.ProposalError, match="unapplied"):       # no register: the screening tier only
        proposal.accept_verdict(json.dumps({**v, "unapplied": [{"tier": "fx-p", "line": 1, "why": "unknown"}]}),
                                "fx-a", v["tree"])


# --- releases across screens: three- and four-tier registers --------------------------------

FX4_TIERS = """\
register: 1
tiers:
  - {id: fx-open, name: Open, sees: [], store: {path: stores/fx-open, remote: allowed}}
  - {id: fx-a, name: A, sees: [fx-open], store: {path: stores/fx-a, remote: none}}
  - {id: fx-b, name: B, sees: [fx-open, fx-a], store: {path: stores/fx-b, remote: none}}
  - {id: fx-c, name: C, sees: [fx-open, fx-a, fx-b], store: {path: stores/fx-c, remote: none}}
"""
NOTES = ("a line with itemqa in it\n"          # 1: fx-a material, released by fx-a
         "a line with listedqz in it\n"        # 2: fx-a material, an entry of a list fx-a grants
         "a line with draftqa in it\n"         # 3: fx-a material, only drafted
         "a line with settingqa in it\n"       # 4: a value of fx-a's kit settings
         "a line with reportqa in it\n")       # 5: a word only in fx-a's reports folder


def fx4(tmp_path, monkeypatch, tiers=4, grant="fx-open: [itemqa, 'list:fxwords-v1']\n",
        b_words=None):
    """The four-tier register (or its first `tiers` tiers), each higher store a checkout of its
    own. fx-a's material holds every word the notes use; fx-b and fx-c hold only their own
    unless `b_words` gives fx-b more."""
    from lectkit import shared_lists, tiers as tiers_mod
    lists = tmp_path / "lists"
    lists.mkdir()
    (lists / "fxwords-v1.txt").write_text("listedqz\n", encoding="utf-8")
    monkeypatch.setattr(shared_lists, "LIST_DIR", lists)
    text = "\n".join(FX4_TIERS.splitlines()[:2 + tiers]) + "\n"
    (tmp_path / "fx-tiers.yaml").write_text(text, encoding="utf-8")
    stores = tmp_path / "stores"
    files = {
        "fx-open": {"fx-notes.md": NOTES},
        "fx-a": {"fx-a-words.yaml": "words: [itemqa, listedqz, draftqa]\n",
                 ".lectkit/accepted_matches.yaml": grant,
                 ".lectkit/proposed_grants.yaml": "fx-open: [draftqa]\n",
                 ".lectkit/fx-settings.yaml": "fxsetting: settingqa\n",
                 ".lectkit/reports/fx-report.txt": "reportqa\nwords: reportqa\n"},
        "fx-b": {"fx-b-words.yaml": f"words: [{', '.join(['itemqb', *(b_words or [])])}]\n"},
        "fx-c": {"fx-c-words.yaml": "words: [itemqc]\n"},
    }
    for t, fs in list(files.items())[:tiers]:
        for rel, body in fs.items():
            f = stores / t / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(body, encoding="utf-8")
        if t != "fx-open":
            git(stores / t, "init", "-q")
    reg = tiers_mod.load(tmp_path / "fx-tiers.yaml")
    assert reg.problems == []
    return reg, stores / "fx-open"


def held_lines(reg, tier, low_store):
    """The fx-notes.md lines a screen of fx-open for `tier` holds, from its verdict."""
    v = proposal.screen(reg, tier, "fx-open", low_store, "fx-tree")
    assert v["outcome"] == ("hold" if v["locations"] else "no_match")
    return {x["line"] for x in v["locations"] if x["rel"] == "fx-notes.md"}


def holders(reg, tier, low_store, line):
    """The tiers a screen for `tier` names for one held line: built as the screen builds."""
    import tempfile
    from lectkit import audience_db, layers, scan, tiers as tiers_mod
    view = tiers_mod.with_store(reg, "fx-open", low_store)
    hidden = {t for t in layers.order(reg, tier) if t != "fx-open"}
    with tempfile.TemporaryDirectory() as d:
        db_path = Path(d) / "fx.sqlite"
        audience_db.build(view, tier, db_path, source_tiers={"fx-open"}, model_tiers=hidden)
        with audience_db.AudienceDB(db_path) as db:
            rep = scan.scan(db, view, lows={"fx-open"})
    return next(f.hidden for f in rep.open_findings if (f.rel, f.line) == ("fx-notes.md", line))


def test_a_release_holds_in_every_screen_of_the_tier_it_names(tmp_path, monkeypatch):
    """@AC-proposal_scan-20. fx-a's release of its own material to fx-open, an item and a
    shared list, clears the line in the screens for fx-a, fx-b and fx-c alike."""
    reg, low = fx4(tmp_path, monkeypatch)
    for tier in ("fx-a", "fx-b", "fx-c"):
        held = held_lines(reg, tier, low)
        assert 1 not in held and 2 not in held, tier
    (tmp_path / "stores" / "fx-a" / ".lectkit" / "accepted_matches.yaml").write_text(
        "fx-open: [fx-open]\n", encoding="utf-8")                  # the release taken out
    for tier in ("fx-a", "fx-b", "fx-c"):
        assert {1, 2} <= held_lines(reg, tier, low), tier
        assert holders(reg, tier, low, 1) == ("fx-a",)


def test_a_release_never_covers_another_tiers_material(tmp_path, monkeypatch):
    """@AC-proposal_scan-21. fx-b's material holds what fx-a released: fx-a's release covers
    only fx-a's material, so the lines are held until fx-b releases them too."""
    reg, low = fx4(tmp_path, monkeypatch, b_words=["itemqa", "listedqz"])
    assert 1 not in held_lines(reg, "fx-a", low) and 2 not in held_lines(reg, "fx-a", low)
    for tier in ("fx-b", "fx-c"):
        assert {1, 2} <= held_lines(reg, tier, low), tier
        assert holders(reg, tier, low, 1) == ("fx-b", "fx-a")
        assert holders(reg, tier, low, 2) == ("fx-b", "fx-a")
    (tmp_path / "stores" / "fx-b" / ".lectkit").mkdir(exist_ok=True)    # its scan key is there
    (tmp_path / "stores" / "fx-b" / ".lectkit" / "accepted_matches.yaml").write_text(
        "fx-open: [itemqa, 'list:fxwords-v1']\n", encoding="utf-8")
    for tier in ("fx-b", "fx-c"):
        held = held_lines(reg, tier, low)
        assert 1 not in held and 2 not in held, tier


def test_a_draft_releases_nothing_in_any_screen(tmp_path, monkeypatch):
    """@AC-proposal_scan-22. fx-a's draft for fx-open is never applied, in any screen."""
    reg, low = fx4(tmp_path, monkeypatch)
    for tier in ("fx-a", "fx-b", "fx-c"):
        assert 3 in held_lines(reg, tier, low), tier


def test_a_screen_in_a_register_of_two_tiers_is_unchanged(tmp_path, monkeypatch):
    """@AC-proposal_scan-23. With fx-open and fx-a only: a release and a granted list clear
    their lines, and a draft doesn't."""
    reg, low = fx4(tmp_path, monkeypatch, tiers=2)
    assert list(reg.tiers) == ["fx-open", "fx-a"]
    held = held_lines(reg, "fx-a", low)
    assert 1 not in held and 2 not in held and 3 in held


def test_a_tiers_own_kit_folder_is_its_material_in_its_own_screen(tmp_path, monkeypatch):
    """@AC-proposal_scan-24, @AC-audience_db-11. fx-a's kit settings are fx-a's material
    whichever tier screens; its reports folder never is."""
    reg, low = fx4(tmp_path, monkeypatch)
    for tier in ("fx-a", "fx-b", "fx-c"):
        held = held_lines(reg, tier, low)
        assert 4 in held and 5 not in held, tier
        assert holders(reg, tier, low, 4) == ("fx-a",)
    (tmp_path / "stores" / "fx-a" / ".lectkit" / "accepted_matches.yaml").write_text(
        "fx-open: [itemqa, 'list:fxwords-v1', settingqa]\n", encoding="utf-8")
    for tier in ("fx-a", "fx-b", "fx-c"):
        assert 4 not in held_lines(reg, tier, low), tier


def test_granting_never_creates_a_finding_in_another_screen(tmp_path, monkeypatch):
    """@AC-proposal_scan-25. fx-b's grant and draft files are never fx-b's material: granting
    a word to fx-a leaves fx-open's screens as they were before the grant."""
    reg, low = fx4(tmp_path, monkeypatch, tiers=3)
    (low / "fx-notes.md").write_text("a line with itemqb in it\n"       # 1: fx-b material
                                     "a line with grantqy in it\n"      # 2: only in fx-b's grant file
                                     "a line with draftqy in it\n",     # 3: only in fx-b's draft file
                                     encoding="utf-8")
    before = {t: held_lines(reg, t, low) for t in ("fx-a", "fx-b")}
    assert before["fx-b"] == {1} and before["fx-a"] == set()
    kit = tmp_path / "stores" / "fx-b" / ".lectkit"
    kit.mkdir(exist_ok=True)
    (kit / "accepted_matches.yaml").write_text("fx-a: [itemqb, grantqy]\n", encoding="utf-8")
    (kit / "proposed_grants.yaml").write_text("fx-open: [draftqy]\n", encoding="utf-8")
    for t in ("fx-a", "fx-b"):
        assert held_lines(reg, t, low) == before[t], t
    assert holders(reg, "fx-b", low, 1) == ("fx-b",)


def test_a_staged_media_file_is_screened_by_its_name(tmp_path):
    """@AC-proposal_scan-26. A clip's bytes are never read; its name is line 0 of the clip."""
    reg, low = setup(tmp_path)
    f = low / "fx-clips" / "fx_glossqy.mp3"
    f.parent.mkdir()
    f.write_bytes(b"\xff\xfb\x90\x00\xff")
    git(low, "add", "fx-clips/fx_glossqy.mp3")
    by = {v["screened_for"]: v for v in proposal.run(reg, "fx-open", low).verdicts}
    assert {"rel": "fx-clips/fx_glossqy.mp3", "line": 0} in by["fx-a"]["locations"]
    assert by["fx-p"]["outcome"] == "no_match"


def test_kept_material_screens_as_freshly_worked_out_material_does(tmp_path):
    """@AC-proposal_scan-17. The kept rows hold what passages are cut from, and a screen from
    them finds what the first screen found."""
    import gzip
    reg, low = setup(tmp_path)
    a = tmp_path / "stores" / "fx-a"
    (a / "fx-a-note.md").write_text("fxqa fxqb fxqc fxqd fxqe fxqf\n", encoding="utf-8")
    stage(low, "fx-notes.md", "first\nthen fxqb fxqc fxqd fxqe fxqf again\n")

    def screened():
        by = {v["screened_for"]: v for v in proposal.run(reg, "fx-open", low).verdicts}
        return by["fx-a"]["locations"], by["fx-a"]["causes"]

    cold = screened()
    assert cold == ([{"rel": "fx-notes.md", "line": 2}], {"passage": 1})
    kept = b"".join(gzip.decompress(p.read_bytes())
                    for p in (a / ".git" / "lectkit" / "material").glob("*.json.gz"))
    assert b"fxqa fxqb fxqc fxqd fxqe fxqf" in kept and b"fxqb fxqc fxqd fxqe fxqf\"" not in kept.replace(
        b"fxqa fxqb fxqc fxqd fxqe fxqf\"", b"")
    assert screened() == cold
