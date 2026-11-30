---
type: Spec
title: Build spec
description: Build detail for the database build, its stages, the tables each stage owns, and the rule that a script either builds the database or reads it.
tags: [corpus, paradigm, rendering, process]
status: draft
generated: {by: agent:claude-fable-5, at: 2026-11-11T00:00:00+10:00}
---

# Build spec

Agent-facing build detail for the pipeline that `knowledge/spec_workflow.md` describes.
Carries out `PRINCIPLES.md` §2 and §4. The human explanation is `docs/workflow.md`. If the
two disagree, stop and raise it.

## Two kinds of script

- A **builder stage** writes the database. It reads source files of the audience's stores
  and tables written by earlier stages. It writes no source file and no page.
- A **consumer** reads the database and never writes it. Checks, renderers and tools that
  stage text into source files are consumers.

No script is both. The kit gives each kind one way to reach the database
(`lectkit/db.py`): `Staging` for the build, `connect_ro` for a consumer. `connect_ro`
opens the file read-only, so a write fails in SQLite. A test fails if any other kit code
calls `sqlite3.connect`. There are two exceptions, and neither is this database. The
audience database of `knowledge/spec_classification.md` is a different file with its own
builder. `lectkit/deck_package.py` writes a flashcard package, an export file whose format
is a SQLite file inside a zip; it opens only a scratch file it has just made ("Flashcards").

**A scratch build** runs stages into a database no store holds (`db.scratch`, reached only
through `pipeline.scratch`): it is held in memory, read while the block that made it lasts,
and never published. The stages run under the same rules as a build, and no store is
written: not its database, its staging file or its lock. A scratch build can be asked for
some lexemes only (`Context.lexemes`, given by the caller or set by a stage from the tables
written before it): the cells stage and both engines then build those lexemes' cells and no
others, each exactly as a full build has it, and a full build is unchanged
(`features/build.feature` @AC-build-17, `features/cells_stage.feature` @AC-cells_stage-48).
The classification screen uses one to build a released lexeme's forms from the tree it is
screening (`knowledge/spec_classification.md`, "Cross-tier scan"), because a store's own
database was built from the lower stores as they stood and is always out of date there.

## Where the database is

`data/lect.db` in the audience's own store. `data/` is never committed
(`knowledge/spec_storage.md`): the store ignores it. The database holds the material of
every tier the audience reads, so it is as restricted as the audience.

## One build, in order

`python scripts/build.py --store STORE` builds a store that reads no other.
`--register REG --audience T` builds an audience that reads several stores, lowest first.
A store the audience reads that isn't on the machine stops the build. The build never
looks for a store the audience doesn't read, so the open tier builds the same whether or
not restricted stores are present.

The build takes `data/build.lock`, writes `data/lect.db.building`, runs every stage, runs
the seal, and only then copies the result over `data/lect.db`. A failed build leaves the
last good database as it was and removes the staging file. A second build started while
one runs stops with an error naming the lock.

There is one pass. No stage writes a file for a later stage to read: what one stage
hands the next is a table.

## Stages and their tables

A stage is a name, the `CREATE` statements for the tables and indexes it owns, and a
function. The runner creates the stage's tables, then runs the function with a SQLite
authorizer that refuses a write to any table the stage doesn't own, and refuses creating
or dropping anything. So a table has exactly one writer.

| Stage | Owns | Reads |
|---|---|---|
| `corpus` | `speaker`, `document`, `utterance`, `token` (built; `features/corpus_stage.feature`). A token carries the notation's `word_marks` written straight after it (`token.mark`). Works, citations and analysis records are still to build | `corpus/`, `.lectkit/corpus.yaml`, `paradigm/orthography.yaml` |
| `model` | `model_file`, `model_record`, lects, lexemes and their senses, variants, lect claims, derivations and properties, inflection classes, `rule`, `rule_row`, `slot`, `slot_part`, `suffix`, `suffix_family`, `continuation`, graphemes, spelling registers, `phon_*`, closed paradigms, constructions, loanwords, lexical links (built; `features/model_stage.feature`). A claimed file's sections no reader takes are kept as JSON in `model_record` | `paradigm/`, composed by format |
| `cells` | `form`, `form_step`, `form_alternant`, `scope_candidate`, `scope_candidate_step`, `lexeme_paradigm`, `cells_summary` (built; `features/cells_stage.feature`) | model tables only |
| `join` | `token_resolution`, `token_claim`, `cell_attestation`, `cell_utterance` (built; `features/join_stage.feature`) | corpus, model and cell tables; `.lectkit/join.yaml`, `.lectkit/cell_verdicts.yaml` |
| `derived` | `lexeme_attestation`, `lexeme_meaning`, `lexeme_source`, `shape`, `syllabification`, `phon_example`, `construction_verdict`, `construction_coverage`, `construction_frame_cell`, `unaccounted_form`, `lexeme_summary` (built; `features/derived_stage.feature`) | every table above; `.lectkit/derived.yaml`, `.lectkit/frame_searches.yaml` |

Guides are not read by any stage and no table holds guide content. A consumer that needs
a guide reads the file.

Each stage's own tables are specified in its feature file.

## The cells stage

The stage reads no paradigm file. It takes two formats from the model tables and hands
each to an engine that holds no language:

- `lect-inflection`, one lect's own slots, closed tables and templates
  (`lectkit/gen_inflection.py`).
- `generation-rules`, one file for each paradigm (`paradigm/generation-*.yaml`,
  `lectkit/gen_rules.py`). It names the lexemes and lects, how a headword gives a class, a
  stem and a stem-final key, which table each kind of slot part reads, the conditioned
  shape sets, and an ordered list of operations: `slots`, `rows`, `variants`, `blank`,
  `continuations`, `veto`, `alternant`, `alternant_stems`, `listed`. A project whose
  tables are in older shapes describes them here and leaves the tables as they are.

Both build a derivation (`lectkit/generator.py`): parts in order and the step that added
each. The surface, the segmented form and the key are three spellings of it. The key is
`lectkit.matching.form_key` under the lect's orthography. A lect's own inflection file takes
its graphemes from the lect's sound file and its fold from the store's orthography file, the
fold the join keys tokens under, or the default fold where there is none
(`features/cells_stage.feature` @AC-cells_stage-49). A scope can be lifted and a veto
can't: what a lifted scope would build goes to `scope_candidate`, never to `form`.
A cell a lect's own slot builds on one of its words, or stacks on such a cell, names the
lect as its `paradigm`, the name `lexeme_paradigm` files the word under, so a page that
asks for the lect's paradigm finds its forms; a template's cell names the template and a
closed table's names none (@AC-cells_stage-50). `form_step.alt` is 0 for the cell's own form and 1 + n for alternant n.

`lexeme_paradigm` has a row for each lexeme of a generation file, and for each lexeme of a
lect's own register under the lect's id (stem, class where it has one, parts of speech as
kinds). A generation file's `lexemes.fold_variants: {strip: [patterns]}` folds a lexeme
another lexeme lists as a variant into it, where the two headwords are one stem once the
patterns are taken off: it gets no cells and `built = 0`. Two that list each other are left.

Not built, and no store uses them: a phrase verb's own prefix and inflecting-part fields,
the lect-inflection fields `prefix`, `exclusive`, `excludes`, `reuse`, `copy` and
`optional_rewrite`, and withholding a lect by a status on a derivational or discourse row.

Not decided yet: whether the key function gets faster. It takes most of the stage's time
on a large store.

## The join stage

Tokens and cells meet on the matching key. A token is of the lect its utterance is in
(`COALESCE(project_lect, lect)`), and is matched against that lect's cells first; only a
token with no cells in its lect, or no lect, is matched against the cells of every lect of
the shared register. A lexeme of one lect's own register is matched only by that lect's
tokens. A token with a status is skipped.

Order of authority, recorded as `token_resolution.method`:

1. `glosser`: the token carries an identification. It is read as a lexeme id, an id the
   lexeme was merged from, a headword with a gloss, an id in another work (`lexeme_work`),
   a headword alone, or a variant, whichever first names one lexeme.
2. `unique_surface`, or `alternation` where the token was heard several ways and the
   hearings name one lexeme between them.
3. `closed_class`: one claimant is of a part of speech the store lists under
   `closed_classes` in `.lectkit/join.yaml`, and the claimants share a headword or every
   identification of the spelling names it.
4. `segmentation`: the lexeme whose boundaries are nearest the cuts the corpus itself
   writes for the spelling. `default`: no token cuts it, and the reading with fewest
   boundaries stands. A default is a prior, not evidence.

A tie leaves the token unresolved, with a `token_claim` row for each cell that builds it.

`cell_attestation` has one row for each `form` row and never changes `form`. A resolved
token in a document with `attests = 1` attests its lexeme's cell of that key in its lect.
Between several such cells a role record's slot chooses, then the cuts as above; a tie
leaves them `unexamined` with why `ambiguous`. A cell a claimed token spells is
`unexamined` with why `contested`. `unattested` comes only from a person's verdict in
`.lectkit/cell_verdicts.yaml`, which needs a note and never overrides an attested cell.

A store turns further grounds on in `.lectkit/join.yaml` (format `join-settings`; every
key is set out at the top of `lectkit/stages/join.py`). Each reads one habit of its
transcribers or one field of its catalogue, the store names the method each is recorded
under, and with no setting none runs. In order of authority:

