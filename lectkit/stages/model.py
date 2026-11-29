"""The model stage: every source store's paradigm/ tree, read into tables.

Carries out knowledge/spec_workflow.md, "2. Paradigm", and features/model_stage.feature.
Each file is composed across the audience's stores under its format's schema
(lectkit/layers.py, lectkit/formats.py) and read by that format's reader
(lectkit/model_readers.py). The tables hold what the files say: claims only. A row's tier
is the tier of the layer that added the record; a row that holds a whole record as JSON
takes the highest tier of anything inside it.
"""
from __future__ import annotations

from lectkit import formats, layers, renamed, yamlio
from lectkit.model_readers import READERS, File, ModelError, leftovers
from lectkit.pipeline import Context, Stage
from lectkit.tiers import Register, Tier

PARADIGM = "paradigm"

SCHEMA = """
-- Every YAML file under paradigm/, once for each store that holds it. `format` is empty
-- for a file no format claims; nothing else is read from such a file.
CREATE TABLE model_file (
    path    TEXT NOT NULL,
    format  TEXT,
    tier    TEXT NOT NULL,
    PRIMARY KEY (path, tier));
-- What a claimed file holds that has no table of its own: one row for each record of a
-- list, each entry of a mapping, or a single value, as JSON.
CREATE TABLE model_record (
    id       INTEGER PRIMARY KEY,
    file     TEXT NOT NULL,
    format   TEXT NOT NULL,
    section  TEXT NOT NULL,      -- the top-level key
    key      TEXT,               -- the record's identifier or the mapping key
    ord      INTEGER NOT NULL,
    data     TEXT NOT NULL,      -- JSON
    tier     TEXT NOT NULL);
CREATE INDEX model_record_section ON model_record(file, section);

CREATE TABLE lect (
    id    TEXT PRIMARY KEY,
    name  TEXT,
    ord   INTEGER NOT NULL,
    file  TEXT NOT NULL,
    data  TEXT NOT NULL,         -- the register's row as JSON
    tier  TEXT NOT NULL);
CREATE TABLE lect_name (
    lect_id  TEXT NOT NULL REFERENCES lect(id),
    ord      INTEGER NOT NULL,
    form     TEXT NOT NULL,
    data     TEXT NOT NULL,
    tier     TEXT NOT NULL,
    PRIMARY KEY (lect_id, form));

CREATE TABLE lexeme (
    id        TEXT PRIMARY KEY,
    headword  TEXT,
    gloss     TEXT,
    file      TEXT NOT NULL,
    ord       INTEGER NOT NULL,
    lect      TEXT,              -- set when the file is one lect's own register
    tier      TEXT NOT NULL);
CREATE INDEX lexeme_headword ON lexeme(headword);
CREATE TABLE lexeme_pos (
    lexeme_id TEXT NOT NULL REFERENCES lexeme(id), ord INTEGER NOT NULL,
    pos TEXT NOT NULL, tier TEXT NOT NULL, PRIMARY KEY (lexeme_id, ord));
CREATE TABLE lexeme_sense (
    lexeme_id TEXT NOT NULL REFERENCES lexeme(id), ord INTEGER NOT NULL,
    sense TEXT NOT NULL, tier TEXT NOT NULL, PRIMARY KEY (lexeme_id, ord));
CREATE TABLE lexeme_variant (
    lexeme_id TEXT NOT NULL REFERENCES lexeme(id),
    kind      TEXT NOT NULL,     -- the field that lists it
    ord       INTEGER NOT NULL,
    form      TEXT NOT NULL,
    tier      TEXT NOT NULL,
    PRIMARY KEY (lexeme_id, kind, ord));
-- What the register says of the lexeme in each lect. A claim, not attestation.
CREATE TABLE lexeme_lect (
    lexeme_id TEXT NOT NULL REFERENCES lexeme(id), lect TEXT NOT NULL,
    status TEXT, tier TEXT NOT NULL, PRIMARY KEY (lexeme_id, lect));
CREATE TABLE lexeme_work (
    lexeme_id TEXT NOT NULL REFERENCES lexeme(id), work TEXT NOT NULL,
    ref TEXT, tier TEXT NOT NULL, PRIMARY KEY (lexeme_id, work));
CREATE TABLE lexeme_derivation (
    lexeme_id TEXT PRIMARY KEY REFERENCES lexeme(id),
    base_id   TEXT,              -- the lexeme it is a form of
    slot      TEXT,              -- the cell of the base's paradigm
    relation  TEXT,
    status    TEXT,
    why       TEXT,
    data      TEXT NOT NULL,
    tier      TEXT NOT NULL);
CREATE INDEX lexeme_derivation_base ON lexeme_derivation(base_id);
-- Every other field of a lexeme's row: one row for a single value, one for each item
-- of a list. A value that is itself a mapping is JSON.
CREATE TABLE lexeme_property (
    lexeme_id TEXT NOT NULL REFERENCES lexeme(id), name TEXT NOT NULL,
    ord INTEGER NOT NULL, value TEXT, tier TEXT NOT NULL,
    PRIMARY KEY (lexeme_id, name, ord));
CREATE INDEX lexeme_property_name ON lexeme_property(name, value);
CREATE TABLE lexeme_composition (
    file      TEXT NOT NULL,
    section   TEXT NOT NULL,     -- the list the row is in
    lexeme_id TEXT NOT NULL,
    ord       INTEGER NOT NULL,
    root      TEXT,
    modifier  TEXT,
    status    TEXT,
    why       TEXT,
    data      TEXT NOT NULL,
    tier      TEXT NOT NULL,
    PRIMARY KEY (file, section, lexeme_id));

CREATE TABLE inflection_class (
    file        TEXT NOT NULL,
    class       TEXT NOT NULL,
    subtype     TEXT,                -- empty for the class itself
    description TEXT,
    tier        TEXT NOT NULL);
-- One row for each value a class gives a cell. A cell with several shapes has a row for
-- each, in order.
CREATE TABLE rule (
    id       INTEGER PRIMARY KEY,
    file     TEXT NOT NULL,
    class    TEXT NOT NULL,
    subtype  TEXT,
    slot     TEXT NOT NULL,
    ord      INTEGER NOT NULL,
    suffix   TEXT,
    tier     TEXT NOT NULL);
CREATE INDEX rule_lookup ON rule(file, class, subtype, slot);
CREATE TABLE rule_row (
    id        INTEGER PRIMARY KEY,
    file      TEXT NOT NULL,
    section   TEXT NOT NULL,
    headword  TEXT NOT NULL,
    ord       INTEGER NOT NULL,
    data      TEXT NOT NULL,
    tier      TEXT NOT NULL);
CREATE INDEX rule_row_headword ON rule_row(headword);

CREATE TABLE slot (
    slot_table TEXT NOT NULL,    -- the list the slot is in
    name       TEXT NOT NULL,
    ord        INTEGER NOT NULL,
    grp        TEXT,
    file       TEXT NOT NULL,
    data       TEXT NOT NULL,
    tier       TEXT NOT NULL,
    PRIMARY KEY (slot_table, name));
CREATE TABLE slot_part (
    slot_table TEXT NOT NULL,
    slot       TEXT NOT NULL,
    alt        INTEGER NOT NULL, -- 0 the slot's parts, 1 its alternative parts
    ord        INTEGER NOT NULL,
    part       TEXT NOT NULL,
    tier       TEXT NOT NULL,
    PRIMARY KEY (slot_table, slot, alt, ord),
    FOREIGN KEY (slot_table, slot) REFERENCES slot(slot_table, name));
CREATE TABLE suffix (
    file       TEXT NOT NULL,
    surface    TEXT NOT NULL,
    ord        INTEGER NOT NULL,
    canonical  TEXT,
    gloss      TEXT,
    data       TEXT NOT NULL,
    tier       TEXT NOT NULL,
    PRIMARY KEY (file, surface));
-- One row for each shape a family lists, and one for its canonical shape where the family
-- doesn't list it.
CREATE TABLE suffix_family (
    file       TEXT NOT NULL,
    canonical  TEXT NOT NULL,
    ord        INTEGER NOT NULL, -- the family's place in the file
    variant    TEXT NOT NULL,
    vord       INTEGER NOT NULL, -- the shape's place in the family
    tier       TEXT NOT NULL,
    PRIMARY KEY (file, canonical, variant));
CREATE INDEX suffix_family_variant ON suffix_family(variant);
CREATE TABLE continuation (
    id         INTEGER PRIMARY KEY,
    file       TEXT NOT NULL,
    section    TEXT NOT NULL,    -- the list: pairs allowed, or pairs excluded
    ord        INTEGER NOT NULL,
    from_slot  TEXT,
    to_slot    TEXT,
    data       TEXT NOT NULL,
    tier       TEXT NOT NULL);

CREATE TABLE grapheme (
    file      TEXT NOT NULL,
    grapheme  TEXT NOT NULL,
    ord       INTEGER NOT NULL,
    kind      TEXT,
    tier      TEXT NOT NULL,
    PRIMARY KEY (file, grapheme));
CREATE TABLE spelling_register (
    register     TEXT PRIMARY KEY,   -- from the file's name
    file         TEXT NOT NULL,
    author       TEXT,
    year         TEXT,
    language     TEXT,
    reliability  TEXT,
    data         TEXT NOT NULL,      -- the file's source block as JSON
    tier         TEXT NOT NULL);
CREATE TABLE spelling_rule (
    id          INTEGER PRIMARY KEY,
    register    TEXT NOT NULL REFERENCES spelling_register(register),
    section     TEXT NOT NULL,
    ord         INTEGER NOT NULL,
    rule_id     TEXT,
    historical  TEXT NOT NULL,       -- JSON list of spellings
    modern      TEXT NOT NULL,       -- JSON list of readings
    context     TEXT,
    confidence  TEXT,
    data        TEXT NOT NULL,
    tier        TEXT NOT NULL);
CREATE TABLE historical_form (
    id          INTEGER PRIMARY KEY,
    register    TEXT NOT NULL REFERENCES spelling_register(register),
    ord         INTEGER NOT NULL,
    historical  TEXT NOT NULL,       -- JSON list
    modern      TEXT NOT NULL,       -- JSON list
    meaning     TEXT,
    confidence  TEXT,
    source      TEXT,
    data        TEXT NOT NULL,
    tier        TEXT NOT NULL);

CREATE TABLE phon_segment (
    file TEXT NOT NULL, phoneme TEXT NOT NULL, ord INTEGER NOT NULL, type TEXT, place TEXT,
    manner TEXT, length TEXT, phonemic TEXT, phonetic TEXT,
    alternatives TEXT,               -- JSON list
    same_as TEXT, data TEXT NOT NULL, tier TEXT NOT NULL,
    PRIMARY KEY (file, phoneme));
CREATE TABLE phon_resolution (
    file TEXT NOT NULL, id TEXT NOT NULL, ord INTEGER NOT NULL, segment TEXT,
    followed_by TEXT,                -- JSON list
    becomes TEXT, example TEXT, data TEXT NOT NULL, tier TEXT NOT NULL,
    PRIMARY KEY (file, id));
CREATE TABLE phon_rule (
    file TEXT NOT NULL, id TEXT NOT NULL,
    ord INTEGER NOT NULL,            -- the first matching rule wins
    segments TEXT NOT NULL,          -- JSON list
    becomes TEXT,                    -- JSON: text, or a mapping from phoneme to symbol
    default_value TEXT,              -- the rule's `default` field, as written
    status TEXT,
    environment TEXT,                -- JSON
    data TEXT NOT NULL, tier TEXT NOT NULL,
    PRIMARY KEY (file, id));
CREATE TABLE phon_sequence (
    id INTEGER PRIMARY KEY, file TEXT NOT NULL,
    position TEXT NOT NULL,          -- the list's name
    ord INTEGER NOT NULL, first TEXT NOT NULL, second TEXT NOT NULL, tier TEXT NOT NULL);
CREATE TABLE phon_contour (
    file TEXT NOT NULL, syllables TEXT NOT NULL, long_at TEXT NOT NULL, confidence TEXT,
    data TEXT NOT NULL, tier TEXT NOT NULL,
    PRIMARY KEY (file, syllables, long_at));

CREATE TABLE closed_paradigm (
    file TEXT NOT NULL, section TEXT NOT NULL, family TEXT NOT NULL, ord INTEGER NOT NULL,
    stem TEXT, note TEXT, tier TEXT NOT NULL,
    PRIMARY KEY (file, section, family));
CREATE TABLE closed_paradigm_cell (
    file TEXT NOT NULL, section TEXT NOT NULL, family TEXT NOT NULL, cell TEXT NOT NULL,
    ord INTEGER NOT NULL,            -- the cell's place within the family
    filled_by TEXT,                  -- the lexeme that fills the cell
    data TEXT NOT NULL, tier TEXT NOT NULL,
    PRIMARY KEY (file, section, family, cell));

CREATE TABLE construction (
    file         TEXT NOT NULL,
    id           TEXT NOT NULL,
    section      TEXT NOT NULL,      -- the list it is in
    ord          INTEGER NOT NULL,
    kind         TEXT,
    name         TEXT,
    meaning      TEXT,
    gloss_frame  TEXT,
    licence      TEXT,               -- JSON
    claim        TEXT,
    falsifier    TEXT,
    data         TEXT NOT NULL,      -- the whole row as JSON
    tier         TEXT NOT NULL,
    PRIMARY KEY (file, id));
CREATE TABLE construction_role (
    file            TEXT NOT NULL,
    construction_id TEXT NOT NULL,
    name            TEXT NOT NULL,
    ord             INTEGER NOT NULL,
    macro           TEXT,
    core            INTEGER,
    required        INTEGER,
    marking         TEXT,            -- JSON
    claim           TEXT,
    falsifier       TEXT,
    data            TEXT NOT NULL,
    tier            TEXT NOT NULL,
    PRIMARY KEY (file, construction_id, name),
    FOREIGN KEY (file, construction_id) REFERENCES construction(file, id));

CREATE TABLE loanword (
    id              INTEGER PRIMARY KEY,
    file            TEXT NOT NULL,
    kind            TEXT NOT NULL,   -- the list it is in
    ord             INTEGER NOT NULL,
    form            TEXT NOT NULL,
    source_language TEXT,
    gloss           TEXT,
    native_form     TEXT,
    data            TEXT NOT NULL,
    tier            TEXT NOT NULL);
CREATE TABLE loan_adaptation_rule (
    file TEXT NOT NULL, section TEXT NOT NULL, ord INTEGER NOT NULL,
    rule TEXT NOT NULL,              -- JSON
    tier TEXT NOT NULL,
    PRIMARY KEY (file, section, ord));

CREATE TABLE lexical_link (
    id      INTEGER PRIMARY KEY,
    file    TEXT NOT NULL,
    pair    TEXT NOT NULL,           -- from the file's name
    a_lect  TEXT,
    b_lect  TEXT,
    ord     INTEGER NOT NULL,
    a       TEXT,
    b       TEXT,
    status  TEXT,
    data    TEXT NOT NULL,
    tier    TEXT NOT NULL);
"""


