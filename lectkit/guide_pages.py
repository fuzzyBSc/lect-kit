"""Rendering a store's guides as pages (features/guide_pages.feature).

A consumer (knowledge/spec_build.md, "Rendering guides"). The store's render/guides.yaml
says what there is to render:

    blocks      {block kind: {as: RENDERER, fields: {kit name: the store's field}}}. The
                renderers are lectkit/guide_blocks.py's. A kind not listed stops the render.
    citation    the wording of the citation line: separator, timed, unit, unnamed_work,
                bare ({rules, show, strip}) and locators ([{match, show}])
    wording     the words block renderers show (not_held, wordlist_heading, ...), and
                  slot_labels   {slot: the words for it}
                  paradigm      {slot, form: column headings; recorded, shared, built,
                                ruled_out, empty: a cell's state; recorded_as, also: before
                                an alternant; step ("{rule} {shape} {env}"), step_join;
                                shown ("{shown} of {cells}"); class ({paradigm: "{class}"});
                                form_of ("{slot} of {base}")}
                  cell_marks    {state: {mark, label}}: the mark on a table's cell, and the
                                key printed under the table
                  frame         {role, marking: column headings; cell ("{lect}: {status}",
                                also {units}); statuses: {status: words}}
                  constructed   {summaries: {placing: words}, placings: {placing: words},
                                how, frame_unresolved} (placings: lectkit/guide_words.py)
    paradigm    {show: {groups: [slot group], recorded, ruled_out, differing}}: which rows
                of an entry's paradigm are shown. Without it, every row with a form or reason
    lect_label  how per-lect statuses become one label: order, codes, statuses, rules
                ([{one, rest, label}]), join, wrap
    speakers    {hide: true, default, stand_ins: {name: stand-in}, switch, reveal,
                storage_key}: speakers' names sit behind a reveal (lectkit/guide_extras.py)
    families    a list. Each family is a page: its wording is render/pages/<name>.yaml.
                  name, kind (dictionary | prose | chapters), guides (a path pattern)
                  fields     {kit name: frontmatter field, or a list tried in order}
                  dictionary: anchor_prefix, anchor_leading ({marker: word}), fragments
                              (a folder), index (a file), order ([{match, by, ignore_leading,
                              section, ties: {field, first: [values]}}], in page order; the
                              group with no match takes the rest), pos_split (separators:
                              the part of speech is cut once at each, and the pieces are
                              shown side by side), cognates ({require: link | attestation,
                              statuses}), generated ([{as: paradigm | frame, kind, heading,
                              before, except, unless}]: what a guide with no block of that
                              kind is given, under a bold line of that heading, which is
                              added before the first of the `before` bold lines where the
                              guide has none), glossary and morphology
                              (lectkit/guide_search.py)
                  prose:      folder
                  slides:     folder, slides ({break: the pattern of a line that starts a
                              slide; audio: {kind: a block kind, clip: its field}}). A
                              page per guide with a section for each slide; what comes
                              before the first break is not shown. An audio block plays
                              a clip of the store's media manifest (lectkit/media.py)
                  chapters:   editions ([{code, suffix, folder, lect, contents}]),
                              practice (the questions of each chapter as items a reader
                              answers on the page: lectkit/guide_practice.py) and builders
                              (a sentence builder for each grammar point the store's
                              syllabus marks: lectkit/guide_builders.py)

A dictionary family named in render/revisions.yaml carries revision stamps
(lectkit/revisions.py).

How a citing block names its unit, and what a [[link]] may name, are the guide check's
rules in .lectkit/guides.yaml; this module reuses them, its resolver and its link names.
"""
from __future__ import annotations

import fnmatch
import json
import posixpath
import re
from html import escape, unescape
from pathlib import Path

import markdown
from markdown.extensions.toc import TocExtension, slugify

from lectkit import (guide_blocks, guide_builders, guide_checks, guide_extras, guide_model,
                     guide_practice, guide_search, guides, media, renamed, revisions, words, yamlio)
from lectkit.guide_blocks import CONF_REL, EMPTY, Blocks, lect_label, marks
from lectkit.site import Page, PageContext, RenderError, document, one_line

KEYS = {"blocks", "citation", "wording", "lect_label", "speakers", "families", "paradigm"}
GENERATED = {"paradigm": lambda b: guide_model.paradigm(b.model, b, b.lexemes_of_guide, b.spec_of_guide),
             "frame": lambda b: guide_model.frames(b.model, b, b.lexemes_of_guide)}
