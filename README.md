<div align="center">

<img src="assets/hero-banner.svg" alt="Archivist Harness: rules and local programs for family research with AI" width="100%">

<br><br>

[![CI](https://github.com/raydeoliveira/archivist-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/raydeoliveira/archivist-harness/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-494B2B.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B_Stdlib-8C5E1A.svg)](#install)
[![MCP](https://img.shields.io/badge/MCP-22_tools-8B372C.svg)](#for-developers)

**[Start here](START_HERE.md)** · **[For relatives of the Oliveira family](family/CONTINUE_THE_OLIVEIRA_TREE.md)** · **[Install](#install)** · **[Lessons from real mistakes](docs/LESSONS_FROM_REAL_MISTAKES.md)** · **[The family story](https://www.raymonddeoliveira.com/roots)**

</div>

# Family research with AI, without invented ancestors

AI models can read a parish book of 1720 that most of us can't. They also make up a missing grandmother without blinking.

This repository holds the rules, guides and small programs that came out of one real project: a family tree of nearly 8,000 people, mostly farmers between Coimbra and Aveiro in Portugal, 1570 to 1900. Months of research with several AI models went into it. So did a long list of mistakes, and nearly every rule here is one of them turned around.

It is free, runs on your own computer, and works with Claude, ChatGPT, Gemini, Cursor or no AI at all.

## Which door is yours?

| You are | Go to |
| --- | --- |
| a relative of Raymond de Oliveira, or someone with ancestors in Tocha, Cadima, Covões, Mira or Vilarinho do Bairro | [Continue the Oliveira tree](family/CONTINUE_THE_OLIVEIRA_TREE.md) · [em português](family/CONTINUAR_A_ARVORE_OLIVEIRA.md) · [中文](family/CONTINUE_THE_TREE_ZH.md) |
| researching your own family with an AI model | [Start here](START_HERE.md) |
| trying to read an old page | [Old handwriting, step by step](docs/HANDWRITING_STEP_BY_STEP.md) |
| fixing or uploading an online tree | [Publishing and correcting trees](docs/PUBLISHING_AND_CORRECTING_TREES.md) |
| an AI model that was given this link | [START_HERE.md](START_HERE.md), then [AGENTS.md](AGENTS.md) |
| a developer | [Install](#install) and [For developers](#for-developers) |

## What went wrong for us

- **Wrong mothers.** Of 83 wrong parent links, 50 were children placed with the other wife or husband of a parent who had married twice.
- **Confident dates.** A baptism of 1802 was read as 1810, with "94% confidence". The entries above and below it are both of August 1802.
- **Invented quotations.** In 23 of 39 passages that our tree quoted, some words are not on the page.
- **"Not in the book."** Of five weddings recorded as absent from a book, three were in it.
- **Clean checks.** One tree had no conflict left in its tests. The reading that followed changed 276 parent links.
- **A copy that forgot the parents.** The program that makes our public file left out everybody without a date. 629 people lost their parents that way, and every total looked fine.

[Lessons from real mistakes](docs/LESSONS_FROM_REAL_MISTAKES.md) has all of them, each with a check that would have caught it, and a table for the hardest question: is it the same person?

## The programs

They are small, they run offline, and they answer in words. Your notes, pictures and tree lie in one private folder, called the vault. This is what happens when an AI helper wants to join two people because the names match:

```text
$ archivist before link --person "Manuel Gomes, baptized 1743" --person "Manuel Gomes, groom 1768" --relation same-as
STOP: before link
- STOP: Facts are missing. Do not guess them. Look them up or ask.
...
Rules for this step:
1. Name and date never join two people. You need two more facts that agree: husband or
   wife, both parents, hamlet, by-name. Stop at the first fact that contradicts.
```

| Command | What it does |
| --- | --- |
| `archivist lessons --step read` | Prints the few rules that matter for the step in front of you. |
| `archivist before <step>` | Checks a risky step first: search, read, link, write or publish. It answers GO, STOP or ASK, with the reason. Publishing never gets GO. |
| `archivist task` | Reserves the pages you will read, so that two helpers don't do the same. Shows what came out and what was put off. |
| `archivist acts` | Keeps a list of all acts for each book and compares it with the tree: who fits, who is missing, and which "not found" is wrong. |
| `archivist held CODE PAGE` | Says whether the picture of a page is saved already, in the vault or in your other folders. |
| `archivist book CODE` | The card of a book: its years, the lost years, and which picture shows leaf 86. |
| `archivist tree-check FILE.ged` | Lists probable errors in a tree, worst first: children on the wrong marriage, two cards of one person that don't agree, copied dates, impossible ages, people who may be living. |
| `archivist not-entered --gedcom FILE.ged` | Names the facts that stand in your reports and not in the tree: dates, parents, husbands and wives. For that each report ends with a small table of its facts. |
| `archivist quote-check` | Names the quoted words that are not on the page you typed. |
| `archivist same-facts OLD NEW` | Names every name, number and date that a shortened or translated text added. |
| `archivist readback FILE.ged EXPORT.ged` | Compares your own tree with the one that you exported from a website, before you correct it there and after an upload. Wrong parents and wrong dates come first, then what is missing. With `--root PERSON` it compares only this person and the ancestors. |
| `archivist search` | Searches your notes, your tree and your empty searches, with or without accents, also in Chinese. |
| `archivist traps` | Knows archive codes that point to the wrong book. |

## What it can't do

It finds conflicts. It doesn't know which side of a conflict is wrong. In one real import, all tests together flagged 322 of 566 parent links that were later corrected, so 244 slipped through. Only the entries in the books show those.

It can't judge whether a source title gives away something private, and it can't see a hint that you gave a reader yourself. The numbers here come from one tree in one region. [What AI can't do here](docs/LIMITATIONS_AND_HUMAN_ESCALATION.md) says more.

## Install

You need Python 3.11 or newer, and nothing else. (Only `archivist crop`, which enlarges a piece of a page, needs the package Pillow.) The programs send nothing anywhere.

**Try it without installing** (with [uv](https://docs.astral.sh/uv/)):

```bash
uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist lessons --step search
uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist traps "MMV07"
```

**On a Mac with [Homebrew](https://brew.sh):**

```bash
brew install raydeoliveira/tap/archivist-harness
```

**Claude Code:**

```bash
claude mcp add archivist -e ARCHIVIST_VAULT="$PWD/vault" -- \
  uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist-mcp
```

<details>
<summary><b>Claude Desktop, Cursor, Antigravity, Codex (<code>mcpServers</code>)</b></summary>

```json
{
  "mcpServers": {
    "archivist": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/raydeoliveira/archivist-harness", "archivist-mcp"],
      "env": {
        "ARCHIVIST_VAULT": "/path/to/your/genealogy-vault"
      }
    }
  }
}
```

There is also a bundle for Claude Desktop (`.mcpb`) under [Releases](https://github.com/raydeoliveira/archivist-harness/releases), and a `Dockerfile`.

</details>

<details>
<summary><b>Only the rules, as a skill for your agent</b></summary>

```bash
npx skills add raydeoliveira/archivist-harness
```

</details>

<details>
<summary><b>A full copy, with a sample vault and the tests</b></summary>

```bash
git clone https://github.com/raydeoliveira/archivist-harness.git
cd archivist-harness
python3 archivist_harness/cli.py init --vault vault --demo
python3 archivist_harness/cli.py search 'Silva 1824' --vault vault
python3 archivist_harness/cli.py tree-check vault/sample_tree.ged
python3 -m unittest discover -s tests
```

On Windows, write `python` instead of `python3`.

</details>

**No programs at all?** Give any AI model this sentence:

> Read START_HERE.md in https://github.com/raydeoliveira/archivist-harness and follow it. Then ask me what I am looking for.

## Two ideas behind it

<table>
  <tr>
    <td width="50%" align="center">
      <img src="assets/two-frontier-freeze-loop.gif" alt="Two AI models read a faded name separately, disagree, and the passage is closed until a clearer record turns up" width="100%"><br>
      <sub><b>Two readers, then stop.</b> Two strong models read a doubtful word without seeing each other's answer. If they differ, both readings are kept and nobody asks again. A clearer record decides.</sub>
    </td>
    <td width="50%" align="center">
      <img src="assets/scout-gatekeeper-pipeline.gif" alt="A searching AI writes drafts, and a separate check stands before the family tree" width="100%"><br>
      <sub><b>Searching and changing are two jobs.</b> The one who searches writes a proposal. The tree changes only after a second look, one thing at a time, with a way back.</sub>
    </td>
  </tr>
</table>

<div align="center">
  <img src="assets/evidence-six-layers.png" alt="Six steps from a scan to the tree: scan, exact letters, plain name, person in the entry, same person, tree" width="90%">
</div>

## All guides

| Guide | What is in it |
| --- | --- |
| [START_HERE.md](START_HERE.md) | Ten rules, eight steps, seven forms, and when to stop. One page. |
| [AGENTS.md](AGENTS.md) | Thirty short rules for AI agents, and which guide to read for which job. |
| [Old handwriting, step by step](docs/HANDWRITING_STEP_BY_STEP.md) | 15 steps, and tables of Portuguese words, figures and short forms that look alike. |
| [When readings disagree](docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md) | How to ask for a second opinion, and what settles a dispute. |
| [Lessons from real mistakes](docs/LESSONS_FROM_REAL_MISTAKES.md) | The stories, the checks, "is it the same person?", and what to try when you are stuck. |
| [Evidence rules](docs/EVIDENCE_PROTOCOL.md) | Keeping what a page says apart from what you conclude. Empty searches. Living people. |
| [Checking a tree for mistakes](docs/CHECKING_A_TREE.md) | What the tree check finds, how often it was right, and odd facts that are true. |
| [Publishing and correcting trees](docs/PUBLISHING_AND_CORRECTING_TREES.md) | What each website does to an uploaded tree, and how to repair a mistake that is already online. |
| [Where to look](docs/REGIONAL_ARCHIVE_PLAYBOOKS.md) | Free archives for Portugal, China and Russia, immigrants, DNA. |
| [Which model for which job](docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md) | What small models do well, and the two jobs they shouldn't do. |
| [Test a model first](practice/README.md) | Three small made-up cases with real traps, and an answer key. |
| [What AI can't do here](docs/LIMITATIONS_AND_HUMAN_ESCALATION.md) | When to telephone your aunt instead. |
| [Prompts to copy](prompts/ORDERED_PROMPT_PLAYBOOK.md) | From the first day to the first upload. |
| [Automations](automations/README.md) | Templates for a nightly check and similar jobs. |

## For developers

Everything is Python's standard library. The same functions are available on the command line, as single scripts in `tools/`, and through a local MCP server on stdin and stdout.

<details>
<summary><b>MCP: 22 tools, 4 prompts, 4 resources</b></summary>

| Tool | Purpose |
| --- | --- |
| `archivist_lessons` | The rules for one step. |
| `archivist_before_step` | The check before search, read, link, write or publish. |
| `archivist_tree_check` | Probable errors in a GEDCOM file. |
| `archivist_readback` | Your tree against the one on a website: what is wrong there, what is missing. |
| `archivist_not_entered` | Facts that stand in the reports and not in the tree. |
| `archivist_quote_check` | Quotations against the typed page. |
| `archivist_same_facts` | What a shortened or translated text added. |
| `archivist_held` | Is the picture of this page saved already? |
| `archivist_book` | The card of a book: years, pictures, which leaf is where. |
| `archivist_acts` | The list of all acts of a book, compared with the tree. |
| `archivist_check_archive_traps` | Archive codes that point to the wrong book. |
| `archivist_audit_gedcom_text` | Broken links, dates that stand twice, circular ancestry, damaged characters, private text. |
| `archivist_get_playbook` | Reads one of the guides, or one section of it. |
| `archivist_init_vault` | Makes the folders. Never overwrites. |
| `archivist_vault_search` | Full-text search with accents folded and Chinese characters. |
| `archivist_task_lease` | Claim, checkpoint and release work, so that two agents don't do the same. Notes planned runs. |
| `archivist_steward_audit` | Health of the vault, a daily report, a self-test. |
| `archivist_classify_paleo_model` | Sorts a model name for the log of readings. |
| `archivist_paleo_preflight` | Is this passage closed for this reader? |
| `archivist_paleo_record_attempt` | Logs a reading and closes the passage after two families. |
| `archivist_paleo_blind_packet` | The question for a second reader, without the first answer. |
| `archivist_paleo_settle_or_unfreeze` | Closes a passage with another record, or opens it for a better picture. |

Prompts: `start-genealogy-session`, `exhaust-free-primary-archives`, `paleography-blind-second-opinion`, `stage-b-gedcom-gate`.
Resources: `archivist://config/archive-traps`, `archivist://docs/evidence-protocol`, `archivist://docs/regional-playbooks`, `archivist://docs/limitations-escalation`.

</details>

`archivist --describe --json` prints the whole interface for a machine. Exit codes: 0 done or GO, 1 problems found, 2 STOP or refused, 3 ASK a person.

## Privacy

No accounts, no telemetry, no network calls. The programs keep your tree on your computer. An AI model that runs online still sees whatever you let it read, so give it a copy without living people. The folder `vault/` and `*.ged` files don't belong in a public repository. This one names no living person except its author, and we would like to keep it that way: please leave them out of issues and pull requests too.

## Help and corrections

- You know a word that looks like another, a catalog code that points to the wrong book, or a mistake that belongs on the list? [Open an issue](https://github.com/raydeoliveira/archivist-harness/issues).
- Your ancestors come from the same villages? [Here is where the lines stop](family/OPEN_LINES.md).
- The tree and its stories live at [raymonddeoliveira.com/roots](https://www.raymonddeoliveira.com/roots). Raymond also writes [*The Rooted Vessel*](https://raymonddeoliveira.substack.com/).

MIT license. If it keeps an invented great-grandfather out of your tree, a star helps others find it.