def _register(ctx: Context) -> Register:
    """The sources as a register, so layered files compose in the order the build gave."""
    reg, below = Register(path=ctx.sources[-1].path), []
    for s in ctx.sources:
        reg.tiers[s.tier] = Tier(s.tier, s.tier, tuple(below), s.path, "allowed")
        below.append(s.tier)
    return reg


def inputs(sources) -> tuple[dict[str, dict], dict]:
    """Every file the stage reads: ({relative path: {tier: its file}} for the YAML files
    under paradigm/, {tier: its format map}). Whoever keeps what the stage's tables give
    rise to keys it by the content of exactly these files."""
    held: dict[str, dict[str, object]] = {}
    maps = {}
    for s in sources:
        if (s.path / formats.MAP_REL).is_file():
            maps[s.tier] = s.path / formats.MAP_REL
        for f in sorted((s.path / PARADIGM).rglob("*.yaml")):
            held.setdefault(f.relative_to(s.path).as_posix(), {})[s.tier] = f
    return held, maps


def run(ctx: Context) -> None:
    reg = _register(ctx)
    rank = {s.tier: n for n, s in enumerate(ctx.sources)}
    schemas = formats.load_schemas()
    held, maps = inputs(ctx.sources)

    def composed(rel: str, files: dict, schema: formats.Schema) -> layers.Composed:
        try:
            docs = {t: yamlio.load_file(p) for t, p in files.items()}
            for t, held in docs.items():
                renamed.check(held, schema.name, f"{rel} in {t}", ModelError)
            return layers.compose(docs, ctx.audience, reg, schema)
        except (yamlio.YamlError, layers.LayerError) as e:
            raise ModelError(f"{rel}: {e}") from None

    mapped = formats.resolve_map(composed(formats.MAP_REL, maps, formats.MAP_SCHEMA).doc,
                                 schemas) if maps else {}
    for rel in sorted(held):
        fmt = formats.format_for(rel, schemas, mapped)
        ctx.con.executemany("INSERT INTO model_file VALUES (?, ?, ?)",
                            [(rel, fmt.name if fmt else None, t) for t in held[rel]])
        if fmt is None:
            continue
        comp = composed(rel, held[rel], fmt)
        if not isinstance(comp.doc, dict):
            raise ModelError(f"{rel}: expected a mapping at the top of the file")
        f = File(ctx.con, rel, fmt, comp, rank)
        reader = READERS.get(fmt.name)
        leftovers(f, reader(f) if reader else set())


STAGE = Stage("model", SCHEMA, run)
