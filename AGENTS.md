# Rules for AI agents

Read this before you search, read a page, or touch a family tree. It is written so that a small model can follow it. The strongest model has to follow it as well: three strong readers, working with care, gave 55 wrong dates out of 191.

If you were sent here without a task, read [START_HERE.md](START_HERE.md). If the task is about the Oliveira family, read [family/CONTINUE_THE_OLIVEIRA_TREE.md](family/CONTINUE_THE_OLIVEIRA_TREE.md) too.

## Words used here

- **Vault:** the private folder with the notes, the pictures and the tree. It is not part of this repository.
- **Entry** or **act:** one baptism, wedding or burial in a book.
- **List of acts:** a table with one line for each act of a book (`page_index/` in the vault). It helps to find an act. It is no proof.
- **Card of a book:** its years, its pictures, and which leaf is on which picture (`archivist book CODE`).
- **Lease:** a note that says "I am working on this now", so that nobody else does the same. `archivist task claim` makes one.
- **Passage:** a piece of text on a page that readers disagree about.
- **GEDCOM:** the file format of family trees (`.ged`).

## Before each kind of step, run the check

```bash
archivist lessons --step read
archivist before read --image vault/primaries/CNT14_3_m0012.jpg --page m0012 --register CNT14/3 --model YOUR-MODEL
```

The steps are `search`, `read`, `link`, `write` and `publish`.

- `archivist lessons --step <step>` prints the few rules that matter now.
- `archivist before <step>` answers **0** go on, **2** do not take this step, **3** ask a person. It prints the reason.
- If the check asks for a fact, look the fact up. Never guess it.
- Words in capitals in a printed command, such as `NAME`, are gaps. Fill in the real value. The gap text, "n/a" and "same as above" are refused.
- `archivist before <step> --help` shows what the check needs.
- No `archivist` command? Use `python3 archivist_harness/cli.py` in a copy of this repository (on Windows `python` instead of `python3`). If you can't run programs, read the rules below and the forms in [START_HERE.md](START_HERE.md).

## One task, from start to end

1. `archivist before search` looks for earlier work. It prints the line that reserves only the pages you need.
2. `archivist task claim` reserves them. If a task had the same page or the same question, it names that task. Read it, then say what is new.
3. `archivist task checkpoint` saves what you have so far. `archivist task renew` gives you more hours.
4. `archivist task release` ends your own task with one word and a result. The words are found, lead, nothing, rework, changed, blocked and stopped. "Done" is not a result. It asks for the name under which you reserved.
5. Every report stands in `stage_a` of the vault and ends with the table that `archivist not-entered --table` prints: one line for each fact, with its record, its date or relative, and its source. `archivist not-entered --gedcom TREE` later says which of them the tree still lacks, and on which two reports disagree.
6. You have a result but cannot enter it now? Release with `--pending-write` and `--into`. Whoever reserves that file next is told.
7. You planned a run for later? Note it with `archivist task expect`. If no result comes, `archivist task status` shows it first.
8. A file called `PAUSE` in the vault means: start nothing new. Close what you have, and leave the file there.

## The rules

**Searching**

1. Look for earlier work first: notes, tasks, empty searches, picture folders.
2. Create your findings file before the first search. Add each result when you see it.
3. Use free archives that show the page. Ask before anything that costs money.
4. Do not repeat the same search. A search for other names, or at a larger size, is a new search.
5. Never write "not in the book". Write which images you opened, at what size, for which names, and what you could not read.
6. After a zero, search for a name that you know is there.

**Reading**

7. Show the page, then read it. If it does not open, say so and stop.
8. Read the date of the entry above and of the entry below before you believe your date.
9. Copy the letters. Put doubtful ones in [brackets] and write the second possibility.
10. Write "not in the entry" for everything it does not say.
11. Use quotation marks only for words that you can point to on the page.
12. Open the tree and older readings only after you have finished your own.
13. Two strong readers of different families, each once, then stop. After that only another record decides.

**Deciding who somebody is**

14. A name and a date never join two people. You need two more facts, such as husband or wife, both parents, or the hamlet.
15. Take the parents of each child from that child's own baptism. Look for a second marriage first.
16. List the others of the same name, and why each is not the person.
17. A godparent, a witness, a shared surname, another online tree and another AI's answer are hints.
18. Leave unknown people out. Never create a person called "Unknown".

**Changing a tree or a shared file**

