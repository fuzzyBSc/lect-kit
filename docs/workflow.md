# How the kit works

**In short:** your community's recordings and your model of the language are kept
apart and compared. Everything else, from tables to practice and checking new
sentences, comes from that comparison, and always says where it came from.

lect-kit is still being built. This page describes the design, which comes from a
project already working this way.

## The big picture

There are two sides, kept apart on purpose.

- **The record** is what speakers said, as it was recorded. It is never changed to suit
  anyone's theory.
- **The model** is a description of how the language builds its words. It's your
  community's best current understanding, and it can be wrong.

The kit lines the two up. Where the model predicts a word that the record holds, that's
a match. Where it predicts something nobody recorded, or the record holds something the
model can't explain, that's worth a closer look. The model might be wrong, the
transcription might be wrong, or nobody happened to record that word.

Because the two sides are built separately, those gaps mean something. Nobody arranged
for them to match.

## 1. The record

Each recording or written source has a page of its own with the text and the details
around it:

- **When** it was recorded or written, and **where**.
- **Who spoke**, and which language or dialect they spoke.
- **Who recorded or wrote it down.**
- Its **classification**, and the parts of it classified differently.

These details are filled in as well as the source allows. Each one says how it's known:
from the source itself, by inference, or from family or community. Where records
disagree, both are kept. Where something isn't known, it's left empty rather than
guessed.

When a recorder got something wrong, such as a translation, a spelling or where one word
ends and the next begins, the correction goes beside the original with a date and a
reason. The original stays as it was.

Old sources spell words in their recorders' own ways. A search tool, `hgrep`, finds a word
from its modern spelling however each recorder wrote it. It works from two files the project
keeps: one listing the letters of the modern spelling, and one per recorder saying how
that recorder's spellings map onto it. A match shows you where to read. It doesn't prove
the word is there.

## 2. The model

The model lists the words of the language and the ways they change, for example which
endings a verb takes and in what order they can stack. From that, the kit works out
every form the model predicts.

Each predicted form keeps a note of the rules that made it, so when a form looks wrong
you can see which rule to fix.

## 3. Comparing them

The kit checks every predicted form against the record, in the same language or
dialect. A form is either:

- **recorded**, with a link to who said it and when,
- **built** by the model but not recorded, or
- **not predicted**, because the model doesn't produce it.

Only a person can say a form is genuinely unrecorded after looking, and the kit never
calls any form wrong.

The kit also counts how well the model fits the record. By default it won't accept a
change that makes the fit worse, though a person can decide otherwise.

## 4. Tables

The first thing the kit produces is tables of word forms, like conjugation tables.
Recorded and built forms look different. Click a recorded form to see the sentence it
came from, who said it, and when. That sentence is shown in the same block everywhere on
the site (a table, the trainer, a lesson, a chapter's practice, a dictionary entry), and
a form counts as recorded only where such a sentence can be shown for it. Click a built form to see how the model made it. Every
table says which version of the record and model it came from.

## 5. New sentences for learners

Learners need sentences nobody was recorded saying. The kit allows that, carefully. Each
new sentence borrows its shape from a real recorded sentence. The kit then checks every
word and marks it:

- **recorded** in that language or dialect,
- **built** by the model, or
- **unplaced**, in which case the sentence isn't published by default.

Passing these checks means every word is accounted for. It doesn't mean a speaker would
say the sentence, or that it means exactly what its translation says. Those still need a
person.

## 6. Practice

Practice items come only from material that has passed the checks above. Every item
tells the learner where the answer came from: recorded (and by whom), built from the
model, or a new sentence. A learner can choose to practise recorded forms only.

When a learner gives a form from a neighbouring dialect, or divides the word in a
different place, they get feedback that says so instead of a plain "wrong".

How and with whom practice is used is each community's decision.

Two kinds of practice are built so far, both inside a guide's chapters. The questions in a
chapter's practice section can be answered on the page: choose a meaning, put a sentence's
words in order, or type a word. A sentence builder lets a learner swap the words of one
sentence pattern, using only words and endings the course has taught by that chapter, and
marks each word as recorded or built. What a learner has answered is kept on their own
device and nowhere else.

A chapter can also open its practice with the sentences speakers were recorded saying in
that chapter, each asked as its meaning or rebuilt from its words, and each saying which
dialect it was recorded in. Questions a learner got wrong in an earlier chapter can come
back at the end of a later chapter's practice. Which questions those are is known only to
the learner's own device.

A sentence builder can show two clauses that read as one line, let a learner change the
order of the words, and turn a statement into a question. The line of translation under a
built sentence is put together from rules the project writes for its own teaching
language. The kit holds no such rules of its own, and a project can leave the line out.

A recorded sentence asked in practice has a "how we know" fold: the sentence, its meaning
and who was recorded saying it, where and when. A project can also turn on three things
for a room of people: the chapter's practice one item at a time on a big screen, games
made from the chapter's own lines (matching pairs, a tile race, bingo with printed
cards), and a short check on the contents page that suggests a chapter to start at for
someone coming back. In all three nothing is marked right or wrong in front of others,
nothing is counted, and nothing is kept or sent anywhere. No one is tested or ranked.

