Feature: Checking that guides rest on the record
  As someone publishing guides about a lect
  I want every citation in a guide checked against the built database
  So that a reader is never shown a recorded sentence the record doesn't hold, or a claim of attestation that rests on an analyst's work

  Carries out knowledge/spec_build.md, "Two kinds of script": the check is a consumer. It
  reads the store's guides through lectkit/guides.py and the sealed database through
  db.connect_ro, and writes nothing. The store's .lectkit/guides.yaml says which blocks
  cite, how a block names what it cites, and which guides need what. Examples use
  abstract fixture stores, made-up block kinds (fx-key, fx-quote) and made-up forms.

  @AC-check_guides-1
  Scenario: A block that cites a recording by source and time resolves to one unit
    Given a store whose database holds a transcript line, and a guides configuration naming the fields a block cites a source and a time with
    When a guide's block cites that source and the line's time as a whole second, truncated or rounded, or with its fraction
    Then the check reports nothing for the block

  @AC-check_guides-2
  Scenario: A block may cite a document and unit, or an anchor
    Given a database holding a unit of a written document and a glossed record
    When blocks cite the document's id with the unit, with or without its caret, and the record's anchor
    Then the check reports nothing for them

  @AC-check_guides-3
  Scenario: A citation the database doesn't hold is an error
    Given a block citing a source no unit in the database has, and a block citing a unit that a held source doesn't have
    When the store is checked
    Then each is an "[ERROR]" line naming the guide and the block's line
    And the first says the source isn't held and the second that the unit isn't
    And neither line quotes the block's text

  @AC-check_guides-4
  Scenario: A citation that fits two units is an error
    Given a recording with two lines whose times fall in the same second
    When a block cites that second
    Then the check reports the block as ambiguous
    And two lines that share one anchor are one unit, and resolve

  @AC-check_guides-5
  Scenario: A block that cites nothing is an error
    Given a block of a citing kind that carries none of the configured citation fields, or an entry that isn't a mapping
    When the store is checked
    Then each is an error naming its line

  @AC-check_guides-6
  Scenario: A block's lect label must agree with the cited unit
    Given a configuration naming the block field that holds a lect label and the lect each label means
    When a block's label names another lect than the cited unit's, or the project withholds the unit's lect
    Then the check reports an error for the block
    And a block with no label, a label the configuration doesn't hold, or a unit with no lect, is not reported
    And the project's reading of the unit's lect is the one compared, where it has one

  @AC-check_guides-7
  Scenario: A block that must rest on attestation can't cite an analyst's work
    Given a configuration that says blocks of kind fx-key must rest on attestation, and a document that doesn't attest
    When a fx-key block and a fx-quote block each cite a unit of that document
    Then only the fx-key block is reported

  @AC-check_guides-8
  Scenario: A guide that needs a recorded sentence must cite one
    Given a configuration saying guides under a path need a fx-key block citing an utterance of at least two words from a document that attests
    When one guide has such a block, and others have none, one that doesn't resolve, one citing a single word, and one citing an analyst's work
    Then the first is not reported and each of the others is an error naming the guide

  @AC-check_guides-9
  Scenario: Some guides are exempt from the need
    Given a need whose configuration lists path patterns it leaves out and frontmatter values that exempt a guide
    When guides matching either have no qualifying block
    Then they are not reported for the need

  @AC-check_guides-10
  Scenario: A single segmented word can stand as a sentence, with a warning
    Given a need that says one word written with a segment marker inside it counts
    When a guide's only qualifying block cites an utterance of one such word
    Then the guide is not an error, and a "[WARN]" line says its sentence is a single word
    And a guide whose block cites one unsegmented word is still an error

  @AC-check_guides-11
  Scenario: Words the record marks as no evidence don't count toward a sentence
    Given an utterance of two words, one of which the project's layer marks as unresolved
    When a guide that needs a two-word sentence cites it
    Then the guide is reported

  @AC-check_guides-12
  Scenario: A guide the reader couldn't parse is reported
    Given a guide with a block that isn't valid YAML
    When the store is checked
    Then the problem is an error naming the guide and the line

  @AC-check_guides-13
  Scenario: A link must name a guide
    Given a configuration naming the frontmatter fields a link may name, and saying a guide's file name counts
    When a guide links to another guide's headword, to one of its variants, to its file name, and to a name no guide has
    Then only the last is reported, as an error naming the line of the link
    And links in guides outside the configured path are not checked

  @AC-check_guides-14
  Scenario: The command prints findings and counts, and fails on any error
    Given a store with a built database, guides and a guides configuration
    When "python scripts/check_guides.py --store STORE" is run on a store with errors
    Then it prints one line per finding and a last line with the numbers of guides, citing blocks, errors and warnings, and exits 1
    When it is run on a store with warnings only, or none
    Then it exits 0

  @AC-check_guides-15
  Scenario: The command can count unresolved citations by source
    Given a store whose guides cite sources the database doesn't hold
    When the command is run with "--sources"
    Then it also prints one line per such source with the number of citations of it, most first

  @AC-check_guides-16
  Scenario: The check needs a built database and a readable configuration
    Given a store with no database, or a guides configuration that isn't valid, or that names something the check doesn't know
    When the command is run
    Then it prints an "[ERROR]" line saying what is wrong and exits 1
    And a store with no guides configuration is checked for parse problems only

  @AC-check_guides-17
  Scenario: The check doesn't change the database
    Given a store with a built database
    When the store is checked
    Then the database file is byte for byte what it was

  @AC-check_guides-18
  Scenario: A link's target is read the way a writer writes it
    Given links that name a guide in code marks, in another case, with a closing full stop, with a bracketed description after the name, as one of two names joined by " / ", and followed by a phrase the configuration lists to drop
    When the store is checked
    Then none of them is reported
    And a link that still names no guide after all of that is reported

  @AC-check_guides-19
  Scenario: A variant written as a mapping is a name by its form
    Given a guide whose variants field holds a mapping with a form
    When another guide links that form
    Then the link is not reported

  @AC-check_guides-20
  Scenario: Every word of a constructed line must be placed
    Given a configuration naming a constructed block kind and its fields
    When a block's text has a word no unit records, no cell builds and no register lists
    Then the block is an error naming the guide, the line and the word's place in the text, never the word
    And a word recorded in the block's lect, built by a cell of it, or a headword, is not reported
    And a word the block's licence names with a reason is not reported

  @AC-check_guides-21
  Scenario: A word placed only in another lect is an error
    Given a constructed block labelled with one lect
    When a word of its text is recorded or built only in another lect
    Then the block is an error saying the word is outside the block's lect

  @AC-check_guides-22
  Scenario: A constructed line's frame must resolve
    Given constructed blocks whose frame cites a unit the database holds, a unit it doesn't, nothing, the word for no frame with a reason, and that word with none
    When the store is checked
    Then the second, third and fifth are errors, each saying what is wrong with the frame

  @AC-check_guides-23
  Scenario: A constructed block needs a text and a known lect
    Given a constructed block with no text, one whose lect label the configuration doesn't know, and one whose entry isn't a mapping
    When the store is checked
    Then each is an error naming the guide and the line

  @AC-check_guides-24
  Scenario: The command counts what became of constructed blocks
    Given a store whose configuration names a constructed block kind
    When the command is run
    Then before the last line it prints the number of constructed blocks, those with every word placed, those with a word unplaced or outside its lect, and those with a frame unresolved

  @AC-check_guides-25
  Scenario: A guide can be named by a name its file name gives it
    Given a link rule with an alias whose pattern matches file names that open with "fx-7-" and gives the name "topic-" followed by the rest
    And a guide in the file fx-7-things.md, and links to topic-things and to topic-nothing
    When the store is checked
    Then the first link names the guide and the second is an error
    And a file whose name the pattern doesn't match in full gets no such name

  @AC-check_guides-26
  Scenario: A link to a shape of a suffix family names the guide of the family's canonical shape
    Given a model file of suffix families where sfx-1 and sfx-2 are shapes of the family sfx-0, and a link rule that names the file
    And a guide whose headword is sfx-0, a guide that lists sfx-2 among its variants, and links to sfx-1, sfx-2 and sfx-9
    When the store is checked
    Then the link to sfx-1 names the guide of sfx-0, the link to sfx-2 names the guide that lists it, and the link to sfx-9 is an error
    And with no families file named in the rule the link to sfx-1 is an error too
    And a database built without the model stage has no families
