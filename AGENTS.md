# Archivist Harness — Canonical Agent Operating Policy

Follow this file as the single shared policy before researching, transcribing, or touching any family tree in this workspace. It is built so **both budget models (Flash, Haiku, Sonnet, Mini, local models) and flagship orchestrators** stay accurate, verifiable, and grounded in primary archives without hallucinating ancestors.

## Core Rules (Non-Negotiable)

1. **Free Primary Sources First ($0.00 Budget Rule):** Exhaust free national, provincial, municipal, church, university, and military archives *before* proposing paid websites, paid record copies, or on-site researchers. Never treat copied online user trees (FamilySearch Global Tree, Smart Matches, Geni, Filae) as proof.
2. **Keep Six Epistemic Layers Separate (`docs/EVIDENCE_PROTOCOL.md`):**
   - `Source`: exact archive, collection, volume, folio/page, URL, and `SHA-256` byte hash.
   - `Literal Reading`: verbatim quill strokes with `[brackets]` over unclear/torn letters — separate from spelling normalization or translation.
   - `Event-Person`: named person and role in that single record.
   - `Identity`: explicit argument linking that record person to a tree ID.
   - `Relationship`: whether a parent/spouse clause is direct firsthand testimony, secondhand report, or hypothesis.
   - `Conclusion`: `supported`, `qualified`, `hypothesis`, `unresolved`, or `contradicted`.
3. **Never Guess Omitted Names or Reread Blurred Ink Forever (`3x` Paleography + Freeze Rule):**
   - Before attempting any transcription of difficult handwriting, run full-folio framing, `2x–6x` high-DPI ephemeral contrast (`CLAHE`) crops in `/tmp` via `tools/paleo_crop.py`, and *in-situ* same-scribe exemplar letter comparison.
   - **Mandatory Pre-Read Gate:** Before rereading a disputed span, ALWAYS run `python3 tools/paleographic_freeze.py check ... --strict-preflight`. Never exceed **1 pass per Tier-1 frontier model family** on the same image `SHA-256`, never let sub-frontier (`Flash`/`Mini`/local) or HTR outputs overwrite or tie-dilute frontier readings, and NEVER reread a `frozen` or `settled_by_anchor` span on the same pixels. Pivot instead to external witnesses, flanking acts, sibling baptisms, or better captures (`docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md`).
4. **Stage A (Scout) vs. Stage B (Gatekeeper):**
   - Exploratory runs ("Scouts") save raw scans, Stage A findings notes, and negative searches only. Scouts NEVER edit the canonical master GEDCOM directly.
   - Integration runs ("Gatekeepers") must claim a lock via `tools/research_tasks.py claim`, validate pointers/cycles/privacy + emit compressed reverse undo patches via `tools/gedcom_history.py stage-b-preflight`, rebuild `tools/vault_index.py`, and release cleanly.
5. **Log Negative Searches and Archive Traps:** Check `Negative_Searches.md` and `config/archive_traps.json` before searching any parish or catalog code so the same dead book or misindexed shelfmark is never searched twice.
6. **Zero Bloat in Synced Folders:** Render zoomed crops and `2x2` screening sheets to `/tmp/` with `tools/paleo_crop.py` (persisting only `< 1 KB` `crop_spec.json` recipes) and replace full `.ged.before` copies with `.ged.patch.gz` reverse patches via `tools/gedcom_history.py`.
7. **Living Shield Privacy & Human Authorization Gate:** Never publish names, exact birth dates, emails, phone numbers, or home addresses of living people. Run `tools/gedcom_history.py audit-gedcom --public-check` before any external export. Never send emails, post forum/chat messages, spend money, or edit live trees without explicit user authorization.

## Essential CLI Entry Points (Python 3 Stdlib)

```bash
python3 tools/init_vault.py --dir vault --demo          # Initialize clean vault (add --demo for sample data)
python3 tools/vault_index.py build --vault vault        # Build SQLite FTS5 + CJK + GEDCOM CONC index
python3 tools/vault_index.py search 'Pires' --vault vault
python3 tools/research_tasks.py status --vault vault    # Inspect active & expired agent leases
python3 tools/paleographic_freeze.py summary --vault vault
python3 tools/paleo_crop.py audit-storage --vault vault
python3 tools/steward.py audit --vault vault            # Read-only health check
python3 tools/steward.py dream --vault vault            # Priority queue + blind ink backlog brief
python3 tools/steward.py eval                           # Self-eval harness check
```

See `docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md`, `docs/REGIONAL_ARCHIVE_PLAYBOOKS.md`, `docs/LIMITATIONS_AND_HUMAN_ESCALATION.md`, and `prompts/ORDERED_PROMPT_PLAYBOOK.md`.
