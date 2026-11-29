Feature: Recorded and synthesised clips on a site
  As a community deciding whose voice is heard in public
  I want a clip to reach a rendered site only where a manifest row says it may, and a recording never to sit beside a synthesised clip
  So that no voice is published without its owner's word, and nobody mistakes a made sound for a person

  Carries out knowledge/spec_build.md, "Recorded media (a consumer)". The store's
  media/manifest.yaml (format media-manifest) lists voices and clips; the files are under
  media/ in the store. lectkit/media.py copies the clips this audience may hear into
  media/recorded/ and media/synthesised/ of the site and checks the site against the
  manifest. Examples use made-up voices (v1), clips (c1), texts and tiers (fx-open).

  @AC-media-1
  Scenario: A store with no manifest publishes no clip
    Given a store with no media/manifest.yaml
    When the recordings page is rendered
    Then it is not written, and the site has no media folder

  @AC-media-2
  Scenario: A recorded clip is published where its voice may be and the audience reads its tier
    Given a voice v1 marked as publishable, and a recorded clip c1 of v1 in the audience's tier
    When the recordings page is rendered
    Then the clip's file is copied to media/recorded/ under the clip's id
    And the page lists it under the voice's name with its text, its gloss and a player

  @AC-media-3
  Scenario: A clip the manifest doesn't allow stays in the store
    Given a recorded clip whose voice is not marked as publishable, one marked as withheld, one of a tier the audience doesn't read, and one whose file isn't held
    When the recordings page is rendered
    Then none of them is copied or listed
    And the page counts each by the reason it was held back

  @AC-media-4
  Scenario: Synthesised clips have their own folder and their own statement
    Given a synthesised clip that names what made it
    When the recordings page is rendered
    Then its file is copied to media/synthesised/, never to media/recorded/
    And the page lists it in a section of its own, under the wording's statement that the sound is synthesised
    And without that statement the render stops, naming the wording key

  @AC-media-5
  Scenario: A manifest the kit can't trust stops the render
    Given a manifest where a recorded clip names no voice or an unknown one, a synthesised clip names a voice or no maker, a clip has no tier, no text, a kind the kit doesn't know, an id used twice or a file outside media/, or recorded and synthesised files share a folder
    When the manifest is read
    Then it stops with an error naming the manifest and the clip's id, and never its text

  @AC-media-6
  Scenario: A clip that is no longer allowed is taken off the site
    Given a site rendered with a published clip
    And the manifest now marks the clip's voice as not publishable
    When the clips are published again
    Then the clip's file is removed from the site, and the render reports it

  @AC-media-7
  Scenario: The published clips are listed for scripts
    Given published clips
    When the recordings page is rendered
    Then media/clips.json gives each published clip's id, file, kind, text and voice name
    And it names no clip that was held back

  @AC-media-8
  Scenario: The check finds audio no manifest row allows
    Given a rendered site with an audio file anywhere that is not a published clip's
    When the site's media is checked
    Then that file is an error
    And a site whose audio files are all published clips has no finding

  @AC-media-9
  Scenario: The check finds a clip under another name or in the wrong folder
    Given a site file whose content is a held-back clip's, a file in media/recorded/ whose content is a synthesised clip's, and a published file whose content is not its clip's
    When the site's media is checked
    Then each is an error that names the file and never the clip's text

  @AC-media-10
  Scenario: The check needs a rendered site and a database
    Given a store with nothing rendered, or with no database
    When the site's media is checked
    Then it stops with an error saying so

  @AC-media-11
  Scenario: Withdrawn clips leave nothing on the site
    Given a site rendered with published clips
    When every clip is held back, or the manifest is removed
    Then the clips' files, the list for scripts and the recordings page are removed from the site

  @AC-media-12
  Scenario: A clip is named by its id or by its file's name
    Given a published clip c1 whose file is rec/take-one.mp3
    When a page asks for the clip c1, and for the clip take-one.mp3
    Then both get the clip's site path
    And a name that is neither a clip's id nor a clip's file name, the file's path and the name without its ending get nothing
    And a held-back clip gets nothing under either name

  @AC-media-13
  Scenario: Two clips can't answer to one name
    Given a manifest where two clips in different folders have files of the same name
    When the manifest is read
    Then it stops with an error naming the manifest, the shared name and both clips' ids, and never their text

  @AC-media-14
  Scenario: A picture is published where the manifest allows it and its file says what it shows
    Given pictures in the manifest: one in the audience's tier whose file carries a description, one of a tier the audience doesn't read, one withheld, one whose file carries no description, and one whose file isn't held
    When a page asks for each by its id and by its file's name
    Then only the first is found, under either name, and it is copied to media/pictures/ under its id when the cards page renders
    And the others are counted by the reason each was held back
    And a picture's name finds no clip, and a clip's name finds no picture

  @AC-media-15
  Scenario: A picture row the kit can't trust stops the render
    Given a picture row with no usable id, an id used twice, a file that is not a picture under media/, no tier, a file in a folder of clips, or a file name another picture has
    When the manifest is read
    Then it stops with an error naming the manifest and the picture's id, and never anything else the row holds

  @AC-media-16
  Scenario: The check holds the pictures folder to the manifest
    Given a rendered site whose pictures folder holds a file no picture row allows, and a published picture's file with other content
    When the site's media is checked
    Then each is an error naming the file
    And when a picture is withdrawn and the cards page renders again, its file and the stray file are removed from the site
