"""The core grammar paradigms page (features/page_core_grammar.feature).

Reads the model stage's rule, lect, lexeme and closed-paradigm tables, the cells stage's
form and form_step, and the join stage's cell_attestation. Which rule file, namespaces,
closed paradigms, parts of speech and lects it shows, and every label, are the store's
wording.
"""
from __future__ import annotations

from html import escape

from lectkit.guide_blocks import fill, marks
from lectkit.site import Page, PageContext, RenderError, one_line

CSS = """
h3{font-size:1rem;margin:1rem 0 .4rem}
.legend{display:flex;gap:1rem;font-size:.85rem;color:var(--mute);flex-wrap:wrap}
.legend span{padding:.1rem .5rem;border-radius:4px}
.legend .att{background:var(--attbg);color:var(--att)}
.legend .pred{font-style:italic}
tbody th{font-weight:500;background:var(--head);white-space:nowrap}
td.none{color:var(--mute);text-align:center}
td.att{background:var(--attbg)}td.att .w{color:var(--att);font-weight:600}
td.pred .w{color:var(--pred);font-style:italic}
.w{display:block}.seg{display:block;font-size:.75rem;color:var(--mute)}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:1rem}
details{border:1px solid var(--line);border-radius:6px;margin:.4rem 0;background:var(--bg)}
summary{cursor:pointer;padding:.45rem .7rem}
summary .hw{font-weight:700}summary .gl{color:var(--mute)}
summary .ct{float:right;font-size:.8rem;color:var(--mute)}
details .scroll{padding:0 .7rem .7rem}
"""


def _need(ctx: PageContext, mapping: object, key: str, where: str = "its wording") -> str:
    """A wording value the page can't do without, as written."""
    v = mapping.get(key) if isinstance(mapping, dict) else None
    if not isinstance(v, str) or not v.strip():
        raise RenderError(f"page {ctx.page}: {where} needs {key!r}")
    return v


def _rows(ctx: PageContext, key: str) -> list[dict]:
    """A list of mappings in the wording; empty when absent."""
    return [r for r in ctx.wording.get(key) or [] if isinstance(r, dict)]


def _para(text: object, cls: str = "") -> str:
    attr = f' class="{cls}"' if cls else ""
    return f"<p{attr}>{marks(text)}</p>" if text else ""


def _label(ctx: PageContext, name: str) -> str:
    """A slot or rule name as a reader sees it: the wording's label, or the name spaced."""
    labels = ctx.wording.get("slot_labels")
    given = labels.get(name) if isinstance(labels, dict) else None
    return one_line(given or name.replace("_", " "))


def _suffix(ctx: PageContext, value: str) -> str:
    if value.strip() in [str(m) for m in ctx.wording.get("unknown_marks") or []]:
        return escape(value.strip())
    return escape(fill(str(ctx.wording.get("suffix_pattern") or "{suffix}"), suffix=value))


def _none(ctx: PageContext) -> str:
    return f'<td class="none">{escape(_need(ctx, ctx.wording, "none_mark"))}</td>'


def _lects(ctx: PageContext) -> list[tuple[str, str]]:
    """(lect id, column label) for each lect the wording lists."""
    names = dict(ctx.con.execute("SELECT id, name FROM lect"))
    rows = _rows(ctx, "lects")
    if not rows:
        raise RenderError(f"page {ctx.page}: its wording needs 'lects'")
    return [(lid, one_line(r.get("label") or names.get(lid) or lid))
            for r in rows for lid in [_need(ctx, r, "id", "a lect")]]


def _table(head: list[str], body: list[str], cls: str = "grid") -> str:
    return (f'<div class="scroll"><table class="{cls}"><thead><tr>'
            + "".join(f"<th>{h}</th>" for h in head)
            + "</tr></thead><tbody>\n" + "\n".join(body) + "\n</tbody></table></div>")


# ── the model ──

def _class_name(ctx: PageContext, cls: str, subtype: str | None) -> str:
    labels = ctx.wording.get("class_labels")
    name = labels.get(cls) if isinstance(labels, dict) else None
    name = name or fill(str(ctx.wording.get("class_pattern") or "{class}"), **{"class": cls})
    return one_line(f"{name} {subtype}" if subtype else name)


