# Evidence, Six Proof Layers & Living Shield Protocol

This protocol keeps every AI model honest—whether it is a flagship reasoning model or a fast, inexpensive model—by separating raw archival ink from tree conclusions.

## 1. Keep Six Layers Distinct

Never collapse these six objects into one paragraph or database field:

| Layer | Required Contents | Typical AI Failure Prevented |
| --- | --- | --- |
| **1. Source** | Archive name, collection/fonds, volume, folio/page, retrieval URL, access date, `SHA-256` hash, whether the full page + continuation were saved. | Confusing an index snippet, blog tree, or partial thumbnail with an original folio. |
| **2. Literal Reading** | Verbatim letters including abbreviations (`Frz`, `Glz`) and `[illegible]` brackets, reader/model name, UTC date, technique (`3x CLAHE crop`), and crop recipe. | Quietly turning `Antam Dolinça` into a preferred ancestor spelling without logging the ambiguity. |
| **3. Event-Person** | The individual inside that specific ceremony and their role: `child`, `father`, `mother`, `groom`, `bride`, `godparent`, `witness`, `informant`. | Assuming two men sharing a village name are one person. |
| **4. Identity** | Explicit correlation (spouse + parents + place + age window + witnesses) proving that this record's event-person matches a numbered GEDCOM profile. | Merging distinct homonyms inside endogamous villages. |
| **5. Relationship** | Exact parent/spouse clause classifying the edge as explicit firsthand testimony, secondhand report, or hypothesis. | Treating an inferred uncle or copied online hint as documented parentage. |
| **6. Conclusion** | Formal claim status (`supported`, `qualified`, `hypothesis`, `unresolved`, `contradicted`, `superseded`) + next discriminating test. | Presenting a speculative 16th-century jump with the same certainty as a 19th-century civil certificate. |

## 2. Status Vocabulary

- **Supported:** Proved by cited primary evidence covering every necessary generational link within stated scope.
- **Qualified:** Favored reading or link carrying a documented gap, damaged glyph, or unexamined parallel source.
- **Hypothesis:** Testable candidate link held outside verified direct ancestry until primary proof resolves it.
- **Unresolved:** Competing candidates remain after exhausting accessible sources.
- **Contradicted:** Disproved by stronger primary evidence (always retain prior assertion and disproof note so no AI agent re-proposes it next month).

A prestigious, noble, coat-of-arms, or notable-kinship hypothesis uses the **exact same primary-source standard** as an ordinary farming lineage.

## 3. Negative-Search Discipline

Amateurs log only hits. Serious AI labs log every exhausted search in `Negative_Searches.md` with:
1. Date & researcher/agent
2. Archive, collection, volume, and exact date/folio span checked
3. Search method (page-by-page visual inspection vs. keyword OCR)
4. Exact outcome and coverage boundary (*"Missing Oct 1810–Feb 1811 entries due to Peninsular War hiatus"* vs. *"Searched all 7 surrounding parishes: 0 overlap"*)

Note: *"0 hits in this index"* proves only that those specific pages or OCR index did not match your query—not that the ancestor never lived there.

## 4. Living Shield Privacy Protocol

Genealogy research mixes centuries-old public registers with living relatives' personal data. Before publishing, sharing, or committing any export:

1. **Zero living PII in public artifacts:** Never include names, exact birth dates, addresses, emails, phone numbers, social handles, or living DNA match names in public GEDCOMs, GitHub repos, or blog posts. Anonymize living DNA cousins by role, chromosome, cM length, and ancestral region only.
2. **Enforce mechanically before export:**
   - Copy `Living_Shield_Config.example.json` to `living_shield_patterns.json` (excluded by `.gitignore`) and populate your family's private regexes.
   - Always run `python3 tools/gedcom_history.py audit-gedcom <public.ged> --public-check --shield-config living_shield_patterns.json`.
3. **Human approval gate:** Automated agents may prepare local drafts, search public archives, and triage inboxes, but external email/chat sends, paid copy orders, and remote tree writes require explicit human authorization.
