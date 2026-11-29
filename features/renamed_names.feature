Feature: The names the kit reads and writes are whole words
  As the project custodian, screening what a store holds and granting what may move
  I want every settings name the kit reads, and every class name it writes into a page,
  spelled as a whole word rather than an abbreviation
  So that a word has one spelling to screen and to declare, and a store still writing an
  old name is told so instead of being read as if the setting were missing

  Carries out the project custodian's approval of 2026-11-13: abbreviations are renamed out
  of material, because each one is another variant to screen and less certainty about what
  has been granted. The renamed settings are listed in lectkit/renamed.py; the fields of
  each file are set out in the module that reads it (knowledge/spec_build.md). Examples use
  made-up settings and the abstract fixtures.

  @AC-renamed_names-1
  Scenario: A settings file that still writes a renamed setting under its old name stops the kit
    Given a store's settings file that writes a setting under the name the kit read before the rename, such as nav for navigation, max for maximum or op for operation
    When the kit reads that file, for the shell, the site, word marking, sound, guide pages, page wording, the guide check, the corpus map, the derived stage or a generation file
    Then it stops with an error naming the file, the old name at its place in the file and its new name

  @AC-renamed_names-2
  Scenario: An old name is the old setting only where the setting lived
    Given a settings file whose own words spell an old name somewhere else: a sound symbol named f, a field f of the model that a measured table names, a slot named sub that a drill asks for
    When the kit reads it
    Then nothing is taken for an old setting and the file is read as written

  @AC-renamed_names-3
  Scenario: A layered settings file names the store whose copy still writes the old name
    Given two stores' copies of a stage's settings file, where only the higher store's copy writes an old name
    When the settings are read for an audience that reads both
    Then the error names the file and the higher store's tier

  @AC-renamed_names-4
  Scenario: The classes and data attributes the kit writes into a page carry its full name
    Given a rendered site whose store asks for the header, the search box, sound, read-aloud, braille and the offline page
    When the shell is applied
    Then every class, identifier, marker comment and data attribute the kit writes for them begins lectkit-, the read-aloud controls spell read-aloud out, and no class begins lk-
