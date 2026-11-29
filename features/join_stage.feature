Feature: Joining corpus tokens to predicted cells
  As someone publishing a lect's record
  I want each corpus token resolved to the lexeme it is a form of, and each predicted cell told what the record says about it
  So that the gap between what the model predicts and what speakers were recorded saying can be measured

  Carries out knowledge/spec_build.md ("Stages and their tables", the join row) and
  knowledge/spec_workflow.md, "3. The join". The stage reads the corpus, model and cell
  tables and writes its own: it never changes a token or a cell. Tokens and cells meet on
  the matching key. A token is of the lect its utterance is in, by the project's reading
  where there is one. Examples use abstract fixture stores (tier ids fx-*, lect ids fx2 and
  fx3, made-up stems and shapes).

  # --- which lexeme a token is ---------------------------------------------------------

  @AC-join_stage-1
  Scenario: A spelling only one lexeme builds resolves to it
    Given a token whose key one lexeme's cell builds and no other lexeme's
    When the store is built
    Then token_resolution holds the token with that lexeme, method unique_surface and one rival

  @AC-join_stage-2
  Scenario: An identification settles the lexeme
    Given a spelling two lexemes build, and a token of it that a project record identifies by lexeme id
    When the store is built
    Then the token resolves to the named lexeme with method glosser
    And an id a lexeme was merged from resolves to the lexeme that holds it now

  @AC-join_stage-3
  Scenario: A document's own gloss id is resolved through the register
    Given a token whose document glosses it with an id from another work, a headword and a gloss
    When the store is built
    Then the token resolves to the lexeme whose row names that id in that work
    And where two lexemes name the id, the headword and then the gloss choose between them
    And where no lexeme names the id, a lexeme whose headword or variant is the glossed headword is taken if it is the only one
    And an identification nothing in the register answers falls back to the spelling

  @AC-join_stage-4
  Scenario: A token heard several ways resolves when its hearings agree
    Given a token with alternate keys, of which one lexeme builds one and nothing builds the other
    When the store is built
    Then the token resolves to that lexeme with method alternation

  @AC-join_stage-5
  Scenario: Between lexemes that build the same spelling, the corpus's own cuts choose
    Given a spelling two lexemes build with different boundaries, and tokens of it written with a segment marker
    When the store is built
    Then an unmarked token of the spelling resolves to the lexeme whose boundaries are nearest the written cuts, with method segmentation and two rivals

  @AC-join_stage-6
  Scenario: Where the corpus never cuts the spelling, the fewest boundaries stand as a default
    Given a spelling two lexemes build, one with fewer boundaries, that no token writes with a marker
    When the store is built
    Then the token resolves to the lexeme with fewer boundaries, with method default

  @AC-join_stage-7
  Scenario: A spelling still open between lexemes is claimed, not resolved
    Given a spelling two lexemes build with the same boundaries
    When the store is built
    Then the token has no row in token_resolution
    And token_claim holds one row for each cell that builds the spelling

  @AC-join_stage-8
  Scenario: A token is matched in its own lect first
    Given a spelling one lexeme builds in lect fx2 and another lexeme builds in lect fx3
    When the store is built
    Then a token in an fx2 utterance resolves to the first lexeme and one in an fx3 utterance to the second
    And a token whose utterance has no lect is open between the two
    And the project's reading of an utterance's lect outranks the document's

  @AC-join_stage-9
  Scenario: A token the corpus stage set aside is not resolved
    Given a token that carries a status
    When the store is built
    Then it has no row in token_resolution or token_claim

  # --- what the record says about each cell --------------------------------------------

  @AC-join_stage-10
  Scenario: Every cell has one attestation row
    When a store is built
    Then cell_attestation holds one row for each row of form
    And a cell with no form is not_predicted, or impossible with the cell's reason where a veto emptied it
    And a cell with a form that no token realises is unexamined

  @AC-join_stage-11
  Scenario: A resolved token attests the cell of its lect that builds its spelling
    Given a token resolved to a lexeme, in an fx2 utterance of a document that attests
    When the store is built
    Then the lexeme's fx2 cell with that key is attested, with the utterance and a count of one
    And the same cell in fx3 is unexamined and counts the token as recorded in another lect
    And cell_utterance lists the citing utterances, best first

  @AC-join_stage-12
  Scenario: Only a document that attests makes a cell attested
    Given a token resolved to a lexeme in a document whose rule says it does not attest
    When the store is built
    Then the token is resolved
    And the cell is unexamined

  @AC-join_stage-13
  Scenario: Between one lexeme's cells of the same spelling, a named slot or the cuts choose
    Given a lexeme with two cells of one spelling, and a token of it
    When the store is built
    Then a role record that names a slot for the token attests that cell only
    And without one, the cell whose boundaries are nearest the corpus's cuts is attested with why segmentation, or the cell with fewest boundaries with why default
    And where neither chooses, both stay unexamined with why ambiguous

  @AC-join_stage-14
  Scenario: A cell whose spelling is open between lexemes stays unexamined as contested
    Given a token claimed by two lexemes' cells
    When the store is built
    Then each claimed cell in the token's lect is unexamined with why contested

  @AC-join_stage-15
  Scenario: An alternant shape attests its cell
    Given a cell whose own shape no token has, and a token that spells one of its alternants
    When the store is built
    Then the cell is attested and names the alternant

  @AC-join_stage-16
  Scenario: A person's recorded verdict stands
    Given a store whose .lectkit/cell_verdicts.yaml says a person judged one cell unattested, with a note
    When the store is built
    Then that cell is unattested with the note
    And a verdict never overrides a cell the corpus attests
    And a verdict without a note, or with another status, stops the build

  @AC-join_stage-17
  Scenario: A row takes the combined tier of what it joins
    Given an audience that reads tiers fx-open and fx-inner, a token in fx-inner and a lexeme in fx-open
    When the audience's database is built
    Then the token's resolution and the cell's attestation carry fx-inner

  # --- grounds a store turns on in .lectkit/join.yaml -----------------------------------
  # Each reads one habit of the store's transcribers or one field of its catalogue. With
  # no setting none of them runs. The store names the method each is recorded under.

  @AC-join_stage-18
  Scenario: An identification is carried between two records of one line
    Given a store whose join settings pair two document rules as twins, and a unit of each at the same source and second
    When a token of the first carries an identification and the second holds the same spelling the same number of times
    Then the second's token resolves to that lexeme with method glosser
    And a token with its own identification keeps it
    And where the two hold the spelling a different number of times, or two twins name different lexemes, nothing is carried

  @AC-join_stage-19
  Scenario: A marked word is read with an ending restored
    Given a store whose join settings say a mark restores one of some endings, for lexemes of some parts of speech
    When a token carries the mark and its spelling with an ending names one lexeme of such a part of speech
    Then the token resolves to that lexeme under the setting's method, and attests no cell it doesn't spell
    And the same spelling without the mark is read as written
    And a marked token whose restored spelling names a lexeme of another part of speech is read as written

  @AC-join_stage-20
  Scenario: Letter case chooses between a name and another word, where the document shows the habit
    Given a store whose join settings turn on the case ground, and a spelling two lexemes build, one with a capitalised headword
    When a document writes some word with a capital after the first word of a line
    Then in that document a token of the spelling written in lower case resolves to the other lexeme, and one written with a capital after the first word to the capitalised one
    And a capitalised token that opens its line is left to the later grounds
    And in a document with no such capital the spelling is left to the later grounds

  @AC-join_stage-21
  Scenario: A spelling nothing builds is asked again without the break marker
    Given a store whose join settings turn on the loose break ground
    When a token's key differs from one lexeme's cell only in where the break marker stands
    Then the token resolves to that lexeme under the setting's method and attests that cell
    And where two lexemes' cells answer, the token stays unresolved

  @AC-join_stage-22
  Scenario: A stretch written as an uncertain sound is read as each sound it may be
    Given a store whose join settings give a pattern for such a stretch and the spellings each may stand for
    When a token nothing builds holds one, and one lexeme builds some of its readings
    Then the token resolves to that lexeme under the setting's method
    And a token whose readings name two lexemes, a stretch the settings don't list, and a word that is all one stretch stay unresolved

  @AC-join_stage-23
  Scenario: A fixed expression of the catalogue settles a word its other words stand beside
    Given a store whose join settings name the catalogue field that lists an expression's lexemes
    When a token is open between two lexemes, one of them in an expression whose other lexemes other tokens of the utterance can be
    Then the token resolves to that lexeme under the setting's method and attests its cell
    And without the other lexemes in the utterance, or where two expressions pick different lexemes, it stays open

  @AC-join_stage-24
  Scenario: An expression that needs a cell settles its word only beside that cell
    Given a store whose join settings name the role field that lists the cells an expression's other word must be in
    When a token is open between two lexemes, one of them the expression's, and another token of the utterance can only be one of those cells
    Then the token resolves to the expression's lexeme
    And where the other token could also be another cell, it stays open

  @AC-join_stage-25
  Scenario: The join settings are a kit format
    When the kit's formats are listed
    Then .lectkit/join.yaml and .lectkit/cell_verdicts.yaml each have a format
    And a join setting the stage doesn't read stops the build, naming it

  @AC-join_stage-26
  Scenario: A predicted form is tested against the model's sequences of sounds
    Given a store whose join settings name the sequence list for a word's first pair, its inner pairs and its last, and the kinds of sound whose unlisted sequence rules a form out
    When a cell's form holds a pair of such kinds that its position's list, the lexeme's own headword and every recorded word lack
    Then the cell is impossible, with the store's reason naming the pair
    And a pair of other kinds that is listed nowhere leaves the cell unexamined with why unevidenced and the reason
    And a pair some recorded word holds, or the headword holds, is no finding, though a recorded word never licenses a pair of the ruled-out kinds
    And a cell the corpus attests stays attested

  @AC-join_stage-27
  Scenario: A verdict's own tier is on the cell
    Given an audience that reads tiers fx-open and fx-inner, a lexeme in fx-open, and a verdict on one of its cells in the fx-inner store
    When the audience's database is built
    Then that cell's attestation row carries fx-inner

  @AC-join_stage-28
  Scenario: Each hearing of a word heard several ways is read for its uncertain stretches
    Given a store whose join settings give the uncertain ground the mark the transcribers write between hearings
    When a token heard several ways holds an uncertain stretch in one hearing
    Then a later hearing with no stem marker of its own takes the first hearing's stem
    And where the hearings and their readings name one lexeme between them the token resolves to it, under alternation where the hearings alone named it and under the ground's method where only a reading did
    And where a reading names another lexeme than the hearings name, the token stays open
    And without the mark such a token is read by its hearings alone

  @AC-join_stage-29
  Scenario: Lexemes of one headword are not told apart by cuts
    Given a store whose join settings turn on the homograph guard, and two lexemes of one headword that build a spelling with different cuts
    When a token of the spelling carries no identification
    Then neither the corpus's cuts nor the fewest boundaries settle it, and it stays open, claiming both cells
    And where the corpus's identifications of the spelling name one of the two, the token resolves to that one under the guard's method
    And without the guard the fewest boundaries settle it as before

  @AC-join_stage-30
  Scenario: A word list's gloss that names another word attests nothing
    Given a store whose join settings name the word-list document rules, the most words a gloss names a word in, the words that are no content, an ending to take off and the letters compared
    When a token that is the one word of a word list's unit carries no identification and the unit's gloss shares no word with any sense of the token's lexeme
    Then the token attests no cell, and the cell it would have attested is unexamined with why contested
    And a gloss that shares a word once an ending is taken off or the words are cut to the letters compared, a gloss of more words than the most, a token a glosser identified, a token of a unit of several words and a token of a document that is no word list attest as before
