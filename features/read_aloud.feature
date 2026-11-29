Feature: Reading a page aloud
  As someone who listens to a lect's pages instead of reading them
  I want each page read in order, with the lect's own words played by the site's sound and the rest spoken by my browser's voice
  So that a lect word is never read by the rules of another language, and I can pause, go back and go on without starting over

  Carries out knowledge/spec_build.md, "The site shell (consumers)". The step runs after
  the pages are written. It reads only renderings/ and the store's render/read_aloud.yaml
  (format read-aloud), which holds every word the control shows and every rule about what
  is read. A lect word is an entry of a tagged element (data-syl), never a guess from a
  spelling. Examples use made-up pages, wording and graphemes.

  @AC-read_aloud-1
  Scenario: A store with no read-aloud file gets no read-aloud
    Given a store with rendered pages and no render/read_aloud.yaml
    When the read-aloud step runs
    Then no page is changed, no script is written, and nothing is reported

  @AC-read_aloud-2
  Scenario: Every reading page gets the control's mount and the script
    Given render/read_aloud.yaml with wording, voices and rules
    And rendered pages at the top of the site and in a folder
    When the read-aloud step runs
    Then each reading page carries, before the end of its body, one mount element holding the store's configuration and a link to the script, reached from where the page is
    And the script and its style are in assets/
    And the number of pages is reported

  @AC-read_aloud-3
  Scenario: Pages that aren't for reading are left alone, and a second run changes nothing
    Given a page the file's skip patterns name, a fragment with no body, and a file under assets/
    When the read-aloud step runs twice
    Then none of those is changed, and every other page has exactly one mount

  @AC-read_aloud-4
  Scenario: The mount carries the store's words and nothing about which pages get it
    Given a configuration whose wording holds characters that mean something in HTML
    When the read-aloud step runs
    Then the mount's configuration reads back as the store wrote it, less the section that says which pages get the control

  @AC-read_aloud-5
  Scenario: A malformed file stops the step, naming the file and the key
    Given render/read_aloud.yaml that is not valid YAML, or is not a mapping, or names a section the kit doesn't have
    Or a section of the wrong shape, a missing wording key, a substitution with no match, or an unknown choice for a word with no sound
    When the configuration is loaded
    Then it stops with an error that names render/read_aloud.yaml and the key at fault

  @AC-read_aloud-6
  Scenario: English text is split into sentences a listener can step through
    Given a run of text with several sentences, a question inside brackets, a quoted sentence and an initial followed by a full stop
    When the script splits it
    Then each sentence is one part, the bracketed question and the initial do not end a part, and the quoted sentence ends one

  @AC-read_aloud-7
  Scenario: The store's substitutions decide what the voice says
    Given substitutions that say a symbol as a word, space out the characters of a matched group, round a matched number and lower the case of a matched label
    When the script prepares a run of text
    Then each match is replaced as its rule says, in the order the store lists the rules

  @AC-read_aloud-8
  Scenario: A page is walked into parts in reading order
    Given a page with a heading, a paragraph holding a tagged element whose entries mark one word as lect material and one as not, and elements the configuration says to skip
    When the script walks the page
    Then the lect word is a part of its own, naming its entry and its element
    And the words around it are text parts, the untagged word of the tagged element among them
    And nothing from a skipped element, a closed fold or an element that isn't displayed is a part

  @AC-read_aloud-9
  Scenario: A tagged word inside an element the store marks as never lect material is read as text
    Given a tagged element inside an element matched by the configuration's list of elements whose text is never lect material
    When the script walks the page
    Then its words are part of the surrounding text and no part names an entry

  @AC-read_aloud-10
  Scenario: A table is read cell by cell after its column headers
    Given a table with a header row and the table rule on
    When the script walks the page
    Then each filled cell is read after its column's header, an empty cell is left out, and the header row is not read on its own
    And with the rule off the table is read as its cells stand

  @AC-read_aloud-11
  Scenario: A lect word is played by the site's sound, and by the store's rule when there is none
    Given a page with a lect word, and a sound object that can play its entry
    When reading reaches the word
    Then the sound object is asked to play the entry, the word's element is marked as the one being read, and reading goes on when the clip ends
    And where no sound object is present, or it can't say the entry, the word is spoken by the system voice or left out, as the configuration says

  @AC-read_aloud-12
  Scenario: The control starts, pauses, steps and stops
    Given a page with the control and a browser with a system voice
    When the listener starts reading
    Then the start button shows the store's stop label and a toolbar shows the store's back, pause, forward and stop labels and the position by the store's pattern
    And pause keeps the place and shows the resume label, back and forward move one part, and stop or Escape removes the toolbar and restores the start label
    And the toolbar is one tab stop, and the arrow keys, Home and End move between its buttons, passing over one that can't be pressed
    And the voice used is the first the browser has for the language tags the store lists, in the store's order

  @AC-read_aloud-13
  Scenario: A browser with no system voice shows nothing
    Given a page with the mount and a browser with no speech
    When the script runs
    Then no control is shown, and the page's parts can still be listed

  @AC-read_aloud-14
  Scenario: Punctuation after a lect word is a pause, not a part
    Given a lect word followed by a comma or a full stop, and pause lengths in the configuration
    When the script walks the page
    Then the mark is kept with the word as its pause and no part is made of the mark alone

  @AC-read_aloud-15
  Scenario: A click while reading moves the reading there
    Given a reading under way
    When the listener clicks a lect word or a stretch of text on the page
    Then reading goes on from the part clicked, and a click on a link or a control keeps its own behaviour

  @AC-read_aloud-16
  Scenario: A mark shown on its own is said by the name the store gives it
    Given a configuration naming elements that show single marks and the words for each mark
    When the script walks an element whose whole text is one of those marks
    Then the mark's words are read in its place

  @AC-read_aloud-17
  Scenario: A page made of parts has a control on each part and none for the whole
    Given a configuration whose parts section names the selector of a part and where in a part its control goes, and a label for a part's control
    And a page with two such parts
    When the script runs
    Then each part has a start button with the part's label, placed after the element the configuration names, and the page has no button for the whole
    And starting one reads that part alone, and its button shows the stop label while the other keeps its own
    And starting the other while the first is read stops the first
    And a page with no such part has the one control for the whole page
    And a parts section with no label for a part, or a selector list that isn't text, is an error naming the file and the key