- `twins`: an identification is carried between two document rules' units at the same
  source and second (`citation`), to the token of the same key, where both hold the key
  the same number of times. Recorded as `glosser`. A token's own identification stands.
- `restored`: a token with a mark (`token.mark`) is read with an ending restored, where
  that names one lexeme of a listed part of speech. It attests no cell it doesn't spell.
- `case`: in a document that writes a capital after a line's first word, a lower-case
  token is no lexeme with a capitalised headword, and a capitalised one mid-line is one.
  Tried before `closed_class`.
- `loose_break`: a key nothing builds is asked again with the break marker left out of
  both sides. One lexeme resolves it, and its cell is attested.
- `uncertain`: stretches of the written word a pattern finds stand for any of the listed
  spellings; the token resolves where the readings name one lexeme. No cell is attested.
  With `arms` (the mark between several hearings of one word) each hearing of a token heard
  several ways is read the same way, a bare later hearing taking the first one's stem: the
  token resolves where its hearings and their readings name one lexeme between them
  (`alternation` where the hearings alone did, else the setting's method), and a reading
  that names another lexeme leaves it open.
- `homographs`: a spelling that lexemes of one headword build is never settled between
  them by the corpus's cuts or by fewest boundaries. Where the corpus's identifications of
  the spelling name one of them, it is that one, under the setting's method; otherwise the
  token is open and claims both.
- `constructions`: after every other ground, a token open between lexemes resolves to
  the one a fixed expression of the catalogue holds, where each other lexeme of the
  expression is a candidate of another token of the utterance; and, for a row whose role
  lists cells, where another token can only be one of those cells. Order is never read.

`sequences` holds each predicted form of the shared register to the model's
`phon_sequence` lists by position. A pair of sounds that its position's list, the
lexeme's headword and every recorded word lack makes the cell `impossible` where the pair
is of kinds the store rules out (a recorded word never licenses such a pair), and
otherwise leaves it `unexamined` with why `unevidenced`. The reason is the store's wording.
`wordlist_gloss` names the document rules that are word lists, whose unit translation is
the recorder's gloss of the word. The one token of such a unit, where the corpus doesn't identify it, attests no
cell where that gloss shares no word with any sense of its lexeme (a gloss of more than
`most` words names nothing; words are compared lower-cased, less the store's `stop` words
and those shorter than `shortest`, with a listed `ending` taken off a word `longer` than
given, cut to `stem` letters). The cell is then unexamined with why `contested` unless
another token attests it. The token's resolution stands: the guard is on the cell.

A verdict in `.lectkit/cell_verdicts.yaml` (format `cell-verdicts`) puts its store's tier on
the cell row. A setting the stage doesn't read stops the build.

Not built: a word-list gloss that names another word holding the token's own resolution
back (only the cell is guarded).

## The derived stage

What every page and check would otherwise work out again. It reads tables only, and no
guide. Every threshold or list that decides an answer is the store's, in
`.lectkit/derived.yaml` (format `derived-settings`, where each key is described). With no
setting nothing is capped, every ground is credited, no suffix is stripped and no example
is drawn. A section or key the stage doesn't read stops the build.

- **`lexeme_paradigm`** is the cells stage's: for each lexeme of a generation file, the
  stem, the class (or the stem-final key where the paradigm has no classes), the subtype,
  the kinds of word, and `built = 0` for a lexeme that is a form of another.
- **`lexeme_attestation`**: one row for each lexeme and lect the register claims or the
  corpus shows. `claim` is the register's status as written; the store says which statuses
  claim and which withdraw. Attestation comes from attested cells only. A lexeme derived
  from a slot of another takes that cell.
- **`lexeme_meaning`**: the register's gloss and senses (basis `register`), then the glosses
  the corpus gives tokens it identifies as the lexeme (method `glosser` only, basis
  `recorded`), then the translation of a one-word unit of a word-list rule the store lists
  (`meanings.wordlist`, basis `wordlist`). **`lexeme_source`**: the
  attesting documents, tokens, works and speakers, by the methods the store credits.
- **`shape`**: each recorded spelling in each lect, whether a cell or alternant of that lect
  builds it, whether it is a headword or variant, and how many of its tokens resolved.
- **`syllabification`**: every recorded spelling and predicted form. Syllables come from
  the model's file of format `syllabifier` (`lectkit/syllables.py`): `digraphs`, `vowels`,
  and `division` with `onset` (consonants of a cluster that open the next syllable),
  `closing` (a consonant that stays with a named vowel) and `prefixes` (split off whole).
  The kit holds no division rule of its own. `hyphenated` is the one segmentation the
  cells and headwords give a spelling; two that differ give none. The shared register
  decides before one lect's own. Where `boundaries.rules` is set, a spelling they give no
  segmentation is cut by stripping the `suffix` table's surfaces from the right, longest
  first, down to a root of `minimum_root` letters, and takes each suffix's own segmented form
  (`hyphen_source` `rules`). A cut that would part the letters of one grapheme is dropped.
- **`phon_example`**: worked examples from the file of format `phonology`
  (`lectkit/phonetics.py`), on the shortest headwords of the shared register. An
  environment the engine doesn't know stops the build.
- **`construction_verdict`**: each operator that names a dependent `subclass` and `cell`
  is tested on each utterance holding one: `holds`, `refuted`, `ambiguous`, or `unlinked`
  with a reason. The operator row says which words it is tested over (`words: {pos}`) and
  which leave it undecided (`undecided_beside: {pos}`). A cell's final is its slot's last
  part.
- **`construction_coverage`** (`utterance_id`, `verdict`, `construction_id`, `predicate`,
  `reason`, `tier`): where `constructions.coverage` is set, each utterance with role
  analyses is held to the catalogue. Labels become roles through the file of format
  `role-register`. `matched` names the first construction whose licence is in play and that
  has a role for every participant in a marking the role allows (a cell satisfies a named
  slot when it applies the same case parts); `unmatched` (`no_licence`, `no_cover`);
  `unanalysable` (`clauses`, `no_lexeme`, `no_cell`); `out_of_scope`. Not built: links from
  a word to its head (so an adjunct or a word inside a noun phrase counts as a
  participant), a register's cell for a closed-table word, and a licence by sense.
- **`construction_frame_cell`**: construction, licensing lexeme, lect. `unexamined`, or
  `unattested` only from a person's record in `.lectkit/frame_searches.yaml` (`searches:`
  rows with `construction`, `lexeme`, `lect`, `status: unattested`, `author`, `scope`,
  `date`). A bad record stops the build.
- **`unaccounted_form`**: spellings of tokens with no resolution and no claim that are no
  cell, headword, variant or stem, and that stripping the model's suffixes doesn't bring
  back to one. `candidate` marks one a lifted scope would build.
- **`lexeme_summary`**: one row for each lexeme: cells, cells with a form, attested cells,
  lects, and `evidence` (`attested`, `other_lect`, `root_only`, `absent`, `untested`).

A row takes the input tier that sees all its inputs, or the audience's own where none does.

## Tiers

Every table has a `tier` column that can't be empty. After each stage the runner checks
that every row's tier is one the audience reads. A row built from several inputs takes
the combined tier of its inputs (`knowledge/spec_classification.md`, "Results take the
tier of their inputs").

## The build record

The runner owns two tables. `build` holds key and value rows: the schema version, the
audience, the tiers read, each store's commit (with `+changes` when its working tree
differs), the time, and `sealed`. `build_stage` holds one row per stage: its order, name,
seconds and the number of rows in its tables.

The seal runs SQLite's integrity and foreign-key checks, then writes `sealed`.
`connect_ro` refuses a database with no `sealed` row.

## Not decided yet

- Whether a stage's file reads are policed at run time, as its table writes are.
- Whether the build waits for a lock or stops, when another build holds it. It stops.

## Consumers for an audience

Every consumer command takes `--store STORE`, or `--register REG --audience T` for an
audience that reads several stores (`lectkit/audience.py`; scenarios:
`features/audience_site.feature`). The two are never mixed.

- **The view.** For an audience the command first writes `data/view/` in the audience's
  own store and hands that folder to the consumer as its store. It holds `render/`,
  `guides/`, `cards/`, `media/` and `.lectkit/guides.yaml` of every store read. A file one
  store holds is copied as it is. A YAML file several stores hold is composed under its
  format, lowest first (`layers.compose`), so a higher tier adds to the lower tier's
  wording and can't change it. A guide several stores hold is composed by its sections
  (`guide_layers.compose`; `spec_classification.md`, "Layered guides"). Any other file
  several stores hold is an error naming the path and the tiers. A store the audience reads that is absent stops the command.
- **The database and the pages are the audience's own.** `db.home` sends a consumer given
  a view to the audience's store for `data/lect.db` and `renderings/`. A database built
  for another audience stops the render.
