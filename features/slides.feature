Feature: Slide decks from guides
  As a teacher standing in front of a class
  I want a guide written as slides to become a deck I can step through and print
  So that what goes on the screen is held to the record exactly as a dictionary entry is

  Carries out knowledge/spec_build.md, "Rendering guides", family kind `slides`. A slide
  guide is a guide like any other: its blocks render through the store's block renderers
  and carry the one citation line. The line that starts a slide, the folder and every word
  are the store's. Sound comes only through the media manifest (features/media.feature).
  Examples use made-up guides, block kinds (fx-quote, fx-clip) and clips.

  @AC-slides-1
  Scenario: Each slide break starts a section, and what comes before the first is left out
    Given a slides family whose break pattern matches a comment line
    And a guide with a note to its writers, then three slides
    When the guides are rendered
    Then the deck page has three slide sections, numbered in order, each with its own id
    And the note before the first break is not on the page
    And the page's title is the first heading of the first slide

  @AC-slides-2
  Scenario: A cited line on a slide is rendered as it is on any guide page
    Given a slide holding a citing block that resolves to a unit
    When the guides are rendered
    Then the slide shows the block's text and gloss and the one citation line
    And a block whose unit isn't held shows the wording's "not held" note and none of its text

  @AC-slides-3
  Scenario: The family's page lists its decks
    Given two slide guides
    When the guides are rendered
    Then the family's page links each deck by its title, and each deck links back
    And a guide with no slide break is not written and is counted

  @AC-slides-4
  Scenario: The deck steps one slide at a time and prints one slide a page
    Given a rendered deck
    When it is opened
    Then the page links the kit's slide script and carries its style, with a rule that prints each slide on its own page
    And the script holds no wording
    And without the script every slide is shown in order

  @AC-slides-5
  Scenario: A slide plays a clip only through the media manifest
    Given a slides family that names an audio block kind and its clip field
    And a slide with an audio block naming a published clip, and one naming a clip that is held back
    When the guides are rendered
    Then the first shows a player for the clip's site file, with the clip's text and its voice's name, and the file is on the site
    And the second shows nothing and is counted
    And a guide page of another family treats that block kind as it treats any kind the store hasn't mapped

  @AC-slides-6
  Scenario: A slides family the kit can't read stops the render
    Given a slides family with no break pattern, or one that isn't a pattern
    When the configuration is read
    Then it stops with an error naming the family
