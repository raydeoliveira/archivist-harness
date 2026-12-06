# Ordered Prompt Playbook & Empirical Audit (Day 1 to Month 3)

An ordered prompt sequence for running disciplined, source-verified AI genealogy sessions without burning tokens. Use the **core rules first**, then run the **six ordered phases** below cleanly.

---

## Core Prompt Rules: What Breaks Walls vs. What Wastes Tokens

### Six Prompt Patterns That Break Brick Walls
1. **Fan-Chart Gap Targeting + Negative Filters:** Point AI strictly at top unsearched direct-pedigree holes (excluding exhausted parishes). Checking 5–10 years before/after war or flood gaps recovers intact couples instead of guessing blank war books.
2. **Human-Eye Triage Escalation:** Ask *"Show me the specific uncertain spans where my human eyes can resolve model conflicts, ranked by lineage impact."* Resolves modern boxes or family-name ties in seconds after models deadlock.
3. **Occupational & Institutional Side-Door Queries:** Ask *"Based on ancestral trades and institutions near missing bridges, which non-parish registries could hold clues?"* Surfaces university student dossiers, missionary school surveys (`Haverford`/`Yale`), royal charters, and court files.
4. **Quota-Paced Audits & Free-First Stack Ranking:** Stack-rank free public portals before paid tiers and pace commercial queries slowly across daily quota windows to avoid lockouts while exporting DNA chromosome CSVs cleanly.
5. **Targeted Multilingual Inbox Pushes:** Check signed-in chats/email + tracker first, then send <=5-sentence pinpointed questions naming exact call numbers.
6. **Recursive Harness Audits:** Pause new digging periodically to clean bloat, add catalog traps, and optimize search indexes (`35% -> 90%` first-hit accuracy).

### Six Prompt Habits That Waste Time & Tokens
1. **Unbounded Prestige/Nobility Chasing:** Open-ended *"find a noble link"* prompts burn thousands of steps chasing unverified homonyms or offline boxes.
2. **Begging Models to Reread Blurred Ink:** Re-prompting the same crop produces confident flip-flopping (`Silva`/`Sousa`, `Smith`/`Smyth`). **Fix:** `tools/paleographic_freeze.py`.
3. **Brute-Force Village or Social Media Crawls:** Sweeping unindexed village directories or living relatives' social profiles.
4. **Pushing Paid Anglophone Engines Past Their Horizon:** Querying commercial tree engines for pre-1880 rural records outside their primary coverage, or running fast headless scrapers that trip security bans.
5. **Bare `"continue"` Across Parallel Chats Without Leases:** Causes lock collisions, stale leases, and gigabytes of scratch backups. **Fix:** `tools/research_tasks.py`.
6. **Mixing Decorative Tasks (Portraits/Calendars) Into Citation Runs.**

---

## Recommended Order of Execution (Copy-Paste Prompts)

### Phase 1 (Day 1): Initialize Vault, Six Layers & Spend Ceiling
Run `python3 tools/init_vault.py --dir vault` first, then start your orchestrator with:

```text
Read AGENTS.md and docs/EVIDENCE_PROTOCOL.md first.
Operating rules:
1. Spend budget is $0.00. Exhaust free public archives before proposing paid copies.
2. Keep all 6 proof layers separate in vault/stage_a/ (never edit master GEDCOM directly).
3. Record every empty search in vault/Negative_Searches.md.
4. Inspect vault/ via `python3 tools/vault_index.py search` before searching any website.

Confirm the vault inventory first and wait for my target branch.
```

### Phase 2 (Week 1): Fan-Chart Gap Triage & Free-Archive Map

```text
Inspect my master tree gaps in Generations 3–7 and Negative_Searches.md.
1. Rank the top 5 direct-ancestor brick walls by highest primary-scan feasibility and lowest prior search coverage.
2. Map each target strictly to free national, provincial, university, military, or church portals using docs/REGIONAL_ARCHIVE_PLAYBOOKS.md (ignoring user-contributed trees).
3. Check `config/archive_traps.json` for misindexed catalog codes before querying.
Return the ranked action plan before opening any browser tabs.
```

### Phase 3 (Week 2): `3x` Paleography & Blind Cross-Family Freeze Gate
*(For difficult ink — run Step 1 on a Tier-1 vision model via `tools/paleo_crop.py`, NEVER dilute with sub-frontier guesses):*

```text
Before reading: verify eligibility via `python3 tools/paleographic_freeze.py check --vault vault --span-id <ID> --image-sha256 <SHA> --model '<MODEL>' --strict-preflight`.
Inspect BOTH the full-page spread (for year, book, leaf continuation, and column dividers) and the 3x CLAHE crop rendered in /tmp:
1. Clip/quote 3–5 clear same-scribe words containing the tricky letters.
2. Output literal ink ONLY (bracket torn/ambiguous strokes; never fill names from our GEDCOM).
3. Put modern normalized spelling on a separate line below.
4. Record your attempt calibrated honest confidence (`high`/`medium`/`low`) via `paleographic_freeze.py record-attempt`.
If confidence < high, generate a zero-leak blind prompt for a rival model family (`paleographic_freeze.py blind-packet`) instead of rereading in this thread.
```

### Phase 4 (Week 3): Human-Eye Escalation & Elder/Librarian Outreach

```text
Stop web scraping for this turn. Read vault/claims.json and vault/Paleographic_Freeze_Ledger.json.
1. Rank the top 3 specific items where MY human eyes, a 10-minute phone call with a living elder (for native characters, village nicknames, or consent), or a targeted 5-sentence inquiry to a librarian/cousin would unlock more proof than 100 web queries.
2. Draft any outgoing message in <= 5 short sentences in the recipient's language, quoting exact call numbers or deceased-grandparent pairs ONLY (strict Living Shield privacy). Do NOT send without my explicit yes.
```

### Phase 5 (Month 1): Stage A -> Stage B Gatekeeper & Selective DNA Export Sprint

```text
Act as Stage B Gatekeeper:
1. Claim a canonical lease: `python3 tools/research_tasks.py claim --owner gatekeeper --question '<scope>' --resource canonical`.
2. Integrate verified findings from `vault/stage_a/` into claims.json and the master GEDCOM.
3. Validate pointers, cycles, privacy, and generate a compressed undo patch via `python3 tools/gedcom_history.py stage-b-preflight --before <old.ged> --after <new.ged> --patch-out vault/patches/<name>.ged.patch.gz`.
4. Rebuild the search index (`python3 tools/vault_index.py build --vault vault`), run `python3 tools/steward.py audit --vault vault --fail-on-issues`, and release the lease.
```

*(Optional commercial sprint rule: If you use MyHeritage Complete for DNA geometry, export match & shared-segment CSVs + message triangulated cousins in one focused window, then disable auto-renew.)*

### Phase 6 (Months 2–3): Safe Rollout of Scheduled Loops & Evals
Install the `automations/` sidecars in order across four weeks (Nightly Audit -> Correspondence Patrol -> Weekly Compaction / Monthly Frontier -> `4x`/day Research Scout), and run `python3 tools/steward.py eval` whenever you change prompts or tools.