- **Whose the site is.** The site belongs to the lowest tier read that holds anything
  under `render/`. A build for any other audience is above it: the shell starts every
  whole page with a mark naming the audience (`shell.mark`), in the words
  `render/site.yaml` gives it under `audiences` (`{tier, label, note}`, added in that
  tier's own layer) or else the register's name for the tier, and the render writes
  `audience.json` beside the pages: the audience, the tiers read and each store's commit
  from the `build` table. A build for the site's own tier has neither, and is the same
  byte for byte as a `--store` render. `check_site.py` holds both ways: a missing or
  wrong mark or manifest above, any mark or manifest otherwise.
- **The general-build test for consumers** (`scripts/check_audience_site.py --register
  REG --audience T`). For the site's own tier: render it as a single store, then as the
  register's audience, and name every file that differs (exit 1); a store of the register
  that is absent gives exit 2. For a higher audience: render it, and name every file of a
  lower store that was written, changed or removed, by size and time, outside `.git` and
  Python's caches. Run it while nothing else writes those stores.
- **Screening the finished pages** (`scripts/screen_site.py --register REG --tier L`).
  Everything under L's `renderings/` is copied outside every store, with a list of its
  paths, and screened as a proposal is: one `screen_for_tier.py` process for each higher
  tier present, and only a verdict accepted back (`proposal.accept_verdict`). It prints
  file and line. `--for T` screens for some tiers only; the others, and absent ones, are
  named and the exit is 2.

The offline shell's cache name carries the audience above the site's own tier
(`shell.cache_name`: the store's name, then the audience), so two audiences' sites kept on
one device never share a cache. The site's own tier keeps the store's name as it is, which
is why its single-store output is unchanged.

Not built: revision stamps for an audience (the view is no git checkout, so
`lectkit/revisions.py` finds no history there), and fragments and JSON files carrying the
mark.

## Rendering pages (a consumer)

`python scripts/render.py --store STORE` writes the audience's pages into
`renderings/<prefix>/` in the store, which is never committed. It opens the database with
`connect_ro` and stops if there is none.

- `render/site.yaml` (format `site`) holds what every page shares: the `prefix` folder the
  site sits under (may be empty) and the pages' language code.
- `render/pages/<page>.yaml` (format `page-wording`) holds one page's wording: its `file`
  name, `title`, `lede`, column headings and notes, and `links` to other pages by page
  name. The kit holds the page's structure and styling and none of its words. A page
  whose wording file the store doesn't have isn't built, so a store chooses its pages.
- Wording is plain text and is always escaped. A wording key the page needs and the file
  lacks stops the render, naming the page and the key.
- A page is a name and a function from the database and its wording to file contents
  (`lectkit/pages/`). `--page NAME` renders one.
- A page can write further files in folders of the site (`PageContext.add_file`), and can
  say a folder is its own (`own_folder`): a file there that this render didn't write is
  removed, so a withdrawn guide leaves no page behind. A page reports counts, which the
  command prints. `add_binary` writes a file that isn't text as it is.

Built so far: `spellings` (each spelling register's rules and a summary of registers);
`phonology` (the sound tables and their worked examples, `features/page_phonology.feature`);
`core-grammar` (class tables, closed paradigms and the paradigms of chosen lexemes,
`features/page_core_grammar.feature`); `multiword-patterns` (constructions and operators
with their verdicts, `features/page_multiword.feature`); `verb-conjugation` and
`noun-declension` (one generic paradigm page with a JSON file for each lexeme, each cell
opening to its utterances or its rule steps, `features/page_paradigm_pages.feature`); and
the guide families below. These pages read derived-stage tables, so they need a database
built with that stage.

A paradigm page also shows what the model says of a lexeme beside its cells
(`lectkit/pages/paradigm_notes.py`, scenarios 19 to 28 of
`features/page_paradigm_pages.feature`). Each note is on where the page's wording has its
section under `notes`, which points at the tables and gives every word shown:

- `subclass`: a `lexeme_property` gives the subclass, `model_record` rows describe it, and
  the fields of a record for each subclass are shown as a line each (`facts`), a value in
  the wording's words. The list carries the subclass as a badge and a filter.
- `pairs`: `model_record` rows that each name the headwords of a set of lexemes, with the
  wording's words for the record's type, mechanism and confidence. A lexeme in no record
  takes a field of its own `rule_row` as its pair text where the wording names one.
- `exceptions`: the labels of a `rule_row` for the headword, described by `model_record`
  rows. `merged`: the lexemes a `lexeme_property` says this one stands for, by headword
  and gloss where the register still has them. An id the register no longer holds is
  named by no table (the register keeps a merged row's senses on the surviving row and
  nothing else of it), so it is left out and counted, and no identifier is printed.
- `closed`: a lexeme that fills a cell of a `closed_paradigm` family shows the family's
  cells in order, each naming the lexeme that fills it (linked where it is on the page),
  and an empty cell's own note. A family's or a cell's note that one of the wording's
  `internal` patterns finds (a note that cites a working file, say) is held back and
  counted.
- `differs`: the named lect's cell is flagged where its surface departs from another of
  the lexeme's columns.

A build carries its form as the segmented spelling, or as `[segmented, plain, syllables]`:
the plain spelling is the `form` row's own surface (sent where the wording has the
`hyphens` label, which draws a switch), and the script never takes a segment mark out of a
spelling. A recorded cell's utterances, and the utterance a recorded meaning rests on, are
citation blocks ("Rendering guides", "One citation block"): a lexeme's file holds each
block once (`u`) and the cells and meanings refer to it, and the script inserts it as it
is (scenarios 30 and 31). The cited word is marked inside the block by the block's hook:
the tokens of that utterance whose key is the cell's or one of its alternants', found as
written in the block's text. A unit the citing-block checks don't accept is left out and
counted. An attested cell left with no unit is shown as the join's `unexamined`, without
the why or the recorded alternant of its attestation, and counted, so a cell reads
"recorded" only where a block can be shown for it.

Forms a page's script draws are marked as printed ones are. `PageContext.mark(text, lect)`
gives a page the language tag and `data-syl` the site's word marking would put on a holder
with that text; the page sends them in its data and the script sets them on the element it
draws. Such a page carries `data-lectkit-drawn`, which the sound step reads as it reads a marked
word, so a page with no printed lect word still gets the sound. On a paradigm page the
form in the panel a cell opens, its alternants and the headword are playable; the form in
the cell itself is marked for read-aloud and braille and takes no focus.

Four more read the same tables:

- `traced-lexicon` (`features/page_traced_lexicon.feature`): the lexemes of
  `lexeme_source`, each with the units of attesting documents that hold a token resolved to
  it, written by the one citation line's place. A row no unit bears out, or that names a
  speaker none of its units has, is withheld and counted. The list is one data block drawn
  by a script, so the page stays inside the size budget.
- `paradigm-trainer` (`features/page_trainer.feature`): each kind of word drilled is a
  paradigm page of the store, and takes its slots, labels and glosses from that page's
  wording. A kind's cells are one JSON file. The script compares an answer by the matching
  key, computed in the browser from the orthography tables as `lectkit/matching.py`
  computes it. A syllabus file of the store, named in the wording, gates the drill by
  chapter; with no such file it is not gated. Where the wording has their labels the page
  also has a hint (the stem and the number of letters, then the letter the ending begins
  with), a diagnosis of a wrong answer (the answer with its wrong letters marked, the
  ending wanted and the ending given, and the cell the answer is where it is another cell
  of the same lexeme), and a meter of the lexeme's recorded cells out of its cells in the
  lect. The stem is `lexeme_paradigm.stem` and travels only for those. A recorded cell's
  evidence is the citation block of the first of its units the citing-block checks accept
  (the kind's file holds each block once, `u`), inserted by the script as it is under the
  page's own badge; a recorded cell with no such unit is drilled as the join's
  `unexamined` and counted (scenarios 26 and 27). The revealed form is
  marked as the paradigm pages mark theirs, so the site's sound plays it. Three more are
  on where the wording has them (scenarios 20 to 23). A kind with `closed` is a closed
  table of the model (pronouns, say): a family is a row, and each cell a lexeme fills is
  asked for by that lexeme's own gloss; the form, what is recorded of it and its utterance
  are the filling lexeme's own cell spelled as its headword. A kind's `drills` give one
  cell of a lexeme and ask for another (principal parts): pairs with both cells recorded
  come first, and after an answer the page says what the given cell's ending shows.
  Where the label `fix_other` is given, or a kind has drills, each row names its class and
  subtype, and the script works out the commonest ending of each class in each slot from
  the kind's own cells: a wrong ending that is another class's is told so; a form that
  departs from its class's commonest ending is called an exception; and an answer that is
  what the class would give, the given form itself, or the right cell of another lexeme
  with the same given form, is told so in the drill's own words. No class card is stored
  and the kit names no slot, class or lexeme.
- `minimal-pairs` (`features/page_minimal_pairs.feature`): attested lexemes whose
  headwords differ in one grapheme of a contrast the wording names. Each listed word is
  marked whole. With no `drill` in its wording it has no script and no audio. With one,
  and where the site's words are marked and its sound is on, the page opens with a
  listening drill (`assets/minimal_pairs.js`): two words are shown, the site's
  synthesised sound plays one from its syllables alone, and the learner picks. The page
  says the sound is synthesised, in the wording's words; the drill stays hidden until the
  sound is ready; nothing is counted and nothing is stored. Where its wording has `slow` and the
  sound has a slow factor, a second button plays the word slowly.
- `sample-lessons` (`features/page_sample_lessons.feature`): a file of the store names
  citing blocks of guides; the page reads them with `lectkit/guides.py`, resolves them
  with `guide_checks.Record`, and makes every drill from the lesson's own sentences. A
  sentence to read, a checked build drill and a paradigm lesson's recorded cell show the
  citation block, which the page's data carries finished (scenarios 10 and 11). A block
  the guide check would fault is left out and counted; a recorded cell with no unit the
  checks accept is shown as `unexamined`.

A page whose function returns nothing is not written and is reported as such
(`RenderReport.unwritten`), and its own file and the files of any folder it said it owns
are removed, so it must say what it owns before it returns: `sample-lessons` does this when the store has no lessons file,
and so do `recordings`, `cards` and `activity` ("Recorded media", "Flashcards", "Revision
history") when the store holds no clip, no deck or no history. Each declares the folders it owns
before it returns, so a store that withdraws its decks or clips leaves nothing on the site.

In the trainer, the wording's `card` label gives a class card to print (scenarios 24 and 25):
the same commonest endings the diagnosis works out, a column for each class and a row for
each slot asked for that some class has an ending in (the chapter's and the group's, or a further drill's given and asked
slots), in the lect chosen, over the page on screen and alone on paper by its own print
stylesheet. With the label each row carries its class, as for `fix_other`.

Not built: the seed work's own entries beside a traced lexeme (no table holds them); in
the trainer, a drill for a named exception outside the slots a drill asks for, a lesson
that reasons from a subtype's stem vowel, and chapter gating of a closed kind.

## Rendering guides (a consumer)

The same command also renders the store's guides. `render/guides.yaml` (format
`guide-pages`, read by `lectkit/guide_pages.py`, where every field is set out) names the
families of guides. Each family is a page: its wording is `render/pages/<family>.yaml`,
and a family with no wording file isn't built. Scenarios: `features/guide_pages.feature`.

- **Family kinds.** `dictionary`: one assembled page with a section per guide, a fragment
  file per section and a search index as JSON. `prose`: a page per guide and an index.
  `slides`: a deck page per guide ("Slides").
  `chapters`: per edition, a folder of chapter pages and a contents page, with the order
  taken from the contents guide. Folders, file names, order, anchors, edition suffixes and
  the frontmatter fields that give a title, part of speech, gloss, variants and lect
  statuses are all the store's configuration.
- **Blocks render through one registry** (`lectkit/guide_blocks.py`, `RENDERERS`):
  `sentence`, `quote`, `wordlist`, `source-note`, `constructed`, `table`, `derived`,
  `paradigm`, `frame`, `placeholder`.
  The store maps each of its block kinds to one, with its own field names. A kind it
  doesn't map stops the render with file and line. So does a block that isn't valid YAML.
- **Nothing staged is shown.** A citing block shows the writer's own text, gloss and
  note. The citation line, the speaker, the unit's other spelling, and a text or a gloss
  the block lacks come from the `citation` row the block resolves to, by the guide check's
  resolver (`guide_checks.Record`). A block that doesn't resolve shows the wording's "not held"
  note and none of its text, and is counted. A `placeholder` kind shows nothing and is
  counted. A `table` block
  shows its lexemes and slots from the model tables and each cell's form from `form`, for
  the block's lect (a chapter's edition's lect where the block names none), with the mark
  the store's `wording.cell_marks` gives the cell's state and a key under the table. A
  `derived` block lists the lexemes `lexeme_derivation` builds on the
  block's lexeme, or the entry's. A bold line left with nothing under it but blocks that
  showed nothing is dropped and counted.
- **A cell's state** (`lectkit/guide_model.py`, `state`) is the join's verdict read with
  whether the cell has a form: `recorded` (attested), `shared` (a form whose recorded
  spelling is ambiguous or contested), `built` (a form, no unit), `ruled_out` (impossible),
  `empty`. The words for each are the store's.
- **An entry's paradigm** (`paradigm` renderer, or a family's `generated` rule for a guide
  with no block). Nothing the block holds is read. A row per slot in the slot table's
  order, a column per lect the lexeme has cells in, in the lect table's order. A recorded
  cell shows the one citation line of `cell_attestation.utterance_id`, a built cell the
  rule and shape of each `form_step`, a ruled-out or empty cell the reason. Alternants
  follow the form, and the one a unit recorded is named. Lects whose cells say the same
  share one cell. `paradigm.show` in the file says which rows show (slot groups, recorded,
  ruled out, differing between lects); the rest are counted. A lexeme the model derives
  from a slot of another, with no cells of its own, shows that cell of its base and the
  base's cells in the slots built on it (`Model.stacked`), which are the derived word's own
  forms. A slot is built on another where the slot table gives it that slot as its `stem`,
  where a generation file's `continuations` operation names it as the cell of a pair the
  continuation table lets follow the slot, or where its parts begin with all of the slot's
  parts but the last (and the slot has more than one part); and so on from those. Nothing
  is read from a slot's name. A stacked cell with no form and no reason is not shown, and
  the others follow the family's `paradigm.show` rule as any row does; the base's own
  cell always shows. An
  entry about no lexeme whose frontmatter names slots and example lexemes shows a row for
  each.
- **Construction frames** (`frame` renderer, or `generated`): each construction whose
  licence names the guide's lexeme, its gloss frame with roles as elements, a row per role
  with its marking, and each lect's `construction_frame_cell` status in the store's words.
- **A constructed line** shows what the database makes of each word
  (`lectkit/guide_words.py`: recorded in the declared lect, built by a cell or alternant of
  it, a headword or variant, recorded or built only elsewhere, licensed by the block, or
  unplaced), keyed as tokens are, and the summary the store words for the weakest. Its
  frame is shown under its label as the recorded unit's citation block (text, gloss,
  citation line), or the store's wording says it doesn't resolve. Nothing staged is read.
  Where a guide's constructed lines are of one lect and a frame is a unit of another, the
  store's `wording.constructed.borrowed` sentence is shown once, before the guide's first
  constructed block, with `{lect}` and `{from}` filled by the lects' names
  (`guide_blocks.borrowed_note`, @AC-guide_pages-53).
- **Beside a dictionary's index** (`lectkit/guide_search.py`): `glossary` (names and
  explanations cut from the guides the family names, by the store's patterns) and
  `morphology` (the `suffix` rows and `rule` shapes of the files the family names, keyed
  without the orthography's markers, longest first, each with a gloss and the anchor of
  the one entry headed by it). `rules.by_slot` glosses the shapes of a class file whose
  rows are keyed by rule keys: a key is named by the slot with the fewest parts that uses
  it as a part (the generation files' namespaces say which namespace reads which class
  file), with the classes the shape fills the key in. It glosses listed shapes left
  without a gloss and adds none.
- **One citation line** (`Blocks.citation_line`): speaker, separator, place. The speaker is
  the `speaker` table's; where the unit has none, the block's own speaker field as
  written. A time is shown to the nearest second. The place is
  the store's wording for a timed unit, a unit of a work (by `work.cite_as`, never the
  work's id; a work with none shows the wording for an unnamed work and is counted), or a
  unit of a document rule the store lists as cited bare.
- **One citation block** (*Project custodian's ruling, 2026-11-13*; scenario 51). Every
  presentation of a recorded unit uses the shared citation block and its checks: a guide's
  citing block, a paradigm page's recorded cell, a trainer's reveal, a sample lesson, a
  chapter's record set and a sentence builder. `Blocks.unit(row, entry)` is the one
  function that makes what is shown: the text (the writer's where a block gives one, else
  the `citation` row's, which is the project's reading where it made one), the unit's
  other spelling, the gloss (the writer's, else the project's, else the recorder's
  translation), the one citation line and the lect's label. A doubt mark or any other
  notation in the text is shown exactly as written, never taken out and never added, so
  it reads the same everywhere. `Blocks.cited` is the one function that prints the block
  as HTML. The checks are shared too: `guide_checks.faults` (the lect, a withheld lect,
  an attesting document) and `Record.resolve` (one unit at the place;
  `Record.recites` asks it of a unit nobody wrote a citation for). No presentation
  formats a recorded unit's text, gloss or citation line its own way; a new one calls
  these.
- **One markup, one rule set, one hook** (scenario 52). Every one of those presentations
  prints the HTML `Blocks.cited` makes. A page whose script draws the unit carries the
  block in its data as the page would print it (`guide_blocks.on_page`: speakers' names
  behind the page's reveal, words marked by the site's word marking) and the script
  inserts it unchanged: no element, class or style of the presentation's own for the
  text, the other spelling, the gloss or the citation line, and no selector of a page's
  own stylesheet reaches into the block. What is the presentation's own (a trainer's
  badge, a practice item's prompt and label of where an answer came from, a drill's tiles)
  stays outside it. The block's styles are one file, `lectkit/assets/cited.css`
  (`guide_blocks.cited_css`), which guide pages and each of those pages carry. A
  presentation that marks a word in the text passes `hits` to `Blocks.cited` ([start, end]
  places, which `guide_blocks.places` finds for a word as written): each is wrapped in
  `mark.c-hit` and nothing else changes. That is the only way into the block.
- **The checks, for a unit nobody wrote a citation for.** `Blocks.accepts(row, lect)` is
  `guide_checks.faults` with attestation asked for, and `Record.recites` where the store's
  guide check file says how a block cites (a store with no `cite_by` has no place rule to
  hold a unit to). `Blocks.accepts_block(kind, item, row)` is what the guide check asks
  of a citing block that resolved: its labelled lect, and attestation where the store asks
  it of the kind. A unit that fails is shown as not recorded where the page has such a
  state, or left out, and is counted. Pages outside the guides reach all of this through
  `lectkit/pages/paradigm_pages.py` (`Lines`, a `Blocks` that reads only what the block
  needs, and `Cited`); a link in a gloss is shown there as its label.
- **Lect label**: `lect_label` in the file gives an order, a code per lect, a wording per
  status and rules for one lect standing alone (`guide_blocks.lect_label`).
- **Links** `[[target|label]]` resolve by `guide_checks.LinkNames`, which the guide check
  uses too: a headword, a variant (a mapping by its form) or a file name, read through
  code marks, case, a bracketed description, " / " and the phrases the store lists. One
  that names no guide is shown as plain text and counted. The store's `links` rule can
  give a guide further names by its file name (`aliases`: a pattern over the file's stem
  and the names it gives). A guide whose file name or first name field is the name comes
  before one that lists it as a variant; where several still share it and the rule names
  `describe` fields, a link's bracketed description is held against those fields and the
  file name, and the guide holding most of it is linked (`LinkNames.guide`).
  Where the rule names `families` (a model file of format `suffix-families`, read into
  `suffix_family`), a target that is a shape of a family, and that no guide has as a name,
  goes to the guide that has the family's canonical shape.
- **Under an entry's heading** (`lectkit/guide_extras.py`): the line built from
  frontmatter; earlier spellings from `historical_form`, for the registers and under the
  labels `render/entry_spellings.yaml` (format `entry-spellings`) gives, less its reasoned
  exclusions; words of related lects from `lexical_link` and the lects' own lexicons. A
  family's `cognates.require` says whether the link alone shows one (`link`) or its lect's
  record must attest it (`attestation`, the default): a cell of the linked lexeme, in its
  own lect, that the join gives as attested. The others are held back and counted. Never from lists an older tool staged into frontmatter.
- **An entry's lexeme** is the one its frontmatter names, else the one lexeme with its
  headword. Entries with none or several are counted.
- **Speakers' names** sit behind a reveal where `speakers.hide` asks: each name of the
  `speaker` table, and each further name the store lists, becomes a control showing its
  stand-in, and the page carries the switch, style and script (`lectkit/assets/`).
- Markdown is converted with the `markdown` package (tables, fenced code, definition
  lists, HTML blocks, sane lists, heading ids; an entry's heading ids begin with its
  anchor). "->" becomes an arrow, and a table row with only its first cell filled spans
  the table.

Not built yet: hyphenation and the search page's script.

## Revision history (a consumer)

`lectkit/revisions.py`, where every field is set out. Scenarios: `features/revisions.feature`.

- **Source.** The store's own change history, read with `git rev-parse`, `git log` and
  `git cat-file` and nothing that writes. A store that isn't the top of a checkout, or has
  no commit, has no history: nothing is stamped and that is counted. Given an audience's
  view ("Consumers for an audience") it reads every store the view was written from
  (`audience.checkouts`): a guide's history is that of the store that holds it. Nothing is cached on
  disk: the history is read once for each render.
- **Rules** are the store's, in `render/revisions.yaml` (format `revision-rules`): the
  families stamped, the lines and fields that are no part of a guide's content (staged or
  generated text), the pattern of a section heading, and the labels. A revision is a commit
  that changes a guide's content once those are taken out. A label says what kind of thing
  moved (more or fewer blocks of a kind, a block's text or named fields, frontmatter
  fields, prose, links, sections) and never why. Commit messages are not read.
