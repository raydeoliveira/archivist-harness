# Archivist Harness

**An open-source, zero-dependency Python 3 CLI, local stdio MCP server, and regional archive playbook for building an evidence-first AI genealogy lab.**

> **Install via `uvx`:** `uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist-mcp` · **Claude Code:** `claude mcp add archivist -- uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist-mcp` · **Skill:** `npx skills add raydeoliveira/archivist-harness` · **Companion Essay:** [raymonddeoliveira.com/roots](https://www.raymonddeoliveira.com/roots)

[![CI](https://github.com/raydeoliveira/archivist-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/raydeoliveira/archivist-harness/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B_Stdlib-green.svg)](#quickstart-cli--mcp)
[![MCP Stdio](https://img.shields.io/badge/MCP-12_Tools_%C2%B7_Stdio-purple.svg)](#connect-any-ai-agent-via-mcp)
[![Living Shield](https://img.shields.io/badge/Privacy-Living_Shield-orange.svg)](docs/EVIDENCE_PROTOCOL.md)

Asking a bare chatbot to research your family tree breaks down quickly. Without external rules, models invent missing parents, misread 300-year-old ink, re-run dead searches, mix stranger web trees into your family file, and fill your hard drive with duplicate image crops.

**Archivist Harness** packages the exact safeguards, paleographic freeze gates, GEDCOM safety firewalls, regional archive maps, and automation loops behind a **14,808-profile / 544-primary-cited-ancestor / 32,334-source** multilingual genealogy archive into a **100% free, MIT-licensed CLI & local stdio MCP server** for **Claude Code**, **Claude Desktop**, **Antigravity**, **Cursor**, **Codex**, **Gemini CLI**, or local models.

---

## Why Archivist Harness vs. GEDCOM-Only MCP Servers

Existing genealogy MCP servers (`GedcomMCP`, `mcp-server-ancestry`, `genealogy-mcp`, `@eacpartners/genealogy-mcp`) focus on reading nodes in a GEDCOM file or querying web trees. **Archivist Harness** is orthogonal — pair it alongside any browser or tree tool to eliminate the four silent failure modes that ruin AI family history:

| Failure Mode | Typical Genealogy MCP / Prompt | Archivist Harness Narrow Wedge |
| --- | --- | --- |
| **Paleographic flip-flopping** | Re-prompts the same faded scan endlessly with cheaper models, oscillating guesses | **Two-Frontier Freeze Gate (`paleographic_freeze.py`)**: 1 pass per Tier-1 family per pixel SHA-256, `3x` CLAHE crops in `/tmp/`, zero-leak blind packets, auto-freeze after disagreement |
| **Silent GEDCOM corruption & leaks** | Overwrites `.ged` files blindly or misses broken links & living PII | **Stage B Firewall (`gedcom_history.py`)**: reciprocal `FAMC`/`FAMS`/`CHIL` checks, cycle checks, raw-byte **UTF-8 `CONC` split detection**, Living Shield public gate, and `3–8 KiB` bit-exact `.ged.patch.gz` undo diffs |
| **Catalog typos & script drift** | Misreads `MMV07` or skips Chinese characters & Portuguese accents | **Hybrid FTS5 + Trap Oracle (`vault_index.py` + `archive_traps.json`)**: CJK 1–4 char n-grams + accent folding + built-in trap warnings (`MMV07 -> MMV05`, `PAND04 -> PAND05`, `Chr 15q11-q13`) |
| **Multi-agent races & clutter** | Two agents overwrite the same file or duplicate 70 GB of `.before` trees | **`O_EXCL` Leases & Dream Steward (`research_tasks.py` + `steward.py`)**: resource-locked leases, negative-search logs, `< 1 KB` crop recipes, overnight audits |

---

## 100% Free, MIT, & Local-First Privacy

- **Zero accounts, zero paywalls, zero outbound network calls:** Everything in the CLI and MCP server runs locally against your files using pure Python 3.11+ stdlib (`0` required packages).
- **Why local stdio instead of a paid cloud API?** Private genealogy vaults contain sensitive records of living relatives alongside gigabytes of parish images. Keep your family file on your own disk — star the repo, fork it, and PR your regional parish traps into [`config/archive_traps.json`](config/archive_traps.json).

---

## Connect Any AI Agent via MCP

### Claude Code (One Command via `uvx`)

```bash
claude mcp add archivist -e ARCHIVIST_VAULT="$PWD/vault" -- \
  uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist-mcp
```

### Claude Desktop, Cursor, Antigravity, or Codex (`mcpServers` JSON)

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

Or install the `.mcpb` desktop bundle from **[Releases](https://github.com/raydeoliveira/archivist-harness/releases)**, install the skill directly via `npx skills add raydeoliveira/archivist-harness`, inspect capabilities with `archivist --describe --json`, or build the included `Dockerfile` (`glama.json` + `server.json` ready).

### Exposed MCP Surface (`12` Tools, `4` Prompts, `4` Resources)

| Tool | Category | What It Does |
| --- | --- | --- |
| `archivist_check_archive_traps` | Stateless | Catch catalog indexing traps (`MMV07 -> MMV05`, `MMV13 -> MMV11`, `PAND04 -> PAND05`, `RGM/C/0016/368914 -> liv. 6`, `Chr 15q11-q13`). |
| `archivist_classify_paleo_model` | Stateless | Classify model ID into canonical family & paleography tier (`tier_1_sota_paleography` vs. sub-frontier). |
| `archivist_audit_gedcom_text` | Stateless | Inline GEDCOM pointer, cycle, raw UTF-8 `CONC` byte-split, and Living Shield PII audit. |
| `archivist_get_playbook` | Stateless | Retrieve evidence, `3x` paleography, routing, regional archive, or escalation markdown guides. |
| `archivist_init_vault` | Vault | Non-destructively initialize vault layout (optional `demo: true`). |
| `archivist_vault_search` | Vault | SQLite FTS5 Latin accent-folded + CJK n-gram search with automatic trap warnings. |
| `archivist_paleo_preflight` | Freeze Gate | Check eligibility before rereading disputed ink (`1` pass/family/SHA-256). |
| `archivist_paleo_record_attempt` | Freeze Gate | Log `3x` CLAHE reading; auto-freezes on 2 disagreeing Tier-1 families. |
| `archivist_paleo_blind_packet` | Freeze Gate | Generate sanitized second-opinion prompt hiding first-family guesses & confidences. |
| `archivist_paleo_settle_or_unfreeze` | Freeze Gate | Settle via 5 anchor classes or legally unfreeze via 3 explicit gates. |
| `archivist_task_lease` | Coordination | `status`, `claim`, `checkpoint`, `release`, or `reconcile` `O_EXCL` task leases. |
| `archivist_steward_audit` | Maintenance | Run nightly vault `audit`, `dream` brief, or synthetic retrieval `eval`. |

- **MCP Prompts:** `start-genealogy-session`, `exhaust-free-primary-archives`, `paleography-blind-second-opinion`, `stage-b-gedcom-gate`
- **MCP Resources:** `archivist://config/archive-traps`, `archivist://docs/evidence-protocol`, `archivist://docs/regional-playbooks`, `archivist://docs/limitations-escalation`

---

## Proven Gains Over Raw Chatting

Extracted from recursive harness upgrades on the reference *Family Heritage* archive (Dec 2026):

| Metric | Before Harness | After Harness |
| --- | --- | --- |
| First-hit archival lookup accuracy (`Hit@1`, 40 queries) | `35.0%` (`14/40`) | **`90.0%` (`36/40`)**, `Hit@3 = 100%` |
| Mean Reciprocal Rank (`MRR`) | `0.5642` | **`0.9458`** |
| Multi-pillar harness evaluation score | Baseline clutter (`73.26 GB`, `2.45x` bloat) | **`99.77 / 100`** (`-60.8%` cold-start context) |
| Master GEDCOM rollback history size | ~14 MiB full `.before` copies | **`3–8 KiB` bit-exact `.ged.patch.gz`** (`>99%` smaller) |
| Parallel agent lock loss & zombie tasks | `98` collisions, `54` zombie leases | **`40/40` thread contention pass (`0` lost)** |
| Paleographic "model roulette" ink loops | Infinite rereads on ambiguous ink | **Frozen cleanly after 2 frontier passes (`377` spans)** |

---

## Quickstart (CLI & Source Checkout)

```bash
# Run directly via uvx (no clone needed)
uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist --describe --json
uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist traps "MMV07"

# Or clone as a full research template + cron automations + playbooks
git clone https://github.com/raydeoliveira/archivist-harness.git
cd archivist-harness

# 1. Initialize a clean local vault with synthetic multi-script demo records
python3 -m archivist_harness.cli init --vault vault --demo

# 2. Search across Portuguese/Russian/Chinese records + catch misindexed archive codes
python3 -m archivist_harness.cli search 'Ferreira 1808 Covoes' --vault vault
python3 -m archivist_harness.cli search 'MMV07' --vault vault

# 3. Inspect paleography freeze state & test anti-dilution gate (blocks sub-frontier Flash/HTR)
python3 tools/paleographic_freeze.py summary --vault vault
python3 tools/paleographic_freeze.py check --vault vault --span-id SPAN-DEMO-01 \
  --image-sha256 aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa \
  --model 'Gemini 3.8 Flash' --strict-preflight || echo "Blocked as expected"

# 4. Run full self-eval, nightly audit, and unit + MCP regression tests
python3 tools/steward.py eval
python3 tools/steward.py dream --vault vault
python3 -m unittest discover -s tests -v
```

---

## Why This Harness Helps Cheaper Models Most

Frontier orchestrators (such as **Orchestrator Gemini 4 Neon Extra High**) shine at multi-language archive navigation and deep reasoning, but **most people cannot afford flagship reasoning on every step**.

This harness replaces expensive prompt guesswork with **deterministic Python guardrails** so budget models (`Flash`, `Haiku`, `Sonnet`, `GPT-4o-mini`, `DeepSeek`, local weights) handle **80% of daily chores reliably**, while flagship models step in **only where vision and cross-script judgment truly count**. Read **[Model Routing and Getting Top Results on Cheaper Models](docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md)**.

---

## Architecture: Scout, Gatekeeper & Freeze Loop

```mermaid
flowchart LR
    U[User Gap / Fan Chart] --> S[Stage A Scout\nBudget or Flagship Model]
    S -->|"Query FTS5 + Negative Log"| IDX[vault_index.py\n+ archive_traps.json]
    S -->|"Unclear ink?"| CROP[paleo_crop.py\n3x CLAHE in /tmp]
    CROP --> GATE{paleographic_freeze.py\n1 pass / Tier-1 family}
    GATE -->|"Eligible"| READ[3x Paleography Read]
    GATE -->|"2 families disagree"| FROZEN[Frozen Span\nPivot to External Anchor]
    S -->|"Findings Markdown + Source SHA"| GK[Stage B Gatekeeper\nresearch_tasks.py lease]
    GK --> FW[gedcom_history.py\nstage-b-preflight + .ged.patch.gz]
    FW -->|"Clean"| MASTER[(Canonical Vault\nGEDCOM + Claims)]
    SW[steward.py\naudit / dream] --> MASTER
```

---

## Included Playbooks, Prompts & Automations

| Resource | What It Gives You & Your AI Agent |
| --- | --- |
| [`AGENTS.md`](AGENTS.md), [`SKILL.md`](SKILL.md) & [`llms.txt`](llms.txt) | Drop-in agent & MCP discovery (`Claude Code`, `Claude Desktop`, `Codex`, `Gemini CLI`, `Antigravity`, `Cursor`). |
| [`docs/REGIONAL_ARCHIVE_PLAYBOOKS.md`](docs/REGIONAL_ARCHIVE_PLAYBOOKS.md) | **Portugal/Lusophone (+ W. Europe)**, **China/Sinophone (+ E. Asian diaspora)**, **Russia/Post-Soviet (+ Slavic/E. Europe)**, **Universal Immigrant & DNA Triangulation**, plus an honest **commercial sites ranking (including a paid MyHeritage Complete audit)** & **Kinroll** backup lesson. |
| [`docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md`](docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md) | The `3x` paleography recipe (`full spread -> high-DPI CLAHE crop -> same-scribe exemplars -> literal vs. normalized`) plus the `schema_version: 2` freeze policy, 5 solid-catching anchor classes, and 3 unfreeze gates. |
| [`docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md`](docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md) | Token-efficiency guide comparing `Orchestrator Gemini 4 Neon Extra High`, blind cross-family flagships (`Claude Opus`, `GPT`), and low-cost budget models. |
| [`docs/LIMITATIONS_AND_HUMAN_ESCALATION.md`](docs/LIMITATIONS_AND_HUMAN_ESCALATION.md) | Exact decision table separating what online AI solves at `$0` vs. when you **must** phone an elder, email an archivist, pay a fee, or hire boots on the ground. |
| [`prompts/ORDERED_PROMPT_PLAYBOOK.md`](prompts/ORDERED_PROMPT_PLAYBOOK.md) | Day-1-to-Month-3 copy-paste prompt curriculum + the empirical audit of **6 prompt patterns that broke brick walls vs. 6 token traps** across two real months of logs. |
| [`automations/`](automations/README.md) | Scheduled **Antigravity sidecars** & companion cron templates (`4x/day` bounded Scout, `3:00 AM` Integrator & Dream Steward, `9:30 AM` Multilingual Correspondence Patrol, Sunday Memory Compaction & First-Sunday Frontier Check). |
| [`docs/EVIDENCE_PROTOCOL.md`](docs/EVIDENCE_PROTOCOL.md) | Six-layer BCG-inspired proof model (`Source -> Literal Reading -> Event-Person -> Identity -> Relationship -> Conclusion`) and **Living Shield** privacy rules. |

---

## Companion Writings & Author

- **Live Pedigree Overview & Notes:** [raymonddeoliveira.com/roots](https://www.raymonddeoliveira.com/roots)
- **Narrative Substack Series:** *The Rooted Vessel: Come Do Genealogy With Me* (Sundays — stories across Portugal, southern China, and Russia, DNA geometry, ranked archives, and human bridges)
- **Technical Substack Companion Stack:** *The Archivist's Harness: Building an AI Genealogy Lab* (Thursdays — prompt autopsies, `3x` paleography, overnight sidecar loops, and the story behind this codebase)

If this repository saves your research hours or keeps an AI agent from inventing a great-grandfather, **star the repo**, **connect it over MCP**, and customize [`config/archive_traps.json`](config/archive_traps.json) for your own ancestral parishes!
