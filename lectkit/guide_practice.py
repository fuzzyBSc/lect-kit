"""Practice items from a chapter's practice section (features/chapter_practice.feature).

A consumer (knowledge/spec_build.md, "Practice in a chapter"): guides and tables in, a JSON
file per chapter out. A `chapters` family of the store's render/guides.yaml says what
there is to read in its `practice` section:

    heading      the heading the questions sit under: its text, or its line as a guide
                 writes it ("## Fx practice") where only a heading of that level counts
    answer       the summary of a fold that holds a question's answer
    folder       the site folder the item files go in. The family owns it
    group        a pattern for a line heading a group of questions. The first of its
                 groups that matched names the group; one that names none is named by
                 its place
    number       a pattern for a numbered question: group 1 is its number
    shown        a pattern for a line of the lect quoted in a question: group 1 is the line
    open         {field, value}: a block whose field holds that value is an open task
    options      how many options a choose item offers (4 unless given)
    extra_tiles  how many words of the chapter's other answers join a build item (2)
    storage_key  where a reader's browser keeps their progress
    earlier      {maximum, schedule}: a chapter's file names the chapters before it in
                 its edition that have items (by the order of the edition's contents
                 guide), so the engine can bring back up to `maximum` (3) items the reader missed there.
                 What was missed is known only to the reader's browser. With it each item
                 carries its gloss, which is the question when the item is asked away from
                 its page. `schedule` (in every chapter's file, the first's too) is a list
                 of numbers of days: a missed item comes back
                 once the first has passed, each right answer there moves it to the next,
                 and after the last it is kept as right; a wrong answer starts it again.
                 With no schedule a missed item comes back every time until it is right
    record       {kinds, maximum, known}: a further set for each chapter, made from the chapter's
                 citing blocks of those kinds, in every edition of the chapter: the lines
                 of the chapter's own lect first, then the others', `maximum` (6) at most. A
                 line is taken where its unit is held, it has a gloss, the practice
                 section doesn't already ask it, and (unless `known: false`) each of its
                 words is a word of a constructed line of the chapter. Each is asked as its
                 meaning or built from its words, turn about, and is judged in its own lect
    groups       {project, games: [pairs, tiles, bingo], pairs, cards, grid}: what a
                 chapter's practice offers a room of people, passed on as it is. `project`
                 shows one item at a time, large; the games are matching pairs (of `pairs`
                 lines and their meanings), the build items as a race, and bingo (`cards`
                 printed cards of `grid` by `grid` meanings, and a caller). In all of
                 them a pick is a suggestion, only the person leading shows the answer,
                 and nothing is judged, counted or kept. With it each item carries its
                 gloss, and the page has the second script (assets/chapter_groups.js).
                 Where the store marks the words of the lect (render/words.yaml), each item
                 also carries the marking of its line (`mark`: [language tag, syllables])
                 and of each tile (`tile_marks`), so the lines the games draw are sounded
                 as printed ones are
    print        {key}: the chapter's practice as a sheet to print, with no answer on it,
                 and where `key` is true the answers after it on a page of their own. With
                 it each item carries its gloss
    placement    {stops, name}: a check on each edition's contents page for a reader
                 coming back. The chapters of the edition, in the contents guide's order,
                 are cut after each chapter whose file stem `stops` (a pattern) finds;
                 each stretch gives one step: an item of its last chapter's own practice
                 (a recorded line first), the chapter the stretch starts at, and the
                 chapter it ends at. The engine asks the steps in order and, at the first
                 the reader doesn't know, names the chapter to start at. It keeps
                 nothing. The file is `<folder>/<name><edition suffix>.json` (`name`
                 defaults to "placement"). A stretch whose last chapter has no item that
                 can be asked joins the next
    wording      the words the engine shows, passed on as they are (the engine's scripts,
                 lectkit/assets/chapter_practice.js and chapter_groups.js, list the keys
                 they read)

A question's answer is the first block in its fold that holds one checked line: a block
the store maps to the `constructed`, `quote`, `sentence` or `wordlist` renderer, with one
entry. What the item is follows from the line and the question:

    choose   the question quotes the line: pick its meaning among the chapter's glosses
    build    a line of two words or more: put its words in order
    form     one word: give it

and where its answer came from follows from the database, never from the block:

    recorded     the block cites a unit that resolves, or the line is word for word the
                 unit its frame cites, or one that a citing block of the chapter cites,
                 in the same lect. The item carries that unit's citation block (`block`:
                 guide_blocks.Blocks.cited, as the chapter page prints it), which the
                 engine inserts as it is. A unit the citing-block checks don't accept is
                 not shown as recorded: a citing block the guide check would fault makes
                 no item, and a constructed line that matches only such a unit is built
                 or constructed. Both are counted
    built        a constructed line with a word only a cell of the lect builds
    constructed  a constructed line whose words are all recorded, listed or licensed

A constructed line with a word nothing places, or placed only outside its lect, and a cited
line whose unit is not held, become no item and are counted. Every answer carries the
matching key of each of its words (lectkit/matching.py) under the model's orthography, which
is written beside the items for the engine to key a reader's answer the same way.
"""
from __future__ import annotations

