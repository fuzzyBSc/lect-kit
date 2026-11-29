"""Sentence builders for a chapter's grammar points (features/sentence_builders.feature).

A consumer (knowledge/spec_build.md, "Sentence builders"): the store's syllabus and the
`construction`, `construction_role` and `form` tables in, a JSON file per chapter out. A
builder shows one sentence of a grammar pattern whose words a reader switches: a head word
in one of its cells, and a word for each role in the cell that marks the role. It offers
only words and cells the syllabus says the chapter has reached, in the edition's lect, and
every form says whether the join found it recorded.

A `chapters` family of the store's render/guides.yaml says what there is in `builders`:

    syllabus     the path of the store's syllabus, a YAML file. With no such file the
                 chapters render without builders, which is counted
    folder       the site folder the builder files go in. The family owns it
    fields       the syllabus's own names for: chapters (the list, in order), id, points,
                 builder (a point's builder spec), slots (a point's), words (a chapter's
                 {edition code: [lexeme]}), shared_words (lists on a chapter, for every
                 edition), point_words (lists on a point), always_slots, always_words
    specification  the builder spec's own names for: roles (the role macros the sentence
                 shows), optional (those a reader may leave out), unsaid (macros the clause
                 has and the builder never shows), lexemes (the only head words), slots
                 (the only head cells), class, subtype (of the head word's paradigm), kinds
                 (the kinds of word a role admits: a list for every role but the subject,
                 or {macro: [kind]}), only ({macro: [lexeme]}), editions, section, and for
                 builders of other shapes: word (the cells of a builder that shows one word
                 and its endings; `only` is then a list of lexemes), finals (the classes its
                 words are of), marked (the values of the store's `marked_property` its
                 words have), fixed (a lexeme put before the sentence, or {lexeme, cell},
                 or a list of these: the first reached), fixed_menu ([{lexeme, sets}]: a
                 menu of such words, each naming the head cell it goes with), clitic
                 ({cells, on}: the cells that carry a clitic, on the fixed word where `on`
                 is the store's `fixed_role`, else on the role of that macro), role_cells
                 ({macro: cell}: a role whose words all stand in one cell), either (a list
                 of specs: the first the edition can fill), clauses (a list of specs:
                 the clauses of one builder), join (how the clauses' lines are joined into
                 one, a template), pairs ([[lexeme, lexeme]]: the head word of one clause
                 that goes with a head word of the other), english ({cell: template} for
                 the point's own line of a cell, as `english.cells` below; under the
                 store's `wrap` name, the template its fixed word puts round the line),
                 reorder (true: the reader may change the order of the words), ask (true:
                 the builder opens as a question)
    parts        the store's names for the keys inside those values: lexeme, cell, sets,
                 on, cells, wrap, english (a fixed-menu word's own wrap template), subject
                 (under a clitic, {cell: the subject's gloss, or {gloss, kind}}: the
                 subject a clitic in that cell stands for). Each defaults to its own name
    question     {lexeme, cell, not_cells}: the word that makes a sentence a question, as
                 its headword or in a cell. Where the chapter has reached it, a builder
                 has a switch that puts it first; `not_cells` are head cells with none
    gloss_rules  [{match, add}]: a lexeme whose whole gloss `match` finds has `add` put
                 after its cut gloss; [{strip}]: what the pattern finds in a cut gloss is
                 taken out
    english      how the line under the sentence is made (lectkit/assets/sentence_builder.js
                 sets out every key). Passed on as it is. With none the line is the
                 construction's gloss frame; `show: false` leaves the line out
    fixed_role   the name of the role a fixed word is shown as (default `fixed`)
    marked_property  the lexeme property `marked` is read against
    word_kinds   the kinds a word builder, and a role given one cell, admit where the
                 point names none
    ignore       keys of a spec the builder does without. A spec with any other key the
                 `specification` mapping doesn't name gets no builder, and is counted
    cells        [{match, closed, taught}]: a marking's slot that fully matches `match`
                 is reached once the syllabus slot `taught` is (never needed where the
                 rule gives none), and where `closed` is given it names a cell of a closed
                 table: a reached lexeme of a family stands for the family, and the word
                 shown is the headword of the lexeme filling that cell. `{1}` is the
                 pattern's first group. A slot no rule matches is taught under its own name
    hosts        {host: [{kind, pos: [..], property: {name: [value]}, macros: [..],
                 open, uncapped}]}: the ways a lexeme fills a marking's host. `macros`
                 limits a way to roles of those macros; `open` frees it from the role's
                 own restriction; `uncapped` keeps every such word on a menu
    admits       {role, property}: a role whose data lists values under `role` takes only
                 lexemes with one of them as `property`
    must_show    macros a builder can't leave out unless its spec says they go unsaid
    subject      macros in order: the first a spec shows is its subject
    headless     {word, macros}: a construction no word licenses is offered where the spec
                 lists `word` among its lexemes or shows one of `macros`
    cap          the most words of one kind on a menu, newest first
    gloss_until  marks a menu's gloss is cut at
    head         `first` puts the head word before the roles' words; otherwise it is last
    place        {under, number}: a builder is mounted at the end of the section whose
                 heading, under the heading `under`, gives its point's number as group 1
                 of `number`
    recorded     {maximum}: each clause carries, `maximum` (10) at most, the sentences it can build
                 that a held unit of the edition's lect bears out: a frame, a head cell and
                 a word of each role (a role the reader may leave out is left out where no
                 unit holds one of its words), with the shortest unit that holds the
                 matching key of every word shown, as its citation block: the one a
                 guide's citing block of that unit shows (guide_blocks.Blocks.cited). A
                 unit the citing-block checks would reject is not offered: one a citation
                 of its own place doesn't name alone, one whose document doesn't attest,
                 and one the project gives no lect or another lect. The builder opens on
                 the first and shows the block whenever its words are chosen
    colours      true: each role's word, its menu and its phrase in the line under the
                 sentence share a colour class, and the head word has its own

Where the store marks the words of the lect (render/words.yaml), every form a builder offers
carries its syllables as that marking gives them (`syl`, and a head cell's fourth item), the
file carries the lect's language tag (`lang`) and the mount says forms are drawn, so the
site's sound plays each word of a built sentence. Where the store's `english` rules name
`clitics`, or a point's clitic names the subjects its cells stand for (carried on as
`clitic_subject`), each frame says whether every construction of it leaves the subject's
role optional (`subject_open`), so a clitic can stand in for the subject in the line.
    wording      the words the engine shows, passed on as they are
                 (lectkit/assets/sentence_builder.js lists the keys it reads)

A form's state is `recorded`, `shared` or `built` (lectkit/guide_model.py, `state`); a
closed table's word is `recorded`, `built` or `listed` by its placing in the lect
(lectkit/guide_words.py), and is not offered where the lect has no trace of it.
"""
from __future__ import annotations