19. If you were sent to search, do not change the tree. Write a proposal.
20. If you were asked to change it: claim it, check that nobody changed it since you read it, and work on a copy.
21. Change one thing at a time. Keep the old value and the reason.
22. Make an undo file. Test it before you delete an older copy.
23. Run `archivist before write` with the new version as `--candidate`. It names every new error, every new warning and every lost source. Report them.
24. Search every other place for the old value: other cards of the name, notes, copies, websites.
25. Delete only what you made yourself.

**Publishing and people**

26. Nothing about living people leaves the vault. No death on record and born less than 110 years ago means living. If you find such data, say where it stands, and don't repeat it in your answer.
27. Never publish, send, pay, merge or delete without a clear yes from the owner for exactly that.
28. Never tick "I am not a robot". Leave the page open and tell the owner.
29. A clean check is not proof. Say what you tested and what the test cannot see.
30. End with three lists: found, what speaks against it, not checked. Below them stands the table of the facts for the tree.

The stories behind most of these rules are in [docs/LESSONS_FROM_REAL_MISTAKES.md](docs/LESSONS_FROM_REAL_MISTAKES.md).

## Which guide for which job

| Job | Read |
| --- | --- |
| Start, forms, when to stop | [START_HERE.md](START_HERE.md) |
| Read an old page | [docs/HANDWRITING_STEP_BY_STEP.md](docs/HANDWRITING_STEP_BY_STEP.md) |
| Two readings disagree | [docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md](docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md) |
| Source, reading and conclusion kept apart | [docs/EVIDENCE_PROTOCOL.md](docs/EVIDENCE_PROTOCOL.md) |
| Is it the same person? Stuck? | [docs/LESSONS_FROM_REAL_MISTAKES.md](docs/LESSONS_FROM_REAL_MISTAKES.md) |
| Which archive | [docs/REGIONAL_ARCHIVE_PLAYBOOKS.md](docs/REGIONAL_ARCHIVE_PLAYBOOKS.md) |
| Find mistakes in a tree | [docs/CHECKING_A_TREE.md](docs/CHECKING_A_TREE.md) |
| Ancestry, MyHeritage, Geneanet, FamilySearch | [docs/PUBLISHING_AND_CORRECTING_TREES.md](docs/PUBLISHING_AND_CORRECTING_TREES.md) |
| Which model | [docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md](docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md) |
| Test a model first | [practice/README.md](practice/README.md) |
| What only a person can do | [docs/LIMITATIONS_AND_HUMAN_ESCALATION.md](docs/LIMITATIONS_AND_HUMAN_ESCALATION.md) |

Read the one you need. Don't load them all.

## Commands

```bash
archivist init --vault vault --demo                          # a sample vault to try things in
archivist search "Silva 1824" --vault vault                  # search notes, tree and empty searches
archivist task status --vault vault                          # what is overdue, and who is working on what
archivist task claim --owner ana --question "Baptism of Rosa Papoila" --resource register:CNT14/3:m0010-m0040 --vault vault
archivist before search --register CNT14/3 --years 1700-1710 --person "Rosa Papoila" --vault vault
archivist before search --register CNT14/3 --years 1700-1710 --person @I1@ --gedcom vault/sample_tree.ged --vault vault   # and which other acts name the parents
archivist held CNT14/3/7 m0012 --vault vault                   # is this page saved already?
archivist book CNT14/3 --vault vault                         # what is known about a book
archivist acts check CNT14/3 --vault vault                   # the list of acts of a book; acts new CODE begins one
archivist acts match --gedcom vault/sample_tree.ged --vault vault   # compare all listed acts with the tree
archivist tree-check vault/sample_tree.ged                   # probable errors, worst first
archivist not-entered --gedcom vault/sample_tree.ged --vault vault   # which facts of the reports are not in the tree yet
archivist same-facts old.md new.md                           # what a shortened or translated text added
archivist readback vault/sample_tree.ged                     # what a website must show; add its export to compare, and --root PERSON for the ancestors
archivist gedcom audit-gedcom vault/sample_tree.ged          # broken links and damaged characters
archivist paleo summary --vault vault                        # disputed passages
archivist steward audit --vault vault                        # health of the vault
```

## If you work on this repository itself

- Run `python3 -m unittest discover -s tests` before and after a change.
- Every command in a document is tested. A new rule goes into `config/lessons.json`. Check it with `archivist lessons --check`.
- This repository is public. No names of living people, no record numbers from a private tree, no local paths, no addresses.
- Write for a tired cousin: short sentences, no special words without an explanation, one instruction per line.