KINDS = ("dictionary", "prose", "chapters", "slides")
ASSETS = Path(__file__).resolve().parent / "assets"
SLIDES_SCRIPT = "lk_slides.js"
EXTENSIONS = ["tables", "fenced_code", "def_list", "md_in_html", "sane_lists"]
_FENCE_END = re.compile(r"^```\s*$")
_LINK = re.compile(r"\[\[([^\[\]|]+)(?:\|([^\[\]]*))?\]\]")
_HEADING = re.compile(r"<h([1-6])([^>]*)>(.*?)</h\1>", re.S)
_MD_HEADING = re.compile(r"^#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$", re.M)
_HREF = re.compile(r'href="([^"/:#?]+)\.html(#[^"]*)?"')
_MD_TARGET = re.compile(r"\]\(([^)#/:]+)\.html")
_TAG = re.compile(r"<[^>]+>")
_BOLD_LINE = r"<p><strong>[^<]+</strong></p>"
_LEFT_EMPTY = re.compile(rf"{_BOLD_LINE}\s*(?:{EMPTY}\s*)+(?={_BOLD_LINE}|<hr|\Z)")
_SPAN_ROW = re.compile(r"<tr>\n(<td>[^\n]*</td>)((?:\n<td></td>)+)\n</tr>")

CSS = """
section.entry{border-top:1px solid var(--line);margin-top:2rem;padding-top:.6rem}
.meta{color:var(--mute);margin:.2rem 0}.meta .pos{color:var(--fg)}
.lect-forms,.variants,.usage,.also-written,.also-in{font-size:.92rem;margin:.2rem 0}
.lect-name,.aw-label{color:var(--mute);margin-right:.4rem}
.aw-label{font-size:.8rem;text-transform:uppercase}
.aw-item{margin-right:.8rem}.aw-src{color:var(--mute);font-size:.8rem}
.aw-group{margin-right:.6rem}
.made,.source-note{border-left:3px solid var(--line);margin:.9rem 0;padding:.1rem .8rem}
.made p,.source-note p{margin:.15rem 0}
table.cited{border-left:3px solid var(--line)}
.c-frame{color:var(--mute);font-size:.85rem}
.c-unheld{color:var(--mute);font-size:.85rem;font-style:italic}
.c-mark{color:var(--accent);font-size:.75rem;border:1px solid var(--line);padding:0 .3rem}
.c-heading,.s-label{font-size:.8rem;color:var(--mute);text-transform:uppercase}
td.pending,td.none,td.is-empty{background:var(--head)}
td.is-recorded{background:var(--attbg)}
.paradigm,.frame{margin:.9rem 0;overflow-x:auto}
.p-head,.p-of,.p-steps,.p-why,.p-alt,.c-legend,.c-how{color:var(--mute);font-size:.85rem}
.p-steps,.p-why{display:block}.p-mark{font-size:.8rem;text-transform:uppercase}
.c-m{color:var(--accent)}.c-key{margin-right:1rem}
.c-how summary{cursor:pointer}.c-how p{margin:.2rem 0}
var{font-style:normal;border-bottom:1px dotted var(--mute)}
code{font-family:inherit;font-weight:600}pre code{font-family:monospace;font-weight:400}
nav.chapter{display:flex;justify-content:space-between;gap:1rem;margin:1rem 0;font-size:.9rem}
details.toc ul{columns:14rem;font-size:.9rem;padding-left:1.2rem}
""" + guide_blocks.cited_css()        # the citation block's one rule set, as every page has it


def load_config(store: Path) -> dict | None:
    """The store's guide-page configuration, checked, or None when it has none."""
    p = Path(store) / CONF_REL
    if not p.is_file():
        return None

    def bad(text: str) -> RenderError:
        return RenderError(f"{CONF_REL}: {text}")
    try:
        conf = yamlio.load_file(p)
    except yamlio.YamlError:
        raise bad("not valid YAML") from None
    if not isinstance(conf, dict):
        raise bad("expected a mapping")
    renamed.check(conf, "guide-pages", CONF_REL, RenderError)
    for key in conf:
        if key not in KEYS:
            raise bad(f"names something the renderer doesn't know ({key})")
    for kind, how in (conf.get("blocks") or {}).items():
        if not isinstance(how, dict) or how.get("as") not in guide_blocks.RENDERERS:
            raise bad(f"blocks: {kind} names no block renderer the kit has")
    seen: set[str] = set()
    for fam in conf.get("families") or []:
        if not isinstance(fam, dict) or not isinstance(fam.get("name"), str) or not fam["name"]:
            raise bad("a family needs a name")
        name = fam["name"]
        if name in seen:
            raise bad(f"two families are named {name}")
        seen.add(name)
        if fam.get("kind") not in KINDS:
            raise bad(f"family {name}: its kind is one of {', '.join(KINDS)}")
        if not isinstance(fam.get("guides"), str) or not fam["guides"]:
            raise bad(f"family {name}: it needs a guides pattern")
        for gen in fam.get("generated") or []:
            if not isinstance(gen, dict) or gen.get("as") not in GENERATED:
                raise bad(f"family {name}: generated: each is one of {', '.join(GENERATED)}")
        if fam["kind"] == "slides":
            try:
                re.compile(str((fam.get("slides") or {})["break"]))
            except (KeyError, TypeError, re.error):
                raise bad(f"family {name}: slides needs break, the pattern of a line that "
                          f"starts a slide") from None
        guide_practice.check_config(fam)
        guide_builders.check_config(fam)
    return conf


