Feature: Rendering a store's guides as pages
  As someone publishing a lect's guides
  I want each family of guides turned into pages by the store's own configuration, with every cited line taken from the database
  So that the kit knows no project's folders, labels or wording, and a page never shows a copy of the record that has gone stale

  Carries out knowledge/spec_build.md, "Rendering guides (a consumer)". The store's
  render/guides.yaml (format guide-pages) names the families, maps its block kinds to the
  kit's block renderers, and holds the citation line's wording. Examples use an abstract
  fixture store: block kinds fx-key, fx-quote, fx-list, fx-note, fx-made, fx-table and
  fx-later, lects fx-a and fx-b, and made-up forms.

  @AC-guide_pages-1
  Scenario: A family is a page, built when the store has wording for it
    Given render/guides.yaml naming three families and wording files for two of them
    When the store is rendered
    Then the two families' pages are written and the third is reported as skipped

  @AC-guide_pages-2
  Scenario: A dictionary family is one assembled page in the configured order
    Given a dictionary family whose order puts files starting with a digit first by file name, then the rest by title ignoring a leading "-", then files starting "x-"
    When the store is rendered
    Then the page holds one section per guide in that order
    And each section's id is the family's anchor prefix and the file name, with a leading "-" written as the configured word

  @AC-guide_pages-3
  Scenario: Each dictionary entry is also a fragment, and a withdrawn entry leaves none
    Given a dictionary family with a fragments folder, rendered once
    When a guide is deleted and the store is rendered again
    Then the folder holds one fragment per remaining guide, named by its anchor, and the deleted guide's fragment is gone

  @AC-guide_pages-4
  Scenario: The dictionary's search index is written as JSON
    Given a dictionary family with an index path
    When the store is rendered
    Then the index holds a row per guide with its anchor, title and section, and its part of speech, gloss, lect label and variants where its frontmatter gives them

  @AC-guide_pages-5
  Scenario: The line under an entry's heading is built from frontmatter
    Given an entry whose frontmatter gives a part of speech, a gloss, lect statuses, a usage note, a plain variant and a variant marked with a lect
    When the store is rendered
    Then under the heading are the part of speech, cut into its pieces at the family's separators, the gloss and the lect label, the lect-marked variant beside its lect's name from the database, the plain variant under the wording's label, and the usage note
    And a variant that is the entry's own headword is not listed under the label
    And a frontmatter field the family doesn't map appears nowhere on the page

  @AC-guide_pages-6
  Scenario: Lect statuses combine into one label by the store's rule
    Given a lect label rule with an order, codes, a wording per status and a rule for one lect standing alone
    Then statuses for some lects give their wordings in order, joined and wrapped
    And one lect confirmed with every other not expected gives the standing-alone wording
    And a status the rule has no wording for is left out, and no statuses give no label

  @AC-guide_pages-7
  Scenario: A prose family is a page per guide and an index
    Given a prose family with a folder
    When the store is rendered
    Then each guide is a page in the folder, titled by its first heading
    And the family's page lists them by title, linking each

  @AC-guide_pages-8
  Scenario: A chaptered family is a set of pages per edition
    Given a chaptered family with two editions, each with a suffix, a folder, a lect and a contents guide
    When the store is rendered
    Then each edition's chapters are in its folder, its contents page is at the top, and the family's page links each edition's contents by the wording's label
    And a chapter links the chapters before and after it in the order its contents guide lists them
    And a guide that belongs to no edition is not written and is counted

  @AC-guide_pages-9
  Scenario: A link from one guide's page to another's follows where the pages are written
    Given a contents guide that links "chap-1_ea.html" and a chapter that links its other edition's file
    When the store is rendered
    Then each link points at the folder the target page is in, from the folder the linking page is in

  @AC-guide_pages-10
  Scenario: A citing block shows the writer's reading and the record's citation
    Given a block of a citing kind with a text, a gloss, a note and staged copies of the record's text
    And the block resolves to one unit of the database
    When the store is rendered
    Then the page shows the block's text, gloss and note, and one citation line built from the unit
    And none of the staged fields' text is on the page

  @AC-guide_pages-11
  Scenario: Every citation line is speaker, separator, place
    Given the citation wording of render/guides.yaml
    Then a unit with a time shows the timed wording with its source and whole second
    And a unit of a document under a work shows the work's public name and the unit's locator in the first locator wording that fits
    And a work with no public name shows the wording for an unnamed work, never its id, and is counted
    And a unit of a document rule listed as bare shows the bare wording
    And the speaker is the name the speaker table gives, and a unit with no speaker shows the place alone

  @AC-guide_pages-12
  Scenario: A citing block that doesn't resolve shows a note, not its staged text
    Given a citing block whose source the database doesn't hold, one that fits two units, and one that names nothing
    When the store is rendered
    Then each shows the wording's "not held" note and none of the block's text
    And each is counted as unresolved under its kind

  @AC-guide_pages-13
  Scenario: What the block leaves out comes from the unit
    Given a citing block with no gloss, resolving to a unit with a project gloss, or with a recorded translation only
    Then the page shows the project gloss, or failing that the translation
    And a citing block with no text shows the unit's text as its citation row holds it
    And where the unit is written in another spelling of as many words as the block's text, that spelling is shown beside it

  @AC-guide_pages-14
  Scenario: A sentence block is a table of its slots
    Given a block mapped to the sentence renderer with slots that carry a role, a form note, a link and a text
    When the store is rendered
    Then each slot is a column headed by its role and form note, linked where the link resolves, over its text
    And the gloss and the citation line span the table

  @AC-guide_pages-15
  Scenario: A word-list block lists its entries under the wording's heading
    Given a block mapped to the wordlist renderer with two entries
    When the store is rendered
    Then the heading is shown once, and each entry is a row with its text, gloss and citation line

  @AC-guide_pages-16
  Scenario: A source note shows its header and points, never staged content
    Given a block mapped to the source-note renderer with a source, chapter, section, alignments, differences and a staged content field
    When the store is rendered
    Then the header names the source by its work's public name, or failing that the wording for an unnamed work
    And the alignments and differences are listed under the wording's headings
    And the content field's text is nowhere on the page

  @AC-guide_pages-17
  Scenario: A constructed example says it was constructed and names its frame from the database
    Given a block mapped to the constructed renderer with a text, a gloss, a frame that cites a unit, and staged analysis
    When the store is rendered
    Then the page shows the text and gloss under the wording's mark for constructed lines
    And the frame is shown under its label as that unit's citation block, with the unit's text, gloss and citation line, or not at all and counted when it doesn't resolve
    And none of the staged analysis is on the page

  @AC-guide_pages-18
  Scenario: A table block is drawn from the database, with its cells left for a later stage
    Given a block mapped to the table renderer naming lexemes and slots, with staged rows
    When the store is rendered
    Then the table has the block's caption, a column per slot and a row per lexeme with the headword and gloss the database gives
    And each cell is empty and counted as pending, and no staged form is on the page

  @AC-guide_pages-19
  Scenario: A placeholder block emits nothing and is counted
    Given a block of a kind mapped to the placeholder renderer
    When the store is rendered
    Then nothing of the block is on the page and the kind is counted as a placeholder

  @AC-guide_pages-20
  Scenario: A block the configuration doesn't map stops the render
    Given a guide with a block of a kind render/guides.yaml doesn't map, or a block that isn't valid YAML
    When the store is rendered
    Then the render stops with an error naming the guide and the line
    And a fenced block with no kind is shown as code

  @AC-guide_pages-21
  Scenario: A [[link]] resolves by the rule the guide check uses
    Given guides that link another entry by its headword, by a variant, by its file name, with a label, inside a table and inside a block's gloss
    When the store is rendered
    Then each is a link to that entry's anchor showing the label, or the entry's title when it has none
    And a link from another family's page points at the dictionary's page
    And a link naming no guide is shown as plain text and counted

  @AC-guide_pages-22
  Scenario: Markdown becomes plain HTML
    Given a guide with a table that follows a paragraph with no blank line, a definition list and emphasis
    When the store is rendered
    Then the page holds a table, a definition list and the emphasis as elements
    And text a block field holds is escaped, with code and emphasis marks honoured

  @AC-guide_pages-23
  Scenario: Configuration the renderer can't use stops the render
    Given a render/guides.yaml that is not a mapping, names an unknown key, an unknown family kind, an unknown block renderer, two families of one name, or a family with no guides pattern
    When the store's pages are asked for
    Then it stops with an error naming render/guides.yaml and what is wrong
    And a store with no render/guides.yaml has no guide pages

  @AC-guide_pages-24
  Scenario: A page reports what it read, wrote and could not show
    Given a family with resolved, unresolved and placeholder blocks and an unresolved link
    When the store is rendered
    Then the page's counts give guides read, blocks shown, unresolved and placeholder per kind, and links unresolved

  @AC-guide_pages-25
  Scenario: A unit with no speaker in the database shows the block's own speaker field
    Given a citing block with a speaker field, resolving to a unit the database gives no speaker
    When the store is rendered
    Then the citation line opens with the block's speaker field as written
    And a unit the database gives a speaker shows that speaker, whatever the block says

  @AC-guide_pages-26
  Scenario: Earlier spellings of an entry's word are listed under its heading
    Given render/entry_spellings.yaml registering a spelling register with a label, a year and a lect
    And an entry whose headword, a variant, or either with its inner segment markers dropped, is a modern form of a row of that register
    When the store is rendered
    Then under the heading the wording's label is followed by each such row's spelling and its register's label, oldest first, grouped under each lect's name
    And a row whose own source text names a listed prefix, not followed by a letter or digit, takes that prefix's label and year
    And a row with its own lect field is grouped under that lect; a row of a register of several lects with none is listed last under the wording for an unrecorded lect
    And a register the file doesn't register, a row holding a listed skip text, and a row with no lect of a register that requires one, are not shown
    And nothing is read from the entry's own frontmatter list of spellings

  @AC-guide_pages-27
  Scenario: A row that is another word's spelling is kept off an entry by a reasoned exclusion
    Given an exclusion naming an entry's file, a modern form or spellings, and a reason
    When the store is rendered
    Then the rows it names are not shown on that entry, and are shown on any other
    And exclusions that fired and that matched nothing are counted
    And an exclusion with no reason stops the render

  @AC-guide_pages-28
  Scenario: An entry is about a lexeme
    Given an entry whose frontmatter names a lexeme the database holds, one whose headword is one lexeme's headword, one whose headword is two lexemes' headword, and one whose headword is no lexeme's
    When the store is rendered
    Then the first two are linked to their lexemes, and the other two are counted as having several and none
    And an entry with no headword is not counted

  @AC-guide_pages-29
  Scenario: Words of related lects are listed under the heading only as far as the store allows
    Given a lexical link of a listed status from an entry's lexeme to a lexeme of a lect's own lexicon, where the lect is not one the labels cover
    When the family's cognates rule requires only the link
    Then under the heading the wording's label is followed by the lect's name and that lexeme's headword
    When the rule requires attestation
    Then nothing is shown and the link is counted as awaiting attestation
    And a link of another status, or to a lect the labels cover, is never shown

  @AC-guide_pages-30
  Scenario: A derived block lists the lexemes built on the entry's lexeme
    Given a block mapped to the derived renderer, with staged rows
    When the store is rendered
    Then the lexemes the database derives from the block's lexeme, or failing that the entry's, are listed with headword and gloss, where their status is one the mapping lists
    And no staged row is on the page, and a block with nothing to list leaves nothing

  @AC-guide_pages-31
  Scenario: A section heading left with nothing under it is not shown
    Given a guide where a bold line standing alone is followed only by a block that renders nothing, before the next such line, a rule, or the end
    When the store is rendered
    Then that bold line is not on the page
    And a bold line with text or a shown block under it stays

  @AC-guide_pages-32
  Scenario: Entries with one title are ordered by the order group's tie rule
    Given an order group by title with a tie rule naming a frontmatter field and values
    When two entries have the same title
    Then the one whose field has a listed value comes first

  @AC-guide_pages-33
  Scenario: Arrows and spanning rows
    Given a guide that writes "->" in prose and a table row whose cells after the first are empty
    When the store is rendered
    Then the arrow is shown as an arrow character, and the row is one cell spanning the table

  @AC-guide_pages-34
  Scenario: Headings inside a dictionary entry carry ids that can't collide
    Given two entries that each have a heading "Notes"
    When the store is rendered
    Then each heading's id is its entry's anchor followed by the heading's own slug

  @AC-guide_pages-35
  Scenario: Speakers' names sit behind a reveal where the store asks for it
    Given render/guides.yaml asking for speakers' names to be hidden, with a stand-in for one speaker, a default stand-in, and one further name with its stand-in
    When the store is rendered
    Then each name of the speaker table, and the further name, in a page's text is a control showing its stand-in, with the name beside it hidden
    And the page carries the reveal's script, its style, a switch for all names with the store's wording, and the store's storage key
    And a name inside a tag's attributes is left alone
    And a store that doesn't ask shows names plainly and carries no script

  @AC-guide_pages-36
  Scenario: An entry's paradigm is drawn from the database where the guide has the block
    Given an entry about a lexeme, with a block mapped to the paradigm renderer that holds staged cells
    And the database holds the lexeme's cells in two lects
    When the store is rendered
    Then where the block stood is a table with a row per slot in the model's order, labelled by the wording's slot labels, and a column per lect the lexeme has cells in, in the lect table's order
    And above it are the lexeme's class in the wording for its paradigm and how many of its rows are shown
    And none of the staged cells is on the page, and a block on a guide about no lexeme shows nothing

  @AC-guide_pages-37
  Scenario: Each cell of a paradigm says whether it was recorded or built
    Given cells the join gives as attested, as built with no unit, as contested, as ruled out, and as reached by no rule
    When the store is rendered
    Then a recorded cell shows the wording for recorded and the one citation line of the unit that attests it
    And a built cell shows the wording for built and the rule and shape of each step that built its form
    And a ruled-out or empty cell shows its wording and the reason the database gives
    And a cell's other shapes are listed after its form, and the one a unit recorded is named
    And where the lects' forms differ each lect's cell holds its own form, and neighbouring cells that say the same are one cell
    And the cells shown are counted by state

  @AC-guide_pages-38
  Scenario: Which rows of a paradigm are shown is the store's rule
    Given a show rule listing slot groups, recorded, ruled out and differing
    When the store is rendered
    Then a row is shown when its slot's group is listed, or a lect records it, or a lect rules it out, or its forms differ between lects
    And the rows left out are counted
    And with no rule every row that has a form or a reason is shown

  @AC-guide_pages-39
  Scenario: A guide with no block is given a paradigm where the family says so
    Given a family that gives a paradigm under a heading, before listed headings, except to guides a frontmatter value exempts
    When a guide about a lexeme has no block of the named kind
    Then the paradigm stands under the guide's bold line of that heading, or under a new one before the first listed bold line it has, or at the end
    And a guide that has the block is not given a second, an exempt guide is given none, and a guide with nothing to show gets no heading
    And a bold line whose block now shows a paradigm is on the page

  @AC-guide_pages-40
  Scenario: A derived word and an entry about no one lexeme still show cells
    Given an entry about a lexeme the model derives from a slot of another, and an entry whose frontmatter names slots and example lexemes
    When the store is rendered
    Then the first shows that one cell of the base lexeme, under the wording that names the slot and the base
    And the second shows a row for each example and slot, headed by the example's headword, the slot and the example's label
    And an example or slot with no cell is counted

  @AC-guide_pages-41
  Scenario: The constructions an entry's lexeme licenses are shown as frames
    Given a construction whose licence names an entry's lexeme, with roles, and frame cells from the derived stage
    When the store is rendered at a block mapped to the frame renderer, or for a family that gives frames
    Then the frame shows the construction's name, its gloss frame with each role as an element, a row per role with how it is marked, and each lect's status in the wording's words
    And nothing staged in the block is on the page, and an entry whose lexeme licenses nothing shows none

  @AC-guide_pages-42
  Scenario: A table block's cells are marked recorded or built
    Given a table block and the join's verdict on its cells
    When the store is rendered
    Then each cell carries its state as a class and the mark the wording gives that state
    And under the table is a key of the marks used, in the wording's words
    And a store with no wording for marks, or a database with no join, shows the forms unmarked

  @AC-guide_pages-43
  Scenario: A word of a related lect is shown once its own lect's record attests it
    Given a lexical link to a lexeme of another lect's lexicon, and a family whose cognates rule requires attestation
    When a cell of that lexeme in its own lect is attested
    Then the word is listed under the heading
    And a linked word with no attested cell in its own lect is held back and counted

  @AC-guide_pages-44
  Scenario: The words of a constructed line are placed from the database
    Given a constructed block with a lect label and a text whose words are recorded in that lect, built by a cell of that lect, a bare headword, recorded only in another lect, named in the block's licence, and nowhere
    When the store is rendered
    Then the line's mark is the wording's summary for the weakest placing among its words
    And behind the wording's control each word is listed with the wording for its placing, the unplaced ones marked
    And lines with every word placed, lines with a word unplaced or outside its lect, and such words, are counted
    And nothing is read from the block's staged analysis
    And a chapter's block with no lect label is placed in its edition's lect

  @AC-guide_pages-45
  Scenario: A constructed line's frame is a recorded unit, or the block says why not
    Given constructed blocks whose frame resolves, names nothing the database holds, is absent, and says it follows none with a reason
    When the store is rendered
    Then the first shows the unit's citation line, the second and third the wording for a frame that doesn't resolve, counted, and the last shows no frame line and is not counted

  @AC-guide_pages-48
  Scenario: A derived word's entry shows the cells built on its base's slot
    Given a lexeme the model derives from slot-1 of a base, with no cells of its own
    And a slot table in which one slot takes slot-1 as its stem, another shares slot-1's parts but its last, and a third shares nothing
    And a continuation table that lets a further slot follow slot-1, and a generation file that names the cell of such a pair
    When the store is rendered
    Then the derived word's entry shows the base's slot-1 cell, the two slots the slot table builds on it and the continuation's cell, in the slot table's order
    And not the slot that shares nothing, and not a cell built on slot-1 that has no form and no reason
    And the cells built on the slot are counted
    And where the store has a rule for which rows show, the cells built on the slot follow it and the base's own cell still shows

  @AC-guide_pages-50
  Scenario: A link's bracketed description chooses between guides that share a name
    Given two guides that both list the variant "-ko", one whose gloss field says "fx-doer" and one whose says "fx-place"
    And a link rule that names the gloss field as what a description is held against
    When a guide links to "-ko (fx-place)", to "-ko (the fx-doer one)" and to "-ko"
    Then the first link goes to the second guide and the second to the first
    And the link with no description goes to the first guide that has the name, as does every link where the rule names no field
    And a guide whose headword is the name comes before a guide that lists the name as a variant

  @AC-guide_pages-46
  Scenario: The dictionary's glossary is written from the guides the family names
    Given a family with a glossary of two groups, each naming a guide, a pattern, and how names are cut from its first group
    When the store is rendered
    Then the glossary file holds each group's names with their explanations, marks dropped, the first explanation of a name standing, and each group's guide's anchor
    And a group whose pattern can't be read, or has fewer than two groups, stops the render

  @AC-guide_pages-47
  Scenario: The endings a search may strip are written from the model tables
    Given a family with a morphology rule naming suffix files, a class note pattern, rule files, further shapes and a minimum root
    When the store is rendered
    Then the morphology file lists each suffix row keyed without the orthography's markers, with its written form, its gloss less the class note, and the classes the note names
    And each shape of the rule files, glossed by the slots it fills, and each further shape, longest key first
    And a key that exactly one entry's bound headword or variant has carries that entry's anchor

  @AC-guide_pages-49
  Scenario: A shape of a class file is glossed by the slots its rule key is a part of
    Given a class file whose rows are keyed by rule keys, a generation file whose namespace reads it, and a slot table whose slots name those keys as parts
    And a morphology rule that glosses that file by slot, with a label for one slot, names for the classes and a pattern for the class note
    When the store is rendered
    Then each shape's gloss names, for each rule key it fills, the slot with the fewest parts that uses the key, by its label or its name spaced
    And the note names the classes the shape fills that key in
    And a key no slot uses adds nothing, a shape another source already glossed keeps that gloss, and a shape no other source lists is not added

  @AC-guide_pages-51
  Scenario: Every presentation of a recorded unit uses one citation block and its checks
    Given a unit of the database shown by a guide's citing block, a paradigm page's recorded cell, a trainer's reveal, a sample lesson, a chapter's "From the record" set and a sentence builder
    Then each takes the unit's text, other spelling, gloss, citation line and lect's label from the one function that makes a citation block's content, and each prints the block by the one function that renders it
    And the text is the writer's where a block gives one, else the unit's as its citation row holds it, with a doubt mark or other notation exactly as written
    And the checks that hold a citing block to the record (one unit at the place, the lect, an attesting document) are one function that the guide check and the builders both use

  @AC-guide_pages-52
  Scenario: A presentation marks a cited word inside the citation block by the block's one hook
    Given a unit's citation block and the places of a word in its text
    When a presentation asks for the block with those places
    Then the block is the same block with each place wrapped as the cited word, the text otherwise as written, a doubt mark included
    And a word is found where it stands as written with no letter either side, and a word the text doesn't hold has no place
    And with no places the block is exactly the block a guide's citing block shows
    And the cited word's style is in the one rule set of the citation block, which a guide page and every other page that shows the block carry and none restyles
    And a block made for a script to insert is what its page would print: speakers' names behind the page's reveal, its words marked as printed words are

  @AC-guide_pages-53
  Scenario: Lines that follow another lect's recorded line are said to once for the guide
    Given the store's wording for constructed lines has a sentence for borrowed frames, with a place for the lines' lect and a place for the lects lent from
    And a guide with two constructed blocks of lect B whose frames are recorded units of lect A, and a guide whose constructed line and its frame are both of lect A
    When the store is rendered
    Then the first guide shows the sentence once, before its first constructed block, naming lect B and lect A by their names, and it is counted
    And the second guide shows no such sentence
    And with no such wording in the store, no guide shows one
