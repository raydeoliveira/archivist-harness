# Which model for which job

A small model with good notes does most of this work well. Two jobs need the strongest reader you can get. This page says which.

Model names change every few months, so the table goes by strength and not by name. `archivist classify-model claude-opus-5-6` tells you how this toolkit sorts a name.

---

## Where small models go wrong, and what helps

| What happens | What helps |
| --- | --- |
| They forget what was searched 40 messages ago. | `archivist before search` looks into the notes and the list of empty searches. |
| They fetch a page that is saved already, or write that it is missing. | `archivist held CODE PAGE` looks in all picture folders. |
| They fill in a missing parent to be helpful. | They write proposals, never the tree. `archivist before link` asks for a second fact besides the name. |
| They change a reading when you ask twice. | A log of readings that closes a passage after two readers. |
| They say "not found" after a look at previews. | The form for an empty search in [START_HERE](../START_HERE.md). |
| They find a fact, report it in a sentence, and nobody enters it. | A table of the facts at the end of each report. `archivist not-entered` compares it with the tree. |
| They fill in a form in their own way, such as a name where the date belongs. | The form shows one filled line of each kind. The command names the line that it can't read, and says how to write it. |
| They quote what such entries usually say. | `archivist quote-check` against the typed page. |
| They add facts when they shorten or translate a text. | `archivist same-facts OLD NEW` lists every new name, number and date. |
| They send the sample words of a printed command back. | The checks refuse them and show a filled-in example. |
| They stop reading long instructions. | `archivist lessons --step read` prints only the rules that matter most for the step. |

---

## The table

| Job | Model | Why |
| --- | --- | --- |
| Search the notes, tidy files, build the index | Small, or no model at all | The programs do the work. |
| List the entries on a clear page, with dates | Small or middle | Easy to check against the page. A small model can find an entry. It can't show that one is absent. |
| Typed or printed pages, a modern census | Small or middle | The letters are clear. |
| Drafts of letters to an archive | Middle | You supply the call numbers, and a person sends it. |
| Write up a finding and an empty search | Small or middle | Use the forms. |
| Read difficult handwriting | The strongest that can see pictures | Smaller models replace rare names with common ones. |
| Second opinion on a disputed word | A strong model of **another** family, blind | Two versions of one model share the same habits. |
| Decide that two records are one person | The strongest, then a person | The facts are few and the look-alikes are many. |
| Check a change to the tree | Any, with the programs | `archivist before write` with `--candidate FILE`. It compares both versions and names what is new. |

Two warnings from our own logs:

- **The newest model is not always the better reader.** Where another entry could decide, the newer reading was right in one case of five and the older one in three. Keep both and look for a record.
- **Don't let models vote.** Three weak readings do not outweigh one strong one, and three readers of the same picture are one witness.

---

## How to hand a job to a stronger model

Hand over the **whole entry**, with the last line of the entry above and the first line of the one below, and a second picture of the full page. A single word cut out of its line is much harder to read, and nobody can see whether the crop has lost half of it.

Say what you want to know, and not what you think it says:

```text
This is one entry from a book of baptisms in [country], [first and last year of the book].
Write down what you see, line by line. Keep the short forms.
Put doubtful letters in [brackets] and give the second possibility.
Write "not in the entry" for the parents, the place or the date if it does not give them.
```

Leave out the family name, your own reading and anything a file name would give away.

## A good setup for a small model

1. Test it once with the [four practice cases](../practice/README.md). They have an answer key.
2. Let it read [START_HERE](../START_HERE.md), and one guide for the job. No more.
3. Give it one question, one book and one span of years.
4. Let it create its findings file first and add each result when it sees it.
5. Before each risky step it runs `archivist before <step>`. 2 means stop. 3 means ask.
6. It ends with what it found, what speaks against it, and what it did not check.

If it reports a success, open the page and look. That is how we found quotations that stand on no page.
