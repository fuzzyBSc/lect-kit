Feature: The shell around a rendered site
  As someone publishing a lect's record
  I want every page to carry one header, a home page that lists the pages, small files, and the files a reader needs to keep the site on a phone
  So that the pages read as one site, with every word of the shell held by the store

  Carries out knowledge/spec_build.md, "The site shell (consumers)". The steps run after
  the pages are written. They read only renderings/ and the store's render/shell.yaml
  (format site-shell). Examples use made-up pages and wording.

  @AC-site_shell-1
  Scenario: Every reading page gets the shared header
    Given render/shell.yaml with a header: a home link, navigation items and sections
    And rendered pages at the top of the site and in a folder
    When the shell is applied
    Then each page has the header straight after its body tag, with links that reach the site's top from where the page is
    And the navigation item of the page's section is marked as current, and the section's crumb is shown
    And the header's style and script are in assets/ and each page's head links them

  @AC-site_shell-2
  Scenario: Pages that aren't for reading are left alone, and a second run changes nothing
    Given a page the header's skip patterns name, a fragment with no body, and a file under assets/
    When the shell is applied twice
    Then none of those is changed, and every other page has exactly one header and one set of head links

  @AC-site_shell-3
  Scenario: The home page is built from the store's list of pages
    Given a landing section with a title, a heading, an introduction, groups of pages with titles and purposes, and a footer
    When the shell is applied
    Then the home page shows each group's heading and blurb, with the group's key as its anchor, and, for each page that was rendered, its title as a link and its purpose
    And a listed page that wasn't rendered is left out and counted
    And a rendered page at the top of the site that no group lists is shown under the wording's heading for other pages, and counted, unless the section says not to list it
    And the wording is escaped

  @AC-site_shell-4
  Scenario: Styles and scripts inside pages are made smaller
    Given a page with a style element and a script element that hold comments and spare space
    When the shell is applied with minifying on
    Then the style has no comments and no space a browser doesn't need, with the space around a plus sign kept
    And the script has lost only the comments that stand at the start of a line
    And an element with attributes, and a file that would not get shorter, are left as they are

  @AC-site_shell-5
  Scenario: The site can be installed
    Given an offline section with a name, a short name, colours, an icon text and an icon file of the store's
    When the shell is applied
    Then manifest.webmanifest names the site, its colours, its start page and its icons
    And icons/icon.svg shows the icon text in the icon colours, and the store's icon file is copied beside it
    And each reading page's head links the manifest, gives the theme colour, and loads the script that registers the service worker

  @AC-site_shell-6
  Scenario: The site's files are listed in packs a reader can keep
    Given packs that each name path patterns, one pack that takes the rest and is always kept, and patterns to leave out
    When the shell is applied
    Then offline/packs.json lists each pack with its label, its size and each of its files with a short hash, a file falling in the first pack whose pattern fits
    And the list's version changes when a file changes, and only then
    And a file no pack takes is counted

  @AC-site_shell-7
  Scenario: The service worker and the offline page
    Given an offline section with a cache name and a page with wording
    When the shell is applied
    Then sw.js carries the cache name, the list's version, and the files it keeps from the start
    And the offline page shows its wording, carries the header, and gives the script its words and the cache name

  @AC-site_shell-8
  Scenario: A store chooses its shell
    Given a store with no render/shell.yaml
    When the shell is applied
    Then nothing in renderings/ is changed
    And a file with only some sections runs only those steps
    And a file that is not a mapping, or names a section the kit doesn't have, stops with an error naming it

  @AC-site_shell-9
  Scenario: One command renders the pages and then the shell
    Given a built store with a page's wording and render/shell.yaml
    When "python scripts/render.py --store STORE" is run
    Then the page is written, the shell is applied to it, and a line is printed for each shell step with what it did

  @AC-site_shell-10
  Scenario: Sound, read-aloud and braille are steps a store asks for with their own files
    Given a rendered site and a store with a file for one of sound, read-aloud or braille, and no render/shell.yaml
    When the shell is applied
    Then that step runs over the rendered site, after the header and before anything is made smaller

  # Search, the edition chooser, the walkthrough and PNG icons.

  @AC-site_shell-11
  Scenario: The landing page can search a list of entries the site holds
    Given a landing section with a search rule naming an index file, an entry's address, the fields and the words
    When the shell is applied to a site that has the index
    Then the landing page has a search box whose mount carries all of them, and the site has the search script
    And the page holds no entry
    When the site has no such index
    Then the landing page has no search box, which is counted

  @AC-site_shell-12
  Scenario: A reader searches from the landing page
    Given a landing page with a search box
    When the reader types into the box
    Then the index is fetched once, and not before the box is used
    And the entries whose title or searched fields hold what was typed are listed, a title that is or starts with it first, each a link to the entry with its shown fields
    And both sides are folded by the store's patterns before they are compared
    And what matches nothing shows the store's words for that
    And nothing is kept in the browser

  @AC-site_shell-13
  Scenario: The header offers the editions of a chapters family
    Given a header with an editions rule naming a chapters family of the store's guides configuration
    When the shell is applied
    Then every header has a chooser listing each edition that has a contents page on the site, by the family's own labels
    And a page of one edition says which, and a chapter page says which chapter
    And the navigation item the rule names is marked as the one that follows the choice
    And a rule naming no family the store has, or a family with no contents page on the site, gives no chooser

  @AC-site_shell-14
  Scenario: A reader chooses an edition
    Given a site whose header has the chooser
    When the reader chooses an edition on a page of no edition
    Then the marked navigation item leads to that edition's contents page, parts of the page marked for another edition are hidden, and the choice is kept in the browser under the store's key
    And the next page opens with that choice
    When the reader chooses another edition on a chapter page
    Then the browser goes to the same chapter of that edition, or to its contents page where it has no such chapter
    And where the browser refuses storage the chooser still works for the page

  @AC-site_shell-15
  Scenario: A store can have a walkthrough page
    Given a store with a walkthrough file of doors, features and named targets
    When the shell is applied
    Then the page lists each door with its features: title, who it is for, what it is, what to try, and a link
    And a feature whose target is a named place has a link for each edition that has it: the contents page, or the first page the contents page links to that fits the target's rule
    And a feature whose page isn't on the site is left out and counted, and a door with no feature left is left out
    And the landing page links to the walkthrough where its section has the words, and never lists it as an unlisted page
    And a store with no walkthrough file has no such page

  @AC-site_shell-16
  Scenario: The site has PNG icons
    Given an offline section whose icon lists PNG sizes
    When the shell is applied
    Then each size is a PNG file of that width and height in the icon's colours, with the icon's letters drawn from a bitmap alphabet, or a disc where the text has a character the alphabet lacks
    And the maskable sizes keep the mark inside the middle of the square
    And the manifest lists each with its size and purpose, and each reading page names the store's touch-icon size
    And the same input gives the same bytes
    And a PNG the store keeps under its own icons folder by the same name is used as it is

  @AC-site_shell-17
  Scenario: The shell's scripts hold no words
    Given the search script and the header script
    Then outside their comments they show no text of their own
    And they parse

  @AC-site_shell-18
  Scenario: The shell writes an index of the site's chapters and tables for the search box
    Given a search rule whose `also` section lists groups, each with a heading and a kind: `chapters` (a chapters family of the store's guides configuration), `paradigm` (paradigm pages) or `sections` (pages whose headings with an anchor are sections)
    When the shell is applied
    Then a JSON file the rule names is written with one entry for each chapter each edition's contents page links: its title, its edition, the label of its edition and its headings of the levels the group names, less those the group's patterns drop
    And one entry for each lexeme a listed paradigm page lists: its headword, its gloss and a link to the lexeme on the page
    And one entry for each heading with an anchor of a listed sections page: the heading, the page's title and a link to the heading
    And each entry names its group, the mount carries the file's path and every group's heading in order after the dictionary's, and the page holds no entry
    And a listed page that wasn't rendered, and a group with nothing on the site, are counted
    And a kind the kit doesn't have stops the run
    And with no dictionary index the box still searches the site index, and with neither there is no box

  @AC-site_shell-19
  Scenario: A reader searches the dictionary, the chapters and the tables at once
    Given a landing page whose search box has a dictionary index and a site index
    When the reader types into the box
    Then both files are fetched once, and not before the box is used
    And the results are grouped under the store's headings, the dictionary's first, each group at most the rule's number
    And in a group a title that is what was typed comes first, then one that starts with it, one that holds it, a gloss that is it, a heading that holds it (linking to the heading) and a gloss that holds it
    And where the reader has chosen an edition only that edition's chapters are offered
    And where one file can't be fetched the other's results are still shown with the store's words for the failure
    And nothing is kept in the browser
