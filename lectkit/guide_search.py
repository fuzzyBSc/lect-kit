"""The two files a dictionary's search reads beside its index (features/guide_pages.feature).

Both are a dictionary family's configuration in render/guides.yaml, and neither holds a
word the kit wrote.

    glossary    {file, groups: [{name, guide, match, split, keys, fold}]}. Each group is one
                guide of the family, by file stem. `match` is a pattern tried on each line
                of its prose: group 1 names what is explained and group 2 is the
                explanation. The names are group 1 cut at `split`, or every match of `keys`
                in it. `fold` puts names in one case. The first explanation of a name stands.
                The file holds {group: {name: explanation}} and, under "source", each
                group's guide's anchor.
    morphology  {file, minimum_root, class_markers, suffixes: {files, class_note},
                rules: {files, skip, by_slot}, more: [shape], glosses: [{file, sections,
                form, gloss}], bound}. The endings a search may take off a word: every row of the
                `suffix` table from the listed files (a closing note on its gloss that
                `class_note` matches, group 1, names its classes, cut at "/"), every shape
                of the `rule` table from the listed files, glossed by the slots it fills,
                and the shapes listed under `more`. A shape is keyed without the
                orthography's markers. A shape still without a gloss takes one from the
                listed sections of a model file (each record's `form` and `gloss` fields),
                or failing that from the entries headed by it. `rules.by_slot` ({files,
                labels, classes, class_note, skip}) glosses the shapes of class files whose
                rows are keyed by something other than a slot: a key is named by the
                slot that uses it as a part and has the fewest parts (the slot tables say
                which namespace reads which class file), under `labels` or else the
                slot's name, spaced; `class_note` ("{gloss}", "{classes}") adds the classes
                the shape fills the key in, each by its name in `classes`. A key no slot
                uses is left out. It adds no shape: it glosses those the other sources
                list and leave without one. The file holds
                {v, minimum_root, class_markers, sfx: [[key, as written, gloss, classes?, anchor?]]},
                longest key first. The anchor is that of the one entry whose headword or
                variant, opening with the `bound` mark, has the key.
"""
from __future__ import annotations

import json
import re
import sqlite3

from lectkit.site import RenderError, one_line

_MARKS = re.compile(r"[`*]|\[\[|\]\]")


def _pattern(raw: object, what: str) -> re.Pattern:
    try:
        return re.compile(str(raw), re.M)
    except re.error:
        raise RenderError(f"render/guides.yaml: {what} isn't a pattern") from None


def _plain(text: str) -> str:
    return one_line(_MARKS.sub("", text))


def glossary(rule: dict, prose: dict[str, str], anchors: dict[str, str]) -> str:
    """The glossary file's text. `prose` and `anchors` are by guide file stem."""
    out: dict = {}
    source: dict[str, str] = {}
    for grp in rule.get("groups") or []:
        name, stem = str(grp.get("name") or ""), str(grp.get("guide") or "")
        if not name or "match" not in grp:
            raise RenderError("render/guides.yaml: a glossary group needs a name and a match")
        found: dict[str, str] = {}
        match = _pattern(grp["match"], f"glossary group {name}: match")
        keys = _pattern(grp["keys"], f"glossary group {name}: keys") if grp.get("keys") else None
        if match.groups < 2:
            raise RenderError(f"render/guides.yaml: glossary group {name}: match needs two groups")
        for m in match.finditer(prose.get(stem, "")):
            meaning = _plain(m.group(2))
            head = m.group(1) if keys else _plain(m.group(1))
            names = keys.findall(head) if keys else \
                head.split(str(grp["split"])) if grp.get("split") else [head]
            for n in names if meaning else []:
                n = n.strip().casefold() if grp.get("fold") else n.strip()
                if n:
                    found.setdefault(n, meaning)
        out[name] = found
        if stem in anchors:
            source[name] = anchors[stem]
    out["source"] = source
    return json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n"


def _markers(con: sqlite3.Connection) -> list[str]:
    return [json.loads(d) for (d,) in con.execute(
        "SELECT data FROM model_record WHERE format = 'orthography' AND section IN "
        "('break_marker', 'segment_markers') ORDER BY ord")]


