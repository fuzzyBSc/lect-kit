Feature: A stage's settings are layered across the stores an audience reads
  As a tier that builds on the tiers below it
  I want a stage's settings composed from every store I read
  So that my store adds a setting without restating what a lower tier already says

  Carries out knowledge/spec_classification.md, "Layered files", for the settings files
  of knowledge/spec_build.md's stages. Examples use made-up settings and tiers fx-*.

  @AC-stage_settings-1
  Scenario: A higher tier adds a setting to the lower tier's
    Given tier fx-open's settings file gives one setting, and tier fx-a's copy gives another
    When the settings are read for an audience that reads both
    Then both settings are there

  @AC-stage_settings-2
  Scenario: A higher tier adds to a list the lower tier holds
    Given both tiers' copies hold the same list, with one value each
    When the settings are read
    Then the list holds both values, the lower tier's first

  @AC-stage_settings-3
  Scenario: No store holds the file
    Given neither tier has the settings file
    When the settings are read
    Then they are empty

  @AC-stage_settings-4
  Scenario: A file that can't be read or isn't a mapping is an error naming it
    Given a settings file that isn't valid YAML, or one that holds a list
    When the settings are read
    Then it stops with an error naming the file

  @AC-stage_settings-5
  Scenario: The join and derived stages read their settings this way
    Given an audience that reads two stores, where only the lower store has join and derived settings
    When the audience's database is built
    Then both stages ran under the lower store's settings
