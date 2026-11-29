Feature: The flashcard browser and its decks
  As a learner
  I want the project's flashcards on the site, deck by deck, and a package I can load into a flashcard program
  So that I can practise in a browser or in the program I already use, with the same cards

  Carries out knowledge/spec_build.md, "Flashcards (a consumer)". The cards are plain text
  in the store: cards/types.yaml (format card-types), cards/notes/*.yaml (format card-notes)
  and cards/decks.yaml (format card-decks). Every note has a tier, and a note of a tier
  the audience doesn't read is not rendered. A card's sound is a clip of the media
  manifest (features/media.feature). Every word on the pages is the store's. Examples use
  made-up note types (fx-basic), fields (Front, Back), decks (d1), notes and tiers.

  @AC-cards-1
  Scenario: A store with no decks has no card pages
    Given a store with no cards/decks.yaml
    When the cards page is rendered
    Then it is not written, and that is counted

  @AC-cards-2
  Scenario: A published deck gets a page with a card for each template of each note
    Given a note type with two templates, and a deck marked for publishing with two notes
    When the cards page is rendered
    Then decks/d1.html holds a card for each note and template, in the notes' order, each with a front and a back
    And the cards page lists the deck by its name with its description, its number of cards in the wording's pattern, and a link to its page
    And a deck not marked for publishing has no page and is not listed, and is counted

  @AC-cards-3
  Scenario: A template is filled from the note's fields
    Given a template that names fields, the front side, a section shown when a field has content, a section shown when it has none, and a field through a filter
    When a card is made
    Then each field's value stands where it is named, and the back holds the front where it names the front side
    And a section is kept or dropped by whether its field has content
    And a text filter gives the field's value without markup, and a name that is no field gives nothing
    And a template whose front comes out empty makes no card

  @AC-cards-4
  Scenario: A note of a tier the audience doesn't read is not rendered
    Given a note whose tier the audience reads, and a note of another tier
    When the cards page is rendered
    Then only the first has a card, and the second is counted and appears in no page, list or package
    And a note with no tier stops the render, naming its file and id

  @AC-cards-5
  Scenario: A card's sound plays only through the media manifest
    Given a note whose field names a published clip, and a note whose field names a clip that is held back
    When the cards page is rendered
    Then the first card has a player for the clip's site file and the file is on the site
    And the second note has no card and is counted
    And in a deck that asks for silent cards the second note keeps its card, without the sound

  @AC-cards-6
  Scenario: A card's picture shows only through the media manifest
    Given a note whose field holds an image element naming a published picture by its file's name, one naming it by its id, one naming a picture that is held back, and one naming no picture of the manifest
    When the cards page is rendered
    Then the first two cards show the picture from its site file, with the description its file carries as the text for a reader who can't see it, and the file is on the site
    And a card whose front is a picture and nothing else is still a card
    And every other image element is left out and counted, and a note left with an empty front has no card
    And an image element a template writes is shown or left out by the same rule

  @AC-cards-7
  Scenario: The deck page works as a study page and as a plain list
    Given a rendered deck
    When it is opened
    Then the page links the kit's card script and passes it the wording for its controls as attributes
    And the script holds no wording
    And without the script every card is shown with its front and back
    And each note type's style applies only to cards of that type

  @AC-cards-8
  Scenario: Decks are listed for the chapters that teach them
    Given a deck that names two chapters
    When the cards page is rendered
    Then decks/chapters.json gives, for each chapter, the deck's id, name, page and number of cards

  @AC-cards-9
  Scenario: A deck can be downloaded as a package
    Given a deck marked for a package, with notes that have identifiers and dates of change
    When the cards page is rendered
    Then apkg/d1.apkg is a zip holding a collection of the deck's note types, notes and cards, a list of its media, and the media files
    And the collection's notes carry the store's identifiers, fields, tags and dates, and name each sound by its file in the package
    And only notes that have a card on the deck's page are in it
    And rendering twice from the same store gives the same file
    And the deck's row on the cards page links the package under the wording's label

  @AC-cards-10
  Scenario: The package writer is the only other code that writes a SQLite file
    Given the kit's code
    When it is searched for calls that open a database
    Then they are in the database helper, the audience database and the deck package writer only
    And the deck package writer never opens a store's database

  @AC-cards-11
  Scenario: Card sources the kit can't read stop the render
    Given a types, notes or decks file that is not valid, a note of an unknown type or deck, a note or deck id used twice, a field its type doesn't have, or a type with no template
    When the cards are read
    Then it stops with an error naming the file and the id, and never a field's text

  @AC-cards-12
  Scenario: Withdrawn decks leave nothing on the site
    Given a site rendered with a deck page and a package
    When the deck stops being packaged, then stops being published, then the store's decks file is removed
    Then the package, then the deck page and the chapters file, then the cards page itself are removed from the site

  @AC-cards-13
  Scenario: A card may name its sound by the clip's file name
    Given a published clip c1 whose file is rec/take-one.mp3, and a note whose field says [sound:take-one.mp3]
    When the cards page is rendered for a deck marked for a package
    Then the card has a player for the clip's site file, as it would had the field named c1
    And the package's note holds the field as the store wrote it, and the package's media holds the clip under take-one.mp3
    And a note that names the clip by its id is packaged with the same file name in its field
    And a note that names a held-back clip by its file name is left out, as it would be by id

  @AC-cards-14
  Scenario: A deck's package holds the pictures its cards show
    Given a deck marked for a package, a note showing a published picture p1 whose file is "pics/fx p1.jpg", and a note naming a withheld picture
    When the cards page is rendered
    Then the package's media holds the first picture under "fx p1.jpg" and the note's field names it that way
    And the second note's field is packaged without its image element, and that picture is not in the package
    And rendering twice from the same store gives the same file
