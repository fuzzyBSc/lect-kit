Feature: A guide a higher tier adds to
  As a project custodian whose community holds material at several tiers
  I want a higher tier to keep, at the same path, only what it adds to a lower tier's guide
  So that what a lower tier may not hold is still kept and rendered for the readers of the tier it belongs to

  Carries out knowledge/spec_classification.md, "Layered files", for guides
  (lectkit/guide_layers.py; the view in lectkit/audience.py). A higher tier's copy of a
  guide is a layer: it holds the frontmatter fields it adds and, under each section
  heading, the blocks and paragraphs it adds there. A layer never changes or reorders
  what a lower tier wrote.

  @AC-guide_layers-1
  Scenario: A higher tier's additions go to the end of the section they name
    Given a guide in fx-open with an opening and two sections, and a copy in fx-a holding a paragraph before any heading, a block under the first section's heading, and a new section
    When the view is composed for audience fx-a
    Then the view's guide holds the lower guide's lines in their order, with the paragraph at the end of the opening, the block at the end of the first section, and the new section after the last
    And a line that looks like a heading inside a fenced block opens no section
    And the guide in fx-open's own store is unchanged, and a view for fx-open alone holds it as it is

  @AC-guide_layers-2
  Scenario: A layer's frontmatter only adds
    Given a guide in fx-open whose frontmatter has a headword and a list of variants, and a copy in fx-a whose frontmatter adds a field and a variant
    When the view is composed for audience fx-a
    Then the view's guide has the headword, both variants with the lower tier's first, and the added field
    When fx-a's copy gives the headword another value
    Then composing stops with an error naming the guide, the field and the tier

  @AC-guide_layers-3
  Scenario: The store says which line opens a section
    Given a store whose guide settings give a heading pattern for bold lines in capitals
    When a guide two tiers hold is composed
    Then a section opens on a line the pattern matches and is named by its first group
    And where the settings give a pattern for some guides only, the first whose path pattern matches a guide is used
    And with no pattern for a guide, a section opens on a markdown heading line
    And a pattern that isn't one, or has no group, stops the consumer with an error naming the settings file

  @AC-guide_layers-4
  Scenario: A layer that can't be placed stops the consumer
    Given a lower guide that has two sections under one heading
    When a higher tier's copy adds under that heading
    Then composing stops with an error naming the guide and the tier, and never the heading or any text
    And a copy whose frontmatter isn't valid, isn't a mapping or is never closed stops it the same way

  @AC-guide_layers-5
  Scenario: Three tiers add in the order the register sets
    Given fx-open's guide, and copies in fx-a and in fx-c, which sees both
    When the view is composed for fx-c
    Then each section holds fx-open's lines, then fx-a's, then fx-c's
    And a view for fx-a holds nothing fx-c added

  @AC-guide_layers-6
  Scenario: A layer names a lower section by its heading's code and doesn't write the heading
    Given a guide in fx-open with two sections, and a copy in fx-a that holds a line with the code of the second section's heading and a paragraph under it
    When the view is composed for audience fx-a
    Then the paragraph is at the end of that section, under the heading as fx-open writes it, and the line with the code isn't in the view
    And that holds where the store's sections open on a pattern of its own
    And a line with a code no section of the guide has stops composing with an error naming the guide and the tier, and never the code
    And such a line inside a fenced block opens no section
