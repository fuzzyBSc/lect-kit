Feature: Attached identifiers
  As a person deciding what a higher tier releases to the tiers below it
  I want a list of the identifiers the tier writes only to attach to a record a lower tier holds, kept apart from the tier's own records and from identifiers whose words the tier also writes as content
  So that the tier can keep using a lower record's identifier and release it back, without releasing a restricted sense or any other content with it

  Carries out knowledge/spec_classification.md, "A higher tier never restates", "An attaching
  identifier is used, then released back" (project custodian's ruling, 2026-11-14).
  The command reads and lists. It never writes a release: a person reads every item and
  adds it to the tier's own accepted matches.

  @AC-attached_identifiers-1
  Scenario: An identifier that joins a lower record is attached, and one the tier adds is its own
    Given fx-open holds the records stemA-lex and stemB-lex in lexicon/fx-nouns.yaml
    And fx-a's file at the same path adds a sense to stemA-lex and adds the record stemC-lex
    When the attached identifiers of fx-a are listed
    Then stemA-lex is listed as attached, with fx-open, the file, the list and its line in fx-a's file
    And stemC-lex is listed as added and is not a release candidate
    And the report counts both for fx-open and for the file

  @AC-attached_identifiers-2
  Scenario: The lower tier named is the lowest one whose layer wrote the record
    Given fx-open holds stemA-lex, fx-a adds stemC-lex, and fx-b sees both
    And fx-b's file attaches to stemA-lex and to stemC-lex
    When the attached identifiers of fx-b are listed
    Then stemA-lex is listed under fx-open and stemC-lex under fx-a
    And an identifier fx-a also repeats is still listed under fx-open

  @AC-attached_identifiers-3
  Scenario: A renamed record is attached through its old identifier
    Given fx-open holds the record stemN-lex, which replaces stemA-lex
    And fx-a's file still writes stemA-lex to add a sense
    When the attached identifiers of fx-a are listed
    Then stemA-lex, the identifier fx-a writes, is listed as attached under fx-open

  @AC-attached_identifiers-4
  Scenario: An identifier whose words the tier also writes as content is flagged
    Given fx-a attaches to stemA-lex, stemB-lex, stemD-lex, stemE-lex, stemF-lex and stemG-lex
    And fx-a also writes the words of stemA-lex as a value of another record, in another letter case
    And fx-a adds a record identified by stemB-lex in another file, writes stemD-lex as a mapping key, stemE-lex as a comment and stemF-lex as a whole line of a text file
    And a term register of fx-a matches stemG-lex
    When the attached identifiers of fx-a are listed
    Then each of the six is flagged with its reason, and the file and line of the other place where there is one
    And an identifier whose words only stand inside a longer value is not flagged
    And an identifier that attaches in two files is not flagged for that

  @AC-attached_identifiers-5
  Scenario: An identifier that can't be written as a release item is flagged
    Given fx-a attaches to a record whose identifier ends with a hyphen
    And to one whose identifier begins lexeme:
    When the attached identifiers of fx-a are listed
    Then both are flagged, since the first would release the free word and the second would be read as a lexeme release

  @AC-attached_identifiers-6
  Scenario: An identifier the tier has already released is marked and left out of the proposal
    Given fx-b attaches to stemA-lex of fx-open and stemC-lex of fx-a
    And fx-b's accepted matches release stemA-lex to fx-open and stemC-lex to fx-open, which fx-a sees
    When the attached identifiers of fx-b are listed
    Then both are marked as released and neither is in the proposed release
    And a lexeme release of the same id releases no identifier

  @AC-attached_identifiers-7
  Scenario: A list that stacks by value contributes nothing
    Given a format whose senses list has no identifier
    And fx-a restates a sense fx-open holds and adds another
    When the attached identifiers of fx-a are listed
    Then no sense is listed as attached or as added

  @AC-attached_identifiers-8
  Scenario: The proposed release has the shape of an accepted-matches file
    Given fx-b has attached identifiers under fx-open and fx-a, one of them flagged and one already released
    When the command runs with --yaml
    Then it prints each lower tier with the sorted list of its identifiers that are neither released nor flagged
    And the text loads as a grant file and each item is read back as the identifier's words

  @AC-attached_identifiers-9
  Scenario: A report file goes under the tier's own reports folder or outside every store
    Given the command runs for fx-a with --out
    When the file is in fx-a's .lectkit/reports folder or outside every store
    Then the report is written there
    When the file is elsewhere in fx-a's store or in fx-open's store
    Then the command stops with exit code 1 and writes nothing

  @AC-attached_identifiers-10
  Scenario: Nothing is written without --out
    Given stores for fx-open and fx-a with a layered file
    When the command runs without --out, with and without --yaml
    Then no file in any store or beside the register is created or changed

  @AC-attached_identifiers-11
  Scenario: A tier with no lower tier or no layered file has empty lists
    Given fx-open sees no tier, and fx-a holds no file that fx-open also holds
    When the attached identifiers of each are listed
    Then each report holds no attached and no added identifier, and the proposed release is empty

  @AC-attached_identifiers-12
  Scenario: An error names a tier and a file, never content
    Given a layered file whose layers don't compose, or a file of the tier that isn't valid YAML
    When the command runs
    Then it stops with exit code 1 and an error that names the tier and the file and none of the file's text
    And an unknown tier, a register with problems, a missing term register and an unreadable accepted-matches file stop it the same way

  @AC-attached_identifiers-13
  Scenario: An absent lower store is reported, never passed
    Given fx-b sees fx-open and fx-a, and fx-a's store is not on this machine
    When the command runs for fx-b
    Then it reports fx-a as absent and exits with code 2, since an attached identifier may be missing

  @AC-attached_identifiers-14
  Scenario: An identifier the scan never screens needs no release
    Given fx-a attaches to records identified by a number and by a single letter
    When the attached identifiers of fx-a are listed
    Then both are listed as never screened and neither is in the proposed release

  @AC-attached_identifiers-15
  Scenario: A file no format claims is listed and not read as a layer
    Given fx-open and fx-a both hold notes/fx-extra.yaml, which no format claims
    And both hold a file the project's format map gives a format
    When the attached identifiers of fx-a are listed
    Then notes/fx-extra.yaml is listed as unread and contributes no identifier
    And the mapped file's records are listed, and so are the paths fx-a repeats in the format map

  @AC-attached_identifiers-16
  Scenario: Only the tier's material counts as content
    Given fx-a attaches to stemA-lex
    And fx-a writes its words in a file it lists as not its material, under a field it lists as structure, and in its draft grants
    When the attached identifiers of fx-a are listed
    Then stemA-lex is not flagged