- **Renames** are followed. A deleted guide's record is dropped with no tombstone. A guide
  in no commit has no record and is counted.
- **Seed.** `render/revision_seed.yaml` (format `revision-seed`) carries earlier history
  forward: dates, labels and section names for each guide, written once from wherever the
  earlier history is held and committed in the store. A seeded guide's first commit in the
  store is the state its seed ends at and is no revision; later commits are. With no seed
  file a guide's history starts at the commit that added it.
- **Published**: dates, counts, labels and section names. `since` and `redactions` keep
  revisions counted but unlisted. No commit identifier, message or earlier text leaves the
  module.
- **Where it shows.** A `dictionary` family named in the rules gets a stamp at the foot of
  each entry, the date after each bold section heading (where the family's wording has
  `section_changed`), and the public record as one JSON file keyed by anchor. The
  `activity` page (`lectkit/pages/activity.py`) lists stamped entries under the wording's
  bands of days, newest first, with the labels and sections of the latest date. The words
  of a stamp and of a date are the rules file's own `wording`.

Not built: stamps on prose, chapter and slide pages, and a tool that writes a seed file
from another project's record.

## Recorded media (a consumer)

`lectkit/media.py`, where every field is set out. Scenarios: `features/media.feature`.
Whose voice is heard is that person's decision, and here it is recorded in a file.

