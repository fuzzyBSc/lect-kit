"""The minimal pairs page (features/page_minimal_pairs.feature).

Recorded words that differ in one sound, contrast by contrast. A word is a lexeme's
headword with its segment markers taken out, and its sounds are its graphemes under the
store's orthography (lectkit/matching.py), so the page splits a word exactly as the build
keys it. A lexeme is a word here when lexeme_attestation has it attested in one of the
wording's lects. With no `drill` in its wording the page plays no sound: it holds no script
and no audio.

Where the wording has a `drill`, the site's words are marked (render/words.yaml) and the
site has sound (render/sound.yaml), the page opens with a listening drill
(lectkit/assets/minimal_pairs.js): two words of a pair are shown, one is played by the
site's synthesised sound without saying which, and the learner picks. The page says the
sound is synthesised, in the wording's words. Nothing is counted or kept: the script
stores nothing. The drill's words travel as a data block, each with the marks the site's
word marking gives it (PageContext.mark); a pair with a word the model can't divide is
left out of the drill and counted.

The wording file gives:

    lects          the lects whose record counts, in the order their names are shown
    contrasts      [{id, title, pairs: [[sound, sound], ...]}], in the order shown
    labels         sense, a pattern over {gloss}, {lects} and {headword} (needed);
                   count ({n}); none, shown where no contrast has a pair
    pos_notes      {part of speech: a note shown beside the headword}
    notes          paragraphs under the lede
    skip_capitals  true: a headword that begins with a capital is no word here
    bound          {slot, status}: a lexeme whose cells of that slot all have that status
                   is no word here
    meaning_separators  characters a gloss or sense is split at into meanings; two words
                   with a meaning in common are no pair
    orthography    the orthography file (the first, unless given)
    drill          the words of the listening drill, all needed: statement (that the sound
                   is synthesised), choose (the legend over the contrasts), all ({n}),
                   contrast ({title}, {n}), round_note ({title}), a, b (the names of the
                   two words), which, hidden (what stands for the word to pick), play,
                   pick ({form}), right ({form}), wrong ({form}), next, none; and
                   slow (optional: a second button that plays the word slowly, shown
                   where the site's sound has a `slow` factor)
"""
from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path

from lectkit import sound
from lectkit.guide_blocks import marks
from lectkit.hgrep import Orthography
from lectkit.matching import Matcher
from lectkit.pages.paradigm_pages import _fill
from lectkit.pages.trainer import _list, _map, _need, _orthography
from lectkit.site import Page, PageContext, RenderError, one_line

ASSETS = Path(__file__).resolve().parent.parent / "assets"
DRILL = ("statement", "choose", "all", "contrast", "round_note", "a", "b", "which", "hidden", "play",
         "pick", "right", "wrong", "next", "none")
DRILL_CSS = """
#lkm-drill{border:1px solid var(--line);border-radius:6px;padding:.6rem 1rem;margin:1rem 0}
.lkm-pick{border:1px solid var(--line);border-radius:6px;margin:.6rem 0;padding:.4rem .8rem}
.lkm-pick label{display:inline-block;margin-right:1rem}
.lkm-row{display:flex;flex-wrap:wrap;gap:.6rem;align-items:center;margin:.6rem 0}
.lkm-x{display:inline-block;min-width:2.2rem;text-align:center;font-size:1.3rem;font-weight:700;
border:2px dashed var(--accent);border-radius:6px;padding:0 .4rem}
.lkm-ab{font-size:.85rem;color:var(--mute)}
.lkm-result{min-height:1.5em;font-weight:600}
#lkm-drill button{font:inherit;padding:.35rem .8rem;border:1px solid var(--line);border-radius:4px;
background:var(--head);color:var(--fg);cursor:pointer}
#lkm-drill button:disabled{opacity:.55;cursor:default}
"""
CSS = """
.lkm-pair{display:flex;flex-wrap:wrap;gap:.75rem;margin:.6rem 0}
.lkm-word{flex:1 1 14rem;border:1px solid var(--line);border-radius:6px;padding:.5rem .8rem}
.lkm-form{font-size:1.3rem;font-weight:600}
.lkm-form mark{background:var(--attbg);color:var(--att);padding:0 .1rem}
.lkm-syl{display:block;font-size:.8rem;color:var(--mute)}
.lkm-sense{display:block;font-size:.92rem;color:var(--mute)}
.lkm-count{font-size:.9rem;font-weight:normal;color:var(--mute)}
"""