import json
import posixpath
import re
from dataclasses import dataclass, field
from html import escape, unescape
from pathlib import Path

from lectkit import guide_checks, guide_words
from lectkit.guide_blocks import CONF_REL, Entry, on_page
from lectkit.site import PageContext, RenderError, one_line

ASSETS = Path(__file__).resolve().parent / "assets"
SCRIPT, STYLE = "chapter_practice.js", "chapter_practice.css"
GROUPS = "chapter_groups.js"
ORTHOGRAPHY = "orthography.json"
CHECKED = ("constructed", "quote", "sentence", "wordlist")
UNKEYED = "?"          # before the folded spelling of a word the orthography can't key
_HEADING = re.compile(r"<h([1-6])([^>]*)>(.*?)</h\1>", re.S)
_TAG = re.compile(r"<[^>]+>")
_MARKS = re.compile(r"[*_`]")


def check_config(fam: dict) -> None:
    """Stop the render on a `practice` section the module can't read."""
    rule = fam.get("practice")
    if rule is None:
        return

    def bad(text: str) -> RenderError:
        return RenderError(f"{CONF_REL}: family {fam['name']}: practice: {text}")
    if fam.get("kind") != "chapters":
        raise bad("only a chapters family has practice")
    if not isinstance(rule, dict):
        raise bad("expected a mapping")
    for key in ("heading", "answer", "folder"):
        if not isinstance(rule.get(key), str) or not rule[key].strip():
            raise bad(f"needs {key!r}")
    for key in ("earlier", "record", "groups", "placement", "print"):
        if rule.get(key) is not None and not isinstance(rule[key], dict):
            raise bad(f"{key} must be a mapping")
    for key in ("group", "number", "shown"):
        if rule.get(key) is not None:
            try:
                ok = re.compile(str(rule[key])).groups >= 1
            except re.error:
                ok = False
            if not ok:
                raise bad(f"{key} must be a pattern with a group")
    days = (rule.get("earlier") or {}).get("schedule")
    if days is not None and (not isinstance(days, list) or not days or not all(
            isinstance(d, (int, float)) and not isinstance(d, bool) and d >= 0 for d in days)):
        raise bad("earlier: schedule must be a list of numbers of days, none below nothing")
    if rule.get("placement") is not None:
        try:
            re.compile(str(rule["placement"].get("stops") or "("))
        except re.error:
            raise bad("placement: stops must be a pattern") from None


def orthography(matcher) -> dict:
    """The model's orthography as the engine needs it to compute a matching key."""
    o = matcher.orth
    return {"graphemes": list(o.graphemes), "break_marker": o.break_marker,
            "segment_markers": list(o.segment_markers),
            "fold": {"case": bool(o.fold_case), "marks": bool(o.fold_marks)}, "unkeyed": UNKEYED}


