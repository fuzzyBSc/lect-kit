Feature: The minimal pairs page
  As a learner
  I want the recorded words that differ in one sound set side by side, contrast by contrast
  So that I can see which sounds keep two words apart, in words speakers were recorded using

  Carries out knowledge/spec_build.md, "Rendering pages". The page reads the model's
  lexeme and orthography tables, the derived stage's lexeme_attestation and
  syllabification, and the cells and join stages' tables for bound bases. A word's sounds
  are its graphemes under the store's orthography. Which contrasts are shown, and every
  label, are the store's wording. The page plays no sound and says so in the store's
  words. Examples use abstract headwords (pano, paano), graphemes and lects fx1 and fx2.

  @AC-page_minimal_pairs-1
  Scenario: Two recorded words that differ in one sound of a named contrast are a pair
    Given wording with a contrast called length that names the sounds a and aa
    And lexemes with headwords pano and paano, each attested in a lect
    When the minimal pairs page is rendered
    Then the page shows the pair under the contrast's title, with the number of its pairs
    And the sound that differs is marked in each word
    And the page reports the number of pairs

  @AC-page_minimal_pairs-2
  Scenario: Words that differ otherwise are no pair
    Given recorded words that differ in a sound no contrast names, in two sounds, or in the number of their sounds
    When the page is rendered
    Then none of them is shown as a pair

  @AC-page_minimal_pairs-3
  Scenario: Only a lexeme recorded in one of the wording's lects is a word
    Given a lexeme attested in fx1, a lexeme attested only in a lect the wording doesn't list, and a lexeme attested nowhere
    When the page is rendered
    Then only the first is among the words
    And each word shows its gloss and the names of the lects it is recorded in, in the wording's pattern

  @AC-page_minimal_pairs-4
  Scenario: A word is its headword with the segment markers taken out
    Given a lexeme whose headword is pa-no
    When the page is rendered
    Then the word is shown as pano, and its headword as the register writes it beside its gloss
    And a part of speech the wording has a note for shows that note
    And a headword with the break marker between two letters keeps them two sounds

  @AC-page_minimal_pairs-5
  Scenario: Names and bound bases are left out where the wording asks
    Given wording that leaves out capitalised headwords and lexemes whose cell s-bare is impossible in every lect
    And a lexeme with a capitalised headword and a lexeme whose s-bare cells are all impossible
    When the page is rendered
    Then neither is among the words
    And without that wording both are

  @AC-page_minimal_pairs-6
  Scenario: Lexemes spelt alike are senses of one word
    Given two lexemes with the headword pano and different glosses
    When the page is rendered
    Then the word pano shows both, each with its own gloss and lects

  @AC-page_minimal_pairs-7
  Scenario: A pair the register calls one word is left out
    Given lexemes pano and paano where paano is listed as a variant of pano's lexeme
    When the page is rendered
    Then the pair is not shown
    And the page counts one pair left out as one word

  @AC-page_minimal_pairs-8
  Scenario: A pair with a meaning in common is left out
    Given lexemes pano glossed "thing, item" and paano glossed "Item; other"
    And wording whose meaning separators are the comma and the semicolon
    When the page is rendered
    Then the pair is not shown
    And the page counts one pair left out for a shared meaning

  @AC-page_minimal_pairs-9
  Scenario: A word shows its syllables where the build has them
    Given a syllabification row for pano
    When the page is rendered
    Then the word shows its syllables under it
    And a word with no row shows none

  @AC-page_minimal_pairs-10
  Scenario: The page plays no sound and says so
    Given wording with a note that the page has no audio
    When the page is rendered
    Then the note is shown under the lede
    And the page holds no script and no audio

  @AC-page_minimal_pairs-11
  Scenario: A contrast with no pair is not shown
    Given a contrast no two recorded words bear out
    When the page is rendered
    Then its title is nowhere on the page
    And where no contrast has a pair the page says so in the wording's words

  @AC-page_minimal_pairs-12
  Scenario: Wording the page can't do without stops the render
    Given wording with no contrasts
    When the page is rendered
    Then the render stops, naming the page and what is missing
    And wording with no lects, a contrast with no title, or no pattern for a sense stops it too

  @AC-page_minimal_pairs-13
  Scenario: The page opens with a listening drill where the site has sound
    Given wording with the words of a drill, a store whose words are marked and whose sound is on
    When the page is rendered
    Then the page has the drill's mount, hidden and marked as drawing marked forms, a data block and the kit's script
    And the data holds the wording, the contrasts, each word of a pair once with its spelling, language tag, syllables and sense lines, and each pair by its contrast and its two words
    And the list of pairs still follows
    And each word of the list is marked whole, around the sound that differs, so the site's sound plays the word and not a piece of it

  @AC-page_minimal_pairs-14
  Scenario: With no sound there is no drill
    Given wording with the words of a drill
    When the page is rendered for a store whose words aren't marked, or that has no sound
    Then the page has no drill, no script and no data, and says in its counts that the drill was left out
    And a pair with a word the model can't divide is left out of the drill and counted
    And drill wording that lacks one of its words stops the render, naming it

  @AC-page_minimal_pairs-15
  Scenario: A learner hears one of a pair and picks which it was
    Given a rendered page with a drill, opened in a browser where the site's sound is ready
    Then the drill shows the statement that the sound is synthesised, the two words marked as the site's words are, and a stand-in for the word to pick
    And the word to pick is nowhere in the drill's controls until the pick
    When the learner presses play
    Then the site's sound is asked to play one of the two words by its syllables
    When the learner picks
    Then the page says whether that was the word, in the wording's words, and shows it
    And choosing a contrast keeps the rounds to that contrast's pairs
    And nothing is stored in the browser
    And where the sound never becomes ready the drill stays hidden

  @AC-page_minimal_pairs-16
  Scenario: The drill's script holds no words
    Given the drill's script as shipped
    When its text is read outside its comments
    Then it has no text of its own to show, and it passes a syntax check

  @AC-page_minimal_pairs-17
  Scenario: The drill can play the word slowly
    Given a drill whose wording names a slow button, on a site whose sound has a slow factor
    When the learner presses the slow button
    Then the word to pick is played from its entry, every stretch of it that factor longer
    And with no slow wording, or no slow factor in the sound, there is no such button
