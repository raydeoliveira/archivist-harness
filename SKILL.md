---
name: archivist-harness
description: Research a family tree with AI without inventing ancestors. Use for genealogy, old parish registers, difficult handwriting (paleography), GEDCOM files, Ancestry, MyHeritage, Geneanet or FamilySearch trees, and checking whether two records are the same person. Local command line program and MCP server, no accounts, no dependencies.
---

# Archivist Harness

Rules and programs that stop the usual mistakes in family research with AI. Free, MIT license, Python 3.11 or newer, no other packages, no network calls. Version `0.3.8`.

- New here, or a small model? Read `START_HERE.md`.
- All rules for agents: `AGENTS.md`.
- Relatives of the Oliveira family: `family/CONTINUE_THE_OLIVEIRA_TREE.md`.

## The ten rules

1. Look for earlier work first: notes, tasks, empty searches, picture folders.
2. Show the page, then read it. No page, no reading.
3. Copy the letters. Doubtful ones go in [brackets]. Quotation marks are only for words you can point to.
4. Test every date against the entry above, the entry below and the years of the book.
5. "Not found" needs a range: which images, at what size, for which names, and what you could not read.
6. A name and a date never join two people. You need two more facts, such as husband or wife, both parents, or the hamlet.
7. Another tree, a website's suggestion and another AI's answer are hints, not proof.
8. Write proposals. Change a tree only when asked, one thing at a time, and keep the old value.
9. Living people stay out of everything public. No death on record and born less than 110 years ago means living.
10. Say what you did not check. Never publish, send, pay, merge or delete without a clear yes for exactly that.

## Run it

```bash
uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist lessons --step read
uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist --describe --json
```

As an MCP server (22 tools, 4 prompts, 4 resources):

```bash
uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist-mcp
```

## Before each risky step

| Step | Command | What it asks |
| --- | --- | --- |
| Search | `archivist before search` | Has this book been searched for these years and people, is somebody at it now, is the act in a list? With a tree: which other acts name the parents? |
| Read | `archivist before read` | Is this passage closed? Does the year fit the book? Is a larger picture saved? |
| Link | `archivist before link` | Is there enough to join these two people? Do their notes hold a doubt? |
| Write | `archivist before write` | Is the file reserved for you? Is it still the version you read? Does a date go back to one that the notes gave up? |
| Publish | `archivist before publish` | Living people, private text, source titles, lost doubts, and facts that still wait in your reports. |

Exit code 0 means go on, 2 means stop, 3 means ask a person. `archivist before <step> --help` lists what it needs. Words in capitals in a printed command are gaps: fill in the real value. If `archivist` is not installed, put `uvx --from git+https://github.com/raydeoliveira/archivist-harness` in front of it.

Working with others: `archivist task claim` reserves the pages you will read. `archivist task release` ends the task and says what came out. `archivist task status` shows first what is overdue.

Books: `archivist held` finds pages that are saved already. `archivist acts` lists every act of a book once and compares the list with the tree. `archivist book` keeps the years of a book and which leaf is on which picture.

Reports: keep them in `stage_a` of the vault, and end each one with the table that `archivist not-entered --table` prints: one line for each date, parent, husband or wife. `archivist not-entered --gedcom TREE` names the facts that the tree doesn't have yet, and those on which two reports disagree.

Other checks: `archivist tree-check` finds probable errors in a tree. `archivist quote-check` compares quotations with the page you typed. `archivist same-facts OLD NEW` shows what a shortened or translated text added. `archivist readback FILE EXPORT --root PERSON` compares your tree with the one exported from a website, for this person and the ancestors, and names what is wrong before what is missing. Without `--root` it compares everybody. `archivist traps` knows wrong catalog codes.

A finding shows a conflict, not which side is wrong. A clean run is no proof.

To change a tree, save the new version beside the old one and run `archivist before write` with `--candidate FILE`. It names new errors and warnings, facts that lost their source, and another card of the name that still has the old date.