- **Manifest.** `media/manifest.yaml` in the store (format `media-manifest`): `voices`,
  each with `publish`, and `clips`, each `recorded` (with a voice) or `synthesised` (with
  what made it), with its file under `media/`, its text and its tier. `media/` is a
  directory of the standard layout. A screen never reads a clip's bytes: it presumes the
  clip holds what its file name says and screens the name, and the manifest's own words
  as YAML (`spec_classification.md`, "A media file is screened by its name").
- **Pictures.** The manifest's `pictures` each have an id, a file under `media/`, a tier
  and, where it is known, a `credit` (who made the picture or where it came from). A
  picture is published where the audience reads its tier, its file is held, it isn't
  `withheld`, and the file carries a description in its own metadata
  (`lectkit/image_text.py`). So the words a screen read in the picture's place are the
  words given to a reader who can't see it, and a picture a screen would refuse is never
  published. Published pictures go to `media/pictures/<id>`. The `cards` page asks for
  them and owns that folder. A picture answers to its id and to its file's name, as a clip
  does; pictures and clips never share a source folder.
- **A clip is published** where the audience reads its tier (the build record's tiers),
  its file is held, it isn't `withheld`, and a recording's voice has `publish: true`.
  Anything else stays in the store and is counted by reason.
- **Where.** `media/recorded/<id>` and `media/synthesised/<id>` on the site. The two kinds
  never share a folder there, and the manifest is refused where their source files share
  one. The `recordings` page owns those folders, so a file there that is no allowed clip's
  is removed when it renders. Cards and slides add the allowed clips and own neither.
- **Who asks.** The `recordings` page lists every published clip by voice, synthesised
  clips in a section under the store's statement, and writes `media/clips.json`. Cards and
  slides ask the library for a clip by id and get a site path or nothing.
- **Two names.** A clip answers to its id and to its file's name (the last part of
  `file`), so a card field can name a sound the way a flashcard program writes it. A
  manifest where one name would be two clips' is refused, naming both. An id holds no dot
  and a file name ends in one, so an id is never a file name.
- **Check** (`media.check`, for `scripts/check_site.py` to run). Errors: an audio file
  anywhere on the site that no manifest row allows; a file whose content is a held-back
  clip's, under any name; a clip of one kind in the other kind's folder; a published file
  that isn't its clip's; a file in `media/pictures/` that no picture row allows or that
  isn't its picture's.

Not built: one manifest composed from the stores of an audience that reads several;
pictures anywhere but on cards; cutting a clip from a longer recording; choosing the newest of several takes; a
play control on dictionary entries.

## Flashcards (a consumer)

`lectkit/pages/cards.py`, where every field is set out. Scenarios: `features/cards.feature`.

- **Source.** Plain text under `cards/` in the store, a directory of the standard layout:
  `cards/types.yaml` (format `card-types`), `cards/notes/*.yaml` (format `card-notes`) and
  `cards/decks.yaml` (format `card-decks`). A flashcard program's own collection is never
  read: a project that keeps cards in one exports them to these files.
- **Tier.** Every note has one, its own or its file's. A note of a tier the audience
  doesn't read is in no page, list or package, and is counted.
- **Cards.** A note makes a card for each template of its type whose front comes out
  non-empty. Templates take the common mustache subset (`cards.fill`).
- **Sound.** `[sound:CLIP]` names a clip of the media manifest, by its id or by its file's
  name. A note naming a clip this
  audience may not hear is left out of the deck, or keeps its cards without the sound
  where the deck says `unpublished_audio: silent`.
- **Pictures.** An image element in a field or a template is kept where its `src` names a
  picture of the media manifest this audience may see, by id or by file name. It is
  written with the picture's site file, the file's own description as its `alt`, and its
  credit as its `title`; nothing else of the element is kept. Any other image element is
  left out and counted. A front that is a picture alone is a card.
- **Pages.** The `cards` page lists the published decks. `decks/<id>.html` holds every
  card, front and back, and `assets/lk_cards.js` turns it into a study page whose words
  all come from the wording. `decks/chapters.json` lists decks by the chapters they name.
