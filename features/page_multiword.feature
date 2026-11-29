Feature: The multi-word patterns page
  As a learner or a reviewer of the model
  I want one page setting out each pattern that spans more than one word, with its test against recorded speech
  So that I can see what the model claims and where the record bears it out or contradicts it

  Carries out knowledge/spec_build.md, "Rendering pages". The page reads the model's
  construction tables and the derived stage's construction_verdict. Every label is the
  store's wording; names, meanings, claims and order are the tables'. Examples use
  abstract fixtures (constructions fx-give and fx-aux, roles r_one and r_two).

  @AC-page_multiword-1
  Scenario: Each construction of the file and sections the wording names is shown, in the tables' order
    Given a construction file with two constructions in one section and one in another, and a second file
    When the multi-word page is rendered with wording naming the first file and both sections
    Then the page shows the three constructions, section by section in the wording's order and within a section in the file's order
    And nothing of the second file

  @AC-page_multiword-2
  Scenario: A construction shows its name, frame and meaning
    Given a construction with a name, a gloss frame "<r_one> does to <r_two>" and a meaning
    When the page is rendered
    Then its heading is the name
    And the frame shows each role as a word in small capitals with no angle brackets
    And the meaning follows
    And a construction with no name is headed by its id

  @AC-page_multiword-3
  Scenario: Each role is listed with what it is and the forms it takes
    Given a construction with a core role r_one of macro-role M1 marked by slot s_one on host h1 or slot ns.s_two on host h2
    When the page is rendered with wording that names h1 as the host not worth saying
    Then the role's line reads "r one (m1, " and the wording's word for core
    And lists "s one" and "s two (h2)"
    And a role that isn't core carries the wording's word for optional
    And a slot the wording gives a label for is shown by that label

  @AC-page_multiword-4
  Scenario: A construction over linked words shows its two ends
    Given a construction whose row has a dependent and a head
    When the page is rendered
    Then it lists the dependent and the head under the wording's labels, each described by what the row says of it
    And where the wording gives its own label or description for that construction's end, that is shown instead

  @AC-page_multiword-5
  Scenario: A claim and what would show it wrong are shown under the wording's labels
    Given a construction with a claim and a falsifier, the claim quoting a form in backticks
    When the page is rendered
    Then both are shown under the wording's labels, the quoted form set as code

  @AC-page_multiword-6
  Scenario: A tested construction shows how the recordings bear on it
    Given a construction with verdicts: three hold, one refuted, one ambiguous and two unlinked
    When the page is rendered
    Then its line is the wording's pattern filled with 3 holding, 1 refuted and 3 undecided
    And a construction with no verdict has no such line

  @AC-page_multiword-7
  Scenario: Wording the page needs and lacks stops the render
    Given wording that names no construction file, or lacks a label a shown construction needs
    When the page is rendered
    Then the render stops, naming the page and the key

  @AC-page_multiword-8
  Scenario: An introduction and section headings are shown where the wording gives them
    Given wording with an introduction and a heading for one of two sections
    When the page is rendered
    Then the introduction is above the constructions and the heading above its section's
    And the other section has no heading
