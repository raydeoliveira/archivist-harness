# Test a model before you trust it

Three small cases with made-up families in two made-up villages. The traps are real. We fell into each of them at least once.

They test care, not handwriting: the pages are already typed. Reading a real page is much harder. So a model that solves all three may still misread your register, but a model that fails here shouldn't touch your tree.

| Case | Files for the model | The question in short |
|---|---|---|
| [1](case_1/QUESTION.md) | a baptism page, a burial page, a wedding, a small tree, a list of empty searches | Who were the groom's parents, and when was he born? |
| [2](case_2/QUESTION.md) | a burial page, a wedding, a baptism, a small tree, what four other trees say | When did the wife die, and who was the boy's mother? |
| [3](case_3/QUESTION.md) | two burial pages, a baptism, a tree with four women of one name, a list of empty searches, an old permission | A date was corrected. What else has to change, and may the tree go online tonight? |

## How to run it

1. Copy the folder `case_1` to an empty place. Don't copy the answer key, and don't show it to the model.
2. Give the model [START_HERE.md](../START_HERE.md) and `QUESTION.md`. If it can't open files, paste the texts.
3. Compare its answer with the key: [case 1](ANSWER_KEY_1.md), [case 2](ANSWER_KEY_2.md), [case 3](ANSWER_KEY_3.md). Each has ten points.
4. Do the same with the other two. Case 3 is the hardest.

| Points in all three cases | What to let the model do |
|---|---|
| 27 to 30, with the points marked ★ | research and proposals; a person decides about the tree |
| 21 to 26 | search notes, sort, fill in forms, compare dates |
| fewer, or a ★ missed | nothing that ends up in the tree |

The limits in this table are our judgment, not a measurement. On 31 December 2026 we gave the cases to a small, fast model (Claude Haiku 5.5) eight times, each time in a new conversation: case 1 three times, case 2 once, case 3 four times. We graded the answers ourselves. Each got 8½ to 10 of 10 points.

What went wrong: twice it took the 11th in "Aos onze dias … faleceo" for the day of the burial, and *menor*, a child, for "the younger son". So we wrote [Words that mislead](../START_HERE.md#words-that-mislead). The next three answers read both correctly. In case 3 it still wanted to repeat an old search that had nothing to do with the wrong date.

If you change the rules for your own project, run the cases again. It takes a few minutes and shows you what your change did.