def _case_table(ctx: PageContext, file: str) -> str:
    rows: dict[tuple, dict[str, list[str]]] = {}
    slots: list[str] = []
    for r in ctx.con.execute("SELECT class, subtype, slot, suffix FROM rule WHERE file = ? "
                             "ORDER BY id", (file,)):
        row = rows.setdefault((r["class"], r["subtype"]), {})
        if r["suffix"]:
            row.setdefault(r["slot"], []).append(r["suffix"])
        if r["slot"] not in slots:
            slots.append(r["slot"])
    body = []
    for (cls, subtype), row in rows.items():
        cells = "".join(f'<td>{", ".join(_suffix(ctx, s) for s in row[slot])}</td>'
                        if row.get(slot) else _none(ctx) for slot in slots)
        body.append(f"<tr><th>{escape(_class_name(ctx, cls, subtype))}</th>{cells}</tr>")
    head = [escape(_need(ctx, ctx.wording, "column_class"))] + [escape(_label(ctx, s)) for s in slots]
    return f'<h3>{escape(_need(ctx, ctx.wording, "case_heading"))}</h3>' + _table(head, body)


def _inventory(ctx: PageContext, lects: list[str]) -> str:
    shapes: dict[str, dict[str, set]] = {}
    marks_ = ",".join("?" * len(lects))
    for r in ctx.con.execute(
            "SELECT DISTINCT s.rule, s.shape, f.lexeme_id FROM form_step s "
            "JOIN form f ON f.id = s.form_id "
            f"WHERE f.surface IS NOT NULL AND f.lect IN ({marks_})", lects):
        shapes.setdefault(r["rule"], {}).setdefault(r["shape"] or "", set()).add(r["lexeme_id"])
    head = [escape(_need(ctx, ctx.wording, k)) for k in ("column_slot", "column_shapes", "column_lexemes")]
    out = []
    for group in _rows(ctx, "inventory"):
        space = _need(ctx, group, "namespace", "an inventory group")
        body = []
        for name, rule in sorted((rule.partition(".")[2], rule) for rule in shapes
                                 if rule.startswith(space + ".")):
            by = shapes[rule]
            shown = sorted((s for s in by if s), key=lambda s: (-len(by[s]), s))
            body.append(f"<tr><td>{escape(_label(ctx, name))}</td>"
                        f'<td>{", ".join(_suffix(ctx, s) for s in shown)}</td>'
                        f'<td class="num">{len(set().union(*by.values()))}</td></tr>')
        out.append(f'<div><h3>{escape(_need(ctx, group, "heading", "an inventory group"))}</h3>'
                   + _table(head, body, "list") + "</div>")
    return (f'<h3>{escape(_need(ctx, ctx.wording, "inventory_heading"))}</h3>'
            + _para(ctx.wording.get("inventory_intro"), "lede")
            + '<div class="cols">' + "\n".join(out) + "</div>")


# ── closed paradigms ──

def _closed(ctx: PageContext, conf: dict) -> str:
    section = _need(ctx, conf, "section", "a closed paradigm")
    lexemes = {r["id"]: r for r in ctx.con.execute("SELECT id, headword, gloss FROM lexeme")}
    cells: dict[tuple[str, str], str | None] = {}
    columns: list[str] = []
    for r in ctx.con.execute("SELECT family, cell, filled_by FROM closed_paradigm_cell "
                             "WHERE section = ? ORDER BY ord, rowid", (section,)):
        cells[(r["family"], r["cell"])] = r["filled_by"]
        if r["cell"] not in columns:
            columns.append(r["cell"])
    labels = conf.get("cell_labels") if isinstance(conf.get("cell_labels"), dict) else {}
    gap = f'<td class="none">{escape(_need(ctx, conf, "gap", "a closed paradigm"))}</td>'
    body = []
    for fam in ctx.con.execute("SELECT family FROM closed_paradigm WHERE section = ? "
                               "ORDER BY ord", (section,)):
        tds = []
        for c in columns:
            lex = lexemes.get(cells.get((fam["family"], c)))
            tds.append(gap if lex is None else
                       f'<td><span class="w">{escape(one_line(lex["headword"]))}</span>'
                       f'<span class="seg">{escape(one_line(lex["gloss"]))}</span></td>')
        body.append(f'<tr><th>{escape(fam["family"])}</th>{"".join(tds)}</tr>')
    head = [escape(_need(ctx, conf, "column_family", "a closed paradigm"))] \
        + [escape(one_line(labels.get(c) or c)) for c in columns]
    return _para(conf.get("intro")) + _table(head, body)


# ── lexemes ──

