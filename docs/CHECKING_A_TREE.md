# Checking a tree for mistakes

```bash
archivist tree-check your-tree.ged
```

This reads a tree file and lists what can't be right, or looks wrong, with the worst first. It changes nothing. `--list-tests` explains every test, and `--root @I1@` shows only one person and the ancestors.

The list never says which side is wrong. If a child was born after the mother died, the birth can be wrong, the death can be wrong, or the mother can be another woman of the same name. Only the act tells you.

## Working through the list

1. **Start with the errors.** Take one finding at a time.
2. **Open the act, not the tree.** Each finding says which act settles it.
3. **Correct the fact, and only the fact.** Write into the note what stood there before, and why you changed it: "Born before 6 June 1690, not on 7 April 1688. That act belongs to another Rosa." The program reads such sentences. It names the old day when a website, an older copy or a later change brings it back. If you are not sure yet, put the date on hold. In the file, write `2 _DISPUTED_DATE 7 APR 1688` in place of `2 DATE 7 APR 1688`, and the reason in the note. The tests still look at such a date, but it proves nothing.
4. **Look for the old date once more.** The same person often stands in the tree twice, and each copy keeps the old date. When you save a new version of a tree, `archivist before write` asks you about such copies.
5. **If the fact is right, write that down.** Each finding ends with a key in square brackets. Write the key and your reason into a file, `{"ignore": [{"key": "unconnected:f773721bae", "reason": "No parents named, wedding of 1824"}]}`, and run the check with `--ignore FILE`. Never hide a finding just to make the number smaller.
6. **Go through the list to its end, then run the check again.** Ours had named 19 of 22 people with the wrong sex, and nobody had gone through that part of it. We found them by hand, while we compared a website with our tree. A second run also shows what a correction brought with it.

## Compare the cards of one name

In two weeks of corrections, nothing in our tree went wrong more often than people with the same name. So the first four tests in this table put all cards of one name side by side. The others look at one card or one family. We looked at the hits one by one, on the cards and not in the books, and counted how many held a real mistake:

| Test | What it sees | Real mistakes |
|---|---|---|
| `one-person-other-parents` | One name, one birth or death day, but other parents. One of the links is wrong. | 19 of 19 |
| `one-day-two-lives` | One name and one day of death, but the births are years apart. | 14 of 14 |
| `copies-differ` | One person on two cards, and a date differs only in the day, the month or the year. Somebody corrected one card and forgot the other. | 20 of 20 |
| `one-wedding-two-partners` | One wedding day stands at two couples. | 23 of 25 |
| `undated-between` | Two dates in a family contradict each other, and no other test sees it, because a birth date or the day of a wedding is missing. | 19 of 19 |
| `name-and-sex` | A first name of the other sex: one wrong click, or husband and wife changed places. | 16 of 18, two still open |
| `number-and-name` | A note calls a record by a name that isn't its name. | 11 of 11 |
| `birth-from-baptism` | The day of the baptism was entered as the day of birth. | 8 of 10 |
| `title-date` | The event and the title of its source differ in one part of the date. | 7 of 11 |
| `generation-gap` | A child married less than 16 years after the parents did. | 10 of 17 |
| `kin-couple` | Husband and wife share an ancestor, and no note mentions a dispensation. If they have a parent in common, it is an error. | 2 of 7 |

The last one is rarely right, but it found our largest mistake: a whole line of ancestors that belonged to somebody else.

## Compare a card with its own notes

Often somebody had already found the mistake and written it down, and only the date or the link stayed as it was. Three tests read the notes and the titles of the sources on the same card:

- `given-up-date`: the text says "not on 4 May 1700" or "no baptism on 4 May 1700", and the card still shows that day. 4 of 6 hits were real, and one of them was a direct ancestor. In the other two the date was right, and the note spoke of somebody else.
- `note-parents`: the text names other parents than the tree. 111 of 158 were corrected later.
- `note-spouse`: the text names another husband or wife. 13 of 35 were corrected later.

## Mistakes behind a missing date

A woman was born in 1847. Her son has no date in the tree, and his son was born in 1868. One of these dates or links is wrong. No test noticed it, because each one compared two people who both have a date.

