---
type: Spec
title: Classification spec
description: Build detail for community-defined tiers, per-tier paradigms, per-audience builds and leak checks.
tags: [classification]
status: draft
generated: {by: agent:claude-opus-5.5, at: 2026-11-07T21:00:00+10:00}
---

# Classification spec

Agent-facing build detail for classification. Carries out `PRINCIPLES.md` §4. The human
explanation is `docs/classification.md`. If the two disagree, stop and raise it.

The register file, layered files, the audience database, the cross-tier scan (with the release of a lexeme's forms), the proposal scan and the commit and push hooks are built so far.

Classification here means who may see something under a community's own rules. It is a
different thing from evidence quality or review state, and the kit keeps them apart.

## Tiers are the community's

A project declares its tiers in a tier register. The kit has no built-in tier names.
The Japanese demo register (`examples/demo/japanese/jp-tiers.yaml`) uses illustrative ones (`jp-open`, `jp-a`, `jp-b`).

Each tier entry has:

- An ID and a display name chosen by the community.
- **Sees:** the tiers a reader of this tier may also see. This is a plain list, not a
  ranking, so a community can describe tiers that are nested, side by side, or closed to
  each other. For example, `jp-a` and `jp-b` might each see `jp-open` but not each
  other.
- Where the tier's material is stored (see below).
- Who may classify into it, as the community decides.

The kit checks that the register is consistent. For example, every tier named in a
**sees** list must exist. It doesn't decide what the tiers should be.

### Register file (built: `lectkit/tiers.py`, `scripts/check_tier_register.py`)

The register is one YAML file in the project, at a path the project chooses:

```yaml
register: 1
tiers:
  - id: jp-open
    name: Open
    sees: []
    store: {path: ../stores/jp-open, remote: allowed}
  - id: jp-a
    name: Tier A
    sees: [jp-open]
    store: {path: ../stores/jp-a, remote: none}
    classifiers: ["human:jp-a-reviewers"]
```

- `store.path` and `store.remote` are both required. `store.path` is relative to the
  register file. `store.remote` is `allowed` or `none`; a missing or unknown value is an
  error, and the tier is treated as `none` meanwhile.
  A tier with `remote: none` is kept only on machines its readers hold. Its store can't
  have a git remote, and the check fails if it has one.
- `classifiers` is optional: the actors who may classify into the tier.
- `terms` is optional: the tier's term registers (deny lists), relative to the register
  file and read at run time. The hooks use them to guard the files the tier excludes from
  its material.
- **Sees is written out in full.** If `jp-b` sees `jp-a` and `jp-a` sees
  `jp-open`, then `jp-b` must list both. The check fails on a missing one rather than
  inferring it, so anyone reading the file can see exactly who reads what.
- Two tiers are **closed** to each other when neither sees the other. The check reports
  the closed pairs, because every separation check uses them.
- Two tiers can't share a store, one tier's store can't lie inside another's, and a tier
  can't list itself.
- `python scripts/check_tier_register.py <register> [--stores]` runs the checks. With
  `--stores` it also opens each store that exists on disk and checks its remotes against
  `store.remote`. A store must be the top of its own git checkout; a folder inside some
  other repository fails. A store that isn't present is reported, not passed, and so is a
  machine without git. Stores aren't checked while the register itself has problems.

A **higher** tier's scanner reads the stores its `sees` list names. Nothing reads a store
in the other direction.

There is one more state, separate from the tiers: **unread**. Material nobody has read
and classified yet is unread. No build uses it, whatever tier it might turn out to be.
A pattern scan can flag likely restricted material, but it can't clear anything. Only
reading does that.

## Aligning with standard schemes

Communities should be able to adopt a published scheme instead of designing tiers from
nothing. Scheme descriptors live in `schemes/` (names, codes, categories and links only).

- **Start from a scheme.** A setup command reads a descriptor and drafts a tier register
  and attribution and terms settings from each label's `suggests` field. For example, a
  `restricts` label proposes a tier that isn't open, and a `permits` label proposes a
  publication term. The draft is `status: draft` until a person accepts each item.
- **Map existing tiers.** A tier entry may list `aligns_with: [{scheme, id}]`, using the descriptor's `id`, never its
  display `code`. The kit
  uses it to emit the matching labels in rendered pages and exchange packages, and to
  read labels on incoming material.
- **Labels on records.** A record's labels (see `knowledge/spec_icip.md`) are checked
  against its tier. A restricting label on a record whose tier is open is an error by
  default. The kit never changes the tier itself; a person resolves it.
- **Unmapped restricting label.** Incoming material carrying a restricting label that no
  local tier is aligned with is treated as unread, so no build uses it, and is reported.
- **Who applied it.** Every label records `applied_by` (`community`, `institution`,
  `researcher`) as the scheme defines. A community-only label applied by anyone else is
  flagged.
- **Local Contexts Hub.** Optionally fetch a project's labels and the community's own
  label text from the Hub API by project ID, and store the ID, the text and the Hub URL.
  Refresh on request. Fetching is a network call, so it goes through the processing gate
  (`knowledge/spec_icip.md`). It only sends the project ID.

## Every record carries a tier

| Layer | Records that carry a tier |
|---|---|
| Corpus | Documents (a default), spans within them, analysis records |
| Paradigm | Lexemes, senses, classes, slots, allomorph rules, suffix-order rules, constructions, lect links |
| Outputs | Generated cells, tables, constructed sentences, practice items, reports |
| Notes | Research notes and anything else authored |

A record without its own tier takes the tier of its container. A span inside a document
takes the document's default unless the document lists it differently. A sense takes its
lexeme's tier unless it has its own. A child can be more restricted than its container.
It can't be less restricted, because that would let a general view open a restricted
container to reach it.

Each classification records who made it (`kind: human` or `kind: ai`), when, and the
basis (`read` or `pattern-scan`). An AI classification is a draft until a person the
community trusts accepts it.

## A paradigm split by tier

Each tier can hold a full model of its own: lexemes, senses, rules, slots, constructions
and links. A tier's paradigm lives in that tier's own store, laid out like any other.

A tier's model may build on the tiers its readers can see. A restricted tier can add
lexemes that take the general verb classes, or add a suffix that stacks on general
slots. It can't change or remove anything in a tier its readers see. It can only add.
That keeps the general model the same whether or not restricted tiers are loaded.

A tier can also hold a sense of a general word. The word stays in the general register
with its general senses, and the restricted sense lives in the restricted tier and
points to it. A general build sees the word and none of the restricted senses.

### Layered files (built: `lectkit/layers.py`, `scripts/compose_layers.py`)

Every file format is layered. There's no separate overlay format. A tier that adds to a
file keeps a file **in the same form**, at the **same relative path and file name** in
its own store, naming the same records and holding only what it adds:

```yaml
# stores/fx-open/lexicon/fx-nouns.yaml
entries:
  - id: stemA
    senses:
      - {id: stemA-s1, gloss: glossA1}

# stores/fx-a/lexicon/fx-nouns.yaml (same path, same form)
entries:
  - id: stemA                  # the same lexeme
    senses:
      - {id: stemA-s2, gloss: glossA2}   # an added sense, tier fx-a
  - id: stemC                  # a whole new lexeme, tier fx-a
    senses:
      - {id: stemC-s1, gloss: glossC1}
```

- **Location decides the tier.** A record, sense or value takes the tier of the store
  whose file added it. A field inside a file that names a tier isn't read as one.
- **Order comes from the register.** Composing for an audience reads the file from the
  audience's own store and from every store its `sees` list names, and applies each tier
  after every tier it sees.
- **A higher layer only adds.** The rule is the same for every format; what differs is which
  field identifies a record, and that comes from the format's schema (below):
  - a mapping key a lower layer lacks is added; one it has is merged if both values are
    mappings or both are lists, and must be equal otherwise;
  - in a list, a mapping with the list's identifier (`id` for a file with no format) joins the lower item with the same `id` and merges
    into it; a new `id` is appended; any other item (a plain value, or a mapping
    without an `id`) is appended unless an equal item is already there.
  Nothing a lower layer holds is changed, reordered or removed. A differing value, or a
  value whose type differs from the one below, is an error. Restating an equal value adds
  nothing.
- **Ids.** Records, and sub-records a higher tier may extend or cite such as senses,
  carry an `id` (text or an integer) unique within their list. An id may not name a sense
  held at a higher tier. Composing can't check that, because a lower audience never
  loads the higher layer; the higher tier's own leak scan does.
- **Renames.** A record that replaces older ones lists their ids under `replaces`. Only a
  record a layer adds can carry `replaces`: a higher layer can't add it to a record a lower
  layer holds. In each layer and in the composed result, an id under `replaces` is an
  error if a record in the same list still uses it, or if two records claim it. A higher
  layer's item whose `id` matches no record but is claimed under `replaces` joins the
  claiming record. The old record doesn't point forward.
- **The result says each value's tier.** Composing returns the merged document and,
  for each record and value, the tier that added it, so every reader of a composed file
  treats an added sense as its own tier's.
- **An absent store is reported**, never passed: the view it gives is incomplete.
- **Files are read strictly** (`lectkit/yamlio.py`): a repeated key is an error, only
  `true`/`false` are booleans (so words like `no` and `on` stay text), and dates stay
  text.

### Layered guides (built: `lectkit/guide_layers.py`, `features/guide_layers.feature`)

A guide is layered the same way. A higher tier that adds to a lower tier's guide keeps a
file at the same path holding only what it adds, so what a lower tier may not hold is
still kept, and rendered for the readers of the tier it belongs to.

- **Frontmatter only adds.** A field the lower guide lacks is added. A list gains the
  items it doesn't have. A value both hold must be equal.
- **The body adds by section.** The layer writes a section's heading and, under it, the
  blocks and paragraphs it adds. Composing puts them at the end of that section, after
  everything the lower tiers wrote there, lowest tier first. What a layer writes before
  any heading goes to the end of the guide's opening. A section the lower guide doesn't
  have is added after its last section.
- **Which line is a heading** comes from the store: `sections` in `.lectkit/guides.yaml`,
  as `{heading}`, a pattern whose first group names the section, or as a list of
  `{guides, heading}` for a store whose guides open their sections in different ways (the
  first whose path pattern matches a guide is used). A guide with no pattern opens a
  section on a markdown heading line. A line inside a fenced block never does.
- **A layer never changes or reorders lower text.** Nothing can be placed inside a
  section, only at its end. A layer that adds under a heading the lower guide has twice is
  an error, since nothing says which.
- **Where it happens.** The audience's view composes the guide (`lectkit/audience.py`), so
  every consumer reads one whole guide. A store read alone holds a layer file as it is,
  and its checks run on the view, not on the store by itself.

### Formats and schemas (built: `lectkit/formats.py`, `lectkit/schemas/`)

*Project custodian's ruling, 2026-11-08 (R19 as reworded):* how each format layers comes
from that format's schema in the kit. There is no generic overlay format, and the kit knows
every format a project holds, so its renderers and other engines can work from the schemas.

- **A schema** (`lectkit/schemas/<format>.yaml`) gives the format's name and, for each list
  that holds records, the field that identifies a record: `words: {key: lexeme_id}`. A list
  path joins mapping keys with `/` and may use `*`. Identifiers keep names that say what they
  identify. A list the schema names with no key, or doesn't name, stacks by value.
- **Under a schema**, a record in a keyed list must carry its identifier, unique in the list,
  and a field called `id` is ordinary. `replaces` works on the list's identifier.
- **Sub-records get an identifier only when needed** (R18 as reworded): a higher tier's senses
  stack onto the lower tier's list until a tier needs to extend or cite one particular sense.
- **The kit owns the standard layout** (project custodian's ruling, 2026-11-08), so projects
  are regular as a starting point. Each schema names the file name patterns that hold its
  format (`files: ["paradigm/lexicon-*.yaml"]`), and `lectkit/layout.yaml` names a store's
  standard directories, marking those whose every file must have a format. Two kit patterns
  claiming one file is an error.
- **A project adds to the layout** in `.lectkit/formats.yaml` (`files: [{path, format}]`) for
  files the patterns don't cover. The map is layered like any file, identified by `path`, so a
  higher tier can map a file it adds but can't change a lower tier's mapping. It can't give a
  file a different format from the one the kit's pattern names, and a format the kit has no
  schema for is an error.
- **A schema is written when something needs it**: a tier adds to the format, or a renderer or
  other engine reads it (project custodian, 2026-11-08). Files without one stay listed by
  `check_formats.py` until then.
- **A file nothing claims is refused.** `compose_layers.py` exits 1 for it, and
  `check_formats.py --store DIR` lists every file in a formatted directory that no format
  claims. There is no fallback to joining on `id`; that rule is now only for code that
  composes a document without a schema.

### Field schemas (decided, not yet built)

*Project custodian's rulings, 2026-11-08, from a grilling round.* Schemas grow from layering
rules into field descriptions, so that engines (rendering, scoring, checking, practice) and
classification screening work from them. Until this is built, the "Structure isn't
material" rule in the audience-database section stays in force.

- **Ownership.** The kit ships the standard formats. A project, and each tier within it,
  may add fields and enumeration values in its own store (`.lectkit/schemas/<format>.yaml`),
  composed add-only over the kit's. Nobody may change what a declared field is. A value
  declared only in a restricted tier's layer never appears below it.
- **Field kinds.** identifier, reference, enumeration, language-form, and free text as the
  fallback. Enumerations are open: extensions add values. Language-form marks a spelling
  in the language, so the scan applies term registers to it as a form, and engines can
  find forms without project code.
- **What is material.** Identifiers and references are material and are screened: lexeme
  ids have held restricted terms. A field name the schema declares is structure. An
  enumeration value declared in a schema visible to that tier is structure, and an
  undeclared value is screened. Everything else is material. The three-word rule and
  `.lectkit/structure.yaml` are retired once this is built.
- **References resolve within the audience.** A reference must resolve to a record the
  audience of its own tier can see. One that doesn't resolve fails validation, because it
  may point at material from a more restricted tier.
- **Validation.** The kit validates declared fields strictly: type, required and
  enumeration membership. Undeclared fields are allowed, screened as material, and listed
  by `check_formats.py` so that they get declared.
- **No schema yet.** A file whose format has no schema is screened whole as material.
- **Markdown.** A markdown format's schema describes its frontmatter. The body is free
  text.
- **Order of work.** Schemas are still written as they are needed, with the project
  custodian consulted on each. The first need is the formats behind the single published
  nouns page, the minimum viable product: the lower-tier repositories and lect-kit
  committed and pushed with that one page published. After that, the formats producing
  the most screening noise come first.
- **What the noise is (measured 2026-11-08).** Screening the project's base tier for the
  tier just above it held 21,877 lines. 13 matched items caused all of them, and 12 of the 13
  were field names (`headword`, `gloss`, `lexeme_id`) or field values (`noun`, `confirmed`)
  that the base tier writes itself. Screening it for the next tier up held 23,366 lines, and
  about 25,600 of its hits came from 14 such items. With those set aside, about 175 lines
  were left. About 95 of those matched that tier's term register and about 80 were five-word
  passages it shared with the base tier. The higher tiers do not repeat the base tier's content. They
  reuse its format words.
- **Format words need no grant.** Project custodian's ruling, 2026-11-08. A field name the
  kit's schema declares, or an enumeration value it declares, belongs to lect-kit and not to
  any tier, so no higher tier has to grant it. Everything a tier writes into a field is the
  tier's own material: identifiers, spellings, glosses and prose. Built in
  `lectkit/format_words.py`: a declared field name is format only where it is a key, and a
  declared value only where it is the whole value of a field whose range is that
  enumeration. That holds in every store, on both sides of a scan. The
  hidden tier's format words aren't its material, and a lower store's format words in their
  place are read as `format` and match nothing, whatever a higher tier holds under the same
  spelling (@AC-cross_tier_scan-38). Their words still stand in the file's run of words for
  passages.
- **Settings field names are declared.** A store tells the kit how to build and render in
  settings files: `render/*.yaml`, `render/pages/*.yaml`, the stage settings under
  `.lectkit/`, `paradigm/generation-*.yaml` and `corpus/speakers.yaml`. The kit's code reads
  each field by name, so the names are the kit's. `lectkit/schemas/linkml/settings.yaml`
  declares them, format by format, with the readers a corpus map may name. A test holds the
  list to names the kit's code reads, so it can't take in a store's own words
  (@AC-cross_tier_scan-39). Measured 2026-11-13: with the settings files of a base tier
  new and undeclared, the kit was held on 23,834 lines, and on 12,889 once the names were
  declared. What a store writes under a field is still its material. The values left are
  the store's settings values and page wording (`by: file`, `say: page`), ordinary words
  its glosses share with kit code, and passages its comments share with the kit's own
  descriptions. The store grants those or rewords them. Names only are declared so far:
  this is not yet the field description the rulings above ask for, and the project
  custodian hasn't been consulted on it format by format.
- **lect-kit can't declassify on its own.** Project custodian's ruling, 2026-11-08. Every
  audience build first checks that no format word is material in any tier store on this
  machine. If a tier's term register matches a format word, or a restricted tier writes one
  as an identifier, the build stops. The error names the format word and the tier, and
  never the tier's term. A clash is fixed by renaming the field or value in the kit, or by
  the tier withdrawing its term, and never by narrowing the check
  (`features/cross_tier_scan.feature` @AC-cross_tier_scan-24, -25).
- **The higher tier grants everything else.** Project custodian's ruling, 2026-11-08. It is
  for the higher tier to decide which parts of its data are restricted, and to give a lower
  tier permission to publish a part, even a single word. A higher tier that names an
  identifier defined in a lower tier still needs a recorded grant before the lower tier's
  uses of that identifier pass. The grant goes in the higher tier's store.
- **Who records a grant.** Project custodian's ruling, 2026-11-08. An agent working in the
  higher tier's checkout drafts each grant with its reason. The project custodian approves
  the batch in one ask, with each item shown by tier and count, and only then is it
  recorded under his name.
- **Where a grant lives.** Project custodian's ruling, 2026-11-09. A grant is recorded only
  in the granting (higher) tier's store, and names only a tier below it. The lower tier
  never records its own grant. If it has to record anything, it records only the hash and
  the fact of the grant: a review keeps the reviewed line's hash and the matched items as
  digests under the granting tier's own key. Every scan reads a tier's grants from that
  tier's store and applies them only to that tier's material. A grant or review that names
  a tier the file's tier does not see, or names that tier itself, stops the scan
  (`features/cross_tier_scan.feature` @AC-cross_tier_scan-27). Checked 2026-11-09: every
  grant in every store names only lower tiers, and none of these files holds text from a
  tier above the one it sits in.
- **Grants are plain lists, and are screened.** Project custodian's rulings, 2026-11-09. A
  grant file maps each lower tier to the list of items released to it, and nothing else; a
  review file maps each lower tier to its reviewed lines' hashes. Who approved a grant and
  when is the granting tier's commit, whose message the hook screens. The batch shape
  (reason, approver, date per batch) is retired: its metadata was prose that the screen then
  had to clear below. The files are the tier's material like any other.
- **A text is granted only where the higher tier grants it.** Project custodian's ruling,
  2026-11-09. A grant to one tier releases nothing to the tiers beside or below it. What a tier grants holds
  every tier below the grantee until it is granted there too. A grant to a tier does hold for
  the tiers that see it (@AC-cross_tier_scan-28).
- **Tier names are explicit grants.** Project custodian's ruling, 2026-11-09. A tier's name
  is its material like anything else it writes. It reaches a lower tier only by that tier's
  grant (@AC-cross_tier_scan-26). The automatic exemption for registered names, built
  2026-11-08, is withdrawn. Lower tiers avoid writing a higher tier's name where the
  sentence doesn't need it. lect-kit's schemas name no project's tiers, and a
  classification is any tier of the project's register.
- **Everything a gendered tier holds is material.** Project custodian's ruling, 2026-11-09.
  The two gendered tiers are screened against in full, research notes included; there is no
  declared-register shortcut. Their noise is cut by what they hold and how they word it, never
  by screening less.
- **A first-pass filter stays inside its tier.** Project custodian's ruling, 2026-11-09. A
  Bloom filter may speed a screen, built with the tier's own secret key and cached by store
  state. It never leaves the tier: an unkeyed filter would let anyone test guessed words.
- **One shared English list.** Project custodian's rulings, 2026-11-09 and 2026-11-29.
  lect-kit keeps one list of ordinary English and code words. A tier grants it in one line.
  The build refuses a list that any tier's term register matches.
- **Gendered tiers hold only what screening needs.** Project custodian's rulings, 2026-11-09.
  The two gendered tiers keep the term register and paradigm layer rows; their research notes
  live in the project's own restricted folders. They write no project boilerplate: a ruling
  is a structured field, not a sentence. The project custodian approves changes to the English list
  for every tier, the gendered tiers included, since the build guarantees no entry matches a
  term register.
- **How the screening-only scope is kept.** The register marks such a tier `scope:
  screening`. Its pre-commit hook refuses a comment, a prose field in a term entry (anything
  beyond the keys matching needs) or a note file, naming the file and line but never its text
  (`lectkit/screening_scope.py`, @AC-cross_tier_scan-33). The prose moved out on 2026-11-10 is
  kept in the project's restricted folder for that tier.
- **A held commit says why it is held.** Each verdict counts its held lines by kind of match
  (value, token, passage, term), and the hook prints the counts, so the screen's own noise
  stays visible (@AC-proposal_scan-15).
- **Noise first.** Project custodian's ruling, 2026-11-09: the English list and the gendered
  tiers' noise come before speed and tooling.
- **Every tier may name itself.** Project custodian's ruling, 2026-11-09. A tier's own id
  and name are in the register every tier reads, so a line in a tier that names that tier
  is never held for it, whichever higher tier also writes the name
  (@AC-cross_tier_scan-30). Naming a *higher* tier still needs that tier's grant.
- **A higher tier never restates; everything it writes is its material.** Project
  custodian's ruling, 2026-11-10. It replaces the rule that a value a higher layer only
  restates from below keeps the lower tier, which let a commit make a higher tier's value
  its own by writing it into the same file (shown on test stores; the build judged "below"
  from the tree being proposed). Now:
  - Everything a higher tier's layer writes is that tier's material, the identifiers it uses
    to attach to a lower record included. A lower tier may use such an identifier only once
    the higher tier has released it, like any of that tier's material.
  - **The lower tier holding it is no grant.** Project custodian's ruling, 2026-11-13:
    "Identifiers held as material by the higher tier need to be granted by that tier. The
    lower tier can't claim it", and "the lower tier already holding the material is not a
    grant." A rule that credited such an identifier to the lower store once it had committed
    the record was built on 2026-11-13 and withdrawn the same day: it let the lower tier's
    own history act as a grant, so the higher tier was no longer in control of its grants
    (@AC-proposal_scan-16).
  - **An attaching identifier is used, then released back** (built: `lectkit/attached.py`,
    `scripts/attached_identifiers.py`, `features/attached_identifiers.feature`). Project
    custodian's ruling, 2026-11-14: "Use the identifier then release it back to the lower
    tier. We're avoiding repeating content that we already agree is general at a higher
    tier. Identifiers that have a general and a restricted meaning are different since
    there is higher tier content present. We don't try to evade the classification
    system. We use the identifier and we release it back without releasing the restricted
    sense or content."
    - **How.** The higher tier keeps writing the lower record's identifier to attach to it,
      and releases that identifier to the lower tier as an ordinary item in its own
      `.lectkit/accepted_matches.yaml`. A person reads every item first. The kit never
      writes the release.
    - **The design that attached by a code is withdrawn.** A proposal of 2026-11-13 had a
      higher layer name a lower record by a digest of its identifier, so the identifier was
      never repeated (`design_layer_attachment.md`, now deleted). Attaching by a code would
      evade the classification system, so there are no digests and no numeric ids.
    - **The command lists the candidates.** `attached_identifiers.py --register REG --tier
      T` reads T's store and the stores of the tiers T sees, and writes nothing unless
      `--out` names a file, under the rule for scan reports. A layered file is a YAML file
      T holds at a path a lower store also holds, which a kit format or the composed
      project format map claims; a shared path no format claims is listed as `[UNREAD]`
      and not read as a layer. Each layered file is composed for T. A record of a keyed
      list in T's own layer is **attached** when the composition says a lower tier added
      it, and it is listed under the lowest tier whose layer wrote it, with the file, the
      list and the line in T's file. A record that joins through `replaces` is listed by
      the old identifier T writes. A record T itself adds is **added**: higher-tier
      content is present, so it is listed apart and is never a candidate. A list that
      stacks by value has no identifiers and contributes nothing.
    - **What the flag means.** An attached identifier is flagged, and kept out of the
      proposed release, when releasing its words would release more than the join. Words
      are compared as the scan compares a released item to a match (`scan.load_accepted`):
      NFC, case-folded, the runs of letters and digits joined by one space, so hyphens,
      punctuation and letter case don't count. "Also occurs" means those words are the
      *whole* of something else T writes as its material: a value, an identifier, a
      mapping key or a comment in any of T's YAML files (read as the audience database
      reads T's material, so format words, short values of T's structure fields, a term
      register's rules, the files T lists as not its material and its grant, review and
      draft files don't count), other than the identifier of a record that itself
      attaches; a whole line of one of T's other text files; or text that a rule of T's
      term registers matches. The identifier of a record T adds elsewhere counts, and so
      does a field that only refers to the lower record: the kit can't yet tell a
      reference from content ("Field schemas"). Words that stand inside a longer value
      don't count, since a release clears its own words and never the longer value. An
      identifier is also flagged when it can't be a release item: it begins or ends with
      a hyphen, or begins `lexeme:`. Each flag gives its reason and, where there is one,
      the file and line of the other place.
    - **Released, and never screened.** An attached identifier whose words T has already
      released to the holding tier, or to a tier that tier sees, is marked released and
      left out of the proposal. A `lexeme:<id>` release doesn't count: it releases forms,
      not the identifier. An identifier the scan never screens (numbers only, a single
      letter, under 3 characters) needs no release and is listed as such.
    - **Output.** The report gives a count line per lower tier and per file, then the
      lists. `--yaml` prints only the proposed release in the shape of an accepted-matches
      file: each lower tier with the sorted identifiers that are neither released nor
      flagged. Exit 0; 1 on an error, which names a tier and a file and never content; 2
      when a lower store is absent, because an attached identifier may then be missing or
      listed as added.
    - **Limits.** Markdown is compared by whole lines only, not by paragraph, frontmatter
      value or data block. A flag is a prompt for a person, and no flag is not a
      clearance: the person approving the release still reads every item.
  - File formats combine information so that a higher layer never has to restate what a
    lower tier holds. A format that makes a layer restate a value is a defect in the format.
  - Lower-tier information found inside a higher layer is re-judged through a
    classification review, never settled by which history held it first.
- **A proposal is always screened as a whole tree.** Project custodian's ruling, 2026-11-10.
  Speed comes from how the screen matches, never from screening only what changed.
- **Single letters aren't tokens.** Project custodian's ruling, 2026-11-10. A run of
  single letters is never a token match (@AC-cross_tier_scan-34): a phoneme pair such as
  "n i" in a tier's material otherwise held code like `index(b"\n", i)`. A whole value
  equal to the pair is still a match.
- **Hashes and date-times are format.** Project custodian's rulings, 2026-11-10.
  A line is matched only after its hashes (7 to 64 hex characters with a digit and a
  letter), ISO dates and date-times, and git timestamps are taken out of it
  (`scan.mask_formats`, @AC-cross_tier_scan-35): they can't carry anyone's material, and a
  list of hashes could never be kept in lect-kit. Entries, and so reviews, still key on the
  line as written.
- **The ruling-citation formula is format.** Project custodian's ruling, 2026-11-30. The
  words "project custodian's ruling" or "rulings" are masked the same way as a date
  (@AC-cross_tier_scan-67). A citation says who decided something and is nobody's language
  or knowledge. Granting each new citation's neighbouring words one at a time could never
  keep up. The words either side of the formula stay apart, and are screened as usual.
- **One English list, and English only.** Project custodian's rulings, 2026-11-29: lect-kit
  must not contain any project's language material, and that requirement comes before a
  publish. The shared list is `lectkit/lists/english.txt`, one list with no versions, and
  every tier grants it as `list:english`. It holds ordinary English and code words. The
  English words that make up tier names are ordinary English and are on it. Names of people,
  sources and files, other lects' names and a project's classification or ruling wording are
  not English and are not granted as a list. Where the kit needs such a line, the line is
  rewritten so it doesn't.
- **A passage never runs across a table's cell borders.** Project custodian's ruling,
  2026-11-10 (@AC-cross_tier_scan-36). Five words joined across neighbouring cells aren't
  text anyone wrote: a variety cell beside a speaker cell held an ordinary speaker citation
  in a lower tier. Both the material's passages and the
  lower line's run of words break at each `|`; five words inside one cell still match.
- **A commit's message and author lines are screened at commit** (@AC-commit_hooks-21).
  The pre-commit hook can't see them, so they were first screened at push; a commit-msg
  hook now screens them with the staged tree before the commit is made.
- **Matching libraries are allowed, pinned and offline.** Project custodian's ruling,
  2026-11-10. The screen may use compiled multi-pattern matchers (such as `ahocorasick_rs`
  and `hyperscan`), installed at exact versions with file hashes, under a test that it makes
  no network connection.
- **Lexicons share one format.** Project custodian's ruling, 2026-11-08. The neighbour-lect
  word lists (`paradigm/lects/*/lexicon.yaml`) move to the same lexicon schema as the project's
  main lexicon.

## Builds are per audience

A build is run for one audience, meaning one tier and the tiers it sees. It loads only
those tiers' corpus and paradigm, and writes everything to a store for that audience:
database, tables, practice items, search index and measures. Each audience gets its own
copy, and builds never share one.

**The general-build test:** building the open tier with every restricted store absent
must give exactly the same result as building it with them present. A difference means
something restricted is leaking into the general build. The test runs on every build.

## Results take the tier of their inputs

A generated cell's tier combines its lexeme's tier with the tiers of every rule that
built it. A constructed sentence's tier combines its words, its frame and its
construction. In practice:

- A form built from a restricted lexeme is restricted, even if every rule is general.
- A general lexeme built with a restricted suffix is restricted.
- A sentence with one restricted word is restricted.
- A count over restricted material is restricted. A general measure counts general
  material only.

When inputs come from two tiers closed to each other, no audience can see the result.
The kit reports that and doesn't build it.

## Checking outputs for leaks

Besides the general-build test:

- Each audience's outputs are checked against the restricted-term registers of the tiers
  that audience can't see. The registers are read at run time from the community's
  stores. Hits are reported by file and line, never by the matched text.
- A spelling that matches both a general and a restricted lexeme is flagged for a person
  to decide. The kit doesn't guess which one is meant.

### Audience database (built: `lectkit/audience_db.py`, `scripts/build_audience_db.py`)

A term register only finds material that names a restricted thing. It misses material
that describes one, and material copied from a tier's own records. So each audience builds
a database of **everything it can see**, with the tier of every value, and its leak scanner
queries that.

- **One audience, one database.** It's built from the audience's own store and every store
  its `sees` list names. A store in that list that's absent stops the build, because the
  database would then wrongly show material held below as if it weren't.
- **Two views of each file:**
  - `source_value`: every scalar, mapping key, comment, fence and line of every file in every
    store read, with the store's tier, the file's relative path and the line number. This
    is what a scanner reports against.
  - `model_value`: every value, key and id as the composed model holds it (`Layered
    files`), with the tier that added it and the line where that tier's file writes it. Layered YAML files are composed. (A value a higher tier
    only restates was credited to its lower tier; that rule is withdrawn, see "What a leak
    looks like".) Other text files are layered too, line by line and
    paragraph by paragraph: copies at one path are one file, lowest tier first, and a line
    a lower copy already holds keeps that lower tier. Paragraphs let a passage that wraps
    across lines still match.
    Comments are read outside the spans of scalars, so a `#` inside a quoted or block
    scalar isn't taken for one.
  - `model_passage` holds every run of 5 consecutive normalised words in a model value,
    so a copied or lightly edited passage still matches.
  - An HTML character code (`&nbsp;`, `&eacute;`, `&#233;`) is read as the character it
    stands for, in every value, passage and line a rule reads, on both sides of the
    screen. A code is a way of writing a character and no word of its own: spacing codes
    between glosses were being counted as words of a shared passage, and a word written
    with a code for a letter wasn't found. Only a code closed by its semicolon is read.
    (@AC-cross_tier_scan-65; project custodian's direction, 2026-11-18.)
- **A file's name is a line of the file.** Every file read from a store, media included,
  has one more source row: kind `file name`, at **line 0**, holding the file's path in the
  store with the extension dropped and each underscore read as a space (`/`, `-` and `.`
  already break words wherever they're written). So a lower store's file and folder names
  are screened like its lines: a hidden value inside a name, a term from a term register,
  a passage of five words in one name. A name is its own run of words, and no passage runs
  from it into the file's first line. A text file's name is never its tier's model
  material: tiers keep layered files at the same path by design. (`audience_db.name_text`,
  @AC-audience_db-33, @AC-cross_tier_scan-55 and -59.)
- **A picture is screened by its name and its description.** *Project custodian's ruling,
  2026-11-14:* a picture is read by its file name and by the description recorded in the
  picture file's own metadata, and a picture with no description is rejected by the screen.
  `lectkit/image_text.py` reads the description without decoding the picture: a JPEG's EXIF
  ImageDescription field, or a PNG's `Description` text chunk. The description is the
  picture's one line (line 1): source where the store is screened, and that tier's material
  where the store is hidden, exactly as a line of a text file is. A picture that carries
  none, and a picture of a kind whose metadata the kit doesn't read, is recorded in
  `undescribed_picture`, and in a store being screened it is a finding at line 0, kind
  `undescribed picture`, for every tier hidden from that store. No release and no review
  clears it: only a description written into the file does. The description is what the
  screen sees of the picture, so it has to say everything the picture shows; one written
  to leave something out evades the screen, and that is the describer's fault, not
  something the kit can detect. (@AC-audience_db-38, @AC-cross_tier_scan-60.)
- **A media file is screened by its name.** *Project custodian's ruling, 2026-11-14:* a
  store may hold media files, and each is presumed to hold what its file name says, so it
  is screened by the screening of its name. Its bytes are never read as text (a picture's
  metadata is read for its description, above; its picture data never is). An image,
  audio or video file (`MEDIA_SUFFIXES`, one list with the media manifest's audio types,
  @AC-audience_db-35) is counted and recorded in `skipped_file` as before, and:
  - in a store being screened, its name is the source row above, so a finding names the
    file at line 0;
  - in a higher tier's store, its names are that tier's model material, kind `file name`:
    each folder's name and the file's own (extension dropped, underscores as spaces) is
    one item, held once per tier. An item is looked for as a hidden value is: whole, as a
    run of up to 4 words inside a lower line or a lower file's name, and by five-word
    passage. A top-level folder the kit's layout declares (`lectkit/layout.yaml`, such as
    `media`) is the kit's word and isn't material. A media file the tier lists in
    `.lectkit/not_material.txt` adds none (@AC-audience_db-34, @AC-cross_tier_scan-56).
  - **A folder two tiers both use is the higher tier's item** until that tier releases it
    to the lower one with one grant, like a field name both write. A lower tier can't
    release it.
  - **Releases are unchanged.** A grant or review clears a name's words exactly as it
    clears the same words in a line (@AC-cross_tier_scan-58).
  - **The limit: a name that says nothing.** Number runs and single letters are never
    screened, in a name as anywhere, and a name that is a hash or a date is taken out as a
    format. A clip named only by a number is therefore screened only through what the
    media manifest says it says (`media/manifest.yaml`, its `text` and `gloss`), which is
    YAML and screened like any other file (@AC-cross_tier_scan-57). A clip with such a
    name and no manifest row is not screened at all.
  - **The presumption isn't checked.** Nothing listens to a clip or looks at an image, so
    a file whose content isn't what its name says passes. That is a person's review.
- **Corpus documents are read by their format.** (`lectkit/corpus_format.py`,
  @AC-audience_db-42.) A store's corpus map and speakers file say how its corpus
  documents are written, and those marks are format, as a field name is a YAML file's.
  In a markdown file under `corpus/`, a tier's material is what its lines say once that
  format is taken out. The map and the speakers file are the ones the tier reads,
  composed from its own store and the stores below it.
  - **What is format:** the lines that open and close the project section; inside it, the
    heading of a table the map names (a table the map names as `unread`, one the project
    keeps and the kit reads nothing from, included: @AC-corpus_stage-61; project
    custodian's direction, 2026-11-19), the header cells that are columns the map names, and
    the cells of the column that names a row's unit; the text that opens an analysis block,
    the names of its fields the map names, and the line naming its unit; and by the reader
    the map gives the file: a unit line's anchor, a speaker attribution whose every name
    the speakers file holds, a caret anchor at a line's end, the header cells a rule's
    `columns` name, a label a rule's `parts` name, a record's translation label and
    analysis heading.
  - **A generated cell.** A script that fills the analysis tables writes the same sentence
    into a cell of every row, with one word of its own filled in. A tier lists such
    sentences in its own `.lectkit/structure.yaml` (`generated_cells`), each with
    `{name}` at a place a word is filled in and three words or more beside its places.
    In a row of the section's tables in that tier's own corpus documents, a cell that is
    the sentence whole is held as what is filled in: the fixed words are format, and the
    word filled in stays material. A cell that differs by a word, or holds anything more,
    is material in full, and so is the sentence anywhere but such a cell. A tier declares
    for its own files only: no lower store's list is read for it (@AC-audience_db-44).
    *Project custodian's direction, 2026-11-16.* A place written `{name...}` takes one
    word or more where `{name}` takes one run without a space. The rule is the same: the
    cell must be the sentence whole, only its fixed words are format, and every word a
    place takes stays the tier's material and is screened (@AC-audience_db-47). *Project
    custodian's direction, 2026-11-29.*
  - **What is not:** everything else. What a unit says, its translation, every other cell of
    the project's analysis and every line no rule describes stay material in full. Only what
    the map or the speakers file declares is taken out, so a map that can't be read takes
    out nothing.
  - **How a line is held.** A line that is only format is no material. A table row is
    held as its remaining cells. Any other line is held as it is written, so a copy of
    the whole line is still found, and its five-word passages are cut from what it says.
    A line with format in it is a unit or a row of its own and joins no paragraph.
  - **The lower store is read as before.** Its lines are matched as written, and a term
    register's rules apply to every line whole.
  - Kept material depends on those two files in every store the tier reads, so they are
    part of its key (@AC-audience_db-43).
  *Project custodian's direction, 2026-11-16, under schemas before grants.*
- **A tier's kit folder is its material, in every database.** A store's `.lectkit/` folder
  (kit settings, grants, reviews, drafts) is read like any other folder, the audience's own
  included, so a tier's material is the same whichever audience's database holds it. Two
  things in it are never read into the audience's own database and are never any tier's
  material: the scan key (`.lectkit/scan_key`, a secret), and the reports folder
  (`.lectkit/reports/`), where a scan writes what it found about the stores below. A lower
  store's reports folder is still read and screened as its source, so it can't hide
  anything (@AC-audience_db-11). *Project custodian's ruling, 2026-11-13; see
  "Cross-tier scan", "A tier's material is the same in every screen".*
- **Store digests.** The database records a digest of every file it read from each store,
  by path and content, so a later step can tell when a store has changed. A media file is
  in it by path and bytes (hashed, never read as text), so renaming a clip makes the
  database stale and changes the key a screen keeps the tier's material under
  (@AC-audience_db-36).
- **Text without letters or digits isn't material.** A line or value with no letter or
  digit in it (a frontmatter fence, a table rule, a code fence) carries no knowledge, so
  it's read as source but never becomes model material.
- **Every row keeps its classification.** Every table has a `tier` column and every row
  carries a tier: a source row its store's, a model row the tier that added it, a passage
  the tier of the value it was cut from, a skipped file its store's. The database's own
  description (format, audience, tiers read) carries the lowest tier read, and the
  database as a whole is classified as its audience. A row whose tier the audience doesn't
  read, a table without a `tier` column, or a passage whose tier differs from its value's
  fails the build, and fails again whenever the database is opened.
- **Normalised text** (NFC, case-folded, whitespace collapsed) sits beside the original,
  so lookups don't depend on spelling case or Unicode form.
- **Keys.** Every mapping key is recorded at the tier that added it, because in a
  free-form mapping a key can be content.
- **What a leak looks like, for the scanner.** A value in a store of tier L that equals
  (or shares a passage with) model material added by a tier L can't see is a candidate
  leak. Everything a higher tier's own file writes is its material, whatever a lower copy
  of the file holds, identifiers included (the ruling "A higher tier never restates"). The
  rule that a restated value kept its lower tier is withdrawn, and the build still applies it
  until it is rebuilt. An ordinary word that both tiers hold on their own does match, and a person
  decides it, as with any spelling shared by an open and a restricted lexeme.
- **A tier decides what isn't its material.** Every file a tier holds is its material by
  default, untracked files that aren't ignored included. The tier itself lists the
  exceptions, files such as its README, agent notes and `.gitignore`, as `.gitignore`-style
  patterns in its own store (`.lectkit/not_material.txt`). Patterns name whole files or
  folders, never parts of a file. A bare name such as `README.md` matches at any depth;
  write `/README.md` for only the top-level file. Negation, character classes,
  backslashes and `#` after the start of a line are errors, because a misread pattern
  can hide material. The guard reads the list as staged, not as it is on disk. The list is part of the store's digest, since changing
  it changes the database, but isn't material itself. It applies to the tier's own files
  only. A lower store listing exclusions changes nothing about how it's screened: every
  file in a lower store is read as source, so it's screened whole, including its README,
  file names ("A file's name is a line of the file") and commit messages. Only a higher
  tier decides what of its own may be looked for below.
- **Structure isn't material.** A tier lists, in its own store
  (`.lectkit/structure.yaml`, as `{fields: [...]}`), the fields whose values are structure
  rather than knowledge: enumerations and bookkeeping such as a status, a type, a tag list
  or a generated-by stamp. In the tier's YAML files, a value directly under a listed field
  (or in a list directly under it) isn't model material if it is 3 words or fewer; a longer
  value is content whatever its field. In the tier's markdown, a listed field's lines in a
  closed frontmatter block (`---` to `---` at the top) aren't model material; an unclosed
  fence isn't frontmatter. The list is digested, like the
  exclusion list, and isn't material itself.
- **A declared heading is format.** A store's documents share section headings that its
  format gives every one of them. The store lists those lines, as written, in the same
  file (`headings: [...]`). A line of its markdown that is exactly one of them isn't model
  material. The list is exact and never a pattern: a heading a tier invents is content,
  and a pattern would clear it. So a higher tier's layer of a guide, which repeats the
  headings of the sections it adds to, holds no lower line by doing so.
- **A declared body field is format.** Some documents set out an entry's bookkeeping in
  the body: a `field: value` line for each entry of a list, or a line of bold labels
  (`**Part name:** value`). A higher tier's layer that adds entries writes the same lines,
  and their values are the same few words in every entry, so they held every lower entry
  that shared one. The store lists those fields in the same file (`body_fields: [...]`).
  In its markdown, outside frontmatter and data blocks, a line from the margin that is only
  declared fields and their values isn't model material where every value is 3 words or
  fewer: one `field: value`, or one or more bold labels each with its value, a label
  naming the field its words spell in lower case with `_` for each space. A longer value
  is content and so is its line, as are a line with a label that isn't declared and an
  indented line. `fields` and `body_fields` are separate lists: neither clears what the
  other covers. As with every list here, only the tier that holds the material decides,
  and a lower store's list changes nothing about how it is screened.
  (`audience_db.body_structure_line`, @AC-audience_db-46, @AC-cross_tier_scan-66; project
  custodian's decision, 2026-11-27: releasing such values one by one would argue they are
  general because they are ordinary.)
- **Where a layer places its units is a join field.** In the frontmatter of a corpus
  document, the anchors under `layer: follows` and `layer: precedes` (*Layered documents
  across tiers*) aren't model material. The fills under `layer: fills` always are, and so is every line of the
  layer's body, the added unit's own anchor with it.
- **A syllable display spells whole words.** A store may write a line that shows a
  sentence's words broken into syllables. It declares the display in the same file
  (`syllable_displays: [{opens, syllable, word}]`: the words such a line opens with, the
  mark between the syllables of a word and the mark between words). In the store's
  markdown, a line that opens that way is read with each word's syllables joined, as
  source and as material alike, so a syllable of a longer word never stands as a word and
  a one-syllable word still does. A store that declares none is read as written. (Project
  custodian's ruling, 2026-11-14: a word is released or held as the word it is, not as
  the syllables a display breaks it into.)
- **A markdown file is read by its shape.** *Project custodian's ruling, 2026-11-14:* the
  rule stands as built, with a block's short values looked for inside lower lines as a
  YAML file's are. Where that holds a lower tier's lines, the higher tier releases the
  value: "a higher tier releases to a lower tier. A lower tier can't release itself."
  Where a store's
  markdown file (`.md`, `.markdown`) holds frontmatter or a data block as
  `lectkit/guides.py` defines them, the database reads it by that shape, in every tier's
  copy alike, hidden or lower. Frontmatter is a `---` line at the top closed by another,
  holding a YAML mapping. A data block is a fenced block whose opening fence names a kind,
  closed by a bare fence, holding a YAML mapping or list
  (`audience_db.markdown_shapes`, @AC-audience_db-28 to -32, @AC-cross_tier_scan-50 to -54).
  - **Values.** Each value is read as a YAML file's is: kept as source under its field at
    its file line, and model material of the tier that wrote it. A value the kit's schemas
    fix for its field is format, and a value of 3 words or fewer under a field the tier
    lists in `.lectkit/structure.yaml` isn't model material, exactly as in a YAML file. A
    comment inside is read as a YAML comment.
  - **Keys.** Each key is kept as source at its file line, as a key, or as format where the
    kit's schemas declare the name. A key of frontmatter or a block is never model
    material: the fields of a block are its format. So a hidden note's `speaker:` holds no
    lower key, and no lower line that only shares the key.
  - **Fence lines.** The opening line with its kind and the closing line are structure:
    kept as source (kind `fence`), never model material, and never part of a passage.
  - **Passages.** A passage is cut within one value. A block's words don't join the file's
    run of words, on either side: no passage runs from one value into the next, from a key
    into its value, or between the prose and a block, and the prose before and after a
    block are separate runs.
  - **What stays prose.** A fence with no kind is code. A block or frontmatter that is
    never closed, isn't valid YAML (a repeated key included), or holds neither a mapping
    nor a list is read as lines of prose, fence lines included, as before. So are section
    headings, and every file that isn't markdown. The kit declares no block kinds and no
    headings (they are each store's own words), so any fence with a kind is a block and a
    heading is a line.
  - **Frontmatter keeps its structure rule.** A listed structure field's line in closed
    frontmatter isn't model material whatever its length, as before; its nested values
    follow the 3-word rule.
  - **Nothing here is a grant.** The same reading applies to both sides. A hidden tier's
    values are still its material, and hold a lower value or line that equals them, a
    lower line that names a short one (`token`), and a five-word passage from inside one,
    until that tier releases them. Term registers apply to a lower block's keys, values
    and fence lines as to any row. Prose outside blocks is read as before.
  - **What it gives up.** A hidden tier's word written as a block or frontmatter key is no
    longer looked for below, except by a term register. A line of a hidden tier's prose is
    no longer matched whole against a line inside a lower block (it is matched against the
    value, and by passage). A term pattern written to span a key and its value no longer
    matches there. A review recorded against a line that is now read as a key and a value
    no longer covers it, since the reviewed text is now the key and the value.
- **Term registers are rules.** In a tier's term registers (`terms`), the terms, variants
  and patterns aren't screened as text, since a regular expression read as words is noise.
  The scan applies them as rules against every row of the lower store, reporting a `term`
  match. A register's keys are its format and aren't material either. Everything else in
  a register (labels, notes) stays material, since a label often names or glosses the
  restricted thing.
- **The screen follows a tier's own recorded exceptions.** A higher tier owns its
  classification decisions, and the screen carries them out as the register records them
  (`lectkit/denylist.py`).
  - An entry's own names, its `id` and its `register_name`, are terms of the entry,
    matched as whole words under the entry's options as its variants are. They aren't
    read as material, and neither is a value that names another entry by its id. A name
    with no letter in it names nothing. In an entry restricted in one case only, a name
    that is another case of one of the entry's own terms or variants is that term and no
    second rule, so a lowercase id doesn't undo the exception the tier recorded.
  - `case_sensitive: true`: the entry's terms match only in the case the register writes.
  - `enforced: false`: the tier lists the entry and blocks nothing by it. None of its
    terms is a rule.
- **An allowed use.** A line that an entry's exception lets through (a case-restricted
  name written in another case; any term of an entry that isn't enforced) is an *allowed
  use*: a finding of its own kind, `use`, beside whatever else the line matches. The
  screen can't tell which sense a word carries, so an exception carries a duty: wherever
  the restricted sense is written, in any tier, it is written as the register restricts
  it, or the screen can't see it.
  - **Where it already stands, nothing holds it.** A scan of a store counts the allowed
    uses no review covers and lists them by file and line on request
    (`scan_tiers.py --uses`), for the tier's agents to read each once.
  - **A new one holds the commit.** In a commit screen, an allowed use on a line the
    commit adds (a line the file's last committed copy lacks, the name or path of a file
    the last commit lacks, anything in a changed file that isn't text, or the commit's own
    message) is held, by file and line, until the tier that owns the term has read it.
  - **Who reads it.** An agent acting for that tier reads the line. Where it uses the
    ordinary sense, the agent records a review in that tier's store
    (`review_finding.py --by agent:<name>`; several ids in one call, checked together
    before any is written, @AC-scan_review-18), and the commit proceeds. Where it uses the
    restricted sense, the line is written as the register restricts it, classed or
    removed. This is the one review an agent may record: every other finding is reviewed
    by a person. (Project custodian's ruling, 2026-11-16.)
- **Excluded files are guarded.** An excluded file isn't looked for in lower stores. So a
  tier's pre-commit refuses a commit in which an excluded file holds a term from the
  tier's own term registers (`terms`), naming the file and line only. That catches a
  named restricted term, not a description. Anything a tier needs protected belongs in
  its material, not in an excluded file.
- **What a store holds.** In a store that is a git checkout of its own, the store's files
  are the ones git tracks plus new ones it doesn't ignore. Ignored files, such as editor
  folders, caches and build output, aren't part of it. Elsewhere every file is read.
- **Files.** A symbolic link anywhere in a store stops the build, and so does a YAML file
  with more than one document. An alias is read as its anchor's content, recorded once,
  at the anchor's line. A file that isn't UTF-8
  text stops it too, unless it's an image, audio or video file, which is counted and
  its bytes left out ("A media file is screened by its name"). A YAML file that doesn't parse or doesn't compose stops it. Errors name the
  store and file, never its content.
- **The database holds readable restricted text.** It's as restricted as the most
  restricted tier it holds, and it's ephemeral: it's built on request into a path
  outside every store in the register and outside any git working tree, written to a temporary file and moved into place
  only when complete, and never committed, backed up or copied.

### Cross-tier scan (built: `lectkit/scan.py`, `scripts/scan_tiers.py`)

The scan runs inside a higher tier, on that audience's database, and checks every lower
store in it for material that store's readers mustn't see.

- **For each store of tier L** in the database, the hidden tiers are the ones the
  database holds that L doesn't see. Hidden material is every model value, key and id
  those tiers added (at least 3 characters) and every five-word passage cut from it. A
  YAML file in L's store is read by its keys, scalars and comments, a markdown file's
  frontmatter and data blocks by their fences, keys, values and comments ("A markdown file
  is read by its shape"), and anything else by its lines. A line **matches** when:
  - its whole text equals hidden material (`value`);
  - a run of up to 4 words in it equals a hidden value, key or id from structured data,
    such as an id inside a sentence (`token`). Prose lines and paragraphs aren't looked for
    inside other lines, because the words of a heading or a note aren't lexical items.
    They match whole or by passage. **A value written as one word is found only where its
    parts are written joined.** A mark inside a word (a dot, a hyphen, an apostrophe) is
    part of how the word is spelt, and reading it as a space made one word match any two
    neighbouring words that end and begin the same way. So where a tier writes a value
    with no space between two of its parts, a line holds it only where no space stands
    between those parts in the line either, whatever mark joins them. A value the tier
    writes with a space is found spaced or joined, as before. This is for values only: an
    id, a key and a file's name are labels, where a hyphen or a dot often stands for the
    space a label can't hold, so they are found spaced too. Each tier is judged by its own
    writings of the item. A whole-line match and a passage are unchanged
    (@AC-cross_tier_scan-64; project custodian's direction, 2026-11-16. He ruled on
    2026-11-17 that it holds for every mark and not the dot alone); or
  - a five-word passage equals a hidden one, counting words across line ends, so a
    passage that wraps still matches. The finding is on the line where the passage
    starts (`passage`).

  A file's name is matched the same way, as line 0 of the file, and a hidden media file's
  names are among the items looked for ("A file's name is a line of the file", "A media
  file is screened by its name"). A finding at line 0 is about the name.
- **Structure isn't a copy of a line of prose.** In L's YAML files, a mapping key of 3 words
  or fewer, and a value that short written under a field the hidden tier lists as structure
  (`.lectkit/structure.yaml`), match whole only what the hidden tier holds as structured
  data: a value, key or id. A line of the hidden tier's notes that happens to be the same
  word or two (a heading, a one-word list item) isn't a lexical item, and a key isn't L's
  copy of it. Measured 2026-11-13: 64 of 71 lines held in a base tier's new settings files
  were keys and short values matched against one-word lines of a higher tier's notes, 46 of
  them one key. The hidden tier's own list decides which fields count; L's list still
  changes nothing. Everything else about a key or a structure value is screened as before:
  it matches a hidden value, key or id whole or inside a line, a term from a term register,
  and a passage. The same words as a line of L's prose, as a longer key, or under a field
  the hidden tier doesn't list, still match the hidden line
  (`features/cross_tier_scan.feature` @AC-cross_tier_scan-37).
- **No exemptions are inferred.** Field names a hidden tier's new records share with the
  stores below (`senses`, `gloss`) match like anything else until a person accepts them.
  An exemption worked out from the lower store would let that store exempt a leaked term
  just by using it.
- **One finding per line.** A finding gives the tier and store, the file, the line, the
  kinds of match, and every hidden tier matched, most restrictive first. It never gives
  the text, from either side.
- **Every holder decides.** When more than one hidden tier holds a matched text, each is
  named and each decides for its own items. One spelling can carry a different meaning at
  each tier, so no tier decides for another.
- **Decisions live with the material they're about.** A match against tier X's material
  is X's decision, and every scanner above X can read X's store. So accepted matches and
  reviews are kept in X's own store, and every scan honours them. A finding is cleared
  when every tier whose material it matched has cleared it.
- **A release holds in every screen of the tier it names.** Said in plain words, since it
  follows from the two rules above: what tier X releases of its own material to a lower
  tier L (an item or a shared list in X's `.lectkit/accepted_matches.yaml` under L) applies
  in every screen of L, whichever tier the screen is for, wherever X's material is hidden
  from L. A release never covers another tier's material: a line that X's and Y's material
  both hold is cleared only when X and Y have each released it, and a draft
  (`proposed_grants.yaml`) releases nothing in any screen (@AC-proposal_scan-20 to
  @AC-proposal_scan-23). Checked 2026-11-13: the scan reads each hidden tier's accepted
  matches from that tier's own store in every screen (`scan.scan`, `deciding`), so this
  already held.
- **A tier's material is the same in every screen.** *Project custodian's ruling,
  2026-11-13: ".lectkit is material, but the grants may need to be left out of that".* X's `.lectkit/` folder is X's material in a screen for X as
  in every screen above X (@AC-proposal_scan-24), except its scan key and its
  `.lectkit/reports/` folder, which are no tier's material. Before 2026-11-13 the screening
  tier's own `.lectkit/` was left out of its database, so in a screen for X, X's kit
  settings, grants and drafts weren't X's material, while in every screen above X they
  were. X never saw those lines held, so it never decided them, and every higher screen
  held them as X's undecided material. Measured 2026-11-13 on the kit's own working tree:
  screened for the base project tier, 982 lines held; screened for the tier above it,
  2,246, of which 1,264 were held only by the base tier's kit settings files. A tier's kit
  setting that isn't material is that tier's own decision, by release or in its
  `not_material.txt`, as for any file. A tier's grant, review and draft files are the
  exception: see the next rule.
- **Granting never needs a further grant.** Project custodian's ruling, 2026-11-13:
  ".lectkit is material, but the grants may need to be left out of that ... make sure we
  have a process of granting that itself doesn't require new grants under normal
  circumstances." A tier's `accepted_matches.yaml`, `reviewed_findings.yaml` and
  `proposed_grants.yaml` are never its model material, in its own screen or any screen
  above it: a granted item is released text, not held text. Before this ruling they were
  its material (ruling of 2026-11-09), so an item a tier released to one lower tier then
  held every line of another lower tier that used it, and needed a further grant. They are
  still read as source where the store is the lower one, so a lower tier's grant list can't
  carry a higher tier's word down. Granting an item creates no finding in any screen
  (@AC-proposal_scan-25).
- **The tier a grant file lists under is its format.** *Follows from the project
  custodian's ruling of 2026-11-13 that a tier's grant, review and draft files are never
  its material.* In a tier's accepted matches, reviews and drafts, a
  top-level key that names a tier of the register is the format's own word, as a field
  name the kit declares is, and matches nothing; every tier reads the register. The items
  listed under it, and any other key, are read as source; none of the file is the tier's
  material (see the rule above)
  (@AC-cross_tier_scan-48). Without this, the lower tier named in one tier's grant file
  held every lower store whose own grant file names that tier.
- **No bound-looking items.** Project custodian's ruling, 2026-11-13. Items are compared
  by their words, so an item written with a leading or trailing hyphen (`stemA-`, `-sfx`)
  would be read as the bare word and release the free word too. Such an item is an error
  naming the file and line, in accepted matches, draft grants and shared lists, and in a
  set handed to the scan (@AC-cross_tier_scan-40). A hyphen inside an item is ordinary.
- **Releasing a lexeme's forms.** Project custodian's ruling, 2026-11-13; built in
  `lectkit/lexeme_forms.py` and `scan.py`. An item `lexeme:<id>` in a tier's accepted
  matches releases the forms of one lexeme without the free word of the same spelling. It
  is valid in draft grants and in a set handed to the scan too; with no id, or with a space,
  it is an error naming the file and line, and one that ends with a hyphen is refused like
  any other item. It releases no words of its own (@AC-cross_tier_scan-45).
  - **Whole word, by the matching key.** The release clears a value or token match of the
    releasing tier's material where every place the matched item stands on the line is a
    whole written word that is a form the composed paradigm builds for that lexeme. A
    written word is letters and digits with the orthographies' own segment and break
    markers inside it. It is compared by `lectkit.matching.form_key` under the orthography
    the form was built in, so segment markers, the break marker and letter case don't
    count. Where a written word ends in the suffix of a text file the kit reads (`.md`,
    `.yaml`), it names a file: the word ends where the suffix begins, though an
    orthography may use the dot as a marker (@AC-cross_tier_scan-63). Never a prefix or a part: the free word, the word with a suffix the lexeme
    doesn't take, a longer word, and a form that stands across two words are cleared only
    if they are themselves forms of the lexeme (@AC-cross_tier_scan-41).
  - **Built inside the scan.** The forms come from the stores the scan is reading: the
    lower tree under screen and the layers of the tiers above it, run through the model and
    cells stages into a scratch database (`knowledge/spec_build.md`, "Two kinds of
    script") for the released lexemes and for every lexeme whose record a hidden tier adds.
    No store's built database is read. A form's row, its alternants and listed variants
    count; what a rule would build outside its scope does not.
  - **Minus what another hidden lexeme builds.** A form that is also a form of another
    lexeme whose record a tier hidden from the lower store adds stays held, under any of
    the orthographies. A form shared with a lexeme of the lower store's own is released
    (@AC-cross_tier_scan-42).
  - **Nothing else on the line.** A term from a term register, a passage, and any other
    item on the line hold it as before, and a release clears only matches against the
    material of the tier that wrote it (@AC-cross_tier_scan-43). A tier can release only a
    lexeme it reads, and only forms built from tiers it reads.
  - **It fails closed.** A lexeme the paradigm doesn't hold, one that builds no form, and
    a paradigm that can't be generated or composed release nothing. The scan report lists
    each such release as the tier, the line of the item in that tier's accepted matches and
    a reason code (`unknown`, `formless`, `ungenerated`), `scan_tiers.py` prints one
    `[UNAPPLIED]` line for each, and a verdict carries the same three fields, which the
    hook prints as a `[NOTE]`. The item is named by its line and never by its text or its
    forms, since a lexeme's id is the releasing tier's material and a verdict crosses down
    (@AC-cross_tier_scan-44).
  - **Kept by what it was built from.** The built forms are kept in the screening tier's
    material cache under a key made from the content of every paradigm file the model
    stage read (`paradigm/**/*.yaml` and the format map of each store read), the tiers'
    order, the released ids, a generator version and the kit's own code. Never a commit or
    a time. A differing key builds them again (@AC-proposal_scan-19). Measured 2026-11-13
    on a base tier screened for the tier two above it: one release covered 102 forms with 1
    left out as a collision, and added 2.8 s to a screen cold and 0.1 s warm.
- **A draft is not a grant.** `.lectkit/proposed_grants.yaml` holds drafts awaiting the
  project custodian's approval. No scan or screen reads it. An item releases only once it
  is in the granting tier's `.lectkit/accepted_matches.yaml` under the lower tier.
- **Accepted matches.** A person decides once that an item of tier X's material is shared
  with a lower tier, not leaked to it. The decision is kept in X's store, in
  `.lectkit/accepted_matches.yaml`, as a list of `{text, tier, reason, by, at}`, where
  `text` is the matched item and `tier` is the lower tier whose stores it covers.
- **Kit folders.** Every store's `.lectkit/` is read, scanned and digested like any other
  folder, so it can't hide material, and it is its tier's material in every screen. Only
  the scanning tier's scan key and its `.lectkit/reports/` folder are left out of its
  database, and no tier's scan key or reports are material. A tier's grants, reviews and
  drafts are never its material, in any screen (project custodian's ruling, 2026-11-13,
  replacing that of 2026-11-09); they are read as source, so a lower store's grant list is
  still screened for higher tiers' words. The scan key isn't part of any digest; recording a
  decision changes the digest of the store it is written in, so a database that reads that
  store is built again. Scans read decisions straight from the files. Accepted findings are still counted and are listed
  with `--show-accepted`.
- **Reviewed findings.** When a person reviews a finding from the report and decides the
  lower entry is fine, `review_finding.py` saves that decision, by the finding's id, in
  the store of each tier whose material it matched (`.lectkit/reviewed_findings.yaml`).
  It records the lower tier, the file, a digest of the lower text the finding covers
  (every line, for a passage that spans lines), which copy of that text in the file it
  is, digests of that tier's matched items keyed with that tier's key, the reason, the
  person (`by: human:...`) and the time. A later scan clears that finding while all of
  these are unchanged, even if the entry moves to another line. The finding comes back
  for review in any of these cases:
  - the lower text changes, including a later line of a passage;
  - it matches a different hidden item;
  - a matched item moves to another tier;
  - the line is copied again.
  The same text in another file isn't covered.
- **Ids and review digests are keyed.** They're computed with a secret kept in the
  tier's own store (`.lectkit/scan_key`, as hex text), made on first use and never read
  into that tier's own database. A finding's id uses the scanning tier's key, and a
  review's digests use the key of the tier whose material matched. Tiers above can read a
  key, as they can read the rest of its store. Without the key, someone holding a report
  couldn't confirm a guess at hidden text by recomputing an id. A review file and key are
  as restricted as the store that holds them. A review row written below the scanning
  tier leaves out the finding's id. Its readers still learn that someone above them
  reviewed that entry.
- **What a review proves.** `by: human:...` records who is responsible. It doesn't
  authenticate them: anything that can write a store could add a review to it. The
  guarantee is who can write that store.
- **Fresh or refused.** The database records a digest of every store it read. The scan
  recomputes them and refuses to run if any store has changed since the build.
- **Where the report goes.** The report is printed, or written under the scanning tier's
  own `.lectkit/reports/` folder (which its database doesn't read and which is no tier's
  material, so the report can't make it stale or match anything) or outside every store. It is never written into a lower store, never committed
  there, and never pasted into a lower repository's pull request or issue.
- **Exit codes.** 0 means no unaccepted findings, 1 means findings, and 3 means the scan
  couldn't run (a stale database, or a bad accept file).
- **What it can't see.** Material written fresh in the lower store, which doesn't copy
  anything the higher tier holds, can't match. A scan that passes found nothing it was
  given to look for. It isn't a clearance.

### Proposal scan (built: `lectkit/proposal.py`, `scripts/scan_proposal.py`, `scripts/screen_for_tier.py`)

Before a commit lands in a store of tier L, every higher tier present on the machine
screens what L would hold after the commit.

- **The proposal is the whole staged tree**, not the diff: the tree `git write-tree`
  names, and every path in it, since file and folder names are published too (each file's name
  is line 0 of that file; the runner also lists every path in `.lectkit-paths`, which is
  screened as one more file, so a held name is reported at both). A leak already committed is caught with the new one, and everything a verdict
  mentions is part of what's proposed. The tree is exported **by name, blob by blob from
  the object store**, to a temporary folder outside every store, then scanned and
  deleted. Index flags (skip-worktree, sparse checkout), filters, encodings and
  line-ending settings therefore can't change what's scanned. The index can't change
  between naming the tree and exporting it, either. A symbolic link or a submodule in the
  tree stops the scan.
- **A screen reads only what can decide it** (`lectkit/material_cache.py`,
  @AC-proposal_scan-17). Since a higher tier never restates, each tier's material depends
  on its own store alone. A screen for tier T therefore reads every line of the proposed
  tree, and the material of the tiers hidden from L, and nothing else: the material of
  tiers L sees can't make a line of L a leak. T keeps that material in its own git folder
  between screens, under a key made from every input it's computed from (each tier's
  files, kit settings, the register, lect-kit's own code, schemas and lists, and the
  Python and Unicode versions). A copy whose key differs is worked out again, so none is
  ever stale. The proposal is still screened whole, and matching is never kept.
- **Higher tiers are every tier whose `sees` list names L.** For each one whose store is
  on the machine, a separate process (`screen_for_tier.py`) builds that tier's audience
  database in a temporary folder, with L's store replaced by the export, scans L's store
  only, and deletes the database. Tiers closed to each other are never screened in one
  process. A higher tier whose store is absent, or isn't a checkout of its own (an empty
  folder at that path, say), is a **gap**, reported by name, never a pass. Hooks run locally, by someone who holds the classified material they need, so a
  gap blocks: no evidence is written.
- **What crosses back is a verdict, filtered.** The runner accepts only
  `{screened_for, outcome, basis, by, at, tree, locations, causes, unapplied}` from each
  process, and drops anything else. `causes` counts held lines by kind of match, and
  `unapplied` lists lexeme releases that released nothing, each as a tier of the register,
  a line and a reason code. `outcome` is `hold` or `no_match`. A pattern scan can't clear anything,
  so there's no `clear` (see "What crosses back" below). On `hold`, `locations` lists
  file and line in L's proposed tree, with nothing else, so the answer stays scoped to
  the proposal and adds no higher-tier material. A location must be a path in the
  proposed tree and a line from 1, or line 0 for the file's name (@AC-proposal_scan-26).
- **Evidence.** When every higher tier returns `no_match`, the runner writes an evidence record into L's git directory
  (`.git/lectkit/evidence/<tree>.json`), which is never committed. It holds the tree, the
  tiers screened, a digest of the register, a digest of each screened higher
  store and the time. The commit hooks (next) recompute the digests, so evidence goes
  stale when the register or a higher store changes.
- **What evidence proves.** It's an unsigned file that anything running as the same user
  could write. It shows that the scan ran. It doesn't stop someone who means to get round
  it, and the hooks treat it that way.
- **Process isolation, and its limits.** Each screen runs as its own Python process,
  started with `-E` so environment variables can't redirect it. (`-I` would also drop
  user site-packages, where the kit's dependencies may be installed.) Its temporary
  database lives in the system temporary folder and is deleted when the screen ends.
  Deletion is best effort: a killed screen can leave one behind, readable by the same
  user.
- **Exit codes.** 0 means every higher tier returned `no_match`. 1 means a hold. 2 means a
  higher tier wasn't screened. 3 means the scan couldn't run.

### Commit and push hooks (built: `lectkit/hooks.py`, `scripts/lectkit_hook.py`, `scripts/install_hooks.py`)

Hooks run locally, in each store's own checkout, and never on a server. Whoever runs them
holds the classified stores they need.

- **pre-commit** first refuses a commit that puts a registered term into a file the tier
  excludes from its material (above). Then it passes at once in a store whose tier no
  other tier sees (nothing there
  can be hidden from a tier above it). Otherwise it refuses unless there is current
  evidence for the staged tree. If there
  isn't, it runs the proposal scan, which writes evidence on a clean result, and then
  checks again. Another process can still change the index after the hook returns and
  before git writes the commit; the push hook screens every commit again, so that
  can't reach a remote.
- **Current evidence** for a tree means all of the following:
  - a record exists for that tree;
  - it names every higher tier, no more and no fewer;
  - the register's digest is unchanged;
  - each higher store is present, is a checkout of its own, and still has the digest
    recorded.
  A higher tier that adds material after the scan makes the evidence stale, and the
  tree is screened again.
- **pre-push** screens every commit being pushed that the remote doesn't already have,
  not just the last one. What the remote has is asked of the remote itself, not read
  from local tracking refs, which can be stale. If the remote can't be asked, every
  commit back to the root is screened. Each commit is screened afresh: its whole tree,
  plus the whole commit object as one more file. That covers the message, the author
  and committer names, embedded tag messages and signatures, decoded with the commit's
  own encoding. An annotated tag's whole object is screened the same way. All of these
  are published with the push. An update git sends that the hook can't read refuses.
  Any hold, gap or failure refuses the push. A store whose tier has `remote: none`
  refuses every push. A store no tier sits above has nothing to screen against, so it
  pushes as it commits (`features/commit_hooks.feature` @AC-commit_hooks-22).
- **Installing.** `install_hooks.py` writes both hooks into a store's checkout. Each
  names the register, the store's tier and the kit by absolute path. It won't replace a
  hook it didn't write unless told to.
- **Limits.** A hook is a local check. These skip it:
  - `--no-verify`;
  - a `core.hooksPath` set elsewhere;
  - pushing from a clone without the hooks.

  It keeps an honest mistake from leaving a machine. It doesn't stop someone set on
  getting round it. In a linked worktree the checkout isn't the registered store, so
  every commit there is refused.

## Screening open material: containment

Checking whether material is safe for an open audience needs knowledge the open
audience mustn't have, so the check is done by someone or something allowed to see the
restricted tier. The design keeps that knowledge from flowing back out with the answer.

### Roles

- **Screener for tier T:** a person, or a process acting for one, allowed to see tier T.
  It reads material bound for an audience that can't see T and decides whether any of it
  belongs in T.
- **One screener per closed tier.** If tiers A and B are closed to each other, A's
  screener and B's screener are separate. They never share a person's notes, a process,
  a store or an agent context. Open material is screened by each in turn.
- **Requester:** whoever wants the material screened. Usually works in the open tier and
  never sees the screener's working.

### What crosses back (the verdict)

A verdict is the only thing that leaves the screener, and its shape is fixed:

| Field | Values |
|---|---|
| `target` | The record or span screened (ID or file and line range) |
| `outcome` | `clear`, `hold`, or `refer` |
| `screened_for` | Tier ID |
| `by` | `human:<role>` or `agent:<model>` acting for a named human role |
| `at` | ISO 8601 datetime with offset |
| `basis` | `read` or `pattern-scan` |

- `hold` means "don't publish this to the open audience". `refer` means "a person with
  authority for this tier needs to look".
- No free text, no matched term, no suggested rewording, no reason beyond the outcome.
  Even "this word is a problem" tells the requester which word. The verdict says the
  span, not the word.
- A `pattern-scan` verdict can only `hold` or `refer`. Only a `read` verdict by a person
  can `clear` (`PRINCIPLES.md` §4: unread is not general).
- The screener's reasoning, notes and the term it matched stay in tier T's store, linked
  to the verdict ID.

The verdict still says something: that a span matters to tier T. Communities accept that
small disclosure. To keep it small, verdicts give spans rather than words, and a
requester can't run the screener over and over to narrow one span down (rate-limit
repeat screens of the same target and refer them to a person).

### Fixing held material

The requester doesn't learn why a span was held, so the screener's side does the fixing:

1. The screener, or a person in tier T, proposes a replacement for the held span.
2. The replacement is itself screened before it goes back.
3. Only the replacement and a new verdict cross back. The original reason stays in T.

Where no clean replacement exists, the span is removed from the open build. The open
record is never edited to hint at what was there.

### Human-only

- The community names screeners for each tier, as people it trusts. Each closed tier
  has its own.
- Requests go through a queue the requester can write to and screeners can read, holding
  targets only.
- Screeners read the target in their own space, against their own registers and
  knowledge, and record the verdict in the fixed shape. Notes go in their tier's store.
- Verdicts go back through the queue. A requester sees verdicts and nothing else.
- Every change to the target after a `clear` needs a fresh screen.

### Machine-assisted

The same flow, with a process doing the first pass for a human screener.

- **The screening process runs inside tier T.** It runs where T's material lives, with
  read access to T's registers, under the processing-location rules for T
  (`knowledge/spec_icip.md`, `knowledge/spec_ai.md`). An AI screener is only allowed
  where the community has allowed AI for T.
- **One context, one tier.** A screening agent starts fresh for each tier, loads only
  that tier's registers and the target, and is discarded after. It never carries a
  session into open work or into another tier. Open-tier agents never load a restricted
  register.
- **Egress filter.** Everything the screening process returns passes through a filter
  that accepts only verdict records in the fixed shape. Any other output, including free
  text, is dropped and logged in T. The filter also re-checks each outgoing record
  against T's register and refuses one that contains a registered term.
- **Pattern scan first, reading second.** A deterministic scan against T's register
  gives `hold` or `refer`. An agent's reading can add `hold` or `refer`. Neither can
  `clear` on its own. A human screener reviews and only a person's `read` verdict clears.
- **Logs stay in T.** What was screened, by what, and what it matched is logged in T's
  store only.

### Checks

- A **verdict schema check** at the egress filter (above).
- A **leak check** on every open build against every closed tier's register, run inside
  each tier the same way, returning verdicts only.
- A **separation check** on config: no screener, process or store serves two tiers that
  are closed to each other.

## Layered documents across tiers (partly built: `lectkit/corpus_fills.py`, `features/corpus_layers.feature`)

Most documents mix tiers. A document is therefore not stored whole in any one place.
Each piece of it lives in the lowest tier it belongs to, and a reader's view is
assembled by a build, the same way paradigm layers compose (*A paradigm split by tier*).
Nothing is ever moved to a lower tier, so no step ever lowers a tier, and *Results take
the tier of their inputs* holds without exception.

Two principles govern it. A higher tier can extend any lower tier's file, so content a
lower tier doesn't keep is kept and rendered by the tier it belongs to. And a line that is
needed below, because grammar can only be taught from it, may be written there with a
redaction or a substitute.

### What is built

- **Units a lower tier leaves out.** The lower document simply doesn't hold the unit, and
  says nothing about it. The higher tier's file at the same path holds the unit, written
  as the document's own units are, and its frontmatter says where it goes:
  `layer: {follows: {anchor: the anchor it comes after}}`. A unit with no place goes by
  its own time where the corpus map says how an anchor gives a recording and a time, so
  a layer on a timed transcript repeats no anchor of the lower document. Failing that it
  comes straight after the layer's unit before it, and the layer's first such unit opens
  the document. A unit that sat first under one of the document's headings can't be told
  from its time, so a layer may name the unit it comes straight before instead
  (`layer: {precedes: {anchor: anchor}}`); it then reads under that unit's heading.
  Anchors are never renumbered. A layer can't write a unit the document has.
- **Prose a lower tier leaves out, in a document with no units.** Some documents are read
  as prose and hold no unit (a chapter of a written work). The lower document doesn't
  hold the passage and says nothing about it. The higher tier's file at the same path
  holds the passage under the section it belongs to, as a guide layer does, naming the
  section's heading by its code ("What a layer repeats"), and names no place inside the
  section: nothing is built from the order of prose
  within a section, and no anchor is minted in the lower text to carry one. A higher
  audience reads the section's lower text and then the layer's. If a build ever needs
  the passage at its place in the run of the text, that is designed then.
- **What a layer repeats.** A layer doesn't write a lower tier's heading again: a
  heading is the lower tier's text, and a higher tier restates none of it. A guide layer
  or a document layer names the heading it adds under by the heading's code, on a line
  of its own: the section mark `§` and the code, with or without markdown's `#`s before
  it. The code is the first 12 hexadecimal digits of the SHA-256 of the heading's name,
  its whitespace runs made single spaces (`lectkit/heading_refs.py`). Whoever composes
  the layer finds the heading the code names in the document under it, a lower layer's
  own headings included, and reads the layer's line as that heading. A code that names
  no heading there stops the build. (@AC-guide_layers-6, @AC-corpus_layers-9; project
  custodian's direction, 2026-11-18. Until then a layer copied the heading and the
  higher tier released it back as an attaching identifier.) A document layer still
  A table's header row is the lower tier's text as a heading is. A document layer that
  adds rows to a lower table names the header row by the code of the whole header line,
  on a line of its own where the header would stand, and writes its own rule row and
  rows under it. The corpus stage reads the line as the header row, so the layer's rows
  are read by the lower document's columns. A header row is a row a rule row follows; a
  code of any other row names nothing. When the layer's file is screened by itself, the
  rows straight under such a line are material in full, and none is taken for a header.
  (@AC-corpus_layers-10, @AC-audience_db-45; project custodian's direction, 2026-11-19.)
  A document layer still
  repeats the anchors it names under `follows` and `precedes`. Those, and a heading the
  tier declares in its structure file, are format and hold no lower line (*Audience
  database*, "A declared heading is format").
- **Headings.** A layer is read by itself, so its units know only the headings it
  writes. A unit under a heading the layer opens keeps it until a heading of the document
  comes between; any other takes the document's heading in force where it is put, so a
  layer repeats no lower heading. The document's own units keep their headings for every
  audience, a heading only a layer holds included: it isn't put over them.
- **Gaps a lower tier shows.** A stretch written with a redaction or a substitute is
  marked in the lower document's text. The store's corpus map says how
  (`gaps: {mark}`, a pattern with the groups `id` and `shown`). A reader who can't see
  the fill reads what the mark shows. The higher tier's file gives what was there:
  `layer: {fills: {id: text}}`. So a fill holds only the withheld words and repeats
  nothing of the lower line.
- **Tiers.** There is one document row, of the lowest tier. An added unit takes its
  layer's tier, with its words and its citation. A unit that holds a fill takes the
  lowest tier whose fills make it what the audience reads.
- **A stand-in is evidence for nothing.** In a build that can't fill a gap, a word the
  gap shows has the token status `stand-in`, in that unit only. The unit's other words,
  and the same word said elsewhere, are evidence as before.
- **A layer's frontmatter holds `layer` and nothing else.** The document's own
  frontmatter is used to read the layer's units.

Not built: a gap inside a layer's own unit is never filled (it shows what its mark
shows); a higher tier's analysis of a unit it fills; building a substitute's form from
the paradigm; masking audio and covering image regions; the fingerprint of each view;
one marker enforced across a project. The rest of this section is the design those wait
on.

### Base and fills

- The **base** of a document lives in the lowest tier any part of it belongs to. It holds
  the document as that tier's readers may see it, with a **gap** wherever something is
  withheld.
- A gap has an ID, an anchor, and a kind: `span` (a passage) or `word` (one token).
- A **fill** lives in the store of the tier the gap's content belongs to, keyed to the
  gap's ID. It holds everything about that content in every layer: the transcription,
  the translation, glosses, the modern-spelling reading, the analysis records, the audio
  stretch and the image region.
- A fill can carry gaps of its own for content that belongs to a tier higher still.
- A document with no part at a lower tier has no base there. It leaves no trace in any
  tier its readers can't see.
- Fills for two tiers that are closed to each other can hang off the same base. No store
  ever holds the whole of such a document, and no audience needs to see it whole.

### Assembling a view

- A build for an audience loads the base and the fills from every store the audience
  sees, and fills each gap it can. It never reads a store the audience doesn't see.
- A gap the audience can't fill shows the project's **marker** (for a span) or the
  **stand-in** (for a word).
- Each store holds a fingerprint of the view its own readers get. The build checks that
  the assembled view matches it.

### What a lower view shows

- **One marker for every withheld span.** It names no tier, gives no reason, and shows
  nothing about the span's length. The community chooses the marker text, and the kit
  checks that a project uses one marker everywhere.
- **Anchors are kept.** A gap keeps its anchor numbers, so it is visible and citations
  around it still resolve. An edit to a base can't move a gap's boundaries, and the
  base's own check enforces this.
- **Every layer has the same gap.** A gap covers all the layers keyed to its anchor. A
  word gap's stand-in also appears in the base's translation and glosses.
- **Audio and images.** The base's audio has a soft masking sound of the same length
  where a gap is, for example faded pink noise and never a tone, so timestamps stay
  aligned. A word gap is masked the same way and never voiced over with the stand-in.
  The fill holds the original stretch. Image gaps are covered with a plain fill colour.

### Stand-ins keep the original's morphology

- A word gap in the base names a stand-in **root**. The surface form is built by applying
  the original token's suffix chain to that root through the paradigm, so case and other
  suffixing come out right. The base records the chain, and the fill records the
  original root.
- The check fails if the paradigm can't build the stand-in with that chain, or if the
  stand-in root belongs to a tier above the base.
- A community can rank the stand-ins it prefers in its tier register: for example, a
  recorded avoidance word first, then a general word of the same class. The kit checks
  that the order is followed, and doesn't choose the stand-in itself.

### Supporting evidence

- A stand-in root is not something anyone said. In a lower view, the token attests its
  suffixes and does not attest the stand-in root.
- A sentence with a word gap can be evidence for the other words in it. In a lower view
  it is never evidence for the stand-in.
- **Analysis is held twice.** The base holds an analysis of the sentence made with the
  stand-in in place, which the lower view tests. The fill's tier holds the analysis made
  with the real word, which its own view tests.
- Measures are taken per view, and figures from different views are never compared.

### Citations

A citation resolves against the citing audience's assembled view. Staged citation text
carries whatever that view shows (filled text, a marker or a stand-in), and the shared
citation display renders a marker and a stand-in visibly. A citation into a gap the
audience can't fill shows only the marker.

### Corrections

A correction is made in the store where the piece lives: base text in the base's tier,
a gap's content in the fill's tier. Because base edits can't move gap boundaries, a base
edit never breaks a fill. A change that needs a boundary moved is made by a reader who
sees both tiers.

### Cutting a document

A document is cut into base and fills when it is ingested, after it has been read in
full. Material that has been read only in part stays unread and isn't cut (*Every record
carries a tier*: unread material is used by no build).

- An agent may make the cut. A second agent, working independently, reviews it before any
  piece is committed to a lower store. A disagreement goes to a person.
- A document the restricted-term scan flags goes to a person, whatever the agents say.
- The leak check and the term scan for each lower tier run on its pieces before commit,
  and a hit blocks the commit. Once a piece is committed, its history can't be cleaned,
  so these checks come first.

### Checks

- **Gap check:** every gap in a base has an ID and an anchor, and every fill names a gap
  that exists.
- **Boundary check:** a base edit leaves every gap's boundaries where they were.
- **Stand-in check:** every word gap's stand-in builds with its recorded suffix chain.
- **Assembly check:** each audience's assembled view matches its store's fingerprint, and
  assembling twice gives identical files.
- **Isolation check:** a store holds no fill for a tier other than its own.

## Storage

A community may keep each tier in a separate place, such as its own repository with its
own access rules. The kit takes a path for each tier from the project's configuration
and reads only what the audience may see. It never writes one tier's material into
another tier's store, and never merges stores. How material moves between tiers is up
to the community's own process.

## Not decided yet

- The queue format for screening requests and verdicts, and where it lives.
- How many repeat screens of one target are allowed before it goes to a person.

- Descriptors for Local Contexts BC Labels and Notices, and for other schemes communities ask for.

- How a restricted tier refers to a general record without the general store holding
  any trace of the reference.
- Whether unread material should get a build of its own, so the people screening it can
  work with the tools.
- How search and the semantic index are split per audience.
- The file formats for gaps and fills, and their schemas in `lectkit/schemas/`.
- Whether a lower tier may ask for a gap to be reviewed, for example to restore a span,
  and how that request reaches the tier above without carrying anything back down.