- **Package.** A deck with `package: true` is also written as `apkg/<id>.apkg` by
  `lectkit/deck_package.py`: the notes with a card on the deck's page, as shown, their
  types and their published clips and pictures. A clip or a picture is in the package under its file's own name, so
  a field that names it that way is packaged as the store wrote it, and one that names it
  by id is written with that name. Identifiers and dates of change are the store's
  (`number` on a type and a deck, a note's `id` and `modified`), so a second import updates
  rather than duplicates; where the store gives no number one is derived from the name. The
  same store gives the same bytes.

Not built: scheduling by intervals in the browser, card search, and a check of a
package against a flashcard program (the tests read the file back with SQLite only).

## Slides (a consumer)

A family of kind `slides` in `render/guides.yaml` (`lectkit/guide_pages.py`). Scenarios:
`features/slides.feature`. Its `slides.break` is the pattern of a line that starts a
slide. Each guide becomes a page with a section for each slide; what comes before the
first break is not shown. Blocks render through the store's block renderers and carry the
one citation line, so a slide is held to the record as an entry is. `slides.audio` names
a block kind and its field: such a block plays a clip of the media manifest, or shows
nothing and is counted. `assets/lk_slides.js` shows one slide at a time; printing gives a
slide a page.

Not built: pitch tracks, images, layout classes for a slide, and output for a slide
toolchain.

## Practice in a chapter (a consumer)

A `chapters` family's `practice` section (`lectkit/guide_practice.py`, where every field is
set out) turns the answer folds of each chapter's practice section into items a reader
answers on the page. Scenarios: `features/chapter_practice.feature`. It carries out
`knowledge/spec_workflow.md`, "6. Learner practice".

- **What is read.** The heading the questions sit under, the summary of an answer fold,
  and the patterns for a group heading, a numbered question and a quoted line are the
  store's. A fold's answer is its first block holding one checked line: a block mapped to
  the `constructed`, `quote`, `sentence` or `wordlist` renderer with one entry. A fold with
  none, and a block the store marks as an open task, stays a plain fold and is counted.
- **Item types.** `choose` where the question quotes the line (the options are the gloss
  and glosses of the chapter's other answers), `build` for a line of two words or more
  (its words, and a few from other answers, as tiles), `form` for one word.
- **Where an answer came from** is worked out from the database, never read from the
  block: `recorded` with the unit's citation block (the block cites a unit, or the constructed
  line is word for word the unit its frame cites or a line a citing block of the chapter
  cites, in the lect); `built` (a word only a cell builds); `constructed` (every word
  recorded, listed or licensed). A line with a word nothing places or placed only outside
  its lect, and a cited line whose unit isn't held, becomes no item and is counted.
- **Keys.** Each answer carries the matching key of each word (`lectkit.matching`). The
  orthography is written once as `<folder>/orthography.json` from the model tables, and
  the engine (`lectkit/assets/chapter_practice.js`) keys a reader's answer by the same
  steps. The script holds no grapheme and no wording. A browser test should confirm the
  two agree on every published answer after a change to either.
- **Files.** `<folder>/<chapter>.json` per chapter with items, holding the store's
  wording. The page holds one mount naming the files, and each fold with an item carries
  the item's id. With no script, or no file, the page is the plain chapter.
- **Feedback.** Right; right letters divided into other words; the same question's line
  in a sister edition (same id, same gloss), named by its lect; wrong. Progress is kept in
  the reader's browser only, and the page works where storage is refused.
- **The record set** (`record: {kinds, maximum, known}`). The chapter's citing blocks of those
  kinds, in every edition of the chapter, as items of their own (`record` in the file,
  ids `R1`...): a line whose unit is held, that has a gloss, that the practice section
  doesn't already ask and (unless `known: false`) whose every word is a word of a
  constructed line of the chapter. The chapter's own lect first, `maximum` at most. Each is
  recorded, carries the one citation line and the name of its lect, and is asked as its
  meaning or built from its words, turn about. The engine draws the set at the head of
  the practice section.
- **Earlier chapters' missed items** (`earlier: {maximum}`). A chapter's file names the
  chapters before it in its edition that have items, by the contents guide's order: file,
  title, link. The engine reads the reader's own browser storage for items marked wrong
  there, fetches those chapters' files, and asks up to `maximum` again at the end of the
  section, each under a link to its chapter. A right answer is kept for that chapter, so
  the item doesn't come back. An item asked away from its page shows the line it asks the
  meaning of, or its gloss, which travels on each item where the rule is on. Where storage
  is refused there is no such group.

- **A recorded item's citation block** (scenarios 39 and 40). A recorded item carries
  `block`: the citation block the chapter's page prints for that unit and entry ("Rendering
  guides", "One citation block"), with the names behind the page's reveal and the words
  marked. The engine inserts it as it is: under the item once answered, in the "how we
  know" fold, and in the printed key; where the item's own answer fold already shows a
  citation block it adds none. No item carries a citation line of its own. A citing block
  the guide check would fault (its lect, attestation where the kind asks it) makes no
  item, no line of the record set and lends no constructed line its citation; a
  constructed line whose frame's unit the checks hold back is `built` or `constructed`.
  All are counted.
- **How we know** (wording `how`). A recorded line asked in a group has, once answered, a
  fold holding the line, its meaning and its one citation line, which then isn't repeated
  beside the item.
