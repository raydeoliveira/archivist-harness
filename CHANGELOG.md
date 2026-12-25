# Changelog

## Not released yet

- Eight new rules in `config/lessons.json`, now 51. They come from a day of correcting three online trees: claims that live on in captions, second cards that are second people, sites that say "too many requests", saves that hang, waiting lists that grow old, pages that haven't loaded, counts that miss people, and years written in words.
- `family/OPEN_LINES.md` and `open_lines.csv` are new. They now list 255 people. Parents were found for about 25 people of the old list, and their own parents are the next open question.
- The guides for relatives name the parents of Marcelina Francisca, who were found in the wedding entry of 21 November 1729.

## 0.2.0

This version turns the mistakes of two months into rules and programs.

New programs:

- `archivist before search|read|link|write|publish` checks a risky step first and answers GO, STOP or ASK. Publishing never gets GO.
- `archivist lessons --step STEP` prints the few rules that matter for one kind of work. There are 43 of them in `config/lessons.json`, each with what went wrong and how to check.
- `archivist tree-check FILE.ged` finds probable errors: children on the wrong marriage, dates copied between relatives, impossible ages, duplicates, people who may be living.
- `archivist quote-check` compares quotations with the text typed from the page.
- The MCP server has 16 tools instead of 12.

New guides:

- `START_HERE.md`: one page for a newcomer or a small model.
- `docs/HANDWRITING_STEP_BY_STEP.md`: 15 steps, and tables of words that look alike.
- `docs/LESSONS_FROM_REAL_MISTAKES.md`: the stories, a table for "is it the same person?", and what to try when you are stuck.
- `docs/PUBLISHING_AND_CORRECTING_TREES.md`: what nine websites did to our file.
- `practice/`: two small test cases with an answer key, for trying out a model before you trust it.
- `family/`: how relatives can continue the Oliveira tree, in English, Portuguese and Chinese, with a list of 243 people whose parents are missing.

Corrected, because our own logs contradicted it:

- Two readers who agree about one picture are one witness. A passage they agree on is now `agreed_not_settled`. Before, it counted as settled.
- The strongest or newest model is no longer the default winner of a disagreement.
- Start with a plain gray crop. Strong local contrast is one try for pale ink, not the first step.
- "Never search a dead book twice" is gone. A search for other names or at a larger size is a new search. Three of five weddings recorded as absent were in the book.
- Percentages for confidence are replaced by words.
- Chronology checks no longer claim to be complete. In one import they flagged 322 of 566 wrong parent links.
- The figures "35% to 90%" and "about 85%", and three pictures that repeated them or gave outdated advice, are removed.

Safer files: a cut-off read of a file in a cloud folder is noticed before anything is written back, writes check the expected hash, and leases have a token.

## 0.1.1

- Scrubbed personal genealogy references across demo vaults, docs, tests, and shared visual assets while keeping neutral synthetic fixtures (`Silva / Costa`, `Sokolov`, `Chen`).
- Redesigned diagrams for instant plain-English readability and slowed animated GIF dwell pacing (5.5–7.5s per frame).

## 0.1.0

- First installable release (`archivist` unified CLI + `archivist-mcp` zero-dependency stdio MCP server).
- Exposed 12 MCP tools, 4 workflow prompts, and 4 bundled archival/protocol resources with pure Python 3.11+ stdlib (`0` required runtime dependencies).
- Packaged `pyproject.toml`, `Dockerfile` + `glama.json` (Glama inspection support), `server.json` (Official MCP Registry manifest), `SKILL.md`, `llms.txt`, `.mcpb` desktop bundle, Homebrew formula, and GitHub Actions CI.
- Retained 100% compatibility with standalone `python3 tools/*.py` template usage.
