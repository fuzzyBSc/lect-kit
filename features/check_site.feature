Feature: Checking a rendered site
  As someone about to publish a lect's record
  I want the finished pages checked for what a reader would trip on
  So that a page showing its own markup, a link to nowhere, or a page too heavy for a phone is caught before it is published

  Carries out knowledge/spec_build.md, "Checking the site (a consumer)". The check reads
  only renderings/ and the `checks` section of the store's render/site.yaml. Findings name
  a file and what was found, never the text. Examples use made-up pages.

  @AC-check_site-1
  Scenario: Authoring marks that reach a reader are reported
    Given pages whose visible text holds a double-bracket link, a double asterisk against a word, an escaped tag, a code fence, a backtick span, or a class attribute written out
    When the site is checked
    Then each page is reported once for each kind of mark it shows
    And the same marks inside code, pre, script or style elements are not reported

  @AC-check_site-2
  Scenario: A store adds its own marks to look for, and pages to leave out
    Given a `checks` section with a named pattern of its own, a page exempt from the marks check, and folders to skip
    When the site is checked
    Then a page showing the pattern is reported under the pattern's name
    And the exempt page and the skipped folders are not reported

  @AC-check_site-3
  Scenario: Links must lead somewhere
    Given a page that links a file that isn't there, a fragment its target doesn't have, a page that is there, and an outside address
    When the site is checked
    Then the first two are reported and the others are not
    And a link written by a script, and a link inside a script element, are not followed
    And a fragment file's links are followed from the top of the site

  @AC-check_site-4
  Scenario: A page has a size a phone can take
    Given a page that compresses to more than the budget in `checks`, or to more than 100 KB where none is given
    When the site is checked
    Then the page is reported as a warning with its compressed size
    And with `strict: true` it is an error

  @AC-check_site-5
  Scenario: A page has a number of elements a phone can lay out
    Given a page with more elements than the limit in `checks`, or more than 1500 where none is given
    When the site is checked
    Then the page is reported with its count, counting nothing inside template and noscript elements

  @AC-check_site-6
  Scenario: The check command
    Given a rendered store
    When "python scripts/check_site.py --store STORE" is run
    Then it prints each finding and a count, and exits 1 if any is an error and 0 otherwise
    And a store with nothing rendered, or a site file that can't be read, exits 1 saying so

  @AC-check_site-7
  Scenario: The site check holds the site's audio to the media manifest
    Given a built store whose rendered site holds an audio file no row of its media manifest allows
    When "python scripts/check_site.py --store STORE" is run
    Then it prints an error naming the file and exits 1
    When it is run with "--register REG --audience T" for an audience whose site holds such a file
    Then the audience's own site is checked the same way
    And a store with no media manifest and no database is checked without the audio check
