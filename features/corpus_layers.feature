Feature: A corpus document a higher tier adds to
  As a project custodian whose community holds material at several tiers
  I want a higher tier to hold the units and the words of a document that a lower tier may not, at the document's own path
  So that nothing is lost by classing it, and a line grammar needs can be shown below with a redaction or a substitute

  Carries out knowledge/spec_classification.md, "Layered documents across tiers", as far
  as it is built (lectkit/corpus_fills.py; the corpus stage in lectkit/stages/corpus.py).
  The lowest store that holds a document holds the document. A higher store's file at the
  same path is its layer.

  @AC-corpus_layers-1
  Scenario: A higher tier adds units to a lower tier's document
    Given a transcript in fx-open with two units, and a file at the same path in fx-a holding one more unit and saying it follows the first
    When the corpus is built for audience fx-a
    Then there is one document, of tier fx-open, with three units in order, the added one between the two
    And the added unit, its words and its citation have tier fx-a, and the others fx-open
    And a build for fx-open alone holds the two units and nothing of fx-a

  @AC-corpus_layers-2
  Scenario: Where an added unit goes
    Given a layer holding three units
    When the first has no place given, the second none either, and the third is said to follow a unit of the document
    Then the first opens the document, the second comes straight after it, and the third comes after the unit named
    And where the corpus map says how an anchor gives a recording and a time, a unit with no place goes by its own time among the units of its recording
    And a place that names a unit the document doesn't have, or a place for a unit the layer doesn't hold, stops the build with an error naming the document and the tier

  @AC-corpus_layers-3
  Scenario: A layer can't rewrite a unit the document has
    Given a layer whose body holds a unit with an anchor the lower document already has
    When the corpus is built
    Then the build stops with an error naming the document and the tier
    And a layer whose frontmatter holds anything but what it adds, or adds to a document that isn't read, stops it the same way

  @AC-corpus_layers-4
  Scenario: A gap shows its stand-in to a reader who can't see the fill
    Given a corpus map that says how a gap is marked, and a unit of fx-open's document written with a gap that shows a substitute word
    When the corpus is built for fx-open
    Then the unit's text holds the substitute and no mark
    And the substitute's token has the status stand-in, so it is evidence for no word, and the unit's other words are as they were
    And the same word said in another unit of the document is still evidence

  @AC-corpus_layers-5
  Scenario: A higher tier fills a gap
    Given the same document, and fx-a's file at its path giving the gap's text
    When the corpus is built for audience fx-a
    Then the unit's text holds the fill, the unit and its words have tier fx-a, and no token is a stand-in
    And the units without a gap keep tier fx-open
    And two tiers that fill one gap, or a fill that opens another unit, stop the build with an error naming the document

  @AC-corpus_layers-6
  Scenario: A store with no gap mark and no layers builds as before
    Given a store whose corpus map names no gap mark
    When its corpus is built
    Then text that would match another store's mark is read as it is written
    And a gap mark that isn't a pattern, or lacks the groups id and shown, stops the build with an error naming the corpus map

  @AC-corpus_layers-7
  Scenario: An added unit reads under the heading in force where it lands
    Given a document with two headings, and a layer whose units come before any heading it writes, under a heading it opens, and after a unit of the document that follows that heading
    When the corpus is built for the higher audience
    Then a unit the layer writes under no heading has the document's heading in force where it is put
    And a unit under a heading the layer opens keeps it, and so does a second unit of the layer with the same anchor
    And a later unit of the layer keeps the layer's heading until a heading of the document comes between, and then has the document's
    And a unit of the layer that lands before the heading the layer opens has the document's heading there
    And where the layer opens two headings that say the same words, the unit under the second keeps it too
    And the document's own units keep their headings
    And the document's units can be composed for a tool without a build

  @AC-corpus_layers-8
  Scenario: A layer can put a unit straight before a unit of the document
    Given a document with two headings, and a layer that says one of its units comes before the first unit under the second heading
    When the corpus is built for the higher audience
    Then that unit comes straight before the unit named and reads under its heading, though its time is earlier than the heading's first unit
    And the layer's next unit with no place comes straight after it, under the same heading
    And that holds where the layer wrote a heading of its own above those units: the heading stays with the units before the placed one
    And a place before a unit the document doesn't have, or both a unit to follow and a unit to precede, stops the build with an error naming the document and the tier

  @AC-corpus_layers-9
  Scenario: A layer names a heading of the document by its code and doesn't write it
    Given a document with two headings, and a layer that holds a line with the code of the second heading and a unit under it
    When the corpus is built for the higher audience
    Then the unit reads under the second heading, as the document writes it
    And a layer above that one can name a heading the lower layer opened
    And a line with a code no heading under the layer has stops the build with an error naming the document and the tier, and never the code

  @AC-corpus_layers-10
  Scenario: A layer names a table's header row by its code and doesn't write it
    Given a document of units with a table, and a layer that holds a line with the code of the table's header row, a rule row and a row of its own
    When the corpus is built for the higher audience
    Then the layer's row is read by the document's header row, cell by cell, and takes the layer's tier
    And a line with the code of a row no rule row follows stops the build with an error naming the document and the tier, and never the code

  @AC-corpus_layers-11
  Scenario: A layer that adds no unit still gives its analysis records
    Given a higher tier's copy of a document that holds no unit, no placing and only a project section whose table names a word of a unit of the document
    When the database is built for that tier
    Then the record is in the database's account of analysis records, as that tier's
    And built for the lower tier, the record is not there
