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
6. **Run the check again** and compare. A correction can bring a new finding with it.

## Compare the cards of one name

In two weeks of corrections, nothing in our tree went wrong more often than people with the same name. So the first four tests in this table put all cards of one name side by side. The others look at one card or one family. We looked at the hits one by one, on the cards and not in the books, and counted how many held a real mistake:

| Test | What it sees | Real mistakes |
|---|---|---|
| `one-person-other-parents` | One name, one birth or death day, but other parents. One of the links is wrong. | 19 of 19 |
| `one-day-two-lives` | One name and one day of death, but the births are years apart. | 14 of 14 |
| `copies-differ` | One person on two cards, and a date differs only in the day, the month or the year. Somebody corrected one card and forgot the other. | 20 of 20 |
| `one-wedding-two-partners` | One wedding day stands at two couples. | 23 of 25 |
| `name-and-sex` | Husband and wife changed places. | 20 of 21 |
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
