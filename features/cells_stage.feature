Feature: Generating every predicted form from the model tables
  As someone publishing a lect's record
  I want every form the model predicts built from the model tables, each with the rule steps that built it
  So that a wrong form traces to the rule that made it, and the join can ask the corpus about each cell

  Carries out knowledge/spec_build.md ("Stages and their tables", the cells row),
  knowledge/spec_workflow.md, "2. Paradigm", and knowledge/spec_classification.md,
  "Results take the tier of their inputs". The stage reads the tables the model stage wrote
  and no paradigm file. Everything a language decides is data: the engine holds no word,
  shape, slot name or class. A cell is keyed by lexeme, slot and lect. Examples use abstract
  fixture stores (tier ids fx-*, lect ids fx1 and fx2, labels such as stemA and sfx-1).

  # --- one derivation, three spellings -------------------------------------------------

  @AC-cells_stage-1
  Scenario: A slot with one shape builds a cell for each lexeme of its word class
    Given lect fx1 with a nominal lexeme whose headword is taba and a slot s-one for nominals whose shape is ku
    When the store is built
    Then form holds the lexeme, slot s-one and lect fx1 with surface tabaku, segmented taba-ku, a matching key and the store's tier
    And form_step holds one step for it: rule s-one#0 with shape ku

  @AC-cells_stage-2
  Scenario: The matching key is the one the corpus stage computes
    Given a built cell with surface tabaku in a lect whose orthography has those graphemes
    Then its key equals what the kit's matcher gives for the written form tabaku under that orthography
    And a surface holding a letter outside the orthography has no key

  @AC-cells_stage-3
  Scenario: The break marker keeps apart two parts whose boundary letters would read as one grapheme
    Given an orthography with the consonant grapheme ng and the break marker "."
    And a stem ending in n that takes a shape beginning with g
    When the store is built
    Then the surface has the break marker between them
    And the segmented form has the segment marker there and no break marker
    And two vowels meeting at a boundary get no break marker when the paradigm limits it to consonants

  @AC-cells_stage-4
  Scenario: A headword's own segment markers are boundaries of the stem
    Given a lexeme whose headword is written with a segment marker inside it
    When the store is built
    Then the surface drops the marker, with the break marker where the letters around it would read as one grapheme
    And the segmented form keeps it

  # --- conditioned shapes ---------------------------------------------------------------

  @AC-cells_stage-5
  Scenario: The first matching row of a slot gives the shape
    Given a slot whose rows are conditioned on the stem's final grapheme, on vowel or consonant, on the lexeme's class, on a feature, on the count of syllables and on how the stem ends
    When the store is built
    Then each lexeme takes the shape of the first row whose every condition it meets
    And the step names the row by its place in the slot

  @AC-cells_stage-6
  Scenario: A row can take graphemes off the stem or rewrite it
    Given a row that drops one grapheme and a row that rewrites the stem by a pattern
    When the store is built
    Then the surface is built on the changed stem
    And the segmented form spells the surface once its markers are removed

  @AC-cells_stage-7
  Scenario: A slot no row of which matches gives an empty cell, and a row that says none gives no cell
    Given a slot with no row for a lexeme, and a slot whose first matching row says there is no such form
    When the store is built
    Then the first slot's cell is in form with no surface
    And the second slot has no row in form for that lexeme

  # --- stacking -------------------------------------------------------------------------

  @AC-cells_stage-8
  Scenario: A slot that follows another is built on that slot's form
    Given slot s-two that says it follows slot s-one
    When the store is built
    Then form holds a cell named s-one+s-two, built on the form of s-one
    And its steps are the step of s-one and then the step of s-two
    And a slot that only follows others has no cell on the bare stem

  @AC-cells_stage-9
  Scenario: A bound slot has no cell of its own and still hosts what follows it
    Given a bound slot s-bound and a slot that follows it
    When the store is built
    Then no cell is named s-bound alone
    And the stacked cell is built

  @AC-cells_stage-10
  Scenario: A row conditioned on what it follows, and a rule that moves the stem to another class
    Given a slot whose row applies only after slot s-one, and a slot that yields class classB
    When the store is built
    Then the row applies in the stacked cell and not on the bare stem
    And a slot that follows the class-changing slot takes the shape classB gives it

  # --- listed tables and templates ------------------------------------------------------

  @AC-cells_stage-11
  Scenario: A closed table is listed, not built
    Given a slot that holds a table of two cells with their forms, one of them empty
    When the store is built
    Then form holds one listed cell for each, under a host named for the lect and the table
    And the empty one has no surface

  @AC-cells_stage-12
  Scenario: A template builds each word through its ordered positions
    Given a template for nominals with an optional position, a required position and a position that repeats
    When the store is built
    Then form holds a cell for every path that fills the required position with at most one overt suffix
    And no cell stops before the required position
    And each cell carries the template's name

  @AC-cells_stage-13
  Scenario: The cells of a closed table enter a template as hosts
    Given a template that lists a closed table as hosts from a named position
    When the store is built
    Then each filled cell of the table hosts the slots of that position and later ones
    And a row conditioned on a feature of the table applies to those hosts

  @AC-cells_stage-14
  Scenario: A cell built two ways is one cell
    Given a slot that both the slot list and a template build for the same word
    When the store is built
    Then form holds the cell once

  # --- tiers ----------------------------------------------------------------------------

  @AC-cells_stage-15
  Scenario: A cell takes the combined tier of its lexeme and of every rule that built it
    Given an audience that reads tiers fx-open and fx-inner, a lexeme in fx-open and a slot added in fx-inner
    When the audience's database is built
    Then the cell built by that slot carries tier fx-inner
    And a cell built from fx-open inputs alone carries fx-open

  @AC-cells_stage-16
  Scenario: A cell whose inputs are closed to each other is not built, and is counted
    Given an audience that reads tiers fx-a and fx-b, which are closed to each other, with a lexeme in fx-a and a slot in fx-b
    When the audience's database is built
    Then no form row holds that cell
    And cells_summary counts it under closed

  @AC-cells_stage-17
  Scenario: The stage reads tables and no paradigm file
    Given a built model whose paradigm files are then removed
    When the cells stage runs on those tables
    Then it builds the same cells

  # --- the rule tables of a paradigm ----------------------------------------------------

  @AC-cells_stage-18
  Scenario: A paradigm file names its lexemes, its lects and its slot table
    Given a generation file for paradigm fx-verbs that takes the lexemes of one register whose part of speech matches a pattern, the lects whose register row carries a named value, and one slot table
    When the store is built
    Then every such lexeme has one cell for each slot of the table in each of those lects
    And a lexeme of another part of speech has none

  @AC-cells_stage-19
  Scenario: Class, subtype and stem come from the headword's ending
    Given class rows that give class classA to a headword ending in -ta, with the subtype read from the last vowel of the stem
    When the store is built
    Then the stem is the headword without the ending
    And a slot part that names a cell of the class table takes the shape of that class and subtype's row
    And the step's environment names the class and subtype
    And a headword that matches no class row has every cell empty

  @AC-cells_stage-20
  Scenario: A slot is an ordered list of parts
    Given a slot whose parts name a cell of the lexeme's class row and then a value of a flat record
    When the store is built
    Then the form is the stem and the two shapes in order
    And the two steps carry the rule names the paradigm file gives each namespace

  @AC-cells_stage-21
  Scenario: A part can read a fixed class row, for a suffix that derives a stem of that class
    Given a namespace that always reads the row of classB, subtype b
    When a slot's second part names a cell in that namespace
    Then the shape is classB's, whatever the lexeme's own class
    And the step's environment is the one the namespace states

  @AC-cells_stage-22
  Scenario: A row about one lexeme overrides its class row
    Given a lexeme-rules row for one headword that overrides a cell of the class table
    When the store is built
    Then that lexeme's cells use the override, with the environment the paradigm file gives
    And a namespace that reads a fixed class row ignores it
    And other lexemes are unchanged

  @AC-cells_stage-23
  Scenario: A slot needs the part that defines it
    Given a slot that requires a cell its class row doesn't have
    When the store is built
    Then the cell is empty
    And scope_candidate holds what the slot would build with each shape the cell has in other class rows

  @AC-cells_stage-24
  Scenario: A cell spelt like a named rival cell yields to it
    Given a slot that says it is distinct from an earlier slot, and a lexeme for which both build the same form
    When the store is built
    Then the later cell is empty

  @AC-cells_stage-25
  Scenario: A computed part chooses its shape from the part it follows
    Given a function part whose rows test the shape of the part named in its brackets
    When the store is built
    Then the shape is the first matching row's, and the step's environment names the shape it followed

  @AC-cells_stage-26
  Scenario: A stem mode changes the stem before the first suffix
    Given a slot whose stem mode names a class cell, and a class row whose value there is a mode the paradigm file defines as a rewrite
    When the store is built
    Then the form is built on the rewritten stem
    And the mode's step comes first

  @AC-cells_stage-27
  Scenario: A second shape of a cell is an alternant, never a cell
    Given a class row that gives a cell an alternant list of two shapes, and a slot with alternative parts
    When the store is built
    Then form_alternant holds each distinct shape that differs from the cell's own, in order, with its segmented form and key
    And form_step holds each alternant's own steps under its number
    And the number of cells is unchanged

  @AC-cells_stage-28
  Scenario: A headword of several words inflects its last word
    Given a lexeme whose headword is two words
    When the store is built
    Then the first word is carried in front of every form unchanged

  @AC-cells_stage-29
  Scenario: Listed variant spellings are bare cells
    Given a lexeme with two variant spellings
    When the store is built
    Then form holds a listed cell for each, numbered in order, spelt as the variant with its markers removed
    And they have no steps

  @AC-cells_stage-30
  Scenario: A lexeme that is a form of another lexeme has no cells
    Given a lexeme that says it is derived from another, and one whose derivation is marked rejected
    When the store is built
    Then the first has no cells and the second has its own

  @AC-cells_stage-31
  Scenario: The stage counts what it built
    When a store is built
    Then cells_summary holds the number of cells with a form, the number empty, the alternants, the candidates and the cells not built for closed tiers

  # --- stems with a final key, and the operations of a build --------------------------

  @AC-cells_stage-32
  Scenario: A stem's final key chooses its class row, and a lect can read another row
    Given a table of final keys read off a stem's last letters, a class table by final, and a lect that reads row fin-n_x where others read fin-n
    When the store is built
    Then each lect's cell takes the shape of the row it reads, and a row named after another gives what it doesn't state from that one
    And the step's environment names the row the shape came from
    And a stem whose final has no key has every cell empty
    And a part whose shape is the table's no-shape mark leaves the cell empty

  @AC-cells_stage-33
  Scenario: A namespace can change the stem before its shape
    Given a class-table namespace that drops one grapheme where a lect's stem has a named final
    When the store is built
    Then that lect's cell is built on the shortened stem and the other lect's on the whole stem

  @AC-cells_stage-34
  Scenario: A part can be its own shape, and a slot can name a shape set
    Given a namespace whose parts are their own shapes, and a slot that names a shape set with rows conditioned on lect, final and the stem's ending
    When the store is built
    Then a plain slot takes the part's name as its shape, under the rule the namespace gives the slot
    And the slot with the set takes the first row that fits, which may be a fixed shape, a prefix on the part's own shape, or another part's shape
    And a slot naming a set the file doesn't define stops the build

  @AC-cells_stage-35
  Scenario: A slot's own scope withholds it, and lifting scopes shows what it would build
    Given slots scoped by a list of stems, by a list of lexemes and by part of speech, and a slot whose shape is listed by final
    When the store is built
    Then a word outside a scope has the cell empty, and scope_candidate holds the form the slot would build there
    And a final the list doesn't name gives an empty cell with no candidate

  @AC-cells_stage-36
  Scenario: Cells are built from the rows of a section
    Given an operation that reads rows naming a slot and a suffix, scoped to a feature of the lexeme, with one lect built only where the row carries a named value
    When the store is built
    Then a lexeme with the feature has the cell under the name and rule the operation gives
    And the lect the row doesn't qualify has it empty
    And a row scoped to parts of speech or to named hosts applies only to those words

  @AC-cells_stage-37
  Scenario: A kind of word loses groups of cells and takes its own rows
    Given a kind defined by part of speech, an operation that empties two groups for it but keeps one cell, and rows applied to that kind only
    When the store is built
    Then a word of that kind has the emptied cells empty, with candidates for what the rules would build
    And it has the cells its own rows give, and a row that doesn't fit it leaves a cell empty or untouched as the operation says
    And a word that is not of the kind is unchanged
    And an emptying limited by a pattern empties only the cells whose names match

  @AC-cells_stage-38
  Scenario: A continuation stands on a cell already built
    Given continuation rows from one slot to another, some limited to named hosts, to listed stems or to lects, and an ordered list of where the following slot's shape is looked for
    When the store is built
    Then the cell named from-to is the first cell's form and the following slot's shape, chosen by the final of that form
    And its steps are the first cell's and then the following slot's
    And a continuation doesn't stand on an empty cell, on a word outside its hosts, or on a cell a host-limited row froze unless it names the host

  @AC-cells_stage-39
  Scenario: A veto empties a built cell, with its reason, even when scopes are lifted
    Given vetoes for a word that already fills a slot, for a listed lexeme, for one lexeme's slot, and for a bound base
    When the store is built
    Then each vetoed cell is empty and carries the reason with its names filled in
    And a cell that stands on a vetoed cell is empty with the reason that it continues it
    And none of them has a candidate
    And a veto of a cell no rule built leaves no reason

  @AC-cells_stage-40
  Scenario: A word a closed table lists in a cell has its bare form there
    Given a closed table that lists a lexeme in a cell, and an operation that moves the bare form to the table's cell
    When the store is built
    Then the lexeme's bare form is a listed cell under the table's cell name, and its bare cell is empty
    And a cell only the table has exists for that lexeme and no other

  @AC-cells_stage-41
  Scenario: Other shapes of a built cell are alternants
    Given alternant operations for a stem with its end dropped, for the shape another lect's rows give, for a respelt ending, for the end of what a slot stands on, and for a clipped cell
    When the store is built
    Then each cell with a form has those shapes as alternants, once each, with no steps of their own
    And a cell with no form has none

  @AC-cells_stage-42
  Scenario: Another stem of the same word gives alternants of its cells
    Given a word with a second stem named by its row, and a base with a shortened stem
    When the store is built
    Then each cell that comes out different on the other stem has that shape as an alternant
    And the bare cell and listed cells are left alone where the operation says

  @AC-cells_stage-43
  Scenario: A mistake in a generation file stops the build
    Given a slot part that names no namespace, a part that calls no function, a rule value that holds a segment marker, an operation the kit doesn't have, or a row conditioned on something that isn't a condition
    When the store is built
    Then the build stops with an error that names what is wrong

  @AC-cells_stage-44
  Scenario: What a paradigm makes of each lexeme is recorded
    Given a paradigm whose headword endings give a class, a subtype and a stem, and a paradigm whose stems have a final key and no classes
    When the store is built
    Then lexeme_paradigm holds one row for each lexeme and paradigm, with the stem, the class and subtype or the stem's final key, and the kinds of word it is
    And a lexeme that is a form of another lexeme has a row marked as not built
    And a lexeme the paradigm's part-of-speech filter leaves out has no row for it

  @AC-cells_stage-45
  Scenario: A lect's own register is recorded lexeme by lexeme too
    Given a lect with its own inflection file and lexicon
    When the store is built
    Then lexeme_paradigm holds a row for each of its lexemes under the lect's id, with the stem its cells stand on, its class where it has one, and its parts of speech as kinds

  @AC-cells_stage-46
  Scenario: A lexeme another lexeme lists as a variant of itself is folded into it
    Given a generation file that turns on folding and says what is left out when two headwords are compared as one stem
    When a lexeme's headword is listed among another lexeme's variants and the two are one stem by that comparison
    Then the first has no cells and its lexeme_paradigm row is marked as not built
    And a listed variant that is another stem keeps its cells
    And two lexemes that list each other both keep their cells
    And with no such setting every lexeme keeps its cells

  @AC-cells_stage-47
  Scenario: A generation file composes under layering
    Given a store whose generation files use every kind of operation, and a higher tier whose file of the same path adds a shape set
    When the higher tier's audience is built
    Then the build composes the two and the cells are those of the lower tier alone
    And no key of a generation file is one the layering reserves

  @AC-cells_stage-48
  Scenario: A build asked for some lexemes builds only their cells
    Given a store with a lect's own inflection file and a paradigm's generation file
    When the model and cells stages are run for two chosen lexeme ids
    Then form, form_step, form_alternant and lexeme_paradigm hold rows for those lexemes only, and no cell of a closed table
    And each of their cells has the surface, segmented form, key, steps and alternants the full build gives it
    And a build asked for no particular lexemes builds every cell, exactly as before

  @AC-cells_stage-49
  Scenario: A lect's own cells are keyed under the store's orthography fold, as the join keys its tokens
    Given a lect with its own inflection file, and a store orthography file whose fold keeps combining marks
    When the store is built
    Then the key of each of the lect's cells keeps the marks its surface carries, as the join's key of the same spelling does
    And the matcher the cells stage reports for the lect folds as that orthography file says
    And a store with no orthography file keys the lect's cells with the default fold, as before

  @AC-cells_stage-50
  Scenario: A lect's own slots build cells under the lect's name, as its words are filed
    Given a lect with its own inflection file whose slots build cells on its words
    When the store is built
    Then each of those cells, and each cell stacked on one by `after`, names the lect as its paradigm, the name lexeme_paradigm files the word under
    And a template's cells still carry the template's name, and a closed table's cells carry none