def _fm(g: guides.Guide, fam: dict, name: str) -> object:
    """A frontmatter value by its kit name, through the family's field names."""
    names = (fam.get("fields") or {}).get(name, name)
    for n in names if isinstance(names, list) else [names]:
        v = g.frontmatter.get(n)
        if v not in (None, "", [], {}):
            return v
    return None


def _first_heading(html: str) -> str:
    m = _HEADING.search(html)
    return one_line(unescape(_TAG.sub("", m.group(3)))) if m else ""


def anchors(fam: dict, stems: list[str]) -> dict[str, str]:
    """Each dictionary entry's anchor: the family's prefix and the file name made safe. A
    name that ends in a marker keeps it where dropping it would take another entry's anchor."""
    full: dict[str, str] = {}
    for stem in stems:
        name = stem
        for marker, word in (fam.get("anchor_leading") or {}).items():
            if name.startswith(str(marker)):
                name = str(word) + name[len(str(marker)):]
                break
        full[stem] = re.sub(r"[^A-Za-z0-9._-]+", "-", name).lower()
    out: dict[str, str] = {}
    taken: dict[str, str] = {}
    for stem in sorted(stems, key=lambda s: (full[s] != full[s].strip("-"), s)):
        short = full[stem].strip("-")
        got = short if short not in taken else full[stem]
        if got in taken:
            raise RenderError(f"{CONF_REL}: family {fam['name']}: {taken[got]} and {stem} "
                              f"would share one anchor")
        taken[got] = stem
        out[stem] = f"{fam.get('anchor_prefix') or ''}{got}"
    return out


def _span_row(m: re.Match) -> str:
    """A table row whose cells after the first are empty, as one cell spanning the table."""
    n = 1 + m.group(2).count("<td></td>")
    return f'<tr>\n<td colspan="{n}">{m.group(1)[4:-5]}</td>\n</tr>'


