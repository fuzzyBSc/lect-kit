Feature: The sounds page
  As a learner or a reviewer of the sound model
  I want one page setting out the phonemes, the spelling readings, the sound changes, which sounds combine and the accent contours
  So that I can read what the model claims about sound without opening its files

  Carries out knowledge/spec_build.md, "Rendering pages", for the model stage's phon_segment,
  phon_resolution, phon_rule, phon_sequence and phon_contour tables, the derived stage's
  phon_example table, and the records of the file of format phonology kept in model_record.
  Every heading, label and sentence is the store's wording; the names of places, manners,
  lengths and word positions are the store's own, read from the tables. A section with
  nothing to show is left out. Examples use abstract fixtures (phonemes p, t, tt, a, aa;
  places fx-front and fx-back; manners fx-shut and fx-open; words pano, pana, tapa).

  # --- the phoneme charts ---------------------------------------------------------------

  @AC-page_phonology-1
  Scenario: Consonants are charted by manner and place under the wording's labels
    Given consonants p (fx-shut, fx-front) and t (fx-shut, fx-back), and wording that lists the places as fx-back then fx-front with a label each, and the manner fx-shut with a label
    When the sounds page is rendered
    Then the consonant chart has one row, headed by the manner's label, and a column per place in the wording's order, headed by the place's label
    And each cell shows the consonant's spelling and its phoneme between slashes

  @AC-page_phonology-2
  Scenario: A place or manner the wording doesn't list is still charted, under its own name
    Given a consonant whose place and manner the wording lists, and one whose place and manner it doesn't
    When the page is rendered
    Then the unlisted place is a further column and the unlisted manner a further row, each headed by its name as the table writes it
    And with no lists in the wording at all, rows and columns follow the order the segments are written in

  @AC-page_phonology-3
  Scenario: A second spelling of a phoneme shares its cell
    Given a segment tt recorded as the same as t
    When the page is rendered
    Then the cell of t shows "t / tt" and tt has no cell of its own

  @AC-page_phonology-4
  Scenario: A manner the wording lists and no consonant has gets no row
    Given wording that lists a manner no consonant has
    When the page is rendered
    Then the chart has no row for it

  @AC-page_phonology-5
  Scenario: Vowels are charted by length under the wording's columns
    Given a short vowel a and a long vowel aa, and wording that puts both in one labelled column and labels the two lengths
    When the page is rendered
    Then the vowel chart has a row per length and the column, under the wording's labels
    And each cell shows the vowel's spelling, its phoneme between slashes, its usual sound between brackets and its other sounds after the wording's word for "also"

  @AC-page_phonology-6
  Scenario: A vowel the wording puts in no column is still charted
    Given a vowel the wording's columns don't name
    When the page is rendered
    Then it is in a further column with no heading
    And with no columns or lengths in the wording, there is one column and a row per length under the length's own name

  @AC-page_phonology-7
  Scenario: A vowel's measured formants are shown where the wording says where they are kept
    Given a record of the phonology file holding measured values for the sound of a, and wording that names the record, the list in it and a sentence with places for the first two values
    When the page is rendered
    Then the cell of a shows the sentence with the two values
    And a vowel with no measured values shows none, and so does every vowel when the wording names no record

  # --- words ----------------------------------------------------------------------------

  @AC-page_phonology-8
  Scenario: Each sound is listed with words that hold it
    Given example words for the phoneme p and none for t
    When the page is rendered
    Then the row of p shows its words, shortest first, each with its phonemic and phonetic transcription
    And the row of t shows a dash

  @AC-page_phonology-9
  Scenario: A capitalised word isn't shown beside the same word in lower case
    Given the examples Pano and pano for one phoneme
    When the page is rendered
    Then only pano is shown

  @AC-page_phonology-10
  Scenario: A word of more than one syllable shows its syllables
    Given an example word pano whose syllables are stored as pa-no, and wording that says the stored break "-" is shown as "+"
    When the page is rendered
    Then "pa+no" is shown under the word
    And a word of one syllable shows no second line
    And with no such wording the syllables are shown as stored

  # --- spelling readings and sound changes -------------------------------------------------

  @AC-page_phonology-11
  Scenario: Each spelling reading is a row
    Given a reading of n as m before p or t, with an example
    When the page is rendered
    Then the row shows the wording's sentences with "n", "p or t" and "m" in their places, and the example

  @AC-page_phonology-12
  Scenario: Sound changes are listed in the order they are tried
    Given two rules, the first on by default with a rate of 0.471 and the second off with a status and no rate
    When the page is rendered
    Then the rules are rows in that order, each showing the phoneme between slashes, an arrow and the new sound between brackets
    And the first shows the wording for a predicted rule and "47%"
    And the second shows the wording for a rule left off, its status as written, and a dash for the rate
    And each row shows the rule's example words

  @AC-page_phonology-13
  Scenario: A rule that changes several phonemes shows each change
    Given a rule mapping p to one sound and t to another, where tt is the same as t
    When the page is rendered
    Then the row shows the change of p and the change of t, and nothing for tt

  @AC-page_phonology-14
  Scenario: A rule's environment is put in the wording's words
    Given wording with a sentence for each environment field, one for two fields together and one for a field's value
    When a rule's environment holds a list field, a true field, a valued field and the two fields together
    Then the row shows the sentences in the wording's order, separated by commas, with a list's values joined by the wording's "or"
    And a field the wording has no sentence for is shown as written, name and value
    And a rule with no environment shows the wording for "everywhere"

  # --- how sounds combine ----------------------------------------------------------------

  @AC-page_phonology-15
  Scenario: The sounds that begin and end a word, and the consonant pairs inside one
    Given sequence lists fx-first, fx-last and fx-mid, and wording that names them as the beginning, ending and inside lists
    When the page is rendered
    Then the page lists the first sounds of fx-first's pairs and the second sounds of fx-last's, each in the order the segments are written
    And a grid of consonants, without second spellings, has a tick where fx-mid holds the pair of the row's consonant then the column's

  @AC-page_phonology-16
  Scenario: A list the wording doesn't name isn't shown
    Given wording that names no inside list
    When the page is rendered
    Then the page has no grid

  # --- accent -----------------------------------------------------------------------------

  @AC-page_phonology-17
  Scenario: Each accent contour is a row
    Given a contour for two syllables with no long vowel whose median pitch is 0.2 then -0.2, one for two syllables with the long vowel in syllable 1 that claims nothing, and wording that labels the first position
    When the page is rendered
    Then the rows are in order of syllable count, then position
    And the first position is shown by its label and the other by the wording's sentence with the position in it
    And the pitch is shown as "+0.2 · -0.2", and the contour that claims nothing shows the wording for that

  # --- the page as a whole ----------------------------------------------------------------

  @AC-page_phonology-18
  Scenario: A section with nothing to show is left out
    Given a store with segments and no readings, rules, sequences or contours
    When the page is rendered
    Then the page and its contents list have the chart sections only
