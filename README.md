# Archivist Harness

**An open-source, zero-dependency Python 3 harness and regional archive playbook for building an evidence-first AI genealogy lab.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B_Stdlib-green.svg)](#quickstart-60-seconds)
[![Living Shield](https://img.shields.io/badge/Privacy-Living_Shield-orange.svg)](docs/EVIDENCE_PROTOCOL.md)

Asking a bare chatbot to research your family tree breaks down quickly. Without external rules, models invent missing parents, misread 300-year-old ink, re-run dead searches, mix stranger web trees into your family file, and fill your hard drive with duplicate image crops.

**Archivist Harness** turns the exact lessons, paleographic safeguards, regional archive maps, and automation loops behind a **14,808-profile / 544-primary-cited-ancestor / 32,334-source** multilingual genealogy archive into a drop-in local toolkit for your AI agent (**Antigravity**, **Claude Code**, **Codex**, **Gemini CLI**, **Cursor**, or local models).

> Star this repo, clone it locally, and point your AI assistant at [`AGENTS.md`](AGENTS.md). It needs zero third-party pip packages for its core CLI and runs completely on your own disk.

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

## Quickstart (60 Seconds)

```bash
git clone https://github.com/raydeoliveira/archivist-harness.git
cd archivist-harness

# 1. Initialize a clean local vault with synthetic multi-script demo records
python3 tools/init_vault.py --dir vault --demo

# 2. Search across Portuguese/Russian/Chinese records + catch misindexed archive codes
python3 tools/vault_index.py search 'Ferreira 1808 Covoes' --vault vault
python3 tools/vault_index.py search 'MMV07' --vault vault

# 3. Inspect paleography freeze state & test anti-dilution gate (blocks sub-frontier Flash/HTR)
python3 tools/paleographic_freeze.py summary --vault vault
python3 tools/paleographic_freeze.py check --vault vault --span-id SPAN-DEMO-01 \
  --image-sha256 aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa \
  --model 'Gemini 3.8 Flash' --strict-preflight || echo "Blocked as expected"

# 4. Run full self-eval, nightly audit, and unit tests
python3 tools/steward.py eval
python3 tools/steward.py dream --vault vault
python3 -m unittest discover -s tests -v
```

---

## Why This Harness Helps Cheaper Models Most

Frontier orchestrators (such as **Orchestrator Gemini 4 Neon Extra High**) shine at multi-language archive navigation and deep reasoning, but **most people cannot afford flagship reasoning on every step**.

This harness replaces expensive prompt guesswork with **deterministic Python guardrails** so budget models (`Flash`, `Haiku`, `Sonnet`, `GPT-4o-mini`, `DeepSeek`, local weights) handle **80% of daily chores reliably**, while flagship models step in **only where vision and cross-script judgment truly count**:

- **Local SQLite FTS5 Search (`tools/vault_index.py`)** stops budget models from loading megabyte JSON/Markdown dumps or re-opening dead leads.
- **Built-in Archive Trap Warnings (`config/archive_traps.json`)** catch misindexed catalog codes automatically before any agent searches the wrong village book.
- **Sub-Frontier Anti-Dilution (`tools/paleographic_freeze.py`)** lets budget models run intake and catalog triage while strictly reserving disputed ink adjudication for `<= 1` blind pass per Tier-1 frontier model family.
- **Stage B GEDCOM Firewall (`tools/gedcom_history.py`)** catches broken pointers, ancestry cycles, UTF-8 `CONC` splits, and living-person privacy leaks *before* a tree edit can stick.

Read **[Model Routing and Getting Top Results on Cheaper Models](docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md)**.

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
| [`AGENTS.md`](AGENTS.md) & [`skills/archivist-harness/SKILL.md`](skills/archivist-harness/SKILL.md) | Drop-in agent bootstrap (`Claude Code`, `Codex`, `Gemini CLI`, `Antigravity`, `Cursor`). |
| [`docs/REGIONAL_ARCHIVE_PLAYBOOKS.md`](docs/REGIONAL_ARCHIVE_PLAYBOOKS.md) | **Portugal/Lusophone (+ W. Europe)**, **China/Sinophone (+ E. Asian diaspora)**, **Russia/Post-Soviet (+ Slavic/E. Europe)**, **Universal Immigrant & DNA Triangulation**, plus an honest **commercial sites ranking (including a paid MyHeritage Complete audit)** & **Kinroll** backup lesson. |
| [`docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md`](docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md) | The `3x` paleography recipe (`full spread -> high-DPI CLAHE crop -> same-scribe exemplars -> literal vs. normalized`) plus the `schema_version: 2` freeze policy, 5 solid-catching anchor classes, and 3 unfreeze gates. |
| [`docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md`](docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md) | Token-efficiency guide comparing `Orchestrator Gemini 4 Neon Extra High`, blind cross-family flagships (`Claude Opus`, `GPT`), and low-cost budget models. |
| [`docs/LIMITATIONS_AND_HUMAN_ESCALATION.md`](docs/LIMITATIONS_AND_HUMAN_ESCALATION.md) | Exact decision table separating what online AI solves at `$0` vs. when you **must** phone an elder, email an archivist, pay a fee, or hire boots on the ground. |
| [`prompts/ORDERED_PROMPT_PLAYBOOK.md`](prompts/ORDERED_PROMPT_PLAYBOOK.md) | Day-1-to-Month-3 copy-paste prompt curriculum + the empirical audit of **6 prompt patterns that broke brick walls vs. 6 token traps** across two real months of logs. |
| [`automations/`](automations/README.md) | Scheduled **Antigravity sidecars** & companion cron templates (`4x/day` bounded Scout, `3:00 AM` Integrator & Dream Steward, `9:30 AM` Multilingual Correspondence Patrol, Sunday Memory Compaction & First-Sunday Frontier Check). |
| [`docs/EVIDENCE_PROTOCOL.md`](docs/EVIDENCE_PROTOCOL.md) | Six-layer BCG-inspired proof model (`Source -> Literal Reading -> Event-Person -> Identity -> Relationship -> Conclusion`) and **Living Shield** privacy rules. |

---

## Tool Reference (`tools/`)

| Tool | Role | Key Commands |
| --- | --- | --- |
| `init_vault.py` | Vault initializer + synthetic demo data | `--dir vault --demo` |
| `vault_index.py` | SQLite FTS5 + CJK + `CONC` UTF-8 + trap search | `build`, `search <q>`, `verify` |
| `paleographic_freeze.py` | Two-Frontier Freeze Gate + anti-dilution | `check --strict-preflight`, `record-attempt`, `blind-packet`, `settle`, `unfreeze`, `audit-drift` |
| `paleo_crop.py` | Ephemeral `/tmp` `3x` crops (`crop_spec.json` < 1 KB) | `crop`, `materialize`, `audit-storage` |
| `gedcom_history.py` | Reverse `.ged.patch.gz` (>99% smaller) + firewall | `create-patch`, `verify-patch`, `audit-gedcom --public-check`, `stage-b-preflight` |
| `research_tasks.py` | Multi-agent bounded lease & checkpoint registry | `claim`, `checkpoint`, `release`, `reconcile-expired`, `status` |
| `steward.py` | Daily Steward, Dream brief & harness eval | `audit`, `dream`, `eval` |
| `harness_io.py` | Thread-safe `file_lock()`, trap loader, normalizer | Library module |

---

## Companion Writings & Author

- **Live Pedigree Overview & Notes:** [raymonddeoliveira.com/roots](https://www.raymonddeoliveira.com/roots)
- **Narrative Substack Series:** *The Rooted Vessel: Come Do Genealogy With Me* (Sundays — stories across Portugal, southern China, and Russia, DNA geometry, ranked archives, and human bridges)
- **Technical Substack Companion Stack:** *The Archivist's Harness: Building an AI Genealogy Lab* (Thursdays — prompt autopsies, `3x` paleography, overnight sidecar loops, and the story behind this codebase)

If this repository saves your research hours or keeps an AI agent from inventing a great-grandfather, **star the repo**, **fork/template it**, and customize [`config/archive_traps.json`](config/archive_traps.json) for your own ancestral parishes!
