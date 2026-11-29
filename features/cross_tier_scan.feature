Feature: Cross-tier scan of lower stores
  As the holder of a higher tier
  I want every lower store my tier can read checked for material its readers mustn't see
  So that the community learns of a leak of its restricted material before it spreads,
  without the report itself repeating what was leaked

  Carries out knowledge/spec_classification.md, "Cross-tier scan", with the parts of
  "Audience database" that say what a tier's material is (files a tier excludes, structure
  fields and term registers).

  The scan runs on the higher tier's audience database. A finding names a tier, a file and
  a line, never the text. Deciding what a finding means is a person's job, so nothing here
  is exempted unless a person of the tier that holds the material has said so; see
  scan_review.feature for those decisions.

  @AC-cross_tier_scan-1
  Scenario: Lower stores that copy nothing hidden give no findings
    Given a database built for fx-c, which holds the stores of fx-open, fx-a and fx-c
    And fx-open and fx-a copy nothing that only higher tiers hold
    When fx-c runs the scan
    Then the report says it scanned fx-open and fx-a
    And it lists no open findings

  @AC-cross_tier_scan-2
  Scenario: A line that equals hidden material is a value match
    Given fx-c's lexicon has a gloss that fx-open's readers can't see
    And a note in fx-open has a line that is exactly that gloss
    When fx-c runs the scan
    Then that line of the note is the only finding, and its kind of match is "value"

  @AC-cross_tier_scan-3
  Scenario: A hidden id inside a longer line is a token match
    Given fx-c's lexicon has a sense id stemB-s1
    And a note in fx-open says "see stemB-s1 here"
    When fx-c runs the scan
    Then that line is a finding of kind "token" that names fx-c as the tier whose material matched

  @AC-cross_tier_scan-4
  Scenario: A five-word passage that wraps across lines still matches
    Given fx-a's lexicon has a gloss of six words that fx-open can't see
    And a note in fx-open has five of those words in order, split over two lines
    When fx-c runs the scan
    Then the line where the passage starts is a finding of kind "passage" naming fx-a

  @AC-cross_tier_scan-5
  Scenario: Prose is matched whole or by passage, not looked for inside other lines
    Given a note in fx-c has the line "fxheadq rules"
    When a note in fx-open has a longer line containing those two words
    Then the scan reports nothing for that line
    But when the fx-open line is exactly "fxheadq rules" the scan reports it

  @AC-cross_tier_scan-6
  Scenario: Field names a higher tier shares with lower stores aren't exempted on their own
    Given fx-c's new record uses the field name "senses", which fx-open's lexicon also uses
    And no person of fx-c has decided about it
    When fx-c runs the scan
    Then fx-open's "senses" line is a finding
    And so is fx-open's "entries" line, since a higher tier never restates: what fx-c's copy writes is fx-c's material

  @AC-cross_tier_scan-7
  Scenario: A lower store can't exempt a restricted key by using it
    Given fx-c's lexicon has a key that fx-open can't see
    And fx-open uses that same key in a YAML file of its own and in a note
    When fx-c runs the scan
    Then both lines in fx-open are findings

  @AC-cross_tier_scan-8
  Scenario: Every hidden tier that holds the matched text is named, most restrictive first
    Given one line in fx-open matches material from both fx-a and fx-c
    When fx-c runs the scan
    Then that line's finding names fx-c then fx-a

  @AC-cross_tier_scan-9
  Scenario: A lower store's kit folder is scanned like any other folder
    Given fx-open has a file under its own .lectkit/ folder holding hidden fx-c material
    When fx-c runs the scan
    Then that file's line is a finding

  @AC-cross_tier_scan-10
  Scenario: A higher tier's other kit files are still its material
    Given fx-a has a note under its .lectkit/ folder that isn't one of its decision files
    And a note in fx-open copies a line of it
    When fx-c runs the scan
    Then the fx-open line is a finding

  @AC-cross_tier_scan-11
  Scenario: A tier's grant file isn't its material, so a grant never needs a further grant
    Given fx-a's .lectkit/accepted_matches.yaml grants fx-open a text that is a whole line, and nothing else of fx-a's holds it
    And a note in fx-open has exactly that line
    When fx-c runs the scan
    Then the fx-open line isn't a finding: a tier's grant, review and draft files are never its material, in its own screen or any above it, because a granted item is released text, not held text (project custodian's ruling, 2026-11-13, which replaces the ruling of 2026-11-09 that a grant file is the granting tier's material)

  @AC-cross_tier_scan-12
  Scenario: The scan refuses a database whose stores have changed since it was built
    Given a database built for fx-c
    When a file in fx-open changes, a file is added to fx-open's .lectkit/ folder, or fx-a's .lectkit/structure.yaml is written
    Then the scan stops with an error saying a store has changed since the build
    And from the command line scan_tiers.py exits with code 3

  @AC-cross_tier_scan-13
  Scenario: A higher tier decides which of its own files aren't its material
    Given fx-c lists its README in its .lectkit/not_material.txt and keeps a note in its lexicon
    And fx-open lists its own note in its .lectkit/not_material.txt
    And fx-open's note copies one line from fx-c's README and one from fx-c's lexicon note
    When fx-c runs the scan
    Then only the line copied from the lexicon note is a finding
    And fx-open's own list changes nothing about how its note is screened

  @AC-cross_tier_scan-14
  Scenario: Short values under a tier's structure fields aren't its material
    Given fx-c lists status, type and tags in its .lectkit/structure.yaml
    And fx-c has a record with a status value and an ordinary field value
    And a note in fx-c has a frontmatter block with a type line and a title line
    When fx-open has lines copying each of those four
    Then the status value and the frontmatter type line aren't findings
    And the ordinary field value and the title line are

  @AC-cross_tier_scan-15
  Scenario: Long values under structure fields, and unclosed frontmatter, are still material
    Given fx-c lists type and tags in its .lectkit/structure.yaml
    And fx-c has a short type value, a tag, and a sentence-long value under a type field
    And a note in fx-c opens a frontmatter block that is never closed
    When fx-open has lines copying each of them
    Then the short type value and the tag aren't findings
    And the long value and the line from the unclosed block are

  @AC-cross_tier_scan-16
  Scenario: A lower store's structure list doesn't change how it is screened
    Given fx-open lists a field in its own .lectkit/structure.yaml
    And fx-open has a line under that field holding hidden fx-c material
    When fx-c runs the scan
    Then that line is a finding

  @AC-cross_tier_scan-17
  Scenario: A tier's term register is applied as rules
    Given fx-c's register names a term register with a variant, a pattern and a label
    And a note in fx-open has a line with the variant, a line the pattern fits, and a line equal to the label
    When fx-c runs the scan
    Then the variant and pattern lines are findings of kind "term"
    And the label line is a finding of kind "value", because a label stays material

  @AC-cross_tier_scan-18
  Scenario: A term register's patterns, guards and keys aren't screened as text
    Given fx-c's term register has a pattern, a suffix guard and a key of its own format
    When fx-c's database is built
    Then none of the pattern, the guard or the key is fx-c material
    But a label in the register is

  @AC-cross_tier_scan-19
  Scenario: A missing term register stops the scan
    Given fx-c's register names a term register file that doesn't exist
    When fx-c runs the scan
    Then the scan stops with an error saying the register is missing

  @AC-cross_tier_scan-20
  Scenario: The printed report names where, never what
    Given a note in fx-open has a line with fx-c's sense id stemB-s1
    When fx-c runs scan_tiers.py
    Then it prints a MATCH line with a 12-character id, "fx-open: fx-notes.md:2: token matches fx-c material"
    And no hidden or matched text appears anywhere in the output
    And it exits with code 1

  @AC-cross_tier_scan-21
  Scenario: A report is never written into a lower store
    Given a scan that has findings
    When scan_tiers.py is given --out in fx-open's store, or in fx-c's store outside its .lectkit/reports/ folder
    Then it exits with code 3, and no report appears in fx-open's store
    But --out under fx-c's .lectkit/reports/ folder, or outside every store, is allowed and the scan exits with code 1

  @AC-cross_tier_scan-22
  Scenario: Accepted findings are counted, and listed only on request
    Given every match in the lower stores has been accepted by the tier whose material it is
    When fx-c runs scan_tiers.py
    Then it exits with code 0, lists no findings, and counts them as accepted
    And with --show-accepted it lists each of them marked ACCEPTED

  @AC-cross_tier_scan-23
  Scenario: A bad accept file stops the scan
    Given fx-c's .lectkit/accepted_matches.yaml has an entry missing its tier, reason, by or at, isn't a list, names an unknown tier, or is in the retired batch shape
    When fx-c runs the scan
    Then the scan stops with an error
    And from the command line scan_tiers.py exits with code 3

  @AC-cross_tier_scan-24
  Scenario: A field name or enumeration value the kit's schema declares needs no grant
    Given lect-kit's schema declares the field fxpos with the enumeration values fxnoun and fxverb
    And fx-c's lexicon uses the key fxpos with the value fxnoun
    And fx-open writes fxpos and fxnoun as a key and a value, and fxnoun again in a line of prose
    When fx-c's audience database is built and fx-c runs the scan
    Then fx-open's key and value lines are not held
    But fx-open's prose line that contains fxnoun is held, because a word in prose is material

  @AC-cross_tier_scan-25
  Scenario: lect-kit can't declassify a word that a tier treats as material
    Given lect-kit's schema declares a field name or an enumeration value
    And a higher tier's term register matches that word, or the tier writes it as an identifier
    When any audience database is built
    Then the build stops with an error that names the format word and the tier, and never the tier's term

  @AC-cross_tier_scan-26
  Scenario: A tier's name passes to a lower tier only by explicit grant
    Given fx-c writes its own tier name as a value in one of its files
    And a note in fx-open has that name on a line
    When the scan runs
    Then the fx-open line is held, because the name is fx-c's material like any other
    And once fx-c grants the name to fx-open, the line is accepted (project custodian's ruling, 2026-11-09)
    And lect-kit's schemas name no project's tiers: a classification is any tier of the project's register

  @AC-cross_tier_scan-27
  Scenario: A grant lives in the granting tier and goes only to a tier below it
    Given a tier's accepted-matches or reviewed-findings file names a tier it does not see, or itself
    When any scan reads that file
    Then the scan stops with an error naming the file's tier and the tier it wrongly names
    And a lower tier can never grant or review a higher tier's material, because each tier's grants are read only from its own store and only for its own material

  @AC-cross_tier_scan-28
  Scenario: A grant to a tier holds for every tier that sees it
    Given fx-c grants a text to fx-open
    And fx-a, which sees fx-open, has a line with that text
    When the scan runs
    Then the fx-a line is accepted, because what fx-open holds, fx-a can already read

  @AC-cross_tier_scan-29
  Scenario: A value in a field typed for it, such as a hash, is not material
    Given lect-kit's schema declares a field whose type it marks not material, with a pattern, such as digest
    When a tier writes a value that fits the pattern, such as a reviewed line's sha256
    Then the value is format and holds nothing below
    But any other text in that field, or the same value in any other field, is material as usual

  @AC-cross_tier_scan-30
  Scenario: Every tier may name itself
    Given fx-c writes fx-open's tier name in one of its files
    And a note in fx-open has its own tier name on a line
    When the scan runs
    Then the fx-open line is accepted without a grant, because a tier's own name is in the register (project custodian's ruling, 2026-11-09)
    But fx-open writing fx-c's name is still held until fx-c grants it

  @AC-cross_tier_scan-31
  Scenario: A shared list is granted by version in one line
    Given lect-kit holds a shared list fxwords-v1 with an entry that fx-c also holds
    And a note in fx-open has that entry on a line
    When fx-c grants fx-open the item list:fxwords-v1
    Then the fx-open line is accepted, as if fx-c had granted each entry (project custodian's ruling, 2026-11-09)
    But a grant naming a list lect-kit doesn't hold stops the scan

  @AC-cross_tier_scan-32
  Scenario: lect-kit can't release a restricted word through a shared list
    Given a tier's term register matches an entry of a shared list
    When any audience database is built
    Then the build stops with an error naming the list, the entry's line and the tier, and never the term

  @AC-cross_tier_scan-33
  Scenario: A screening-only tier holds no prose
    Given the register marks fx-c scope: screening
    When fx-c's staged files hold a comment, a prose field in a term entry, or a note file
    Then fx-c's commit is refused, naming each file and line but never its text (project custodian's rulings, 2026-11-09)
    But term entries with matching keys only, paradigm layer rows, kit files and files the tier excludes pass

  @AC-cross_tier_scan-34
  Scenario: A run of single letters is never a token match
    Given fx-c's material holds the phoneme pair "n i" as a value
    And an fx-open line of code reads index(b"\n", i)
    When fx-c runs the scan
    Then that line is not a finding, since its words "n" and "i" are single letters
    But an fx-open line whose whole value is "n i" is still a finding

  @AC-cross_tier_scan-35
  Scenario: Hashes and date-times are format, never material
    Given fx-c's material holds the value "0930" and a word "fxzone"
    And an fx-open line carries a git timestamp "1794302574 +0930", a hash and an ISO date-time
    When fx-c runs the scan
    Then the scan matches the line with those shapes masked, and it is no finding
    But "fxzone" beside a hash is still a finding (a plain "0930" is a number, never screened: @AC-cross_tier_scan-46)

  @AC-cross_tier_scan-36
  Scenario: A passage never runs across a table's cell borders
    Given fx-c's material holds a table row "| fxvar | alpha beta gamma delta |"
    And an fx-open line reads "fxvar alpha beta gamma delta"
    When fx-c runs the scan
    Then that line is not a passage finding, since the run joins two cells
    But an fx-open line repeating five words from inside one fx-c cell is still a finding

  @AC-cross_tier_scan-37
  Scenario: A key or a short structure value isn't a copy of a line of prose
    Given fx-c's notes hold the one-word lines "fxfileq" and "fxkindq", and fx-c lists the field "sort" as structure
    And an fx-open YAML file writes "fxfileq" as a mapping key and "sort: fxkindq"
    When fx-c runs the scan
    Then neither line is a finding, since a key and a short structure value are structure, and a line of prose isn't a lexical item
    But "fxkindq" under a field fx-c doesn't list, the same words as a line of fx-open prose, a key or structure value fx-c holds as a value, key or id, a term from fx-c's register, and a passage are all still findings

  @AC-cross_tier_scan-38
  Scenario: A format word is the kit's in a lower store too
    Given the kit's schema declares the field "fxpos" with the values "fxnoun" and "fxverb"
    And fx-c holds "fxpos" as a line of its notes and "fxnoun" as a gloss
    When fx-open writes "fxpos: fxnoun" in a YAML file and fx-c runs the scan
    Then that line is no finding, since a declared field name as a key and a declared value under its field belong to the kit (project custodian's ruling, 2026-11-08)
    But "fxnoun" under another field, or in fx-open's prose, is still a finding

  @AC-cross_tier_scan-39
  Scenario: The kit declares the field names of the settings files it reads
    Given the kit's settings schema lists, format by format, the field names its code reads from a store's settings files, and the readers a corpus map may name
    When fx-c writes "wording" and "reader: units" as a key and a value in its settings, and fx-open's code names "wording" and "units"
    Then neither line of fx-open is a finding, since those are format words and no tier's material
    But a value fx-c writes under "wording" is its material, and a line of fx-open holding it is a finding
    And every name the settings schema declares is one the kit's own code reads, and its readers are the ones the corpus reader has

  @AC-cross_tier_scan-40
  Scenario: An item written as a bound form is refused, never read as the bare word
    Given fx-c holds the stem "stemA"
    When fx-c's accepted matches, its draft grants or a shared list hold "stemA-" or "-sfx"
    Then reading that file is an error naming the file and the line, and the scan doesn't run
    And an accepted set handed to the scan with such an item is refused too
    But "stemA-sfx", with its hyphen inside, is an ordinary item, and a bare "stemA" keeps its meaning

  @AC-cross_tier_scan-41
  Scenario: Releasing a lexeme's forms clears a whole word that is one of its forms
    Given fx-open holds the lexeme "stemA-lex", whose forms the composed paradigm builds, such as "stemAsfx"
    And fx-c holds "stemA" as a value, and its accepted matches release "lexeme:stemA-lex" to fx-open
    When fx-c runs the scan
    Then an fx-open line holding "stemAsfx", "stemA-sfx" or "STEMA-SFX" is cleared, since the whole word is a form of the released lexeme by the kit's matching key
    But a line holding the free word "stemA", "stemA" with a suffix the lexeme doesn't take (hyphenated or fused), or a longer word that begins with a form, is still a finding
    And a form that stands across two words of the line is still a finding

  @AC-cross_tier_scan-42
  Scenario: A released form that another hidden lexeme also builds stays held
    Given fx-c adds a lexeme of its own, and one form of the released lexeme is also a form of fx-c's lexeme
    When fx-c runs the scan
    Then an fx-open line holding that form is still a finding, and the other forms of the released lexeme are cleared
    But a form the released lexeme shares with another lexeme of fx-open is cleared, since nothing hidden builds it

  @AC-cross_tier_scan-43
  Scenario: A lexeme release clears nothing else on the line
    Given fx-c releases "lexeme:stemA-lex" to fx-open
    When an fx-open line holds a released form beside another item of fx-c's material, a term from fx-c's term register, or a passage of fx-c's
    Then the line is still a finding
    And a line whose only match is the released form matched against a tier that hasn't released it is still a finding

  @AC-cross_tier_scan-44
  Scenario: A lexeme release that can't be worked out releases nothing, and the scan says so
    Given fx-c's accepted matches release a lexeme id the composed paradigm doesn't hold, a lexeme that builds no form, or a lexeme of a tier fx-c doesn't see
    When fx-c runs the scan
    Then the release clears nothing, and the report names the tier, its accepted-matches file, the line the item is written on and why, never the item's forms
    And when the paradigm can't be generated at all, every lexeme release clears nothing and is reported the same way
    And a scan with no lexeme release generates nothing

  @AC-cross_tier_scan-45
  Scenario: A lexeme release is written as lexeme:<id>, in accepted matches and in drafts
    Given the item "lexeme:stemA-lex"
    Then accepted matches, draft grants and an accepted set handed to the scan all read it as a release of that lexeme's forms, and it releases no word of its own
    But "lexeme:" with no id, or with a space in it, is an error naming the file and line
    And "lexeme:stemA-", which ends with a hyphen, is refused like any item written as a bound form

  @AC-cross_tier_scan-46
  Scenario: Numbers and single letters are never screened
    Given a hidden tier holding the value 1850, the run "4 5 6 7 8", a passage of five numbers and the value "n"
    And a lower store writing the same value, run, passage and letter
    When the lower store is scanned
    Then none of them is a finding
    And a time code such as "12s" is never screened either
    But a hidden value mixing a number and a word, such as "scene 1", is still matched

  @AC-cross_tier_scan-47
  Scenario: Paradigm data formats declare their field names
    Given the kit's paradigm-fields schema, which lists field names by paradigm format
    Then every name in it is a format word, so a store writing it as a key holds no material by it
    And the schema declares names only, each three characters or longer, with no ranges or values

  @AC-cross_tier_scan-48
  Scenario: The tier a grant file lists its items under is the file's format
    Given fx-c's .lectkit/accepted_matches.yaml lists items under "fx-open:", and so does fx-a's
    When fx-c runs the scan
    Then the key "fx-open:" in fx-a's grant file isn't a finding, since a top-level key of a grant, review or draft file that names a tier of the register is the format's own word, not fx-c's material
    And neither the items listed under it nor a key there that names no tier are fx-c's material, since a grant, review or draft file is never its tier's material (project custodian's ruling, 2026-11-13)
    But the file is still read as fx-c's source, so where fx-c is the lower store, a higher tier's word written in it is found

  @AC-cross_tier_scan-49
  Scenario: A declared identifier is format as a key or as a value that names it
    Given the kit's schemas declare the field name fx_tablename and the enumeration value fx_status
    When a store writes "table: fx_tablename", "statuses: {fx_status: shown}" or "kinds: [fx_status]"
    Then none of those identifiers is the store's material
    But a name without an underscore, or one the schemas don't declare, is matched as before

  @AC-cross_tier_scan-50
  Scenario: A hidden note's block holds a lower store by its values, never by its keys or its fence
    Given fx-c's note holds a block of kind fx-example with "speaker: Fx Speaker"
    And an fx-open guide holds blocks of the same kind with "speaker: Other Person" and "speaker: Fx Speaker", and prose lines "Fx Speaker", "speaker: Other Person" and a sentence naming Fx Speaker
    When fx-c runs the scan
    Then the fence lines, the key "speaker" and the lines with Other Person are no finding
    But the value "Fx Speaker" in the block, the prose line that is exactly that value, and the sentence naming it are findings until fx-c releases "Fx Speaker" to fx-open
    # Awaiting the project custodian's confirmation of the wording (2026-11-13). A lower tier holding the value is no grant.

  @AC-cross_tier_scan-51
  Scenario: No passage runs across a block's lines or between prose and a block
    Given fx-c's note holds prose, a block with two six-word values, and more prose
    And fx-c's note holds a six-word line of prose, which fx-open writes as two list items of a block, and as prose running into a block
    When fx-c runs the scan
    Then five words taken across the two values, or from the prose into the block, are no finding in fx-open, in either direction
    But five words from inside one value, and five words of prose outside the blocks, are still passage findings

  @AC-cross_tier_scan-52
  Scenario: Structure in a block is read as rule 37 reads it in a YAML file
    Given fx-c lists the field "sort" as structure, and its notes hold the one-word lines "fxfileq" and "fxkindq" and a block with "sort: fxblockq" and "fxfield: fxheldq"
    And an fx-open guide's block writes "fxfileq" as a key, "sort: fxkindq", "other: fxkindq", "sort: fxblockq" and "sort: fxheldq"
    When fx-c runs the scan
    Then the key and "sort: fxkindq" are no finding, since structure isn't a copy of a line of prose
    And "sort: fxblockq" is no finding, since a short value of a structure field in fx-c's block isn't its material
    But "fxkindq" under a field fx-c doesn't list, "sort: fxheldq", which fx-c holds as a value, and "fxfileq" as a line of fx-open prose are still findings

  @AC-cross_tier_scan-53
  Scenario: A fence with no kind and a block that isn't valid YAML are matched as prose
    Given fx-c's note holds a fenced block with no kind and a block of kind fx-example that isn't valid YAML
    When fx-open writes a line of each block, and the fence line naming the kind, and fx-c runs the scan
    Then each is a finding, as a line of prose was before

  @AC-cross_tier_scan-54
  Scenario: A term from a term register is still found inside a block
    Given fx-c's term register holds a term, and an fx-open guide writes it as a key and as a value of a data block, and in its frontmatter
    When fx-c runs the scan
    Then each of those lines is a term finding

  @AC-cross_tier_scan-55
  Scenario: A lower file named for hidden material is a finding at the file's name
    Given fx-c holds the gloss "glossqy" and the two-word value "fxone fxtwo"
    And fx-open holds a text file named glossqy.md, a clip that isn't text named fxone_fxtwo.mp3, and a clip in a folder named glossqy
    When fx-c runs the scan
    Then each of the three files is a finding at line 0, the file's name, and nothing of a clip's bytes is read
    And a term from fx-c's term register in a clip's name is a term finding at line 0

  @AC-cross_tier_scan-56
  Scenario: A lower store repeating a higher tier's media name is held
    Given fx-c holds a clip that isn't text at media/fxfolderq/fxclip_nameq.mp3 and a text file named fxtextnameq.md
    When fx-open writes "fxclip nameq" in a line, names a file fxclip-nameq.txt, and writes "fxfolderq" in a line, and fx-c runs the scan
    Then each is a finding
    But a line of fx-open that says "media" or "fxtextnameq" is not: the kit's layout folder and a text file's name are no tier's material

  @AC-cross_tier_scan-57
  Scenario: A name that is only numbers or a single letter holds nothing
    Given fx-c holds clips named 0042.mp3 and q.mp3, and the values "0042" and "q"
    When fx-open writes "0042" and "q" in lines, holds clips named 0042.mp3, 00_42.mp3 and q.mp3, and fx-c runs the scan
    Then there are no findings

  @AC-cross_tier_scan-58
  Scenario: A release clears a name's words as it clears them in text
    Given fx-c holds the gloss "glossqy" and fx-open holds a clip named glossqy.mp3 and a line that says glossqy
    When fx-c runs the scan
    Then the clip's name and the line are both open findings
    And once fx-c grants "glossqy" to fx-open, both are accepted

  @AC-cross_tier_scan-59
  Scenario: No passage runs from a file's name into the file
    Given fx-a holds a six-word gloss
    When fx-open holds a file whose name is the gloss's first two words and whose first line is its next three, and fx-c runs the scan
    Then there is no passage finding
    But a file whose name alone holds five of the gloss's words in a row is a passage finding at line 0

  @AC-cross_tier_scan-60
  Scenario: A picture is screened by its description, and held when it has none
    Given fx-c holds the gloss "fxone fxtwo"
    And fx-open holds a picture whose description says "fxone fxtwo", a picture whose description holds nothing hidden, a picture with no description and a picture of a kind whose metadata the kit doesn't read
    When fx-c runs the scan
    Then the first picture is a finding at line 1, its description, and the second is no finding
    And each of the last two is a finding at line 0 named as an undescribed picture, for every tier hidden from fx-open
    And a release clears the first picture's finding, but nothing a tier releases or reviews clears an undescribed picture: only a description written into the file does
    And a database built before pictures were read is refused with a message to rebuild it

  @AC-cross_tier_scan-61
  Scenario: An entry's own names are terms of the entry, under its own options
    Given tier C's term register has an entry restricted in one case only, with an id, a register name and a variant; an entry that is listed and not enforced; an ordinary entry with an id and a register name; and an entry whose id is only a number
    When a lower store is scanned
    Then a line that writes the first entry's id in the case the register writes it is held as a term, and so is a line with the ordinary entry's id or its register name
    And a line that writes the first entry's names in another case, or any term of the entry that isn't enforced, is not held
    And the number names nothing, and a term too short to be a word is no rule
    And in an entry restricted in one case only, an id that is another case of the entry's own variant is that variant and no second rule: a line that writes it in the id's case is not held

  @AC-cross_tier_scan-62
  Scenario: A use a register's own exception lets through is counted and can be read
    Given lower lines that write a case-restricted name in another case, and a term of an entry that isn't enforced
    When the lower store is scanned
    Then each such line is a finding of its own kind, an allowed use, naming the tier whose register allows it, and it holds nothing
    And a line a rule of that tier already holds has no allowed use beside it
    And the scan's summary counts the allowed uses no review covers, and lists them by file and line only when asked
    And an agent acting for the tier can record that it read one, after which it is no longer counted
    And a finding of any other kind can only be reviewed by a person

  @AC-cross_tier_scan-63
  Scenario: A released form that names a file is a whole word without the file's suffix
    Given an orthography that uses the dot as a marker inside a word
    And fx-c releases a lexeme whose form is "stemA-sfx"
    When a lower line writes the file name "fxdir/stemA-sfx.md"
    Then the written word is "stemA-sfx", a form of the released lexeme, and the suffix stands as a word of its own
    But "stemA-sfx.mdx", "stemA.sfx" and a suffix with nothing before it are read as before

  @AC-cross_tier_scan-64
  Scenario: A value written as one word is found in a line only where its parts are written joined
    Given fx-c holds the values "fxef.fxgh" and "fxij-fxkl", each one written word, the value "fxmn fxop", written as two, and the id "fxab-fxcd"
    When fx-c runs the scan
    Then an fx-open line holding "fxef.fxgh" or "fxef-fxgh" is a finding
    But a line where one word ends in "fxef" and the next begins with "fxgh", and a line holding "fxij fxkl" among other words, are not
    And a line holding "fxmn fxop" or "fxmn-fxop" is a finding, since fx-c writes that value as two words
    And a line holding "fxab fxcd" is a finding, since an id is a label and its hyphen may stand for a space
    And a tier that writes the same parts as two words elsewhere still holds the spaced line, for that tier

  @AC-cross_tier_scan-65
  Scenario: An HTML character code is read as the character it stands for
    Given fx-c holds a passage of five words, and a term its register names that is written with an accented letter
    When fx-open writes three of the passage's words after three "&nbsp;" codes, the whole passage with "&nbsp;" between its words, and the term with the code for its accented letter
    Then the line of three words is not a finding, since a code is no word
    And the line holding the whole passage is a finding, and so is the line holding the term
    And a code with no closing semicolon, or a name HTML doesn't have, is read as it is written

  @AC-cross_tier_scan-66
  Scenario: A body field line a higher tier declares holds no lower line
    Given fx-c lists a body field in its .lectkit/structure.yaml
    And a document of fx-c writes an entry with a line of that field and a short value, and a line of another field
    When fx-open has lines copying each of the two
    Then the declared field's line isn't a finding, and the other line is
    And with the field declared by fx-open instead, both lines are findings

  @AC-cross_tier_scan-67
  Scenario: The ruling-citation formula is format, never material
    Given fx-c's prose holds a line "fxa fxb fxc project custodian's ruling fxd fxe fxf"
    When fx-open copies that line, and also writes "fxa fxb fxc fxd fxe" from another line of fx-c
    Then the copied citation line is no finding, since the formula is masked and the words either side stay apart
    But the plain five-word line is still a finding