class Guides:
    """Every guide of the store, the families they fall in, and where each is written."""

    def __init__(self, ctx: PageContext, conf: dict):
        self.conf = conf
        self.con = ctx.con
        try:
            self.check = guide_checks.load_config(ctx.store) or {}
        except guide_checks.CheckError as e:
            raise RenderError(str(e)) from None
        self.blocks = Blocks(ctx.con, conf, self.check)
        self.blocks.tagging = words.load_config(ctx.store)
        self.read = {rel: guides.read(f, rel) for _, f, rel in guides.find([("", ctx.store)])}
        self.families = {f["name"]: f for f in conf.get("families") or []}
        self.where: dict[str, tuple[str, str]] = {}     # guide -> (file in the site, anchor)
        self.stems: dict[tuple[str, str], str] = {}     # (family, file stem) -> guide
        self.anchors: dict[tuple[str, str], str] = {}   # (family, file stem) -> anchor
        self.titles: dict[str, str] = {}                # guide -> its title, as its file writes it
        self.names = guide_checks.LinkNames(self.check.get("links") or {}, ctx.con)
        self.order = [str(x) for x in (conf.get("lect_label") or {}).get("order") or []]
        self.lexemes = guide_extras.Lexemes(ctx.con)
        self.spellings = guide_extras.Spellings(ctx.con, ctx.store, self.blocks.lects)
        self.speakers = guide_extras.Names(ctx.con, conf.get("speakers"))
        self.cognates: dict[str, guide_extras.Cognates] = {}
        for name, fam in self.families.items():
            self.anchors.update({(name, k): v for k, v in anchors(
                fam, [Path(rel).stem for rel in self.members(fam)]).items()})
            if isinstance(fam.get("cognates"), dict):
                self.cognates[name] = guide_extras.Cognates(ctx.con, fam["cognates"], self.order)
            for rel in self.members(fam):
                self.stems[(name, Path(rel).stem)] = rel
                place = self._place(ctx, fam, rel)
                if place:
                    self.where[rel] = place
                    g = self.read[rel]
                    head = _MD_HEADING.search(g.body or "")
                    self.titles[rel] = one_line((head.group(1) if head else "") or _fm(g, fam, "title"))
        for rel in sorted(self.where):
            self.names.add(rel, self.read[rel].frontmatter)

    def members(self, fam: dict) -> list[str]:
        return [rel for rel in self.read if fnmatch.fnmatchcase(rel, fam["guides"])]

    def edition(self, fam: dict, rel: str) -> tuple[dict | None, bool]:
        """(the edition a chapter guide is of, whether it is the edition's contents guide)."""
        stem = Path(rel).stem
        for ed in fam.get("editions") or []:
            if stem == ed.get("contents"):
                return ed, True
        for ed in fam.get("editions") or []:
            if ed.get("suffix") and stem.endswith(str(ed["suffix"])):
                return ed, False
        return None, False

    def _place(self, ctx: PageContext, fam: dict, rel: str) -> tuple[str, str] | None:
        stem = Path(rel).stem
        if fam["kind"] == "dictionary":
            main = ctx.files.get(fam["name"])
            return (main, self.anchors[(fam["name"], stem)]) if main else None
        if fam["kind"] in ("prose", "slides"):
            return f"{fam.get('folder') or fam['name']}/{stem}.html", ""
        ed, contents = self.edition(fam, rel)
        if ed is None:
            return None
        return (f"{stem}.html" if contents else f"{ed.get('folder') or ed.get('code')}/{stem}.html"), ""

    def title_of(self, target: str) -> str | None:
        """What a [[link]] that gives no label of its own shows: the title of the guide it
        names, as its heading writes it. None where it names no guide of the site, where the
        guide has no title, and where the link is written with a description or a mark of its
        own (`[[name (which one)]]`): that is the writer's wording, and it is shown."""
        if "(" in target or "`" in target:
            return None
        rel = self.names.guide(target)
        return self.titles.get(rel) or None if rel else None

    def href(self, here: str, rel: str) -> str:
        """The link from the page at `here` to the guide at `rel`."""
        file, frag = self.where[rel]
        path = "" if file == here and frag else posixpath.relpath(file, posixpath.dirname(here) or ".")
        return path + (f"#{frag}" if frag else "")

    def html(self, fam: dict, rel: str, here: str, ids: str = "", own: dict | None = None) -> str:
        """A guide's body as HTML, for the page at `here`. `ids` goes before each heading's
        id, so the headings of guides assembled on one page can't share one. `own` gives the
        family's own block kinds, each a function from a block's entries to HTML."""
        g, b = self.read[rel], self.blocks
        if g.problems:
            line, text = g.problems[0]
            raise RenderError(f"{rel}:{line}: {text}")

        def resolve(target: str) -> str | None:
            rel = self.names.guide(target)
            return self.href(here, rel) if rel else None
        b.href = resolve
        b.label = self.title_of
        b.counts["guides read"] += 1
        mapped = self.conf.get("blocks") or {}
        lines, made = g.body.split("\n"), {}
        for n, block in reversed(list(enumerate(g.blocks))):
            how = mapped.get(block.kind)
            if how is None and block.kind not in (own or {}):
                raise RenderError(f"{rel}:{block.line}: a {block.kind} block, which {CONF_REL} "
                                  f"doesn't map to a block renderer")
            start = block.line - g.body_line
            end = next(i for i in range(start + 1, len(lines)) if _FENCE_END.match(lines[i]))
            items = [i for i in block.items if isinstance(i, dict)]
            made[str(n)] = own[block.kind](items) if how is None else \
                guide_blocks.RENDERERS[how["as"]](b, block.kind, items, how.get("fields") or {})
            lines[start:end + 1] = ["", f'<div data-lectkit-block="{n}"></div>', ""]
        # Lines that follow another lect's recorded line are said to once, before the first.
        built = [(n, [i for i in block.items if isinstance(i, dict)], mapped[block.kind].get("fields") or {})
                 for n, block in enumerate(g.blocks) if (mapped.get(block.kind) or {}).get("as") == "constructed"]
        if built:
            made[str(built[0][0])] = guide_blocks.borrowed_note(
                b, [(items, fields) for _, items, fields in built]) + made[str(built[0][0])]
        self._generated(fam, rel, lines, made)
        found: list[tuple[str, str | None]] = []

        def hold(m: re.Match) -> str:
            found.append((m.group(1), m.group(2)))
            return f"LKLINK{len(found) - 1}X"
        text = _LINK.sub(hold, "\n".join(lines))
        out: list[str] = []
        for line in text.split("\n"):            # a table needs a blank line before it
            if line.startswith("|") and out and out[-1].strip() and not out[-1].startswith("|"):
                out.append("")
            out.append(line)
        toc = TocExtension(slugify=lambda value, sep: ids + slugify(value, sep))
        html = markdown.markdown("\n".join(out), extensions=EXTENSIONS + [toc])
        html = _SPAN_ROW.sub(_span_row, html.replace("-&gt;", "&rarr;"))
        html = re.sub(r'<div data-lectkit-block="(\w+)"></div>', lambda m: made[m.group(1)], html)
        html, dropped = _LEFT_EMPTY.subn("", html)
        b.counts["headings with nothing under them, not shown"] += dropped
        html = html.replace(EMPTY, "")
        html = re.sub(r"LKLINK(\d+)X", lambda m: b.link(
            found[int(m.group(1))][0],
            marks(found[int(m.group(1))][1] or b.label(found[int(m.group(1))][0])
                  or found[int(m.group(1))][0])), html)

        def move(m: re.Match) -> str:
            to = self.stems.get((fam["name"], m.group(1)))
            return f'href="{escape(self.href(here, to))}{m.group(2) or ""}"' \
                if to in self.where else m.group(0)
        return self.speakers.wrap(_HREF.sub(move, html))

    def _generated(self, fam: dict, rel: str, lines: list[str], made: dict[str, str]) -> None:
        """What the family gives a guide that has no block for it: put under the bold line
        of the configured heading, or under a new one before the first bold line listed."""
        g, b = self.read[rel], self.blocks
        for n, gen in enumerate(fam.get("generated") or []):
            if g.of_kind(str(gen.get("kind"))) or guide_checks.exempt(gen, rel, g.frontmatter):
                continue
            html = GENERATED[gen["as"]](b)
            if not html:
                continue
            b.counts[f"guides given a {gen['as']} with no block for it"] += 1
            made[f"g{n}"] = html
            holder = [f'<div data-lectkit-block="g{n}"></div>', ""]
            heading = f"**{one_line(gen.get('heading'))}**"
            at = next((i for i, ln in enumerate(lines) if ln.strip() == heading), None)
            if at is not None:
                lines[at + 1:at + 1] = [""] + holder
                continue
            stripped = [ln.strip() for ln in lines]
            at = next((stripped.index(x) for x in (f"**{one_line(x)}**" for x in gen.get("before") or [])
                       if x in stripped), len(lines))
            lines[at:at] = [""] + ([heading, ""] if gen.get("heading") else []) + holder

    def page(self, ctx: PageContext, title: str, inner: str) -> str:
        """A page of one guide, with the switch for speakers' names where there is one."""
        return document(ctx.lang, escape(title), inner + "\n" + self.speakers.switch(), CSS)

    # ── the lines under a dictionary entry's heading ──
    def label(self, g: guides.Guide, fam: dict) -> str:
        return lect_label(self.conf.get("lect_label") or {}, _fm(g, fam, "lects"))

    def variants(self, g: guides.Guide, fam: dict) -> tuple[list[str], list[tuple[str, str, str]]]:
        """(plain variant forms, (lect label, form, note) of variants marked with a lect)."""
        plain, marked = [], []
        fields = fam.get("fields") or {}
        v = _fm(g, fam, "variants")
        for item in v if isinstance(v, list) else []:
            e = guide_blocks.Entry(item if isinstance(item, dict) else {"form": item}, {
                "form": fields.get("variant_form", "form"), "lect": fields.get("variant_lect", "lect"),
                "note": fields.get("variant_note", "note")})
            form = one_line(e.get("form"))
            if form and e.get("lect"):
                marked.append((one_line(e.get("lect")), form, one_line(e.get("note"))))
            elif form:
                plain.append(form)
        return plain, marked

    def meta(self, ctx: PageContext, g: guides.Guide, fam: dict, rel: str, lexemes: list[str]) -> str:
        b, parts = self.blocks, []
        pos = _fm(g, fam, "pos")
        if pos:
            pieces = [one_line(pos)]
            for sep in fam.get("pos_split") or []:      # the first piece, cut once at each
                head, cut, tail = pieces[0].partition(str(sep))
                pieces[:1] = [head.strip(), tail.strip()] if cut and tail.strip() else [head]
            to = _fm(g, fam, "pos_link")
            # a piece that links a guide itself is not also the link to the part of speech
            inner = b.link(str(to), marks(pieces[0])) if to and "[[" not in pieces[0] \
                else b.inline(pieces[0])
            parts.append(f'<strong class="pos">{inner}</strong>')
            parts += [f'<span class="pos-more">{b.inline(p)}</span>' for p in pieces[1:]]
        if _fm(g, fam, "gloss") is not None:
            parts.append(f'<em class="gloss">“{escape(one_line(_fm(g, fam, "gloss")))}”</em>')
        label = self.label(g, fam)
        if label:
            parts.append(f'<span class="lects">{escape(label)}</span>')
        out = [f'<div class="meta">{" · ".join(parts)}</div>'] if parts else []
        plain, marked = self.variants(g, fam)
        headword = one_line(_fm(g, fam, "headword"))
        shown = [v for v in plain if v != headword]     # the heading already shows the headword
        for lect, form, note in marked:
            name = b.lect_names.get(b.lects.get(lect.lower())) or lect
            out.append(f'<div class="lect-forms"><span class="lect-name">{escape(name)}</span>'
                       f"<code>{escape(form)}</code>"
                       + (f' <span class="note">{b.inline(note)}</span>' if note else "") + "</div>")
        if shown:
            out.append(f'<p class="variants"><span class="lect-name">{ctx.text("variants_label")}'
                       f'</span>{", ".join(f"<code>{escape(v)}</code>" for v in shown)}</p>')
        forms = [one_line(_fm(g, fam, "headword"))] + plain + [form for _, form, _ in marked]
        spelled = self.spellings.of(Path(rel).name, [f for f in forms if f])
        if spelled:
            b.counts["earlier spellings shown"] += len(spelled)
            out.append(guide_extras.also_written(
                spelled, self.order, b.lect_names, ctx.text("also_written"), ctx.opt("lect_unrecorded")))
        if fam["name"] in self.cognates:
            also = self.cognates[fam["name"]].html(lexemes, ctx.opt("also_in"), b.counts)
            out += [also] if also else []
        if _fm(g, fam, "usage"):
            out.append(f'<p class="usage">{b.inline(_fm(g, fam, "usage"))}</p>')
        return "\n".join(out)