import json
import posixpath
import re
from collections import Counter
from html import escape, unescape
from pathlib import Path

from lectkit import guide_model, yamlio
from lectkit.guide_blocks import CONF_REL, on_page
from lectkit.site import PageContext, RenderError, one_line

ASSETS = Path(__file__).resolve().parent / "assets"
SCRIPT, STYLE = "sentence_builder.js", "sentence_builder.css"
FIELDS = ("chapters", "id", "points", "builder", "slots", "words", "always_slots", "always_words")
SPEC = ("roles", "optional", "unsaid", "lexemes", "slots", "class", "subtype", "kinds", "only",
        "editions", "section", "word", "finals", "marked", "fixed", "fixed_menu", "clitic",
        "role_cells", "either", "clauses", "join", "pairs", "english", "reorder", "ask")
NESTED = ("either", "clauses")
PARTS = ("lexeme", "cell", "sets", "on", "cells", "wrap", "english", "subject")
_HEADING = re.compile(r"<h([1-6])([^>]*)>(.*?)</h\1>", re.S)
_TAG = re.compile(r"<[^>]+>")


def check_config(fam: dict) -> None:
    """Stop the render on a `builders` section the module can't read."""
    rule = fam.get("builders")
    if rule is None:
        return

    def bad(text: str) -> RenderError:
        return RenderError(f"{CONF_REL}: family {fam['name']}: builders: {text}")
    if fam.get("kind") != "chapters":
        raise bad("only a chapters family has builders")
    if not isinstance(rule, dict):
        raise bad("expected a mapping")
    for key in ("syllabus", "folder"):
        if not isinstance(rule.get(key), str) or not rule[key].strip():
            raise bad(f"needs {key!r}")
    number = (rule.get("place") or {}).get("number") if isinstance(rule.get("place"), dict) else None
    if number is not None:
        try:
            ok = re.compile(str(number)).groups >= 1
        except re.error:
            ok = False
        if not ok:
            raise bad("place: number must be a pattern with a group")


def lists(value: object) -> list[str]:
    return [str(x) for x in value] if isinstance(value, list) else []


def needs(rules: object, slot: str) -> tuple[str | None, str | None]:
    """(the closed-table cell a marking's slot names, the syllabus slot that teaches it),
    by the store's `cells` rules. A slot no rule matches is taught under its own name."""
    for r in rules if isinstance(rules, list) else []:
        m = re.fullmatch(str(r.get("match", "")), slot) if isinstance(r, dict) else None
        if m:
            first = m.group(1) if m.groups() else ""

            def of(key: str) -> str | None:
                return str(r[key]).replace("{1}", first or "") if r.get(key) else None
            return of("closed"), of("taught")
    return None, slot


