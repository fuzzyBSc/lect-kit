Feature: A site for an audience that reads several stores
  As a project custodian whose community holds material at several tiers
  I want the same site rendered and checked for an audience one tier up, from the stores that audience reads
  So that readers of a restricted tier get the whole site with their own material in it, and nobody can take that site for the open one

  Carries out knowledge/spec_build.md, "Consumers for an audience", and the consumer side of
  knowledge/spec_classification.md, "Builds are per audience" and "Checking outputs for
  leaks". Examples use abstract fixture stores (tiers fx-open, fx-a, fx-b) and made-up pages.

  @AC-audience_site-1
  Scenario: A higher tier's wording adds to the lower tier's
    Given fx-open holds a page's wording and render/site.yaml, and fx-a holds the same wording file with one more link
    When the site is rendered for audience fx-a with the register
    Then the page carries fx-open's title and both links
    And the page is in fx-a's own renderings/ under the prefix fx-open's site file gives
    And nothing is written in fx-open's store

  @AC-audience_site-2
  Scenario: A higher tier can't change the lower tier's wording
    Given fx-a's copy of a wording file gives a different title from fx-open's
    When the site is rendered for audience fx-a
    Then the render stops with an error naming the file, and no page is written

  @AC-audience_site-3
  Scenario: A file with no format that two stores hold stops the consumer
    Given fx-open and fx-a each hold a file under render/ that no format claims
    When a consumer is run for audience fx-a
    Then it stops with an error naming the path and both tiers

  @AC-audience_site-4
  Scenario: A store the audience reads that isn't on this machine stops the consumer
    Given the register gives fx-a a store for fx-open that isn't there
    When "python scripts/render.py --register REG --audience fx-a" is run
    Then it exits 1 naming fx-open as not on this machine
    And scripts/check_guides.py and scripts/check_site.py do the same

  @AC-audience_site-5
  Scenario: The database and the renderings are the audience's own
    Given fx-a's store has been built for audience fx-a and fx-open's store has its own database
    When the site is rendered for audience fx-a
    Then the pages show rows of fx-a's database
    When fx-a's database was built for another audience
    Then the render stops with an error saying to run the build for this audience

  @AC-audience_site-6
  Scenario: Guides are found across the stores the audience reads
    Given fx-open holds one guide and fx-a holds another, and fx-open holds .lectkit/guides.yaml
    When "python scripts/check_guides.py --register REG --audience fx-a" is run
    Then it counts both guides under fx-open's rules
    When fx-a's .lectkit/guides.yaml adds a block kind to fx-open's list
    Then blocks of both kinds are checked

  @AC-audience_site-7
  Scenario: Every page of a build above the site's own tier says whose it is
    Given fx-open holds the site and fx-a's render/site.yaml gives a label and a note for audience fx-a
    When the site is rendered for audience fx-a
    Then every whole page starts with a visible mark holding that label and note and naming fx-a
    And a second render leaves one mark on each page
    When no wording is given for the audience
    Then the mark shows the name the register gives the tier

  @AC-audience_site-8
  Scenario: The render records the audience beside the pages
    Given a site rendered for audience fx-a from fx-open and fx-a
    Then renderings/<prefix>/audience.json names the audience, the tiers read lowest first, and the commit of each store as the database records it

  @AC-audience_site-9
  Scenario: The site's own tier renders the same with or without the register
    Given fx-open holds the site
    When it is rendered with "--store" and then with "--register REG --audience fx-open"
    Then every file is the same byte for byte, no page carries a mark, and there is no audience.json

  @AC-audience_site-10
  Scenario: The general-build test for the consumers
    Given a register whose every store is on the machine
    When "python scripts/check_audience_site.py --register REG --audience fx-open" is run
    Then the open tier is rendered as a single store and again as the register's audience, and it prints how many files were compared and exits 0
    When the two renders differ in a file
    Then it prints the file's path, never its content, and exits 1
    When a store of the register isn't on the machine
    Then it names the tier and exits 2, because the test wasn't made with every store present

  @AC-audience_site-11
  Scenario: Nothing a higher audience's render writes lies outside its own store
    Given a register with fx-open and fx-a
    When "python scripts/check_audience_site.py --register REG --audience fx-a" is run
    Then fx-a's site is rendered and the command reports no file changed in fx-open's store, and exits 0
    When the render writes or changes a file in fx-open's store
    Then the command names the tier and the file and exits 1

  @AC-audience_site-12
  Scenario: The check of a site knows whose it is
    Given a site rendered for audience fx-a
    When "python scripts/check_site.py --register REG --audience fx-a" is run
    Then a whole page with no mark, a mark naming another audience, and a missing audience.json are errors
    When a site rendered for the open tier holds a page carrying a mark, or an audience.json
    Then that is an error too

  @AC-audience_site-13
  Scenario: The finished pages of the open tier are screened for each higher tier
    Given the open tier's renderings hold a line that copies a value of fx-a's material
    When "python scripts/screen_site.py --register REG --tier fx-open" is run
    Then each higher tier whose store is present screens the pages in its own process with the proposal scan
    And the hold is printed as the file and line, never the matched text, and it exits 1
    When the pages hold nothing of a higher tier's
    Then it prints no match for each higher tier and exits 0

  @AC-audience_site-14
  Scenario: A higher tier that didn't screen the pages is named, never passed
    Given a higher tier's store isn't on the machine, or "--for" left it out
    When the pages are screened
    Then the tier is named as not screened and the command exits 2
    When there are no renderings, or the register has problems, or the tier is unknown
    Then it exits 3

  @AC-audience_site-15
  Scenario: A consumer takes a store or an audience, not both
    Given a consumer command
    When it is run with neither "--store" nor "--register" and "--audience", or with both
    Then it exits 1 saying which to give
    When the register has problems or doesn't hold the audience
    Then it exits 1 naming the problem

  @AC-audience_site-16
  Scenario: The view holds what the stores hold now
    Given a consumer has run for audience fx-a, writing the composed files under data/view/ in fx-a's store
    When a wording file is withdrawn from fx-open and a consumer runs again
    Then the view no longer holds it, and a file that didn't change isn't written again

  @AC-audience_site-17
  Scenario: A higher tier adds clips to the lower tier's media manifest
    Given the open store's media manifest lists one voice and one clip, and tier A's copy lists one more clip
    When the view is composed for tier A
    Then the view's manifest holds the voice and both clips, the open tier's first
    And each store's clip file is in the view

  @AC-audience_site-18
  Scenario: Two audiences' sites kept on one device never share a cache
    Given a site whose shell file names the cache fx, rendered for the audience fx-a above the tier the site belongs to
    When the shell is applied
    Then the service worker and the offline page name the cache fx-fx-a
    And the same site rendered for its own tier names the cache fx
