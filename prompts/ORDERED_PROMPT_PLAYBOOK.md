# Prompts to copy, in order

These prompts come from real research with several AI models. Use them in this order. Each is short on purpose: one question, one place, and a clear moment to stop.

If you are helping with the Oliveira tree, start with [the guide for relatives](../family/CONTINUE_THE_OLIVEIRA_TREE.md) instead.

---

## What works and what doesn't

**Works**

1. **One missing couple, one parish, one span of years.** "Find the parents of X in the baptisms of Y, 1700 to 1716" gets further than "extend my tree".
2. **Ask for the page before the answer.** "Show me the page, then tell me what it says."
3. **Ask for the opposite.** "What on this page speaks against it? Who else of that name lived there?"
4. **Bring your own eyes in.** "Show me the three words where a person could settle it, most important first." A family member often knows a nickname or a hamlet on sight.
5. **Look sideways.** Ask which other records could name the same people: a brother's baptism, a will, a student's file, a passport.
6. **Ask for the gap.** "What did you not check?"

**Doesn't work**

1. **"Look harder."** The same blurred word gives you a new guess every time.
2. **"Find a noble ancestor."** You will get one, and it will be wrong.
3. **"Continue" in five chats at once.** They repeat each other's work and overwrite each other's files.
4. **"Fill in what is missing."** That is exactly what the model will do.
5. **Giving your own reading away.** "Does this say Silva?" gets a yes.
6. **A whole evening on hints.** They mostly repeat other people's trees.

---

## The prompts

### 1. First day: set up

Run `archivist init --vault vault` first, or make a folder for your notes by hand.

```text
Read START_HERE.md and docs/EVIDENCE_PROTOCOL.md before anything else.
Rules for this project:
- Use free archives only. Ask me before anything that costs money.
- Never change the tree. Write proposals.
- Write down every search that finds nothing, with the pages you read.
- Never publish, send, merge or delete anything without my yes.
Now tell me in five lines what is in this folder, and wait for my question.
```

### 2. Choose where to dig

```text
Look at the tree and at the list of empty searches.
Name the five closest ancestors whose parents are missing.
For each give: the place, the years, which free book could name the parents,
what was already read, and what the next page to open would be.
Don't open a website yet.
```

### 3. Search one book

```text
Question: who are the parents of [name], born about [year] in [parish]?
Before you start, run `archivist lessons --step search`, or read rules 1 and 5 in START_HERE.md.
Create a findings file now (in the folder stage_a, if we have a vault), with four headings: Question, Looked at, Found, Not done.
Open the book [archive, code]. Read images [x] to [y] one after another, at reading size.
Add each entry that could matter to the file when you see it.
Add one line for every entry to the list of the book (`archivist acts new CODE` makes the list).
End the file with the table that `archivist not-entered --table` prints: one line for each date, parent, husband or wife that belongs into the tree.
Stop after image [y] and tell me what you could not read.
```

### 4. Read one difficult entry

```text
Read docs/HANDWRITING_STEP_BY_STEP.md and follow the 15 steps for this picture.
Show me the date of the entry above and of the entry below.
Copy the text line by line. Put doubtful letters in [brackets] and give the second possibility.
Write "not in the entry" for everything it does not say.
Don't look at our tree until you have finished, and then only write down what differs.
```

For a second opinion, open a new chat with a model of another company. Send the picture and only this:

```text
This is one entry from a parish book in [country], [first and last year of the book].
Write down everything you see, line by line, with doubtful letters in [brackets].
```

### 5. Is it the same person?

```text
Use the table "Is it the same person?" in docs/LESSONS_FROM_REAL_MISTAKES.md.
Entry A: [text]. Person B in our tree: [facts].
First list everything that speaks against it.
Then list what agrees besides the name and the date.
Then name everyone else of that name in the parish, 30 years either way.
Answer with one of: same person, probable, possible, not the same. Say which record would decide.
```

### 6. Ask the family and the archives

```text
Don't search the web in this turn. Read the open questions in our notes.
Which three could be settled by a telephone call to an older relative,
by one letter to an archive, or by a person looking at one word?
Draft each message in five short sentences, in the reader's language.
Leave out living people. Don't send anything.
```

### 7. Put proven things into the tree

```text
Take the proposals I approved: [list].
Work on a copy of the tree. Change one thing at a time and keep the old value in a note.
Run `archivist before write` with the copy as `--candidate`, and show me every new warning.
Make an undo file with `archivist gedcom create-patch`.
Then search all notes for the old values and list where they still stand.
Last, run `archivist not-entered` with our reports and the new tree, and show me which facts still wait.
```

### 8. Before you publish

```text
Read docs/PUBLISHING_AND_CORRECTING_TREES.md.
Run `archivist before publish --help`, then run the check on the exact file I want to upload.
Show me: who is new since the last upload, who may be living, and the list of source titles.
Don't upload anything. I will decide.
```

---

## Later: things that run by themselves

[`automations/`](../automations/README.md) has templates for a nightly check, a look at the inbox and a weekly check. Add one at a time, and read its first three reports yourself. A job that nobody reads only makes more files.
