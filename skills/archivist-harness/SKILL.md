---
name: archivist-harness
description: Evidence-first AI genealogy harness for multi-script archival research, 3x paleography with Two-Frontier Freeze gating, GEDCOM undo diffs & privacy firewalls, SQLite FTS5 indexing, and overnight steward loops.
---

# Archivist Harness Skill

Use this skill whenever researching ancestors, transcribing faded handwriting, checking DNA triangulation, or maintaining a local genealogy vault. Read `AGENTS.md` first.

## Standard Sequence

1. **Orient & Check Traps First:**
   ```bash
   python3 tools/research_tasks.py status --vault vault
   python3 tools/vault_index.py search "<name or parish>" --vault vault
   python3 tools/steward.py audit --vault vault
   ```
2. **Search Free Primary Archives (`docs/REGIONAL_ARCHIVE_PLAYBOOKS.md`):**
   Exhaust national, parish, university, military, and clan catalogs before any paid lookup. Record every empty search (collection, dates, query, method) in `vault/Negative_Searches.md`.
3. **`3x` Paleography & Freeze Gate (`docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md`):**
   - Crop regions into `/tmp` with `python3 tools/paleo_crop.py crop --master <rel> --bbox x0,y0,x1,y1 --scale 3.0 --enhance clahe`.
   - Before reading a disputed span again, check eligibility with `python3 tools/paleographic_freeze.py check --vault vault --span-id <ID> --image-sha256 <SHA> --model <MODEL> --strict-preflight`.
   - For second-family blind checks, generate a stripped prompt with `python3 tools/paleographic_freeze.py blind-packet --vault vault --span-id <ID> --for-family <FAMILY> --json`.
4. **Stage A -> Stage B Gatekeeper:**
   Write Stage A findings notes first. Validate any master GEDCOM change via `python3 tools/gedcom_history.py stage-b-preflight --before <old.ged> --after <new.ged> --patch-out <new.ged.patch.gz> --public-check`.
5. **Escalate Offline Walls Honestly (`docs/LIMITATIONS_AND_HUMAN_ESCALATION.md`):**
   Stop online loops and flag the user when a record requires phoning a living elder, requesting a native character, paying a copy fee, or hiring an onsite archivist.
