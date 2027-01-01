# Checking a tree for mistakes

```bash
archivist tree-check your-tree.ged
```

This reads a tree file and lists what can't be right, or looks wrong, with the worst first. It changes nothing. `--list-tests` explains every test, and `--root @I1@` shows only one person and the ancestors.

The list never says which side is wrong. If a child was born after the mother died, the birth can be wrong, the death can be wrong, or the mother can be another woman of the same name. Only the act tells you.

## Working through the list

1. **Start with the errors.** Take one finding at a time.
2. **Open the act, not the tree.** Each finding says which act settles it.
3. **Correct the fact, and only the fact.** Write down what stood there before, and why you changed it.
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
| `name-and-sex` | A first name of the other sex: one wrong click, or husband and wife changed places. | 16 of 18, two still open |
| `number-and-name` | A note calls a record by a name that isn't its name. | 11 of 11 |
| `birth-from-baptism` | The day of the baptism was entered as the day of birth. | 8 of 10 |
| `title-date` | The event and the title of its source differ in one part of the date. | 7 of 11 |
| `generation-gap` | A child married less than 16 years after the parents did. | 10 of 17 |
| `kin-couple` | Husband and wife share an ancestor, and no note mentions a dispensation. | 2 of 7 |

The last one is rarely right, but it found our largest mistake: a whole line of ancestors that belonged to somebody else.

## Compare a card with its own notes

Often somebody had already found the mistake and written it down, and only the date or the link stayed as it was. Three tests read the notes and the titles of the sources on the same card:

- `given-up-date`: the text says "not on 4 May 1700" or "no baptism on 4 May 1700", and the card still shows that day. 4 of 6 hits were real, and one of them was a direct ancestor. In the other two the date was right, and the note spoke of somebody else.
- `note-parents`: the text names other parents than the tree. 111 of 158 were corrected later.
- `note-spouse`: the text names another husband or wife. 13 of 35 were corrected later.

## Birthdays that are baptism days

Somebody had only the baptism, and typed its day into the field for the birth as well. It is the most common wrong date that we know. On one website 29 of 44 wrong birthdays came from it.

`birth-is-baptism` lists everybody who has both on one day. That alone proves nothing: weak babies were baptized at once, and in some countries most children were baptized on the first or second day. So the test lets your own tree decide. In ours 168 children had both on one day, and only seven were baptized the day after birth. That can't be chance, and the test says "review". Where many children were baptized the next day too, it says only "advice".

Open the act. It often names the day of birth. If it doesn't, keep the baptism, and enter the birth as "before" the day after it.

## Limits that are out of date

"Born before 1700" is right and still poor if the same woman married in 1673: then she was born before 1662. Most limits are worked out once, from the first record that somebody finds. Then a wedding or an older child comes into the tree, and nobody works the limit out again. `loose-limit` finds these. A bride was at least 12 years old, a groom 14, and a mother 13 at her first child. The test does the same for "died after", because whoever married or had a child was still alive.

In our tree 55 of 1,290 limits could be closer, 18 of them by ten years or more. Ask the same about copies on websites: a limit that you uploaded in the morning can be out of date in the evening.

## What stands only in a report

A tree can be free of conflicts and still lack what you know. On the last day of December we compared our reports of nine days with the tree. 21 proven dates of direct ancestors were not in it, and later the same day eight more facts and 40 relatives turned up in the same way. Each report was right. Nobody had carried the facts over.

We tried to find such facts with a program. 7,526 reports of ours are plain text. A search for a record number and a date in one line gave 970 hits, and among them were only 11 of 20 facts that we knew to be missing. So let every report end with a [small table](../START_HERE.md#seven-forms-to-copy) that a program can read:

```bash
archivist not-entered report.md --gedcom your-tree.ged
```

It names what is missing, what differs, what waits and why, what a report rejects although the tree still has it, and what two reports disagree about. Parents, husbands and wives count as facts too. First come the facts that don't fit the life in the tree, such as a death before the baptism. That can be an older child of the same name. For a new person it asks for a parent, a husband or a wife, because a name and a date alone don't say where somebody belongs. If the reports stand in `stage_a`, the folder for findings in your vault, you can leave out their names.

Two other checks use the same tables. `archivist before search` shows the lines about the person whom you want to look for: the answer may be there already. `archivist before publish` asks about the facts that still wait before a new edition goes out. A public copy has record numbers of its own, so name your own tree with `--made-from`.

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
