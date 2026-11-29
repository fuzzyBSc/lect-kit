Feature: Reading a guide
  As a check or a renderer that needs a guide's content
  I want one reader for a guide's frontmatter, its data blocks and its links
  So that every consumer reads a guide the same way and no guide content needs to be in the database

  Carries out knowledge/spec_build.md, "Stages and their tables" (guides are read from the
  file by consumers). Examples use made-up block kinds and abstract labels.

  @AC-guides-1
  Scenario: Frontmatter is read as data
    Given a guide that opens with frontmatter giving a headword and a nested mapping
    When the guide is read
    Then its frontmatter holds both, and its body starts after the closing fence

  @AC-guides-2
  Scenario: A guide with no frontmatter, or an unclosed one, has none
    Given a guide that starts with a heading, and one whose opening fence is never closed
    When each is read
    Then each has empty frontmatter and its whole text as body
    And the unclosed one records a problem at line 1

  @AC-guides-3
  Scenario: A fenced block with a kind is read as data, with its line
    Given a guide with a fenced block of kind fx-example holding a mapping
    When the guide is read
    Then it has one block of kind fx-example with that mapping and the line its fence opens on

  @AC-guides-4
  Scenario: A block holding a list gives one item per entry
    Given a fenced block of kind fx-example holding a list of two mappings
    When the guide is read
    Then the block's items are the two mappings

  @AC-guides-5
  Scenario: A fence with no kind is code, not data
    Given a guide with a plain fenced block holding text that looks like a mapping
    When the guide is read
    Then it has no blocks

  @AC-guides-6
  Scenario: A block that isn't valid data is a problem, not a crash
    Given a fenced block of kind fx-example whose content isn't valid YAML, and one holding a bare word
    When the guide is read
    Then each is recorded as a problem with its line, and neither is a block

  @AC-guides-7
  Scenario: Links are found outside blocks, with their labels
    Given a guide whose prose links to [[stemA]] and [[stemB|a label]], and whose block text holds [[stemC]]
    When the guide is read
    Then its links are stemA with no label and stemB with its label, each with its line

  @AC-guides-8
  Scenario: The body without blocks keeps its line numbers
    Given a guide with a block between two paragraphs
    When the guide is read
    Then the prose-only text has the same number of lines as the body, with the block's lines blank

  @AC-guides-9
  Scenario: Guides are found under the stores an audience reads
    Given two stores that each hold a guide under guides/, and a file that isn't markdown
    When the guides are listed for those stores
    Then both guides are returned with their store's tier and store-relative path, in path order
    And the other file isn't

  @AC-guides-10
  Scenario: The same guide path in two stores is an error
    Given two stores that both hold guides/fx/one.md
    When the guides are listed
    Then it stops with an error naming the path
