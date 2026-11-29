"""The sounds page (features/page_phonology.feature).

Reads the model stage's phon_segment, phon_resolution, phon_rule, phon_sequence and
phon_contour tables, the derived stage's phon_example table, and the records of the file
of format `phonology` in model_record. A segment with a place or a manner is charted by
those; a segment with a length is charted by length. Every name and label is the store's.
"""
from __future__ import annotations

import json
from html import escape

from lectkit.phonetics import default_on
from lectkit.site import Page, PageContext, one_line

FORMAT = "phonology"

CSS = """
.ipa{font-family:"Charis SIL","Doulos SIL","Gentium Plus","Noto Serif",serif}
td.ph{min-width:7rem}td.ph .sp{font-weight:700;display:block}
td.ph .ipa{color:var(--mute)}
.syl{display:block;font-size:.75rem;color:var(--mute)}
.on{color:var(--att);font-weight:600}.off{color:var(--mute)}
.ex{display:inline-block;margin:0 .9rem .3rem 0}
table.mx td,table.mx th{text-align:center;padding:.2rem .35rem;min-width:1.8rem}
table.mx td.y{background:var(--attbg);color:var(--att)}
"""


# Each section's wording keys: its heading, and its optional intro and note.
SECTION_WORDING = {
    "consonants": ("consonants_heading", "consonants_intro", "consonants_note"),
    "vowels": ("vowels_heading", "vowels_intro", "vowels_note"),
    "words": ("words_heading", "words_intro", "words_note"),
    "spelling": ("spelling_heading", "spelling_intro", "spelling_note"),
    "rules": ("rules_heading", "rules_intro", "rules_note"),
    "phonotactics": ("phonotactics_heading", "phonotactics_intro", "phonotactics_note"),
    "accent": ("accent_heading", "accent_intro", "accent_note"),
}


def _ipa(text: str) -> str:
    return f'<span class="ipa">{escape(text)}</span>'


def _raw(ctx: PageContext, key: str) -> str:
    return one_line(ctx.wording.get(key))


def _fill(ctx: PageContext, key: str, **values: str) -> str:
    """A wording sentence with each {name} replaced by its value in bold."""
    text = ctx.text(key)
    for name, value in values.items():
        text = text.replace("{" + name + "}", f"<b>{escape(value)}</b>")
    return text


def _either(ctx: PageContext, values: list) -> str:
    word = _raw(ctx, "or")
    return (f" {word} " if word else ", ").join(one_line(v) for v in values)


