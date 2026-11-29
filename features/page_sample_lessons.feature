Feature: The sample lessons page
  As a learner
  I want short lessons made only of sentences speakers were recorded saying, each with its drills
  So that I practise the record itself, and every line I meet names where it was recorded

  Carries out knowledge/spec_build.md, "Rendering pages". A file of the store chooses
  which recorded sentences each lesson uses: it names a guide and the place of a citing
  block in it. The page reads that block with lectkit/guides.py and resolves it with the
  guide check's own resolver; the words' glosses, the citation and a paradigm lesson's
  cells come from the database. Every drill is made from the lesson's own sentences, so
  the page holds no line nobody said. Examples use abstract guides (fx-entry), lexemes
  (stemA-x), speakers (speaker-1) and lects fx1 and fx2.

  @AC-page_sample_lessons-1
  Scenario: With no lessons file the page is not written
    Given wording that names a lessons file the store doesn't have
    When the store is rendered
    Then no page is written for the lessons
    And the page reports that there is no lessons file

  @AC-page_sample_lessons-2
  Scenario: A lesson's sentence is the citing block its file names
    Given a lessons file whose first lesson names guide fx-entry and its second block of the kind the wording gives
    And that block cites a unit spoken by speaker-1 in fx1
    When the page is rendered
    Then the lesson carries the block's own text and gloss and its words with punctuation taken off, for its drills
    And the sentence's citation block, whose citation is the one citation line, written by the guide pages' function
    And a block with no gloss of its own takes the unit's

  @AC-page_sample_lessons-3
  Scenario: A sentence's words carry the register's gloss of the lexeme each names
    Given a block whose word-by-word rows name lexeme stemA-x for one word and nothing for another
    When the page is rendered
    Then the first word carries stemA-x's gloss and the second carries none

  @AC-page_sample_lessons-4
  Scenario: A sentence the record doesn't hold is left out
    Given a lessons file that names a guide the store lacks, a block the guide lacks, and a block that cites no unit of the database
    When the page is rendered
    Then none of the three is in any lesson, and each is counted
    And a lesson left with no sentence is not listed, and is counted

  @AC-page_sample_lessons-5
  Scenario: Drills are made from the lesson's own sentences
    Given a lesson with three sentences
    When the page is rendered
    Then the lesson first shows each sentence to read
    And for each sentence asks its meaning, with the other sentences' glosses as the wrong answers
    And asks the meaning of one of its glossed words, with other words' glosses as the wrong answers
    And asks for its words in order, from tiles that hold one word of another sentence and are never already in order

  @AC-page_sample_lessons-6
  Scenario: A paradigm lesson shows one slot of the lexemes its file lists
    Given a lessons file with a lesson that names slot s-one and lexemes stemA-x and stemB-x
    And wording whose lects are fx1 and fx2
    When the page is rendered
    Then the lesson has a row for each lexeme with its headword and gloss, and a cell for each lect with the form as segmented and its status
    And a recorded cell carries the citation block of its first utterance
    And each row is drilled by choosing its form from the stem with each ending the rows show

  @AC-page_sample_lessons-7
  Scenario: A paradigm row the model can't fill is left out
    Given a paradigm lesson that lists a lexeme the register lacks and a lexeme with no form of the slot
    When the page is rendered
    Then neither has a row, and each is counted

  @AC-page_sample_lessons-8
  Scenario: The page is its data and the kit's script
    Given a rendered lessons page
    Then it carries one data block with every label of the wording, the lects' names, the wording's words for statuses, and the kit's script
    And no sentence is in the page's markup
    And where the store hides speakers' names a citation holds the reveal and the page carries the switch
    And the page reports its lessons, sentences and drills

  @AC-page_sample_lessons-9
  Scenario: Wording the page can't do without stops the render
    Given wording with no label for the check button
    When the page is rendered
    Then the render stops, naming the page and the label
    And wording that names no lessons file, no folder of guides or no kind of block stops it too
    And a lessons file that isn't valid YAML stops it, naming the file

  @AC-page_sample_lessons-10
  Scenario: A lesson's sentence is shown by the citation block its guide shows
    Given a lesson whose sentence is a citing block of a guide, the unit having a transcriber's doubt mark in its text and another spelling
    When the page and the guide are rendered
    Then the lesson carries the very citation block the guide's page shows for that entry: the same text with the doubt mark as written, the same other spelling, the same gloss and the same citation line with its lect's label
    And the page's script shows the sentence to read, and under a checked build drill, by inserting that block as it is, with no element, class or style of the page's own for the text, the gloss or the citation line
    And the page carries the one rule set of the citation block, the same a guide page carries
    And where the store marks the words of the lect the block's words are marked as printed words are, and the page says its script draws marked forms
    And a paradigm lesson's recorded cell shows its utterance by the same block

  @AC-page_sample_lessons-11
  Scenario: A sentence or a cell the citing-block checks would reject is not shown as recorded
    Given a lesson that names a citing block the guide check faults, and a paradigm lesson with a recorded cell whose only utterance the project gives no lect
    When the page is rendered
    Then the faulted block is in no lesson and is counted
    And the cell is shown as not recorded (the join's unexamined) with no utterance, and is counted
