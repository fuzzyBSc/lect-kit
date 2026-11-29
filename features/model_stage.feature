Feature: Reading the paradigm into model tables
  As someone publishing a lect's record
  I want every paradigm file the audience's stores hold read into tables, each row carrying the tier that added it
  So that the form generator and every page read the model from the database, and nothing reads a paradigm file twice

  Carries out knowledge/spec_build.md ("Stages and their tables", the model row) and
  knowledge/spec_workflow.md, "2. Paradigm". The tables hold what the files say and nothing
  else: no counts, no attestation. A file is read by its format, never by its name.
  Examples use abstract fixture stores (tier ids fx-*, labels such as stemA and sfx-1).

  @AC-model_stage-1
  Scenario: Every paradigm file is listed with its format
    Given a store whose paradigm folder holds a lexicon file and a slot table
    When the store is built with the model stage
    Then model_file holds one row for each file, with the file's path, its format and the store's tier

  @AC-model_stage-2
  Scenario: A file no format claims is listed and not read
    Given a store whose paradigm folder holds a YAML file that no kit pattern and no project map claims
    When the store is built
    Then model_file lists the file with no format
    And no other table holds anything from it

  @AC-model_stage-3
  Scenario: A project's format map claims a file the kit's patterns don't
    Given a store whose .lectkit/formats.yaml maps paradigm/fx-extra.yaml to the lexicon format
    When the store is built
    Then the lexemes in fx-extra.yaml are in the lexeme table
    And model_file lists the file with the lexicon format

  @AC-model_stage-4
  Scenario: A lexeme register becomes lexemes with their senses, variants and expectations
    Given a lexicon file with lexeme stemA that has a headword, a gloss, two parts of speech, two senses, a variant, an inflecting variant, a status for lects fx-l1 and fx-l2, and a link into work fx-work
    When the store is built
    Then lexeme holds stemA with its headword, gloss and file
    And lexeme_pos, lexeme_sense, lexeme_variant, lexeme_lect and lexeme_work hold one row for each of those, in the file's order
    And every other field of stemA is a lexeme_property row under the field's name

  @AC-model_stage-5
  Scenario: A lexeme that is a form of another lexeme carries a derivation link
    Given a lexicon file where stemB says it is derived from stemA by slot fx-slot
    When the store is built
    Then lexeme_derivation holds stemB with base stemA and slot fx-slot

  @AC-model_stage-6
  Scenario: A lect's own lexicon gives lexemes that carry the lect
    Given a file paradigm/lects/fx-l3/lexicon.yaml for lect fx-l3 with a word whose id is fx-l3:stemC
    When the store is built
    Then lexeme holds fx-l3:stemC with lect fx-l3
    And its single part of speech is a lexeme_pos row

  @AC-model_stage-7
  Scenario: The lect register becomes lects and their other names
    Given paradigm/lects.yaml with lect fx-l1, which has two other names
    When the store is built
    Then lect holds fx-l1 with its name
    And lect_name holds the two other names in order

  @AC-model_stage-8
  Scenario: Inflection classes become one rule row for each cell value
    Given a classes file where class classA has subtype sub1 with cell cell-1 set to sfx-1 and cell cell-2 set to a list of sfx-2 and sfx-3
    When the store is built
    Then inflection_class holds classA and its subtype sub1 with their descriptions
    And rule holds classA, sub1, cell-1, sfx-1
    And rule holds two rows for cell-2, in the list's order
    And no rule row is made from a description

  @AC-model_stage-9
  Scenario: Suffix shapes by stem final become rule rows with no subtype
    Given a file in the case-tables format where final fin-1 has cell cell-1 set to sfx-1
    When the store is built
    Then rule holds class fin-1, no subtype, cell-1, sfx-1

  @AC-model_stage-10
  Scenario: Rows that say something about one lexeme are kept with the headword they name
    Given a file in the lexeme-rules format with a list holding a row for headword stemA
    When the store is built
    Then rule_row holds the file, the list's name, stemA and the row as JSON

  @AC-model_stage-11
  Scenario: A slot table becomes slots and their parts
    Given a slot table where slot fx-slot of group core has parts part-1 and part-2 and alternative parts part-3
    When the store is built
    Then slot holds fx-slot with its table, group and place in the file
    And slot_part holds part-1 and part-2 in order, and part-3 as an alternative

  @AC-model_stage-12
  Scenario: Suffix allomorphs and suffix order become rows
    Given a suffix-allomorphs file with surface sfx-1 of canonical sfx-0, and a suffix-order file that allows fx-slot to be followed by fx-slot2 and excludes the reverse
    When the store is built
    Then suffix holds sfx-1 with its canonical form
    And continuation holds both pairs, each under the name of the list it came from

  @AC-model_stage-13
  Scenario: The orthography's graphemes become rows
    Given an orthography file with graphemes a and ng
    When the store is built
    Then grapheme holds both, each with its kind, in the file's order
    And the break marker is kept in model_record

  @AC-model_stage-14
  Scenario: A spelling register becomes a register, its rules and its word list
    Given paradigm/historical_spelling_fx-rec.yaml with an author, one grapheme rule and one word-list row
    When the store is built
    Then spelling_register holds fx-rec, named from the file, with the author
    And spelling_rule holds the rule with its historical and modern spellings as JSON lists
    And historical_form holds the word-list row

  @AC-model_stage-15
  Scenario: The sound model becomes segments, resolutions, rules, sequences and contours
    Given a phonology file with a segment, a spelling resolution and an allophonic rule, a phoneme-sequences file, and an accent-contours file
    When the store is built
    Then phon_segment, phon_resolution and phon_rule hold them
    And phon_sequence holds each pair of sounds under the position its list names
    And phon_contour holds one row for each syllable count and long-vowel position

  @AC-model_stage-16
  Scenario: A closed-class paradigm becomes families and their cells
    Given a closed-paradigms file where family FX-1 has a stem and a cell cell-1 filled by lexeme stemA
    When the store is built
    Then closed_paradigm holds FX-1 with its stem
    And closed_paradigm_cell holds cell-1 with stemA

  @AC-model_stage-17
  Scenario: Constructions become rows with their roles
    Given paradigm/constructions.yaml with construction fx-cx that has a role role-1, and an operator fx-op
    And paradigm/lects/fx-l3/constructions.yaml with a construction of the same id
    When the store is built
    Then construction holds fx-cx once for each file, and fx-op from the operators list
    And construction_role holds role-1 with whether it is core and required

  @AC-model_stage-18
  Scenario: Loanwords and their adaptation rules become rows
    Given a loanwords file with one loan in a list and one adaptation rule
    When the store is built
    Then loanword holds the loan under the name of its list
    And loan_adaptation_rule holds the rule as JSON under its section

  @AC-model_stage-19
  Scenario: Lexical links between lects become rows
    Given paradigm/links/lexical_fx-l1_fx-l3.yaml linking stemA to fx-l3:stemC
    When the store is built
    Then lexical_link holds the pair with both lects, both ids and the link's status

  @AC-model_stage-20
  Scenario: A register of compounds becomes one row for each lexeme it reads
    Given a compounds file that reads stemA as modifier mod-1 plus root root-1, and says stemB is not composed
    When the store is built
    Then lexeme_composition holds both rows, each under the name of its list

  @AC-model_stage-21
  Scenario: What no table holds is kept as JSON
    Given a claimed file with a list of records the schema identifies, a mapping, and a single value, none of which has a table
    When the store is built
    Then model_record holds one row for each record with its identifier, one for each entry of the mapping with its key, and one for the value
    And each row's data is the value as JSON

  @AC-model_stage-22
  Scenario: A higher tier's added records carry the higher tier
    Given a register where tier fx-a sees fx-open, and both stores hold the same lexicon file
    And fx-a's file adds a sense to stemA and adds a whole lexeme stemZ
    When the database is built for audience fx-a
    Then stemA and its first sense carry fx-open
    And the added sense and stemZ carry fx-a
    When the database is built for fx-open alone
    Then it holds stemA with one sense and no stemZ

  @AC-model_stage-23
  Scenario: A row that holds a whole record takes the highest tier of what it holds
    Given the same two stores, where fx-a's slot table adds a field to slot fx-slot
    When the database is built for audience fx-a
    Then the slot row, whose data now holds the added field, carries fx-a
    And a slot fx-a added nothing to carries fx-open

  @AC-model_stage-24
  Scenario: A paradigm file that can't be read stops the build and is named
    Given a store with a lexicon file that repeats a key, or isn't a mapping, or a higher tier's file that changes a value a lower tier holds
    When the store is built
    Then the build stops with an error naming the model stage and the file

  @AC-model_stage-25
  Scenario: Every reader belongs to a format the kit has
    Given the kit's format schemas
    When the model stage's readers are listed
    Then each one is for a format with a schema

  @AC-model_stage-26
  Scenario: A spelling register can say which field holds its source's spelling
    Given a spelling register whose header names the field its rows write the source's spelling under
    When the store is built
    Then historical_form reads each word-list row's spelling from that field
    And a row that writes it under the format's own field is read as written
    And a register whose header names no field reads only the format's own

  @AC-model_stage-27
  Scenario: Families of suffix shapes become one row for each shape
    Given a file in the suffix-families format with a family whose canonical shape is sfx-0 and whose variants are sfx-0, sfx-1 and sfx-2, and a family sfx-5 that lists only sfx-6
    When the store is built
    Then suffix_family holds sfx-0 with its three shapes in order, and sfx-5 with sfx-5 and sfx-6
    And a family with no canonical shape stops the build, naming the file