def _groups(fam: dict) -> list[dict]:
    return [g for g in fam.get("order") or [] if isinstance(g, dict)] or [{}]


def _ordered(site: Guides, fam: dict, titles: dict[str, str]) -> list[tuple[str, dict]]:
    """A dictionary family's guides in page order, each with the order group it fell in."""
    groups = _groups(fam)
    rest = next((g for g in groups if not g.get("match")), None)
    placed: list[tuple[int, str, int, str, dict]] = []
    for rel in site.members(fam):
        stem = Path(rel).stem
        grp = next((g for g in groups if g.get("match")
                    and fnmatch.fnmatchcase(stem, str(g["match"]))), rest)
        if grp is None:
            continue
        key = stem if grp.get("by") != "title" else \
            titles[rel].removeprefix(str(grp.get("ignore_leading") or "\0"))
        ties = grp.get("ties") or {}
        value = one_line(site.read[rel].frontmatter.get(str(ties.get("field")))).casefold()
        late = value not in [str(v).casefold() for v in ties.get("first") or []]
        placed.append((groups.index(grp), key.casefold(), late, rel, grp))
    return [(rel, grp) for *_, rel, grp in sorted(placed, key=lambda p: p[:4])]


def _dictionary(site: Guides, fam: dict, ctx: PageContext) -> str:
    here = ctx.files[fam["name"]]
    bodies, lexemes = {}, {}
    for rel in site.members(fam):
        g = site.read[rel]
        lexemes[rel] = site.lexemes.of(_fm(g, fam, "lexeme"), _fm(g, fam, "headword"), ctx.counts)
        site.blocks.lexemes_of_guide = lexemes[rel]
        site.blocks.spec_of_guide = _fm(g, fam, "paradigm_examples")
        bodies[rel] = site.html(fam, rel, here, site.where[rel][1] + "-")
    site.blocks.lexemes_of_guide, site.blocks.spec_of_guide = [], None
    titles = {rel: one_line(_fm(site.read[rel], fam, "title") or _first_heading(bodies[rel])
                            or Path(rel).stem) for rel in bodies}
    fragments, index_rel = fam.get("fragments"), fam.get("index")
    sections, index, nav = [], [], []
    bound: dict[str, list[tuple[str, str]]] = {}
    hist = revisions.history(ctx.store)
    stamped = hist is not None and fam["name"] in hist.families
    for rel, grp in _ordered(site, fam, titles):
        g, aid = site.read[rel], site.where[rel][1]
        meta = site.speakers.wrap(site.meta(ctx, g, fam, rel, lexemes[rel]))
        body = bodies[rel]
        m = _HEADING.search(body)
        if meta:
            body = body[:m.end()] + "\n" + meta + body[m.end():] if m else meta + "\n" + body
        rec = hist.public(rel) if stamped else None
        if rec is not None:
            body, marked = revisions.mark_sections(body, rec, hist.conf["wording"])
            body += "\n" + revisions.stamp(rec, hist.conf["wording"])
            ctx.counts["entries with a revision stamp"] += 1
            ctx.counts["section headings with a date"] += marked
        section = f'<section class="entry" id="{escape(aid)}">\n{body}\n</section>'
        sections.append(section)
        if fragments:
            ctx.add_file(f"{str(fragments).strip('/')}/{aid}.html", section + "\n")
        row = {"id": aid, "title": titles[rel], "section": grp.get("section") or ""}
        plain, marked = site.variants(g, fam)
        for key, value in (("pos", _fm(g, fam, "pos")), ("gloss", _fm(g, fam, "gloss")),
                           ("lects", site.label(g, fam)),
                           ("variants", plain + [form for _, form, _ in marked])):
            if value not in (None, "", []):
                row[key] = value if isinstance(value, list) else one_line(value)
        index.append(row)
        for form in [one_line(_fm(g, fam, "headword"))] + plain + [form for _, form, _ in marked]:
            bound.setdefault(form, []).append((aid, one_line(_fm(g, fam, "gloss"))))
        nav.append(f'<li><a href="#{escape(aid)}">{escape(titles[rel])}</a></li>')
    ctx.counts["guides in no order group"] += len(bodies) - len(sections)
    fired = sum(1 for x in site.spellings.exclusions if x["fired"])
    ctx.counts["spelling exclusions that fired"] += fired
    ctx.counts["spelling exclusions that matched nothing"] += len(site.spellings.exclusions) - fired
    if fragments:
        ctx.own_folder(str(fragments))
    if index_rel:
        ctx.add_file(str(index_rel), json.dumps(index, ensure_ascii=False) + "\n")
    if stamped:
        ctx.counts.update(hist.counts)
        if hist.families[fam["name"]].get("file") and hist.records:
            ctx.add_file(str(hist.families[fam["name"]]["file"]), json.dumps(revisions.public_file(
                hist, {rel: site.where[rel][1] for rel in bodies}), ensure_ascii=False) + "\n")
    stems = {Path(rel).stem: rel for rel in bodies}
    if isinstance(fam.get("glossary"), dict) and fam["glossary"].get("file"):
        ctx.add_file(str(fam["glossary"]["file"]), guide_search.glossary(
            fam["glossary"], {s: site.read[rel].prose for s, rel in stems.items()},
            {s: site.where[rel][1] for s, rel in stems.items()}))
    if isinstance(fam.get("morphology"), dict) and fam["morphology"].get("file"):
        ctx.add_file(str(fam["morphology"]["file"]),
                     guide_search.morphology(ctx.con, fam["morphology"], bound))
    toc = f'<details class="toc"><summary>{ctx.text("contents")}</summary>\n' \
          f'<ul>{"".join(nav)}</ul></details>'
    return ctx.shell(toc + "\n" + "\n".join(sections) + "\n" + site.speakers.switch(), CSS)