def _by_slot(con: sqlite3.Connection, how: object, key) -> dict[str, str]:
    """{shape's key: gloss} for the shapes of class files, each rule key named by the
    simplest slot that uses it as a part."""
    if not isinstance(how, dict):
        return {}
    labels = how.get("labels") if isinstance(how.get("labels"), dict) else {}
    names = how.get("classes") if isinstance(how.get("classes"), dict) else {}
    skip = [str(s) for s in how.get("skip") or []]
    spaces: dict[str, set[str]] = {}            # class file -> the namespaces that read it
    for ns, data in con.execute("SELECT key, data FROM model_record WHERE section = 'namespaces'"):
        d = json.loads(data)
        if isinstance(d, dict) and isinstance(d.get("classes"), str):
            spaces.setdefault(d["classes"], set()).add(ns)
    parts: dict[tuple, list[str]] = {}
    for table, slot, ord_, part in con.execute(
            "SELECT p.slot_table, p.slot, s.ord, p.part FROM slot_part p JOIN slot s ON s.slot_table = "
            "p.slot_table AND s.name = p.slot WHERE p.alt = 0 ORDER BY p.slot_table, s.ord, p.ord"):
        parts.setdefault((table, ord_, slot), []).append(part)
    out: dict[str, list[str]] = {}
    for f in how.get("files") or []:
        named: dict[str, str] = {}              # rule key -> its slot
        for (_, _, slot), mine in sorted(parts.items(), key=lambda x: (len(x[1]), x[0])):
            for part in mine:
                ns, _, k = part.partition(".")
                if ns in spaces.get(str(f), ()):
                    named.setdefault(k, slot)
        found: dict[str, dict[str, list[str]]] = {}
        for cls, shape, k in con.execute(
                "SELECT class, suffix, slot FROM rule WHERE file = ? AND suffix IS NOT NULL ORDER BY id", (str(f),)):
            if key(shape) and shape not in skip and k in named:
                classes = found.setdefault(key(shape), {}).setdefault(named[k], [])
                if cls not in classes:
                    classes.append(cls)
        for shape, slots in found.items():
            for slot, classes in slots.items():
                gloss = one_line(labels.get(slot) or slot.replace("_", " "))
                if how.get("class_note"):
                    gloss = str(how["class_note"]).replace("{gloss}", gloss).replace(
                        "{classes}", ", ".join(one_line(names.get(c, c)) for c in classes))
                out.setdefault(shape, []).append(gloss)
    return {k: " / ".join(v) for k, v in out.items()}


def morphology(con: sqlite3.Connection, rule: dict, bound: dict[str, list[tuple[str, str]]]) -> str:
    """The morphology file's text. `bound` gives, for each form an entry is headed by or
    lists as a variant, the (anchor, gloss) of the entries that have it."""
    markers = [m for m in _markers(con) if m]

    def key(shape: object) -> str:
        k = one_line(shape).casefold()
        for m in markers:
            k = k.replace(m, "")
        return k
    mark = str(rule.get("bound") or "-")
    merged: dict[str, dict] = {}
    sx = rule.get("suffixes") or {}
    note = _pattern(sx["class_note"], "morphology: class_note") if sx.get("class_note") else None
    for f in sx.get("files") or []:
        for surface, canonical, gloss in con.execute(
                "SELECT surface, canonical, gloss FROM suffix WHERE file = ? ORDER BY ord", (str(f),)):
            gloss, classes = one_line(gloss), []
            m = note.search(gloss) if note else None
            if m:
                classes = [c.strip().lstrip(mark) for c in m.group(1).split("/") if c.strip().lstrip(mark)]
                gloss = gloss[:m.start()].strip()
            row = merged.setdefault(key(surface), {
                "as": one_line(canonical) or mark + one_line(surface), "gloss": gloss, "classes": classes})
            row["gloss"] = row["gloss"] or gloss
    rules = rule.get("rules") or {}
    skip = [str(s) for s in rules.get("skip") or []]
    slots: dict[str, list[str]] = {}
    for f in rules.get("files") or []:
        for shape, slot in con.execute(
                "SELECT suffix, slot FROM rule WHERE file = ? AND suffix IS NOT NULL ORDER BY id", (str(f),)):
            if key(shape) and shape not in skip and slot not in slots.setdefault(key(shape), []):
                slots[key(shape)].append(slot)
    for k, names in slots.items():
        row = merged.setdefault(k, {"as": mark + k, "gloss": "", "classes": []})
        row["gloss"] = row["gloss"] or " / ".join(sorted(names))
    for shape in rule.get("more") or []:
        if key(shape):
            merged.setdefault(key(shape), {"as": mark + key(shape), "gloss": "", "classes": []})
    spare: dict[str, str] = {}
    for g in rule.get("glosses") or []:
        for section in g.get("sections") or []:
            for (data,) in con.execute("SELECT data FROM model_record WHERE file = ? AND section = ? "
                                       "ORDER BY ord", (str(g.get("file")), str(section))):
                rec = json.loads(data)
                rec = rec if isinstance(rec, dict) else {}
                form, gloss = key(rec.get(str(g.get("form") or "form"))), one_line(rec.get(str(g.get("gloss") or "gloss")))
                if form and gloss:
                    spare.setdefault(form, gloss)
    composed = _by_slot(con, rules.get("by_slot"), key)
    by_key: dict[str, list[tuple[str, str]]] = {}
    for form, entries in bound.items():
        if form.startswith(mark) and key(form):
            for e in entries:
                if e[0] not in [i for i, _ in by_key.setdefault(key(form), [])]:
                    by_key[key(form)].append(e)
    sfx = []
    for k in sorted(merged, key=lambda k: (-len(k), k)):
        ids = [i for i, _ in by_key.get(k, [])]
        said = " / ".join(dict.fromkeys(g for _, g in by_key.get(k, []) if g))
        row = [k, merged[k]["as"], merged[k]["gloss"] or spare.get(k) or composed.get(k) or said]
        if merged[k]["classes"] or len(ids) == 1:
            row.append(merged[k]["classes"])
        if len(ids) == 1:
            row.append(ids[0])
        sfx.append(row)
    return json.dumps({"v": 1, "minimum_root": int(rule.get("minimum_root") or 0),
                       "class_markers": [str(c) for c in rule.get("class_markers") or []],
                       "sfx": sfx}, ensure_ascii=False, separators=(",", ":")) + "\n"
