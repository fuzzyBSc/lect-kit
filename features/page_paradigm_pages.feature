Feature: The paradigm pages
  As a learner or a reviewer of the model
  I want one page for each paradigm, where I choose a lexeme and see every cell the model builds for it, lect by lect, marked with what the record shows
  So that I can tell a recorded form from a built one, and check either against its utterance or its rules

  Carries out knowledge/spec_build.md, "Rendering pages", for the cells, join and derived
  stages' tables. One module serves every paradigm: a page is a wording file that names
  the paradigm and its slot list. Examples use abstract lexemes (stemA-x), slots (s-one),
  lects (fx1, fx2) and a paradigm called fxp.

  @AC-page_paradigm_pages-1
  Scenario: The page lists the paradigm's lexemes in the register's order
    Given lexemes stemA-x and stemB-x of paradigm fxp, a lexeme of another paradigm, and a lexeme of fxp that is a form of another lexeme
    When the page whose wording names fxp is rendered
    Then the page's data lists stemA-x and stemB-x in the register's order, each with its headword, gloss and class
    And the other two lexemes are not listed

  @AC-page_paradigm_pages-2
  Scenario: Each lexeme's cells go out as a file in a folder the page owns
    Given wording whose folder is fxdata/fxp
    When the page is rendered
    Then fxdata/fxp holds one JSON file for each listed lexeme and the page's data names the folder
    And a file left in that folder by an earlier render is removed

  @AC-page_paradigm_pages-3
  Scenario: Slots are grouped and ordered as the slot table says, under the wording's labels
    Given a slot table with s-one and s-two in group g-a and s-three in group g-b
    And wording that labels the slots and gives each group a heading
    When the page is rendered
    Then the page's data lists the groups in the table's order with their headings
    And the slots in the table's order with their labels and glosses
    And a slot the wording gives no label is shown by its name and counted

  @AC-page_paradigm_pages-4
  Scenario: A slot the forms have and the slot table lacks is placed by the wording
    Given forms in a slot s-one_s-three that the slot table doesn't list
    And wording that says how such a slot's label is put together from the labels of the slots its name joins
    When the page is rendered
    Then the slot is in the group the wording names for such slots, after the table's slots
    And its label joins the short labels of s-one and s-three, and its gloss sets one gloss inside the other
    And a slot the wording places in a group by name is in that group

  @AC-page_paradigm_pages-5
  Scenario: Slots the wording hides are left out
    Given forms in slots fxv_1 and fxv_2 and wording that hides fxv_*
    When the page is rendered
    Then neither slot is in the page's data or in any lexeme's file, and their cells are not counted

  @AC-page_paradigm_pages-6
  Scenario: The columns are the paradigm's lects, in the lect table's order and under its names
    Given forms of fxp in lects fx2 and fx1, and a lect fx3 the paradigm has no forms in
    When the page is rendered
    Then the page's data lists fx1 then fx2 with the lect table's names, and not fx3
    And a column heading follows the wording's pattern where it gives one

  @AC-page_paradigm_pages-7
  Scenario: A cell holds its form written with its segments, and equal builds are stored once
    Given a lexeme whose s-one cell is built the same way in fx1 and fx2
    When the page is rendered
    Then the lexeme's file holds that build once and both lects' cells point to it
    And the build's form is the segmented form

  @AC-page_paradigm_pages-8
  Scenario: A cell shows what the record says of it
    Given cells that are attested, unexamined, unexamined with a reason why, unattested, impossible with the model's reason, and not predicted
    When the page is rendered
    Then each cell in the lexeme's file carries its status, and its why, reason, token count and count elsewhere where it has them
    And a cell in the commonest state carries no mark at all
    And the page's data gives each status and each why its mark and note from the wording

  @AC-page_paradigm_pages-9
  Scenario: A recorded cell opens to its utterances, each with the one citation line
    Given an attested cell with two utterances, one timed with a speaker and one a unit of a named work
    When the page is rendered
    Then the cell refers, in order, to each utterance's citation block in the lexeme's file, which holds its text and translation
    And each citation line is the one the kit's guide pages show for that unit
    And where the store hides speakers' names, the name in the line sits behind the reveal and the page carries the switch

  @AC-page_paradigm_pages-10
  Scenario: A built cell opens to its rule steps and its other shapes
    Given a cell built in two steps, with an alternant built in one step
    When the page is rendered
    Then the build lists each step's rule, shape and conditioning environment in order
    And the alternant with its own steps
    And where the recorded shape is the alternant, the cell says which

  @AC-page_paradigm_pages-11
  Scenario: A lexeme's file says what the tables hold about the lexeme
    Given a lexeme with a stem, parts of speech, a register meaning and a recorded meaning, lect claims and a summary
    When the page is rendered
    Then its file holds the stem, the parts of speech and the summary's counts and root
    And each meaning with its basis, and the citation block of the utterance a recorded meaning rests on
    And each lect's claim with whether it is attested there
    And the page's data marks the lexeme with its summary's evidence

  @AC-page_paradigm_pages-12
  Scenario: Classes are named from the inflection class table and the wording
    Given a paradigm whose generation file names a class file, and classes with descriptions there
    When the page is rendered
    Then the page's data gives each class its description from the table, and its label by the wording's pattern

  @AC-page_paradigm_pages-13
  Scenario: The legend counts the page's cells by status
    Given wording whose totals sentence names the attested count and its share
    When the page is rendered
    Then the page shows the sentence with the counts over the cells shown, and the legend's paragraphs

  @AC-page_paradigm_pages-14
  Scenario: Wording the page can't do without stops the render
    Given wording with no paradigm, no slot_table, no folder, or a missing label the script shows
    When the page is rendered
    Then the render stops, naming the page and the key

  @AC-page_paradigm_pages-15
  Scenario: A lexeme id that isn't a safe file name is written under a safe one
    Given lexemes with the ids fx:Stem and fx:stem
    When the page is rendered
    Then each has its own file whose name is safe on a file system that ignores case
    And the page's data says which file is whose

  @AC-page_paradigm_pages-16
  Scenario: The page's words reach the script as data
    Given wording for every label the script shows
    When the page is rendered
    Then the page embeds the wording as JSON beside the kit's script and style
    And text the store wrote can't end the data block early

  @AC-page_paradigm_pages-17
  Scenario: A further paradigm needs a wording file and no code
    Given a store with wording files fx-third.yaml and fx-other.yaml, of which only the first says it is a paradigm page
    When the store's paradigm pages are asked for
    Then there is a page named fx-third and none named fx-other

  @AC-page_paradigm_pages-18
  Scenario: A store with no citation wording can still render a paradigm nothing attests
    Given a store with no guide configuration and a paradigm with no attested cell
    When the page is rendered
    Then it is written
    And with an attested cell the render stops, naming the citation wording it needs

  @AC-page_paradigm_pages-19
  Scenario: A lexeme's subclass is a badge and a filter
    Given wording whose notes name the lexeme property that holds a subclass, and the model records that describe each subclass
    And lexeme stemA-x with that property set to sub-one
    When the page is rendered
    Then stemA-x's row in the page's data carries sub-one, and the page's data lists sub-one with its description
    And stemA-x's file carries the subclass
    And with the wording's label for the subclass missing the render stops, naming the page and the key

  @AC-page_paradigm_pages-20
  Scenario: What the model says of a subclass is a line in the wording's words
    Given a model record for sub-one with a field fx_marks set to true
    And wording that shows fx_marks under a label, with a sentence for each of its values
    When the page is rendered
    Then stemA-x's file holds the label and the sentence for true
    And a value the wording has no sentence for is shown as the model writes it and counted

  @AC-page_paradigm_pages-21
  Scenario: A lexeme's pairs come from the model's pairing records
    Given a pairing record of type fx-type that names the headwords stemA and stemB, with a mechanism and a confidence
    And wording that names the fields and gives each type, mechanism and confidence its words
    When the page is rendered
    Then stemA-x's file holds the pair's type in the wording's words, and stemB-x with its headword and gloss
    And the mechanism unless the wording leaves that mechanism unsaid, and the flag of a confidence the wording flags
    And a member that is no lexeme of the page is shown by its name alone
    And a lexeme in no record takes the pair text of its own row where the wording names one

  @AC-page_paradigm_pages-22
  Scenario: A lexeme the model lists as an exception is marked
    Given an exception row for the headword stemA with two labels, one of which the model describes
    When the page is rendered
    Then stemA-x's row in the page's data is flagged, and its file holds the description and the bare label
    And the page's data carries the wording's mark for an exception

  @AC-page_paradigm_pages-23
  Scenario: A lexeme that stands for others says so
    Given a lexeme property that names two lexemes stemA-x was merged from, one still in the register
    When the page is rendered
    Then stemA-x's file lists the one in the register by its headword and gloss
    And the other, which no table names, is left out and counted, so no identifier is printed
    And a lexeme whose merged lexemes are all gone from the register has no such note

  @AC-page_paradigm_pages-24
  Scenario: A lexeme that fills a cell of a closed table shows the table
    Given a closed table family fx-fam with a stem, a note, a cell filled by stemA-x, a cell filled by stemB-x, a cell filled by a lexeme of another page and a cell nothing fills
    And wording that names the table and labels its cells
    When the page is rendered
    Then stemA-x's file holds the family, its stem and note, and the cells in the table's order under the wording's labels
    And each filled cell names its lexeme's headword, gloss and claimed lects, and says which is this lexeme and which has a page here
    And the empty cell is empty, with the note the table gives it
    And a lexeme that fills no cell has no such table

  @AC-page_paradigm_pages-25
  Scenario: A lect whose form departs from the others is flagged
    Given wording that names fx1 as the lect to flag, and a lexeme whose s-one cells differ between fx1 and fx2 and whose s-two cells are the same
    When the page is rendered
    Then the fx1 cell of s-one is flagged and no other cell is
    And the page's data carries the lect and the wording's note
    And a cell is compared only with the cells of the lexeme's own columns

  @AC-page_paradigm_pages-26
  Scenario: A reader can show a form with or without its segment marks
    Given a cell whose segmented form differs from its surface, and wording with a label for the switch
    When the page is rendered
    Then the build carries both spellings, the plain one being the form table's own surface
    And a build whose two spellings are the same carries one
    And the page's data carries the label, so the script draws the switch

  @AC-page_paradigm_pages-27
  Scenario: The cited word is marked in a recorded cell's utterance
    Given an attested cell whose utterance holds a token with the cell's key, written as it stands in the utterance's text
    When the page is rendered
    Then the cell's utterance has that word marked where it stands in its citation block's text, by the block's own hook
    And an utterance whose text doesn't hold the token as written has no word marked

  @AC-page_paradigm_pages-28
  Scenario: Forms the script draws carry the marks the site's words carry
    Given a store whose word-tagging file is on
    When the page is rendered
    Then each build carries its form's syllables as the tagger gives them, and the page's data gives each lect's language tag
    And the page says it draws marked forms, so the site's sound reaches it
    And a form the model can't divide carries none
    And with no word-tagging file no build carries syllables and the page says nothing

  @AC-page_paradigm_pages-29
  Scenario: A closed table's working notes stay off the page
    Given a closed table whose family note and one cell note name a working file, and wording whose internal patterns find such a note
    When the page is rendered
    Then neither note is in any lexeme's file, the other notes are, and the notes held back are counted
    And with no internal patterns every note is shown
    And a pattern that is no regular expression stops the render, naming the page

  @AC-page_paradigm_pages-30
  Scenario: A recorded cell's utterance is the citation block a guide shows for the unit
    Given an attested cell whose utterance has a transcriber's doubt mark in its text, another spelling and a project gloss
    And a guide's citing block, giving no text or gloss of its own, that cites the same unit
    When the page is rendered
    Then the lexeme's file carries the very citation block the guide's page shows for that unit: the same text with the doubt mark as written, the same other spelling, the same gloss and the same citation line with its lect's label
    And the cited word is marked inside that block and nothing else of it differs
    And the page's script inserts the block as it is, with no element, class or style of the page's own for the text, the gloss or the citation line
    And the page carries the one rule set of the citation block, the same a guide page carries
    And a meaning's utterance is shown by the same block

  @AC-page_paradigm_pages-31
  Scenario: A unit the citing-block checks would reject is not shown as a recorded cell's utterance
    Given an attested cell with two utterances, one of which the project gives no lect, or whose document doesn't attest, or whose place a citation would find another unit at too
    When the page is rendered
    Then the cell carries the other utterance alone, and the unit held back is counted
    And an attested cell left with no utterance is shown as not recorded (the join's unexamined, with no word of how an attestation was chosen), and is counted
    And a store that doesn't say how a block cites is not asked whether a citation of the unit's place would find it alone

  @AC-page_paradigm_pages-32
  Scenario: The wording can narrow the page to the words of some parts of speech
    Given a paradigm whose lexemes are of different parts of speech
    When the wording gives `pos`, the page lists only the lexemes that have one of them, and their cells alone are counted
    And when it gives `not_pos`, the page leaves out the lexemes that have one of those
    And with neither, every built lexeme of the paradigm is listed, as before
