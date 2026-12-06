# Limitations & When AI Must Hand Off to Humans

Even with **Orchestrator Gemini 4 Neon Extra High** navigating three alphabets and a strict `3x` paleography harness, AI agents hit clear boundaries. Pretending an LLM can cross these boundaries causes hallucinations, burned tokens, and sometimes account bans.

---

## Clear Capability Matrix: Automated AI vs. Human Escalation

| Action Category | Can AI Automate Online (`$0`)? | Human Role Required |
| --- | --- | --- |
| Public national viewers (`Tombo.pt`, `Digitarq`, `AUC`, `FamilySearch`, `Yandex`, `Pamyat Naroda`) | **Yes** (within normal human-speed pacing) | Verify ambiguous `frozen` spans or final primary conclusions. |
| Chronology checks, `CONC` UTF-8 repairs, negative-search logging, DNA CSV clustering | **Yes** (`100%` via `tools/*.py`) | Approve Stage B master GEDCOM integrations if automated gate flags drift. |
| Pre-1800 blurred/water-damaged ink (`2+` Tier-1 families disagree) | **No — Freeze Required** (`1` blind pass/family cap) | Seek external primary witnesses, parallel books, or request higher-DPI archive rescan. |
| Interactive queries inside paid logged-in accounts (`MyHeritage`, `Ancestry`, `WeChat`) | **Only gently inside user's own signed-in browser** | **Warning:** Separate automated browsers firing rapid requests trigger security bans/rate lockouts. Always obey human pacing. |
| Official email / forum / archive ticket inquiries (`Gmail`, `Geneanet`, `VGD.ru`, librarians) | **Drafts & Inbox Triage Yes** | **Explicit human send authorization** (or narrowly scoped approved follow-up policy covering deceased ancestors only). |
| Living elders' memory, native Chinese Hanzi (`繁体字`), childhood village nicknames, living relative DNA consent | **NEVER** | **Phone / Video Call Required** — Calling an aunt, parent, or elder for exact characters & village seat saves months of failed online queries. |
| Unmicrofilmed diocesan boxes (`AUC`), Vatican dispensations (`AAV`), village *zupu* in private homes, `+7`-gated Russian archives | **No (Physical Wall)** | **Paid fee, institutional request (`CRAV`), local genealogy society (`BACGG`/`APG`/`VGD`), or onsite researcher.** |

---

## The Five Human Bridges Beyond Any Algorithm

Whenever automated AI queries stall at `1810` or at an immigrant generation:

1. **Living Parents & Elders (Legal + Biological Keys):**
   - **Why AI cannot replace them:** Only living elders can sign civil record authorizations (`SS-5`, vital acts, FOIA/USCIS), recall childhood nicknames, write exact Traditional Chinese/Cyrillic characters, and supply older-generation DNA samples (testing one parent halves `1,000` autosomal matches overnight).
2. **Targeted Cousins & Older-Generation Relatives:**
   - One half-hour call asking an older aunt, first cousin, or half-sibling to share existing DNA files or test beats months of computer guesses.
3. **Reference Librarians & Honest Zero Replies:**
   - Write 5-sentence native-language emails carrying **exact archive call numbers / library barcodes** (never "send me everything on my family").
   - Celebrate **honest zeros** (like Guangzhou Library, Jinan University, and Sun Yat-sen University confirming zero village clan books in provincial catalogs)—they redirect your search cleanly instead of leaving fake hope.
4. **Local Societies & Offline Boots on the Ground:**
   - Regional societies (`BACGG`, `APG`, `VGD.ru` regional threads) unlock offline diocesan boxes, municipal land books, and physical cemetery stones that search crawlers will never touch.
5. **DNA Cousins & Historical "FAN Club" Neighbors:**
   - Message responsive DNA matches concisely referencing **only deceased great-grandparents & shared towns** (protecting living privacy).
   - In `1600s–1800s` books, trace godparents, marriage witnesses, and Inquisition character witnesses—neighbors traveled together across parishes faster than solitary surnames.

---

## Rules Before Escalating to Human Outreach

Before asking your AI assistant to draft an archivist email or WeChat message:
1. Confirm you already checked local holdings with `python3 tools/vault_index.py search "<name/shelfmark>"`.
2. Verify no existing open thread or unanswered wait window is sitting in `vault/Correspondence_Tracker.md`.
3. Keep outbound messages **<= 5 sentences**, written in the recipient's language, asking **1 or 2 concrete questions** naming exact call numbers/folios, and stripping every living relative's private identifier.
