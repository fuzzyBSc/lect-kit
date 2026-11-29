Feature: Words of the lect are marked on every page
  A reader, a screen reader, a braille transcriber and the page's sound all need to know
  which words on a page are in the lect and how each divides into syllables. One function
  marks them, for the guide pages and the database pages alike, so a form looks the same
  to all of them wherever it is printed. Which text is lect material, the language tag of
  each lect and the mark between syllables are the store's, in render/words.yaml. Carries
  out knowledge/spec_build.md, "Marking the words of the lect".

  @AC-word_tagging-1
  Scenario: A store with no tagging file renders as before
    Given a store with no render/words.yaml
    When its pages are rendered
    Then no element carries a syllable attribute and no words file is written

  @AC-word_tagging-2
  Scenario: A form holder takes the language tag and its words' syllables
    Given a page whose code element holds "tika lomi" and nothing else
    And the model's syllable rules divide them "ti-ka" and "lo-mi"
    When the page is rendered with the syllable mark "·"
    Then the element carries the default language tag and data-syl "ti·ka lo·mi"
    And no element is added to the page

  @AC-word_tagging-3
  Scenario: In a holder that also holds other words, only the lect's words are tagged
    Given a form holder with the text "tika (see xyz)" where x, y, z, s and e are no graphemes
    When the page is rendered
    Then "tika" is in its own span with the language tag and the data-syl "ti·ka"
    And the holder carries no language tag and no data-syl, so "see" and "xyz" sit under neither

  @AC-word_tagging-4
  Scenario: A holder with no lect word is left alone
    Given a code element holding "xyz.md"
    When the page is rendered
    Then the element carries no language tag and no syllable attribute

  @AC-word_tagging-5
  Scenario: The mark between syllables stands in for the break marker
    Given graphemes "n", "g" and "ng" and the break marker "."
    And a form holder with the text "min.go"
    When the page is rendered
    Then its data-syl is "min·go"
    And the matching key of "min·go" is "min.go", the key of the word as written

  @AC-word_tagging-6
  Scenario: A segmented form is divided as the word it spells
    Given a form holder with the text "tika-lo"
    When the page is rendered
    Then its data-syl is "ti·ka·lo"

  @AC-word_tagging-7
  Scenario: A lect's own language tag is used where the lect is known
    Given the store gives lect fx1 the tag "und-x-fx1"
    And a form holder inside an element with data-lect "fx1", and another inside an element whose lang is "und-x-fx1"
    When the page is rendered
    Then both holders carry lang "und-x-fx1"
    And a holder that already has a lang keeps it

  @AC-word_tagging-8
  Scenario: A known word in running text is wrapped
    Given the store asks for words in running text to be tagged
    And "tika" is a headword of the model and "lomi" is a form its cells build
    And a paragraph "The word tika and Lomi, but not kati."
    When the page is rendered
    Then "tika" and "Lomi" are each in a span with the language tag and their syllables
    And "kati", which the model does not know, is left as text

  @AC-word_tagging-9
  Scenario: Running text is not searched unless the store asks
    Given a words file with no prose section
    When a paragraph naming a headword is rendered
    Then the paragraph is unchanged

  @AC-word_tagging-10
  Scenario: Words the store lists as not of the lect are never tagged
    Given the store's list of words that are not lect words holds "mimo", from a section of the model and from its own list
    When a paragraph and a form holder each holding "mimo" are rendered
    Then neither is tagged

  @AC-word_tagging-11
  Scenario: A short word in running text needs to be a headword
    Given the store sets two syllables as the least for a word in running text, and shorter headwords allowed
    And "ko" is a headword and "ti" is only a form
    When a paragraph holding both is rendered
    Then "ko" is tagged and "ti" is not

  @AC-word_tagging-12
  Scenario: Structure and script are never tagged
    Given a page with a headword inside a script, a style, a pre, a nav, a button, a comment and a tag the store lists under skip
    When the page is rendered
    Then none of them is changed

  @AC-word_tagging-13
  Scenario: A holder with markup inside has its words wrapped one by one
    Given a code element holding "tika" followed by a strong element holding "lomi"
    When the page is rendered
    Then each word is in its own tagged span and the code element carries no syllable attribute

  @AC-word_tagging-14
  Scenario: The store chooses the form holders
    Given a words file whose holders are "td.form" and "tr.line>td"
    When a page with a td of class form, a td in a tr of class line, and a code element is rendered
    Then the two cells are tagged and the code element is not

  @AC-word_tagging-15
  Scenario: A word the model cannot divide is not tagged and is counted
    Given a model with no syllable rules
    When a form holder with a lect word is rendered
    Then the holder is not tagged and the page reports one form with no syllables

  @AC-word_tagging-16
  Scenario: Pages the store leaves out are not tagged
    Given a words file that skips "plain/*"
    When a guide page under plain/ and one elsewhere are rendered
    Then only the other is tagged

  @AC-word_tagging-17
  Scenario: The browser gets the orthography and the script that reads it
    Given a store with a words file
    When its pages are rendered
    Then assets/words.json holds the graphemes, the break marker, the segment markers, the folding, the syllable mark and the placeholder
    And assets/lk_words.js is written, holding no grapheme

  @AC-word_tagging-18
  Scenario: A citing block's line carries its lect's tag
    Given a guide with a quoted line whose unit is in lect fx1
    When the guide is rendered
    Then the line's code element carries lect fx1's language tag

  @AC-word_tagging-19
  Scenario: A words file the kit cannot read stops the render
    Given a words file that is no mapping, names a key the kit doesn't have, gives no default language tag, or gives a syllable mark that is no segment marker of the orthography
    When the pages are rendered
    Then the render stops, naming the file and what is wrong

  @AC-word_tagging-20
  Scenario: The check passes a site whose tags the model bears out
    Given a rendered site whose every tagged word has the syllables the model gives
    When the site is checked
    Then the word check reports nothing

  @AC-word_tagging-21
  Scenario: The check finds a tag the model did not produce
    Given a rendered page where one word's syllables were changed by hand, and another element lists fewer entries than it has words
    When the site is checked
    Then each is an error naming the page and never the word

  @AC-word_tagging-22
  Scenario: The check finds a syllable list that spells another word
    Given a rendered page where a tagged word's entry has lost the break between "n" and "g"
    When the site is checked
    Then it is an error, because the entry's key is not the word's key

  @AC-word_tagging-23
  Scenario: The browser's key agrees with the kit's on every tagged form
    Given a rendered site with tagged words
    When the site is checked on a machine with Node
    Then the script's words, keys and stripped forms for every tagged text equal the kit's
    And a script that keys a form differently is an error naming how many forms differ

  @AC-word_tagging-24
  Scenario: Without Node the browser's key is not checked, and the check says so
    Given a machine with no Node
    When the site is checked
    Then the word check gives a warning that the script was not run

  @AC-word_tagging-25
  Scenario: A spelling with no vowel in a syllable is not a word of the lect
    Given a form holder with the text "tk", whose letters are graphemes and none a vowel
    When the page is rendered
    Then the holder is not tagged, and it is not counted as a form the model could not divide

  @AC-word_tagging-26
  Scenario: A page can ask for the marks of a form its script will draw
    Given a store whose word-tagging file is on, and a page that asks for the marks of "tika-lomi", of "tk" and of a word in lect fx1
    When the page is rendered
    Then it is given the language tag and the syllables a holder with that text would carry
    And nothing for the text with no word of the lect, and the lect's own tag for the lect
    And with no word-tagging file it is given nothing
