Feature: The paradigm trainer page
  As a learner
  I want to be asked for one cell of a paradigm at a time and, after I answer, to be shown who was recorded saying the form or told plainly that nobody was
  So that what I carry away is the record, and I never take a built form for a recorded one

  Carries out knowledge/spec_build.md, "Rendering pages". The page reads the cells, join
  and derived stages' tables. Each kind of word it drills is a paradigm page of the
  store: the slots, labels, glosses and groups are that page's own wording, so the two
  pages say the same thing. A kind's cells go out as one JSON file, fetched by the page's
  script (lectkit/assets/trainer.js) when the kind is chosen. Examples use abstract
  lexemes (stemA-x), slots (s-one), lects (fx1, fx2) and a paradigm called fxp.

  @AC-page_trainer-1
  Scenario: Each kind of word is a paradigm page of the store, drilled from a file of its own
    Given wording with a kind fxk that names the paradigm page fx-table and a file fxk.json
    And lexemes stemA-x and stemB-x of that page's paradigm, a lexeme of another paradigm, and a lexeme that is a form of another
    When the trainer page is rendered
    Then fxk.json lists stemA-x and stemB-x in the register's order, each with its headword, gloss and class
    And its slots carry the labels, glosses and groups the paradigm page's wording gives
    And the page's data names the kind, its label, its file and the paradigm page's file

  @AC-page_trainer-2
  Scenario: Only a cell a learner could be asked for travels
    Given wording that says cells of status impossible and not_predicted are not drilled
    And a lexeme with a built cell, a cell with no form, and a cell ruled impossible
    When the page is rendered
    Then the kind's file holds the built cell and neither of the others
    And a lexeme left with no cell is not in the file
    And a slot the paradigm page hides is in no file

  @AC-page_trainer-3
  Scenario: A cell is written once for the lects that build it alike
    Given a lexeme whose cell has one form in fx1 and fx2 and the commonest status in both
    When the page is rendered
    Then that cell is one reference to one form
    And a cell that differs by lect, in form or in status, is written lect by lect, in the order of the wording's lects
    And a lect with no cell there is marked as having none

  @AC-page_trainer-4
  Scenario: A recorded cell carries its evidence, written by the one citation line
    Given a cell the record attests, with a first utterance by speaker-1
    When the page is rendered
    Then the cell refers to the utterance's citation block in the kind's file, which holds its text, its translation and its citation line
    And the citation line is written by the paradigm pages' function, which is the guide pages' own
    And where the store hides speakers' names the line holds the reveal and the page carries the switch

  @AC-page_trainer-5
  Scenario: A cell nobody is recorded saying says so
    Given a built cell of status unexamined and wording that gives that status a badge and a statement
    When the page is rendered
    Then the cell carries no utterance
    And the page's data carries the status's badge and statement for the script to show
    And a status the wording says nothing of is counted

  @AC-page_trainer-6
  Scenario: Another shape the model builds for a cell is also a right answer
    Given a cell with an alternant
    When the page is rendered
    Then the cell's form carries the alternant beside it

  @AC-page_trainer-7
  Scenario: A kind drills only the groups, slots and parts of speech its wording names
    Given a kind whose wording names group g-a, leaves out slots matching s-two, and names part of speech fx-noun
    When the page is rendered
    Then its file holds no slot of another group and no slot matching s-two
    And no lexeme without the part of speech fx-noun
    And a kind whose wording rules out part of speech fx-adj holds no lexeme that has it

  @AC-page_trainer-8
  Scenario: A kind can drill a lexeme only in the lects it is claimed or recorded in
    Given a kind whose wording asks for that
    And a lexeme claimed in fx1 and neither claimed nor recorded in fx2
    When the page is rendered
    Then the lexeme's row names fx1 alone, and the page's data says the kind is drilled that way
    And a lexeme with no such lect is not in the file

  @AC-page_trainer-9
  Scenario: Chapters gate the drill where the store has a syllabus
    Given wording that names a syllabus file, and that file with chapters c-one, c-two and c-three
    And c-two teaches slot s-one and lists stemA-x for fx1, and c-one lists stemB-x for every edition
    When the page is rendered
    Then the page's data lists c-two with its title, its place in the syllabus and the slot s-one
    And a chapter that teaches no drilled slot is not listed
    And stemA-x carries the place of c-two for fx1 and none for fx2, and stemB-x the place of c-one for both

  @AC-page_trainer-10
  Scenario: With no syllabus the drill is not gated
    Given wording that names a syllabus file the store doesn't have
    When the page is rendered
    Then the page's data lists no chapters and no lexeme carries a chapter
    And the page reports that it is not gated
    And wording that names no syllabus renders the same way without the report

  @AC-page_trainer-11
  Scenario: The script is given the orthography it compares answers under
    Given an orthography file with graphemes, a break marker and segment markers
    When the page is rendered
    Then the page's data carries the graphemes, the break marker and the segment markers
    And where the wording names an orthography file, that file's

  @AC-page_trainer-12
  Scenario: The lects offered are the wording's, in its order, under the lect table's names
    Given wording whose lects are fx2 then fx1
    When the page is rendered
    Then the page's data lists fx2 then fx1 with their names
    And a form of a lect the wording doesn't list is in no file

  @AC-page_trainer-13
  Scenario: The page is its controls, its data and the kit's script
    Given a rendered trainer page
    Then it carries one data block with every label of the wording, and the kit's script
    And no lexeme's form is in the page's markup
    And each kind's file is reported among the page's files, with counts of lexemes, cells and recorded cells
    And the wording's notes are shown under the drill, each as a heading and paragraphs

  @AC-page_trainer-14
  Scenario: Wording the page can't do without stops the render
    Given wording with no label for the check button
    When the page is rendered
    Then the render stops, naming the page and the label
    And wording with no kinds, no lects, a kind with no file, or a kind whose paradigm page the store has no wording for, stops it too

  @AC-page_trainer-15
  Scenario: A hint and a diagnosis need the lexeme's stem, which travels only where the wording has them
    Given wording with a label for the hint button, and lexemes whose stems the cells stage worked out
    When the page is rendered
    Then each lexeme's row carries its stem, and the page has the hint button and a place for the hint
    And with neither a hint nor a diagnosis in the wording no row carries a stem and the page has no hint button

  @AC-page_trainer-16
  Scenario: The revealed form is marked as the site's printed words are
    Given a store whose word-tagging file is on
    When the page is rendered
    Then each lexeme's row carries the syllables of each of its forms as the tagger gives them, and the page's data each lect's language tag
    And the page says it draws marked forms, so the site's sound reaches the form an answer reveals
    And with no word-tagging file no row carries syllables and the page says nothing

  @AC-page_trainer-17
  Scenario: The page has a coverage meter where the wording names one
    Given wording with a label for coverage
    When the page is rendered
    Then the page has a meter under that label for the script to fill with the lexeme's recorded cells out of its cells in the chosen lect
    And with no such label the page has no such meter

  @AC-page_trainer-18
  Scenario: The script helps before an answer and explains a wrong one, in the wording's words
    Given a page with wording for the hint, the diagnosis and the coverage meter, opened in a browser
    When a learner asks for a hint, then again
    Then the first hint names the stem and the number of letters, and the second the letter the ending begins with
    And a right answer after a hint is told so
    When a learner gives a wrong answer that keeps the stem
    Then the answer is shown with its wrong letters marked and the form with the letters that were missing
    And the diagnosis says the stem is right and names the ending wanted and the ending given
    And a wrong answer that is another cell of the same lexeme is told which cell it is
    And the coverage meter shows the lexeme's recorded cells out of its cells in the lect

  @AC-page_trainer-19
  Scenario: The script still holds no words
    Given the trainer's script as shipped
    When its text is read outside its comments
    Then it has no text of its own to show, and it passes a syntax check

  @AC-page_trainer-20
  Scenario: A kind can be a closed table of the model
    Given a closed table whose family fx-fam has cells filled by stemA-x and stemB-x, a cell nothing fills and a cell filled by a lexeme the register lacks
    And each filling lexeme has a cell of its own spelled as its headword, recorded in fx1 for stemA-x
    And a kind whose wording names the table, labels its cells and names its families
    When the page is rendered
    Then the kind's file has a row for each family with a filled cell, under the wording's name for it, and a slot for each labelled cell
    And each filled cell carries the filling lexeme's form, what is recorded of it in each lect with its utterance, the lexeme's gloss and its id
    And a family the wording keeps to some lects is drilled only in those, and a cell of a status not drilled is not asked for
    And the kind is gated by no chapter

  @AC-page_trainer-21
  Scenario: A kind's further drills give one cell and ask for another
    Given a kind whose wording has a drill that gives the slot s-one and asks for s-two, with its own wording
    When the page is rendered
    Then the kind's file carries the drill: its id, its label, the place of the given slot, the places of the slots asked for and its wording
    And the page has a control for choosing a drill, under the wording's label
    And a drill that names a slot the kind doesn't drill, or no slot to ask for, stops the render, as does a page with drills and no label for the control

  @AC-page_trainer-22
  Scenario: Each lexeme's row names its class where the script works out the endings of each class
    Given wording that says whose ending a wrong ending is, or a kind with a drill
    When the page is rendered
    Then each lexeme's row carries its stem and the name of its class with its subtype, in the paradigm page's words
    And with neither no row carries a class name

  @AC-page_trainer-23
  Scenario: The script runs a closed table, a further drill and names whose ending a wrong ending is
    Given a page with a closed-table kind, a drill and that wording, opened in a browser
    When a learner is asked for a cell of a family
    Then the question is the filling lexeme's own gloss, and the link under the answer goes to that lexeme
    When a learner takes the drill
    Then the card gives the given cell's form with what is recorded of it, and not the headword
    And after an answer it says what the given ending shows: the classes that share it, or the form the class would give where this lexeme departs from it
    And an answer that is the cell of another lexeme with the same given form is right and says whose it is
    And an answer that is the given form, or what the class would give, is told so
    When a learner gives an ending another class has in that slot
    Then the diagnosis names that class and the slot

  @AC-page_trainer-24
  Scenario: The trainer offers a printed class card where its wording asks for one
    Given wording with the label for a class card
    When the page is rendered
    Then each lexeme's row carries the name of its class, as it does for the endings of each class, and the page has the card's control
    And with no such label there is no control

  @AC-page_trainer-25
  Scenario: A learner prints the class card
    Given a trainer page with the class card's control, opened in a browser
    When the learner opens the card
    Then the card shows, under the wording's heading for the kind and the lect, a column for each class and a row for each slot asked for (the chapter's, the group's, or a further drill's given and asked slots) that some class has an ending in, each cell the commonest ending of that class in that slot, worked out from the kind's own cells as the diagnosis works it out, and the wording's mark where a class has none
    And the card's print button prints it alone, with a print stylesheet that leaves the page out, and its close button brings the trainer back as it was
    When the learner changes the lect, or chooses a further drill, and opens the card again
    Then the card follows the choice

  @AC-page_trainer-26
  Scenario: The reveal's evidence is the citation block a guide shows for the unit
    Given a recorded cell whose first utterance has a transcriber's doubt mark in its text, another spelling and a project gloss
    And a guide's citing block, giving no text or gloss of its own, that cites the same unit
    When the page is rendered
    Then the kind's file carries the very citation block the guide's page shows for that unit: the same text with the doubt mark as written, the same other spelling, the same gloss and the same citation line with its lect's label
    And the page carries the one rule set of the citation block, the same a guide page carries
    When a learner answers the cell in a browser
    Then the reveal holds that block as it is, beside the page's own badge that says the cell is recorded, with no element, class or style of the page's own for the text, the gloss or the citation line

  @AC-page_trainer-27
  Scenario: A cell whose units the citing-block checks would reject is not drilled as recorded
    Given a recorded cell whose first utterance the project gives no lect and whose second the checks accept, and a recorded cell whose only utterance the checks reject
    When the page is rendered
    Then the first cell's evidence is the citation block of its second utterance
    And the second cell is drilled as not recorded (the join's unexamined), carries no utterance, is outside the recorded cells, and is counted
