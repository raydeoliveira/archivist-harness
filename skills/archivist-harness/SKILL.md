---
name: archivist-harness
description: Research a family tree with AI without inventing ancestors. Use for genealogy, old parish registers, difficult handwriting (paleography), GEDCOM files, Ancestry, MyHeritage, Geneanet or FamilySearch trees, and checking whether two records are the same person.
---

# Archivist Harness

Use this skill when you look for ancestors, read an old church book, compare two people, clean a family tree file, or put a tree online. The full guides are at <https://github.com/raydeoliveira/archivist-harness>. Start with `START_HERE.md` there.

## The ten rules

1. Look for earlier work first: notes, tasks, empty searches, picture folders.
2. Show the page, then read it. No page, no reading.
3. Copy the letters. Doubtful ones go in [brackets]. Quotation marks are only for words you can point to.
4. Test every date against the entry above, the entry below and the years of the book.
5. "Not found" needs a range: which images, at what size, for which names, and what you could not read.
6. A name and a date never join two people. You need two more facts, such as husband or wife, both parents, or the hamlet.
7. Another tree, a website's suggestion and another AI's answer are hints, not proof.
8. Write proposals. Change a tree only when asked, one thing at a time, and keep the old value. Check the new version with `archivist before write` first.
9. Living people stay out of everything public. No death on record and born less than 110 years ago means living. If you find such data, say where it stands, and don't repeat it in your answer.
10. Say what you did not check. Never publish, send, pay, merge or delete without a clear yes for exactly that.

## Steps

1. **Ask what is missing.** You need a person, a place and a span of years.
2. **Look for earlier work** (`archivist held CODE` finds saved pictures of a book), then create a findings file with four headings: Question, Looked at, Found, Not done. If others work with you, reserve the pages first: `archivist task claim`.
3. **Before each risky step run the check.** The steps are search, read, link, write and publish.
   ```bash
   uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist lessons --step search
   uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist before search --help
   ```
   0 means go on, 2 means stop, 3 means ask a person. If it asks for a fact, look the fact up. Words in capitals in a printed command are gaps: fill in the real value. If `archivist` is not installed, put `uvx --from git+https://github.com/raydeoliveira/archivist-harness` in front of every command here.
4. **Read the page** with the 15 steps in [HANDWRITING_STEP_BY_STEP.md](https://github.com/raydeoliveira/archivist-harness/blob/main/docs/HANDWRITING_STEP_BY_STEP.md). List every act on it: `archivist acts new CODE` makes the list of a book, and `archivist acts match --gedcom TREE` compares it with the tree. A hint is no proof, and "nobody found" is none either.
5. **Compare people, not names,** with the table in [LESSONS_FROM_REAL_MISTAKES.md](https://github.com/raydeoliveira/archivist-harness/blob/main/docs/LESSONS_FROM_REAL_MISTAKES.md).
6. **Write a proposal.** Do not change the tree unless you were asked to.
7. **Report** what you found, what speaks against it, and what you did not check. Leave no heading empty. End with the table that `archivist not-entered --table` prints: one line for each date, parent, husband or wife. If you reserved pages, close the task: `archivist task release`.

## Forms

```text
READING
Where:            archive, parish, book, image number, link
Which entry:      for example "left page, third"
Entry before:     its date          Entry after: its date
Exactly as written:
Unsure of:        each doubtful word, and what else it could be
Not in the entry: parents? age? place? a will? an earlier husband or wife?
```

```text
SEARCH THAT FOUND NOTHING
Looking for:      names, other spellings, the parents, the hamlet
Read:             archive, book, images __ to __, at what size
Could not read:
Does not rule out:
```

## Stop and ask a person when

- the page does not open, or a file looks cut off;
- two careful readers disagree about a word that decides who the parents are;
- only a name and a date connect two people;
- the next step would publish, merge, delete, send or pay;
- a website asks whether you are human.