def _matcher(ctx: PageContext) -> Matcher:
    o = _orthography(ctx)
    return Matcher(Orthography(sorted(set(o["g"]), key=lambda g: (-len(g), g)), o["brk"],
                               o["marks"], bool(o["case"]), bool(o["strip"])))


def _contrasts(ctx: PageContext) -> tuple[list[tuple[str, str]], dict[frozenset, str]]:
    """([(id, title)], {the two sounds: contrast id})."""
    rows, by = [], {}
    for c in _list(ctx.wording.get("contrasts")):
        cid = _need(ctx, c, "id", "contrasts: id")
        rows.append((cid, _need(ctx, c, "title", f"contrasts: {cid}: title")))
        for pair in _list(_map(c).get("pairs")):
            by.setdefault(frozenset(str(s) for s in _list(pair)), cid)
    if not rows:
        raise RenderError(f"page {ctx.page}: its wording needs 'contrasts'")
    return rows, by


def _meanings(texts: list[str], separators: str) -> set[str]:
    out = set()
    for text in texts:
        parts = re.split("[" + re.escape(separators) + "]", text) if separators else [text]
        out |= {one_line(p).casefold() for p in parts if one_line(p)}
    return out


def words(ctx: PageContext, matcher: Matcher, lects: list[str]) -> dict[str, dict]:
    """form -> {sounds, senses: [{id, headword, gloss, lects, meanings, pos}]}."""
    con, wording = ctx.con, ctx.wording
    recorded: dict[str, list[str]] = {}
    for r in con.execute("SELECT lexeme_id, lect FROM lexeme_attestation WHERE attested > 0"):
        if r[1] in lects:
            recorded.setdefault(r[0], []).append(r[1])
    bound = _map(wording.get("bound"))
    unfree: set[str] = set()
    if bound.get("slot"):
        cells: dict[str, set[str]] = {}
        for r in con.execute("SELECT f.lexeme_id, a.status FROM form f JOIN cell_attestation a"
                             " ON a.form_id = f.id WHERE f.slot = ?", (str(bound["slot"]),)):
            cells.setdefault(r[0], set()).add(r[1])
        unfree = {lid for lid, st in cells.items() if st == {str(bound.get("status"))}}
    senses: dict[str, list[str]] = {}
    for r in con.execute("SELECT lexeme_id, sense FROM lexeme_sense ORDER BY lexeme_id, ord"):
        senses.setdefault(r[0], []).append(one_line(r[1]))
    pos: dict[str, list[str]] = {}
    for r in con.execute("SELECT lexeme_id, pos FROM lexeme_pos ORDER BY lexeme_id, ord"):
        pos.setdefault(r[0], []).append(one_line(r[1]))
    separators = str(wording.get("meaning_separators") or "")
    out: dict[str, dict] = {}
    for r in con.execute("SELECT id, headword, gloss FROM lexeme ORDER BY id"):
        hw, gloss = one_line(r["headword"]), one_line(r["gloss"])
        if r["id"] not in recorded or not hw or not gloss or r["id"] in unfree:
            continue
        if wording.get("skip_capitals") and hw[:1].isupper():
            continue
        sounds = matcher.split(hw)
        if sounds is None:
            ctx.counts["headwords outside the orthography"] += 1
            continue
        out.setdefault(matcher.key(hw), {"sounds": sounds, "senses": []})["senses"].append({
            "id": r["id"], "headword": hw, "gloss": gloss, "pos": pos.get(r["id"], []),
            "lects": sorted(recorded[r["id"]], key=lects.index),
            "meanings": _meanings([gloss, *senses.get(r["id"], [])], separators)})
    return out


