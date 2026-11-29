Feature: A reader can hear a marked word, and each of its syllables
  A learner reading a page wants to hear how a word of the lect sounds, whole and one
  syllable at a time, without the site publishing anybody's recorded voice. The sound is
  made in the reader's browser from the store's sound model, and is labelled as
  synthesised wherever it can be played. The kit holds the engine and none of the numbers:
  which segments are which class of sound, their targets and lengths, the pitch and every
  word shown come from the model tables and from the store's render/sound.yaml (format
  site-sound). Carries out knowledge/spec_build.md, "Rendering pages" and "The site
  shell". Examples use made-up graphemes, symbols and wording.

  @AC-syllable_sound-1
  Scenario: A store with no sound file gets no sound
    Given a store with no render/sound.yaml, and another whose file says enabled: false
    When the site's sound files are asked for and the sound step is applied
    Then no file is offered, no page is changed and nothing is reported

  @AC-syllable_sound-2
  Scenario: A file the kit can't read stops the render and names the key
    Given a render/sound.yaml that is not a mapping, or lacks the synthesised label, or names a class of sound the engine doesn't have, or a segment field the tables don't have
    When the file is loaded
    Then the render stops with a message naming render/sound.yaml and the key at fault

  @AC-syllable_sound-3
  Scenario: Each segment takes the engine class the store maps its description to
    Given segments whose manner the store calls "fx-shut" and "fx-hum", and a file mapping those to stop and nasal
    When the sound model is built
    Then each grapheme carries its class, its phonetic symbol, and whether the tables call it a vowel
    And a segment no mapping names, or whose symbol has no targets, carries no class

  @AC-syllable_sound-4
  Scenario: A number the model holds is read from where the store says it is
    Given a file that gives pitch as a section and key of the model's records, vowel targets as a record keyed by phonetic symbol, and lengths as a record keyed by grapheme of which only a listed few apply
    When the sound model is built
    Then the pitch, the targets and the listed lengths are the model's, over the file's borrowed defaults
    And a length the record holds but the list leaves out is not used

  @AC-syllable_sound-5
  Scenario: A number the store points to and the model lacks stops the render
    Given a file pointing to a section and key the model's records do not hold, or to a record that is not shaped as the file says
    When the sound model is built
    Then the render stops with a message naming render/sound.yaml, the key, and the section and key looked for

  @AC-syllable_sound-6
  Scenario: A sound with targets but missing a number its class needs stops the render
    Given a symbol with formant targets and no bandwidths or length, or a stop with no burst, or a burst with no burst levels for the voice
    When the sound model is built
    Then the render stops with a message naming the symbol's key and what it needs

  @AC-syllable_sound-7
  Scenario: Readings and the rules that are on are carried as the tables state them
    Given a reading of one segment before another, a rule that is on with an environment, and a rule that is off
    When the sound model is built
    Then the model lists the reading, and the rule that is on with its segments, result and environment unchanged
    And the rule that is off is left out, and the symbols its result would need are not asked for

  @AC-syllable_sound-8
  Scenario: Measured contours are carried by syllable count and long-vowel position
    Given contour cells with medians for pitch, loudness and length, and a cell that claims nothing
    When the sound model is built with contours asked for
    Then each cell with medians is in the model under its syllable count and position, and the empty cell is not
    And a store that does not ask for contours gets none

  @AC-syllable_sound-9
  Scenario: The site gets the model and the engine's files
    Given a store with sound on
    When the site's sound files are asked for
    Then they are sound/model.json and, under assets/, the engine's two scripts and its style
    And the model carries the store's statement of what the sound is, its wording, and the orthography the matching key uses

  @AC-syllable_sound-10
  Scenario: Pages with marked words are given the sound, and only those
    Given a rendered page at the top of the site and one in a folder, each with an element carrying data-syl, and a page with none
    When the sound step is applied
    Then each page with marked words links the engine's style and scripts and carries one mount naming the model, the words file and the store's wording, with paths that reach the site's top from where the page is
    And the store's note and its synthesised label are shown on the page, escaped
    And the page with no marked word is unchanged, and the step reports how many pages it gave sound

  @AC-syllable_sound-11
  Scenario: A second run replaces what the first wrote
    Given a page the sound step has been applied to, and a store whose wording then changes
    When the step is applied again
    Then the page has one set of links, one mount and one note, with the new wording
    And a marked page with no body is left alone and counted

  @AC-syllable_sound-12
  Scenario: A page with sound and no synthesised label is an error
    Given a rendered page whose mount lacks the label the store's wording requires, or whose note is missing where the store asks for one
    When the site's sound is checked
    Then an error names the page
    And a page with marked words and no mount is a warning, and a store with sound off is not checked

  @AC-syllable_sound-13
  Scenario: No recorded audio is published by the feature
    Given an audio file under the site's sound folder, and a page whose sound block refers to an audio file
    When the site's sound is checked
    Then each is an error naming the file or the page

  @AC-syllable_sound-14
  Scenario: A marked word with a grapheme the model gives no class is an error
    Given a page with marked words of which two hold a grapheme the model gives no class of sound, and a placeholder entry
    When the site's sound is checked
    Then one error names the page and the count, and never quotes a word
    And the placeholder is not counted, and with no words file the check says so as a warning

  @AC-syllable_sound-15
  Scenario: The engine renders a made-up word from the model alone
    Given a model with made-up graphemes of every class, and an entry of two syllables
    When the engine renders the entry
    Then it returns samples that are not silent, at the model's sample rate, about as long as the model's lengths add up to
    And rendering it again gives the same samples

  @AC-syllable_sound-16
  Scenario: An entry the model cannot sound is unspeakable
    Given an entry with a grapheme the model gives no class, the placeholder entry, and an empty entry
    When the engine is asked whether each can be spoken
    Then each answer is no, and rendering each returns nothing

  @AC-syllable_sound-17
  Scenario: Readings and rules apply in the browser as the tables state them
    Given a model with a reading of one grapheme before another and a rule with an environment
    When the engine transcribes an entry where both apply and one where neither does
    Then the segments and symbols are those lectkit's transcriber gives for the same tables

  @AC-syllable_sound-18
  Scenario: A syllable is sounded alone, as it is in its word
    Given an entry of two syllables where a rule changes a segment of the second because of the first
    When the engine renders the second syllable alone
    Then the samples are shorter than the whole word's and not silent
    And the changed symbol is the one sounded

  @AC-syllable_sound-19
  Scenario: A click on a marked word plays it and opens the syllable buttons
    Given a page with a mount and an element marked with two lect words and a placeholder between them
    When the reader clicks the second lect word
    Then that word is played, and one popover shows its syllables as buttons, a whole-word button, previous and next buttons, a close button and the store's synthesised label
    And clicking a syllable button plays that syllable, and the next button moves to the other lect word, never to the placeholder
    And a click where no word is found plays the first lect word

  @AC-syllable_sound-20
  Scenario: Marked words can be reached and played from the keyboard
    Given a page with a mount and marked elements, one of them inside a link
    When the page's sound starts
    Then each marked element outside a link can take focus, and Enter or Space on it opens the popover and plays its first lect word
    And Escape closes the popover and returns focus to the element

  @AC-syllable_sound-21
  Scenario: The scripts hold no wording and no sound table
    Given the engine's scripts as shipped
    When their text is read
    Then every word a reader sees comes from the mount's attributes, and the scripts pass a syntax check
    And the page script reports how many clips it has rendered and started

  @AC-syllable_sound-22
  Scenario: A sound the model writes with letters the orthography keeps apart is one sound
    Given a model whose sounds include "tq" and an orthography whose graphemes are "t", "q", "n", "g" and "ng"
    When a marked word spelled with "t" then "q" is read, and one with "n" and "g" held apart by the break marker
    Then "tq" is one segment with its own class, in the browser and in the check
    And "n" and "g" stay two segments, because together they are a grapheme the writer kept apart

  @AC-syllable_sound-23
  Scenario: A page whose script draws marked forms gets the sound
    Given a rendered page with no marked word that says its script draws marked forms
    When the sound step runs
    Then the page has the sound's links, mount and statement
    And the check holds it to the statement as it holds a page with marked words

  # A consonant's place, the pitch dip in a voiced consonant, and slow playback. Every
  # number is the store's or the model's; nobody has listened to what they produce.

  @AC-syllable_sound-24
  Scenario: A store can turn on the place rules
    Given a sound file whose `place` section is applied, by its own word or by where the model says so
    When the site is rendered
    Then the model file carries the rules with every number read: the places and classes shaped, how far inside its edges a consonant's edge formants sit, what makes a vowel front, the follow rules, the edges, the bursts and the nasal antiformants
    And each segment carries its place where the model gives one
    And a murmur zero in the rules takes the place of the voice's nasal zero
    And with the section not applied, or absent, the model file carries none of it
    And a value that is not what the rule needs stops the render, naming the key

  @AC-syllable_sound-25
  Scenario: A consonant's place shapes the vowels beside it
    Given place rules for a place and the engine's score of a word
    When a stop or nasal of that place stands between vowels
    Then its rows carry formants at their own edges: the edge facing each vowel follows that vowel's F2 inside the rule's range, with F3 the rule's gap above it, or the front gap and a raise beside a front vowel
    And an edge rule keyed by the consonant's grapheme sets the F2 facing the vowel before it, or after it, for the classes it names
    And a stop's burst takes its place's centre and bandwidth, or follows the next vowel's F2, with its level and unfiltered path moved by the rule
    And a nasal with an antiformant in the rules carries it
    And a consonant of a place or class the rules don't shape is left as it was

  @AC-syllable_sound-26
  Scenario: The synthesiser follows the place rows
    Given a score whose rows carry edge formants, burst offsets and a place antiformant
    When the clip's grid is built and rendered
    Then each formant tier has the row's edge values at its edges, the rule's distance inside them
    And the burst's level and unfiltered path are moved by the row's offsets
    And the clip is finite and the same twice, and differs from the clip without the place antiformant

  @AC-syllable_sound-27
  Scenario: The pitch dips in a voiced consonant inside a word
    Given a sound file with a dip and a word of a measured contour with a voiced stop between vowels
    When the word is scored
    Then the stop's closure carries the dip and the contour's pitch for its syllable
    And the pitch track falls the dip's depth at its point in the closure and is back at its return point, or stays down where no return is given
    And a stop at the start of a word, a voiceless one, and a word with no contour have no dip
    And where the dip has a recovery time the vowel after the stop starts that far down and comes back over it

  @AC-syllable_sound-28
  Scenario: A clip can be played slowly
    Given a sound file with a slow factor
    When a word is asked for slowly
    Then every row of its score is that factor longer, its pitch targets and formants unchanged, and the clip is cached apart from the clip at speed
    And the page's sound says it can play slowly; without a factor it says it can't and a slow request plays at speed
