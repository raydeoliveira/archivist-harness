---
name: archivist-harness
description: Research a family tree with AI without inventing ancestors. Use for genealogy, old parish registers, difficult handwriting (paleography), GEDCOM files, Ancestry, MyHeritage, Geneanet or FamilySearch trees, and checking whether two records are the same person. Local command line program and MCP server, no accounts, no dependencies.
---

# Archivist Harness

Rules and programs that stop the usual mistakes in family research with AI. Free, MIT license, Python 3.11 or newer, no other packages, no network calls. Version `0.2.0`.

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

As an MCP server (`16` tools, `4` prompts, `4` resources):

```bash
uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist-mcp
```

## Before each risky step

| Step | Command | What it asks |
| --- | --- | --- |
| Search | `archivist before search` | Has this book been searched, or is somebody at it now? |
| Read | `archivist before read` | Is this passage closed? |
| Link | `archivist before link` | Is there enough to join these two people? |
| Write | `archivist before write` | Do you hold the lease, and is the file still the version you read? |
| Publish | `archivist before publish` | Living people, private text, source titles. |

Exit code 0 means go on, 2 means stop, 3 means ask a person. `archivist before <step> --help` lists what it needs.

Other checks: `archivist tree-check` finds probable errors in a tree. `archivist quote-check` compares quotations with the page you typed. `archivist traps` knows wrong catalog codes.

A finding shows a conflict, not which side is wrong. A clean run is no proof.
