Feature: The historical spellings page
  As a reader of old sources
  I want one page setting out how each recorder's letters are read into modern spelling
  So that I can check a reading against the rule that made it

  Carries out knowledge/spec_workflow.md, "Orthography and historical spelling search",
  as a page. Examples use abstract registers (fxreg1900) and made-up letters.

  @AC-page_spellings-1
  Scenario: Each register with rules gets a section listing its rules in the order written
    Given a register fxreg1900 with two grapheme rules
    When the spellings page is rendered
    Then the page has a section for fxreg1900 with the two rules in order, each showing its historical letters, modern letters, context and confidence

  @AC-page_spellings-2
  Scenario: Alternatives are shown separated by a slash
    Given a rule whose modern reading is two alternatives
    When the page is rendered
    Then the modern cell shows both, separated by a slash

  @AC-page_spellings-3
  Scenario: A rule's first example is shown
    Given a rule with two worked examples
    When the page is rendered
    Then the rule's row shows the first example's historical and modern forms

  @AC-page_spellings-4
  Scenario: The summary lists every register with its rule and word counts, oldest first
    Given a register dated 1900 with rules and words, and a register dated 1850 with words only
    When the page is rendered
    Then the summary lists the 1850 register first
    And the register with no rules has no section and no link

  @AC-page_spellings-5
  Scenario: A register is named by its author and year, or by the label the wording gives
    Given a register whose author field reads "Fx Author, of somewhere" and year 1900
    When the page is rendered
    Then it is named "Fx Author 1900"
    When the wording gives a label for that register
    Then it is named by the label

  @AC-page_spellings-6
  Scenario: A register with neither rules nor words isn't listed
    Given a register file with only a header
    When the page is rendered
    Then the register isn't on the page

  @AC-page_spellings-7
  Scenario: The summary shows the first clause of what a register says it records
    Given a register whose language field reads "Lect One (a note). More."
    When the page is rendered
    Then the summary shows "Lect One"
    When the wording gives a language label for that register
    Then the summary shows the label

  @AC-page_spellings-8
  Scenario: Titles the wording lists are dropped from a recorder's name
    Given a register whose author reads "Hon. Fx Author" and wording that lists "Hon." as a title to drop
    When the page is rendered
    Then the register is named "Fx Author" with its year

  @AC-page_spellings-9
  Scenario: The year in a register's own name comes before its stated date
    Given a register named fxreg1900 whose date field reads "1890-1900"
    When the page is rendered
    Then it is named with the year 1900

  @AC-page_spellings-10
  Scenario: Marks a register writes around letters aren't shown
    Given a rule whose context reads "before <a> and `b`"
    When the page is rendered
    Then the context shows "before a and b"
