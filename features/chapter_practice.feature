Feature: Practice in a chapter
  As a learner working through a chapter
  I want its practice questions to be things I can answer on the page, each answer saying where it came from
  So that I practise only lines the record or the model stands behind, and know which of the two it was

  Carries out knowledge/spec_workflow.md, "6. Learner practice", and knowledge/spec_build.md,
  "Practice in a chapter". A `chapters` family of the store's render/guides.yaml carries a
  `practice` section naming the heading the questions sit under and the fold that holds an
  answer. The kit holds none of those words and no spelling system. Examples use an abstract
  fixture store: block kinds fx-made, fx-quote and fx-list, lects fx-a and fx-b, editions
  ea and eb, and made-up forms.

  @AC-chapter_practice-1
  Scenario: A chapter with no practice configured is unchanged
    Given a chapters family with no `practice` section
    When the store is rendered
    Then no practice file is written and a chapter page carries no practice markup or script

  @AC-chapter_practice-2
  Scenario: The section and the answer fold are named by the store
    Given a chapter with a section under the configured heading holding two answer folds, and a fold of the same name under another heading
    When the store is rendered
    Then the chapter's practice file holds an item for each fold of the configured section and none for the other
    And each of those folds on the page is marked with its item's id

  @AC-chapter_practice-3
  Scenario: A question that shows the line asks for its meaning
    Given a question whose prompt quotes the answer block's own line, in a chapter whose other answers have other glosses
    When the store is rendered
    Then the item's type is choose, its options are the gloss and glosses of the chapter's other answers in a fixed order, and it names which option is right

  @AC-chapter_practice-4
  Scenario: A sentence is built from its words
    Given a question whose answer block holds a line of two words or more that the prompt does not quote
    When the store is rendered
    Then the item's type is build, and its tiles are the line's words with words of the chapter's other answers added, in a fixed order

  @AC-chapter_practice-5
  Scenario: One word is given as a form
    Given a question whose answer block holds one word
    When the store is rendered
    Then the item's type is form and its answer carries the word

  @AC-chapter_practice-6
  Scenario: A recorded answer carries the one citation line
    Given an answer that is a citing block which resolves to a unit
    When the store is rendered
    Then the item's source is recorded and it carries the citation block the page shows for that unit, with its one citation line
    And a speaker's name in it sits behind the reveal where the store hides names

  @AC-chapter_practice-7
  Scenario: A constructed answer says constructed or built by its words
    Given constructed answers: one whose words are all recorded in the edition's lect, and one with a word only a cell builds
    When the store is rendered
    Then the first item's source is constructed and the second's is built
    And each carries its words with the placing the database gives each

  @AC-chapter_practice-8
  Scenario: A constructed line that is a recorded line of the chapter is recorded
    Given a constructed answer whose line is, word for word, a line a citing block of the same chapter cites in the edition's lect
    When the store is rendered
    Then the item's source is recorded, with that unit's citation block

  @AC-chapter_practice-9
  Scenario: An answer whose words can't be placed is not published
    Given a constructed answer with a word nothing places, and one with a word recorded only in another lect
    When the store is rendered
    Then neither becomes an item, their folds stay plain, and each is counted under why it was withheld

  @AC-chapter_practice-10
  Scenario: A cited answer whose source is not held is not published
    Given an answer that is a citing block resolving to no unit
    When the store is rendered
    Then it becomes no item and is counted as withheld because its source is not held

  @AC-chapter_practice-11
  Scenario: An answer with no checked line stays a reveal
    Given answer folds holding only prose, a block of several word-list rows, a block with no text, and a block the store marks as an open task
    When the store is rendered
    Then none becomes an item, and each is counted as left a reveal

  @AC-chapter_practice-12
  Scenario: Answers carry matching keys computed as the build computes them
    Given an answer written with a capital and a segment marker
    When the store is rendered
    Then the item's answer carries a key for each word equal to the matching key of that word under the model's orthography
    And a word the orthography can't key carries its folded spelling, marked as unkeyed

  @AC-chapter_practice-13
  Scenario: The orthography is published as data for the engine
    Given a family with practice configured
    When the store is rendered
    Then one orthography file holds the graphemes, break marker, segment markers and folding the model tables hold
    And the engine scripts written to the site hold none of them

  @AC-chapter_practice-14
  Scenario: Another right answer in the same fold is accepted
    Given an answer fold holding two checked blocks
    When the store is rendered
    Then the item accepts the line of each

  @AC-chapter_practice-15
  Scenario: The same question's answer in a sister edition is right for its own lect
    Given the same chapter in two editions, with the same question answered by different lines of the same gloss
    When the store is rendered
    Then each edition's item also carries the other's line under the other lect's name
    And a sister line the prompt itself quotes is not carried

  @AC-chapter_practice-16
  Scenario: The page loads its items, it does not hold them
    Given a chapter with practice items
    When the store is rendered
    Then the page holds one practice mount naming its item file, the orthography file and the engine script
    And no item's answer appears in the mount or the script element

  @AC-chapter_practice-17
  Scenario: Folds that don't line up with the page publish nothing
    Given a chapter whose rendered practice section holds a different number of answer folds from its source
    When the store is rendered
    Then that chapter gets no practice file and no mount, and is counted

  @AC-chapter_practice-18
  Scenario: Questions are named by their group and number
    Given a store whose configuration gives patterns for a group heading and a numbered question
    When the store is rendered
    Then an item's id is its group and number, a question with neither is named by its place, and a repeated id is made distinct and counted

  @AC-chapter_practice-19
  Scenario: The store's wording travels with the items
    Given a `practice` section with wording
    When the store is rendered
    Then each practice file carries that wording, and the engine scripts hold no wording of their own

  @AC-chapter_practice-20
  Scenario: What became of the answers is counted
    Given chapters with items of each type and source, withheld answers and reveals
    When the store is rendered
    Then the family's counts give chapters with practice, items by type, items by source, items withheld by reason, and answers left as reveals

  @AC-chapter_practice-21
  Scenario: A practice section that is badly configured stops the render
    Given a `practice` section that is not a mapping, or lacks a heading, an answer or a folder, or sits in a family that is not `chapters`
    When the store is rendered
    Then the render stops, naming the family and what is missing

  @AC-chapter_practice-22
  Scenario: A chapter with nothing to practise gets no file
    Given a chapter with no section under the configured heading, and one whose folds all stay reveals
    When the store is rendered
    Then neither gets a practice file or a mount

  @AC-chapter_practice-23
  Scenario: Withdrawn practice leaves no file behind
    Given a store rendered once with practice in a chapter
    When the chapter's practice section is removed and the store is rendered again
    Then the chapter's practice file is gone

  @AC-chapter_practice-24
  Scenario: A line in a letter case the orthography folds is offered in lower case
    Given an orthography that folds case and a build item whose line starts with a capital
    When the store is rendered
    Then its tiles are in lower case, so a capital doesn't give the first word away
    And under an orthography that keeps case the tiles are as written

  @AC-chapter_practice-25
  Scenario: A chapter's file names the chapters before it
    Given a practice section with an `earlier` rule, and an edition whose contents guide lists chapter c1 before chapter c2, both with items
    When the store is rendered
    Then c2's item file names c1 by its file, its title and a link to its page, with the rule's number of items to bring back
    And c1's file names no earlier chapter
    And each item with a gloss carries it, so it can be asked away from its page
    And with no `earlier` rule no file names an earlier chapter and no item carries a gloss

  @AC-chapter_practice-26
  Scenario: The chapter's recorded lines are asked as a set of their own
    Given a practice section with a `record` rule naming a citing block kind, and a chapter with two such blocks outside its practice section whose units are held and whose words the chapter's constructed lines use
    When the store is rendered
    Then the chapter's file holds a record set: each line as recorded, with its citation block, the name of its lect and its gloss, asked as its meaning or built from its words, turn about
    And a line the practice section already asks, a line with a word no constructed line of the chapter uses, a line with no gloss and a line whose unit is not held are not in the set, and the last three are counted
    And the lines of the chapter's own lect come before a sister edition's, and no more than the rule's number are taken
    And a rule that is no mapping stops the render

  @AC-chapter_practice-27
  Scenario: A reader meets the record set and the items they missed earlier
    Given a rendered chapter c2 whose file has a record set and names c1 before it, opened in a browser that holds one of c1's items as missed
    Then the head of the practice section has the record set under the wording's heading, each item showing the line or the gloss it asks about
    And its end has a group of earlier items with the missed item, under the wording's heading and a link to c1
    When the reader answers the earlier item right
    Then the browser holds it as right for c1, and it is not brought back on the next visit
    And in a browser that refuses storage the page still works and has no group of earlier items

  # A recorded line says how we know it, a room of people can use the items, and a
  # reader coming back can find where to start.

  @AC-chapter_practice-28
  Scenario: A recorded line asked as a set says how we know it
    Given a chapter with a record set, and wording for the fold
    When a reader answers a recorded line of the set, or has its answer shown
    Then under the item is a closed fold with the wording's summary, holding the line's citation block: the line, its meaning and its one citation line
    And the citation is in the fold and not repeated beside it
    And with no wording for the fold the citation block stays beside the item

  @AC-chapter_practice-29
  Scenario: A store says what a room of people may use
    Given a practice section with a groups mapping
    When a chapter is rendered
    Then the chapter's file carries the mapping as written and each item carries its gloss
    And the page loads the groups script before the engine, and the site has the script
    And a store with no groups mapping has neither
    And a groups or placement setting that is not a mapping stops the render

  @AC-chapter_practice-30
  Scenario: A leader shows the practice one item at a time
    Given a chapter whose file has groups with projection on
    When the leader opens the projection
    Then a screen over the page shows the first item, the recorded lines first, with its place among the items
    And a pick is held and can be taken back, there is no check control, and nothing says right or wrong
    When the leader asks for the answer
    Then the answer and where it came from are shown
    And closing the screen, by its control or the Escape key, leaves the page as it was
    And nothing has been written to the browser's storage and the page's own progress is unchanged

  @AC-chapter_practice-31
  Scenario: A leader runs the games
    Given a chapter whose file has groups with the three games
    When the leader opens matching pairs
    Then the lines and their meanings are cards face down, two that belong together stay up, and two that don't turn back at the next card
    When the leader opens the tile game
    Then it is the items built from tiles, one at a time, held and not checked
    When the leader opens bingo
    Then each call shows one line, its meaning stays hidden until asked for, and printing draws the store's number of cards of meanings
    And a game the chapter has too few lines for is not offered
    And nothing has been written to the browser's storage

  @AC-chapter_practice-32
  Scenario: An edition's contents page carries a placement check
    Given a practice section with a placement rule whose pattern finds the last chapter of each stretch
    When the edition is rendered
    Then a steps file holds one step for each stretch: an item of its last chapter, a recorded line first, with the chapter the stretch starts at and the chapter it ends at
    And it names the chapter after the last stretch, or none
    And a stretch whose last chapter has no item that can be asked joins the next stretch
    And the contents page ends with a closed fold holding the check's mount, under the store's summary
    And an edition none of whose stretches has an item gets no check, which is counted
    And a placement rule whose pattern doesn't compile stops the render

  @AC-chapter_practice-33
  Scenario: A reader coming back finds where to start
    Given an edition's contents page with a placement check
    When the reader answers a step right
    Then the next step is offered
    When the reader answers a step wrong, or says they are not sure
    Then the check names the chapter that step's stretch starts at, as a link
    When the reader answers every step right
    Then the check names the chapter after the last stretch
    And an answer that is right in a sister lect counts as right
    And the check can be started again
    And nothing has been written to the browser's storage

  @AC-chapter_practice-34
  Scenario: The groups script holds no words and keeps nothing
    Given the groups script
    Then outside its comments it shows no text of its own and names no browser storage
    And it parses

  @AC-chapter_practice-35
  Scenario: A store spaces the reviews of missed items
    Given a practice section whose earlier rule has a schedule, a list of numbers of days
    When the chapters are rendered
    Then every chapter's file carries the schedule, the first chapter's too, so a miss anywhere is kept
    And a schedule that is not a list of numbers of days, none of them below nothing, stops the render

  @AC-chapter_practice-36
  Scenario: A missed item comes back when its review is due
    Given chapters whose earlier rule has a schedule
    When a reader gets an item wrong in its own chapter
    Then this browser keeps a review of it, due the schedule's first number of days later
    And a later chapter brings it back only once it is due, the longest overdue first
    When the reader gets it right there
    Then it is due again after the schedule's next number of days, and after the last it is kept as right and asked no more
    When the reader gets it wrong there
    Then the schedule starts again from its first number
    And a review written before the schedule, or with no date, is due now
    And where the browser refuses storage there is no such group, and nothing else changes

  @AC-chapter_practice-37
  Scenario: A chapter's practice can be printed
    Given a practice section with a print rule and the wording for it
    When a reader opens the print view
    Then the page shows only a sheet: the chapter's title, the recorded set and then each question with its own words, a choice's options with a box each, a build's tiles and a line to write on
    And the sheet holds no answer, and the answers, with where each came from and a recorded one's citation block, are a key after it on a page of their own where the rule asks for one
    And the sheet's print button prints it and its back button returns to the chapter as it was
    And printing the chapter page itself leaves out the practice controls, the groups and the record set
    And with no print rule the page has no print view and nothing on it changes

  @AC-chapter_practice-38
  Scenario: The group games sound the lines of the lect
    Given a store whose words are marked and a chapter whose file has groups
    When the chapters are rendered
    Then each item that a room's screens draw carries the marking of its line and of each of its tiles, as the site's word marking gives them for a printed form
    When a leader opens a game
    Then each drawn line of the lect, a tile and a card holding a line carry their language tag and syllables, so the site's sound plays them
    And a meaning, a card holding a meaning and the bingo cards carry none
    And with no word marking nothing is marked and the games are as they were

  @AC-chapter_practice-39
  Scenario: A recorded item shows the citation block a guide shows for the unit
    Given a chapter whose record set holds a line cited by a block that gives no text or gloss of its own, the unit having a transcriber's doubt mark in its text, another spelling and a project gloss
    And an answer that is a citing block, and a constructed answer that is word for word the unit its frame cites
    When the store is rendered
    Then each recorded item carries the very citation block the chapter's page shows for a citing block of that unit and entry: the same text with the doubt mark as written, the same other spelling, the same gloss and the same citation line with its lect's label, names behind the page's reveal and words marked as the page's are
    And no item carries a citation line apart from its block
    When a reader answers a recorded item in a browser
    Then the block is inserted as it is, under the item or in the "how we know" fold, with no element, class or style of the engine's own for the text, the gloss or the citation line
    And an item whose own answer fold already shows the citation block gets no second one

  @AC-chapter_practice-40
  Scenario: A unit the citing-block checks would reject is not shown as recorded
    Given a citing block the guide check faults (it is labelled another lect than its unit's, or its kind must rest on attestation and its document doesn't attest)
    And a constructed answer that is word for word the unit its frame cites, where the project gives that unit no lect it can be shown under or its document doesn't attest
    When the store is rendered
    Then the faulted block gives no answer item and no line of the record set, and lends no constructed line its citation, each counted
    And the constructed answer is an item that says built or constructed, not recorded, and is counted
