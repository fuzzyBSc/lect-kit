Feature: The traced lexicon page
  As a learner or a reviewer of the word list
  I want one page listing the lexemes that recorded speech bears out, each with where it can be found and who was recorded saying it
  So that I can follow any word back to the record, and tell a traced word from one still as it was seeded

  Carries out knowledge/spec_build.md, "Rendering pages". The page reads the derived
  stage's lexeme_source, the join stage's token_resolution, the corpus tables and the
  model's lexeme tables. Every label is the store's wording, and a place is written by the
  guide pages' one citation line. Examples use abstract lexemes (stemA-x), speakers
  (speaker-1), a work called fxwork and document rules fx-timed and fx-units.

  @AC-page_traced_lexicon-1
  Scenario: The page lists the lexemes that have a source row, by headword
    Given lexemes stemB-x and stemA-x with a source row and tokens resolved to them, and a lexeme stemC-x with no source row
    When the traced lexicon page is rendered
    Then the page's data lists stemA-x and then stemB-x
    And stemC-x is not listed
    And the page reports how many lexemes it lists

  @AC-page_traced_lexicon-2
  Scenario: A lexeme shows its headword, parts of speech, gloss and senses
    Given a lexeme with two parts of speech, a gloss and two senses
    When the page is rendered
    Then its row carries the headword, the parts of speech in the register's order, the gloss and both senses
    And a lexeme whose one sense only repeats its gloss carries no senses

  @AC-page_traced_lexicon-3
  Scenario: The kind of evidence comes from the rules of the documents a lexeme is recorded in
    Given wording that puts rule fx-timed in a kind called recording and rule fx-units in a kind called written
    And a lexeme recorded in documents of both rules and a lexeme recorded under fx-timed alone
    When the page is rendered
    Then the second lexeme's kind is the wording's label for recording
    And the first lexeme's kind is the wording's label for several kinds
    And a lexeme recorded under a rule no kind names is shown by the rule's name and counted

  @AC-page_traced_lexicon-4
  Scenario: Each place a lexeme is recorded is written by the one citation line's place
    Given a lexeme with tokens in two units of one recording and one unit of a work
    When the page is rendered
    Then its places are grouped by source in the corpus's order
    And each place is the wording the guide pages use for a place, with the word as the unit writes it
    And the functions that write it are the guide pages' own

  @AC-page_traced_lexicon-5
  Scenario: A source shows only as many places as the wording allows
    Given wording that allows one place for each source
    And a lexeme with tokens in two units of one recording
    When the page is rendered
    Then that source shows the first place and counts one more

  @AC-page_traced_lexicon-6
  Scenario: A unit of a document that attests nothing is no place
    Given a lexeme with a token in an attesting document and a token in a document that attests nothing
    When the page is rendered
    Then only the unit of the attesting document is among its places

  @AC-page_traced_lexicon-7
  Scenario: The speakers a lexeme was recorded from are named, behind the reveal where the store asks
    Given a lexeme whose source row names speaker-1
    And a store whose guide configuration hides speakers' names
    When the page is rendered
    Then the lexeme's row names the speaker as a control that shows the stand-in
    And the page carries the switch for all names
    And with no such configuration the name is plain and there is no switch
    And a person the source row names whose role isn't speaker is not named

  @AC-page_traced_lexicon-8
  Scenario: A lexeme no unit bears out is withheld
    Given a lexeme with a source row and no token resolved to it in any attesting document
    When the page is rendered
    Then the lexeme is not listed
    And the page counts one lexeme withheld for having no place

  @AC-page_traced_lexicon-9
  Scenario: A lexeme whose source row names a speaker its units don't bear out is withheld
    Given a lexeme whose source row names speaker-2 and whose units were all spoken by speaker-1
    When the page is rendered
    Then the lexeme is not listed
    And the page counts one lexeme withheld for a speaker

  @AC-page_traced_lexicon-10
  Scenario: A lexeme says whether the seed work has it
    Given wording that names fxseed as the seed work, with a link pattern
    And lexeme stemA-x with a reference m1 in fxseed and lexeme stemB-x with none
    When the page is rendered
    Then stemA-x carries the reference and stemB-x carries none
    And the page's data carries the wording for a lexeme the seed has, for one it lacks, and the link pattern
    And the page reports how many listed lexemes the seed has and lacks
    And with no seed in the wording no row says anything of a seed

  @AC-page_traced_lexicon-11
  Scenario: The works cited are listed under the list
    Given a work fxwork with a title, an author, a year and a holding in its file
    And wording that asks for the holding under a label
    When the page is rendered
    Then the page lists fxwork by the name it is cited by, with its title, author, year and the labelled holding
    And a work no listed place cites is not listed
    And with no work cited there is no such section

  @AC-page_traced_lexicon-12
  Scenario: The opening paragraphs are filled with the page's counts
    Given wording whose opening paragraph says {lexemes}, {seeded}, {unseeded} and {withheld}
    When the page is rendered
    Then the paragraph shows the numbers of lexemes listed, in the seed, not in the seed, and withheld

  @AC-page_traced_lexicon-13
  Scenario: The list is drawn by the page's script from its data
    Given two listed lexemes
    When the page is rendered
    Then the page carries its data as one JSON block and the kit's script
    And no lexeme's row is written into the page's markup
    And every word the script shows is in the data's labels, taken from the wording
    And the wording's note for a reader without scripts is in a noscript element

  @AC-page_traced_lexicon-14
  Scenario: Wording the page can't do without stops the render
    Given wording with no label for the gloss
    When the page is rendered
    Then the render stops, naming the page and the label
    And wording with no kinds, or a kind with no label, stops it too
    And two kinds in play with no wording for several stops it