def _table(head: list[str], rows: list[str], cls: str = "") -> str:
    attr = f' class="{cls}"' if cls else ""
    return (f'<div class="scroll"><table{attr}><thead><tr>'
            + "".join(f"<th>{h}</th>" for h in head)
            + f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def _axis(ctx: PageContext, key: str, found: list[str]) -> list[tuple[str, str]]:
    """(name, label) for a chart's rows or columns: the wording's list in its order, then
    every name the segments use that it leaves out, under the name itself."""
    out = [(one_line(row.get("name")), one_line(row.get("label")))
           for row in ctx.wording.get(key) or [] if isinstance(row, dict)]
    named = {name for name, _ in out}
    for name in found:
        if name not in named:
            named.add(name)
            out.append((name, name))
    return out


def _names(segs: list, field: str) -> list[str]:
    return [s[field] for s in segs if s[field]]


class _Sounds:
    def __init__(self, ctx: PageContext):
        self.ctx = ctx
        self.all = {r["phoneme"]: r for r in ctx.con.execute(
            "SELECT * FROM phon_segment ORDER BY ord")}
        own = [s for s in self.all.values() if not s["same_as"]]
        self.consonants = [s for s in own if s["place"] or s["manner"]]
        self.vowels = [s for s in own if s["length"] and not (s["place"] or s["manner"])]
        self.order = {ph: i for i, ph in enumerate(self.all)}

    def spelling(self, seg) -> str:
        also = [a["phoneme"] for a in self.all.values() if a["same_as"] == seg["phoneme"]]
        return " / ".join([seg["phoneme"]] + also)

    def phonemic(self, phoneme: str) -> str:
        seg = self.all.get(phoneme)
        return _ipa(f'/{seg["phonemic"] if seg else phoneme}/')

    def ranked(self, phonemes: set[str]) -> list[str]:
        return sorted(phonemes, key=lambda p: (self.order.get(p, len(self.order)), p))


def _consonants(ctx: PageContext, s: _Sounds) -> str:
    places = _axis(ctx, "places", _names(s.consonants, "place"))
    rows = []
    for manner, label in _axis(ctx, "manners", _names(s.consonants, "manner")):
        cells, any_here = [], False
        for place, _ in places:
            here = [c for c in s.consonants
                    if (c["place"] or "") == place and (c["manner"] or "") == manner]
            any_here = any_here or bool(here)
            parts = "".join(f'<span class="sp">{escape(s.spelling(c))}</span>'
                            + _ipa(f'/{c["phonemic"]}/') for c in here)
            cells.append(f'<td class="ph">{parts}</td>' if here else "<td></td>")
        if any_here:
            rows.append(f'<tr><th>{escape(label)}</th>{"".join(cells)}</tr>')
    return _table([""] + [escape(label) for _, label in places], rows)


def _formants(ctx: PageContext) -> dict:
    where = ctx.wording.get("formants")
    if not isinstance(where, dict):
        return {}
    out: dict = {}
    for (data,) in ctx.con.execute(
            "SELECT data FROM model_record WHERE format = ? AND section = ? AND key = ? "
            "ORDER BY id", (FORMAT, str(where.get("section")), str(where.get("key")))):
        out.update(json.loads(data))
    return out


def _vowel(ctx: PageContext, s: _Sounds, v, formants: dict) -> str:
    out = (f'<span class="sp">{escape(s.spelling(v))}</span>'
           + _ipa(f'/{v["phonemic"]}/') + " " + _ipa(f'[{v["phonetic"]}]'))
    others = json.loads(v["alternatives"] or "[]")
    if others:
        out += (f'<span class="syl">{ctx.text("also")} '
                + _ipa(", ".join(f"[{a}]" for a in others)) + "</span>")
    measured = formants.get(v["phonetic"])
    if measured:
        where = ctx.wording["formants"]
        text = escape(one_line(where.get("text")))
        for i, value in enumerate(measured.get(str(where.get("list"))) or [], 1):
            text = text.replace("{" + str(i) + "}", escape(str(value)))
        out += f'<span class="syl">{text}</span>'
    return out


def _vowels(ctx: PageContext, s: _Sounds) -> str:
    formants = _formants(ctx)
    columns = [(one_line(c.get("label")), [str(p) for p in c.get("phonemes") or []])
               for c in ctx.wording.get("vowel_columns") or [] if isinstance(c, dict)]
    placed = {p for _, phonemes in columns for p in phonemes}
    rest = [v["phoneme"] for v in s.vowels if v["phoneme"] not in placed]
    if rest:
        columns.append(("", rest))
    rows = []
    for length, label in _axis(ctx, "lengths", _names(s.vowels, "length")):
        cells, any_here = [], False
        for _, phonemes in columns:
            here = [v for v in s.vowels if v["length"] == length and v["phoneme"] in phonemes]
            any_here = any_here or bool(here)
            cells.append('<td class="ph">' + "".join(_vowel(ctx, s, v, formants) for v in here)
                         + "</td>" if here else "<td></td>")
        if any_here:
            rows.append(f'<tr><th>{escape(label)}</th>{"".join(cells)}</tr>')
    return _table([""] + [escape(label) for label, _ in columns], rows)


def _word(ctx: PageContext, word: str, syllables: str | None) -> str:
    marks = ctx.wording.get("syllable_break")
    if syllables and isinstance(marks, dict) and marks.get("stored"):
        syllables = syllables.replace(str(marks["stored"]), str(marks.get("shown") or ""))
    attr = f' data-syl="{escape(syllables)}"' if syllables else ""
    under = (f'<span class="syl">{escape(syllables)}</span>'
             if syllables and syllables != word.lower() else "")
    return f'<span class="w"{attr}>{escape(word)}</span>{under}'


def _examples(ctx: PageContext, context: str, key: str) -> str:
    rows = ctx.con.execute("SELECT * FROM phon_example WHERE context = ? AND key = ? "
                           "ORDER BY length(word), word", (context, key)).fetchall()
    words = {r["word"] for r in rows}
    out, seen = [], set()
    for r in rows:
        low = r["word"].lower()
        if low in seen or (r["word"] != low and low in words):
            continue
        seen.add(low)
        out.append(f'<span class="ex">{_word(ctx, r["word"], r["syllables"])}'
                   f'{_ipa(r["phonemic"])} {_ipa(r["phonetic"])}</span>')
    ctx.counts["examples"] += len(out)
    return "".join(out) or "—"


def _words(ctx: PageContext, s: _Sounds) -> str:
    rows = [f'<tr><th>{escape(ph)}</th><td>{s.phonemic(ph)}</td>'
            f'<td>{_examples(ctx, "phoneme", ph)}</td></tr>' for ph in s.all]
    return _table([ctx.text("column_spelling"), ctx.text("column_phoneme"), ctx.text("column_words")],
                  rows)


def _readings(ctx: PageContext, rows: list) -> str:
    body = []
    for r in rows:
        written = _fill(ctx, "reading_written", segment=r["segment"] or "",
                        following=_either(ctx, json.loads(r["followed_by"] or "[]")))
        body.append(f'<tr><td>{written}</td>'
                    f'<td>{_fill(ctx, "reading_becomes", becomes=r["becomes"] or "")}</td>'
                    f'<td>{escape(r["example"] or "")}</td></tr>')
    return _table([ctx.text("column_written"), ctx.text("column_reading"), ctx.text("column_example")],
                  body)


def _shown(value: object) -> str:
    return one_line(value) if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _environment(ctx: PageContext, env: dict) -> str:
    """The rule's environment in the wording's sentences. A sentence's key is a field's
    name, several joined by `+` (all present), or `name=value` (the field has that value)."""
    left, out = dict(env), []
    sentences = ctx.wording.get("environment")
    for key, sentence in (sentences.items() if isinstance(sentences, dict) else ()):
        name, _, value = str(key).partition("=")
        fields = name.split("+")
        if any(left.get(f) in (None, False, [], "") for f in fields):
            continue
        if value and one_line(left[fields[0]]) != value:
            continue
        lists = [left[f] for f in fields if isinstance(left[f], list)]
        out.append(one_line(sentence).replace("{values}", _either(ctx, lists[0]) if lists else ""))
        for f in fields:
            del left[f]
    out += [f"{k}: {_shown(v)}" for k, v in left.items()]
    return escape(", ".join(out)) or ctx.opt("everywhere")


def _rules(ctx: PageContext, s: _Sounds, rows: list) -> str:
    body = []
    for r in rows:
        becomes = json.loads(r["becomes"] or '""')
        if isinstance(becomes, dict):
            change = ", ".join(f'{s.phonemic(p)} → {_ipa(f"[{v}]")}' for p, v in becomes.items()
                               if p in s.all and not s.all[p]["same_as"])
        else:
            change = (", ".join(s.phonemic(p) for p in json.loads(r["segments"]))
                      + " → " + _ipa(f"[{becomes}]"))
        state = (f'<span class="on">{ctx.text("predicted")}</span>'
                 if default_on(r["default_value"])
                 else f'<span class="off">{ctx.text("not_predicted")}</span>')
        if r["status"]:
            state += f'<span class="syl">{escape(r["status"])}</span>'
        rate = json.loads(r["data"]).get("rate")
        body.append(f'<tr><td>{change}</td>'
                    f'<td>{_environment(ctx, json.loads(r["environment"] or "{}"))}</td>'
                    f'<td>{state}</td>'
                    f'<td class="num">{f"{round(rate * 100)}%" if rate is not None else "—"}</td>'
                    f'<td>{_examples(ctx, "rule", r["id"])}</td></tr>')
    return _table([ctx.text(k) for k in ("column_change", "column_where", "column_model", "column_rate",
                                         "column_rule_words")], body)


def _combine(ctx: PageContext, s: _Sounds) -> str:
    def pairs(key: str) -> set[tuple[str, str]]:
        name = _raw(ctx, key)
        return {(a, b) for a, b in ctx.con.execute(
            "SELECT first, second FROM phon_sequence WHERE position = ?", (name,))} if name else set()

    out = []
    for key, sentence, side in (("begin_list", "begins", 0), ("end_list", "ends", 1)):
        sounds = s.ranked({p[side] for p in pairs(key)})
        if sounds:
            out.append(f'<p>{ctx.text(sentence)} '
                       + ", ".join(f"<b>{escape(x)}</b>" for x in sounds) + ".</p>")
    inside = pairs("pair_list")
    if inside and s.consonants:
        names = [c["phoneme"] for c in s.consonants]
        note = ctx.opt("pairs_note")
        rows = [f"<tr><th>{escape(a)}</th>"
                + "".join('<td class="y">✓</td>' if (a, b) in inside else "<td></td>"
                          for b in names) + "</tr>" for a in names]
        out.append(f'<h3>{ctx.text("pairs_heading")}</h3>'
                   + (f'<p class="lede">{note}</p>' if note else "")
                   + _table([""] + [escape(n) for n in names], rows, "mx"))
    return "".join(out)


def _accent(ctx: PageContext, rows: list) -> str:
    labels = ctx.wording.get("shapes")
    body = []
    for r in rows:
        at = r["long_at"]
        if isinstance(labels, dict) and labels.get(at):
            shape = escape(one_line(labels[at]))
        else:
            shape = ctx.text("shape").replace("{at}", escape(at))
        pitch = json.loads(r["data"]).get("pitch")
        median = pitch.get("median") if isinstance(pitch, dict) else None
        claim = (" · ".join(f"{v:+.1f}" for v in median) if median
                 else f'<span class="off">{ctx.text("nothing_claimed")}</span>')
        body.append(f'<tr><td class="num">{escape(str(r["syllables"]))}</td><td>{shape}</td>'
                    f"<td>{claim}</td></tr>")
    return _table([ctx.text("column_syllables"), ctx.text("column_shape"), ctx.text("column_pitch")],
                  body)


def render(ctx: PageContext) -> str:
    con, s = ctx.con, _Sounds(ctx)
    readings = con.execute("SELECT * FROM phon_resolution ORDER BY ord, id").fetchall()
    rules = con.execute("SELECT * FROM phon_rule ORDER BY ord, id").fetchall()
    contours = con.execute("SELECT * FROM phon_contour ORDER BY syllables, long_at").fetchall()
    combine = _combine(ctx, s)
    ctx.counts.update(segments=len(s.all), readings=len(readings), rules=len(rules),
                      contours=len(contours))
    parts = [
        ("consonants", s.consonants and _consonants(ctx, s)),
        ("vowels", s.vowels and _vowels(ctx, s)),
        ("words", s.all and _words(ctx, s)),
        ("spelling", readings and _readings(ctx, readings)),
        ("rules", rules and _rules(ctx, s, rules)),
        ("phonotactics", combine),
        ("accent", contours and _accent(ctx, contours)),
    ]
    toc, sections = [], []
    for name, body in parts:
        if not body:
            continue
        h_key, i_key, n_key = SECTION_WORDING[name]
        heading, intro, note = ctx.text(h_key), ctx.opt(i_key), ctx.opt(n_key)
        toc.append(f'<a href="#{name}">{heading}</a>')
        sections.append(f'<section id="{name}"><h2>{heading}</h2>\n'
                        + (f"<p>{intro}</p>" if intro else "") + body
                        + (f'<p class="note">{note}</p>' if note else "") + "</section>")
    return ctx.shell(f'<nav class="toc">{"".join(toc)}</nav>\n' + "\n".join(sections), CSS)


PAGE = Page("phonology", render)