Questions a learner missed can come back on a schedule the project sets, say a day later,
then three days, then a week; a wrong answer starts the schedule again. A chapter's
practice can be printed as a sheet with no answers on it, with the answers on a page of
their own for whoever leads the session. In the games for a room, a line of the language
can be clicked to hear it, as anywhere else on the site.

A sentence builder can open on a sentence a speaker was recorded saying, and says so, with
who said it, whenever the words chosen are a recorded sentence's. A recorded sentence looks
the same wherever the site shows it, in a builder as in a dictionary entry: the same text,
with a transcriber's doubt marks left as written, the same meaning and the same line saying
who said it and where. A sentence that couldn't be cited in an entry isn't offered in a
builder either. "Try another" draws a new
sentence. Changing the main word keeps the other words where they still fit. Each role can
have its own colour in the sentence and in the line under it, and the sentence can be
played, word by word, with the site's sound.

The trainer that asks for one form of a word at a time can give a hint before an answer.
After a wrong answer it marks the letters that were wrong and says whether the stem was
right and which ending was wanted. The form it reveals can be clicked to hear it. If the
ending given belongs to another class of word, it says which. The trainer can also drill a
closed table such as the pronouns, asking for each form by its own meaning, and it can
give one form of a word and ask for another, then explain what the given form's ending
shows about the word's class. It can also print a class card: the usual ending of each
class of word in the forms being practised.

A page of minimal pairs can open with a listening drill: the learner hears one of two
words that differ in a single sound and picks which it was. The sound is made by the
site from the spelling, and the page says so. It is never a recording of a person.
Nothing is counted or kept.

The pages that show every form of a word also show what the model says about the word
itself: its subclass, the words it pairs with, whether it is listed as an exception, and
for a pronoun the table of its other forms. A note the model keeps for its own working,
such as one that points at a working file, is not shown. A reader can switch the hyphens that mark a
word's parts on and off, and a recorded form shows the sentence it was found in with the
word marked.

## 7. Checking a sentence

Anyone can give the kit a word or sentence and see, word by word:

- which forms in the model build it,
- how often it appears in the record, and where,
- or that the kit can't account for it.

There's no score and no verdict. A word the kit can't place might still be good
language, because the record and the model are both incomplete. The report shows what
supports each word, and people make the judgement.

## 8. Hearing, listening and braille

Every word of the language on a page is marked as one, with its syllables. A reader can
click a word to hear it and then click any of its syllables. The sound is made in the
browser from the model's description of the sounds, and the page says so: it is never a
recording of a speaker. The made sound can follow how a consonant's place of articulation
bends the vowels beside it, dip in pitch through a voiced consonant, and be played slowly,
all from numbers the language project keeps; nobody has yet listened to these parts. A page can also be read aloud from top to bottom, and saved as a
braille file. On a page made of many entries, such as a dictionary, each entry has its
own read-aloud and braille buttons. The braille rules, the wording and the sound values
belong to the language project, not the kit. Before a site is published, a check confirms that every marked
word has the syllables the model gives it and comes back from braille spelled exactly as
it went in.

## 9. Recordings, flashcards, slides and what changed

Four more things can go on a site, and each appears only when the language project keeps
what it needs. A recording of a person is published only where a list in the project says
that person's voice may be heard, and for which readers. Recordings and computer-made
sounds are kept in separate folders, and a check fails if any sound file is on the site
without a line in that list allowing it. Flashcards are kept as plain text in the project,
each with the group of readers it is for. The kit turns them into pages to study from and
a file that flashcard programs can load. A guide written as slides becomes a deck to step
through in class, and every quoted line on a slide is checked against the record like any
other. Each dictionary entry can show when it was first published and when it last
changed, worked out from the project's own history of changes, and one page lists what
changed lately. Only dates and the kind of change are shown, never the earlier text.

## 10. Finding your way round a site

A project can give its home page a search box over its dictionary, and over the chapters
of its guide and its tables as well, with the results grouped, put a chooser at the
top of every page for a guide that comes in several editions (one for each dialect, say),
and add a walkthrough page that says what each part of the site is for and what to try
first. The choice of edition is remembered on the reader's own device and nowhere else.
The site's icons, for a phone's home screen, are drawn from a few letters and two colours
the project gives, or the project can supply its own pictures. All the words on these
pages are the project's.

## How it is built

The kit reads the record and the model into a working database, compares them there, and
then makes pages and practice from the result. The database is a scratch copy. It is
rebuilt from the files whenever they change, and it is never the only place anything is
kept.

Building and using are kept apart. One command builds the database from start to finish.
If any step fails, the last good database stays as it was. Everything that runs
afterwards can read the database and can't change it. So a page always shows one
finished build, never half of one.

Where a community keeps some material for fewer readers, the same site can be made for
those readers. It is built from the open material and theirs together, and it is written
only into their own store. Every page of such a site starts with a line saying whose it
is, so it can't be taken for the open site. The open site comes out the same whether or
not the restricted stores are on the machine, and a check proves it each time. A second
check reads the finished open pages for anything that belongs to the restricted stores
and names the page and the line, never the words.

A project tells the kit what to build in its own settings files. The names in them are
whole words, never abbreviations, because every abbreviation is one more spelling to
check before material is shared. Some names were shortened in earlier versions of the kit
(for example `nav` for `navigation` and `max` for `maximum`). A settings file that still
uses an old name doesn't quietly do the wrong thing: the build or the render stops and
says which file, which name, and what it is called now.