`undated-between` goes on from relative to relative, up to six steps, and asks when each of them can have been born. It goes by the widest ages: a mother is 13 to 52 years old at a birth, a father 14 to 80, and nobody lives longer than 105 years. Husband and wife are at most 80 years apart, and both are alive at the wedding. A child is not born after the mother's death, nor more than ten months after the father's. In our tree it found 19 contradictions, and no other strong test had seen 14 of them. In one, a man who "died in 1994" had a son born in 1703. The man had no birth date, so nothing had looked wrong.

The finding names everybody on the way, but it can't say which date or link is wrong. Look for the baptism or the wedding of the person without a date. Then you see which link breaks.

Two other tests look into such gaps. `lifespan` takes the first and the last day on which somebody was alive, if the birth or the death is missing: a man who married in 1835 didn't die in 1959. `own-ancestor` needs no date at all. It finds links that make somebody their own ancestor.

A vague date is a gap as well. A mother who was born "about 1571" could have a child in 1585. If she was baptized in 1575, she couldn't. The tests go by the baptism then.

## Before you add a link or join two records

Two records can fit together, and their families still not. So `archivist before link` makes the link in a copy of your tree, runs the tests for dates and relatives there, and tells you only what is new:

```bash
archivist before link --gedcom your-tree.ged --person @I3@ --person @I1@ --relation child-of --evidence "act=CNT14/3, picture 12" --evidence "hamlet=CNT14/3, picture 12" --namesakes "no other in the book, 1700 to 1740"
```

- **A child and a parent.** The command tries the child in each marriage that the parent has in your tree. If it fits none, there was another marriage, or this is the wrong parent.
- **Two records of one person** (`same-as`). It makes one record of the two, with all parents, partners and children. So it notices when somebody would then have married at the age of two, or would be younger than a child. Before, it compared only the two people, and said "go" for 158 of 635 invented pairs that can't be one person. Now it stops all of them.
- **Records with different parents.** Joining them would give one child two fathers. Settle that first: one of the links is wrong, one father stands in the tree twice, or these are two people.

A "go" doesn't prove the link. It means that nothing in your tree speaks against it. The act has to name both people.

## Birthdays that are baptism days

Somebody had only the baptism, and typed its day into the field for the birth as well. It is the most common wrong date that we know. On one website 29 of 44 wrong birthdays came from it.

`birth-is-baptism` lists everybody who has both on one day. That alone proves nothing: weak babies were baptized at once, and in some countries most children were baptized on the first or second day. So the test looks at the other children in your tree. In ours 182 people had both on one day. Only seven children were baptized the day after birth, and about 1,800 later. Such a heap on the first day is suspicious, and the test says "review". Where many children were baptized the next day too, or where the tree is small, it says only "advice". It can't tell you which days are copies. Only the act can.

Open the act:

- **It names an earlier day of birth.** Enter that day.
- **It says that both were on one day.** Write that into a note: "born and baptized the same day". Then the test doesn't suspect this person any more. It understands such a sentence in English, Portuguese, Spanish, French, Italian, German and Latin. "Born and baptized in Vila Nova" is not enough, because it names no day.
- **It names no day of birth.** Keep the baptism, and enter the birth as "before" the day after it. A child who was baptized on 5 June 1730 was born `BEF 6 JUN 1730`. The other tests then go by the baptism, so they still notice a mother who had died before.

Of the first 38 that we corrected, one act gave an earlier day of birth. For the other 37 we know only the baptism.

A convert or a slave could be baptized as a grown-up. Then the baptism says nothing about the year of birth. The tests know this only when an age or a note says so, for example "baptized as an adult". The report names these people, so you can see whether it understood the note. `late-baptism` asks about the others, also when a birth "before 1700" stands beside a baptism of 1730.

## Limits that are out of date

"Born before 1700" is right and still poor if the same woman married in 1673: then she was born before 1662. Most limits are worked out once, from the first record that somebody finds. Then a wedding or an older child comes into the tree, and nobody works the limit out again. `loose-limit` finds these and says what to write. It goes by the widest ages: a bride was at least 12 years old, a groom 14, a mother 13 and a father 14 at a birth. For "died after" it takes the last day on which the person was alive. A mother was alive when her child was born. A father may have died up to nine months before.

- **First ask whether the record is really theirs.** One wrong child can move a limit by a hundred years. So the test first writes each new limit into a copy of the tree and runs the other tests on it. If one of them then finds a contradiction, you get a question and no advice.
- **Begin with the youngest people,** and run the test again afterward. A closer limit for the daughter gives a closer one for her mother.
- **It doesn't list everything.** Less than two years is left out. So is every limit that rests on a date of somebody who may be living, because the closer limit would give that date away.

