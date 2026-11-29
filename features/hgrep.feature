Feature: Searching old sources by modern spelling
  As someone reading a lect's old written sources
  I want to search for a word by its modern spelling and find it however each recorder spelled it
  So that a word isn't missed because a recorder wrote it in their own system, and no single spelling system is built into the tool

  Carries out knowledge/spec_workflow.md, "Orthography and historical spelling search".
  Examples use the Japanese demo: modern kana spelling as the orthography, and a
  historical-kana register, kyukana, with the rules ふ → う, ひ → い, ゐ → い, を → お and
  けふ → きょう, and the word-list row てふてふ → ちょうちょう.

  @AC-hgrep-1
  Scenario: A grapheme rule finds a historical spelling of the modern word
    Given a file under corpus/kyukana1905/ holding the line いふ
    When hgrep searches that folder for いう
    Then the line いふ is printed

  @AC-hgrep-2
  Scenario: The modern spelling itself is still found
    Given a file under corpus/kyukana1905/ holding the line いう
    When hgrep searches that folder for いう
    Then the line いう is printed

  @AC-hgrep-3
  Scenario: A rule can map a sequence of graphemes
    Given a file under corpus/kyukana1905/ holding the line けふ
    When hgrep searches that folder for きょう
    Then the line けふ is printed

  @AC-hgrep-4
  Scenario: A word-list row finds a spelling the rules don't build
    Given a file under corpus/kyukana1905/ holding the line てふてふ
    When hgrep searches that folder for ちょうちょう
    Then the line てふてふ is printed

  @AC-hgrep-5
  Scenario: Graphemes come from the orthography file, longest first
    Given the demo orthography lists きょ as one grapheme as well as き and ょ
    And the register maps きょ, and nothing maps き on its own
    When hgrep shows the regex for きょう
    Then きょ is offered as one unit with its historical spellings

  @AC-hgrep-6
  Scenario: A break marker splits a would-be digraph
    Given a fixture orthography whose graphemes are a, b and ab, with break marker "."
    And a register mapping ab to x, and a to y
    When hgrep searches for a.b
    Then the regex offers y followed by b, and doesn't offer x

  @AC-hgrep-7
  Scenario: A segment marker may sit between graphemes in a written form
    Given the demo orthography lists "-" as a segment marker
    And a file under corpus/kyukana1905/ holding the line い-ふ
    When hgrep searches that folder for いう
    Then the line い-ふ is printed

  @AC-hgrep-8
  Scenario: Folding follows the orthography
    Given the demo orthography sets fold marks to false
    And a file holding the line がう
    When hgrep searches it for かう
    Then nothing is printed and the exit status is 1
    And with a fixture orthography that sets fold marks to true, ā is found by a search for a

  @AC-hgrep-9
  Scenario: Each file is searched with the register its folder names
    Given registers kyukana and kyukana1946
    And files under corpus/kyukana1905/, corpus/kyukana1946/ and corpus/notes/
    When hgrep searches corpus/ with --show-system
    Then the first file is tagged kyukana, the second kyukana1946, and the third ALL

  @AC-hgrep-10
  Scenario: A forced register overrides the folder
    Given a file under corpus/notes/ holding the line いふ
    When hgrep searches it for いう with --system kyukana
    Then the line いふ is printed, tagged kyukana when --show-system is given
    And an unknown --system name stops with an error pointing to --list-systems

  @AC-hgrep-11
  Scenario: A higher tier's rules are used only for that tier
    Given jp-a's layer of the kyukana register adds the rule ゑ → え
    And a file under corpus/kyukana1905/ holding the line こゑ
    When hgrep searches for こえ as jp-a
    Then the line こゑ is printed
    And when it searches as jp-open nothing is printed

  @AC-hgrep-12
  Scenario: The search reads only fields the schema declares
    Given a grapheme rule that names its spellings under a field the schema doesn't declare
    When hgrep loads the register
    Then that rule contributes nothing, and hgrep warns naming the register and the rule's id
    And a rule that declares its modern spelling empty contributes nothing, without a warning

  @AC-hgrep-13
  Scenario: A malformed register doesn't stop the search
    Given a register file that isn't valid YAML beside the kyukana register
    When hgrep searches
    Then it warns naming the bad file and searches with the others

  @AC-hgrep-14
  Scenario: Without an orthography the tool refuses to guess
    Given a project with registers and no paradigm/orthography.yaml
    When hgrep searches
    Then it stops with an error naming the missing file

  @AC-hgrep-15
  Scenario: Output and exit status follow grep
    Given files under corpus/kyukana1905/, one holding いふ on line 3 and one with no match
    When hgrep searches the folder for いう with -n, -c, -l, -L, -o or -C 1
    Then each prints what grep's flag of the same name prints
    And the exit status is 0 when any line matched and 1 when none did

  @AC-hgrep-16
  Scenario: Whole-word matching
    Given a file under corpus/kyukana1905/ holding the line いふ。 and the line いふこと
    When hgrep searches it for いう with -w
    Then いふ。 is printed and いふこと isn't

  @AC-hgrep-17
  Scenario: The registers can be listed
    When hgrep runs with --list-systems
    Then each register is listed with its count of grapheme mappings and word-list forms, then the ALL fallback

  @AC-hgrep-18
  Scenario: A segment marker at the edge of a rule's value marks a position
    Given the demo orthography lists "-" as a segment marker
    And a register rule mapping historical -ふ to modern -う
    When hgrep searches for いう
    Then the line いふ is printed

  @AC-hgrep-19
  Scenario: A register can name its own spelling column
    Given a register whose source header gives spelling_field as fx-as-written
    And a word-list row writing its spelling under fx-as-written
    When hgrep searches for that row's modern form
    Then a line holding the spelling written under fx-as-written is printed
