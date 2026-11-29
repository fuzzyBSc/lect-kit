Feature: Derived tables of the database build
  As someone publishing a lect's record
  I want what every page and check would otherwise work out again computed once, from the corpus, model, cell and join tables
  So that every consumer reads the same answer and none of them reads a source file to get it

  Carries out knowledge/spec_build.md ("Stages and their tables", the derived row, and "The
  derived stage"). The stage reads tables only, apart from two files of the store's own
  settings: .lectkit/derived.yaml (format derived-settings) and .lectkit/frame_searches.yaml.
  It never changes a table it doesn't own, and no guide is an input. A threshold or a list
  that decides an answer is the store's setting; where the store sets nothing, nothing is
  capped, credited by a narrower rule, or shown as an example. Examples use abstract
  fixture stores (tier ids fx-*, lect ids fx2 and fx3, made-up stems and shapes).

  # --- a lexeme in each lect ----------------------------------------------------------

  @AC-derived_stage-1
  Scenario: A lexeme's attestation in a lect comes from its attested cells
    Given a lexeme with two cells attested in one lect and none in another, where the register claims it in both
    When the store is built
    Then lexeme_attestation holds a row for each of the two lects with the claim as the register writes it
    And the first row is attested, with the number of attested cells, the attesting tokens and the utterance of its first attested cell
    And the second row is not attested

  @AC-derived_stage-2
  Scenario: A lect the register doesn't name still gets a row when the corpus attests it
    Given a lexeme the register claims in no lect, with a cell attested in one
    When the store is built
    Then lexeme_attestation holds a row for that lect with no claim, attested

  @AC-derived_stage-3
  Scenario: The store says which statuses claim a lect
    Given settings that list one status as claiming and another as withdrawing
    When the store is built
    Then a row whose status is the claiming one is marked claimed, one whose status is the withdrawing one is marked withdrawn, and any other status is neither

  @AC-derived_stage-4
  Scenario: A lexeme that is a form of another takes its base's cell
    Given a lexeme the register derives from a slot of another lexeme, whose cell in that slot is attested in one lect
    When the store is built
    Then the derived lexeme is attested in that lect, by the same utterance

  @AC-derived_stage-5
  Scenario: Tokens of a lexeme in another lect are counted apart
    Given a lexeme whose spelling was recorded in a lect where it has no attested cell
    When the store is built
    Then its row for a lect where the cell stands counts those tokens as recorded elsewhere, and is not attested by them

  # --- meanings and sources -----------------------------------------------------------

  @AC-derived_stage-6
  Scenario: A lexeme's meanings are the register's first, then what the corpus glosses it as
    Given a lexeme with a gloss and two senses in the register, and tokens the corpus identifies as it with glosses of their own
    When the store is built
    Then lexeme_meaning lists the gloss first, then the senses in order, each with basis register
    And then each recorded gloss once, in spelling order, with basis recorded, its first utterance and that utterance's lect
    And a gloss that differs from an earlier one only in letter case isn't listed again

  @AC-derived_stage-7
  Scenario: The store caps how many meanings are listed
    Given settings with a cap of two meanings, and a lexeme with more
    When the store is built
    Then lexeme_meaning holds the first two for it

  @AC-derived_stage-8
  Scenario: A gloss on a token that was resolved some other way isn't a meaning
    Given a token carrying a gloss whose identification named no lexeme, resolved by its spelling
    When the store is built
    Then that gloss is not among the lexeme's meanings

  @AC-derived_stage-9
  Scenario: A lexeme's sources are the attesting documents its tokens are in
    Given tokens resolved to a lexeme in a document that attests and in one that doesn't
    When the store is built
    Then lexeme_source counts the documents and tokens of the attesting document only, and lists its speakers and works

  @AC-derived_stage-10
  Scenario: The store says which grounds are credited as a source
    Given settings that credit one resolution method, and a lexeme whose only tokens were resolved by another
    When the store is built
    Then the lexeme has no row in lexeme_source

  # --- shapes ---------------------------------------------------------------------------

  @AC-derived_stage-11
  Scenario: Every recorded spelling is a shape in its lect
    Given tokens of one spelling in two lects and in an utterance with no lect
    When the store is built
    Then shape holds a row for the spelling in each lect and one with no lect, each with its count of tokens
    And a token with a status is not counted

  @AC-derived_stage-12
  Scenario: A shape says whether the model builds it, holds it as a word, and how often it was resolved
    Given a spelling a cell builds in one lect only, a spelling only an alternant builds, a spelling that is a headword, one that is a listed variant, and one nothing accounts for
    When the store is built
    Then the first is predicted in that lect and not in the other, and where the utterance has no lect a cell of any lect predicts it
    And the alternant's spelling is predicted
    And the headword and the variant are marked as headwords
    And each row counts its tokens that have a resolution

  # --- syllables and boundaries ---------------------------------------------------------

  @AC-derived_stage-13
  Scenario: Words are divided into syllables by the model's syllabifier data
    Given a syllabifier file that lists digraphs, vowels and consonants, and says one consonant of a cluster opens the next syllable
    When the store is built
    Then syllabification holds every recorded spelling and every predicted form, each divided so
    And a cluster of two consonants is split between the syllables, and a digraph is never split
    And a word with no vowel is one syllable

  @AC-derived_stage-14
  Scenario: The division rule is the store's
    Given a syllabifier file that says two consonants of a cluster open the next syllable
    When the store is built
    Then a cluster of two consonants opens the next syllable whole

  @AC-derived_stage-15
  Scenario: A consonant the data says closes its syllable stays with the vowel
    Given a syllabifier file that says a named consonant closes its syllable after named vowels
    When the store is built
    Then that consonant between vowels stays with the vowel before it, and after another vowel it opens the next syllable

  @AC-derived_stage-16
  Scenario: A listed prefix is a syllable group of its own
    Given a syllabifier file that lists a prefix to be split off before the rest is divided
    When the store is built
    Then a longer word that starts with it has the prefix as its first part, and the prefix alone is divided as any word

  @AC-derived_stage-17
  Scenario: The break marker survives where it keeps two letters apart
    Given a spelling with the break marker between two letters that would otherwise read as a digraph
    When the store is built
    Then its syllables keep the marker in front of the second letter and the two are never read as the digraph

  @AC-derived_stage-18
  Scenario: A store with no syllabifier file has no syllables
    Given a store whose model has no file of the syllabifier format
    When the store is built
    Then syllabification still holds the words, with no syllables

  @AC-derived_stage-19
  Scenario: A word's boundaries come from the cells, where they agree
    Given a surface one cell builds, a surface two cells build with different boundaries, and a headword spelt like a cell with other boundaries
    When the store is built
    Then the first is hyphenated as its cell is segmented, with the source paradigm
    And the other two have no hyphenation
    And a recorded spelling no cell builds and no headword spells has none either

  @AC-derived_stage-20
  Scenario: A headword's stem competes with a cell spelt the same
    Given a headword with a boundary whose first part is spelt like another lexeme's cell
    When the store is built
    Then that spelling has no hyphenation

  # --- sound examples ---------------------------------------------------------------------

  @AC-derived_stage-21
  Scenario: A word is transcribed from the model's sound tables
    Given segments with a phonemic and a phonetic value, a resolution that reads one segment as another before a third, and a rule that is on by default
    When the store is built
    Then a phon_example of a word shows its phonemic form with the resolution applied, and its phonetic form with the rule applied and the syllable break between syllables

  @AC-derived_stage-22
  Scenario: Examples are the shortest headwords, as many as the store asks for
    Given settings asking for two examples of each rule and one of each phoneme
    When the store is built
    Then each rule has at most two examples and each phoneme at most one, taken from the shortest headwords first and then in spelling order
    And a headword with a segment marker or a space, a headword of one lect's own register, and a headword that isn't in syllabification are never examples

  @AC-derived_stage-23
  Scenario: A rule that is off by default is shown at work
    Given a rule that is off by default
    When the store is built
    Then its examples are transcribed with that rule turned on, and name it among the rules applied

  @AC-derived_stage-24
  Scenario: A rule's environment is read from the data
    Given rules conditioned on the segment to the left, to the right, a right neighbour that closes its syllable, the syllable's position, the end of the word, the start of the word, and standing between vowels
    When the store is built
    Then each rule applies only in its environment, and the first rule that fits a segment wins

  @AC-derived_stage-25
  Scenario: An environment the kit doesn't know stops the build
    Given a rule whose environment names a condition the kit doesn't have, or a syllable position it doesn't have
    When the store is built
    Then the build stops with an error that names the rule

  @AC-derived_stage-26
  Scenario: No settings, no examples
    Given a store whose settings ask for no examples
    When the store is built
    Then phon_example is empty

  # --- constructions --------------------------------------------------------------------

  @AC-derived_stage-27
  Scenario: An operator is tested on each utterance that holds its dependent
    Given an operator whose dependent is a word of a named subclass in named cells, whose head must end in a named part, and utterances that hold the dependent beside one other word
    When the store is built
    Then construction_verdict holds one row for each such utterance
    And the verdict is holds where every cell the head's spelling fills ends in that part, refuted where none does, and ambiguous where some do

  @AC-derived_stage-28
  Scenario: A dependent with no one head is unlinked
    Given utterances that hold the dependent alone, beside two other words, beside a word whose spelling fills no cell, and beside a word of a part of speech the operator says leaves it undecided
    When the store is built
    Then each has the verdict unlinked, with the reason others, no_cell or beside

  @AC-derived_stage-29
  Scenario: An operator names the words it is tested over
    Given an operator that says its words are of one part of speech, and an utterance whose only other word is of another
    When the store is built
    Then that word isn't counted as a possible head

  @AC-derived_stage-30
  Scenario: An operator that names no subclass and cells is not tested on the corpus
    Given an operator whose dependent is described some other way
    When the store is built
    Then construction_verdict holds no row for it

  @AC-derived_stage-31
  Scenario: A frame cell for each construction, licensed lexeme and lect
    Given a construction licensed by a lexeme that has cells in two lects, one licensed by two lexemes, and one licensed some other way
    When the store is built
    Then construction_frame_cell holds a row for each construction, licensed lexeme and lect of that lexeme's cells, and none for the third construction
    And each is unexamined and counts the utterances of that lect that hold a token resolved to the lexeme

  @AC-derived_stage-32
  Scenario: Only a person's recorded search makes a frame cell unattested
    Given a frame search record that names a frame cell, with a status of unattested, an author, a scope and a date
    When the store is built
    Then that frame cell is unattested with the author and the scope
    And a record that lacks an author, a scope or a date, sets another status, or names a cell that isn't a frame cell stops the build

  # --- spellings nothing accounts for ---------------------------------------------------

  @AC-derived_stage-33
  Scenario: A recorded spelling no lexeme accounts for is listed
    Given tokens that no resolution and no claim reaches, whose spelling is no cell, alternant, headword, variant or stem
    When the store is built
    Then unaccounted_form holds the spelling with its count, its count by lect and up to two of its utterances

  @AC-derived_stage-34
  Scenario: Stripping suffixes back to a known word accounts for a spelling
    Given settings allowing two rounds of stripping that leave at least three letters, and a spelling that is a headword plus two of the model's suffixes
    When the store is built
    Then that spelling is not listed, and neither is the headword plus one suffix
    And a spelling that would need a third round, or would leave fewer letters, is listed
    And a spelling shorter than the store's floor is not listed

  @AC-derived_stage-35
  Scenario: A spelling a lifted scope would build is marked
    Given an unaccounted spelling that is among the cells stage's scope candidates
    When the store is built
    Then its row is marked as a candidate

  # --- one row for each lexeme ----------------------------------------------------------

  @AC-derived_stage-36
  Scenario: Each lexeme has a summary of its paradigm against the record
    Given a lexeme with cells, some attested
    When the store is built
    Then lexeme_summary holds its paradigm, how many cells it has, how many have a form, how many are attested, the lects it is attested in, and the evidence attested

  @AC-derived_stage-37
  Scenario: A lexeme with no attested cell says how near the record comes
    Given a lexeme recorded only in a lect where it has no cells, one whose stem begins a recorded spelling that is none of its cells, one nothing in the corpus begins with, and one whose stem is shorter than the store's floor
    When the store is built
    Then their evidence is other_lect, root_only, absent and untested

  @AC-derived_stage-38
  Scenario: Whether the bare stem counts as the root is the store's choice by paradigm
    Given two lexemes whose only recorded trace is a spelling equal to the stem, in paradigms of which the store lists one as counting the bare stem
    When the store is built
    Then the lexeme of the listed paradigm is root_only and the other is absent

  # --- the stage's own rules --------------------------------------------------------------

  @AC-derived_stage-39
  Scenario: A row takes the combined tier of what it was built from
    Given an audience of two tiers, a lexeme of the lower tier and an utterance of the higher that attests its cell
    When the higher audience's store is built
    Then the lexeme's attestation row for that lect carries the higher tier
    And a word that occurs in both tiers has its syllabification row at the lower

  @AC-derived_stage-40
  Scenario: The stage reads tables and its own settings only
    Given a built corpus, model, cells and join, and a paradigm folder deleted before the derived stage runs
    When the derived stage runs
    Then it fills its tables as before

  @AC-derived_stage-41
  Scenario: Settings the kit doesn't know stop the build
    Given a settings file with a section or a key the derived stage doesn't read
    When the store is built
    Then the build stops with an error that names it

  @AC-derived_stage-42
  Scenario: A word-list unit's gloss is a meaning of the word it records
    Given a store whose settings list the document rules that hold word lists, the longest gloss taken and the grounds credited
    When an attesting document of such a rule holds a unit with a translation and one word, resolved to a lexeme on a credited ground
    Then lexeme_meaning holds the translation with basis wordlist, the unit and its lect, after the register's and the recorded glosses
    And a unit of several words, a unit of another rule, a longer gloss and a word resolved on another ground give none
    And with no such setting no meaning has that basis

  @AC-derived_stage-43
  Scenario: A spelling the cells give no boundaries is cut by the model's suffixes
    Given a store whose settings turn on suffix stripping with the letters a root must keep, and a model that lists suffixes with their segmented forms
    When a recorded spelling no cell or headword segments ends in listed suffixes
    Then syllabification gives it the root and the suffixes' segmented forms, longest suffix first, with hyphen_source rules
    And a root the settings list as whole is not cut further, and a spelling they give whole is taken as given
    And a cut that would part the letters of one grapheme, a spelling with a marker in it, and a spelling two segmentations contest get none
    And with no such setting nothing is stripped

  @AC-derived_stage-44
  Scenario: Role analyses are held to the construction catalogue
    Given a store whose settings say which role labels are a predicate, which cells are subordinate, and which slot parts are cases, a role register mapping labels to roles, and utterances with role analyses
    When the store is built
    Then construction_coverage holds one row for each analysed utterance
    And an utterance whose predicate licenses a construction that has a role for every participant, with the marking each role allows, is matched and names it
    And one with a participant no licensed construction has a role for, or with marking none allows, is unmatched with the reason
    And one with two clauses, a predicate that names no lexeme or a participant with no cell is unanalysable, and one with no predicate and no participant is out_of_scope
    And a construction with no licensing word covers a clause with no predicate, and a fixed expression only where all its lexemes stand
    And with no such setting the table is empty
