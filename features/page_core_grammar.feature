Feature: The core grammar paradigms page
  As a learner or a reviewer of the model
  I want one page setting out the suffix tables, the closed paradigms and every cell built for the closed-class words
  So that I can see what the model predicts for these words and which of it has been recorded

  Carries out knowledge/spec_build.md, "Rendering pages". The page reads the model, cells
  and join tables. Every label, heading, list of what to show and order of sections is
  the store's wording; the order of rows is the tables'. Examples use abstract fixtures
  (stems like pano, slots like s-one, lects fx1 and fx2).

  @AC-page_core_grammar-1
  Scenario: The suffix table has a row for each class of the rule file the wording names
    Given a rule file with classes c1 and c2 and slots s-one and s-two, where c2 has no rule for s-two
    When the core grammar page is rendered
    Then the table has a column for each slot in the order the rules give them
    And a row for each class in the order the rules give them, each suffix written by the wording's suffix pattern
    And the cell with no rule shows the wording's mark for nothing built

  @AC-page_core_grammar-2
  Scenario: A class is named by the wording's label, or by its name in the wording's pattern
    Given wording with a class pattern and a label for class c2
    When the page is rendered
    Then c1 is named by the pattern and c2 by its label
    And a class with a subtype is named with the subtype after it

  @AC-page_core_grammar-3
  Scenario: A suffix the wording lists as a mark for "not established" is shown as written
    Given a rule whose suffix is a mark the wording lists
    When the page is rendered
    Then the cell shows the mark alone, not in the suffix pattern

  @AC-page_core_grammar-4
  Scenario: The inventory lists the rules of each namespace the wording names
    Given forms whose steps use rules in namespaces n1 and n2, and wording naming n1 only
    When the page is rendered
    Then the inventory has a table for n1 with a row for each rule, in name order
    And each row shows the rule's shapes, the one reaching most lexemes first, and how many lexemes the rule reaches
    And no rule of n2 is listed

  @AC-page_core_grammar-5
  Scenario: Only forms in the lects the wording lists are counted and shown
    Given forms in lects fx1, fx2 and fx3 and wording listing fx1 and fx2
    When the page is rendered
    Then the lexeme tables have a column for fx1 and fx2 only, headed by the wording's label or the lect's name
    And a shape used only in fx3 isn't in the inventory

  @AC-page_core_grammar-6
  Scenario: A closed paradigm is a grid of families by cells
    Given a closed paradigm with two families and cells filled by lexemes
    When the page is rendered
    Then the grid has a row for each family in the table's order and a column for each cell in the cells' order
    And a column is headed by the wording's label for the cell, or by the cell's name
    And a filled cell shows the lexeme's headword and gloss

  @AC-page_core_grammar-7
  Scenario: A cell no lexeme fills is shown as a gap
    Given a cell with no lexeme, a cell whose lexeme this audience doesn't hold, and a family with no such cell
    When the page is rendered
    Then each of them shows the wording's word for a gap

  @AC-page_core_grammar-8
  Scenario: Lexemes are grouped by part of speech, in the wording's order
    Given lexemes with parts of speech p-one and p-two and wording listing a group for each
    When the page is rendered
    Then each group is a section with the wording's heading and introduction, its lexemes in headword order
    And a lexeme with both parts of speech is in the first group only
    And a lexeme of neither, or of another paradigm than the wording names, isn't on the page

  @AC-page_core_grammar-9
  Scenario: A lexeme's table has a row for each slot it has a form in
    Given a lexeme with forms in three slots, one of them with no surface
    When the page is rendered
    Then its table has a row for each of the two slots with a surface, in the order the cells were built
    And each cell shows the form's surface and its segmented spelling
    And a lect with no form in the slot shows the wording's mark for nothing built

  @AC-page_core_grammar-10
  Scenario: A row is labelled by the rules that built the form
    Given a form built by rules n1.r-one and n1.r_two
    When the page is rendered
    Then its row is labelled "r-one + r two"
    And a form with no steps is labelled by its slot's name
    And a slot the wording gives a label for is labelled by that

  @AC-page_core_grammar-11
  Scenario: Attested cells are marked and counted
    Given a lexeme with two forms, one attested
    When the page is rendered
    Then the attested cell is marked attested and the other predicted
    And the lexeme's summary line shows the wording's count pattern filled with its rows and its attested cells

  @AC-page_core_grammar-12
  Scenario: A group with no lexeme that has forms isn't shown
    Given a group whose only lexeme has no form with a surface
    When the page is rendered
    Then the group has no section and no entry in the contents

  @AC-page_core_grammar-13
  Scenario: Wording the page needs and lacks stops the render
    Given wording with no list of lects, or a group with no heading
    When the page is rendered
    Then the render stops, naming the page and the key

  @AC-page_core_grammar-14
  Scenario: Parts the wording doesn't ask for are left out
    Given wording with no rule file, no inventory, no closed paradigms and no groups
    When the page is rendered
    Then the page has its title and legend and none of those sections

  @AC-page_core_grammar-15
  Scenario: Wording may mark emphasis
    Given an introduction written with *asterisks* around a word and a less-than sign
    When the page is rendered
    Then the word is emphasised and the sign is escaped
