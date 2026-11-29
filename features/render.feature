Feature: Rendering a store's pages from its database
  As someone publishing a lect's record
  I want pages made from the finished database, with every word of page wording held by the store
  So that the kit carries no project's wording and a page never shows a half-built database

  Carries out knowledge/spec_build.md, "Rendering pages (a consumer)". Examples use
  abstract fixture stores and a made-up page.

  @AC-render-1
  Scenario: A page with wording in the store is written under the site's prefix
    Given a built store whose render/site.yaml gives the prefix "fxsite" and a wording file for a page
    When the store is rendered
    Then the page's file is in renderings/fxsite/ under the file name its wording gives

  @AC-render-2
  Scenario: A page with no wording file isn't built
    Given a built store with wording for one of two pages
    When the store is rendered
    Then only that page is written, and the report names the other as skipped

  @AC-render-3
  Scenario: A store with no site file renders at the top of renderings/
    Given a built store with a page's wording and no render/site.yaml
    When the store is rendered
    Then the page's file is directly in renderings/ and its language code is "en"

  @AC-render-4
  Scenario: Wording a page needs and the file lacks stops the render
    Given a wording file with no title, or no file name, or a file name with a folder in it
    When the store is rendered
    Then the render stops with an error naming the page and the key

  @AC-render-5
  Scenario: Wording is escaped
    Given a page title holding "<b>"
    When the store is rendered
    Then the page shows the characters and holds no b element from the title

  @AC-render-6
  Scenario: A link names a page, and resolves to that page's file
    Given a page whose wording links to another page by name
    When the store is rendered
    Then the link points at the file name the other page's wording gives
    When the link names a page the store has no wording for
    Then the link isn't written

  @AC-render-7
  Scenario: A store with no database can't be rendered
    Given a store that hasn't been built
    When "python scripts/render.py --store STORE" is run
    Then it exits 1 with an error saying to run the build

  @AC-render-8
  Scenario: The render command prints what it wrote
    Given a built store with a page's wording
    When "python scripts/render.py --store STORE" is run
    Then it exits 0 and prints one line per page written
    When it is run with "--page" and a name the kit doesn't have
    Then it exits 1 naming the page

  @AC-render-9
  Scenario: Rendering leaves the database unchanged
    Given a built store
    When the store is rendered
    Then the database file is byte for byte what it was

  @AC-render-10
  Scenario: A page can write further files in folders of the site
    Given a page that adds the file "parts/a.html" beside its own
    When the store is rendered
    Then renderings/ holds the page's file and parts/a.html, and the report lists the further file under the page

  @AC-render-11
  Scenario: A further file must sit inside the site and be written once
    Given a page that adds a file at "../out.html", at a path starting with a dot, or at one path twice
    When the store is rendered
    Then the render stops with an error naming the page and the path

  @AC-render-12
  Scenario: A folder a page owns keeps nothing from an earlier render
    Given a page that owns the folder "parts" and wrote parts/a.html and parts/b.html last time
    When the store is rendered and the page now writes only parts/a.html
    Then parts/b.html is removed and the report names it

  @AC-render-13
  Scenario: The render command prints what each page counted
    Given a page of a store's guides that read two guides
    When "python scripts/render.py --store STORE" is run
    Then it prints the page's own file, how many further files it wrote, and each thing the page counted

  @AC-render-15
  Scenario: A page with nothing to show is not written
    Given a page that reports a count and says the store has nothing for it to show
    When the store is rendered
    Then no file is written for the page
    And the report names the page as not written, with its count
    And the render command prints that the page was not written, and the count

  @AC-render-14
  Scenario: A store's guide families render as pages beside the kit's own
    Given a built store with render/guides.yaml naming a family and a wording file for it
    When "python scripts/render.py --store STORE" is run
    Then the family's page is written, and "--page" with the family's name renders it alone
    When render/guides.yaml is not usable
    Then it exits 1 naming the file

  @AC-render-16
  Scenario: A page writes a further file that isn't text
    Given a page that adds the bytes of a file at "parts/fx.bin"
    When the store is rendered
    Then the file holds exactly those bytes and the report counts it among the page's further files
    And a path already written, or one outside the site, stops the render as for a text file
    And a file of that kind left in a folder the page owns by an earlier render is removed

  @AC-render-17
  Scenario: A page that now has nothing to show leaves nothing behind
    Given a page that wrote its own file and files in a folder it owns on an earlier render
    When the store is rendered and the page says it owns the folder and has nothing to show
    Then its own file and the folder's files are removed, and the report names them
