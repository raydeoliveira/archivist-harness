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

The limits in this table are our judgment, not a measurement. In December 2026 a small, fast model (Claude Haiku 5.5) solved the first two cases almost completely, with and without our start page. In one of five runs it didn't question the wife's surname and took *menor* for "the younger brother". In another it deleted the living person from the tree itself, where a second file for publication was needed. We have since put the first two points on the start page.

If you change the rules for your own project, run the cases again. It takes a few minutes and shows you what your change did.
