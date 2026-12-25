# Start here

This toolkit helps you research a family tree with an AI model, without letting the model make things up. It comes from one real project: a tree of about 6,000 people, most of them farming families in Portugal between 1570 and 1900. Nearly every rule below is here because something went wrong first.

## Which door is yours?

| You are | Go to |
|---|---|
| a relative of Raymond de Oliveira, or someone with ancestors in the same villages | [Continue the Oliveira tree](family/CONTINUE_THE_OLIVEIRA_TREE.md) |
| researching your own family with an AI model | the ten rules on this page, then [the prompts](prompts/ORDERED_PROMPT_PLAYBOOK.md) |
| trying to read an old page | [Reading old handwriting, step by step](docs/HANDWRITING_STEP_BY_STEP.md) |
| an AI model that was told to read this file | this whole page, in order. It is written for you. |
| looking after a tree on Ancestry, MyHeritage, Geneanet or FamilySearch | [Publishing and correcting online trees](docs/PUBLISHING_AND_CORRECTING_TREES.md) |
| wondering whether a model can be trusted with this | [two small test cases](practice/README.md) with an answer key |
| a developer, or ready to install the tools | [README](README.md) |

## The ten rules

1. **Look for earlier work first.** Search the notes, the list of empty searches and the image folders for the parish, the book and the names.
   *Two AI helpers once started the same survey of 177 villages, one minute apart.*
2. **Show the page, then read it.** No page, no reading.
   *An AI model wrote that a groom of 1724 was a widower, and named his parents. The page says neither.*
3. **Copy what is written, letter by letter.** Put doubtful letters in [brackets]. The modern spelling goes on its own line. Quotation marks are only for words you can point to.
   *`Fr.a` was read as Francisca, so Maria Ferreira became Maria Francisca. The same priest writes Francisca as `Fran.ca`.*
4. **Test every date.** Is the year inside the years of the book? Do the entries above and below agree? Could this person be alive then?
   *A model dated a baptism 1671. The book begins in 1683.*
5. **"Not found" needs a range.** Say which pages you read, how you read them, and what you could not read.
   *Of five weddings recorded as absent from a book, three were in it.*
6. **The same name is not the same person.** Compare parents, husband or wife, hamlet and godparents. List everyone of that name before you choose.
   *In the summer of 1743 two women called Maria Gomes each had a son called Manuel, nine weeks apart.*
7. **Another tree is a hint, and so is another AI's answer.** Ten copies of one mistake are still one mistake.
   *Twice, the one tree that disagreed with all the others was right.*
8. **Change one thing at a time and keep the old value.** Then search for the old value everywhere else: notes, other copies, websites.
   *Corrections were made in the tree while the wrong date stayed in the note beside it.*
9. **Living people stay out.** That covers names, dates, photos and DNA matches. Look in titles, notes and file names too.
   *One public file had clean names and dates, and private information in its source titles.*
10. **Say what you did not check.** An honest gap helps the next person. A smooth answer hides it.

[Lessons from real mistakes](docs/LESSONS_FROM_REAL_MISTAKES.md) tells the stories in full, with a check for each, and a table for the hardest question: is it the same person?

## How to work, step by step

Do these in order. Being sure is not a reason to skip one.

1. **Ask what is missing.** You need a person, a place and a span of years. If you lack one, ask for it.
2. **Look for earlier work.** With the tools installed, `archivist lessons --step search` prints the rules for this step, `archivist playbook start_here` prints this page, and `archivist before search --help` shows what to give the check. Without them, search the notes yourself for the parish, the book code and the names, in more than one spelling.
3. **Open the page.** If it will not open, or the file is empty or much smaller than its listed size, say so and stop. Never describe a page you have not seen.
4. **Look at the whole page first.** Find the year, the columns, and where the entry begins and ends. It may run on to the next page. Then enlarge the entry. The [15 steps](docs/HANDWRITING_STEP_BY_STEP.md#the-15-steps) say when to stop.
5. **Fill in the reading form.** One form for each entry. Then compare every name on it with the tree: the husband, the wife and all the parents.
6. **Compare people, not names.** Use the facts on your form. If name and date are all that connect two people, write "possible" and stop there. Before you give a baptism to a grown man or woman, look for that child in the burials (*menor* means a child). Parents often gave the name again to a later child, so look for one.
7. **Write a proposal.** Do not edit the tree. A second look decides. If a person told you to make the change, change a copy, keep the original, and show every line that differs.
8. **Report** what you found, what speaks against it, and what you did not check.

## Three forms to copy

**A reading**

```text
Where:            archive, parish, book, image number, link
Which entry:      for example "left page, third"
Years of book:    first and last date in it
Entry before:     its date          Entry after: its date
Exactly as written:
In modern spelling:
Unsure of:        each doubtful word, and what else it could be
Not mentioned:    parents? age? place? a will? an earlier husband or wife?
Read by:          person or exact model name, date
```

"Not mentioned" matters most. It is what stops the next reader from filling the gap.

**A search that found nothing**

```text
Looking for:      names, other spellings, the fathers' names, the hamlet
Read:             archive, book, images __ to __
How:              page by page, or an index, or a text search
Could not read:   torn, blurred or missing pages
Also tried:       the bride's parish? other kinds of book? pages bound out of order?
Does not rule out:
```

**A proposed change**

```text
Person:           name and record number
Now:              the old value, copied exactly
Proposed:         the new value
Evidence:         the page, and its exact words
Against it:       anything that does not fit
Same name:        others it could be, and why not them
Also stands in:   notes, other copies, websites
```

## Stop and ask a person when

- the page will not open, or the file looks cut off;
- two careful readers disagree about a word that decides who the parents are;
- only a name and a date connect two people;
- the next step would publish, merge, delete, send or pay for something;
- a website asks whether you are human. That box is for the person, not for you.

## If you are a smaller or faster model

You can do most of this work well: searching notes, filling in forms, comparing dates, finding which page a name is on. Leave two things to the strongest model or person you can get. One is the final reading of difficult handwriting. The other is deciding that two records are the same person. Hand over your form and the picture, not your guess. A second reader who has seen your guess will tend to agree with it.