- **For a room of people** (`groups: {project, games, pairs, cards, grid}`, passed on in
  each chapter's file; `lectkit/assets/chapter_groups.js`, loaded before the engine). A
  screen over the page shows the items one at a time, recorded lines first; the games are
  matching pairs of lines and meanings, the tile items as a race, and bingo with a caller
  and printed cards of meanings. The items are drawn by the engine in its hold mode: a
  pick is a suggestion that can be taken back, there is no check control, the answer shows
  only when the person leading asks, and no pick is called wrong. Nothing is counted, and
  the groups script reads and writes no storage and fetches nothing. A game the chapter
  has too few lines for isn't offered.
- **Placement** (`placement: {stops, name}`). Each edition's contents page ends with a
  closed fold holding a check for a reader coming back. The edition's chapters, in the
  contents guide's order, are cut after each chapter whose file stem the `stops` pattern
  finds. Each stretch gives one step in `<folder>/<name><suffix>.json`: an item of its last
  chapter's own practice (a recorded line first), the chapter the stretch starts at and
  the one it ends at; the file also names the chapter after the last stretch. A stretch
  whose last chapter has nothing that can be asked joins the next. The engine asks the
  steps in order and at the first the reader gets wrong or passes names the chapter that
  stretch starts at. An answer right in a sister lect counts. It keeps nothing: no
  storage, no count of right answers.
- **The rule for all of these**: nothing tests or ranks a person in front of others, by
  name or otherwise, and no score leaves the browser. Only a reader's own progress on the
  chapter page is kept, in their own browser.

- **Spaced reviews** (`earlier: {schedule}`, scenarios 35 and 36). Every chapter's file
  carries the schedule, a list of numbers of days. A missed item has a review kept in the
  reader's browser beside the progress: it comes back in a later chapter once due, the
  longest overdue first; the first answer there moves it to the next number, or back to
  the first, and after the last it is kept as right. A review with no date is due now.
- **Printing** (`print: {key}`, scenario 37). A button opens a sheet in place of the page:
  the title, the record set, then each question in its own words (with its own label, or
  its list number) with a choice's options, a build's tiles or a line to write on, and no
  answer; with `key`, the answers and where each came from after it, on a page of their
  own. The page's print stylesheet leaves the practice controls off paper.
- **Sound in the games** (scenario 38). Where the store marks the words of the lect and a
  room's groups are on, each item carries the marking of its line and its tiles, and the
  lines, tiles and line cards the screens draw carry `lang` and `data-syl`, so the site's
  sound plays them. Meanings carry none.

Not built: keyboard arrows in the projected mode, a review schedule that adapts to how a
reader answers (the store's numbers are fixed), and any test that a form is one a person
marked as not expected in the lect beyond the placing.

## Sentence builders (a consumer)

A `chapters` family's `builders` section (`lectkit/guide_builders.py`, where every field is
set out) names the store's syllabus, a YAML file read by the store's own field names. For
each point of a chapter that carries a builder spec, the chapter page gets a builder for
that grammar pattern. Scenarios: `features/sentence_builders.feature`.

- **Reached.** A chapter has reached the lexemes and slots the syllabus lists for it and
  every chapter before it, in its edition, with those given from the start.
- **Frames.** A construction is offered where its licensing lexeme is reached, its roles
  include the roles the spec shows, it requires no other role, and it has no role the
  store says must be shown that the spec neither shows nor declares unsaid. A construction
  no word licenses is offered only where the store's `headless` rule allows. Constructions
  of one head word are one frame.
- **Menus.** A role's menu holds each reached lexeme in the first of the role's markings
  it can fill: the store's `hosts` say which lexemes fill a host, its `cells` rules say
  which syllabus slot teaches a marking and which markings name a closed table's cell,
  and the form is the `form` row's for the edition's lect. The head word is offered in
  its reached cells. Every form carries `recorded`, `shared` or `built` from the join; a
  closed table's word carries its placing.
- **Files.** `<folder>/<chapter>.json`, with the store's wording and slot labels; a mount
  for each builder at the end of the section the store's `place` rule finds; the engine
  is `lectkit/assets/sentence_builder.js`.
- With no syllabus file the chapters render without builders, which is counted. A spec
  with a key the configuration doesn't map gets no builder and is counted.

- **Other shapes**, each a key of a point's spec under the store's name for it, all
  written as frames, a head and roles: `word` (a frame for each reached word, whose head
  cells are its endings; kept to `finals`, `marked` and `only`), `fixed` and `fixed_menu`
  (a first role holding a fixed word, as its headword or in a cell, or a menu of them),
  `clitic` (the fixed word's, or a role's words', forms in the listed cells), `role_cells`
  (a role whose words stand in one cell), `either` (the first alternative the edition can
  fill; a point whose alternatives are all another edition's is no point of this one) and
  `clauses` (the clauses of one builder: `clauses: [{frames, ...}]` in place of `frames`).
- **Two clauses** are one builder with a set of menus for each clause and one line. The
  point's `join` template puts the two clauses' lines together. Its `pairs` name head
  words that go together: when a reader changes one clause's head word to one of a pair,
  the other clause takes its partner. Only pairs of reached head words are carried.
- **A fixed-word menu** word names the head cell it goes with (`sets`); picking it moves
  the head word to that cell. It can carry its own template for the line (`wrap`).
- **Switches.** A point's `reorder` gives a control that puts the words in another order
  (a fixed word and the question word stay first). The store's `question` names the word
  that makes a question: a chapter that has reached it carries it in its file, a builder
  then has a switch that puts it first and asks the line, a point's `ask` opens with it on,
  and the listed head cells are never asked. The site check reports a file whose question
  word its chapter hasn't reached.
- **The line under the sentence** is made in the browser by the store's `english` rules,
  passed on as written (every key is set out at the top of
  `lectkit/assets/sentence_builder.js`): a template for the head word's cell (a point's own
  first), tokens the store defines (the head word's gloss through the store's spelling
  tables, words chosen by the subject, the other roles' phrases in a stated order), a
  phrase for each role by the kind, gloss and cell of its word, overriding rules by
  construction, head word, cell or role, a template a fixed word puts round the line, a
  note where the subject is left out, and how a line is finished. The kit holds none of
  the meta-language: with no `english` the line is the construction's gloss frame, and
  `show: false` leaves it out. `gloss_rules` add to or strip a menu gloss by pattern.

- **Recorded sentences** (`recorded: {maximum}`, scenarios 39 and 40). Each clause carries the
  sentences it can build that a held unit of the edition's lect bears out: a frame, a head
  cell and a word of each role, searched greedily in menu order, each word needing a token
  of its own matching key in the unit (a role the reader may leave out is left out where
  no unit holds one of its words), with the shortest such unit's citation block
  ("Rendering guides", "One citation block"; scenario 46): the file carries the HTML
  `Blocks.cited` makes, with the page's speaker reveal and word marking on it, and the
  script puts it under the sentence unchanged. A unit the citing-block checks would
  reject is never offered and is counted (scenario 47): one whose document doesn't
  attest, one the project gives no lect or another lect, and one that a citation of its
  own place wouldn't resolve to alone. The builder opens on the first and shows the block
  whenever its words are chosen.
- **Try another** (wording `another`, scenario 41): a recorded sentence not on show first,
  else a draw from the menus that differs from the one on show, one whose words are all
  recorded before one that isn't.
- **Changing the head word** keeps each role's word where the new head's menu has it (same
  lexeme and form, else same lexeme), and the cell where the new head has it (scenario 42).
- **A clitic for the subject** (scenario 43): the `english` rules' `clitics` ({cell: word})
  and a point's clitic `subject` ({cell: gloss or word}, carried as `clitic_subject`) name
  the subject a clitic in a cell stands for. Each frame then says whether every
  construction of it leaves the subject's role optional (`subject_open`); where it does and
  no subject is chosen, the line's subject is the clitic's.
- **Role colours** (`colours: true`, scenario 44): a role's word, its menu and its phrase in
  the line share a class by the role's place, the head word another. A phrase is found in
  the finished line by its text, so a store's fixes can't move it.
- **Sound** (scenario 45). Where the store marks the words of the lect, every form a builder
  offers carries its syllables and the file its language tag; each word of the sentence is
  marked, and the wording's `play` gives a control that plays the words one after another
  through the site's sound.

Not built: a point's switch that changes one word of the line (`that` for `the`), a search
for the recorded line nearest a built sentence that no unit holds whole, and the built
sentence played as one clip.

## Marking the words of the lect (a consumer)

Every page the render writes, a kit page or a guide page, goes through one function
(`lectkit/words.py`, `Tagger.page`, called from `site.render`), so a form is marked the same
way wherever it is printed. The store's `render/words.yaml` (format `word-tagging`, fields
in the module) turns it on. Scenarios: `features/word_tagging.feature`.

- **The mark.** An element carries `lang` and `data-syl`: one entry for each word of its
  text, in order, `_` for a word that is not of the lect, else the word's syllables joined
  by the store's syllable marker. A form holder (the kit's own form markup, or the store's
  `holders`) whose content is plain text is marked on itself, so no element is added. A
  holder with markup inside, and running text where the store's `prose` section asks, has
  each word in its own span.
- **What is lect material.** In a holder: every word the orthography keys, less the
  store's `not_words`. In running text: only a word the model knows (a headword, a
  variant, a `form` or `form_alternant` surface), of the store's least number of
  syllables or a headword. Scripts, styles, `pre`, `nav`, buttons, comments and the
  store's `skip` tags are never read.
- **Words.** A word is a run of letters with the orthography's markers allowed between
  letters (`words.spans`). The browser finds words by the same rule.
- **Syllables** are the model's: the file of format `syllabifier` through
  `lectkit/syllables.py`. The syllable marker must be a segment marker of the orthography.
  It stands in for the break marker, so an entry's matching key is the word's
  (`lectkit.matching`). A word the model cannot divide is not marked and is counted.
- **Language tags.** `lang.default`, or the lect's own tag where the lect is known: an
  ancestor's `data-lect` (a chapter's edition) or `lang`. A citing block's line carries
  its unit's lect's tag (`guide_blocks.Blocks.lang`).
- **For the browser.** `assets/words.json` (the orthography, the syllable marker, the
  placeholder) and `assets/lk_words.js`, which holds no spelling system and computes
  words, graphemes and keys as the kit does. No script removes a marker by plain
  replacement: `key` restores the break marker where two letters would otherwise read as
  another grapheme.
- **Check** (`words.check`, run by `scripts/check_site.py`). Errors: an element whose
  entries don't number its words, an entry whose key isn't its word's, an entry that
  isn't the model's syllables, and any marked form the script reads differently from the
  kit (the script is run under Node over every marked text; with no Node, a warning).

A citation block a script inserts is marked before it travels (`guide_blocks.on_page`), and
the lessons page then says its script draws marked forms.

Not built: marks on the drill forms the lessons and the traced lexicon draw from a JSON file (a
page asks `PageContext.mark` and its script sets the attributes, as the paradigm pages
do), a hyphenator, and accent marks.

## Sound, read-aloud and braille (consumers)

Three things read the marks on the words of the lect. Each is on where the store has its
file, each takes every word a reader sees and every language-specific value from the
store, and each runs as a shell step after the header (`shell.apply`), whether or not the
store has a `render/shell.yaml`. The kit's scripts hold no orthography, sound table, braille
table or wording.

- **Sound** (`render/sound.yaml`, format `site-sound`; `lectkit/sound.py`;
  `features/syllable_sound.feature`). `site.render` writes `sound/model.json` from the
  model tables: each segment's class and phonetic symbol, each symbol's formants,
  bandwidths, length and level, the readings and default-on rules as
  `lectkit/phonetics.py` reads them, the contours, and the voice and timing values. The
  store's file says where in the model each value is (a pointer into `model_record`) or
  states it, maps its own names for kinds of sound to the engine's classes, and gives the
  wording. It needs the word marks, so it is written only where `render/words.yaml` is.
  The shell step gives each whole page with marked words the scripts
  (`assets/lk_sound.js`, `lk_klatt.js`) and one mount with the wording. A click or Enter on
  a marked word plays it and opens a popover with a button for each syllable and the
  store's statement that the sound is synthesised. The clip is computed in the browser;
  no audio file is published. A sound the model names with several letters that the
  orthography keeps as separate graphemes is one segment (`sound.regroup`, mirrored in the
  script). Check (`sound.check`): a page with sound and without the statement, an audio
  file in `sound/` or named in a sound block, and a marked word with a grapheme the model
  gives no class of sound are errors.
- **Read-aloud** (`render/read_aloud.yaml`, format `read-aloud`; `lectkit/read_aloud.py`;
  `features/read_aloud.feature`). One control on each reading page. The script
  (`assets/lk_read_aloud.js`) walks the page into parts, speaks text with the browser's
  speech in the store's preferred voices, and plays marked words through the page's sound
  where it is on. What is skipped, what is never lect material, the pauses and the spoken
  substitutions are the store's lists.
- **Braille** (`render/braille.yaml`, format `braille-rules`; `lectkit/braille.py`;
  `features/braille.feature`). The store's file is the whole transcription: the print
  code's letters, digits, punctuation and indicators as dot numbers, the signs of the
  lect's graphemes and markers, the indicators of a lect word and passage, the cover page,
  the page geometry and the output table. The Python engine is the reference; the script
  (`assets/lk_braille.js`) is the same engine driven by `braille/rules.json` and builds
  the file in the browser. A marked form must come back from braille spelled as its
  matching key: the script refuses to save a file where one doesn't, and `braille.check`
  (run by `scripts/check_site.py`) makes each an error.

A page made of parts, such as an assembled dictionary, has a control on each part
instead of one for the whole: read-aloud's `parts` ({each, place}, with `wording.part_start`)
and braille's `walk.parts` (with `wording.part` and `wording.part_file`, in which "{id}" is
the part's id). One part is read at a time, and a part is saved as a file of its own. A
page's collection button stays.

