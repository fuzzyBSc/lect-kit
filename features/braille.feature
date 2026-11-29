Feature: Braille downloads for reading pages
  As a braille reader, or someone preparing pages for one
  I want each reading page as a braille file, with the lect's words written by the lect's own braille rules and marked as lect words
  So that a lect word is never read as a contraction of another language, and no file is saved in which a word has changed

  Carries out knowledge/spec_build.md, "The site shell (consumers)" and "Checking the site
  (a consumer)". The step runs after the pages are written. It reads only renderings/ and
  the store's render/braille.yaml (format braille-rules), which holds every cell of the
  print code and of the lect's signs, the cover page, the page size and every word the
  control shows. The kit holds no cell table. A lect word is an entry of a tagged element
  (data-syl), never a guess from a spelling. Examples use made-up graphemes (q, qh, x),
  made-up cells and made-up pages.

  @AC-braille-1
  Scenario: A store with no braille file gets no braille
    Given a store with rendered pages and no render/braille.yaml
    When the braille step runs, and when the site is checked
    Then no page is changed, no file is written, and nothing is reported

  @AC-braille-2
  Scenario: A malformed file stops the step, naming the file and the key
    Given render/braille.yaml that is not valid YAML, is not a mapping, names a section the kit doesn't have, lacks a section, or gives a cell that isn't a list of dot numbers
    Or an output that needs a table of characters and has none, or a geometry that isn't whole numbers
    When the configuration is loaded
    Then it stops with an error that names render/braille.yaml and the key at fault

  @AC-braille-3
  Scenario: A lect word is written grapheme by grapheme
    Given lect rules that give one grapheme a sign of its own and leave the others to be spelled with the print code's letters
    When a lect word is transcribed
    Then the grapheme with a sign is written with that sign, every other grapheme with its letters' cells, and each segment marker with the cells the store gives it

  @AC-braille-4
  Scenario: The break marker has no cell and comes back where it is needed
    Given an orthography whose break marker keeps two graphemes from reading as a third, and lect rules that give the break marker no cell
    When a word written with the break marker is transcribed and translated back
    Then no cell stands for the marker, and the word comes back with the marker exactly where its matching key has it

  @AC-braille-5
  Scenario: A word that would come back as another word fails the round trip
    Given lect rules under which two different words get the same cells
    When the word with the break marker is put through the round trip
    Then the round trip fails and says what came back
    And cells that are no sign of the lect come back as nothing

  @AC-braille-6
  Scenario: A capital in a lect word takes the print code's capital indicator
    Given a lect word whose first letter is a capital
    When it is transcribed
    Then the capital indicator stands before the first cell, the word comes back in lower case, and the round trip passes
    And with capitals switched off for lect words no indicator is written

  @AC-braille-7
  Scenario: Text that is not lect material is written in the store's print code
    Given a print code with letters, digits, punctuation, a capital indicator, a capital-word indicator, a number indicator and a grade 1 indicator
    When text with capitals, a word all in capitals, a number with a point in it, and a letter straight after a number is transcribed
    Then each is written with the store's cells and indicators, the number indicator once per number, and the grade 1 indicator before a letter whose cell is also a digit's

  @AC-braille-8
  Scenario: Marks, other alphabets and symbols follow the store's tables
    Given a print code with modifiers for combining marks, a second alphabet with its indicator, subscript digits, paired quotation marks, named symbols, characters to drop and runs said by one note
    When text holding each of them is transcribed
    Then a modifier stands before its letter, the second alphabet's letter takes its indicator, a subscript takes its indicator and the number indicator, a quotation mark opens before a letter and closes otherwise, and dropped characters leave nothing
    And a named symbol, a run and a symbol the tables don't have are each written as a transcriber's note in the store's words

  @AC-braille-9
  Scenario: Lect words are marked as lect words
    Given indicators for one lect word and for the start and end of a passage, and the number of words that make a passage
    When a line with one lect word among other text, and a line with a run of lect words, is transcribed
    Then the single word takes the word indicator, and the run takes the passage indicators around it and no word indicator inside
    And a tagged word that is not in the orthography is written in the print code with no indicator

  @AC-braille-10
  Scenario: Blocks are laid out on pages of the store's size
    Given a geometry of cells per line and lines per page, and indents for headings, paragraphs, items and preformatted lines
    When a main heading, a subheading, a paragraph longer than a line, a list item, a word longer than a line and a page break are laid out
    Then the main heading is centred with a blank line after it, a heading too long to centre starts at the margin, each kind of block has its indents, the long word is split across lines, no page starts with a blank line, and no page has more lines than the geometry allows

  @AC-braille-11
  Scenario: The file is written in the store's encoding
    Given an output of BRF with the store's table of characters, line end and page break
    When pages are encoded
    Then each cell is the table's character for it, lines end with the store's line end, and pages are parted by the store's page break
    And with a Unicode output the cells themselves are written

  @AC-braille-12
  Scenario: The cover page comes first
    Given a cover of headings and paragraphs with lect words marked in braces
    When a document is built
    Then the cover's blocks come first, the marked words written as lect words, and the page's own blocks start on a new page

  @AC-braille-13
  Scenario: Every reading page gets the download control's mount, the script and the rules
    Given render/braille.yaml and rendered pages at the top of the site and in a folder
    When the braille step runs
    Then each reading page the file's patterns allow carries, before the end of its body, one mount element naming the rules file and the words file, and a link to the script, reached from where the page is
    And braille/rules.json holds the store's rules for the browser, less the section that says which pages get the control
    And the script is in assets/, and the number of pages is reported

  @AC-braille-14
  Scenario: Skipped pages are left alone, a second run changes nothing, and a collection page says so
    Given a page the file's skip patterns name, a fragment with no body, and a page the file lists as a collection with a link pattern and a label
    When the braille step runs twice
    Then the skipped page and the fragment are unchanged, every other reading page has exactly one mount, and the collection page's mount carries its link pattern and label

  @AC-braille-15
  Scenario: The store's lect rules must cover the site's orthography
    Given a rendered site whose words file names a grapheme with a letter the print code has no cell for, or a segment marker the lect rules give no cells
    When the braille step runs
    Then it stops with an error naming render/braille.yaml and what has no cells
    And two graphemes given the same cells stop it too

  @AC-braille-16
  Scenario: The check reports tagged forms that don't survive braille and back
    Given a rendered site whose pages hold tagged elements, and lect rules under which some tagged words come back changed
    When the site's braille is checked
    Then each page with such words is an error giving the page and the number of words, and never a word
    And a page whose tagged words all survive is not reported

  @AC-braille-17
  Scenario: The check says when it had nothing to check
    Given a rendered site with pages and no tagged word, or with no words file
    When the site's braille is checked
    Then one warning says no tagged form was checked

  @AC-braille-18
  Scenario: The check counts tagged elements it can't read as tagged
    Given a page with a tagged element whose entries don't match its words in number, and a tagged word that is not in the orthography
    When the site's braille is checked
    Then the page gets a warning for each, giving the number and never the text

  @AC-braille-19
  Scenario: The browser's engine writes what the reference engine writes
    Given the rules as the braille step publishes them, and a list of lect words and blocks of text
    When the browser's script and the reference engine each transcribe them
    Then the cells, the back-translations, the round-trip verdicts and the encoded file are the same

  @AC-braille-20
  Scenario: The browser walks a page into blocks
    Given a page with headings, paragraphs, a list, a table with a header row, a preformatted block, a tagged element, and elements the rules say to skip
    When the script walks it
    Then headings, paragraphs, items and preformatted text are blocks in reading order, each table row is one item with every value after its column's header by the store's pattern, tagged words are lect words and their untagged neighbours are not, and nothing from a skipped element is a block

  @AC-braille-21
  Scenario: The browser refuses to save a file in which a word has changed
    Given a page with a tagged word that fails the round trip
    When the script builds the page's braille
    Then the result lists the failure, and the control shows the store's failure wording and offers no file
    And with every word surviving the result holds the encoded file and its number of pages

  @AC-braille-22
  Scenario: A page made of parts offers each part as a file of its own
    Given rules whose walk names the selector of a part and where in a part its control goes, with a label and a file name pattern for a part
    And a page with two such parts, each with an id, and a collection on the page
    When the control is drawn
    Then each part has a button with the part's label, and the page has no button for the whole page
    And the collection's button is still there
    And pressing a part's button saves that part alone, under the pattern filled with the part's id
    And rules that name parts with no label or no file name for a part are an error naming the file and the key
