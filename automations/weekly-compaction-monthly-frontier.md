# Weekly Memory Compaction & First-Sunday Monthly Frontier Check (`Sunday 8:30 AM` Cron Template)

Runs every Sunday at 8:30 AM (`FREQ=WEEKLY;BYDAY=SU;BYHOUR=8;BYMINUTE=30`) to keep working briefs small and re-check **one** frozen mystery strictly on the **first Sunday** of each month.

```text
Work from the Archivist Harness repository root. Follow AGENTS.md.

Weekly Routine (Every Sunday 8:30 AM):
1. Check live leases (`python3 tools/research_tasks.py status --vault vault`) and run `python3 tools/steward.py audit --vault vault`.
2. Rebuild and verify the SQLite FTS5 index (`python3 tools/vault_index.py build --vault vault && python3 tools/vault_index.py verify --vault vault`).
3. Refresh the Dream brief (`python3 tools/steward.py dream --vault vault`).
4. Verify harness integrity (`python3 -m unittest discover -s tests -v && python3 tools/steward.py eval`).
5. Review the oldest stalled open thread or paused research task for actual coverage, durable locator, and one concrete next test. Do NOT spend money, edit remote trees, or send messages.

First-Sunday Monthly Frontier Gate (ONLY on days 1..7 of the month):
- Pick ONE `frozen` span from `python3 tools/paleographic_freeze.py list --vault vault --status frozen --limit 5`.
- Check public archive release notes for that parish/region to see whether a higher-resolution rescan or newly digitized duplicate copy is available (a `better_capture` gate), OR whether an independent published benchmark confirms a strictly newer Tier-1 frontier model family generation (`frontier_advance` gate).
- NEVER unfreeze or reread a span on the same pixels without a documented gate logged via `tools/paleographic_freeze.py unfreeze`.
```