def _prose(site: Guides, fam: dict, ctx: PageContext) -> str:
    here = ctx.files[fam["name"]]
    items = []
    for rel in sorted(site.members(fam)):
        file = site.where[rel][0]
        body = site.html(fam, rel, file)
        title = _first_heading(body) or Path(rel).stem
        back = posixpath.relpath(here, posixpath.dirname(file))
        ctx.add_file(file, site.page(
            ctx, title,
            f'<nav class="links"><a href="{escape(back)}">{ctx.text("title")}</a></nav>\n' + body))
        items.append((title, f'<li><a href="{escape(file)}">{escape(title)}</a></li>'))
    return ctx.shell("<ul>\n" + "\n".join(h for _, h in sorted(items, key=lambda i: i[0].casefold()))
                     + "\n</ul>", CSS)


def _chapters(site: Guides, fam: dict, ctx: PageContext) -> str:
    labels = ctx.wording.get("edition_labels")
    labels = labels if isinstance(labels, dict) else {}
    listed = []
    members = sorted(site.members(fam))
    practice = guide_practice.Practice(site, fam, ctx) if fam.get("practice") else None
    builders = guide_builders.Builders(site, fam, ctx) if fam.get("builders") else None
    for ed in fam.get("editions") or []:
        mine = [rel for rel in members if site.edition(fam, rel) == (ed, False)]
        contents = site.stems.get((fam["name"], str(ed.get("contents"))))
        order = []
        if contents:
            file = site.where[contents][0]
            order = [site.stems.get((fam["name"], s))
                     for s in _MD_TARGET.findall(site.read[contents].body)]
            order = [rel for rel in order if rel in mine]
            body = site.html(fam, contents, file)
            title = _first_heading(body) or Path(contents).stem
            if practice is not None:
                body = practice.placement(ed, order, file, body)
            ctx.add_file(file, site.page(ctx, title, body))
            label = escape(one_line(labels.get(ed.get("code"), ed.get("code"))))
            listed.append(f'<li><a href="{escape(file)}">{label}</a></li>')
        for rel in mine:
            file = site.where[rel][0]
            site.blocks.lect_of_guide = str(ed["lect"]) if ed.get("lect") else None
            body = site.html(fam, rel, file)
            site.blocks.lect_of_guide = None
            at = order.index(rel) if rel in order else None
            if practice is not None:
                body = practice.embed(rel, file, body, order[:at] if at else [])
            if builders is not None:
                body = builders.embed(rel, file, body, ed)
            nav = []
            for cls, to, key in (
                    ("prev", order[at - 1] if at else None, "previous"),
                    ("up", contents, "contents"),
                    ("next", order[at + 1] if at is not None and at + 1 < len(order) else None,
                     "next")):
                nav.append(f'<a class="{cls}" href="{escape(site.href(file, to))}">{ctx.text(key)}</a>'
                           if to else "<span></span>")
            bar = f'<nav class="chapter">{"".join(nav)}</nav>'
            ctx.add_file(file, site.page(
                ctx, _first_heading(body) or Path(rel).stem,
                f'{bar}\n<article data-lect="{escape(str(ed.get("lect") or ""))}">\n{body}\n'
                f'</article>\n{bar}'))
    ctx.counts["guides in no edition"] += sum(1 for rel in members if rel not in site.where)
    return ctx.shell("<ul>\n" + "\n".join(listed) + "\n</ul>", CSS)


