# Ordered Prompt Playbook & Empirical Audit (Day 1 to Month 3)

Drawn directly from an audit of **40 human-initiated conversations and 42 scheduled runs** across Portuguese, Chinese, and Russian archives (`Oct–Dec 2026`). Use the **empirical lessons first**, then run the **six ordered phases** below cleanly.

---

## Empirical Audit: What Actually Broke Walls vs. What Burned Tokens

### Six Prompt Patterns That Broke Brick Walls
1. **Fan-Chart Gap Targeting + Negative Filters:** Pointing AI strictly at top unsearched direct-pedigree holes (excluding exhausted parishes). *Real outcome:* Caught the Sep 1810–Feb 1811 Covões Peninsular War hiatus -> recovered Feb 24, 1800 marriage +4 ancestors.
2. **Human-Eye Triage Escalation:** Asking *"Show me the specific uncertain spans where my human eyes can resolve model conflicts, ranked by lineage impact."* *Real outcome:* Resolved 2 modern document boxes (`Kun Li` / `Hua Li`) in 30 seconds after models deadlocked.
3. **Occupational & Institutional Side-Door Queries:** Asking *"Based on ancestral trades and institutions near missing bridges, which non-parish registries could hold clues?"* *Real outcome:* Surfaced university Canon Law dossiers, 500 free missionary scan pages/year (`Haverford College`), `1514` royal charters, and Inquisition files.
4. **Quota-Paced Audits & Free-First Stack Ranking:** Stack-ranking free portals before paid tiers and pacing commercial queries slowly across daily quota windows. *Real outcome:* Avoided bot lockouts, exposed `85%` recycled tree hints on MyHeritage, and extracted `37.5 cM` & `18.7 cM` triangulations.
5. **Targeted Multilingual Inbox Pushes:** Checking signed-in chats/email + tracker first, then sending 2-sentence pinpointed questions to responsive people.
6. **Recursive Harness & Parsimony Audits:** Pausing new digging to analyze agent anti-patterns and optimize retrieval indexes. *Real outcome:* Lifted 40-query `Hit@1` from `35.0%` to `90.0%` and shrunk cold-start context `-60.8%`.

### Six Prompt Habits That Wasted Time & Tokens
1. **Unbounded Prestige/Nobility Chasing:** Prompting *"for every disproved noble shortcut, pick up another hypothesis"* drove `6,500–8,700` tool steps chasing leads whose physical proof sits offline.
2. **Begging Models to Reread Blurred Ink:** Re-prompting the same `1600s` crop produced confident flip-flopping (`Anes`/`Ares`, `Santos`/`Simões`). **Fix:** `tools/paleographic_freeze.py`.
3. **Brute-Force Village or Social Media Crawls:** Sweeping unindexed village directories or living relatives' social profiles.
4. **Pushing Paid Anglophone Engines Past Their Horizon:** Querying commercial tree engines for pre-1880 rural Portugal/Russia/China (`0/80` direct ancestors), or running fast headless scrapers that trip security bans.
5. **Bare `"continue"` Across Parallel Chats Without Leases:** Caused `98` lock collisions, `54` zombie leases, and `73.26 GB` of scratch exhaust. **Fix:** `tools/research_tasks.py`.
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
