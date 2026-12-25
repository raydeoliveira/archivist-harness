# Weekly Check & First-Sunday Look at One Closed Passage (Template for a Job on Sunday 8:30 AM)

Runs every Sunday at 8:30 AM (`FREQ=WEEKLY;BYDAY=SU;BYHOUR=8;BYMINUTE=30`).

```text
Work from the root of the Archivist Harness repository. Follow AGENTS.md. Do not change a tree, spend money, edit a website or send a message.

Every Sunday:
1. Check the leases (`python3 tools/research_tasks.py status --vault vault`) and the vault (`python3 tools/steward.py audit --vault vault`). Exit code 1 means that problems were found: read them.
2. Build and verify the search index (`python3 tools/vault_index.py build --vault vault && python3 tools/vault_index.py verify --vault vault`).
3. Write the report (`python3 tools/steward.py dream --vault vault`).
4. Test the harness (`python3 -m unittest discover -s tests -v && python3 tools/steward.py eval`).
5. Take the oldest open question. Write down what was covered, where the last work stands, and one concrete next test.

First Sunday of the month (days 1 to 7 only):
- Pick ONE closed passage: `python3 tools/paleographic_freeze.py list --vault vault --status frozen --limit 5`.
- Look first for another record that names the same people or the same date. That settles a passage. A new reading of the same ink does not.
- Is there a sharper picture? Measure one word of the passage in both pictures. Only a wider word is a better capture; a file with another hash can be a copy of the same picture.
- Is there a much stronger reader than those who tried? A new version of the same model is not enough without an independent test.
- Write a proposal with the evidence. Open the passage only after a person agrees: `python3 tools/paleographic_freeze.py unfreeze --help`.
```