def _lexeme(ctx: PageContext, lex, lects: list[tuple[str, str]]) -> str:
    forms: dict[str, dict[str, object]] = {}
    shown = {lid for lid, _ in lects}
    for f in ctx.con.execute(
            "SELECT f.id, f.slot, f.lect, f.surface, f.segmented, a.status FROM form f "
            "LEFT JOIN cell_attestation a ON a.form_id = f.id "
            "WHERE f.lexeme_id = ? AND f.surface IS NOT NULL ORDER BY f.id", (lex["id"],)):
        if f["lect"] in shown:
            forms.setdefault(f["slot"], {})[f["lect"]] = f
    if not forms:
        return ""
    body, attested = [], 0
    labels = ctx.wording.get("slot_labels") if isinstance(ctx.wording.get("slot_labels"), dict) else {}
    for slot, by in forms.items():
        first = next(by[lid] for lid, _ in lects if lid in by)
        steps = [r[0] for r in ctx.con.execute(
            "SELECT rule FROM form_step WHERE form_id = ? AND alt = 0 ORDER BY pos", (first["id"],))]
        label = _label(ctx, slot) if slot in labels or not steps else \
            " + ".join(_label(ctx, s.partition(".")[2] or s) for s in steps)
        tds = []
        for lid, _ in lects:
            f = by.get(lid)
            if f is None:
                tds.append(_none(ctx))
                continue
            att = f["status"] == "attested"
            attested += att
            tds.append(f'<td class="{"att" if att else "pred"}">'
                       f'<span class="w">{escape(f["surface"])}</span>'
                       f'<span class="seg">{escape(f["segmented"] or f["surface"])}</span></td>')
        body.append(f'<tr><th>{escape(label)}</th>{"".join(tds)}</tr>')
    ctx.counts["lexemes"] += 1
    ctx.counts["rows"] += len(forms)
    ctx.counts["cells attested"] += attested
    count = fill(_need(ctx, ctx.wording, "count_pattern"), cells=len(forms), attested=attested)
    head = [escape(_need(ctx, ctx.wording, "column_cell"))] + [escape(lab) for _, lab in lects]
    return (f'<details id="{escape(lex["id"])}"><summary>'
            f'<span class="hw">{escape(one_line(lex["headword"]))}</span> '
            f'<span class="gl">{escape(one_line(lex["gloss"]))}</span> '
            f'<span class="ct">{escape(count)}</span></summary>'
            + _table(head, body) + "</details>")


def _groups(ctx: PageContext, lects: list[tuple[str, str]]) -> list[tuple[str, str, str]]:
    groups = _rows(ctx, "groups")
    if not groups:
        return []
    tags = [_need(ctx, g, "pos", "a group") for g in groups]
    pos: dict[str, set[str]] = {}
    for r in ctx.con.execute("SELECT lexeme_id, pos FROM lexeme_pos"):
        pos.setdefault(r["lexeme_id"], set()).add(r["pos"])
    paradigm = ctx.wording.get("paradigm")
    sql = "SELECT id, headword, gloss FROM lexeme l"
    if paradigm:
        sql += " WHERE EXISTS (SELECT 1 FROM lexeme_paradigm p WHERE p.lexeme_id = l.id" \
               " AND p.paradigm = ?)"
    blocks: dict[str, list[str]] = {t: [] for t in tags}
    for lex in ctx.con.execute(sql + " ORDER BY headword, id", (paradigm,) if paradigm else ()):
        tag = next((t for t in tags if t in pos.get(lex["id"], ())), None)
        block = _lexeme(ctx, lex, lects) if tag else ""
        if block:
            blocks[tag].append(block)
    return [(str(g.get("id") or tag.replace(" ", "-")), _need(ctx, g, "heading", "a group"),
             _para(g.get("intro"), "lede") + "\n".join(blocks[tag]))
            for g, tag in zip(groups, tags) if blocks[tag]]


def render(ctx: PageContext) -> str:
    w = ctx.wording
    lects = _lects(ctx)
    sections: list[tuple[str, str, str]] = []
    if w.get("case_rules") or w.get("inventory"):
        model = _para(w.get("model_intro"))
        if w.get("case_rules"):
            model += _case_table(ctx, str(w["case_rules"]))
        if w.get("inventory"):
            model += _inventory(ctx, [lid for lid, _ in lects])
        sections.append(("model", _need(ctx, w, "model_heading"), model))
    for conf in _rows(ctx, "closed"):
        sections.append((str(conf.get("id") or conf.get("section")),
                         _need(ctx, conf, "heading", "a closed paradigm"), _closed(ctx, conf)))
    sections += _groups(ctx, lects)
    none = ctx.opt("legend_none")
    legend = (f'<div class="legend"><span class="att">{ctx.text("legend_attested")}</span>'
              f'<span class="pred">{ctx.text("legend_predicted")}</span>'
              + (f"<span>{none}</span>" if none else "") + "</div>")
    toc = "".join(f'<a href="#{escape(sid)}">{escape(one_line(t))}</a>' for sid, t, _ in sections)
    body = "\n".join(f'<section id="{escape(sid)}"><h2>{escape(one_line(t))}</h2>\n{html}</section>'
                     for sid, t, html in sections)
    return ctx.shell(legend + (f'\n<nav class="toc">{toc}</nav>' if toc else "") + "\n" + body, CSS)


PAGE = Page("core-grammar", render)
