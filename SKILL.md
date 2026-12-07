---
name: archivist-harness
description: Zero-dependency evidence-first AI genealogy CLI and stdio MCP server with Two-Frontier Paleographic Freeze gating, Stage B GEDCOM safety & Living Shield privacy auditing, CJK/Latin SQLite FTS5 indexing, archive-code trap warnings, and multi-script archival playbooks.
---

# archivist-harness

100% free, MIT-licensed, local-first genealogy governance harness (`python >= 3.11`, zero runtime dependencies). Version `0.1.1`.

## Discovery & Quick Invocation

- Install or run directly via `uvx` without cloning:
  ```bash
  uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist --describe --json
  ```
- Start the newline-delimited stdio JSON-RPC 2.0 MCP server (`12` tools, `4` prompts, `4` resources):
  ```bash
  uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist-mcp
  ```
- Install skill rules via Skills CLI:
  ```bash
  npx skills add raydeoliveira/archivist-harness
  ```

## MCP Tools (12)

### Stateless Tools (safe before vault init)
1. `archivist_check_archive_traps` — Detects verified catalog indexing traps (`MMV07 -> MMV05`, `MMV13 -> MMV11`, `PAND04 -> PAND05`, `RGM/C/0016/368914 -> liv. 6`, `Chr 15q11-q13`).
2. `archivist_classify_paleo_model` — Maps model strings into canonical families and `tier_1_sota_paleography` vs. `tier_2_sub_frontier`.
3. `archivist_audit_gedcom_text` — Byte-level validation of broken pointers, `FAMC`/`FAMS`/`CHIL` reciprocity, ancestry cycles, UTF-8 `CONC` mid-character byte splits, and Living Shield privacy leaks.
4. `archivist_get_playbook` — Reads bundled Markdown playbooks (`evidence_protocol`, `paleography_freeze`, `model_routing`, `regional_archives`, `limitations_escalation`, `ordered_prompts`) with optional section filtering.

### Stateful Vault Tools (respect `vault_path` or `ARCHIVIST_VAULT`)
5. `archivist_init_vault` — Safely creates vault layout, empty ledger, and task lock files (optional `demo: true`).
6. `archivist_vault_search` — SQLite FTS5 search with Latin accent folding, CJK 1-4 character n-grams, authority weighting, and automatic trap warnings.
7. `archivist_paleo_preflight` — Enforces Two-Frontier Freeze eligibility (`strict_preflight` + 1 pass per family per pixel SHA-256).
8. `archivist_paleo_record_attempt` — Logs cropped `3x`/CLAHE readings and auto-freezes on two disagreeing Tier-1 families.
9. `archivist_paleo_blind_packet` — Generates a sanitized second-opinion prompt stripping prior readings, confidences, and model names.
10. `archivist_paleo_settle_or_unfreeze` — Settles a span via 5 qualifying anchor classes or unfreezes via 3 legal gates.
11. `archivist_task_lease` — Claims, checkpoints, releases, or expires `O_EXCL` agent task locks.
12. `archivist_steward_audit` — Runs vault hygiene checks, generates dream reports, or evaluates the synthetic retrieval suite.

## Prompts (4) & Resources (4)

- Prompts: `start-genealogy-session`, `exhaust-free-primary-archives`, `paleography-blind-second-opinion`, `stage-b-gedcom-gate`
- Resources: `archivist://config/archive-traps`, `archivist://docs/evidence-protocol`, `archivist://docs/regional-playbooks`, `archivist://docs/limitations-escalation`

## Evidence Standard

1. Separate source image pixels, literal reading, normalization/translation, event person, profile identity, relationship link, and lineage claim.
2. Exhaust free primary archives (`docs/REGIONAL_ARCHIVE_PLAYBOOKS.md`) before commercial aggregators and log empty searches in `Negative_Searches.md`.
3. Never keep `.before` full-tree backups or commit living relatives' private data (`public_check=true`).
