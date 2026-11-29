Feature: Building a store's database in one pass
  As someone publishing a lect's record
  I want the database built cleanly from the sources, by stages that each own their tables, and then only read
  So that nothing reads a half-built database, no table has two writers, and a failed build costs nothing

  Carries out knowledge/spec_build.md. Examples use abstract fixture stores (tier ids fx-*)
  and made-up stages.

  @AC-build-1
  Scenario: A build writes the database into the store's data folder
    Given a store and a stage that owns one table
    When the store is built
    Then data/lect.db exists in the store and holds the stage's rows
    And no staging file and no lock file are left

  @AC-build-2
  Scenario: A failed stage leaves the last good database as it was
    Given a store with a built database
    When a build runs in which a stage raises an error
    Then the build stops with an error naming the stage
    And the database still holds what the earlier build wrote
    And no staging file and no lock file are left

  @AC-build-3
  Scenario: A stage can't write a table it doesn't own
    Given two stages, where the second tries to insert into the first one's table
    When the store is built
    Then the build stops with an error naming the second stage

  @AC-build-4
  Scenario: A stage can't create or drop a table while it runs
    Given a stage whose function creates a table
    When the store is built
    Then the build stops with an error naming the stage

  @AC-build-5
  Scenario: Every table carries a tier that can't be empty
    Given a stage whose table has no tier column, or a tier column that may be empty
    When the store is built
    Then the build stops with an error naming the table

  @AC-build-6
  Scenario: Every row's tier is one the audience reads
    Given a stage that writes a row with a tier the audience doesn't read
    When the store is built
    Then the build stops with an error naming the table

  @AC-build-7
  Scenario: Two stages can't own the same table, or share a name
    Given two stages that both create a table of the same name, or two stages of the same name
    When the store is built
    Then the build stops with an error

  @AC-build-8
  Scenario: A later stage reads what an earlier stage wrote
    Given two stages, where the second copies rows from the first one's table into its own
    When the store is built
    Then the second stage's table holds those rows

  @AC-build-9
  Scenario: The build record says what was built and from what
    Given a store that is a git checkout with one commit
    When the store is built
    Then the build table holds the schema version, the audience, the tiers read, the store's commit and a sealed row
    And build_stage holds each stage in order with its row count
    When a file in the store is changed and the store is built again
    Then the store's commit is recorded with "+changes"

  @AC-build-10
  Scenario: A consumer's connection can't write
    Given a store with a built database
    When a consumer opens it and tries to insert a row
    Then SQLite refuses the write

  @AC-build-11
  Scenario: A consumer can't open a database that isn't there or wasn't sealed
    Given a store with no database, or a database file with no sealed row
    When a consumer opens it
    Then it stops with an error saying to run the build

  @AC-build-12
  Scenario: A second build can't start while one holds the lock
    Given a store whose data folder holds a build lock
    When the store is built
    Then the build stops with an error naming the lock file
    And the lock file is still there

  @AC-build-13
  Scenario: An audience's sources are the stores it reads, lowest first
    Given a register where tier fx-a sees fx-open, and a stage that records each source it is given
    When the database is built for audience fx-a
    Then the stage was given fx-open's store and then fx-a's
    And the database is in fx-a's store
    When fx-open's store is absent
    Then the build stops with an error naming fx-open as not on this machine

  @AC-build-14
  Scenario: A rebuild replaces the database while a consumer has it open
    Given a store with a built database that a consumer holds open
    When the store is built again with different rows
    Then the build succeeds and a new consumer connection sees the new rows

  @AC-build-15
  Scenario: The build command prints counts only
    Given a store
    When "python scripts/build.py --store STORE" is run
    Then it exits 0 and prints a "[BUILT]" line with the audience and one line per stage with its row count
    When it is run with a register that has problems, or with neither a store nor a register
    Then it exits with an error and builds nothing

  @AC-build-16
  Scenario: Only the two helpers open a database
    Given the kit's own code
    When it is searched for calls that open a SQLite database
    Then the only files that make one are the database helper, the audience database and the deck package writer
    And the deck package writer writes an export file of flashcards, never a store's database (features/cards.feature)

  @AC-build-17
  Scenario: A scratch build runs stages into a database no store holds
    Given a store with a built database
    When stages are run as a scratch build for that audience
    Then the stages' rows can be read from the scratch database while it is open, under the same rules as a build: each stage writes only its own tables and every row carries a tier the audience reads
    And the store's own database, its staging file and its lock are untouched, and nothing is left on disk when the scratch database is closed
    And a stage may choose the lexemes later stages build, from the tables written before it
    And a stage that fails stops the scratch build with an error naming the stage
