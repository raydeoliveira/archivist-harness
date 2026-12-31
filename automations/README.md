# Jobs that run by themselves

Do **not** switch on night jobs on day one. Add them one by one over four weeks, after the work by hand goes smoothly.

**A scheduled job proposes. A person decides.** No job here changes a family tree file, publishes, pays or edits a website. A job that runs while everybody sleeps cannot ask, so it writes the question down.

| When to add it | Template | How often | What it does |
| --- | --- | --- | --- |
| **Week 1** | *(by hand)* | By hand | Practice the gate (`python3 -m archivist_harness before search --help`), leases (`research_tasks.py`), the list of empty searches and `gedcom_history.py stage-b-preflight`. |
| **Week 2** | [`antigravity-sidecar-nightly-steward.json`](antigravity-sidecar-nightly-steward.json) | Daily `3:00 AM` (`CRON_TZ`) | Checks leases, open passages, storage and index, writes proposals for findings that are not entered yet, and the report `Daily_Steward_Dream_Report.md`. No costs, no messages. |
| **Week 3** | [`correspondence-patrol-prompt.md`](correspondence-patrol-prompt.md) | Daily `9:30 AM` | Compares the inbox and the folder of sent messages with `Correspondence_Tracker.md` and drafts short replies. |
| **Week 4** | [`antigravity-sidecar-research-scout.json`](antigravity-sidecar-research-scout.json) | 4x daily (`7a, 12p, 5p, 10p`) | Reserves **one** question for each run, asks the gate before each search and reading, writes one findings file, closes the lease. |
| **Monthly** | [`weekly-compaction-monthly-frontier.md`](weekly-compaction-monthly-frontier.md) | Weekly Sun `8:30 AM` (+ 1st Sunday) | Checks the index and the harness. On the **first Sunday** of the month it looks at one closed passage: is there a sharper picture or a much stronger reader? |

## Installing one in Antigravity

1. Replace `<PATH_TO_YOUR_ARCHIVIST_HARNESS_REPO>` and the time zone (`CRON_TZ=...`) in the JSON file.
2. Copy it to `~/.gemini/config/sidecars/<loop-name>/sidecar.json`, or use the prompt in a scheduled job of Codex or Claude.
3. Run it once by hand and read what it wrote before you leave it alone at night.
4. A job can end at once without a word, for example when a weekly limit is used up. Note a run that matters: `python3 tools/research_tasks.py expect 'Second reading of CNT14/3/7, images 1-22' --by 2027-06-30 --vault vault`. If no result comes, `steward.py audit` names it first.