def one_word(ctx: PageContext, matcher: Matcher, lex: dict[str, dict]) -> set[frozenset]:
    """Pairs of lexemes the register calls one word: a variant of one spells the other."""
    by_form = {form: [s["id"] for s in w["senses"]] for form, w in lex.items()}
    links = set()
    for r in ctx.con.execute("SELECT lexeme_id, form FROM lexeme_variant"):
        for other in by_form.get(matcher.key(one_line(r[1])) or "", []):
            if other != r[0]:
                links.add(frozenset((r[0], other)))
    return links


def pairs(ctx: PageContext, lex: dict[str, dict], by: dict[frozenset, str], links: set[frozenset]) -> list[dict]:
    """Every two words that differ in one sound of a named contrast."""
    by_len: dict[int, list[str]] = {}
    for form in sorted(lex):
        by_len.setdefault(len(lex[form]["sounds"]), []).append(form)
    out = []
    for group in by_len.values():
        for i, fa in enumerate(group):
            ta = lex[fa]["sounds"]
            for fb in group[i + 1:]:
                tb = lex[fb]["sounds"]
                diff = [k for k in range(len(ta)) if ta[k] != tb[k]]
                cid = by.get(frozenset((ta[diff[0]], tb[diff[0]]))) if len(diff) == 1 else None
                if not cid:
                    continue
                sa, sb = lex[fa]["senses"], lex[fb]["senses"]
                if any(frozenset((x["id"], y["id"])) in links for x in sa for y in sb):
                    ctx.counts["pairs left out: one word"] += 1
                elif any(x["meanings"] & y["meanings"] for x in sa for y in sb):
                    ctx.counts["pairs left out: shared meaning"] += 1
                else:
                    out.append({"contrast": cid, "at": diff[0], "a": fa, "b": fb})
    return out


def render(ctx: PageContext) -> str:
    wording = ctx.wording
    labels = _map(wording.get("labels"))
    sense = _need(ctx, labels, "sense", "labels: sense")
    lects = [str(x) for x in _list(wording.get("lects"))]
    if not lects:
        raise RenderError(f"page {ctx.page}: its wording needs 'lects'")
    contrasts, by = _contrasts(ctx)
    matcher = _matcher(ctx)
    names = dict(ctx.con.execute("SELECT id, name FROM lect"))
    lex = words(ctx, matcher, lects)
    found = pairs(ctx, lex, by, one_word(ctx, matcher, lex))
    notes = _map(wording.get("pos_notes"))

    def word(form: str, at: int) -> str:
        w = lex[form]
        parts = _spelt(matcher, w["sounds"])
        spelt = "".join(f"<mark>{escape(g)}</mark>" if n == at else escape(g) for n, g in enumerate(parts))
        got = ctx.mark("".join(parts), w["senses"][0]["lects"][0])
        if got is not None and len(got[1].split()) == 1:     # one word, marked whole around the differing sound
            spelt = f'<span lang="{escape(got[0])}" data-syl="{escape(got[1])}">{spelt}</span>'
        row = ctx.con.execute("SELECT syllables FROM syllabification WHERE word = ?", (form,)).fetchone()
        lines = []
        for s in w["senses"]:
            head = [s["headword"]] if s["headword"] != form else []
            head += [one_line(notes[p]) for p in s["pos"] if notes.get(p)]
            text = _fill(sense, gloss=s["gloss"], headword=s["headword"],
                         lects=", ".join(one_line(names.get(x) or x) for x in s["lects"]))
            lines.append(f'<span class="lkm-sense">{escape(" ".join([*head, text]))}</span>')
        return (f'<div class="lkm-word"><span class="lkm-form">{spelt}</span>'
                + (f'<span class="lkm-syl">{escape(row[0])}</span>' if row and row[0] else "")
                + "".join(lines) + "</div>")

    toc, sections = [], []
    for cid, title in contrasts:
        mine = [p for p in found if p["contrast"] == cid]
        if not mine:
            continue
        ctx.counts[f"pairs: {cid}"] = len(mine)
        count = _fill(labels.get("count") or "{n}", n=len(mine))
        toc.append(f'<a href="#mp-{escape(cid)}">{escape(title)}</a>')
        sections.append(
            f'<h2 id="mp-{escape(cid)}">{escape(title)} <span class="lkm-count">{escape(count)}</span></h2>\n'
            + "".join(f'<div class="lkm-pair">{word(p["a"], p["at"])}{word(p["b"], p["at"])}</div>\n'
                      for p in mine))
    ctx.counts["pairs"] = len(found)
    ctx.counts["words"] = len(lex)

    def lines(form: str) -> list[str]:
        """What the drill shows under a word: a line for each sense, as the list has them."""
        out = []
        for s in lex[form]["senses"]:
            head = [s["headword"]] if s["headword"] != form else []
            head += [one_line(notes[p]) for p in s["pos"] if notes.get(p)]
            out.append(" ".join([*head, _fill(sense, gloss=s["gloss"], headword=s["headword"],
                                              lects=", ".join(one_line(names.get(x) or x) for x in s["lects"]))]))
        return out

    drill = _drill(ctx, lex, found, contrasts, matcher, lines)
    body = (drill + "".join(f'<p class="note">{marks(p)}</p>\n' for p in _list(wording.get("notes")) if one_line(p))
            + (f'<nav class="toc">{"".join(toc)}</nav>\n' + "".join(sections) if sections
               else f'<p>{escape(one_line(labels.get("none")))}</p>\n'))
    ctx.counts += type(ctx.counts)()            # drop the counts that stayed at nothing
    return ctx.shell(body, CSS + (DRILL_CSS if drill else ""))


