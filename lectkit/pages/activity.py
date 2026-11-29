"""The activity page: which stamped guides changed lately (features/revisions.feature).

It reads the store's revision history (lectkit/revisions.py) and its guide families, and
no table. Its wording gives `bands`, a list of {days, label} in order: an entry is listed
under the first band whose `days` is at least its age in days, and a band with no `days`
takes the rest. The wording also gives the column headings (column_entry, column_changed,
column_revisions, column_labels, column_sections) and `label_names`, the words for each label.
Dates are worded as the stamps are, by the wording of render/revisions.yaml.
"""
from __future__ import annotations

from html import escape
from pathlib import Path

from lectkit import guide_pages, guides, revisions
from lectkit.site import Page, PageContext, RenderError, one_line

CSS = """
section.band table{width:100%}td.when{white-space:nowrap}
"""


def _bands(ctx: PageContext) -> list[tuple[int | None, str]]:
    rows = ctx.wording.get("bands")
    if not isinstance(rows, list) or not rows or any(
            not isinstance(r, dict) or not r.get("label") for r in rows):
        raise RenderError(f"page {ctx.page}: its wording needs 'bands', each with a label")
    return [(int(r["days"]) if r.get("days") is not None else None, one_line(r["label"])) for r in rows]


def render(ctx: PageContext) -> str | None:
    hist = revisions.history(ctx.store)
    if hist is None or not hist.records:
        ctx.counts["stores with no revision history to show"] += 1
        return None
    bands = _bands(ctx)
    families = {f["name"]: f for f in (guide_pages.load_config(ctx.store) or {}).get("families") or []}
    names = ctx.wording.get("label_names")
    names = names if isinstance(names, dict) else {}
    today = revisions.today()
    listed: dict[int, list[tuple[str, str, str]]] = {}
    for name, rels in hist.members.items():
        fam = families[name]
        anchors = guide_pages.anchors(fam, [Path(r).stem for r in rels])
        file = ctx.files.get(name)
        for rel in rels:
            rec = hist.public(rel)
            if rec is None:
                continue
            y, m, d = (int(x) for x in rec["last"].split("-"))
            age = (today - today.replace(year=y, month=m, day=d)).days
            band = next((i for i, (days, _) in enumerate(bands) if days is None or age <= days), None)
            if band is None:
                ctx.counts["entries older than every band, not listed"] += 1
                continue
            g = guides.read(Path(ctx.store) / rel, rel)
            title = escape(one_line(guide_pages._fm(g, fam, "title") or Path(rel).stem))
            if file and fam["kind"] == "dictionary":
                title = f'<a href="{escape(file)}#{escape(anchors[Path(rel).stem])}">{title}</a>'
            latest = [r for r in rec["revisions"] if r["date"] == rec["last"]]
            labels = list(dict.fromkeys(x for r in latest for x in r["labels"]))
            sections = list(dict.fromkeys(x for r in latest for x in r["sections"]))
            listed.setdefault(band, []).append((rec["last"], rel, (
                f"<tr><td>{title}</td>"
                f'<td class="when">{revisions.time_html(rec["last"], hist.conf["wording"])}</td>'
                f'<td class="num">{rec["count"]}</td>'
                f'<td>{escape(", ".join(one_line(names.get(x, x)) for x in labels))}</td>'
                f'<td class="mute">{escape(", ".join(sections))}</td></tr>')))
            ctx.counts["entries listed"] += 1
    head = "".join(f"<th>{ctx.text(k)}</th>" for k in
                   ("column_entry", "column_changed", "column_revisions", "column_labels", "column_sections"))
    out = []
    for i, (_, label) in enumerate(bands):
        rows = sorted(listed.get(i, []), key=lambda r: r[1])
        rows.sort(key=lambda r: r[0], reverse=True)
        if rows:
            out.append(f'<section class="band" id="band-{i + 1}"><h2>{escape(label)} '
                       f'<span class="mute">({len(rows)})</span></h2>\n<div class="scroll"><table>'
                       f"<thead><tr>{head}</tr></thead><tbody>{''.join(r[2] for r in rows)}"
                       f"</tbody></table></div></section>")
    return ctx.shell("\n".join(out), CSS)


PAGE = Page("activity", render)
