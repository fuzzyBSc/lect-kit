"""The multi-word patterns page (features/page_multiword.feature).

Reads the model stage's construction and construction_role tables and the derived stage's
construction_verdict. Which construction file and sections it shows, and every label, are
the store's wording.
"""
from __future__ import annotations

import json
import re
from html import escape

from lectkit.guide_blocks import fill, marks
from lectkit.site import Page, PageContext, RenderError, one_line

CSS = """
h3{font-size:1rem;margin:1.6rem 0 .4rem}
.sc{font-variant:small-caps;font-style:normal}
span.note{color:var(--mute);font-size:.85rem}
.lex p,.lex ul{max-width:80ch;margin:.4rem 0}
"""
_ROLE = re.compile(r"<([^<>]+)>")


def _need(ctx: PageContext, mapping: object, key: str, where: str = "its wording") -> str:
    """A wording value the page can't do without, as written."""
    v = mapping.get(key) if isinstance(mapping, dict) else None
    if not isinstance(v, str) or not v.strip():
        raise RenderError(f"page {ctx.page}: {where} needs {key!r}")
    return v


def _label(ctx: PageContext, name: object) -> str:
    """A slot or role name as a reader sees it: the wording's label, or the name without
    its namespace, spaced."""
    labels = ctx.wording.get("slot_labels")
    given = labels.get(str(name)) if isinstance(labels, dict) else None
    return one_line(given or str(name).rpartition(".")[2].replace("_", " "))


def _para(text: object, cls: str = "", lead: str = "") -> str:
    attr = f' class="{cls}"' if cls else ""
    return f"<p{attr}>{lead}{marks(text)}</p>" if text else ""


def _forms(ctx: PageContext, marking: object) -> str:
    """The forms a role takes: each alternative's slot, with its host where that isn't
    the host the wording leaves unsaid."""
    keys = [str(k) for k in ctx.wording.get("marking_keys") or ["slot"]]
    out = []
    for alt in marking if isinstance(marking, list) else []:
        cell = next((alt[k] for k in keys if alt.get(k)), None) if isinstance(alt, dict) else None
        if not cell:
            continue
        host = alt.get("host")
        out.append(escape(_label(ctx, cell)) + (
            f' <span class="note">({escape(one_line(host))})</span>'
            if host and host != ctx.wording.get("default_host") else ""))
    return ", ".join(dict.fromkeys(out))


def _describe(ctx: PageContext, end: dict) -> str:
    """What a construction's row says of one of its ends, key by key."""
    return "; ".join(
        f"{_label(ctx, k)}: " + ", ".join(_label(ctx, v) for v in (vs if isinstance(vs, list) else [vs]))
        for k, vs in end.items())


def _construction(ctx: PageContext, c, verdicts: dict | None) -> str:
    w = ctx.wording
    data = json.loads(c["data"])
    h = [f'<div class="lex" id="{escape(c["id"])}"><h3>{escape(one_line(c["name"] or c["id"]))}</h3>']
    if c["gloss_frame"]:
        frame = "".join(f'<span class="sc">{escape(_label(ctx, m))}</span>' if i % 2 else escape(m)
                        for i, m in enumerate(_ROLE.split(one_line(c["gloss_frame"]))))
        h.append(f"<p><i>{frame}</i></p>")
    h.append(_para(c["meaning"]))
    items = []
    for r in ctx.con.execute("SELECT name, macro, core, marking FROM construction_role "
                             "WHERE file = ? AND construction_id = ? ORDER BY ord",
                             (c["file"], c["id"])):
        forms = _forms(ctx, json.loads(r["marking"]) if r["marking"] else None)
        kind = _need(ctx, w, "role_core" if r["core"] else "role_optional")
        what = ", ".join(p for p in (one_line(r["macro"]).lower(), one_line(kind)) if p)
        items.append(f'<li><b>{escape(_label(ctx, r["name"]))}</b> '
                     f'<span class="note">({escape(what)})</span>'
                     + (f": {forms}" if forms else "") + "</li>")
    own = (w.get("operators") or {}).get(c["id"]) or {}
    for end, key in (("dependent", "dependent_label"), ("head", "head_label")):
        if isinstance(data.get(end), dict) and data[end]:
            label = own.get(key) or _need(ctx, w, key)
            items.append(f"<li><b>{escape(one_line(label))}</b>: "
                         f"{marks(own.get(end) or _describe(ctx, data[end]))}</li>")
    if items:
        h.append("<ul>" + "".join(items) + "</ul>")
    for key, label in (("claim", "claim_label"), ("falsifier", "falsifier_label")):
        if c[key]:
            h.append(_para(c[key], lead=f'<b>{escape(_need(ctx, w, label))}</b> '))
    if verdicts:
        h.append(_para(fill(_need(ctx, w, "verdict_pattern"), holds=verdicts.get("holds", 0),
                            refuted=verdicts.get("refuted", 0), tested=sum(verdicts.values()),
                            undecided=verdicts.get("ambiguous", 0) + verdicts.get("unlinked", 0)),
                       "note"))
    ctx.counts["constructions"] += 1
    return "".join(h) + "</div>"


def render(ctx: PageContext) -> str:
    w = ctx.wording
    file = _need(ctx, w, "model_file")
    sections = [s for s in w.get("sections") or [] if isinstance(s, dict)]
    if not sections:
        raise RenderError(f"page {ctx.page}: its wording needs 'sections'")
    verdicts: dict[str, dict[str, int]] = {}
    for cid, verdict, n in ctx.con.execute(
            "SELECT construction_id, verdict, count(*) FROM construction_verdict GROUP BY 1, 2"):
        verdicts.setdefault(cid, {})[verdict] = n
    parts = [_para(w.get("intro"), "note")]
    for sec in sections:
        rows = ctx.con.execute("SELECT * FROM construction WHERE file = ? AND section = ? "
                               "ORDER BY ord", (file, _need(ctx, sec, "section", "a section"))
                               ).fetchall()
        if rows and sec.get("heading"):
            parts.append(f'<h2>{escape(one_line(sec["heading"]))}</h2>')
        parts += [_construction(ctx, c, verdicts.get(c["id"])) for c in rows]
    return ctx.shell("\n".join(p for p in parts if p), CSS)


PAGE = Page("multiword-patterns", render)
