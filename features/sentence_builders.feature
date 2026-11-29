Feature: Sentence builders in a chapter
  As a learner who has just met a grammar pattern
  I want to switch the words of a sentence of that pattern and see it change
  So that I see the pattern at work in words I already know, and which of the forms a speaker was recorded saying

  Carries out knowledge/spec_workflow.md, "5. Constructing new speech" and "6. Learner
  practice", and knowledge/spec_build.md, "Sentence builders". A `chapters` family of the
  store's render/guides.yaml carries a `builders` section naming the store's syllabus file
  and its field names. A builder is made from the `construction`, `construction_role` and
  `form` tables and the join's verdicts, never from a guide's text. Examples use an abstract
  fixture store: lects fx-a and fx-b, editions ea and eb, lexemes stemA to stemF, roles
  FX-DOER and FX-THING, and made-up forms.

  @AC-sentence_builders-1
  Scenario: A chapter family with no builders configured is unchanged
    Given a chapters family with no `builders` section
    When the store is rendered
    Then no builder file is written and a chapter page carries no builder mount

  @AC-sentence_builders-2
  Scenario: With no syllabus the chapters render without builders
    Given a `builders` section naming a syllabus file the store doesn't have
    When the store is rendered
    Then the chapters are written with no builder, and the family counts that it has no syllabus

  @AC-sentence_builders-3
  Scenario: The syllabus is read by the store's field names
    Given a syllabus whose chapters, points, builder points, words and slots sit under the store's own field names
    When the store is rendered
    Then a builder is made for each builder point of a chapter that has a page

  @AC-sentence_builders-4
  Scenario: A builder offers a construction whose head word the chapter has reached
    Given a builder point naming two roles, a construction with those roles licensed by a reached lexeme, and another licensed by a lexeme a later chapter teaches
    When the store is rendered
    Then the builder holds a frame for the first construction and none for the second

  @AC-sentence_builders-5
  Scenario: A role's menu holds reached words in the cell the role is marked by
    Given a role marked by a slot for a host, reached lexemes of that host with a form in that slot in the edition's lect, and one with none
    When the store is rendered
    Then the role's menu holds the first lexemes, each in that slot's form for the edition's lect, and not the last
    And a lexeme a later chapter teaches is not on the menu

  @AC-sentence_builders-6
  Scenario: A cell the chapter hasn't reached is not offered
    Given a role marked by a slot the syllabus teaches in a later chapter, and a head word with a form in a slot not yet taught
    When the store is rendered
    Then the role's menu doesn't use that slot and the head word isn't offered in that cell
    And a slot the syllabus gives from the start is offered

  @AC-sentence_builders-7
  Scenario: The store says which syllabus slot teaches a marking
    Given a `cells` rule mapping a marking to a closed-table cell shown in another slot's form, with no slot to be taught, and a rule mapping a marking to a differently named syllabus slot
    When the store is rendered
    Then a lexeme filling that closed cell is on the menu in the shown slot's form from the first chapter
    And the second marking is offered only once its syllabus slot is reached

  @AC-sentence_builders-8
  Scenario: Hosts are the store's
    Given `hosts` saying which parts of speech and properties fill each host, one way limited to named roles, and a role that admits only lexemes of a named property
    When the store is rendered
    Then each menu holds only lexemes its host admits, each with the kind of the way that admitted it
    And a marking that lists its own lexemes admits only those

  @AC-sentence_builders-9
  Scenario: Every word says whether it was recorded or built
    Given a builder whose forms the join gives as attested, as unexamined, and as unexamined with a shared spelling
    When the store is rendered
    Then each form in the builder file carries recorded, built or shared

  @AC-sentence_builders-10
  Scenario: A construction with a participant the builder doesn't show is another pattern
    Given a builder point naming one role, a construction requiring a second role, and a construction whose second role is one the store says must be shown
    When the store is rendered
    Then neither construction is offered, unless the builder point says that role goes unsaid

  @AC-sentence_builders-11
  Scenario: A builder point narrows its builder
    Given builder points that name lexemes, slots, an inflection class or subtype, kinds of word for a role, words for a role, roles a learner may leave out, and editions
    When the store is rendered
    Then each builder offers only what its point allows, a role that may be left out says so, and a point limited to other editions makes no builder here

  @AC-sentence_builders-12
  Scenario: A construction with no head word is offered only where the point asks
    Given a construction licensed by no word, and the store's rule for when one is offered
    When the store is rendered
    Then a builder point naming the store's word for it, or one of the roles the rule lists, gets it as a frame, and another point doesn't

  @AC-sentence_builders-13
  Scenario: Constructions of one head word are one frame
    Given two constructions licensed by the same lexeme that both fit a builder point
    When the store is rendered
    Then the builder holds one frame for that lexeme, with the words of both on its menus

  @AC-sentence_builders-14
  Scenario: Menus are capped, newest words first
    Given a `cap` and more reached lexemes of one kind than it
    When the store is rendered
    Then a menu holds at most that many lexemes of the kind, the most recently taught first

  @AC-sentence_builders-15
  Scenario: A builder point nothing fills, or that the kit can't read, makes no builder and is counted
    Given a builder point no reached construction fits, and one whose spec uses a key the configuration doesn't map
    When the store is rendered
    Then neither gets a builder, and each is counted under its reason

  @AC-sentence_builders-16
  Scenario: The builder is mounted in the section its point belongs to
    Given a `place` rule, a chapter whose numbered sections match its points, and a point whose spec names another section
    When the store is rendered
    Then each builder's mount sits at the end of its section, and a builder with no such section sits at the end of the chapter and is counted

  @AC-sentence_builders-17
  Scenario: The page loads its builders, it does not hold them
    Given a chapter with a builder
    When the store is rendered
    Then the page holds a mount naming the chapter's builder file and the engine script, and the file carries the store's wording and slot labels
    And no form appears in the mount

  @AC-sentence_builders-18
  Scenario: A builders section that is badly configured stops the render
    Given a `builders` section that is not a mapping, or lacks a syllabus path or a folder, or a syllabus that isn't valid YAML
    When the store is rendered
    Then the render stops, naming what is wrong

  @AC-sentence_builders-19
  Scenario: The site check reports a menu offering something the chapter hasn't reached
    Given a rendered builder file holding a lexeme the syllabus teaches later, a head cell and a role cell whose slots aren't reached
    When the site is checked
    Then each is reported as an error naming the file and the builder's place, never the word

  @AC-sentence_builders-20
  Scenario: The site check reports a builder point that got no builder
    Given a syllabus builder point of a chapter whose page is rendered, with no builder in the chapter's file
    When the site is checked
    Then it is reported as an error
    And a point whose spec uses a key the configuration doesn't map is a warning

  @AC-sentence_builders-21
  Scenario: A store with no builders has nothing to check
    Given a store whose guide configuration has no `builders` section, or no syllabus file
    When the site is checked
    Then the builder check reports nothing

  @AC-sentence_builders-22
  Scenario: Glosses on a menu are cut where the store says
    Given a `gloss_until` list and a lexeme whose gloss runs past one of its marks
    When the store is rendered
    Then the menu shows the gloss up to that mark

  @AC-sentence_builders-23
  Scenario: A chapter the syllabus doesn't list gets no builder
    Given a chapter guide whose id is not in the syllabus
    When the store is rendered
    Then it is written with no builder and the family counts it

  # --- builders of other shapes ----------------------------------------------------------
  # Each is a key of a point's spec, under the store's own name for it. All are written in
  # the same file shape: frames, a head with its cells, and roles with their words.

  @AC-sentence_builders-24
  Scenario: A point can ask for a word and its endings
    Given a point whose spec lists cells under the store's key for a word builder
    When the chapter is rendered
    Then the builder has a frame for each reached word of the kinds the point or the store names, newest first, whose head is the word in those of the cells the chapter has reached
    And the point can keep the words to those of listed classes, of listed values of the store's property, and to listed lexemes
    And a word with none of the cells, and a point none of whose cells is reached, give nothing

  @AC-sentence_builders-25
  Scenario: A point can put a fixed word before the sentence
    Given a point whose spec names a lexeme, a lexeme in one of its cells, or several of these
    When the chapter is rendered
    Then every frame opens with a role of the store's name for it, holding the first of them the chapter has reached, as its headword or in that cell
    And a point whose fixed word the chapter hasn't reached, or whose cell isn't reached, gets no builder

  @AC-sentence_builders-26
  Scenario: A point can offer a menu of fixed words
    Given a point whose spec lists lexemes, each with the head cell it goes with
    When the chapter is rendered
    Then every frame opens with a role holding each of them the chapter has reached, each naming its cell
    And with none reached the point gets no builder

  @AC-sentence_builders-27
  Scenario: A point can put a clitic on the fixed word or on a role's words
    Given a point whose spec lists cells and says what carries them
    When the fixed word carries them
    Then its role holds the fixed word's form in each reached cell it has
    When a role carries them
    Then the role's menu holds each of its words in each such cell, and a word with none leaves the menu
    And a point with nothing left to offer gets no builder

  @AC-sentence_builders-28
  Scenario: A point can give a role one cell
    Given a point whose spec names a cell for a role
    When the chapter is rendered
    Then that role's menu holds every reached word of the store's word kinds with a form in the cell
    And where the cell isn't reached, or no word has it, the point gets no builder

  @AC-sentence_builders-29
  Scenario: A point can give alternatives
    Given a point whose spec lists several specs under the store's key for alternatives
    When the chapter is rendered
    Then the builder is the first alternative that is for the edition and that the chapter can fill
    And a point whose alternatives are all for other editions is no point of this edition
    And an alternative with a key the configuration doesn't map leaves the point unread

  @AC-sentence_builders-30
  Scenario: A point can show two clauses
    Given a point whose spec lists two specs under the store's key for clauses
    When the chapter is rendered
    Then the point has one builder at its place, holding each clause's frames in order
    And where either clause can't be filled the point gets no builder

  @AC-sentence_builders-31
  Scenario: Two clauses carry how they are joined and which head words go together
    Given a point of two clauses with a join template and pairs of lexemes
    When the chapter is rendered
    Then the builder carries the template as written
    And it carries each pair whose first lexeme is a head word of the first clause and whose second is one of the last
    And a pair naming a word the chapter hasn't reached is left out

  @AC-sentence_builders-32
  Scenario: A point says how its line reads, whether its order changes and whether it opens as a question
    Given a point whose spec gives templates by cell, a template for its fixed word, and the order and question keys
    When the chapter is rendered
    Then the builder carries the cell templates, the fixed word's template, and each of the two switches the point turns on
    And a word of a fixed-word menu carries its own template
    And a builder whose point gives none of these carries none

  @AC-sentence_builders-33
  Scenario: The question word is offered once the chapter has reached it
    Given a store that names a lexeme as its question word, and head cells that are never asked
    When a chapter that has reached the lexeme is rendered
    Then the chapter's file carries the word's form, state and gloss and those cells
    And a chapter that hasn't reached it carries no question word
    And the site check reports a file whose question word its chapter hasn't reached

  @AC-sentence_builders-34
  Scenario: A gloss can be added to by the store's rules
    Given a store rule with a pattern and text to add
    When a lexeme's whole gloss fits the pattern
    Then the text follows its cut gloss on every menu

  @AC-sentence_builders-35
  Scenario: The line under the sentence is made by the store's rules
    Given a store whose builders section holds rules for the line
    When a reader opens a builder and switches its words
    Then the line is the template of the head word's cell, a point's own template first, with the head word's gloss through the store's spelling rules, the subject's phrase, the words that agree with it, and the other roles' phrases in the store's order
    And a role left out leaves the line, and a left-out subject adds the store's note
    And a rule that fits the words chosen replaces the store's templates and phrases
    And a store that turns the line off shows none, and a store with no rules shows the construction's gloss frame

  @AC-sentence_builders-36
  Scenario: A reader changes the order, asks a question and picks a fixed word
    Given a builder whose point turns on the order switch, in a chapter with a question word
    When the reader presses the order switch
    Then the same words stand in another order and the fixed word stays first
    When the reader presses the question switch
    Then the question word stands first, the line is the cell's question template, and the switch shows its other label
    When the reader picks a fixed word that names a head cell
    Then the head word moves to that cell and the line is put inside the word's own template

  @AC-sentence_builders-37
  Scenario: Two clauses read as one line
    Given a builder of two clauses with a join template and a pair of head words
    When the reader opens it
    Then each clause has its own menus and words, and there is one line: the clauses' lines put into the template
    When the reader changes the first clause's head word to one of a pair
    Then the second clause takes the head word paired with it

  @AC-sentence_builders-38
  Scenario: The engine holds no words
    Given the builder script
    Then outside its comments it shows no text of its own
    And it parses

  @AC-sentence_builders-39
  Scenario: A builder knows the sentences speakers were recorded saying
    Given a builders section whose `recorded` rule is on, and units in the edition's lect whose words are the forms of a frame's head cell and of a word of each role it can't leave out
    When the chapter is rendered
    Then each clause of a builder carries, at most the rule's number, the frames, cells and words of the sentences it can build that a held unit of the lect holds every word of, each with that unit's citation block
    And the unit chosen is the shortest that holds them all, and a role it can leave out is left out where no unit holds one of its words
    And a builder no unit bears out carries none, and with no rule nothing is searched

  @AC-sentence_builders-40
  Scenario: A builder opens on a recorded sentence, and says when a built one is recorded
    Given a builder whose file has recorded sentences
    When the builder opens
    Then it opens on the first of them, with the store's words and the unit's citation block under the sentence
    When the reader changes a word
    Then the line goes, and it comes back whenever the words chosen are those of a recorded sentence

  @AC-sentence_builders-41
  Scenario: Try another
    Given a builder and the store's words for another sentence
    When the reader asks for another
    Then the builder shows another head word, cell or words from its menus, a recorded sentence first where one is not on show, and the line and summary follow
    And without the words there is no such control

  @AC-sentence_builders-42
  Scenario: Changing the head word keeps the other words
    Given a builder of several head words whose roles share words
    When the reader changes the head word
    Then each role keeps the word chosen for it where the new head word's menu has that word, and the cell is kept where the new head word has it

  @AC-sentence_builders-43
  Scenario: A clitic stands in for the subject where the construction allows it
    Given a builder whose subject's role every construction of the frame leaves optional, and the store's english rules, or the point's clitic, name a cell whose clitic stands for a subject
    When the reader leaves the subject out and a word in that cell is chosen
    Then the line takes its subject from the clitic, the point's own word first, and the note that the subject is left out is not added
    And where a construction of the frame requires the subject the clitic stands for nothing

  @AC-sentence_builders-44
  Scenario: Roles have their colours in the sentence and in the line
    Given a builders section that asks for role colours
    When a builder is drawn
    Then each role's word, its menu and its phrase in the line under the sentence carry the same colour class, and the head word another
    And with no such setting no colour class is drawn

  @AC-sentence_builders-45
  Scenario: A built sentence can be heard through the site's sound
    Given a store whose words are marked and whose sound is on
    When the chapter is rendered
    Then every form a builder offers carries its syllables as the site's marking gives them, and the mount says forms are drawn
    When the builder is drawn
    Then each word of the sentence carries its language tag and syllables, so the site's sound plays it when clicked
    And where the store words it, a control plays the sentence's words one after another through the site's sound
    And with no word marking no syllables travel and there is no such control

  @AC-sentence_builders-46
  Scenario: A builder's recorded sentence is shown through the guides' citation block
    Given a builder whose recorded sentence is a unit with a transcriber's doubt mark in its text and a project gloss, or a unit the project gave a reading of its own
    And a guide's citing block, giving no text or gloss of its own, that cites the same unit
    When the chapter is rendered
    Then the builder's file carries the very citation block the guide's page shows for that unit: the same text with the doubt mark as written, the same gloss, the same project reading and the same citation line with its lect's label
    And the builder's script draws that block as it is, with nothing of its own in how the text, the gloss or the citation line is shown

  @AC-sentence_builders-47
  Scenario: A unit the citing-block checks would reject is not offered
    Given a unit whose words bear out a builder's sentence, but whose document doesn't attest, or whose place a citation would find another unit at too, or which the project gives no lect
    When the chapter is rendered
    Then the builder carries no recorded sentence from it, and each such unit is counted as held back by the citing-block checks