class Syllabus:
    """The store's syllabus, read through its own field names."""

    def __init__(self, doc: object, rule: dict):
        fields = rule.get("fields") if isinstance(rule.get("fields"), dict) else {}
        self.f = {k: str(fields.get(k) or k) for k in FIELDS}
        self.more = {k: lists(fields.get(k)) for k in ("shared_words", "point_words")}
        spec = rule.get("specification") if isinstance(rule.get("specification"), dict) else {}
        self.spec = {k: str(spec[k]) for k in SPEC if spec.get(k)}
        self.known = set(self.spec.values()) | set(lists(rule.get("ignore")))
        parts = rule.get("parts") if isinstance(rule.get("parts"), dict) else {}
        self.parts = {k: str(parts.get(k) or k) for k in PARTS}
        self.doc = doc if isinstance(doc, dict) else {}
        self.chapters = [c for c in self.doc.get(self.f["chapters"]) or []
                         if isinstance(c, dict) and c.get(self.f["id"])]
        self.ids = [str(c[self.f["id"]]) for c in self.chapters]

    def points(self, chapter: dict) -> list[dict]:
        return [p for p in chapter.get(self.f["points"]) or [] if isinstance(p, dict)]

    def reached(self, chapter_id: str, edition: str) -> tuple[list[str], set[str]] | None:
        """(the lexemes in the order taught, the slots) reached by the end of a chapter."""
        if chapter_id not in self.ids:
            return None
        words = dict.fromkeys(lists(self.doc.get(self.f["always_words"])))
        slots = set(lists(self.doc.get(self.f["always_slots"])))
        for c in self.chapters[:self.ids.index(chapter_id) + 1]:
            mine = c.get(self.f["words"])
            words.update(dict.fromkeys(lists(mine.get(edition) if isinstance(mine, dict) else None)))
            for key in self.more["shared_words"]:
                words.update(dict.fromkeys(lists(c.get(key))))
            for p in self.points(c):
                slots |= set(lists(p.get(self.f["slots"])))
                for key in self.more["point_words"]:
                    words.update(dict.fromkeys(lists(p.get(key))))
        return list(words), slots

    def builder_points(self, chapter_id: str, edition: str) -> list[tuple[int, dict, dict | None]]:
        """(the point's number, its spec as written, the spec by the kit's names or None
        where it uses a key the configuration doesn't map) for each builder point of a
        chapter that is for the edition."""
        out = []
        chapter = self.chapters[self.ids.index(chapter_id)]
        for n, p in enumerate(self.points(chapter), 1):
            raw = p.get(self.f["builder"])
            if not isinstance(raw, dict) or not raw:
                continue
            eds = raw.get(self.spec.get("editions", ""))
            if eds and edition not in lists(eds):
                continue
            alts = raw.get(self.spec.get("either", ""))
            if isinstance(alts, list) and alts and all(
                    isinstance(a, dict) and a.get(self.spec.get("editions", ""))
                    and edition not in lists(a[self.spec["editions"]]) for a in alts):
                continue            # every alternative is another edition's
            out.append((n, raw, self.read(raw)))
        return out

    def read(self, raw: object) -> dict | None:
        """A spec by the kit's names, with the specs inside it read the same way. None
        where it, or one inside it, uses a key the configuration doesn't map."""
        if not isinstance(raw, dict) or not set(raw) <= self.known:
            return None
        spec = {k: raw[v] for k, v in self.spec.items() if raw.get(v) is not None}
        for key in NESTED:
            if key in spec:
                spec[key] = [self.read(sub) for sub in spec[key]] if isinstance(spec[key], list) else [None]
                if None in spec[key]:
                    return None
        return spec


def load_syllabus(store: Path, rule: dict) -> Syllabus | None:
    path = Path(store) / str(rule["syllabus"])
    if not path.is_file():
        return None
    try:
        return Syllabus(yamlio.load_file(path), rule)
    except yamlio.YamlError:
        raise RenderError(f"{rule['syllabus']} is not valid YAML") from None