- **Place, the pitch dip and slow playback** (scenarios 24 to 28 of
  `features/syllable_sound.feature`). The store's `place` section, on while its `applied`
  is (or points at) true, says which places and classes of consonant it shapes and gives
  the rules, each number written out or a pointer into the model: `follow` (a place's edge
  F2 follows the vowel on that side inside a range, F3 a gap above it, with a front-vowel
  variant), `edges` (an F2 by grapheme at the edge facing the vowel before or after, for
  some classes), `bursts` (a centre and bandwidth, or the next vowel's F2 inside a range,
  and offsets to the burst's level and unfiltered path) and `nasal` (a place antiformant by
  grapheme with its pole a ratio above it, cancelled at `rest` outside a nasal, and a
  murmur zero over the voice's). A shaped consonant's rows carry `f_in` and `f_out`, which
  `lk_klatt.js` puts `edge_ms` inside the row's edges in place of a hold of its targets.
  Each segment's `place` is the model's `phon_segment.place`. `dip` lowers the pitch inside
  a voiced stop's closure in a word whose syllables have a contour: `semitones` down at `at` of the
  closure, back by `back` (or held), and a `recovery_ms` start below the contour in the
  vowel after. `slow` makes every row of a clip that many times longer, pitch targets and
  formants unchanged; `LKSound.slow` is the factor, and `play(entry, {slow: true})` uses
  it. The minimal pairs drill has a slow button where its wording has `slow`. Nobody has
  listened to any of this: it was compared with the older engine by its formant, pitch and
  duration tracks only.

Not built: the refinements of the older place engine that its model marks as not applied,
its per-consonant loci (withdrawn in its model), a murmur zero that moves with the older
engine's 2 ms edges (the kit's moves over the transition time), breath groups and pauses,
sentences played as one clip, voices, a paste-in tool, contracted braille, and a
refreshable-display label.

## The site shell (consumers)

After the pages are written, `scripts/render.py` runs the steps the store's
`render/shell.yaml` (format `site-shell`, read by `lectkit/shell.py`) asks for. They read
only `renderings/` and that file. Scenarios: `features/site_shell.feature`.

- `landing`: the home page, from the store's groups of pages. A listed page that wasn't
  rendered is left out and counted; a rendered page nothing lists is counted. Its `search`
  rule gives it a box that searches a JSON list of entries the site holds (a dictionary
  family's index): the mount carries the index's path, an entry's address, the names of
  the fields that are the title, searched and shown, the store's folding patterns and
  every word, and `assets/lk_search.js` fetches the list the first time the box is used.
  Where the site has no such file the box is left out and counted. Its `walk` words link
  to the walkthrough.
- `header`: one header after the body tag of every reading page (a whole document outside
  `assets/`, `icons/` and `offline/` that the skip patterns don't name), between marker
  comments so a second run replaces it. Its style and script go to `assets/`. Its
  `editions` rule names a chapters family of `render/guides.yaml`: the header then has a
  chooser of the family's editions that have a contents page on the site, labelled by the
  family's own `edition_labels` wording. The choice is kept in the reader's browser under
  the store's key (every storage call is guarded, and where storage is refused the choice
  lasts for the page). The navigation item the rule names then leads to the chosen edition's
  contents page, and anything on a page marked `data-edition` for another edition is
  hidden. A page of one edition shows its own edition whatever is kept; choosing another
  there goes to the same chapter of it (asked for with a HEAD request) or to its contents
  page.
- The walkthrough: a store with `render/walkthrough.yaml` (format `site-walkthrough`) gets
  a page of doors and features, each feature with who it is for, what it is, what to try
  and a link. A feature's target is a page, or a named place worked out from the site for
  each edition: the edition's contents page, or the first page that contents page links to
  whose path fits a pattern and whose text holds a string. A feature whose page isn't on
  the site is left out and counted. The kit holds the structure and none of the words.
- `minify`: bare `style` and `script` elements and the files in `assets/`.
- `offline`: `manifest.webmanifest`, `icons/icon.svg` from the store's text and colours
  plus any icon files it keeps under `render/`, PNG icons at the sizes the icon lists
  (`png`, `maskable`, and `apple` for the touch icon each reading page names), drawn by
  `lectkit/icons.py` with `zlib` and `struct` alone: a flat square with the icon's letters
  from a five-by-seven bitmap alphabet (capitals and digits, four at most), or a disc for
  any other text; a PNG the store keeps at `render/icons/<the same name>` is used instead.
  Then the offline page, `offline/packs.json`
  (each file in the first pack whose pattern fits, with a hash; the version is a hash of
  the list) and `sw.js` (network first, saved copy when there is no network).

The order is walkthrough, landing, offline page, header, minify, then the offline lists,
so the lists hash the files as published.

The search rule's `also` (scenarios 18 and 19) has the shell write an index of the site's
own pages beside the dictionary's: each chapter a contents page of a chapters family links
(title, edition and its label, headings of the levels named, less those a pattern drops),
each lexeme a paradigm page lists (headword, gloss, a link to it on the page), and each
heading with an anchor, or opening a section with one, of the pages listed. The box fetches
both the first time it is used and groups the results under the store's headings, the
dictionary's first, at most `maximum` in a group; a chapter of an edition other than the one the
reader chose is not offered.

Not built: a chooser on the landing page itself, a
choice that the trainer, the cards and the paradigm pages follow, a round or shaped icon
mark beyond letters and a disc, and anti-aliased letters. The kit's assets hold no wording: pages pass theirs in
attributes.

## Checking the site (a consumer)

`python scripts/check_site.py --store STORE` reads `renderings/` and the `checks` section
of `render/site.yaml` (`lectkit/site_checks.py`). Errors: authoring marks in a page's
visible text (double-bracket links, emphasis marks, escaped tags, code fences, backtick
spans, written-out attributes, and the store's own patterns), links to a file that isn't
there, and links to a place a page doesn't have. Warnings, or errors when `strict`: a page
over `page_kb` compressed (100) or over `elements` (1500). Scenarios:
`features/check_site.feature`.

Where the store has a media manifest or a database, the same command runs `media.check`:
an audio file on the site that the manifest doesn't allow this audience is an error.

The same command holds the sentence builders to the syllabus (`lectkit/builder_checks.py`,
which also reads `render/guides.yaml` and the syllabus it names, and works out what a
chapter has reached by its own reading). Errors: a menu offering a lexeme or a cell the
chapter hasn't reached, in any clause; a question word the chapter hasn't reached; and a
builder point of a rendered chapter with no builder. A point
whose spec uses a key the configuration doesn't map is a warning. Scenarios:
`features/sentence_builders.feature`.

## Checking guides (a consumer)

`python scripts/check_guides.py --store STORE` reads every guide with `lectkit/guides.py`
and the database through `connect_ro`, under the store's `.lectkit/guides.yaml` (format
`guide-checks`). It reports citing blocks that resolve to no unit or to several, lect
labels the cited unit doesn't bear out, blocks that must rest on attestation and cite a
document that doesn't attest, guides that need a recorded sentence and have none, parse
problems, and links that name no guide. Where the file lists `constructed` block kinds it
also holds each to the database: a word of its text that nothing places, a word recorded or
built only outside the block's lect, a frame that doesn't resolve to one unit or is given
up without a reason, and a block with no text or no known lect are errors, and the command
prints what became of the blocks. Lines name a file and line and never quote text.
Scenarios: `features/check_guides.feature`.

## Stage settings are layered

The settings a stage reads from a store's `.lectkit/` folder (`corpus.yaml`,
`formats.yaml`, `join.yaml`, `derived.yaml`) are composed across the stores the audience
reads, lowest first, under each file's format (`lectkit/stage_config.py` for the join and
derived stages; the corpus and model stages compose their own). A higher tier's copy
holds only what it adds. Verdict and search files (`cell_verdicts.yaml`,
`frame_searches.yaml`) are read from every store, each row taking its store's tier.
Scenarios: `features/stage_settings.feature`.

## Renamed settings

Settings names are whole words (project custodian's approval, 2026-11-13: an abbreviation
is one more spelling to screen and to declare). The names the kit read before that are
listed in `lectkit/renamed.py`, each at the place in its file where the setting lives: in
the shell `nav` is `navigation` and `max` is `maximum`; `lang` is `language` in the site and
word-marking files; every `min_` and `max_` setting is `minimum_` and `maximum_`; the page
wording's `col_` headings are `column_`; sound's `f`, `bw` and `st` are `formants`,
`bandwidth` and `semitones`; the builders' and sample lessons' `spec` is `specification`; a
drill's `sub` is `subtitle`; the derived stage's `phon_examples` is `phonology_examples`; and
a generation file's `op` is `operation`. Every reader of one of those files asks
`renamed.check` first, so a store that still writes an old name stops with an error naming
the file (and, for a layered file, the store's tier), the old name at its place and the new
one, rather than rendering as if the setting were missing. The classes, identifiers, data
attributes and marker comments the kit writes into pages start `lectkit-` (formerly `lk-`);
asset file names such as `lk_sound.js` keep their names, and the data files the kit writes
for its own scripts keep their field names except where a renamed setting passes straight
through. Scenarios: `features/renamed_names.feature`.
