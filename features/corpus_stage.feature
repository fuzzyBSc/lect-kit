Feature: Reading the corpus into the database
  As someone publishing a lect's record
  I want every corpus document read into tables of documents, utterances and tokens by a small set of readers the store configures
  So that what speakers said can be matched against the model without the kit knowing any one source or any one language

  Carries out knowledge/spec_workflow.md, "1. Corpus", as a stage of knowledge/spec_build.md.
  Which reader a file gets, and every notation detail a reader needs, comes from the store:
  .lectkit/corpus.yaml (the corpus map), corpus/speakers.yaml and paradigm/orthography.yaml.
  Examples use abstract fixture stores (tier ids fx-*), a made-up orthography and made-up forms.

  @AC-corpus_stage-1
  Scenario: Every markdown file under corpus/ is a document
    Given a store whose corpus folder holds markdown files in several folders
    When the store is built with the corpus stage
    Then the document table holds one row per file, with its path from the store's root, its reader and its frontmatter
    And every row carries the tier of the store

  @AC-corpus_stage-2
  Scenario: A file that holds no recorded speech is a document with a reason
    Given a corpus map whose rule gives index files the reader "none" with a reason, and a file no rule claims
    When the store is built
    Then each is a document with no utterances
    And the first carries the rule's reason and the second says that no rule claims it

  @AC-corpus_stage-3
  Scenario: A glossed record becomes one utterance
    Given a record with frontmatter naming an id and a speaker, a headline, and a translation line
    When the store is built
    Then the utterance carries the anchor the rule's format makes from the id, the speaker, the speaker's lect, the headline as text and the translation
    And each word of the headline that is lect material is a token, in order

  @AC-corpus_stage-4
  Scenario: A glossed record's analysis names the lexeme of a token
    Given a record whose analysis lists each word with lines ending in a bracketed id, where an affix's id starts with a segment marker
    When the store is built
    Then each token carries the first id under its word that isn't an affix's
    And a word the analysis doesn't list carries no lexeme

  @AC-corpus_stage-5
  Scenario: A record with no headline is a document with a reason
    Given a file a record rule claims that has no headline
    When the store is built
    Then it is a document with no utterances and a reason saying it has no headline

  @AC-corpus_stage-6
  Scenario: A transcript yields the recorded speakers' lines
    Given a transcript whose lines carry an anchor in backticks, some naming a recorded speaker and some an interviewer
    When the store is built
    Then each recorded speaker's line is an utterance with its anchor, the speaker and the line as written
    And the interviewer's lines aren't utterances

  @AC-corpus_stage-7
  Scenario: An anchor on its own line covers the lines under it
    Given a transcript where an anchor stands alone on a line, with or without an end time, and speech follows on the next lines
    When the store is built
    Then each following line of a recorded speaker is an utterance with that anchor
    And lines before the first anchor aren't read

  @AC-corpus_stage-8
  Scenario: A name the speakers file doesn't hold stops the build
    Given a transcript or a record that names a speaker who isn't in corpus/speakers.yaml
    When the store is built
    Then the build stops with an error naming the file

  @AC-corpus_stage-9
  Scenario: A line with several names is read only when all are recorded speakers
    Given a transcript line naming two recorded speakers and a line naming a recorded speaker and an interviewer
    When the store is built
    Then the first is an utterance that names both and points at no single speaker
    And the second isn't an utterance

  @AC-corpus_stage-10
  Scenario: Words after a translation marker aren't tokens
    Given a notation with a clause separator and translation markers, and a line of two clauses that each hold lect words, a marker and a translation
    When the store is built
    Then the lect words of both clauses are tokens and no word of either translation is
    And the utterance's text is still the whole line

  @AC-corpus_stage-11
  Scenario: A speaker code inside a line hands the clause over
    Given a notation that lists inline speaker codes, and a line where an interviewer's code is followed by words and a recorded speaker's code by more words
    When the store is built
    Then the words after the recorded speaker's code are tokens and the words after the interviewer's code aren't

  @AC-corpus_stage-12
  Scenario: A transcriber's notes and other-lect tags aren't speech
    Given a notation with a note pattern and an other-lect tag pattern, and a line holding a note, and a word followed by a tag
    When the store is built
    Then no word inside the note is a token
    And the tagged word isn't a token while the other words are
    And a line that is nothing but a note, or holds nothing, isn't an utterance

  @AC-corpus_stage-13
  Scenario: An unattributed line mostly in the working language isn't read
    Given a notation with a working-language share, and unattributed lines above and below it, and a line above it that names a recorded speaker
    When the store is built
    Then the unattributed line above the share isn't an utterance
    And the unattributed line below it and the attributed line are

  @AC-corpus_stage-14
  Scenario: A clause wholly in the working language yields no tokens
    Given a notation whose working language is a shared list by reference plus words of its own, and a clause made only of those words, some of which the orthography could spell
    When the store is built
    Then the clause yields no tokens and a clause that mixes in a lect word yields that word

  @AC-corpus_stage-15
  Scenario: The matching key comes from the orthography
    Given an orthography with a digraph, a break marker and segment markers that folds case
    When forms are written with capitals, with segment markers, and with a segment marker between two letters that spell the digraph
    Then the key drops case and segment markers
    And the key keeps the break marker where the two letters would otherwise read as the digraph
    And a form already written with the break marker has the same key

  @AC-corpus_stage-16
  Scenario: A word that isn't lect material is no token
    Given a notation with a minimum length, excluded words and a not-a-word pattern
    When a line holds a word with a letter outside the orthography, a short word, an excluded word, a word the pattern matches and a word touching a digit
    Then none of them is a token and the lect word beside them is

  @AC-corpus_stage-17
  Scenario: A word the transcriber doubted is no token
    Given a notation with a doubt marker
    When a line holds two readings joined by the marker, a word followed by a doubled marker, and a word followed by one marker at the end of a question
    Then the joined readings and the word with the doubled marker aren't tokens
    And the word that ends the question is

  @AC-corpus_stage-18
  Scenario: Alternative hearings of one word are one token
    Given a notation with an alternatives marker
    When a line holds a word and a second ending joined by the marker, and two whole words joined by it
    Then each is one token whose written form is the whole run and whose key is the first reading
    And its alternates list every reading, the bare ending taking the first reading's stem

  @AC-corpus_stage-19
  Scenario: A transcript's lect is what the document declares
    Given a corpus map that maps lect labels to lects, and a transcript rule with lect fields and a default lect
    When transcripts declare a mapped label, a label the map doesn't hold, and nothing
    Then their utterances carry the mapped lect, no lect, and the rule's default

  @AC-corpus_stage-20
  Scenario: A speaker whose lect isn't settled attests none
    Given a speakers file that marks one recorded speaker's lect as unsettled
    When a transcript with a lect holds that speaker's lines and another speaker's
    Then that speaker's utterances carry no lect and the other's carry the transcript's
    And in a transcript whose only named speakers are unsettled, unattributed lines carry no lect either

  @AC-corpus_stage-21
  Scenario: A transcript with one recorded speaker gives them its unattributed lines
    Given a transcript rule naming the frontmatter field that lists who speaks
    When one transcript lists one recorded speaker and an interviewer, and another lists two recorded speakers
    Then unattributed lines of the first point at that speaker and those of the second at nobody

  @AC-corpus_stage-22
  Scenario: A document its frontmatter retires isn't read
    Given a rule that says a document isn't read when a frontmatter field has a given value
    When a transcript carries that field and value
    Then it is a document with no utterances and a reason naming the field

  @AC-corpus_stage-23
  Scenario: A unit-anchored document yields its units
    Given a document a unit rule claims, with lines that end in a caret anchor and lines that don't
    When the store is built
    Then each anchored line is an utterance with that anchor and its text, and no tokens
    And a line with no anchor isn't an utterance

  @AC-corpus_stage-24
  Scenario: A higher store adds documents, speakers and rules
    Given a register where tier fx-a sees fx-open, and fx-a's store adds a speaker, a rule to the corpus map and a transcript
    When the database is built for audience fx-a
    Then both stores' documents are there, each with its store's tier, and so are their utterances and tokens
    And the added speaker's row carries fx-a and the lower store's speakers carry fx-open

  @AC-corpus_stage-25
  Scenario: A store that can't be read stops the build
    Given a corpus map with a reader the kit doesn't have, or a rule naming a notation the map doesn't hold, or a rule that reads words in a store with no orthography, or a speakers file or corpus map that isn't valid
    When the store is built
    Then the build stops with an error naming the corpus stage and the file at fault

  @AC-corpus_stage-26
  Scenario: A document whose frontmatter can't be read is a document with a reason
    Given a file whose frontmatter isn't valid YAML, and a file with no frontmatter that a transcript rule claims
    When the store is built
    Then the first is a document with no utterances and a reason, and the second is read with empty frontmatter

  @AC-corpus_stage-27
  Scenario: The corpus map and the speakers file are kit formats
    Given the kit's schemas
    When the formats of .lectkit/corpus.yaml and corpus/speakers.yaml are looked up
    Then each has a format whose records join on their id

  @AC-corpus_stage-28
  Scenario: A store with no corpus builds empty tables
    Given a store with no corpus folder and no corpus map
    When the store is built
    Then the document, utterance, token and speaker tables are empty

  @AC-corpus_stage-30
  Scenario: A rule that names no notation reads every word the orthography can spell
    Given a transcript rule with no notation, and an unattributed line holding marks another notation would act on
    When the store is built
    Then the line is an utterance and every word on it made only of the orthography's graphemes is a token

  @AC-corpus_stage-29
  Scenario: A record that can't fill its anchor stops the build
    Given a record rule whose anchor format names a frontmatter field, and a record without that field
    When the store is built
    Then the build stops with an error naming the file

  # ── The project's layer: readings, identifications and roles kept beside the record ──

  @AC-corpus_stage-31
  Scenario: An analysis block gives an utterance a project reading beside the recorded one
    Given a corpus map that says how an analysis block is marked and which of its fields are the reading, the gloss, the morphemes and the lect
    And a record with such a block giving a reading and a gloss
    When the store is built
    Then the utterance's text and translation are still what the record wrote
    And its project text, project gloss and the block's date are beside them
    And its tokens are keyed from the project text

  @AC-corpus_stage-32
  Scenario: A block covers a file, a section or one unit of a transcript
    Given a transcript with a block that says its scope is the file, a block under a section heading, and a block that names a unit
    When the store is built
    Then the file block's lect is on every utterance, the section block's on the utterances under that heading, and the unit block's reading on the utterance with that anchor
    And each utterance carries the heading it sits under

  @AC-corpus_stage-33
  Scenario: A token record corrects the key of one word and leaves what was written
    Given a transcript whose project section has a reading table with a row naming a line, a word as transcribed and a reading
    When the store is built
    Then that token keeps its written form, carries the reading, and is keyed from the reading
    And the same word on another line is untouched
    And a reading of two words makes two tokens

  @AC-corpus_stage-34
  Scenario: A token record marks a word as unresolved or as another lect
    Given a corpus map that says which readings mean a word is unresolved or belongs to another lect
    And rows giving those readings for two words
    When the store is built
    Then each word is still a token, with that status, so nothing counts it as an attestation unawares

  @AC-corpus_stage-35
  Scenario: A reading can settle a run the transcriber left open
    Given a line holding alternative hearings and a doubted run, and rows naming each whole run with one reading
    When the store is built
    Then each run is one token keyed from its reading, with no alternates

  @AC-corpus_stage-36
  Scenario: A lexeme record identifies a token
    Given a lexeme table with rows naming a line or unit, a word as transcribed and a lexeme id
    When the store is built
    Then that token carries the id and says it came from the layer
    And in a glossed record it replaces the id the record's own analysis gave, which is otherwise kept with its headword and gloss

  @AC-corpus_stage-37
  Scenario: A line someone has analysed is read even when it looks like the working language
    Given an unattributed line above the working-language share, and a lexeme record naming a word on it
    When the store is built
    Then the line is an utterance

  @AC-corpus_stage-38
  Scenario: Role records are kept at their unit
    Given a role table with rows naming a unit, a word, a slot, a lexeme, a role and an author
    When the store is built
    Then role_analysis holds each row with its utterance, the word's key and the role in one case
    And a row with no role isn't a role record

  @AC-corpus_stage-39
  Scenario: A record its author marked unsettled isn't applied
    Given a corpus map listing the confidence values that mean unsettled, and reading and lexeme rows carrying one
    When the store is built
    Then the tokens are as if the rows weren't there
    And the analysis table shows each row as unsettled

  @AC-corpus_stage-40
  Scenario: The analysis table says whether each record reached a row
    Given records that apply, a record naming a unit the document doesn't have, a record naming a word its line doesn't have, a table of a kind nothing reads, and a block that can't be read
    When the store is built
    Then the analysis table holds one row for each with its line, kind, unit, word, value and how many rows it reached
    And their statuses are applied, unit-not-found, token-not-found, not-read and unreadable

  @AC-corpus_stage-41
  Scenario: A unit record gives a written unit its modern reading
    Given a unit-anchored document whose project section has a unit reading table
    When the store is built
    Then the unit's text is the line as written, its project text is the reading, and its tokens come from the reading
    And a unit with no reading has no tokens

  # ── Written documents ──

  @AC-corpus_stage-42
  Scenario: A table's columns give a unit its text, its modern reading and its translation
    Given a unit rule that names its columns by their headers, and a table whose rows end in anchors
    When the store is built
    Then each row's text, modern text and translation come from those columns
    And tokens come from the modern column and never from the column in historical spelling
    And a row whose modern cell is empty has no tokens

  @AC-corpus_stage-43
  Scenario: Rows with no anchor of their own are numbered
    Given a unit rule with a format for numbering rows, and tables that have the rule's modern column beside tables that don't
    When the store is built
    Then each data row of the tables that have it is a unit, numbered in order through the document
    And rows of the other tables aren't units

  @AC-corpus_stage-44
  Scenario: A row whose confidence is unsettled yields no tokens
    Given a unit rule naming a confidence column, and rows with a settled and an unsettled value
    When the store is built
    Then both are units and only the settled one has tokens

  @AC-corpus_stage-45
  Scenario: A labelled line gives a modern reading
    Given a unit rule with a pattern for a line that carries a modern reading, in a document with headings
    When the store is built
    Then each such line is a unit whose modern text is what the pattern captured, anchored by the rule's numbering, under its heading

  @AC-corpus_stage-46
  Scenario: Whether a document attests is the rule's to say
    Given a rule that says its documents are analyses and not attestation, and a rule that doesn't
    When the store is built
    Then the document rows say which attest
    And documents no rule claims, or that weren't read, don't

  @AC-corpus_stage-47
  Scenario: A unit document's speaker and lect come from its frontmatter
    Given a unit rule naming the frontmatter fields for the speaker and the lect
    When documents name a speaker the speakers file holds, a description that names nobody, and a mapped lect label
    Then the units of the first carry the speaker and the lect, and the units of the second carry no speaker
    And a unit rule that says its units are in modern spelling reads their words from the text itself

  @AC-corpus_stage-51
  Scenario: A notation may doubt every word of a marked run
    Given a notation that says a doubt marker anywhere in an unbroken run doubts the whole run
    When a reading holds a word with the marker after it, a word with the marker further along its run, and a clear word
    Then only the clear word is a token

  # ── Citations ──

  @AC-corpus_stage-48
  Scenario: Every citable unit has a citation row
    Given a store with a record, a transcript and a unit document
    When the store is built
    Then the citation table has one row per utterance with its anchor, the text in modern spelling, the historical text where the unit was written in another spelling, the translation and the project reading
    And a transcript line's citable text is the line without translations and notes

  @AC-corpus_stage-49
  Scenario: A citation names its source and place
    Given a transcript rule with a pattern that splits an anchor into source and time, a record rule naming frontmatter fields for the source and the place, and a unit rule naming the field that identifies the document
    When the store is built
    Then each citation carries its source and locator, and a time carries its whole second
    And an anchor the pattern doesn't fit has no source

  @AC-corpus_stage-50
  Scenario: Later stages key a form the way tokens are keyed
    Given an orthography
    When a generated form is keyed with the matching module's function
    Then it gets the key a token of the same spelling gets

  # ── Scenes, sections, works and records in a neighbouring document ──

  @AC-corpus_stage-52
  Scenario: A unit can be set off by a line that names it
    Given a unit rule with a pattern for the line that opens a unit and names it, and labels for the parts under it
    When a document holds such units, each with labelled paragraphs and a labelled modern reading
    Then each is one utterance anchored by the name its opening line gives
    And its text, translation and modern text come from the labelled parts, and a unit with no labelled text takes all its lines
    And a unit ends at the next opening line or heading

  @AC-corpus_stage-53
  Scenario: A document's frontmatter can give each section its lect
    Given a unit rule naming a frontmatter map from section keys to lect labels
    When units sit under a heading that holds a key, under a sub-heading of it, and under a heading that holds none
    Then the first two carry the section's lect and the third the document's
    And a key matches as a whole word in the case it is written

  @AC-corpus_stage-54
  Scenario: A document's frontmatter can give each section its speaker
    Given a unit rule naming a frontmatter map from section keys to speaker names
    When units sit under headings that hold a key and under one that holds none
    Then each carries its section's speaker, or the document's where no key matches

  @AC-corpus_stage-55
  Scenario: A block can withhold the lect
    Given a corpus map listing the lect values that mean the project gives the unit no lect
    When a block gives a unit one of those values
    Then the utterance's project lect is empty and it is marked as having its lect withheld
    And no value that isn't a lect sits in a lect column

  @AC-corpus_stage-56
  Scenario: A record about a unit in a neighbouring document is applied there
    Given a record whose own document doesn't hold the unit it names
    When exactly one other document in the same folder holds that unit
    Then the record is applied to that document's unit, and its analysis row says applied and names the document
    When two documents in the folder hold the unit, or the only one that does is in another folder
    Then the record stays unit-not-found

  @AC-corpus_stage-57
  Scenario: A work file describes the documents in its folder
    Given a corpus folder holding a work file with an id, a title, an author, a year and a public citation name
    When the store is built
    Then the work table holds that row with the store's tier
    And every document in the folder, and in folders under it, names the work
    And a document with no work file above it names none
    And a work file that isn't valid, or has no id, stops the build with an error naming it

  @AC-corpus_stage-58
  Scenario: A mark written straight after a word is kept on its token
    Given a notation that names a mark and the characters that write it
    When a line holds a word with one of those characters straight after it, and the same word without
    Then the first token carries the mark's name and the second carries none
    And the written form and the matching key of both are the same

  @AC-corpus_stage-59
  Scenario: A transcript line whose code gives no time can carry its own anchor
    Given a transcript rule that says how an anchor gives a recording and a time
    When a line's code is a recording's name with no time and the line ends in a caret anchor
    Then the unit's anchor is the caret anchor and its text doesn't hold it
    And a line whose code gives a time keeps the code as its anchor, and a caret at its end stays in its text
    And under a rule that doesn't say how an anchor gives a time, every line is read as before

  @AC-corpus_stage-60
  Scenario: A document can say who a name written on its lines is, between two times
    Given a transcript rule naming the frontmatter field that identifies speakers, and how an anchor gives a time
    When a transcript's frontmatter says a name its lines carry is another speaker until a given time
    Then the lines carrying that name before that time are the identified speaker's, by id and by name, and carry that speaker's lect
    And the lines carrying it from that time on stay the written name's, and no line's text changes
    And a record with no times identifies every line carrying the name, timed or not
    And a record naming a speaker the speakers file doesn't hold, times that aren't numbers in order, a field it doesn't know, or a time under a rule that can't read one stops the build

  @AC-corpus_stage-61
  Scenario: The corpus map names a project table the kit reads nothing from
    Given a corpus map whose layers name a table as unread, and a document with a row in that table
    When the store is built
    Then the row changes no unit and no word, and the analysis table holds it as not-read
    And a table the map calls anything but reading, lexeme, role or unread stops the build with an error naming the map

  @AC-corpus_stage-62
  Scenario: A higher store's work file adds to the work a lower store describes
    Given two stores holding a work file at the same path, the higher one holding only fields the lower one lacks
    When the higher audience's store is built
    Then the work table holds one row for that path, with the lower store's tier, and its data holds both stores' fields
    And a document only the higher store holds under that folder names the work
    And the lower audience's build holds the lower store's fields only
    And a higher work file that changes a value the lower one holds stops the build with an error naming the file
