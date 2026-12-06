<div align="center">

<img src="assets/hero-banner.svg" alt="Archivist Harness — Zero-Dependency AI Genealogy CLI and Local Stdio MCP Server" width="100%">

<br><br>

[![CI](https://github.com/raydeoliveira/archivist-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/raydeoliveira/archivist-harness/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-494B2B.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B_Stdlib-8C5E1A.svg)](#install--connect-any-agent)
[![MCP Stdio](https://img.shields.io/badge/MCP-12_Tools_%C2%B7_4_Prompts_%C2%B7_4_Resources-8B372C.svg)](#mcp-tool-reference-12-tools)
[![Living Shield](https://img.shields.io/badge/Privacy-Living_Shield_Local_Only-2B241D.svg)](#100-free-mit--local-first-privacy)

**100% Free · MIT · Zero Dependencies · Works with Claude Code, Claude Desktop, Antigravity, Cursor, Codex & Gemini**

[Quickstart (60s)](#install--connect-any-agent) · [How It Works](#how-it-works-in-10-seconds) · [Why Not GEDCOM-Only MCPs?](#why-archivist-harness-vs-gedcom-only-mcps) · [Archive Playbooks](#included-playbooks-prompts--automations) · [Companion Essay](https://www.raymonddeoliveira.com/roots)

</div>

---

Asking a bare chatbot to research your family tree breaks down quickly. Without external guardrails, language models invent missing parents, oscillate guesses on 300-year-old handwriting, search wrong parish codes, copy stranger web trees into your family file, and fill your disk with gigabytes of duplicate image crops.

**Archivist Harness** packages the exact safeguards, paleographic freeze gates, byte-level GEDCOM firewalls, regional archive maps, and scheduled automation loops behind a **14,808-profile / 544-primary-cited-ancestor / 32,334-source** multilingual genealogy archive into a **drop-in CLI and local stdio MCP server**.

---

## How It Works in 10 Seconds

<table>
  <tr>
    <td width="50%" align="center">
      <img src="assets/two-frontier-freeze-loop.gif" alt="Two-AI Handwriting Freeze Gate animation" width="100%"><br>
      <sub><b>1. Two-AI Freeze Gate:</b> Zooms 3× cleanly, hides the first AI&apos;s guess before asking a second company, automatically freezes ties instead of re-guessing blurry ink, and settles only via a clearer external record.</sub>
    </td>
    <td width="50%" align="center">
      <img src="assets/scout-gatekeeper-pipeline.gif" alt="Explorer AI to Drafts to Safety Gate animation" width="100%"><br>
      <sub><b>2. Explorer → Drafts → Safety Gate:</b> Checks past empty searches and mislabeled archive codes first, keeps drafts separate from your master tree behind age, privacy, and tiny Undo checks, and prints a clean morning brief.</sub>
    </td>
  </tr>
</table>

---

## Install & Connect Any Agent

Pick whichever surface fits your workflow — nothing phones home, and zero `pip` packages are needed beyond Python 3.11+.

### Claude Code (One Command via `uvx`)

```bash
claude mcp add archivist -e ARCHIVIST_VAULT="$PWD/vault" -- \
  uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist-mcp
```

### Other MCP Clients, CLI, & Skills

<details>
<summary><b>Claude Desktop · Cursor · Antigravity · Codex (<code>mcpServers</code> JSON)</b></summary>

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

Or download the one-click `.mcpb` Desktop Bundle from **[Releases](https://github.com/raydeoliveira/archivist-harness/releases)**, inspect the repo via `glama.json` / `server.json`, or run the included `Dockerfile`.

</details>

<details>
<summary><b>Zero-Clone CLI (<code>uvx</code>) &amp; Skills Install (<code>npx skills add</code>)</b></summary>

```bash
# Inspect full machine-readable CLI & MCP schema
uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist --describe --json

# Check an archive code for known catalog indexing traps
uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist traps "MMV07"

# Install agent rules into .claude / .cursor / .codex / Antigravity
npx skills add raydeoliveira/archivist-harness
```

</details>

<details>
<summary><b>Full GitHub Template Checkout (Vault Demo + Self-Eval + Regression Suite)</b></summary>

```bash
git clone https://github.com/raydeoliveira/archivist-harness.git
cd archivist-harness

# 1. Initialize a clean local vault with synthetic multi-script demo records
python3 -m archivist_harness.cli init --vault vault --demo

# 2. Search across Portuguese/Russian/Chinese records + catch misindexed archive codes
python3 -m archivist_harness.cli search 'Ferreira 1808 Covoes' --vault vault
python3 -m archivist_harness.cli search 'MMV07' --vault vault

# 3. Run full self-eval, nightly audit, and unit + MCP protocol tests
python3 tools/steward.py eval
python3 tools/steward.py dream --vault vault
python3 -m unittest discover -s tests -v
```

</details>

---

## Why Chatbots Hallucinate Ancestors (6-Layer Evidence Model)

<div align="center">
  <img src="assets/evidence-six-layers.png" alt="Six-layer evidence staircase stopping LLM hallucination shortcuts" width="96%">
</div>

A raw chat session jumps straight from a noisy pixel crop or web snippet to writing a grandparent edge (**Layer 1 → Layer 6**). Archivist Harness keeps every intermediate layer inspectable and separate: exact pixel `SHA-256`, diplomatic characters with `[uncertain]` brackets, normalized translation, event participant vs. namesake separation, cross-document profile link, and Stage B verified GEDCOM integration.

---

## Measured Gains Over Raw Chatting

<div align="center">
  <img src="assets/harness-before-after-gains.png" alt="Empirical December 2026 harness evaluation scorecard showing 35% to 90% Hit@1 and 99.77 composite score" width="96%">
</div>

- **Cheaper models become genuinely useful:** Guardrails offload catalog traps, negative search deduplication, `3x` crop budgeting, and byte-level GEDCOM safety checks into deterministic Python so fast models (`Flash`, `Haiku`, `Mini`, local weights) run ~80% of daily triage cleanly while Tier-1 vision flagships step in only for blind second-opinion reads. Read **[Model Routing & Getting Top Results on Cheaper Models](docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md)**.

---

## Why Archivist Harness vs. GEDCOM-Only MCPs

Existing genealogy MCP servers (`GedcomMCP`, `mcp-server-ancestry`, `genealogy-mcp`, `@eacpartners/genealogy-mcp`) focus on reading nodes or querying secondary trees. **Archivist Harness** pairs orthogonally beside them to stop the four failure modes that corrupt serious family archives:

| Failure Mode | Typical Genealogy MCP / Chat Prompt | Archivist Harness Governance Layer |
| --- | --- | --- |
| **Paleographic flip-flopping** | Re-prompts the same faded scan endlessly with cheaper models, oscillating guesses | **Two-Frontier Freeze Gate:** 1 blind read per Tier-1 family per pixel `SHA-256`, `3x` CLAHE crops in `/tmp/`, zero-leak blind packets, auto-freeze on disagreement |
| **Silent GEDCOM & UTF-8 corruption** | Overwrites `.ged` files blindly or leaks living PII / splits multi-byte characters | **Stage B Firewall:** reciprocal `FAMC`/`FAMS`/`CHIL` checks, cycle checks, raw-byte **UTF-8 `CONC` split detection**, Living Shield public check, and 3–8 KiB `.ged.patch.gz` undo diffs |
| **Catalog typos & script mismatch** | Searches misindexed codes (`MMV07`) or misses Chinese characters and accents | **CJK + Latin FTS5 & Trap Oracle:** CJK 1–4 char n-grams, Latin accent folding, tier weighting, and built-in traps (`MMV07 -> MMV05`, `PAND04 -> PAND05`, `Chr 15q11-q13`) |
| **Agent races & storage bloat** | Concurrent agents overwrite shared files or store 70 GB of `.before` backups | **`O_EXCL` Leases & Dream Steward:** thread/PID resource locks, negative-search logs, `< 1 KB` crop recipes, and automated hygiene evals |

---

## Global Archive Strategy & 2-Month Prompt Autopsy

<table>
  <tr>
    <td width="50%" align="center">
      <img src="assets/diag-three-corridors-archive-map.png" alt="Free primary portals across Lusophone, Sinophone, Slavic, and commercial genealogy corridors" width="100%"><br>
      <sub><b>Primary Portals First:</b> Direct national church folios, <i>zupu</i> catalogs, metric books, and NARA exclusion files before paid user-tree noise.</sub>
    </td>
    <td width="50%" align="center">
      <img src="assets/diag-prompt-autopsy-matrix.png" alt="Six prompt patterns that broke brick walls versus six token traps" width="100%"><br>
      <sub><b>Empirical Prompt Audit:</b> Distilled from 40 human conversations + 42 scheduled cron runs across Portuguese, Russian, and Chinese records.</sub>
    </td>
  </tr>
</table>

---

## 100% Free, MIT, & Local-First Privacy

- **Zero accounts, zero paywalls, zero telemetry, zero outbound network calls:** Everything in `archivist` and `archivist-mcp` runs offline on your local disk using Python 3.11+ stdlib (`0` required pip dependencies).
- **Why local stdio instead of a hosted cloud endpoint?** Real genealogy vaults contain living relatives' personal records alongside private parish images. Keep your family file on your own machine — **star this repo**, fork it, and open a PR to add your regional parish catalog traps to [`config/archive_traps.json`](config/archive_traps.json).

---

## MCP Tool Reference (`12` Tools)

| Tool | Scope | Purpose |
| --- | --- | --- |
| `archivist_check_archive_traps` | Stateless | Catch verified catalog typos (`MMV07 -> MMV05`, `MMV13 -> MMV11`, `PAND04 -> PAND05`, `RGM/C/0016/368914 -> liv. 6`, `Chr 15q11-q13`). |
| `archivist_classify_paleo_model` | Stateless | Classify model string into canonical family and `tier_1_sota_paleography` vs. sub-frontier. |
| `archivist_audit_gedcom_text` | Stateless | Validate pointers, `FAMC`/`FAMS`/`CHIL` reciprocity, cycles, UTF-8 `CONC` splits, and Living Shield PII. |
| `archivist_get_playbook` | Stateless | Read bundled evidence, paleography, routing, regional archive, escalation, or ordered prompt guides. |
| `archivist_init_vault` | Vault | Non-destructively initialize vault layout (optional `demo: true`). |
| `archivist_vault_search` | Vault | SQLite FTS5 Latin accent-folded + CJK n-gram search with automatic trap warnings. |
| `archivist_paleo_preflight` | Freeze Gate | Enforce `1` pass per Tier-1 model family per pixel `SHA-256` before vision reads. |
| `archivist_paleo_record_attempt` | Freeze Gate | Log `3x` CLAHE attempt; auto-freezes span if two Tier-1 families disagree. |
| `archivist_paleo_blind_packet` | Freeze Gate | Strip first-family guesses & confidences to build an uncontaminated second-opinion prompt. |
| `archivist_paleo_settle_or_unfreeze` | Freeze Gate | Settle spans via 5 anchor classes (`Class_H`, `Class_G_I`, `Class_F`, `Class_K`, `Class_E_Geom`) or 3 legal gates. |
| `archivist_task_lease` | Concurrency | `status`, `claim`, `checkpoint`, `release`, or `reconcile` `O_EXCL` agent locks. |
| `archivist_steward_audit` | Maintenance | Run nightly vault `audit`, `dream` report, or synthetic retrieval `eval`. |

- **MCP Prompts (`4`):** `start-genealogy-session`, `exhaust-free-primary-archives`, `paleography-blind-second-opinion`, `stage-b-gedcom-gate`
- **MCP Resources (`4`):** `archivist://config/archive-traps`, `archivist://docs/evidence-protocol`, `archivist://docs/regional-playbooks`, `archivist://docs/limitations-escalation`

---

## Included Playbooks, Prompts & Automations

| Resource | What It Gives You & Your AI Agent |
| --- | --- |
| [`AGENTS.md`](AGENTS.md), [`SKILL.md`](SKILL.md) & [`llms.txt`](llms.txt) | Drop-in agent & MCP discovery (`Claude Code`, `Claude Desktop`, `Codex`, `Gemini CLI`, `Antigravity`, `Cursor`). |
| [`docs/REGIONAL_ARCHIVE_PLAYBOOKS.md`](docs/REGIONAL_ARCHIVE_PLAYBOOKS.md) | **Portugal/Lusophone (+ W. Europe)**, **China/Sinophone (+ E. Asian diaspora)**, **Russia/Post-Soviet (+ Slavic/E. Europe)**, **Universal Immigrant & DNA Triangulation**, plus an honest **commercial sites ranking (including a paid MyHeritage Complete audit)**. |
| [`docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md`](docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md) | The `3x` paleography recipe (`full spread -> high-DPI CLAHE crop -> same-scribe exemplars -> literal vs. normalized`) plus the `schema_version: 2` freeze rules. |
| [`docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md`](docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md) | Token-efficiency guide comparing `Orchestrator Gemini 4 Neon Extra High`, blind cross-family flagships (`Claude Opus`, `GPT`), and low-cost budget models. |
| [`docs/LIMITATIONS_AND_HUMAN_ESCALATION.md`](docs/LIMITATIONS_AND_HUMAN_ESCALATION.md) | Decision boundary separating what online AI solves at `$0` from when you must phone an elder, request a diocesan box, pay a fee, or hire an onsite archivist. |
| [`prompts/ORDERED_PROMPT_PLAYBOOK.md`](prompts/ORDERED_PROMPT_PLAYBOOK.md) | Day-1-to-Month-3 ordered prompt curriculum derived from two real months of research logs. |
| [`automations/`](automations/README.md) | Scheduled **Antigravity sidecars** & cron templates (`4x/day` Scout, `3:00 AM` Integrator & Dream Steward, `9:30 AM` Multilingual Correspondence Patrol, Weekly Compaction). |
| [`docs/EVIDENCE_PROTOCOL.md`](docs/EVIDENCE_PROTOCOL.md) | Six-layer proof standard (`Pixels -> Literal -> Normalized -> Event -> Identity -> Link`) and **Living Shield** rules. |

---

## Companion Writings & Author

- **Live Pedigree Essay:** [raymonddeoliveira.com/roots](https://www.raymonddeoliveira.com/roots) — *The Eyes of Ten Thousand Ancestors*
- **Narrative Substack (*The Rooted Vessel*):** 30 Sundays of archival storytelling across Portugal, southern China, and Russia alongside daily ancestral habits
- **Technical Substack (*The Archivist's Harness*):** 6 companion dispatches on prompt autopsies, `3x` paleography, overnight sidecar loops, and agent harness engineering

If this repository saves your research hours or stops an AI agent from inventing a great-grandfather, **star the repo**, **connect it via `uvx` MCP**, and open a PR adding your parish's indexing traps to [`config/archive_traps.json`](config/archive_traps.json)!