@dataclass
class Fold:
    """One answer fold of a chapter's practice section, and what became of it."""
    id: str
    prompt: str
    blocks: list
    item: dict | None = None
    why: str = ""                 # why it is no item: "withheld: ..." or "reveal: ..."
    gloss: str = ""
    shown: set = field(default_factory=set)       # the lines its question quotes, as keys
    line: tuple = ()                              # its answer's keys


def _plain(text: str) -> str:
    return one_line(_MARKS.sub("", unescape(_TAG.sub("", text))))


class Practice:
    """The practice of every chapter of one family, worked out once for a render."""

    def __init__(self, site, fam: dict, ctx: PageContext):
        self.site, self.fam, self.ctx = site, fam, ctx
        self.rule: dict = fam["practice"]
        self.folder = self.rule["folder"].strip("/")
        self.b = site.blocks
        self.matcher = self.b.words.matcher
        self.rx = {k: re.compile(str(self.rule[k])) for k in ("group", "number", "shown")
                   if self.rule.get(k)}
        m = re.match(r"(#+)\s+(.*)", self.rule["heading"].strip())
        self.level = len(m.group(1)) if m else 0             # 0: a heading of any level
        self.heading = one_line(m.group(2) if m else self.rule["heading"])
        self.sets: dict[str, list[Fold]] = {}
        self.edition: dict[str, dict] = {}
        self.renamed: dict[str, int] = {}
        self.records: dict[str, list[dict]] = {}
        self.printed: set[int] = set()          # the items whose block is as its page prints it
        ctx.own_folder(self.folder)
        for rel in sorted(site.members(fam)):
            ed, contents = site.edition(fam, rel)
            if ed is None or contents:
                continue
            self.edition[rel] = ed
            self.sets[rel] = self._folds(rel, str(ed["lect"]) if ed.get("lect") else None)
        self._sisters()
        if isinstance(self.rule.get("record"), dict):
            for rel in self.sets:
                self.records[rel] = self._record(rel)

    # ── the chapter's recorded lines as a set of their own ──
    def _chapter_rels(self, rel: str) -> list[str]:
        """The editions of one chapter, this one first."""
        stem = Path(rel).stem.removesuffix(str(self.edition[rel].get("suffix") or ""))
        return [rel] + sorted(o for o, ed in self.edition.items() if o != rel
                              and Path(o).stem.removesuffix(str(ed.get("suffix") or "")) == stem)

    def _record(self, rel: str) -> list[dict]:
        rule, counts = self.rule["record"], self.ctx.counts
        kinds = {str(k) for k in rule.get("kinds") or []}
        lect = str(self.edition[rel].get("lect") or "")
        g = self.site.read[rel]
        known = {k for how, _, e in self._checked(g.blocks) if how == "constructed"
                 for k in self.keys(e.get("text"))}
        seen = {f.line for f in self.sets[rel] if f.line}
        found: list[tuple[bool, dict]] = []
        for other in self._chapter_rels(rel):
            blocks = [b for b in self.site.read[other].blocks if b.kind in kinds]
            for how, item, e in self._checked(blocks):
                row = self.b.resolve(item) if how != "constructed" else None
                shown = self.b.unit(row, e) if row is not None else {}
                text, gloss = shown.get("text", ""), shown.get("gloss", "")
                keys = tuple(self.keys(text))
                if row is None or not keys or not gloss or keys in seen:
                    if keys not in seen:
                        counts["practice: recorded lines not taken: not held or no gloss"] += 1
                    continue
                if not self.b.accepts_block(e.kind, item, row):
                    counts["practice: recorded lines not taken: the citing-block checks fault the block"] += 1
                    continue
                if rule.get("known", True) and not set(keys) <= known:
                    counts["practice: recorded lines not taken: a word the chapter doesn't use"] += 1
                    continue
                seen.add(keys)
                of = row["project_lect"] or row["lect"]
                found.append((of != lect, {"lect_id": of,
                    "source": "recorded", "block": self.b.cited(shown),
                    "lect": one_line(self.b.lect_names.get(of) or of), "gloss": gloss,
                    "answers": [{"text": text, "keys": list(keys)}]}))
        found.sort(key=lambda f: f[0])                      # the chapter's own lect first, in page order
        chosen = [it for _, it in found][:int(rule.get("maximum") or 6)]
        of_lect = {id(it): it.pop("lect_id") for it in chosen}
        glosses = list(dict.fromkeys(it["gloss"] for it in chosen))
        n_options = int(self.rule.get("options") or 4)
        for n, it in enumerate(chosen):
            words = [self.tile(w) for w in guide_words.words(it["answers"][0]["text"])]
            others = [x for x in glosses[n:] + glosses[:n] if x.casefold() != it["gloss"].casefold()]
            it["id"] = f"R{n + 1}"
            if others and (n % 2 == 0 or len(words) < 2):
                options = sorted([it["gloss"]] + others[:n_options - 1], key=str.casefold)
                it.update(type="choose", options=options, right=options.index(it["gloss"]))
            elif len(words) >= 2:
                it.update(type="build", tiles=sorted(words, key=lambda w: (self.keys(w)[0], w)))
            else:
                it["type"] = "form"
        for it in chosen:
            self._marks(it, of_lect[id(it)])
        return chosen

    def _print(self, items: list[dict], file: str) -> None:
        """Each recorded item's citation block as the page at `file` would print it
        (`guide_blocks.on_page`): names behind the reveal, words marked. Done once an item."""
        for item in items:
            if "block" in item and id(item) not in self.printed:
                self.printed.add(id(item))
                item["block"] = on_page(item["block"], self.site.speakers, self.ctx.tagger, file)

    def _marks(self, item: dict, lect: str | None) -> None:
        """Where a room's screens draw the item and the store marks the words of the lect,
        the marking of its line and of each of its tiles."""
        if not isinstance(self.rule.get("groups"), dict) or self.ctx.tagger is None:
            return
        line = self.ctx.mark(item["answers"][0]["text"], lect)
        if line:
            item["mark"] = list(line)
        if item.get("tiles"):
            item["tile_marks"] = [(self.ctx.mark(t, lect) or ("", ""))[1] for t in item["tiles"]]

    # ── keys ──
    def keys(self, text: object) -> list[str]:
        """The matching key of each word of a line; an unkeyed word by its folded spelling."""
        return [self.matcher.key(w) or UNKEYED + self.matcher.orth.fold(w)
                for w in guide_words.words(text)]

    def tile(self, word: str) -> str:
        return word.lower() if self.matcher.orth.fold_case else word

    # ── reading the source ──
    def _section(self, lines: list[str]) -> tuple[int, int]:
        head = re.compile(rf"^(#+)\s+{re.escape(self.heading)}\s*$")
        for i, ln in enumerate(lines):
            m = head.match(ln)
            if m and self.level in (0, len(m.group(1))):
                level = len(m.group(1))
                end = next((j for j in range(i + 1, len(lines))
                            if re.match(rf"^#{{1,{level}}}\s", lines[j])), len(lines))
                return i + 1, end
        return 0, 0

    def _folds(self, rel: str, lect: str | None) -> list[Fold]:
        g = self.site.read[rel]
        lines = g.prose.split("\n")
        start, end = self._section(lines)
        opener = re.compile(rf"<details[^>]*>\s*<summary>\s*{re.escape(self.rule['answer'].strip())}"
                            rf"\s*</summary>")
        out: list[Fold] = []
        seen: dict[str, int] = {}
        group, groups, since, i = "", 0, start, start
        cited = self._cited(g, lect)
        while i < end:
            if not opener.search(lines[i]):
                i += 1
                continue
            depth, j = 0, i
            while j < end - 1:
                depth += lines[j].count("<details") - lines[j].count("</details>")
                if depth <= 0:
                    break
                j += 1
            number, at = "", 0
            for n, ln in enumerate(lines[since:i]):
                m = self.rx["group"].match(ln) if "group" in self.rx else None
                if m:
                    groups += 1
                    group = next((x for x in m.groups() if x), f"g{groups}-")
                m = self.rx["number"].match(ln) if "number" in self.rx else None
                if m:
                    number, at = m.group(1), n
            fid = f"{group}{number}" if number else f"q{len(out) + 1}"
            seen[fid] = seen.get(fid, 0) + 1
            if seen[fid] > 1:
                self.renamed[rel] = self.renamed.get(rel, 0) + 1
                fid = f"{fid}-{len(out) + 1}"
            fold = Fold(fid, "\n".join(lines[since:i][at:]),
                        [b for b in g.blocks if i <= b.line - g.body_line <= j])
            if "shown" in self.rx:
                fold.shown = {tuple(self.keys(m.group(1))) for m in self.rx["shown"].finditer(fold.prompt)}
            self._answer(fold, lect, cited)
            out.append(fold)
            since = i = j + 1
        self._shape(out)
        return out

    def _checked(self, blocks: list) -> list[tuple[str, dict, Entry]]:
        """(renderer, entry, the entry by the store's field names) of each block that holds
        one checked line."""
        mapped = self.site.conf.get("blocks") or {}
        out = []
        for b in blocks:
            how = mapped.get(b.kind) or {}
            items = [x for x in b.items if isinstance(x, dict)]
            if how.get("as") in CHECKED and len(items) == 1 and len(b.items) == 1:
                out.append((how["as"], items[0], Entry(items[0], how.get("fields") or {}, b.kind)))
        return out

    def _cited(self, g, lect: str | None) -> dict[tuple, tuple]:
        """The lines the chapter's citing blocks cite in the lect, where the guide check
        faults none of the block: keys -> (unit, the block's entry)."""
        out: dict[tuple, tuple] = {}
        for how, item, e in self._checked(g.blocks):
            row = self.b.resolve(item) if how != "constructed" else None
            if row is not None and (row["project_lect"] or row["lect"]) == lect and e.get("text") \
                    and self.b.accepts_block(e.kind, item, row):
                out.setdefault(tuple(self.keys(e.get("text"))), (row, e))
        return out

    def _line(self, how: str, item: dict, e: Entry, lect: str | None, cited: dict) -> tuple[dict | None, str]:
        """(what a checked line comes to, or None; why it is withheld)."""
        text = one_line(e.get("text"))
        keys = self.keys(text)
        if not text or not keys:
            return None, "reveal: no checked line"
        got = {"text": text, "keys": keys}

        def recorded(row, entry: Entry) -> None:       # the unit's citation block, as a guide shows it
            got.update(source="recorded", block=self.b.cited(self.b.unit(row, entry)))
        if how != "constructed":
            row = self.b.resolve(item)
            if row is None:
                return None, "withheld: its source is not held"
            if not self.b.accepts_block(e.kind, item, row):
                return None, "withheld: the citing-block checks fault its block"
            recorded(row, e)
            return got, ""
        lect = self.b.lects.get(one_line(item.get(self.b.lect_field)).lower()) or lect
        placed = self.b.words.line(text, lect, e.get("licence"))
        hows = [h for _, h in placed]
        if "unplaced" in hows:
            return None, "withheld: a word nothing places"
        if "elsewhere" in hows:
            return None, "withheld: a word recorded or built only outside its lect"
        verdict, unit = guide_checks.frame_of(self.b.record, self.b.ways, item, e.fields)
        said = verdict == "ok" and (unit["project_lect"] or unit["lect"]) == lect \
            and self.keys(unit["written"]) == keys
        if said and not self.b.accepts(unit, lect):
            said = False
            self.ctx.counts["practice: lines not shown as recorded: the citing-block checks hold the unit back"] += 1
        if said:
            who = e.get("frame").get(e.fields.get("speaker", "speaker"))
            recorded(unit, Entry({"speaker": who} if who else {}, {}))
        elif tuple(keys) in cited:
            recorded(*cited[tuple(keys)])
        else:
            got.update(source="built" if "built" in hows else "constructed",
                       words=[[w, h] for w, h in placed])
        return got, ""

    def _answer(self, fold: Fold, lect: str | None, cited: dict) -> None:
        checked = self._checked(fold.blocks)
        if not checked:
            fold.why = "reveal: no checked line"
            return
        how, item, e = checked[0]
        rule = self.rule.get("open") if isinstance(self.rule.get("open"), dict) else {}
        if rule.get("field") and one_line(item.get(str(rule["field"]))) == one_line(rule.get("value")):
            fold.why = "reveal: an open task"
            return
        got, fold.why = self._line(how, item, e, lect, cited)
        if got is None:
            return
        fold.gloss, fold.line = one_line(e.get("gloss")), tuple(got["keys"])
        answers = [{"text": got.pop("text"), "keys": got.pop("keys")}]
        for how, item, e in checked[1:]:
            more, _ = self._line(how, item, e, lect, cited)
            if more is not None and more["keys"] not in [a["keys"] for a in answers]:
                answers.append({"text": more["text"], "keys": more["keys"]})
        fold.item = {"id": fold.id, **got, "answers": answers}
        if any(isinstance(self.rule.get(k), dict) for k in ("earlier", "groups", "placement", "print")) and fold.gloss:
            fold.item["gloss"] = fold.gloss

    def _shape(self, folds: list[Fold]) -> None:
        """Each item's type, with the options or tiles the chapter's other answers supply."""
        live = [f for f in folds if f.item]
        n_options = int(self.rule.get("options") or 4)
        n_extra = int(self.rule.get("extra_tiles") if self.rule.get("extra_tiles") is not None else 2)
        for at, f in enumerate(live):
            turned = live[at:] + live[:at]
            others = list(dict.fromkeys(o.gloss for o in turned
                                        if o.gloss and o.gloss.casefold() != f.gloss.casefold()))
            words = [self.tile(w) for w in guide_words.words(f.item["answers"][0]["text"])]
            if f.line in f.shown and f.gloss and others:
                options = sorted([f.gloss] + others[:n_options - 1], key=str.casefold)
                f.item.update(type="choose", options=options, right=options.index(f.gloss))
            elif len(words) >= 2:
                mine = set(f.line)
                extra = list(dict.fromkeys(
                    self.tile(w) for o in turned[1:] for w in guide_words.words(o.item["answers"][0]["text"])
                    if self.keys(w)[0] not in mine))
                f.item.update(type="build", tiles=sorted(
                    words + extra[:n_extra], key=lambda w: (self.keys(w)[0], w)))
            else:
                f.item["type"] = "form"

    def _sisters(self) -> None:
        """An item also carries the same question's line in a sister edition, where the two
        have one gloss and the question doesn't itself quote the sister's line."""
        by_chapter: dict[str, list[str]] = {}
        for rel, ed in self.edition.items():
            by_chapter.setdefault(Path(rel).stem.removesuffix(str(ed.get("suffix") or "")), []).append(rel)
        names = self.b.lect_names
        for rels in by_chapter.values():
            for rel in rels:
                for f in (f for f in self.sets[rel] if f.item):
                    for other in (o for o in rels if o != rel):
                        lect = self.edition[other].get("lect")
                        for g in self.sets[other]:
                            if g.item and g.id == f.id and g.gloss and g.line not in f.shown \
                                    and f.item["type"] != "choose" \
                                    and g.gloss.casefold() == f.gloss.casefold() \
                                    and list(g.line) not in [a["keys"] for a in f.item["answers"]]:
                                f.item.setdefault("also", []).append({
                                    "text": g.item["answers"][0]["text"], "keys": list(g.line),
                                    "lect": one_line(names.get(lect) or lect)})

    # ── writing ──
    def _named(self, file: str, rel: str) -> list[str]:
        """[file stem, title, link] of a chapter, for the page at `file`."""
        title = re.search(r"^#\s+(.+)$", self.site.read[rel].prose, re.M)
        return [Path(rel).stem, _plain(title.group(1)) if title else Path(rel).stem, self.site.href(file, rel)]

    def _before(self, file: str, before: list[str]) -> list[list[str]]:
        """[file stem, title, link] of each earlier chapter that has items."""
        return [self._named(file, rel) for rel in before
                if any(f.item for f in self.sets.get(rel) or []) or self.records.get(rel)]

    def placement(self, ed: dict, order: list[str], file: str, body: str) -> str:
        """An edition's contents page with the placement check at its end; the check's
        steps are written beside the items. `order` is the edition's chapters in order."""
        rule = self.rule.get("placement")
        if not isinstance(rule, dict):
            return body
        stops, steps, start = re.compile(str(rule["stops"])), [], None
        for rel in order:
            start = rel if start is None else start
            if not stops.search(Path(rel).stem):
                continue
            mine = (self.records.get(rel) or []) + [f.item for f in self.sets.get(rel) or [] if f.item]
            item = next((it for it in mine if it["type"] == "choose" or it.get("gloss")), None)
            if item is not None:
                steps.append({"item": item, "start": self._named(file, start), "stop": self._named(file, rel)})
                start = None
        if not steps:
            self.ctx.counts["practice: editions with no placement check: no stretch has an item"] += 1
            return body
        last = order.index(next(rel for rel in order if Path(rel).stem == steps[-1]["stop"][0]))
        wording = self.rule.get("wording") if isinstance(self.rule.get("wording"), dict) else {}
        name = f'{one_line(rule.get("name")) or "placement"}{ed.get("suffix") or ""}'
        self._print([s["item"] for s in steps], file)
        data = {"edition": one_line(ed.get("code")), "lect": one_line(ed.get("lect")), "w": wording, "steps": steps,
                "after": self._named(file, order[last + 1]) if last + 1 < len(order) else None}
        self.ctx.add_file(f"{self.folder}/{name}.json",
                          json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
        self._shared()
        self.ctx.counts["practice: placement steps"] += len(steps)
        up = posixpath.relpath(".", posixpath.dirname(file) or ".")
        return (f'{body}\n<details class="lkq-place"><summary>{escape(one_line(wording.get("place_summary")))}'
                f'</summary>\n<div class="lkq-placement" hidden '
                f'data-steps="{up}/{escape(self.folder)}/{escape(name)}.json" '
                f'data-orthography="{up}/{escape(self.folder)}/{ORTHOGRAPHY}" '
                f'data-failed="{escape(one_line(wording.get("failed")))}"></div>\n</details>'
                f'\n<script src="{up}/assets/{SCRIPT}" defer></script>')

    def embed(self, rel: str, file: str, body: str, before: list[str] | None = None) -> str:
        """The chapter's body with its answer folds marked and the practice mount under
        the section's heading; the chapter's item file is written beside the page. `before`
        is the chapters that come before it in its edition."""
        folds = self.sets.get(rel) or []
        items = [f.item for f in folds if f.item]
        counts = self.ctx.counts
        record = self.records.get(rel) or []
        head = next((m for m in _HEADING.finditer(body) if _plain(m.group(3)) == self.heading
                     and self.level in (0, int(m.group(1)))), None)
        if not items and not (record and head is not None):
            return self._tally(folds, body)
        end = len(body)
        if head is not None:
            nxt = re.compile(rf"<h[1-{head.group(1)}][\s>]").search(body, head.end())
            end = nxt.start() if nxt else len(body)
        opener = re.compile(rf"<details([^>]*)>(\s*<summary>\s*{re.escape(escape(self.rule['answer'].strip()))}"
                            rf"\s*</summary>)")
        found = list(opener.finditer(body, head.end(), end)) if head is not None else []
        if len(found) != len(folds):
            counts["practice: chapters whose answers don't line up with the page, left out"] += 1
            return body
        section = body[head.end():end]
        for m, f in reversed(list(zip(found, folds))):
            if f.item:
                a, z = m.start() - head.end(), m.end() - head.end()
                section = (section[:a] + f'<details{m.group(1)} data-lkq="{escape(f.id)}">{m.group(2)}'
                           + section[z:])
        ed = self.edition[rel]
        self._print(items + record, file)
        for item in items:
            self._marks(item, str(ed["lect"]) if ed.get("lect") else None)
        stem = Path(rel).stem
        up = posixpath.relpath(".", posixpath.dirname(file) or ".")
        data = {"chapter": stem, "edition": one_line(ed.get("code")), "lect": one_line(ed.get("lect")),
                "w": self.rule.get("wording") if isinstance(self.rule.get("wording"), dict) else {},
                "items": items}
        if record:
            data["record"] = record
            counts["practice: recorded lines asked as a set"] += len(record)
        earlier = self.rule.get("earlier")
        chapters = self._before(file, before or []) if isinstance(earlier, dict) else []
        if chapters:
            data["earlier"] = {"max": int(earlier.get("maximum") or 3), "chapters": chapters}
        if isinstance(earlier, dict) and earlier.get("schedule") is not None:
            data["schedule"] = earlier["schedule"]
        if isinstance(self.rule.get("print"), dict):
            data["print"] = {"key": bool(self.rule["print"].get("key"))}
        groups = isinstance(self.rule.get("groups"), dict)
        if groups:
            data["groups"] = self.rule["groups"]
        self.ctx.add_file(f"{self.folder}/{stem}.json",
                          json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
        self._shared()
        if groups and f"assets/{GROUPS}" not in self.ctx.more:
            self.ctx.add_file(f"assets/{GROUPS}", (ASSETS / GROUPS).read_text(encoding="utf-8"))
        wording = data["w"]
        drawn = " data-lectkit-drawn" if any("mark" in it for it in items + record) else ""
        mount = (f'\n<div class="lkq" hidden{drawn} data-items="{up}/{escape(self.folder)}/{escape(stem)}.json" '
                 f'data-orthography="{up}/{escape(self.folder)}/{ORTHOGRAPHY}" '
                 f'data-key="{escape(one_line(self.rule.get("storage_key")))}" '
                 f'data-failed="{escape(one_line(wording.get("failed")))}"></div>'
                 + (f'\n<script src="{up}/assets/{GROUPS}" defer></script>' if groups else "")
                 + f'\n<script src="{up}/assets/{SCRIPT}" defer></script>')
        counts["practice: chapters with items"] += 1
        for item in items:
            counts[f"practice items: {item['type']}"] += 1
            counts[f"practice items from: {item['source']}"] += 1
        counts["practice: item ids repeated and made distinct"] += self.renamed.get(rel, 0)
        self._tally(folds, "")
        return body[:head.end()] + mount + section + body[end:]

    def _tally(self, folds: list[Fold], body: str) -> str:
        for f in folds:
            if not f.item:
                kind, _, why = f.why.partition(": ")
                self.ctx.counts[f"practice answers {'withheld' if kind == 'withheld' else 'left a reveal'}"
                                f": {why}"] += 1
        return body

    def _shared(self) -> None:
        """What every chapter's practice shares: the orthography and the engine."""
        ctx = self.ctx
        if f"{self.folder}/{ORTHOGRAPHY}" in ctx.more:
            return
        ctx.add_file(f"{self.folder}/{ORTHOGRAPHY}",
                     json.dumps(orthography(self.matcher), ensure_ascii=False) + "\n")
        for name in (SCRIPT, STYLE):
            if f"assets/{name}" not in ctx.more:
                ctx.add_file(f"assets/{name}", (ASSETS / name).read_text(encoding="utf-8"))
