Feature: Revision stamps and the activity page
  As a reader of a published guide
  I want each entry to say when it was first published and when it last changed, and one page that lists what changed lately
  So that I can tell a settled entry from one still moving, and know what to read again

  Carries out knowledge/spec_build.md, "Revision history (a consumer)". The history is read
  from the store's own change history with read-only git commands; nothing is written to
  the store. What counts as a revision, the labels and every word shown are the store's
  (render/revisions.yaml, format revision-rules; render/revision_seed.yaml, format
  revision-seed), and the activity page's wording is its own. Only dates, counts, labels and section names are
  published: no commit, no message, no earlier text. Examples use made-up guides, block
  kinds (fx-key), labels and dates.

  @AC-revisions-1
  Scenario: A store with no rules, or that isn't a checkout, gets no stamps
    Given a store with no render/revisions.yaml, and a store with one that is not a git checkout
    When the guides are rendered
    Then no entry carries a stamp and no revisions file is written
    And the second store's render counts that it has no history to read

  @AC-revisions-2
  Scenario: Each change of a guide's content is one revision
    Given a guide committed on one day and changed in commits on two later days
    When its history is read
    Then it has three revisions, numbered from 1, each with its commit's date
    And its first date is the first commit's and its last date the third's

  @AC-revisions-3
  Scenario: A change to what the rules ignore is no revision
    Given rules that ignore lines matching a pattern and a named field with everything nested under it
    And a commit that changes only such a line, such a field, blank lines and trailing spaces
    When the history is read
    Then that commit adds no revision

  @AC-revisions-4
  Scenario: A revision is labelled by the shape of the change
    Given rules with a first label, and labels for more or fewer blocks of a kind, changed block text, changed block fields, changed frontmatter fields, changed prose, changed links and changed sections
    When a guide's versions differ in each of those ways
    Then each revision carries the labels whose rule fits, in the rules' order
    And a rule is left out where a label it names under unless already applies
    And a change no rule fits carries the rules' other label

  @AC-revisions-5
  Scenario: Each section knows when it last changed
    Given rules whose section heading pattern names the sections of a guide
    And a guide whose second section changed in a later commit than its first
    When the history is read
    Then each revision lists the sections that changed in it
    And each section the guide has now carries the date of the last revision that changed it

  @AC-revisions-6
  Scenario: History follows a renamed guide and forgets a deleted one
    Given a guide that was renamed in one commit, and a guide that was deleted
    When the history is read
    Then the renamed guide's history includes the revisions made under its old name
    And the deleted guide has no record
    And a guide that is in the working tree but in no commit has no record and is counted

  @AC-revisions-7
  Scenario: The published record can start late or leave dates out
    Given rules with a since date, and a redaction of one date of one guide
    When the public record is made
    Then revisions before the since date and the redacted revision are not listed
    And the guide's count and first date still include them
    And a guide left with none listed lists its latest

  @AC-revisions-8
  Scenario: Earlier history is carried forward from a seed file
    Given render/revision_seed.yaml with two revisions of a guide, dated before the store's history
    And the store's history adds the guide in one commit and changes it in another
    When the history is read
    Then the guide has three revisions: the seed's two, then the change
    And the commit that added the guide is not a revision, because it is the state the seed ends at
    And a seed for a guide the store doesn't hold is ignored and counted

  @AC-revisions-9
  Scenario: Rules or a seed the kit can't read stop the render
    Given a rules file or a seed file that is not valid, names a key the kit doesn't know, or holds a bad pattern, date or rule
    When the history is read
    Then it stops with an error naming the file and what is wrong

  @AC-revisions-10
  Scenario: A dictionary entry carries its stamp
    Given rules naming a dictionary family, with wording for the stamp and month names
    When the guides are rendered
    Then each entry with a record ends with a line giving its revision count, its first date and, where it differs, its last date, in the wording's patterns
    And the line carries the dates and count as data attributes
    And an entry with no record has no line

  @AC-revisions-11
  Scenario: Section headings carry the date the section last changed
    Given rules whose wording has the words for a section's date
    When the guides are rendered
    Then each bold heading line of an entry that names a section with a date is followed by that date in the wording's pattern
    And a section unchanged since the entry was first published uses the wording for that
    And without those words no heading is marked

  @AC-revisions-12
  Scenario: The public record is written as one file
    Given rules whose family names a file
    When the guides are rendered
    Then the file holds the labels with the store's descriptions and, by entry anchor, each entry's first date, last date, count, section dates and listed revisions
    And it holds no commit identifier

  @AC-revisions-13
  Scenario: The activity page groups entries by when they last changed
    Given wording with bands of days and labels, and a store with history
    When the activity page is rendered
    Then each entry with a record is listed once, under the first band its age fits, newest first
    And its row links the entry on its family's page, and shows its last date, its count, and the labels and sections of the revisions made on that date, in the wording's names for the labels
    And the page reports the number of entries listed

  @AC-revisions-14
  Scenario: With nothing to show the activity page is not written
    Given a store with no rules, or with no history
    When the activity page is rendered
    Then it is not written, and that is reported

  @AC-revisions-15
  Scenario: For an audience that reads several stores, a guide's history is its own store's
    Given two stores, each a checkout with its own history, and an audience that reads both
    And a guide in each store, changed on different days
    When the history is read from the audience's view
    Then each guide's revisions are those of the store that holds it
    And a guide of a store that is no checkout has no record and is counted
    And a new commit in either store is read on the next render

  @AC-revisions-16
  Scenario: The lowest tier's history is the same from its store and from its view
    Given a store with history, and the view of the audience that reads only that store
    When the history is read from each
    Then the records are the same

  @AC-revisions-17
  Scenario: A guide a higher tier adds to keeps its own history
    Given a guide in the open store with one revision, and a higher store whose copy of it, a layer, was committed on two later days
    When the history is read from the higher audience's view
    Then the guide's revisions are the open store's, the same as the open tier reads
