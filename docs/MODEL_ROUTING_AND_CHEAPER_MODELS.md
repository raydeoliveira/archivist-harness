# Model Routing: Getting Top Research Results on Cheaper Models (vs. When You Need Flagships)

This repository was forged using **Orchestrator Gemini 4 Neon Extra High** for long-horizon multi-language navigation alongside blind peer checks from **Claude Opus** and frontier **GPT** models.

Yet one of the main reasons to package this work as a strict Python + Markdown harness is that **cheaper models benefit the most from external guardrails**.

---

## Why Bare Cheap Models Fail — And How This Harness Fixes Them

Without a harness, low-cost or speed-tuned models (`Flash`, `Flash-Lite`, `Haiku`, `Sonnet`, `GPT-4o-mini`, `DeepSeek`, `Qwen`, open-weight local models) fail at genealogy in four predictable ways:

1. **Context Amnesia & Duplicate Searching:** They forget which parishes were already searched 40 messages ago. **Harness Fix:** `vault_index.py` (SQLite FTS5) + `Negative_Searches.md` + `config/archive_traps.json` hand them exact hits and trap warnings in `< 1 second`.
2. **Speculative Tree Corruption:** They "fill in" missing parents from hints or guesswork to appear helpful. **Harness Fix:** Stage A vs. Stage B separation (`research_tasks.py`) + `gedcom_history.py stage-b-preflight` mechanically blocks broken pointers, cycles, and privacy leaks before any edit commits.
3. **Sycophantic Ink Oscillation:** They flip between surnames if you ask twice. **Harness Fix:** `paleographic_freeze.py check --strict-preflight` refuses sub-frontier dilution (`exit 2`) and enforces automatic freezing after 2 Tier-1 frontier reads.
4. **Drive Bloat & Merge Chaos:** Parallel or cheap loops leave gigabytes of PNG crops and duplicate `.before` backups. **Harness Fix:** `paleo_crop.py` keeps PNGs in `/tmp` (`< 1 KB` `crop_spec.json`) and `gedcom_history.py` shrinks backups by `> 99%`.

---

## Practical Cost-Tier Routing Table

Run **~80–85% of your archive workflow on budget/mid-tier models**, and save frontier tokens for the `15–20%` where visual paleography or cross-script synthesis decides truth:

| Task Category | Recommended Model Tier | Why It Works / Harness Guard |
| --- | --- | --- |
| Vault search, JSON/GEDCOM cleanup, index builds | **Budget / Fast / Local LLM** + `tools/*.py` | Pure deterministic Python scripts do the heavy lifting. |
| Screening clean printed censuses, 19th–20th c. typed gazettes, modern forms | **Budget / Mid-Tier** (`Flash`, `Sonnet`, `Mini`, `DeepSeek`) | Typed print OCR & structured table extraction need minimal reasoning depth. |
| Drafting native-language archivist emails (with verified call numbers supplied) | **Mid-Tier** (`Sonnet`, `Gemini Pro`, `GPT-5`) | Short 5-sentence templates following `docs/LIMITATIONS_AND_HUMAN_ESCALATION.md`. |
| Logging Stage A dossiers & negative searches | **Budget / Mid-Tier** | Strictly cannot touch canonical GEDCOM (`AGENTS.md` lock rule). |
| Multi-language cross-archive orchestration (`PT` + `RU` + `ZH` + `19` chats) | **Orchestrator Frontier** (`Orchestrator Gemini 4 Neon Extra High`) | Highest intelligence per token across huge context & multi-site browser sessions. |
| First & Blind Second Reading of damaged `1580–1830` cursive ink | **Tier-1 Multimodal Flagship (`1 pass/family`)** | Enforce `paleo_crop.py` `3x CLAHE` + `paleographic_freeze.py check --strict-preflight`. |
| Stage B Canonical Integration & Daily `Steward` Dream Synthesis | **Mid-Tier / Frontier + Automated Firewall** | Every mutation verified by `gedcom_history.py stage-b-preflight` + unit checks. |

---

## What Orchestrator Gemini 4 Neon Extra High Excelled At (and Where It Still Stops)

Across two months of production logs (`40` human sessions + `42` cron runs):

- **Strengths:** Unmatched token efficiency when coordinating dozens of online registry viewers (`Digitarq`, `AUC`, `ADAVR`, `Tombo.pt`, `FamilySearch`, `Yandex Archives`), spinning off bounded worker subagents, doing multi-script chronology math across `14,808` profiles, and managing `19` live international outreach threads in Portuguese, Chinese, and Russian.
- **Still Limited On:**
  1. **Destroyed or ink-bled 16th/17th-century strokes** (no model sees pixels that are missing—use the Freeze Rule).
  2. **Same-name village homonyms** when marriage ages/godparents are ambiguous across `3+` cousin households.
  3. **Offline records** (diocesan boxes, Vatican dispensations, rural village deeds, or `+7`-gated portals—hand off to humans).

## Minimal Setup for Low-Cost Agents

If you run a smaller model inside Claude Code, Codex CLI, Gemini CLI, or Cursor:
1. Keep **only** `vault/` summaries (`vault_index.py search`, `steward.py audit`, `Negative_Searches.md`) in prompt context rather than pasting full histories.
2. Put **every** proposed relationship through `vault/stage_a/` first.
3. Whenever a transcription hits `[illegible]` twice, escalate **just that single cropped PNG** to a single Tier-1 frontier web session via `paleographic_freeze.py blind-packet` instead of burning 20 cheap chat turns guessing!