SLIDES_CSS = """
section.slide{border-top:1px solid var(--line);margin:0;padding:2rem 0;min-height:60vh}
section.slide[hidden]{display:none}
.slide-count{color:var(--mute);font-size:.8rem;text-align:right}
figure.clip{margin:.8rem 0}figure.clip figcaption{color:var(--mute);font-size:.85rem}
html.lectkit-slides section.slide{border:0;min-height:80vh;font-size:1.25rem}
@media print{section.slide,section.slide[hidden]{display:block;break-after:page;border:0;min-height:0}
nav.links,.slide-count{display:none}}
"""


def _slides(site: Guides, fam: dict, ctx: PageContext) -> str:
    """A deck page per guide: a section for each slide (features/slides.feature)."""
    here = ctx.files[fam["name"]]
    conf = fam["slides"]
    brk = re.compile(str(conf["break"]), re.M)
    audio = conf.get("audio") if isinstance(conf.get("audio"), dict) else {}
    lib = media.Library.open(ctx.store, ctx.con)
    used = False
    items = []
    for rel in sorted(site.members(fam)):
        file = site.where[rel][0]
        up = posixpath.relpath(".", posixpath.dirname(file))

        def clips(entries: list[dict]) -> str:
            nonlocal used
            out = []
            for e in entries:
                clip = lib.clips.get(str(e.get(str(audio.get("clip") or "clip"))))
                if clip is None or lib.url(clip.id) is None:
                    ctx.counts["audio blocks whose clip isn't published, not shown"] += 1
                    continue
                used = True
                who = lib.voice_name(clip)
                out.append(f'<figure class="clip">{media.player(f"{up}/{clip.out}")}<figcaption>'
                           f'<span class="w">{escape(clip.text)}</span>'
                           + (f" · {site.speakers.wrap(escape(who))}" if who else "")
                           + "</figcaption></figure>")
            return "\n".join(out) or EMPTY
        body = site.html(fam, rel, file, own={str(audio["kind"]): clips} if audio.get("kind") else None)
        parts = [p for p in brk.split(body)[1:] if p.strip()]
        if not parts:
            ctx.counts["slide guides with no slide, not written"] += 1
            continue
        title = _first_heading(parts[0]) or Path(rel).stem
        back = posixpath.relpath(here, posixpath.dirname(file))
        sections = "\n".join(
            f'<section class="slide" id="slide-{n}">\n{p.strip()}\n'
            f'<p class="slide-count">{n} / {len(parts)}</p>\n</section>'
            for n, p in enumerate(parts, 1))
        if f"assets/{SLIDES_SCRIPT}" not in ctx.more:
            ctx.add_file(f"assets/{SLIDES_SCRIPT}", (ASSETS / SLIDES_SCRIPT).read_text(encoding="utf-8"))
        ctx.add_file(file, document(
            ctx.lang, escape(title),
            f'<nav class="links"><a href="{escape(back)}">{ctx.text("title")}</a></nav>\n'
            f'<div class="slides">\n{sections}\n</div>\n{site.speakers.switch()}\n'
            f'<script src="{up}/assets/{SLIDES_SCRIPT}" defer></script>', CSS + SLIDES_CSS))
        ctx.counts["slides"] += len(parts)
        items.append((title, f'<li><a href="{escape(file)}">{escape(title)}</a></li>'))
    if used:
        lib.publish(ctx)
    return ctx.shell("<ul>\n" + "\n".join(h for _, h in sorted(items, key=lambda i: i[0].casefold()))
                     + "\n</ul>", CSS)


_KINDS = {"dictionary": _dictionary, "prose": _prose, "chapters": _chapters, "slides": _slides}


def pages(store: Path) -> list[Page]:
    """A page per family of the store's render/guides.yaml."""
    conf = load_config(store)
    held: dict = {}

    def page(fam: dict) -> Page:
        def render(ctx: PageContext) -> str:
            if held.get("con") is not ctx.con:      # one reading of the guides per render
                held.update(con=ctx.con, site=Guides(ctx, conf))
            site: Guides = held["site"]
            site.blocks.counts = ctx.counts
            text = _KINDS[fam["kind"]](site, fam, ctx)
            ctx.counts += {}                        # drop the counts that stayed at nothing
            return text
        return Page(fam["name"], render)
    return [page(f) for f in (conf or {}).get("families") or []]
