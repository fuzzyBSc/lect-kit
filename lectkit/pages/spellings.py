"""The historical spellings page (features/page_spellings.feature).

Reads the model stage's spelling_register, spelling_rule and historical_form tables.
"""
from __future__ import annotations

import json
import re
from html import escape

from lectkit.site import Page, PageContext, one_line

CSS = """
.hs{font-family:"Charis SIL","Doulos SIL","Gentium Plus","Noto Serif",serif;font-weight:700}
"""


def _plain(value: object) -> str:
    """One line of register text without the marks registers write around letters:
    angle brackets and code backticks."""
    return one_line(str(value if value is not None else "").translate(_MARKS))


_MARKS = str.maketrans("", "", "<>`")


def _alts(value: object) -> str:
    """A list of alternatives, or its JSON text, as text separated by slashes."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            pass
    if not isinstance(value, list):
        value = [value]
    return " / ".join(_plain(x) for x in value if x not in (None, ""))


def _year(reg) -> str:
    """The year in the register's own name where it has one, else its stated date."""
    m = re.search(r"\d{4}", reg["register"]) or re.search(r"\d{4}", str(reg["year"] or ""))
    return m.group(0) if m else ""


def _first_clause(text: object) -> str:
    """Text up to its first full stop, dash, semicolon or bracket."""
    return re.split(r"\. | — |; | \(", _plain(text))[0].strip()


def _language(ctx: PageContext, reg) -> str:
    labels = ctx.wording.get("language_labels")
    if isinstance(labels, dict) and labels.get(reg["register"]):
        return one_line(labels[reg["register"]])
    return _first_clause(reg["language"])


def _label(ctx: PageContext, reg) -> str:
    labels = ctx.wording.get("labels")
    if isinstance(labels, dict) and labels.get(reg["register"]):
        return one_line(labels[reg["register"]])
    who = re.split(r"[,(;]| — ", _plain(reg["author"] or reg["register"]))[0].strip()
    for title in ctx.wording.get("drop_titles") or []:
        if who.startswith(f"{title} "):
            who = who[len(str(title)) + 1:]
    return f"{who} {_year(reg)}".strip()


def _example(data: str | None) -> str:
    exs = (json.loads(data) if data else {}).get("examples") or []
    if not exs or not isinstance(exs[0], dict):
        return ""
    h, m = _alts(exs[0].get("historical")), _alts(exs[0].get("modern"))
    if not h:
        return ""
    return f'<span class="hs">{escape(h)}</span>' + (f" → {escape(m)}" if m else "")


def render(ctx: PageContext) -> str:
    con = ctx.con
    n_rules = dict(con.execute("SELECT register, count(*) FROM spelling_rule GROUP BY 1"))
    n_words = dict(con.execute("SELECT register, count(DISTINCT historical) FROM historical_form"
                               " GROUP BY 1"))
    regs = [r for r in con.execute("SELECT * FROM spelling_register")
            if n_rules.get(r["register"]) or n_words.get(r["register"])]
    regs.sort(key=lambda r: (_year(r) or "9999", _label(ctx, r)))
    with_rules = [r for r in regs if n_rules.get(r["register"])]

    rows = []
    for r in regs:
        rid, name = escape(r["register"]), escape(_label(ctx, r))
        if n_rules.get(r["register"]):
            name = f'<a href="#{rid}">{name}</a>'
        rows.append(f"<tr><td>{name}</td><td>{escape(_language(ctx, r))}</td>"
                    f'<td class="num">{n_rules.get(r["register"], "")}</td>'
                    f'<td class="num">{n_words.get(r["register"], "")}</td></tr>')
    head = "".join(f"<th>{ctx.text(k)}</th>" for k in
                   ("column_register", "column_language", "column_rules", "column_words"))
    note = ctx.opt("summary_note")
    summary = (f'<section id="registers"><h2>{ctx.text("summary_heading")}</h2>\n'
               f'<div class="scroll"><table><thead><tr>{head}</tr></thead>'
               f'<tbody>{"".join(rows)}</tbody></table></div>\n'
               + (f'<p class="note">{note}</p>' if note else "") + "</section>")

    rule_head = "".join(f"<th>{ctx.text(k)}</th>" for k in
                        ("column_written", "column_modern", "column_context", "column_confidence",
                         "column_example"))
    sections = []
    for r in with_rules:
        body = []
        for rule in con.execute("SELECT * FROM spelling_rule WHERE register = ? ORDER BY id",
                                (r["register"],)):
            body.append(f'<tr><td class="hs">{escape(_alts(rule["historical"]))}</td>'
                        f'<td>{escape(_alts(rule["modern"]))}</td>'
                        f'<td class="mute">{escape(_plain(rule["context"]))}</td>'
                        f'<td>{escape(_plain(rule["confidence"]))}</td>'
                        f'<td>{_example(rule["data"])}</td></tr>')
        sections.append(f'<section id="{escape(r["register"])}"><h2>{escape(_label(ctx, r))}</h2>\n'
                        f'<div class="scroll"><table><thead><tr>{rule_head}</tr></thead>'
                        f'<tbody>{"".join(body)}</tbody></table></div></section>')
    toc = "".join(f'<a href="#{escape(r["register"])}">{escape(_label(ctx, r))}</a>'
                  for r in with_rules)
    return ctx.shell(f'<nav class="toc"><a href="#registers">{ctx.text("summary_heading")}</a>'
                     f'{toc}</nav>\n{summary}\n' + "\n".join(sections), CSS)


PAGE = Page("spellings", render)
