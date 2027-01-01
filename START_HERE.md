# Start here

This toolkit helps you research a family tree with an AI model, without letting the model make things up. It comes from one real project: a tree of nearly 8,000 people, most of them farming families in Portugal between 1570 and 1900. Nearly every rule below is here because something went wrong first.

## Which door is yours?

| You are | Go to |
|---|---|
| a relative of Raymond de Oliveira, or someone with ancestors in the same villages | [Continue the Oliveira tree](family/CONTINUE_THE_OLIVEIRA_TREE.md) · [em português](family/CONTINUAR_A_ARVORE_OLIVEIRA.md) · [中文](family/CONTINUE_THE_TREE_ZH.md) |
| researching your own family with an AI model | the ten rules on this page, then [the prompts](prompts/ORDERED_PROMPT_PLAYBOOK.md) |
| trying to read an old page | [Reading old handwriting, step by step](docs/HANDWRITING_STEP_BY_STEP.md) |
| an AI model that was told to read this file | this whole page, in order. It is written for you. If you can run programs, read [AGENTS.md](AGENTS.md) next. |
| looking for mistakes in a tree that you already have | [Checking a tree for mistakes](docs/CHECKING_A_TREE.md) |
| looking after a tree on Ancestry, MyHeritage, Geneanet or FamilySearch | [Publishing and correcting online trees](docs/PUBLISHING_AND_CORRECTING_TREES.md) |
| wondering whether a model can be trusted with this | [four small test cases](practice/README.md) with an answer key |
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
6. **The same name is not the same person.** Compare both parents, husband or wife, and hamlet. List everyone of that name before you choose.
   *In the summer of 1743 two women called Maria Gomes each had a son called Manuel, nine weeks apart.*
7. **Another tree is a hint, and so is another AI's answer.** Ten copies of one mistake are still one mistake.
   *Twice, the one tree that disagreed with all the others was right.*
8. **Change one thing at a time and keep the old value.** Then search for the old value everywhere else: notes, other copies, websites.
   *Corrections were made in the tree while the wrong date stayed in the note beside it.*
9. **Living people stay out.** That covers names, dates, photos and DNA matches. Look in titles, notes and file names too. No death on record and born less than 110 years ago means living. If you find such data, say where it stands, and don't repeat it.
   *One public file had clean names and dates, and private information in its source titles.*
10. **Say what you did not check.** An honest gap helps the next person. A smooth answer hides it.

[Lessons from real mistakes](docs/LESSONS_FROM_REAL_MISTAKES.md) tells the stories in full, with a check for each, and a table for the hardest question: is it the same person?

## How to work, step by step

**Did somebody only say "help me with my family tree"?** Ask first: whose parents are missing? What is known about that person (names, places, years), and where does it come from? Don't ask about living people.

**Can you run programs?** Once, `archivist init --vault vault` makes the vault, the private folder for notes, pictures and the tree. From then on `archivist before search` checks a step before you take it. So do `before read`, `before link`, `before write` and `before publish`. Each asks for the facts it needs and answers 0 go on, 2 do not take this step, 3 ask a person. No `archivist` command? Use `python3 archivist_harness/cli.py` in a copy of this repository (on Windows `python` instead of `python3`). If you can't run programs, keep to the rules and use the forms.

Do these in order. Being sure is not a reason to skip one.

1. **Ask for one act.** An act is one entry in a book: a baptism, a wedding or a burial. One person, one kind of act, one book, a few years, and a detail that a namesake does not have. The first form below holds the question. If you don't know the book, look in [Where to look](docs/REGIONAL_ARCHIVE_PLAYBOOKS.md). If something else is missing, ask for it.
   *Of 60 questions like that, 34 brought a new fact. Of 22 searches for a surname, 3 did.*
