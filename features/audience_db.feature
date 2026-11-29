Feature: An audience's database of everything it can see
  As a project custodian whose community holds material at several tiers
  I want each audience to build one database of everything it can see, with the tier of every value
  So that a leak scanner can find restricted material that was described or copied into a lower store, not only material that names a restricted term

  Carries out knowledge/spec_classification.md, "Audience database", and the part of
  "Builds are per audience" that says each audience gets its own copy.

  The database holds readable restricted text, so it is as restricted as its audience
  and is built only on request, outside every store and every git working tree, and is
  never kept. A term register catches material that names a restricted thing; this
  database is what lets a scanner catch material that describes one, or copies it.

  @AC-audience_db-1
  Scenario: The database reads the audience's own store and the stores it sees, and no other
    Given a register where tier C sees the open tier and tier A, and tier P sees only the open tier
    When the database is built for audience C
    Then it reads the open, A and C stores, lowest first
    And nothing from tier P's store is in it

  @AC-audience_db-2
  Scenario: A store the audience sees that isn't on this machine stops the build
    Given the audience sees tier A and tier A's store is absent
    When the database is built
    Then the build stops with an error naming tier A as not on this machine

  @AC-audience_db-3
  Scenario: Every line and value is kept as source with its store, file and line
    Given the same value written in the open store and in tier A's store
    When the database is built
    Then the source view holds it once for each store, with that store's tier, the file's relative path and the line number

  @AC-audience_db-4
  Scenario: Model material is credited to every tier whose copy writes it
    Given a sense written in the open store and written again unchanged by tier A, and a new sense tier A adds
    When the database is built
    Then the repeated sense is model material of the open tier and of tier A, since a higher tier never restates
    And the new sense is model material of tier A, pointing at the line in tier A's file that writes it
    And numbers, ids, comments and short notes that tier C adds are model material of tier C

  @AC-audience_db-5
  Scenario: A mapping key is recorded at the tier that added it
    Given tier C adds a key to an entry that a lower tier holds, and keys of its own in a file only it has
    When the database is built
    Then each of those keys is model material of tier C, at the line that writes it

  @AC-audience_db-6
  Scenario: Lookups don't depend on case
    Given tier C holds a value in lower case
    When the value is looked up in upper case
    Then it is found as model material of tier C

  @AC-audience_db-7
  Scenario: A text file held at several tiers is layered line by line
    Given the open store and tier C both hold a note at the same path, and tier C's copy adds one line
    When the database is built
    Then the shared line is model material of the open tier and of tier C
    And the added line is model material of tier C only

  @AC-audience_db-8
  Scenario: Passages of five words are kept, even when they wrap across lines
    Given a sentence tier A adds, and a note whose sentence wraps across two lines
    When the database is built
    Then each run of five consecutive words is held as a passage with the tier of the value it came from
    And a run that crosses the line break is held too

  @AC-audience_db-9
  Scenario: A "#" inside a quoted or block value isn't a comment
    Given a YAML file with a real comment, a quoted value containing "#", and a block value with a line starting "#"
    When the database is built
    Then only the real comment is recorded as a comment

  @AC-audience_db-10
  Scenario: Lines with no letter or digit aren't material
    Given a note with a frontmatter fence, a table rule and an ordinary line
    When the database is built
    Then the fence and the rule are kept as source but aren't model material
    And the ordinary line is model material

  @AC-audience_db-11
  Scenario: A tier's kit folder is its material, whether or not it is the audience
    Given the audience's store and a lower store each hold a file in their .lectkit/ folder
    When the database is built
    Then each file is the material of its own tier, as it is in every other audience's database
    But the audience's scan key and its .lectkit/reports/ folder aren't in it, and no tier's reports folder is material

  @AC-audience_db-12
  Scenario: The database records a digest of each store it read
    Given a database built for audience C
    When a file in tier A's store changes, or tier A changes its not_material.txt list, and the database is rebuilt
    Then there is one digest for each store read
    And only tier A's digest changes

  @AC-audience_db-13
  Scenario: A tier's own list of what isn't its material
    Given tier C lists a note in .lectkit/not_material.txt, and the open tier lists its README in its own list
    When the database is built
    Then tier C's note is kept as source but isn't model material, and the rest of tier C's files are
    And the open tier's README is still kept as source
    And the list itself isn't model material

  @AC-audience_db-14
  Scenario: Exclusion patterns are read like .gitignore, and unclear syntax is an error
    Given patterns in a not_material.txt list
    When they are read
    Then a bare name matches at any depth, a leading "/" anchors to the top, "**" spans folders, and a trailing "/" means a folder
    And comment lines and blank lines are ignored
    And a pattern with "!", "[ ]", a backslash or a "#" after the start of the line is an error

  @AC-audience_db-15
  Scenario: Short values of the tier's structure fields aren't material
    Given tier C lists "status" in .lectkit/structure.yaml
    And tier C's files hold short and long status values, and a status line in closed and in unclosed frontmatter
    When the database is built
    Then a status value of three words or fewer isn't model material, but is still kept as source
    And a longer status value, and other fields, are model material
    And the status line in closed frontmatter isn't model material, and in an unclosed fence it is

  @AC-audience_db-16
  Scenario: A term register's terms and keys aren't material, but its labels are
    Given tier C names a term register in the register file, holding a term, a variant and a label
    When the database is built
    Then the term, the variant and the register's keys aren't model material, but are kept as source
    And the label is model material of tier C

  @AC-audience_db-17
  Scenario: Every table and every row carries a tier the audience reads
    Given a database built for audience C
    Then every table has a tier column that can't be empty, and every row's tier is one of the tiers read
    And every passage has the tier of the value it was cut from
    And the database as a whole is classified as audience C
    When a row of an unread tier is added, or a passage's tier is changed, and the database is opened
    Then opening it fails

  @AC-audience_db-18
  Scenario: A lower store that copies material added above is a candidate leak
    Given the open store has a file holding one value tier C added and one key both tiers write
    When the database is queried for open-store values that equal tier C's material, leaving out keys the open tier also uses
    Then only the line with tier C's added value is found, by file and line

  @AC-audience_db-19
  Scenario: A store that is a git checkout holds what git holds
    Given tier C's store is its own git checkout, with an ignored folder holding a binary file and a new file that isn't ignored
    When the database is built
    Then the build succeeds, the ignored folder isn't read, and the new file is model material of tier C

  @AC-audience_db-20
  Scenario: A symbolic link in a store stops the build
    Given tier C's store holds a symbolic link
    When the database is built
    Then the build stops with an error saying symbolic links aren't allowed in a store

  @AC-audience_db-21
  Scenario: A YAML file holding more than one document stops the build
    Given tier C's store holds a YAML file holding two documents
    When the database is built
    Then the build stops with an error saying the file holds more than one YAML document

  @AC-audience_db-22
  Scenario: An unreadable file stops the build, naming the file and never its content
    Given one of these: tier C holds a file that isn't UTF-8 text, a YAML file that doesn't parse, or one with a duplicated key, or tier A's copy of a layered file doesn't compose with the open tier's
    When the database is built
    Then the build stops with an error naming the file and none of its content
    And no database, finished or partial, is left at the output path

  @AC-audience_db-23
  Scenario: Media files are counted and left out
    Given tier C's store holds an image file
    When the database is built
    Then the build succeeds, reports one media file skipped, and records the image's store and path as skipped
    And none of the image's bytes is read as text: only its name is read (@AC-audience_db-33)

  @AC-audience_db-24
  Scenario: The database can't be written inside a store or a git working tree
    Given an output path inside any store in the register, or inside a git working tree
    When the database is built
    Then the build stops with an error saying where the path lies

  @AC-audience_db-25
  Scenario: The build command prints counts only
    Given a register and its stores
    When "python scripts/build_audience_db.py --register REG --audience fx-c --out FILE" is run
    Then it exits 0 and prints a "[BUILT] fx-c" line of counts, with no stored material
    And rebuilding while the database is open either succeeds or exits 1, leaving no temporary file behind

  @AC-audience_db-26
  Scenario: An aliased value is recorded once, at its anchor's line
    Given tier C's store holds a YAML file where a value is given an anchor and used again through an alias
    When the database is built
    Then the build succeeds and reads each alias as its anchor's content
    And that content is recorded once, at the anchor's line, not again where the alias is used
    # A tier's files go into its store as they were written, and some of them use aliases.

  @AC-audience_db-27
  Scenario: A field a file names for itself is a field name in that file
    Given a register file whose source header gives spelling_field as fx-as-written, in the open store
    And a higher tier's copy of the same file whose rows write their spelling under fx-as-written
    When the higher tier's database is built
    Then fx-as-written is no tier's material as a key in that file, nor as the value under spelling_field
    But fx-as-written written as a key in any other file is still the tier's material

  @AC-audience_db-28
  Scenario: A markdown file's frontmatter and data blocks are read by their shape
    Given tier C's note opens with frontmatter and holds a fenced block whose fence names the kind fx-example, with "speaker: Fx Speaker", a list and a comment in it
    When the database is built
    Then each fence line is kept as source of kind fence, and isn't model material
    And each key of the frontmatter and the block is kept as source at its file line, as a key, or as format where the kit's schemas declare it, and isn't model material
    And each value is kept as source under its field at its file line, and is model material of tier C, as is the comment
    And no line inside the frontmatter or the block is kept as a line, while the prose around them is read as before
    # Awaiting the project custodian's confirmation of the wording (2026-11-13). The same reading applies to every tier's copy.

  @AC-audience_db-29
  Scenario: A fence with no kind, and a block that isn't a mapping or a list, stay prose
    Given tier C's notes hold a fenced block with no kind, a block that isn't valid YAML, a block holding only a sentence, a block never closed, and frontmatter holding a list
    When the database is built
    Then every line of each, its fence lines included, is read as a line of prose, as before

  @AC-audience_db-30
  Scenario: A passage is cut within one value of a block, never across it
    Given tier C's note holds prose, then a data block with two short values and one value of six words, then more prose
    When the database is built
    Then the passages of the six-word value and of the prose are held
    And no passage joins two values, a key and a value, or the prose and the block

  @AC-audience_db-31
  Scenario: A structure field's short value in a block isn't material
    Given tier C lists "fxstatus" in .lectkit/structure.yaml
    And tier C's note writes fxstatus in its frontmatter with a long value, and in a data block with a short value, a short list and a long value
    When the database is built
    Then the short value and the list's value in the block aren't model material, and the long value in the block is, as in a YAML file
    And the frontmatter line of a listed field isn't model material whatever its length, as before
    And a value under any other field is model material

  @AC-audience_db-32
  Scenario: A YAML file and a text file that isn't markdown are read as before
    Given tier C holds a YAML file with a value that spells a fenced block, and a .txt file holding a fenced block
    When the database is built
    Then the YAML file is read by its keys and values only, with no fence rows
    And every line of the .txt file is read as a line of prose

  @AC-audience_db-33
  Scenario: Every file's name is a line of that file
    Given tier C's store holds a text file, a YAML file and an audio file that isn't text, in folders, with underscores and hyphens in their names
    When the database is built
    Then each file has one source row of kind "file name" at line 0, holding its path in the store with the extension dropped and each underscore read as a space
    And the audio file is still counted and recorded as skipped, and it has no other row

  @AC-audience_db-34
  Scenario: A media file is presumed to hold what its name says
    Given tier C's store holds media/fx_clipq/fxvoiceq-one.mp3 and a second clip in the same folder, and a text file named fxtextnameq.md
    When the database is built
    Then "fx clipq" and each clip's own name are tier C's model material of kind "file name", each held once
    And "media", a top folder the kit's layout declares, is not, and neither is the text file's name
    And a media file tier C lists in .lectkit/not_material.txt adds no material

  @AC-audience_db-35
  Scenario: Every audio type the media manifest accepts is a media file to the database
    Given tier C's store holds a clip that isn't text under each file extension the media manifest accepts for a clip
    When the database is built
    Then the build succeeds and each is counted as media and screened by its name

  @AC-audience_db-36
  Scenario: Renaming a media file makes a store's digest and its kept material stale
    Given a database built for tier C, and tier C's material kept by a screen, while tier C holds a clip
    When the clip is renamed and nothing else changes
    Then tier C's store digest differs, so the database is stale
    And the key the kept material was stored under differs, so the material is worked out again

  @AC-audience_db-37
  Scenario: A syllable display line is read as the words it spells
    Given tier C's structure file declares a syllable display: lines that open with "**Fxsyll:**", " - " between the syllables of a word and " / " between words
    And a markdown file of tier C holds the line "**Fxsyll:** FXA - bo / FXA / fxc - DE - fxe"
    When the database is built
    Then the line's source and material read "fxabo", "fxa" and "fxcdefxe" as its words, and no syllable of a longer word stands as a word
    And the same line in a store that declares no syllable display is read as written
    And a syllable display that lacks its opening words or one of its two marks stops the build

  @AC-audience_db-38
  Scenario: A picture is read by the description its own file carries
    Given tier C's store holds a JPEG and a PNG whose metadata carries a description, a JPEG that carries none, a picture of a kind whose metadata the kit doesn't read, and an audio clip
    When the database is built
    Then each described picture's description is the one line of that file, as source and as tier C's material, and its name is read as before
    And the picture with no description and the picture whose metadata can't be read are recorded as undescribed, and the build says how many there are
    And every one of them is still counted as a media file, no picture is decoded, and nothing of the clip is read but its name

  @AC-audience_db-39
  Scenario: A heading line a store declares is its format
    Given tier C's structure file declares the heading lines "**FX HEAD**" and "## Fx part"
    And a markdown file of tier C holds each of them on a line of its own, a line "**FX HEAD** fxmore", and a line "**FX OTHER**"
    When the database is built
    Then the two declared lines are source and are not tier C's material, as lines or inside a paragraph
    And the line with more on it and the heading that isn't declared are tier C's material
    And a headings list that isn't a list of lines stops the build

  @AC-audience_db-40
  Scenario: Where a corpus layer places its units is a join field
    Given a corpus document of tier C whose frontmatter says, under layer, which unit an added unit follows and which unit another precedes, and gives a fill
    When the database is built
    Then the anchors under follows and under precedes are source and are not tier C's material
    And the fill is tier C's material, and so is the added unit's own line
    And the same frontmatter in a file outside corpus/ is tier C's material throughout

  @AC-audience_db-41
  Scenario: A term register's names are its rules, not its material
    Given tier C's term register, whose entries have ids, register names, variants, labels, and a field that names another entry by its id
    When the database is built
    Then no entry's id, register name or variant is tier C's material, nor is the value that names another entry
    And the labels are tier C's material

  @AC-audience_db-42
  Scenario: A corpus document's material is what its lines say, without the format the corpus map declares
    Given a corpus map in the open store that claims transcripts, names a project section, its tables and their columns, and an analysis block
    And a speakers file in the open store, and a transcript of tier C at a path the map claims
    When the database is built
    Then the lines that open and close the project section, and the heading of a table the map names, are not tier C's material
    And no passage of tier C's material runs from a unit's anchor or its speaker's name into what the unit says, or from a row's unit into its cells
    And a unit line is still held as it is written, so a copy of the whole line is found
    And a header row is held as the column names the map doesn't declare, and a row as its cells without the unit
    And an attribution the speakers file doesn't hold, a line no rule describes and a document outside corpus/ are material as written
    And a store whose corpus map can't be read has no format: every line is material as written

  @AC-audience_db-43
  Scenario: Kept material goes stale when the corpus map or the speakers file changes
    Given tier C's material kept between screens
    When the open store's corpus map or speakers file changes
    Then the key tier C's material is kept under changes

  @AC-audience_db-44
  Scenario: A sentence a tier declares as generated is format in its analysis cells, and what is filled in is not
    Given tier C's structure file declares a generated cell, a sentence with a marked place for a word
    And a transcript of tier C whose analysis rows hold that sentence whole in a cell, the sentence with a word changed, and the sentence with more text after it
    When the database is built
    Then the cell that is the sentence whole is held as the word filled in, and no passage of tier C's material is cut from the sentence's fixed words
    And the cell with a word changed, and the cell with more text, are material in full
    And the sentence is material as written on a line outside the analysis tables
    And a lower store's declaration takes nothing out of tier C's cells
    And a declaration with fewer than three words beside its places stops the build

  @AC-audience_db-45
  Scenario: Rows under a header row a layer names by its code are material, not a header
    Given tier C's copy of a document of units holds a line with the code of a lower table's header row, a rule row and a row whose first cell reads as a column the map names
    When the document's material is read by its format
    Then the row is material in full, and no cell of it is taken out as a column header
    And a row that comes after a blank line, or under a heading named by its code, is still read as a header row

  @AC-audience_db-46
  Scenario: A body line that is only declared fields with short values is format
    Given tier C's structure file declares the body fields "fxkind" and "fx_part_name"
    And a markdown file of tier C holds, after its frontmatter, a line "fxkind: fxnounq", a line of two bold labels spelling those fields each with a short value, and prose
    When the database is built
    Then the field line and the label line are source and are not tier C's material, as lines or inside a paragraph
    And a line of a declared field with a value of more than three words, a line of a field that isn't declared, a label line where one label isn't declared, and an indented field line are tier C's material
    And a declared body field clears no frontmatter line, and a field listed only under fields clears no body line
    And a body_fields list that isn't a list of field names stops the build

  @AC-audience_db-47
  Scenario: A place a tier declares for several words keeps every word filled in as material
    Given tier C's structure file declares a generated cell, a sentence with a place marked for several words and a place marked for one
    And a transcript of tier C whose analysis rows hold that sentence whole with six words at the first place, whole with one word there, with a fixed word changed, with more text after it, with nothing at the first place, and with two words at the place marked for one
    When the database is built
    Then each cell that is the sentence whole is held as every word filled in at its places, and passages of tier C's material are cut from those words
    And no passage of tier C's material is cut from the sentence's fixed words in those cells
    And the cell with a fixed word changed, the cell with more text, the cell with an empty place and the cell with two words at the place for one are material in full
    And a declaration with fewer than three words beside its places stops the build
