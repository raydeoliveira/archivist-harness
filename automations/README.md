# Scheduled Automation Loops (`automations/`)

Do **not** enable autonomous overnight loops on Day One. Install them in sequence over four weeks once Stage A vs. Stage B separation works smoothly by hand:

| Rollout | Template | Cadence | Purpose & Safety Lock |
| --- | --- | --- | --- |
| **Week 1** | *(Manual Stage A/B discipline)* | By hand | Practice claiming tasks (`research_tasks.py`), logging negatives, and running `gedcom_history.py stage-b-preflight` before automating anything. |
| **Week 2** | [`antigravity-sidecar-nightly-steward.json`](antigravity-sidecar-nightly-steward.json) | Daily `3:00 AM` (`CRON_TZ`) | Audits expired leases, unintegrated Stage A dossiers, storage bloat (`paleo_crop.py audit-storage`), blind ink queue, and writes `Daily_Steward_Dream_Report.md` (`€0` spend, zero external sends). |
| **Week 3** | [`correspondence-patrol-prompt.md`](correspondence-patrol-prompt.md) | Daily `9:30 AM` | Checks Gmail + signed-in genealogy inboxes against `Correspondence_Tracker.md`, verifies `Sent` history to forbid duplicates, drafts or sends brief bounded replies only where authorized. |
| **Week 4** | [`antigravity-sidecar-research-scout.json`](antigravity-sidecar-research-scout.json) | 4× daily (`7a, 12p, 5p, 10p`) | Claims **one** uncontested proof gap per wake (`$0.00` hard cap, enforces `paleographic_freeze.py check --strict-preflight`), stays strictly in Stage A if `canonical` is locked, releases lease cleanly. |
| **Monthly** | [`weekly-compaction-monthly-frontier.md`](weekly-compaction-monthly-frontier.md) | Weekly Sun `8:30 AM` (+ 1st Sun frontier check) | Rebuilds FTS5 index, runs `steward.py eval`, and on the **first Sunday** of each month checks one blocked mystery for newly digitized captures or documented SOTA paleography advances. |

## Installing an Antigravity Scheduled Sidecar

1. Customize `<PATH_TO_YOUR_ARCHIVIST_HARNESS_VAULT>` and `<YOUR_TIMEZONE>` (`e.g., America/Los_Angeles`) in the JSON file.
2. Copy into `~/.gemini/config/sidecars/<loop-name>/sidecar.json` (or adapt the prompt into Codex / Claude cron automations).
3. Test once manually in read-only mode (`steward.py audit`) before leaving it unattended overnight.
