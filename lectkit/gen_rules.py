"""Cells from a paradigm's generation file (format generation-rules).

A generation file says how the model's tables make one paradigm: which lexemes and lects
it covers, how a headword gives a class, a stem and a stem-final key, which table each kind
of slot part reads (`namespaces`), the conditioned shape sets a slot may name
(`allomorphs`), and an ordered list of operations (`build`) that fill the cells: slots from
a slot table, cells from rows of a section, listed variants, emptied groups for a kind of
word, and continuations that stand on a cell already built. Every shape, name and
condition comes from the model tables; this module holds the mechanics only.

A slot is an ordered list of parts on a stem. A part is `namespace.key`, or
`function(namespace.key)`. A scope can be lifted, to see what a rule would build outside
it; the cells built only then are candidates, never cells. Class rows may carry alternant
shapes under a second key; the paradigm is built again with those preferred, and a cell
that comes out different has that shape as an alternant.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterator

from lectkit.generator import Cell, Form, GenError, Orth, as_list

_CALL = re.compile(r"(\w+)\((.+)\)")


@dataclass
class Morph:
    """A shape with the step that records where it came from."""
    shape: str
    rule: str
    env: str | None
    tiers: tuple[str, ...]
    drop: int = 0                 # graphemes the stem loses before this shape

    @property
    def step(self) -> tuple:
        return (self.rule, self.shape, self.env, self.tiers)


@dataclass
class Lexeme:
    id: str
    headword: str
    tier: str
    feats: dict
    pos: str = ""
    lead: str = ""
    stem: str = ""
    cls: str | None = None
    subtype: str | None = None
    kinds: set = field(default_factory=set)
    overrides: dict = field(default_factory=dict)       # cell -> [(shape, tier)]
    variants: list = field(default_factory=list)
    stems: list = field(default_factory=list)           # other stems that take the paradigm
    built: bool = True                                  # False: a form of another lexeme


@dataclass
class Run:
    """One lexeme built in one lect: the cells so far, by name."""
    lx: Lexeme
    lect: str
    alt: int | None
    lifted: bool
    stem: str
    base: Form
    final: str | None
    cells: dict = field(default_factory=dict)           # name -> Form, None, or a list of candidates
    surf: dict = field(default_factory=dict)            # name -> surface
    listed: set = field(default_factory=set)
    frozen: set = field(default_factory=set)            # cells nothing unscoped may stand on
    reasons: dict = field(default_factory=dict)         # name -> why a built cell was emptied
    stands_on: dict = field(default_factory=dict)       # continuation cell -> the cell it continues
    alts: dict = field(default_factory=dict)            # name -> other shapes of the cell
    nested: bool = False                                # built to find another stem's shapes

    def also(self, name: str, form: Form, orth: Orth, replace: bool = False) -> None:
        """Record another shape of a cell, once."""
        have = self.alts.setdefault(name, [])
        if replace:
            have.clear()
        if form.surface(orth) not in [f.surface(orth) for f in have]:
            have.append(form)

    def put(self, name: str, form: Any, orth: Orth) -> None:
        self.cells[name] = form
        self.surf[name] = form.surface(orth) if isinstance(form, Form) else None


class Paradigm:
    def __init__(self, model, file: str):
        self.m, self.file = model, file
        self.name = name_of(model, file)
        self.tier = model.file_tier(file)
        self.cfg = {s: model.mapping(file, s) for s in
                    ("lexemes", "lects", "orthography", "stem", "stem_modes", "kinds", "sets")}
        self.spaces = {k: (v, t) for k, v, t in model.records(file, "namespaces")}
        self.functions = {k: (v, t) for k, v, t in model.records(file, "functions")}
        self.allomorphs = {k: (v, t) for k, v, t in model.records(file, "allomorphs")}
        self.tables: dict[str, dict] = {}
        self.orth, self.matcher = self._orthography()
        self.named = {k: self._named(v) for k, v in self.cfg["sets"].items()}
        self.remap = {lect: model.mapping(*src)
                      for lect, src in (self.cfg["stem"].get("remap") or {}).items()}
        self.inventory: dict[str, str | None] = {}      # cell name -> its group
        self.ops = [self._prepare(dict(v), t) for _, v, t in model.records(file, "build")]
        alts = [len(v) for ns, _ in self.spaces.values() if ns.get("alternants")
                for row in self._table(ns["classes"]).values()
                for k, v in row.items() if self._is_alt(ns, k)]
        self.alt_passes = max(alts + [1]) if alts or any(
            s.get("alt_parts") for op in self.ops for s in op.get("_slots", ())) else 0

    # --- what the paradigm covers ------------------------------------------------------

    def _orthography(self):
        return orthography(self.m, self.file)

    def _named(self, spec: dict) -> set[str]:
        """A named set of hosts: one field of each row of a list the model holds."""
        file, section, *key = spec["from"]
        rows = self.m.mapping(file, section)[key[0]] if key else \
            [v for _, v, _ in self.m.records(file, section)]
        return {str(r[spec["field"]]) for r in rows}

    def lects(self) -> list[tuple[str, str]]:
        """(lect, the lect whose forms it takes) for each lect the paradigm is built in."""
        c = self.cfg["lects"]
        same = c.get("same_as") or {}
        return [(lid, same.get(lid, lid)) for lid in self.m.lects(c.get("field"), c.get("value"))]

    def lexemes(self, every: bool = False) -> Iterator[Lexeme]:
        """Each lexeme the paradigm builds. One that is a form of another lexeme is left
        out, unless `every` asks for those too: they come marked as not built."""
        c = self.cfg["lexemes"]
        wanted = re.compile(c["pos"]) if c.get("pos") else None
        keep = set(as_list(c.get("derived_kept")))
        rows = self._lexeme_rows()
        found = self.m.lexemes("file", c["file"])
        folded = self._folded(found, c.get("fold_variants"))
        for lx in found:
            feats = self.m.feats(lx)
            built = ("derived" not in lx or lx["derived"].strip().lower() in keep) \
                and lx["id"] not in folded
            if (wanted and not wanted.search(feats["pos"])) or not (built or every):
                continue
            out = Lexeme(lx["id"], lx["headword"], lx["tier"], feats, feats["pos"],
                         overrides=rows.get(lx["headword"], {}),
                         variants=lx.get("variants") or [],
                         stems=lx.get(c.get("stems_field") or "", []), built=built)
            self._classify(out)
            yield out

    def _folded(self, found: list[dict], fold: dict | None) -> set[str]:
        """The lexemes another lexeme lists as a variant of itself, where the two headwords
        are one stem once the file's `strip` patterns are taken off. Two that list each
        other are both left as they are."""
        if fold is None:
            return set()
        key = lambda w: str(w).lower().replace(self.orth.marker, "").replace(" ", "")   # noqa: E731
        stem = lambda w: re.sub("|".join(as_list(fold.get("strip")) or ["$^"]), "", key(w))   # noqa: E731
        owner = {key(v): lx for lx in found for v in lx.get("variants") or []}
        out = set()
        for lx in found:
            of = owner.get(key(lx["headword"]))
            if of and of is not lx and owner.get(key(of["headword"])) is not lx \
                    and stem(of["headword"]) == stem(lx["headword"]):
                out.add(lx["id"])
        return out

    def _lexeme_rows(self) -> dict[str, dict]:
        """headword -> {cell: [(shape, tier)]} from each namespace's rows about one lexeme."""
        out: dict[str, dict] = {}
        for ns, _ in self.spaces.values():
            lex = ns.get("lexical")
            for headword, row, tier in (self.m.rule_rows(*lex["rows"]) if lex else ()):
                for cell, v in (row.get(lex["field"]) or {}).items():
                    out.setdefault(headword, {})[cell] = [(str(x), tier) for x in as_list(v)]
        return out

    def _classify(self, lx: Lexeme) -> None:
        """Class, subtype and stem from the ending of the word that inflects, and the
        kinds of word it is from its part of speech."""
        words = lx.headword.split(" ")
        lx.lead = "".join(w + " " for w in words[:-1])
        lx.stem = words[-1].rstrip(self.orth.marker)
        for row in as_list(self.cfg["stem"].get("classes")):
            if words[-1].endswith(row["ends"]):
                lx.stem = words[-1][:len(words[-1]) - len(row["ends"])]
                lx.cls, sub = str(row["class"]), row.get("subtype")
                if isinstance(sub, dict):
                    last = next((c for c in reversed(lx.stem) if c in sub["last_of"]), None)
                    sub = last if last in sub["among"] else sub["else"]
                lx.subtype = None if sub is None else str(sub)
                break
        for kind, k in self.cfg["kinds"].items():
            if re.search(k["pos"], lx.pos) and not (k.get("not_pos") and re.search(k["not_pos"], lx.pos)) \
                    and not set(as_list(k.get("not_kind"))) & lx.kinds:
                lx.kinds.add(kind)

    def final(self, text: str) -> str | None:
        """The key of how a stem ends: the first row of the paradigm's table that fits."""
        text = text.strip().lower()
        for row in as_list(self.cfg["stem"].get("finals")):
            if "ends" in row and text.endswith(row["ends"]):
                return row.get("key")
            if "classes" in row:
                return text[-1:] if (text[-1:], None) in self._table(row["classes"]) else None
        return None

    def rowkeys(self, final: str | None, lect: str) -> list:
        """The class rows a lect reads for a final: its own row, then the row that one is
        named after."""
        row = (self.remap.get(lect) or {}).get(final, final)
        sep = self.cfg["stem"].get("inherits")
        return list(dict.fromkeys([row, str(row).split(sep)[0] if sep and row else row]))

    # --- tables ------------------------------------------------------------------------

    def _table(self, file: str) -> dict[tuple, dict]:
        if file not in self.tables:
            self.tables[file] = self.m.class_table(file)
        return self.tables[file]

    @staticmethod
    def _is_alt(ns: dict, cell: str) -> bool:
        head, _, tail = ns["alternants"].partition("{key}")
        return cell.startswith(head) and cell.endswith(tail) and len(cell) > len(head + tail)

    def _pick(self, ns: dict, row: dict, key: str, alt: int | None):
        """(shape, tier) for a cell of a class row, the alternant where the pass asks for
        one and the row has it."""
        if alt is not None and ns.get("alternants"):
            alts = row.get(ns["alternants"].replace("{key}", key)) or []
            if alt < len(alts) and alts[alt][0]:
                return alts[alt]
        got = row.get(key)
        return got[0] if got else None

    def part(self, run: Run, ref: str, slot: str = "", final: Any = 0, donor: dict | None = None
             ) -> Morph | None:
        """The shape a slot part stands for, or None when it has none. `final` is the
        stem-final key of what the part attaches to, where that isn't the lexeme's stem."""
        call = _CALL.fullmatch(ref)
        if call:
            return self._function(run, call.group(1), call.group(2), slot, donor)
        space, _, key = ref.partition(".")
        if space not in self.spaces:
            raise GenError(f"{self.file}: a slot part names {ref!r}, and no namespace is "
                           f"called {space!r}")
        ns, tier = self.spaces[space]
        lx = run.lx
        rule = ns["rule"].replace("{key}", key).replace("{slot}", slot)
        if ns.get("literal"):
            return self._morph(key, rule, None, (tier,))
        if "record" in ns:
            return self._morph(self.m.mapping(*ns["record"]).get(key), rule, None, (tier,))
        table = self._table(ns["classes"])
        if ns.get("by") == "final":
            final = run.final if final == 0 else final
            names = self.rowkeys(final, run.lect) if ns.get("by_lect") else [final]
            name = next((n for n in names if key in table.get((n, None), ())), None)
            got = self._morph(table[(name, None)][key][0][0], rule, name,
                              (tier, table[(name, None)][key][0][1])) if name else None
            if got:
                got.drop = next((int(b["drop"]) for b in ns.get("before") or []
                                 if run.lect in as_list(b["when"].get("lect", run.lect))
                                 and final in as_list(b["when"].get("final", final))), 0)
            return got
        fixed = ns.get("row")
        cls, sub = (fixed[0], fixed[1]) if fixed else (lx.cls, lx.subtype)
        row = table.get((cls, sub), {})
        env = (ns.get("env") or "").replace("{class}", str(cls)).replace("{subtype}", str(sub))
        if not fixed and ns.get("lexical"):
            if donor and key in donor:
                return self._morph(donor[key], rule, env or None, (tier,))
            row = {**row, **lx.overrides}
            if key in lx.overrides:
                env = ns["lexical"].get("env", env)
        got = self._pick(ns, row, key, run.alt)
        return self._morph(got[0], rule, env or None, (tier, got[1])) if got else None

    def _morph(self, shape: Any, rule: str, env: str | None, tiers: tuple) -> Morph | None:
        if shape is None or shape == "" or shape == self.cfg["orthography"].get("no_shape"):
            return None
        if self.orth.marker in str(shape):
            raise GenError(f"{rule}: the value {shape!r} holds a segment marker. Write a "
                           f"conditioned shape whole, or make a stacked suffix its own part")
        return Morph(str(shape), rule, env, tiers)

    def _function(self, run: Run, name: str, inner: str, slot: str, donor) -> Morph | None:
        """A part whose shape is chosen by the shape of the part in its brackets."""
        if name not in self.functions:
            raise GenError(f"{self.file}: a slot part calls {name!r}, which isn't a function")
        fn, tier = self.functions[name]
        arg = self.part(run, inner, slot, donor=donor)
        if arg is None:
            got = self.part(run, fn["else"], slot, donor=donor) if fn.get("else") else None
            return got and Morph(got.shape, fn["rule"], got.env, got.tiers)
        for row in fn["rows"]:
            if "matches" not in row or re.search(row["matches"], arg.shape):
                got = self.part(run, row["part"], slot, donor=donor) if "part" in row else None
                env = fn.get("env", "").replace("{arg}", arg.shape) or None
                return self._morph(got.shape if got else row.get("shape"), fn["rule"], env,
                                   (tier,) + (got.tiers if got else ()))
        return None

    def allomorph(self, run: Run, name: str, literal: str, rule: str, final: str | None,
                  text: str, on: Any = 0) -> Morph | None:
        """The first row of a named shape set that fits the lect, the final and the stem.
        `on` is the final a row's own part is looked up by, where it isn't the stem's."""
        if name not in self.allomorphs:
            raise GenError(f"{self.file}: a slot names the shape set {name!r}, which isn't one")
        spec, tier = self.allomorphs[name]
        for row in spec["rows"]:
            when = row.get("when") or {}
            if run.lect not in as_list(when.get("lect", run.lect)) \
                    or ("final" in when and final not in as_list(when["final"])) \
                    or ("ends" in when and not text.endswith(tuple(as_list(when["ends"])))):
                continue
            got = self.part(run, row["part"], final=on) if "part" in row else None
            if "part" in row and got is None:
                continue
            shape = got.shape if got else str(row.get("prefix", "")) + str(row.get("shape", literal))
            return self._morph(shape, spec.get("rule") or rule,
                               row["env"] if "env" in row else final,
                               (tier,) + (got.tiers if got else ()))
        return None

    # --- the operations of a build -----------------------------------------------------

    def _prepare(self, op: dict, tier: str) -> dict:
        """Load what an operation reads, and note the cells it can fill."""
        op["_tier"], kind = tier, op["operation"]
        if kind == "slots":
            op["_slots"] = [s for s in self.m.slots(op["table"])
                            if "group" not in op or s.get("group") == op["group"]]
            names = [s["name"] for s in op["_slots"]]
        elif kind == "rows":
            op["_rows"] = [(v, t) for _, v, t in self.m.records(*op["rows"])]
            names = [op.get("cell", "{slot}").replace("{slot}", r["slot"]) for r, _ in op["_rows"]]
            names = [n for n in names if n not in as_list(op.get("skip"))]
        elif kind == "variants":
            names = [op["slot"].replace("{n}", str(n + 1)) for n in range(int(op.get("always") or 0))]
        elif kind == "continuations":
            op["_rows"] = {}
            for _, r, t in self.m.records(*op["rows"]):
                op["_rows"].setdefault(r["from"], []).append((r, t))
            names = [op["cell"].replace("{from}", f).replace("{to}", r["to"])
                     for f, rows in op["_rows"].items() for r, _ in rows]
            for s in op["shape"]:
                if "rows" in s:      # slot -> the field's value, the last row that has one
                    s["_by_slot"] = {r["slot"]: (r[s["field"]], t) for src in s["rows"]
                                     for _, r, t in self.m.records(*src) if r.get(s["field"])}
        elif kind == "listed":
            op["_cell"] = {}
            order = {c: n for n, c in enumerate(op["order"])}
            for lid, cell in sorted(self.m.table_cells(*op["table"]),
                                    key=lambda r: order.get(r[1], len(order))):
                op["_cell"].setdefault(lid, cell)
            names = []
        elif kind == "veto":
            for key in ("filled", "lexemes", "lexeme_slots", "bound", "order", "aliases", "free",
                        "except"):
                if key in op:
                    op["_" + key] = self._section(op[key])
            names = []
        elif kind in ("alternant", "alternant_stems"):
            for key in ("shapes", "tails", "source_tail", "filled", "aliases", "clip"):
                if key in op:
                    op["_" + key] = self._section(op[key])
            if "stems" in (op.get("when") or {}):
                op["_stems"] = self._section(op["when"]["stems"])
            if "rows" in (op.get("from") or {}):
                op["_from"] = self._section(op["from"]["rows"])
            names = []
        elif kind == "blank":
            names = []
        else:
            raise GenError(f"{self.file}: {kind!r} isn't an operation of a build")
        for n in names:
            self.inventory.setdefault(n, op.get("group"))
        return op

    def build(self, lx: Lexeme, lect: str, alt: int | None = None, lifted: bool = False,
              stem: str | None = None) -> Run:
        nested, stem = stem is not None, lx.stem if stem is None else stem
        run = Run(lx, lect, alt, lifted, stem, Form(self.orth.split(stem), lead=lx.lead),
                  self.final(stem), nested=nested)
        c = self.cfg["stem"]
        if (c.get("classes") and lx.cls is None) or (c.get("finals") and run.final is None):
            return run
        for op in self.ops:
            if set(as_list(op.get("kinds"))) <= lx.kinds or "kinds" not in op:
                getattr(self, "_op_" + op["operation"])(run, op)
        return run

    def _op_slots(self, run: Run, op: dict) -> None:
        for slot in op["_slots"]:
            run.put(slot["name"], self._slot(run, slot, op), self.orth)

    def _slot(self, run: Run, slot: dict, op: dict):
        lx, name = run.lx, slot["name"]
        if not run.lifted and (
                (slot.get("stems") and run.stem not in slot["stems"])
                or (slot.get("lexemes") and lx.id not in slot["lexemes"])
                or (slot.get("pos") and not any(p in lx.pos for p in slot["pos"]))):
            return None
        req = slot.get("requires")
        if req and self.part(run, req, name) is None:
            return self._donated(run, slot, op, req) if run.lifted else None
        form = self._make(run, slot, op)
        if form is None:
            return None
        rivals = [run.surf.get(r) for r in slot.get("distinct_from") or []]
        return None if form.surface(self.orth) in rivals else form

    def _make(self, run: Run, slot: dict, op: dict, donor: dict | None = None) -> Form | None:
        name, form = slot["name"], run.base
        mode = self.part(run, slot["stem_mode"], name, donor=donor) if slot.get("stem_mode") else None
        change = self.cfg["stem_modes"].get(mode.shape) if mode else None
        if change:
            form = form.rewrite(change["rewrite"]).first(mode.step)
        if "suffix_by_final" in slot:
            f = self.rowkeys(run.final, run.lect)[-1]
            morphs = [self._morph((slot["suffix_by_final"] or {}).get(f),
                                  op["by_final_rule"].replace("{slot}", name), f, (slot["tier"],))]
        else:
            refs = slot.get("alt_parts") if run.alt == 0 and slot.get("alt_parts") else slot["parts"]
            morphs = [self.part(run, ref, name, donor=donor) for ref in refs]
            if slot.get("allomorph"):
                rule = self.spaces[refs[0].partition(".")[0]][0]["rule"].replace("{slot}", name)
                morphs[0] = self.allomorph(run, slot["allomorph"], refs[0].partition(".")[2], rule,
                                           self.rowkeys(run.final, run.lect)[-1], run.stem)
        if op.get("parts") == "needed" and None in morphs:
            return None
        for m in morphs:
            if m:
                form = (form.drop(self.orth, m.drop) if m.drop else form).add(m.shape, m.step)
        return form

    def _donated(self, run: Run, slot: dict, op: dict, req: str) -> list[Form] | None:
        """What the slot would build with each shape its defining cell has in other rows."""
        space, _, key = req.partition(".")
        ns, _ = self.spaces.get(space, ({}, None))
        if "classes" not in ns or ns.get("row"):
            return None
        shapes = dict.fromkeys(row[key][0][0] for row in self._table(ns["classes"]).values()
                               if row.get(key) and self._morph(row[key][0][0], key, None, ()))
        return [self._make(run, slot, op, {key: s}) for s in shapes] or None

    def _row_fits(self, run: Run, row: dict) -> bool:
        """Whether a row's own scope takes the word: its parts of speech and its hosts."""
        pos, host = run.lx.pos.lower(), run.lx.stem.strip().lower()
        return (not row.get("pos") or any(str(p).lower() in pos for p in row["pos"])) and (
            not row.get("stems") or host in {str(s).strip().lower() for s in row["stems"]})

    def _op_rows(self, run: Run, op: dict) -> None:
        lx = run.lx
        feats = (op.get("scope") or {}).get("feature") or {}
        open_ = run.lifted or all(str(lx.feats.get(k)) == str(v) for k, v in feats.items())
        for row, tier in op["_rows"]:
            name = op.get("cell", "{slot}").replace("{slot}", row["slot"])
            if name in as_list(op.get("skip")):
                continue
            fits = open_ and (run.lifted or self._row_fits(run, row))
            if not fits and op.get("unfit") == "skip":
                continue
            form = None
            needs = (op.get("lect_needs") or {}).get(run.lect) or {}
            if fits and (run.lifted or all(row.get(k) == v for k, v in needs.items())):
                by_final = "suffix_by_final" in row
                shape = (row["suffix_by_final"] or {}).get(run.final) if by_final else row.get("suffix") or ""
                if shape is not None:
                    m = self._morph(shape, op["rule"].replace("{slot}", row["slot"]),
                                    run.final if by_final else None, (tier,))
                    form = run.base.add(m.shape, m.step) if m else run.base
            if fits and row.get("stems") and op.get("freezes"):
                run.frozen.add(name)
            run.put(name, form, self.orth)

    def _op_variants(self, run: Run, op: dict) -> None:
        limit = int(op["always"]) if op.get("always") else len(run.lx.variants)
        for n, v in enumerate(run.lx.variants[:limit], 1):
            name = op["slot"].replace("{n}", str(n))
            run.put(name, Form(self.orth.split(str(v)), lead=""), self.orth)
            run.listed.add(name)

    def _op_blank(self, run: Run, op: dict) -> None:
        """Empty the cells of some groups: a scope, so it is skipped when scopes are lifted."""
        if run.lifted:
            return
        match = re.compile(op["match"]) if op.get("match") else None
        for name, group in self.inventory.items():
            if group in op["groups"] and name not in as_list(op.get("keep")) \
                    and name not in run.listed and (match is None or match.search(name)):
                run.put(name, None, self.orth)

    def _op_continuations(self, run: Run, op: dict) -> None:
        host = run.lx.stem
        for frm, rows in op["_rows"].items():
            for row, tier in rows:
                name = op["cell"].replace("{from}", frm).replace("{to}", row["to"])
                stems = {str(s).rstrip(self.orth.marker) for s in row["stems"]} if row.get("stems") else None
                if not run.lifted and (
                        (isinstance(row.get("hosts"), str) and host not in self.named[row["hosts"]])
                        or (stems is not None and host not in stems)
                        or (stems is None and frm in run.frozen)):
                    continue
                src = run.cells.get(frm)
                form = None
                if isinstance(src, Form) and (run.lifted or not row.get("varieties")
                                              or run.lect in row["varieties"]):
                    m = self._continuation(run, op, row["to"], run.surf[frm], tier)
                    form = src.add(m.shape, m.step) if m else None
                run.put(name, form, self.orth)
                run.stands_on[name] = frm

    def _continuation(self, run: Run, op: dict, to: str, text: str, tier: str) -> Morph | None:
        """The shape of the slot a continuation adds, on the final of the form it stands on."""
        final = self.final(text)
        for s in op["shape"]:
            if "to" in s and to not in s["to"]:
                continue
            if "allomorph" in s:
                m = self.allomorph(run, s["allomorph"], "", "", final, text, final)
            elif "rows" in s:
                value, t = s["_by_slot"].get(to, (None, tier))
                by_final = isinstance(value, dict)
                m = self._morph(value.get(final) if by_final else value, s["rule"].replace("{to}", to),
                                final if by_final else None, (tier, t))
            else:
                m = self.part(run, s["part"].replace("{to}", to), to, final=final)
            if m:
                m.drop = 0
                return m
        return None

    def _section(self, src: list) -> Any:
        """A section of a model file, or one entry of a section that is a mapping."""
        file, section, *key = src
        if key:
            return self.m.mapping(file, section).get(key[0])
        rows = self.m.records(file, section)
        return {k: v for k, v, _ in rows} if rows and rows[0][0] is not None else [v for _, v, _ in rows]

    def _veto(self, run: Run, name: str, reason: str, op: dict, root: Any = None) -> None:
        """Empty a cell and every cell that stands on it. The reason is kept where a rule
        had built the cell: a veto of a form nothing predicts says nothing."""
        if isinstance(run.cells.get(name), Form) or name in run.reasons:
            run.reasons[name] = reason
        run.put(name, None, self.orth)
        if op.get("continues") and root is not False:
            for cont, frm in run.stands_on.items():
                if frm == name:
                    self._veto(run, cont, op["continues"].replace("{slot}", root or name), op,
                               root or name)

    def _op_veto(self, run: Run, op: dict) -> None:
        """A claim that a word doesn't take a slot. Vetoes hold when scopes are lifted."""
        lx, stem = run.lx, run.stem
        if lx.id in (op.get("_except") or ()):
            return
        in_groups = [n for n, g in self.inventory.items() if g in as_list(op.get("groups"))]
        say = lambda text, **kw: _fill(text, headword=stem, **kw)      # noqa: E731
        if "_filled" in op:       # the word already fills a slot, or one ordered after it
            row = op["_filled"].get(stem.strip().lower())
            alias, order = op.get("_aliases") or {}, op.get("_order") or []
            fills = {alias.get(f, f) for f in (row or {}).get("fills") or []}
            outer = max([order.index(f) for f in fills if f in order] + [-1])
            for name in in_groups if fills else []:
                canon = alias.get(name, name)
                if canon in fills:
                    self._veto(run, name, say(op["reason"], base=row["base"],
                                              fills=" plus ".join(row["fills"])), op)
                elif canon in order and order.index(canon) < outer:
                    self._veto(run, name, say(op["reason_order"], order=" then ".join(order),
                                              outer=order[outer]), op)
        if "_lexemes" in op and lx.id in op["_lexemes"]:      # a listed lexeme takes none of these
            for name in as_list(op.get("_order")) + list(op.get("_aliases") or {}):
                if isinstance(run.cells.get(name), Form):
                    self._veto(run, name, say(op["reason"], why=str(op["_lexemes"][lx.id]).strip()), op)
        for name, why in (op.get("_lexeme_slots") or {}).get(lx.id, {}).items():
            if name in run.cells:
                self._veto(run, name, str(why).strip(), op)
        bound = {str(b[op["field"]]) for b in op.get("_bound") or [] if b.get(op["flag"]) is True}
        if stem in bound:         # a bound base is never a word on its own
            self._veto(run, op["bare"], say(op["reason_bare"]), op)
            for name in in_groups:
                if name not in (op.get("_free") or ()) and isinstance(run.cells.get(name), Form):
                    self._veto(run, name, say(op["reason"]), op)

    def _op_alternant(self, run: Run, op: dict) -> None:
        """Another shape of cells already built. It applies no rule of its own."""
        when = op.get("when") or {}
        if run.nested or ("final" in when and run.final not in as_list(when["final"])) \
                or ("_stems" in op and run.stem not in op["_stems"]):
            return
        orth, replace = self.orth, bool(op.get("overwrite"))
        built = lambda n: isinstance(run.cells.get(n), Form)      # noqa: E731
        if "_shapes" in op:       # the stem with its end dropped, and a listed shape
            for name, shape in op["_shapes"].items():
                if name in self.inventory and self._morph(shape, name, None, ()):
                    run.also(name, run.base.drop(orth, int(op.get("stem_drop") or 0)).add(str(shape)),
                             orth, True)
        if "as_lect" in op:       # the shape another lect's rows give
            other = Run(run.lx, op["as_lect"].get(run.lect, run.lect), None, False, run.stem,
                        run.base, run.final)
            m = self.allomorph(other, op["allomorph"], "", "", run.final, run.stem)
            for name in op["cells"] if m else []:
                run.also(name, run.base.add(m.shape), orth, True)
        for row in op.get("_tails") or []:      # a cell's own end, respelt
            f = op["fields"]
            rw = {"pattern": re.escape(row[f["from"]]) + "$", "to": row[f["to"]]}
            for name in [n for n in run.cells if n.endswith(row[f["cells_end"]]) and built(n)]:
                if re.search(rw["pattern"], run.surf[name]):
                    run.also(name, run.cells[name].rewrite(rw), orth)
        c = op.get("_source_tail")
        if c:                     # the end of what a slot stands on, respelt with the slot
            alias = op.get("_aliases") or {}
            row = (op.get("_filled") or {}).get(run.stem.strip().lower()) or {}
            fills = {alias.get(x, x) for x in row.get("fills") or []}
            name = op["cell"].replace("{from}", c["when_fills"]).replace("{to}", c["slot"])
            if alias.get(c["when_fills"], c["when_fills"]) in fills \
                    and alias.get(c["slot"], c["slot"]) not in fills:
                name, src = c["slot"], run.base
            else:
                src = run.cells.get(c["when_fills"]) if built(name) else None
            if isinstance(src, Form) and src.surface(orth).endswith(c["requires_final"]) \
                    and (src is not run.base or row):
                cut = src.rewrite({"pattern": re.escape(c["requires_final"]) + "$", "to": ""})
                for n, shape in enumerate(c["shapes"]):
                    run.also(name, cut.add(str(shape)), orth, replace and n == 0)
        c = op.get("_clip")
        if c and built(c["slot"]):       # a cell without its final letters, and what stands on it
            ends = re.escape(c["drops"]) + "$"
            shapes = [run.cells[c["slot"]]] + run.alts.get(c["slot"], [])
            whole = [f.surface(orth) for f in shapes if f.surface(orth).endswith(c["drops"])]
            for f in shapes:
                if re.search(ends, f.surface(orth)):
                    run.also(c["slot"], f.rewrite({"pattern": ends, "to": ""}), orth)
            nxt = "|".join(re.escape(b) for b in c.get("before_clitics") or [])
            for name in [n for n in run.cells if n.startswith(c["slot"] + "_") and nxt]:
                for f in ([run.cells[name]] if built(name) else []) + list(run.alts.get(name, [])):
                    for k in whole:
                        rw = {"pattern": "^" + re.escape(k) + "(?=" + nxt + ")",
                              "to": k[:len(k) - len(c["drops"])]}
                        if re.search(rw["pattern"], f.surface(orth)) and built(name) \
                                and f.rewrite(rw).surface(orth) != run.surf[name]:
                            run.also(name, f.rewrite(rw), orth)

    def _op_alternant_stems(self, run: Run, op: dict) -> None:
        """The shapes the cells take on another stem of the same word."""
        if run.nested:
            return
        src, lx = op["from"], run.lx
        if "_from" in op:
            stems = [x for r in op["_from"] if str(r.get(src["match"])) == run.stem
                     for x in r.get(src["field"]) or []]
        else:
            stems = lx.variants if set(src["variants"]) & lx.kinds else lx.stems
        for stem in stems:
            if not str(stem) or str(stem) == run.stem:
                continue
            other = self.build(lx, run.lect, stem=str(stem))
            for name, form in other.cells.items():
                if isinstance(form, Form) and isinstance(run.cells.get(name), Form) \
                        and name not in as_list(op.get("skip")) and name not in other.listed \
                        and name not in run.listed and other.surf[name] != run.surf[name]:
                    run.also(name, form, self.orth)

    def _op_listed(self, run: Run, op: dict) -> None:
        """A word a closed table lists in a cell has its bare form there, and not in the
        cell every other word's bare form sits in."""
        to = op["_cell"].get(run.lx.id)
        if to in as_list(op.get("own")):
            run.cells.setdefault(to, None)
        if to in op["cells"] and isinstance(run.cells.get(op["bare"]), Form) \
                and (to in self.inventory or to in as_list(op.get("own"))) \
                and (run.lifted or not isinstance(run.cells.get(to), Form)):
            run.put(to, run.cells[op["bare"]], self.orth)
            run.put(op["bare"], None, self.orth)
            run.listed.add(to)
            run.reasons.pop(to, None)

    # --- every cell ------------------------------------------------------------------------

    def cells(self, wants=None) -> Iterator[Cell]:
        """Every cell of every lexeme, or of the lexemes `wants(id)` holds for."""
        lects = self.lects()
        cols = list(dict.fromkeys(col for _, col in lects))
        for lx in self.lexemes():
            if wants is not None and not wants(lx.id):
                continue
            tiers = (lx.tier, self.tier)
            main = {c: self.build(lx, c) for c in cols}
            lifted = {c: self.build(lx, c, lifted=True) for c in cols}
            passes = {c: [self.build(lx, c, alt=i) for i in range(self.alt_passes)] for c in cols}
            names = list(self.inventory) + [n for n in main[cols[0]].cells if n not in self.inventory]
            for name in names:
                for lect, col in lects:
                    run = main[col]
                    got = run.cells.get(name)
                    alts: dict[str, Form] = {}
                    for form in [p.cells.get(name) for p in passes[col]] + run.alts.get(name, []):
                        s = form.surface(self.orth) if isinstance(form, Form) else None
                        if got and s and s != run.surf[name]:
                            alts.setdefault(s, form)
                    cand = lifted[col].cells.get(name) if got is None else None
                    yield Cell(lx.id, name, lect, got, tiers, self.name, name in run.listed,
                               run.reasons.get(name), list(alts.values()),
                               cand if isinstance(cand, list) else [cand] if cand else [])


def _fill(text: str, **values: str) -> str:
    """A reason with its {names} filled in."""
    for k, v in values.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def name_of(model, file: str) -> str:
    """The name a generation file gives its paradigm."""
    return str(model.value(file, "paradigm") or file)


def orthography(model, file: str):
    """(the orthography a generation file's forms are spelt in, the same as the matching
    key reads it)."""
    o = model.mapping(file, "orthography")
    pairs, rest = model.orthography(o["file"])
    orth = Orth.make(pairs, (), rest["break_marker"], rest["segment_markers"],
                     o.get("break_kinds"), o.get("extra_breaks") or ())
    return orth, model.matcher(orth, rest["segment_markers"], rest["fold"])


def run(model, out, file: str) -> None:
    p = Paradigm(model, file)
    for lx in p.lexemes(every=True):
        cls = lx.cls if p.cfg["stem"].get("classes") else p.final(lx.stem)
        out.lexeme(lx.id, p.name, lx.stem, cls, lx.subtype, sorted(lx.kinds), lx.built,
                   (lx.tier, p.tier))
    for cell in p.cells(out.wants):
        out.add(cell, p.orth, p.matcher)