In our tree 54 of 1,351 limits could be closer, 16 of them by ten years or more. Ask the same about copies on websites: a limit that you uploaded in the morning can be out of date in the evening.

## What stands only in a report

A tree can be free of conflicts and still lack what you know. On the last day of December we compared our reports of nine days with the tree. 21 proven dates of direct ancestors were not in it, and later the same day eight more facts and 40 relatives turned up in the same way. Each report was right. Nobody had carried the facts over.

We tried to find such facts with a program. 7,526 reports of ours are plain text. A search for a record number and a date in one line gave 970 hits, and among them were only 11 of 20 facts that we knew to be missing. So let every report end with a [small table](../START_HERE.md#seven-forms-to-copy) that a program can read:

```bash
archivist not-entered report.md --gedcom your-tree.ged
```

It names what is missing, what differs, what waits and why, what a report rejects although the tree still has it, and what two reports disagree about. Parents, husbands and wives count as facts too. First come the facts that don't fit the life in the tree, such as a death before the baptism. That can be an older child of the same name. For a new person it asks for a parent, a husband or a wife, because a name and a date alone don't say where somebody belongs. If the reports stand in `stage_a`, the folder for findings in your vault, you can leave out their names. A line about somebody who may be living is hidden in the answer. That can also be a child, a husband or a godfather whom the tree doesn't have.

Two other checks use the same tables. `archivist before search` shows the lines about the person whom you want to look for: the answer may be there already. `archivist before publish` asks about the facts that still wait before a new edition goes out. A public copy has record numbers of its own, so name your own tree with `--made-from`.

## What the list hides

Findings get copied into reports and chats. So the list shows people who may be living by their record number only, and none of their dates. It says "date hidden", and "too many years" in place of a number.

- **Who may be living?** Everybody without a recorded death who was born less than 110 years ago, and everybody without any date, unless old relatives show otherwise. But a recent date counts more than an old relative: a wrong link to a mother born in 1700 doesn't make a woman dead who married in 1970. One old date that nothing else supports doesn't make her dead either. Two old facts that agree do.
- **How sure is that?** We tried it on invented families with one mistake in each: a wrong parent, husband, wife or child, a wrong year, or the death of somebody else. Of about 95,000 living people it took seven for dead. In most of these cases the wrong date or link was possible beside everything else in the tree, so nothing showed the mistake. Another 190 had no recent date, and neither had anybody near them. So read the list of new people before you publish.
- **Dates that contradict each other.** If one date says 1850 and another one 1975, the person may be living, and one of the dates is wrong. `maybe-living` calls that "review". Look for the mistake first.
- **Two people with one birthday.** If one twin died and the other may be living, the day of the one gives away the day of the other. So the report only says how many such pairs there are. `--only compare-with-living` lists them alone: "Compare @A@ and @B@". Keep that list to yourself.

## Strange, and still true

These looked like mistakes. The records show that they happened:

- a baptism 24 years late, ordered by a court;
- two brothers buried on one day, and a brother and a sister who died on one day;
- children born after their father's death;
- a couple who married at the town hall when their children were grown up;
- two couples of the same names in one village, at the same time.

So never "repair" a date only because it looks odd.

## What no program finds

In one large import, all tests together flagged 322 of 566 wrong parents. The other 244 broke no rule at all: the dates fitted, and the people were still the wrong ones. Only reading the acts found them. What found the most for us:

- reading a whole book, entry by entry, without knowing what the tree says;
- reading the entries just before and after the one you came for;
- asking of every parent: which record names both people?

## If you write a test yourself

Try it on a real tree, and look at twenty hits before you trust it. Several good ideas failed for us:

- **An event outside the years of its book:** 5 hits, none real.
- **The word "child" on the card of an adult:** 1 hit, not real.
- **Bride and groom whose parents have the same two names:** nobody could decide them.
- **Many events on 1 January:** no more than chance.
- **A date that is marked as disputed on one card and stands as a fact on another of the same name:** it looked excellent, because two thirds of the hits were gone after a week. But only 12% of them had been corrected. Most had been joined, or the date belonged to the other person. "It went away" doesn't mean "it was wrong".