2. **Look for earlier work** with `archivist before search`. `archivist held CODE` finds the pictures of a book that are saved already. Without the programs, search the notes yourself for the parish, the book code and the names, in more than one spelling.
3. **Reserve the pages, then open them.** If other people or AI models work on the same tree, tell them first which pages you will read. `archivist before search` prints the line that reserves them. Then open the page. If it will not open, or the file is empty or much smaller than its listed size, say so and stop. Never describe a page you have not seen. If somebody gave you a typed page without the picture, work with it, and say in the report that you couldn't check the spelling.
4. **Look at the whole page first, and list every act on it.** `archivist before read` says what is known about the page. Write one line for each act, not only for the one you want. The next person then does not have to open the page again (`archivist acts new CODE` makes the list of a book). Find the year, the columns, and where your entry begins and ends. It may run on to the next page. Then enlarge it. The [15 steps](docs/HANDWRITING_STEP_BY_STEP.md#the-15-steps) say when to stop.
5. **Fill in the reading form.** One form for each entry. Then compare every name on it with the tree: the husband, the wife and all the parents.
6. **Compare people, not names.** Use the facts on your form, and give them to `archivist before link`. If name and date are all that connect two people, write "possible" and stop there. Before you give a baptism to a grown man or woman, look for that child in the burials (*menor* means a child). Parents often gave the name again to a later child, so look for one.
7. **Write a proposal.** Do not edit the tree. A second look decides. If a person told you to make the change, change a copy, keep the original, run `archivist before write`, and show every line that differs.
8. **Report** what you found, what speaks against it, and what you did not check. The last form below helps. End the report with the table of the facts for the tree, one line for each. "Done" is not a result. If you reserved the pages, close the task with `archivist task release`.

## Words that mislead

From Portuguese parish books. Small models got these wrong more than once. The handwriting guide has [more of them](docs/HANDWRITING_STEP_BY_STEP.md#short-forms).

| On the page | Means | Was taken for |
|---|---|---|
| *Aos onze dias do mes … faleceo* | died on the 11th. A date belongs to the first verb after it. | buried on the 11th |
| *Aos onze dias do mes … foi sepultado … que faleceo aos nove* | buried on the 11th, died on the 9th | died on the 11th |
| *menor* | a child | the younger son or brother |
| *digo* | "I mean". The word before it is wrong, the word after it is right. | a second date |
| `7bro`, `8bro`, `9bro`, `Xbro` | September, October, November, December | July, August, September |
| *sem testamento* | without a will. The two words can stand on two lines. | with a will |
| *defunto*, *ja defunta* | dead by that day | a surname |
| *viuva que ficou de* | widow of | a surname |
| `Fr.a`, `Fran.ca` | Ferreira, Francisca | each other |

## Seven forms to copy

**A question**

```text
Who:              one person
Which act:        wedding, baptism, burial or will
Where:            archive, parish, book, first and last image
Years:            first and last, not more than 20 apart
Tells apart:      a husband, wife, parent or hamlet that a namesake does not have
Asked before by:  task or note, and what is new this time
```

**The list of a page** (one line for each act; [what to write in odd cases](docs/HANDWRITING_STEP_BY_STEP.md#the-list-of-a-book))

```text
picture | side | act | date | kind | person | partner | father | mother | partner_father | partner_mother | place | sure | reader | remark
12 | left | 1 | 3 MAY 1701 | baptism | Zita | | Bras Melro | Roza Papoila | | | Vila Nova | yes | ana | godmother Ines Cotovia
```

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

**The facts for the tree** (at the end of every report)

```text
| Record | Name | Fact | Date or name | Source | State |
|---|---|---|---|---|---|
| @I1@ | Rosa Papoila | baptism | 4 AUG 1647 | CNT14/3, picture 12, second act | enter |
| @I1@ | Rosa Papoila | father | Bras Papoila | the same act | wait: a second look |
| @I1@ | Rosa Papoila and Tomé Melro | wedding | 7 FEB 1672 | CNT14/4, picture 9, first act | enter |
| new | Zita Melro | burial | BET 1740 AND 1749 | CNT14/5, picture 40, first act, last figure torn | enter |
| new | Zita Melro | mother | Rosa Papoila | the same act | enter |
```

- **Fact** is birth, baptism, wedding, death, burial, father, mother, husband or wife, or `name` where the tree has a wrong one. For a wedding write the number of one of the two, both names, and the day. If a burial act names only one day, write one line: death for "died on", burial for "was buried on".
- **Date or name** holds a date such as `4 AUG 1647`, `BEF 5 MAR 1676`, `AFT 1700` or `ABT 1650`, or the name of the relative. If a part of the year is torn, write the limits: `BET 1740 AND 1749`, or with the day `BET 2 MAY 1740 AND 2 MAY 1749`.
- **State** is `enter` when the record says it plainly and it is clear who is meant. Otherwise write `wait:` and what is missing, for example "the burial of this child names no parents". Or write `rejected:` and the reason. If the tree has only a card called "Unknown" where the record names a parent, a husband or a wife, that is `enter` too.
- **Record** is the number in the tree. For somebody who isn't there, write `new`, and the number later. A new person needs a line for a relative, too: father, mother, husband or wife. Otherwise nobody knows where that person belongs. A child who died before the baptism in the tree is another child of the same name, so `new`.

Keep your reports in `stage_a`, the folder for findings in the vault, and name each one after the book and the pages. Then `archivist not-entered --gedcom TREE` says which of these facts the tree doesn't have yet, which don't fit the life of the person there, and where two reports disagree. It can't do that with sentences.

**When you stop** (also when you stop in the middle)

```text
Outcome:          found / lead / nothing / changed / rework / blocked / stopped
Where it stands:  book, image, place on the page
Read:             images __ to __        Not read:  __ to __
Not entered yet:  file, and where it belongs
Next step:
```

Stop a little before a usage limit, not at it: save what you have read, fill in this form, and do not begin a change that others depend on.

## If you give work to a helper

Give it one question, the exact files, what is already ruled out, and the form of the answer. Mark every guess as a guess. A helper repeats your guess as a fact.
*Seventy prepared changes were once refused because their notes held false statements. The helper had copied them from its instructions.*

## Stop and ask a person when

- the page will not open, or the file looks cut off;
- two careful readers disagree about a word that decides who the parents are;
- only a name and a date connect two people;
- the next step would publish, merge, delete, send or pay for something;
- a website asks whether you are human. That box is for the person, not for you;
- the owner has said stop. A reminder or an old plan does not start the work again. Only the owner does.

## If you are a smaller or faster model

You can do most of this work well: searching notes, filling in forms, comparing dates, finding which page a name is on, and listing the acts of a clear page with a mark at every unsure word. You can also check that each name, number and date in a text stands in its source. That check finds more mistakes than any other.

Leave two things to the strongest model or person you can get. One is the final reading of difficult handwriting. The other is deciding that two records are the same person. Hand over your form and the picture, not your guess. A second reader who has seen your guess will tend to agree with it. The same holds for you: if you already know the expected answer, your reading confirms nothing.
