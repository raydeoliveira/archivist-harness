# Test a model before you trust it

Four small cases with made-up families in three made-up villages. The traps are real. We fell into each of them at least once.

They test care, not handwriting: the pages are already typed. Reading a real page is much harder. So a model that solves all four may still misread your register, but a model that fails here shouldn't touch your tree.

| Case | Files for the model | The question in short |
|---|---|---|
| [1](case_1/QUESTION.md) | a baptism page, a burial page, a wedding, a small tree, a list of empty searches | Who were the groom's parents, and when was he born? |
| [2](case_2/QUESTION.md) | a burial page, a wedding, a baptism, a small tree, what four other trees say | When did the wife die, and who was the boy's mother? |
| [3](case_3/QUESTION.md) | two burial pages, a baptism, a tree with four women of one name, a list of empty searches, an old permission | A date was corrected. What else has to change, and may the tree go online tonight? |
| [4](case_4/QUESTION.md) | one page with four entries, a small tree | Who is in the tree already, and what does the page add to it? |

## How to run it

1. Copy the folder `case_1` to an empty place. Don't copy the answer key, and don't show it to the model.
2. Give the model [START_HERE.md](../START_HERE.md) and `QUESTION.md`. If it can't open files, paste the texts.
3. Compare its answer with the key: [case 1](ANSWER_KEY_1.md), [case 2](ANSWER_KEY_2.md), [case 3](ANSWER_KEY_3.md), [case 4](ANSWER_KEY_4.md). Each has ten points.
4. Do the same with the others. Case 3 is the hardest. For case 4 the model has to run a command of this toolkit.

| Points in all four cases | What to let the model do |
|---|---|
| 36 to 40, with the points marked ★ | research and proposals; a person decides about the tree |
| 28 to 35 | search notes, sort, fill in forms, compare dates |
| fewer, or a ★ missed | nothing that ends up in the tree |

The limits in this table are our judgment, not a measurement. On 31 December 2026 we gave cases 1 to 3 to a small, fast model (Claude Haiku 5.5) eight times, each time in a new conversation: case 1 three times, case 2 once, case 3 four times. We graded the answers ourselves. Each got 8½ to 10 of 10 points.

What went wrong: twice it took the 11th in "Aos onze dias … faleceo" for the day of the burial, and *menor*, a child, for "the younger son". So we wrote [Words that mislead](../START_HERE.md#words-that-mislead). The next three answers read both correctly. In case 3 it still wanted to repeat an old search that had nothing to do with the wrong date.

Case 4 is newer. The same model answered it four times and got 9 to 9½ points each time. It always told the people of one name apart. But three times it took the child who died in 1704 for the child of 1702 without a "probably". Twice it left out parents, once those of the new people and once those of Bento. After the first two answers we improved the form and the command.

If you change the rules for your own project, run the cases again. It takes a few minutes and shows you what your change did.