def _drill(ctx: PageContext, lex: dict, found: list[dict], contrasts: list, matcher: Matcher, lines) -> str:
    """The listening drill's mount, data and script; nothing where the wording has no drill,
    the site's words aren't marked or the site has no sound."""
    conf = ctx.wording.get("drill")
    if not isinstance(conf, dict) or not found:
        return ""
    W = {key: _need(ctx, conf, key, f"drill: {key}") for key in DRILL}
    if one_line(conf.get("slow")):
        W["slow"] = one_line(conf["slow"])
    if ctx.tagger is None or sound.load_config(ctx.store) is None:
        ctx.counts["drill left out: the site's words aren't marked or it has no sound"] = 1
        return ""
    at = {cid: i for i, (cid, _) in enumerate(contrasts)}
    words_: dict[str, int] = {}
    rows, out = [], []
    for p in found:
        pair = []
        for form in (p["a"], p["b"]):
            spelt = "".join(_spelt(matcher, lex[form]["sounds"]))
            got = ctx.mark(spelt, lex[form]["senses"][0]["lects"][0])
            if got is None or len(got[1].split()) != 1:
                break
            pair.append((form, {"f": spelt, "l": got[0], "s": got[1], "n": lines(form)}))
        else:
            for form, row in pair:
                if form not in words_:
                    words_[form] = len(rows)
                    rows.append(row)
            out.append([at[p["contrast"]], words_[p["a"]], words_[p["b"]]])
            continue
        ctx.counts["drill: pairs with a word the model can't divide"] += 1
    if not out:
        return ""
    ctx.counts["drill: pairs"] = len(out)
    data = {"w": W, "contrasts": [list(c) for c in contrasts], "words": rows, "pairs": out}
    return (f'<section id="lkm-drill" {sound.DRAWN} hidden></section>\n'
            f'<script type="application/json" id="lkm-data">'
            f'{json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", chr(92) + "u003c")}</script>\n'
            f'<script>{(ASSETS / "minimal_pairs.js").read_text(encoding="utf-8")}</script>\n')


def _spelt(matcher: Matcher, sounds: tuple[str, ...]) -> list[str]:
    """Each sound as it is written in the word: the break marker goes before a sound that
    would otherwise read as part of another."""
    out, run = [], []
    for g in sounds:
        if run and matcher._fuses(run[-matcher._longest:], g):
            out.append(matcher.orth.break_marker + g)
            run = []
        else:
            out.append(g)
        run.append(g)
    return out


PAGE = Page("minimal-pairs", render)