class Builders:
    """The builders of every chapter of one family, for one render."""

    def __init__(self, site, fam: dict, ctx: PageContext):
        self.site, self.fam, self.ctx = site, fam, ctx
        self.rule: dict = fam["builders"]
        self.folder = self.rule["folder"].strip("/")
        ctx.own_folder(self.folder)
        self.syllabus = load_syllabus(ctx.store, self.rule)
        if self.syllabus is None:
            ctx.counts["builders: the store has no syllabus"] += 1
            return
        con, b = ctx.con, site.blocks
        self.model, self.words = b.model, b.words
        self.pos: dict[str, set] = {}
        for lid, pos in con.execute("SELECT lexeme_id, pos FROM lexeme_pos"):
            self.pos.setdefault(lid, set()).add(pos)
        self.props: dict[str, dict[str, set]] = {}
        for lid, name, value in con.execute("SELECT lexeme_id, name, value FROM lexeme_property"):
            self.props.setdefault(lid, {}).setdefault(name, set()).add(value)
        self.families: dict[str, list[tuple]] = {}
        self.closed: dict[tuple, str] = {}
        for file, section, family, cell, by in con.execute(
                "SELECT file, section, family, cell, filled_by FROM closed_paradigm_cell "
                "WHERE filled_by IS NOT NULL ORDER BY file, section, family, ord"):
            self.closed[(file, section, family, cell)] = by
            if (file, section, family) not in self.families.setdefault(by, []):
                self.families[by].append((file, section, family))
        self.constructions = []
        for c in con.execute("SELECT file, id, name, gloss_frame, licence FROM construction "
                             "WHERE licence IS NOT NULL ORDER BY file, ord").fetchall():
            lic = json.loads(c["licence"])
            roles = [dict(r, marking=json.loads(r["marking"] or "[]"), data=json.loads(r["data"]))
                     for r in map(dict, con.execute(
                         "SELECT name, macro, required, marking, data FROM construction_role "
                         "WHERE file = ? AND construction_id = ? ORDER BY ord", (c["file"], c["id"])))]
            self.constructions.append((dict(c), lic if isinstance(lic, dict) else {}, roles))
        self._forms: dict[str, dict] = {}
        self._menus: dict[tuple, list] = {}
        self._said: dict[str, tuple[dict, dict]] = {}

    # ── the model ──
    def forms(self, lexeme: str) -> dict[tuple[str, str], tuple[str, str]]:
        """A lexeme's cells that have a form: (slot, lect) -> (the form, its state)."""
        if lexeme not in self._forms:
            self._forms[lexeme] = {
                (c["slot"], c["lect"]): (c["shown"], guide_model.state(c["status"], c["why"], True))
                for c in self.model.cells(lexeme) if c["surface"] is not None}
        return self._forms[lexeme]

    def gloss(self, lexeme: str) -> str:
        text = one_line(self.site.blocks.lexemes.get(lexeme, (None, None))[1])
        for mark in lists(self.rule.get("gloss_until")):
            text = text.split(mark)[0]
        whole = one_line(self.site.blocks.lexemes.get(lexeme, (None, None))[1])
        for r in self.rule.get("gloss_rules") if isinstance(self.rule.get("gloss_rules"), list) else []:
            if isinstance(r, dict) and r.get("strip"):
                text = re.sub(str(r["strip"]), "", text)
            if isinstance(r, dict) and r.get("match") and re.search(str(r["match"]), whole):
                text = text.strip() + str(r.get("add") or "")
        return text.strip()

    def _way(self, host: object, lexeme: str, macro: object) -> dict | None:
        hosts = self.rule.get("hosts") if isinstance(self.rule.get("hosts"), dict) else {}
        for way in hosts.get(host) or []:
            if way.get("macros") and macro not in lists(way["macros"]):
                continue
            if self._fits(way, lexeme):
                return way
        return None

    def _fits(self, way: dict, lexeme: str) -> bool:
        """Whether a lexeme is of a way's parts of speech and has its properties."""
        return (not way.get("pos") or bool(self.pos.get(lexeme, set()) & set(lists(way["pos"]))))             and all(self.props.get(lexeme, {}).get(name, set()) & set(lists(values))
                    for name, values in (way.get("property") or {}).items())

    def _filler(self, lexeme: str, role: dict, lect: str, slots: set) -> dict | None:
        """The first of a role's markings a lexeme can fill in the lect, in a reached cell."""
        admits = self.rule.get("admits") if isinstance(self.rule.get("admits"), dict) else {}
        limit = set(lists(role["data"].get(str(admits.get("role")))))
        for alt in role["marking"]:
            if not isinstance(alt, dict) or not alt.get("slot"):
                continue
            listed = lists(alt.get("lexemes"))
            way = self._way(alt.get("host"), lexeme, role["macro"])
            if (lexeme not in listed) if listed else way is None:
                continue
            way = way or {}
            if limit and not listed and not way.get("open") \
                    and not self.props.get(lexeme, {}).get(str(admits.get("property")), set()) & limit:
                continue
            closed, taught = needs(self.rule.get("cells"), str(alt["slot"]))
            if taught and taught not in slots:
                continue
            base = {"lexeme": lexeme, "kind": one_line(way.get("kind") or alt.get("host")),
                    "cell": str(alt["slot"]), "uncapped": bool(way.get("uncapped"))}
            if closed is None:
                got = self.forms(lexeme).get((str(alt["slot"]), lect))
                if got:
                    return {**base, "form": got[0], "state": got[1], "gloss": self.gloss(lexeme)}
                continue
            for fam in self.families.get(lexeme, []):
                by = self.closed.get((*fam, closed))
                word, state = self._listed(by, lect)
                if state:
                    return {**base, "form": word, "state": state, "gloss": self.gloss(by), "of": by}
        return None

    def _listed(self, lexeme: str | None, lect: str) -> tuple[str, str | None]:
        """A lexeme's headword and its placing in the lect, or no state where the lect has
        no trace of it."""
        word = one_line(self.site.blocks.lexemes.get(lexeme, (None, None))[0])
        return word, {"recorded": "recorded", "built": "built", "headword": "listed"}.get(
            self.words.place(word, lect)) if word else None

    def _kinds(self, lexeme: str) -> list[str]:
        """The kinds of word a lexeme is: each way of any host it answers, whatever the role."""
        hosts = self.rule.get("hosts") if isinstance(self.rule.get("hosts"), dict) else {}
        return list(dict.fromkeys(
            one_line(way.get("kind") or host) for host, ways in hosts.items() for way in ways or []
            if self._fits(way, lexeme)))

    def _taught(self, cell: str, slots: set) -> bool:
        return needs(self.rule.get("cells"), cell)[1] in (None, *slots)

    def _in_cell(self, lexeme: str, cell: str, lect: str, slots: set, kind: str | None = None) -> dict | None:
        """A lexeme in one cell, as a menu entry, where the cell is reached and has a form."""
        got = self.forms(lexeme).get((cell, lect)) if self._taught(cell, slots) else None
        return {"lexeme": lexeme, "kind": kind or next(iter(self._kinds(lexeme)), ""), "cell": cell,
                "form": got[0], "state": got[1], "gloss": self.gloss(lexeme)} if got else None

    def _capped(self, found: list) -> list:
        cap = int(self.rule.get("cap") or 0)
        return found[:cap] if cap else found

    def _clitic_subject(self, spec: dict) -> dict:
        """{cell: subject} a point's clitic says its cells stand for."""
        clitic = spec.get("clitic") if isinstance(spec.get("clitic"), dict) else {}
        got = clitic.get(self.syllabus.parts["subject"])
        return {str(k): v for k, v in got.items()} if isinstance(got, dict) else {}

    # ── what was recorded ──
    def _units(self, lect: str) -> tuple[dict, dict]:
        """The held units of a lect: matching key -> the units holding a token of it, and
        each unit's tokens' keys, counted."""
        if lect not in self._said:
            held = self.site.blocks.record.by_utterance
            keys: dict[str, set] = {}
            toks: dict[int, Counter] = {}
            b = self.site.blocks
            fit: dict[int, bool] = {}       # a unit the citing-block checks let a builder offer
            for key, uid in self.ctx.con.execute(
                    "SELECT t.key, t.utterance_id FROM token t JOIN utterance u ON u.id = t.utterance_id "
                    "WHERE COALESCE(u.project_lect, u.lect) = ? AND t.status IS NULL", (lect,)):
                if uid in held and uid not in fit:
                    fit[uid] = b.accepts(held[uid], lect)
                    self.ctx.counts["builders: recorded units the citing-block checks hold back"] += not fit[uid]
                if uid in held and fit[uid]:
                    keys.setdefault(key, set()).add(uid)
                    toks.setdefault(uid, Counter())[key] += 1
            self._said[lect] = (keys, toks)
        return self._said[lect]

    def _keys(self, form: object) -> Counter | None:
        """The matching keys of a form's words, or None where one has none."""
        got = [self.words.matcher.key(w) for w in str(form).split()]
        return Counter(got) if got and all(got) else None

    def _bearing(self, units: set | None, need: Counter, form: object, lect: str) -> tuple[set, Counter]:
        """The units of `units` (every held unit of the lect where None) that hold a token for
        each word already needed and each word of the form: no token stands for two words."""
        keys, toks = self._units(lect)
        more = self._keys(form)
        if more is None:
            return set(), need
        want = need + more
        pool = set.intersection(*(keys.get(k, set()) for k in more))
        if units is not None:
            pool &= units
        return {u for u in pool if all(toks[u][k] >= n for k, n in want.items())}, want

    def _recorded(self, frames: list[dict], lect: str) -> list[dict]:
        """The sentences of these frames that a held unit of the lect bears out."""
        rule = self.rule.get("recorded")
        if not isinstance(rule, dict):
            return []
        most, found = int(rule.get("maximum") or 10), []
        toks = self._units(lect)[1]
        for fi, frame in enumerate(frames):
            cells = frame["head"]["cells"] if frame["head"] else [None]
            for ci, cell in enumerate(cells):
                units, need = (self._bearing(None, Counter(), cell[1], lect) if cell else (None, Counter()))
                if units is not None and not units:
                    continue
                picks = []
                for role in frame["roles"]:
                    at = None
                    for n, f in enumerate(role["fillers"]):
                        held, want = self._bearing(units, need, f["form"], lect)
                        if held:
                            at, units, need = n, held, want
                            break
                    if at is None and not role["optional"]:
                        break
                    picks.append(-1 if at is None else at)
                if len(picks) < len(frame["roles"]) or not units:
                    continue
                uid = min(units, key=lambda u: (sum(toks[u].values()), u))
                b = self.site.blocks
                found.append({"frame": fi, "cell": ci if cell else None, "picks": picks,
                              "block": b.cited(b.unit(b.record.by_utterance[uid]))})
                if len(found) >= most:
                    return found
        return found

    def _shown(self, made: list[dict], file: str) -> None:
        """Each recorded sentence's citation block as the chapter page would print it: the
        speakers' names behind the page's reveal, and its words marked as printed words are."""
        for b in made:
            for c in b.get("clauses") or [b]:
                for r in c.get("recorded") or []:
                    r["block"] = on_page(r["block"], self.site.speakers, self.ctx.tagger, file)

    def _marked(self, made: list[dict], data: dict, lect: str) -> bool:
        """Give every form a builder offers the syllables the site's marking gives it."""
        ctx = self.ctx
        if ctx.tagger is None:
            return False

        def syl(form: object) -> str:
            got = ctx.mark(form, lect)
            return got[1] if got else ""
        for b in made:
            for c in b.get("clauses") or [b]:
                for f in c["frames"]:
                    for cell in (f["head"] or {}).get("cells") or []:
                        cell.append(syl(cell[1]))
                    for r in f["roles"]:
                        for x in r["fillers"]:
                            x["syl"] = syl(x["form"])
        if data.get("question"):
            data["question"]["syl"] = syl(data["question"]["form"])
        data["lang"] = ctx.mark_lang(lect)
        return True

    # ── builders of other shapes ──
    def _word_frames(self, spec: dict, lect: str, words: list[str], slots: set) -> list[dict]:
        """A frame for each reached word that has one of the point's cells: the word is the
        head, and its cells are its endings."""
        kinds = lists(spec.get("kinds")) or lists(self.rule.get("word_kinds"))
        finals, marked, only = (lists(spec.get(k)) for k in ("finals", "marked", "only"))
        prop = str(self.rule.get("marked_property"))
        frames = []
        for lexeme in reversed(words):
            if (kinds and not set(kinds) & set(self._kinds(lexeme))) or (only and lexeme not in only) \
                    or (finals and str(self.model.classes.get(lexeme, (None, None, None))[1]) not in finals) \
                    or (marked and not self.props.get(lexeme, {}).get(prop, set()) & set(marked)):
                continue
            cells = [[f["cell"], f["form"], f["state"]] for f in
                     (self._in_cell(lexeme, c, lect, slots) for c in lists(spec["word"])) if f]
            if cells:
                hw = one_line(self.site.blocks.lexemes.get(lexeme, (None, None))[0])
                frames.append({"constructions": [], "name": hw, "gloss_frame": "", "roles": [],
                               "head": {"lexeme": lexeme, "word": hw, "gloss": self.gloss(lexeme),
                                        "kind": next(iter(self._kinds(lexeme)), ""), "cells": cells}})
        return self._capped(frames)

    def _fixed(self, value: object, lect: str, words: list[str], slots: set) -> dict | None:
        """A fixed word as a menu entry: the first the chapter has reached, as its headword
        or in the cell the point names."""
        p = self.syllabus.parts
        for one in value if isinstance(value, list) else [value]:
            lexeme, cell = (one.get(p["lexeme"]), one.get(p["cell"])) if isinstance(one, dict) else (one, None)
            if lexeme not in words:
                continue
            if cell:
                got = self._in_cell(lexeme, str(cell), lect, slots, "fixed")
            else:
                word, state = self._listed(lexeme, lect)
                got = {"lexeme": lexeme, "kind": "fixed", "cell": None, "form": word,
                       "state": state or "listed", "gloss": self.gloss(lexeme)}
            if got:
                more = one if isinstance(one, dict) else {}
                return dict(got, sets=more.get(p["sets"]), wrap=more.get(p["english"]))
        return None

    def _sentence(self, spec: dict, lect: str, chapter: str, words: list[str], slots: set) -> list[dict]:
        """The frames of a sentence builder, with what the point adds to them: a role given
        one cell, a fixed word or a menu of them, and a clitic."""
        frames = self._frames(spec, lect, chapter, words, slots)
        p, name = self.syllabus.parts, str(self.rule.get("fixed_role") or "fixed")
        for macro, cell in (spec.get("role_cells") if isinstance(spec.get("role_cells"), dict) else {}).items():
            kinds = lists(self.rule.get("word_kinds"))
            found = [f for f in (self._in_cell(w, str(cell), lect, slots) for w in reversed(words))
                     if f and (not kinds or set(kinds) & set(self._kinds(f["lexeme"])))]
            for r in (r for frame in frames for r in frame["roles"] if r["macro"] == macro):
                r["fillers"] = self._capped(found)
        front = []
        if spec.get("fixed") is not None:
            front = [self._fixed(spec["fixed"], lect, words, slots)]
        elif spec.get("fixed_menu") is not None:
            front = [f for f in (self._fixed(one, lect, words, slots)
                                 for one in spec["fixed_menu"]) if f] or [None]
        clitic = spec.get("clitic") if isinstance(spec.get("clitic"), dict) else {}
        cells, on = lists(clitic.get(p["cells"])), clitic.get(p["on"])

        def carried(fillers: list) -> list:
            found = {(f["lexeme"], c): (f, self._in_cell(f.get("of") or f["lexeme"], c, lect, slots,
                                                         f["kind"]))
                     for f in fillers if f for c in cells}
            return [dict(got, lexeme=f["lexeme"]) for f, got in found.values() if got]
        if clitic and on == name:
            front = carried(front) or [None]
        for frame in frames:
            if front:
                frame["roles"].insert(0, {"name": name, "macro": None, "optional": False,
                                          "fillers": [f for f in front if f]})
            for r in frame["roles"]:
                if clitic and r["macro"] == on and on != name:
                    r["fillers"] = carried(r["fillers"])
                r["fillers"] = [{k: v for k, v in f.items() if k != "of" and (k not in ("sets", "wrap") or v)}
                                for f in r["fillers"]]
        return [f for f in frames if all(r["fillers"] for r in f["roles"])]

    def _make(self, spec: dict, code: str, lect: str, chapter: str, words: list[str], slots: set) -> dict | None:
        """The builder a spec comes to: frames, or the clauses of one builder each with its
        frames, with what the point says of its line, its order and its opening. None
        where the chapter can't fill it."""
        if spec.get("either"):
            for alt in spec["either"]:
                got = self._make(alt, code, lect, chapter, words, slots) \
                    if not alt.get("editions") or code in lists(alt["editions"]) else None
                if got:
                    return got
            return None
        if spec.get("clauses"):
            parts = [self._make(sub, code, lect, chapter, words, slots) for sub in spec["clauses"]]
            if not all(parts):
                return None
            clauses = [c for part in parts for c in (part.get("clauses") or [part])]
            heads = [{f["head"]["lexeme"] for f in c["frames"] if f["head"]} for c in clauses]
            pairs = [[str(x) for x in pr] for pr in spec.get("pairs") or []
                     if isinstance(pr, list) and len(pr) == 2 and pr[0] in heads[0] and pr[1] in heads[-1]]
            return {"clauses": clauses, **({"join": str(spec["join"])} if spec.get("join") else {}),
                    **({"pairs": pairs} if pairs else {})}
        frames = self._word_frames(spec, lect, words, slots) if spec.get("word") \
            else self._sentence(spec, lect, chapter, words, slots)
        if not frames:
            return None
        out: dict = {"frames": frames}
        said = self._recorded(frames, lect)
        if said:
            out["recorded"] = said
        if self._clitic_subject(spec):
            out["clitic_subject"] = self._clitic_subject(spec)
        own = spec.get("english") if isinstance(spec.get("english"), dict) else {}
        wrap = own.get(self.syllabus.parts["wrap"])
        cells = {str(k): v for k, v in own.items() if k != self.syllabus.parts["wrap"]}
        for key, value in (("english", cells), ("wrap", wrap), ("reorder", bool(spec.get("reorder"))),
                           ("ask", bool(spec.get("ask")))):
            if value:
                out[key] = value
        return out

    def _question(self, lect: str, words: list[str], slots: set) -> dict | None:
        """The store's question word as the chapter has it, or None where it hasn't."""
        q = self.rule.get("question") if isinstance(self.rule.get("question"), dict) else {}
        p = self.syllabus.parts
        got = self._fixed({p["lexeme"]: q.get("lexeme"), p["cell"]: q.get("cell")}, lect, words, slots)
        return {**{k: got[k] for k in ("lexeme", "cell", "form", "state", "gloss")},
                "not_cells": lists(q.get("not_cells"))} if got else None

    def menu(self, role: dict, lect: str, chapter: str, words: list[str], slots: set) -> list[dict]:
        """Every reached word that fills a role, oldest first. Roles marked alike share it."""
        sig = (json.dumps([role["marking"], role["macro"], role["data"]], sort_keys=True), lect, chapter)
        if sig not in self._menus:
            found = (self._filler(w, role, lect, slots) for w in words)
            self._menus[sig] = [dict(f, rank=n) for n, f in enumerate(found) if f]
        return self._menus[sig]

    # ── one builder ──
    def _frames(self, spec: dict, lect: str, chapter: str, words: list[str], slots: set) -> list[dict]:
        want = lists(spec.get("roles"))
        unsaid = set(want) | set(lists(spec.get("unsaid")))
        named = lists(spec.get("lexemes"))
        headless = self.rule.get("headless") if isinstance(self.rule.get("headless"), dict) else {}
        kinds = spec.get("kinds")
        subject = next((m for m in lists(self.rule.get("subject")) if m in want), None)
        only = spec.get("only") if isinstance(spec.get("only"), dict) else {}
        cap = int(self.rule.get("cap") or 0)
        by_head: dict[str, dict] = {}
        clitics = (isinstance(self.rule.get("english"), dict) and bool(self.rule["english"].get("clitics")))             or bool(self._clitic_subject(spec))
        for c, lic, roles in self.constructions:
            macros = {r["macro"] for r in roles}
            if not set(want) <= macros or any(r["required"] and r["macro"] not in want for r in roles) \
                    or (macros & set(lists(self.rule.get("must_show")))) - unsaid:
                continue
            if lic.get("lexeme"):
                heads = [h for h in (lic["lexeme"] if isinstance(lic["lexeme"], list) else [lic["lexeme"]])
                         if h in words and (not named or h in named)]
            elif lic.get("none") and (headless.get("word") in named or
                                      set(want) & set(lists(headless.get("macros")))) \
                    and (not named or headless.get("word") in named):
                heads = [None]
            else:
                continue
            shown = []
            for r in roles:
                if r["macro"] not in want:
                    continue
                allowed = kinds.get(r["macro"]) if isinstance(kinds, dict) else \
                    (None if r["macro"] == subject else kinds)
                menu = [f for f in self.menu(r, lect, chapter, words, slots)
                        if (not allowed or f["kind"] in lists(allowed))
                        and (r["macro"] not in only or f["lexeme"] in lists(only[r["macro"]]))]
                shown.append({"name": r["name"], "macro": r["macro"], "fillers": menu,
                              "optional": r["macro"] in lists(spec.get("optional"))})
            if not shown or any(not r["fillers"] for r in shown):
                continue
            for head in heads:
                cells = []
                if head is not None:
                    cls = self.model.classes.get(head, (None, None, None))
                    if (spec.get("class") and str(spec["class"]) != str(cls[1])) \
                            or (spec.get("subtype") and str(spec["subtype"]) != str(cls[2])):
                        continue
                    mine = self.forms(head)
                    cells = [[s, *mine[(s, lect)]] for s in sorted(
                        {s for s, lc in mine if lc == lect}, key=self.model.order)
                        if needs(self.rule.get("cells"), s)[1] in (None, *slots)
                        and (not lic.get("cell") or s in lists(lic["cell"]))]
                    asked = lists(spec.get("slots"))
                    if asked:
                        if not set(asked) <= {c[0] for c in cells}:
                            continue
                        cells = [c for c in cells if c[0] in asked]
                    if not cells:
                        continue
                key = head or f"\0{c['id']}"
                if key not in by_head:
                    hw = self.site.blocks.lexemes.get(head, (None, None))[0]
                    by_head[key] = {
                        "constructions": [], "name": one_line(c["name"]),
                        "gloss_frame": one_line(c["gloss_frame"]),
                        "head": {"lexeme": head, "word": one_line(hw), "gloss": self.gloss(head),
                                 "cells": cells} if head is not None else None,
                        "roles": [dict(r, fillers=[]) for r in shown]}
                frame = by_head[key]
                frame["constructions"].append(c["id"])
                if clitics:
                    open_ = not any(r["required"] for r in roles if r["macro"] == subject)
                    frame["subject_open"] = frame.get("subject_open", True) and open_
                for r in shown:              # every frame shows the spec's roles, so one is held
                    next(x for x in frame["roles"] if x["macro"] == r["macro"])["fillers"] += r["fillers"]
        for frame in by_head.values():
            for r in frame["roles"]:                     # newest first, one entry a spelling
                picked, seen, per = [], set(), {}
                for f in sorted(r["fillers"], key=lambda f: -f["rank"]):
                    per[f["kind"]] = per.get(f["kind"], 0) + (f["form"] not in seen)
                    if f["form"] not in seen and (not cap or f["uncapped"] or per[f["kind"]] <= cap):
                        seen.add(f["form"])
                        picked.append({k: v for k, v in f.items() if k not in ("uncapped", "rank")})
                r["fillers"] = picked
        return list(by_head.values())

    # ── writing ──
    def embed(self, rel: str, file: str, body: str, ed: dict) -> str:
        """The chapter's body with a mount for each builder; the chapter's builder file is
        written beside the page."""
        if self.syllabus is None:
            return body
        counts = self.ctx.counts
        stem = Path(rel).stem
        chapter = stem.removesuffix(str(ed.get("suffix") or ""))
        code, lect = one_line(ed.get("code")), one_line(ed.get("lect"))
        got = self.syllabus.reached(chapter, code)
        if got is None:
            counts["builders: chapters the syllabus doesn't list"] += 1
            return body
        words, slots = got
        made = []
        for n, raw, spec in self.syllabus.builder_points(chapter, code):
            if spec is None:
                counts["builder points with no builder: a key the configuration doesn't map"] += 1
                continue
            one = self._make(spec, code, lect, chapter, words, slots)
            if not one:
                counts["builder points with no builder: nothing the chapter has reached fills it"] += 1
                continue
            counts["builders built"] += 1
            made.append({"point": n, "section": spec.get("section") or n, **one})
        if not made:
            return body
        wording = self.rule.get("wording") if isinstance(self.rule.get("wording"), dict) else {}
        labels = {s: self.model.slot_label(s) for b in made for c in b.get("clauses") or [b]
                  for f in c["frames"] if f["head"] for s, *_ in f["head"]["cells"]}
        data = {"chapter": stem, "edition": code, "lect": lect, "w": wording, "labels": labels,
                "head_first": self.rule.get("head") == "first", "builders": made}
        question = self._question(lect, words, slots)
        if question:
            data["question"] = question
        if isinstance(self.rule.get("english"), dict):
            data["english"] = self.rule["english"]
        if self.rule.get("colours"):
            data["colours"] = True
        self._shown(made, file)
        drawn = " data-lectkit-drawn" if self._marked(made, data, lect) else ""
        self.ctx.add_file(f"{self.folder}/{stem}.json",
                          json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
        for name in (SCRIPT, STYLE):
            if f"assets/{name}" not in self.ctx.more:
                self.ctx.add_file(f"assets/{name}", (ASSETS / name).read_text(encoding="utf-8"))
        up = posixpath.relpath(".", posixpath.dirname(file) or ".")
        src = f"{up}/{escape(self.folder)}/{escape(stem)}.json"
        spots = [(self._place(body, b["section"]), n, b) for n, b in enumerate(made)]
        body += "\n"
        for at, _, b in sorted(((len(body) if at is None else at, n, b) for at, n, b in spots),
                               key=lambda s: s[:2], reverse=True):
            mount = (f'<div class="lkb" hidden{drawn} data-builders="{src}" data-point="{b["point"]}" '
                     f'data-failed="{escape(one_line(wording.get("failed")))}"></div>\n')
            body = body[:at] + mount + body[at:]
        counts["builders with no section of their number, put at the end"] += sum(
            1 for at, *_ in spots if at is None)
        return body + f'<script src="{up}/assets/{SCRIPT}" defer></script>'

    def _place(self, body: str, section: object) -> int | None:
        """Where in the body the section of that number ends, by the store's `place` rule."""
        place = self.rule.get("place") if isinstance(self.rule.get("place"), dict) else {}
        if not place.get("number"):
            return None
        number = re.compile(str(place["number"]))
        heads = list(_HEADING.finditer(body))
        start, stop = 0, len(body)
        if place.get("under"):
            over = next((m for m in heads if _text(m) == one_line(place["under"])), None)
            if over is None:
                return None
            start = over.end()
            stop = next((m.start() for m in heads if m.start() >= start
                         and int(m.group(1)) <= int(over.group(1))), len(body))
        for m in heads:
            found = number.match(_text(m)) if start <= m.start() < stop else None
            if found and found.group(1) == str(section):
                return next((n.start() for n in heads if n.start() > m.start()
                             and int(n.group(1)) <= int(m.group(1))), stop)
        return None


def _text(m: re.Match) -> str:
    return one_line(unescape(_TAG.sub("", m.group(3))))
