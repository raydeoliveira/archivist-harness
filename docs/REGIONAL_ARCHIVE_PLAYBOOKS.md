# Regional Archive Playbooks & Universal Immigrant Patterns

**Rule #1 of AI genealogy:** Exhaust free national, provincial, university, and church primary-scan archives *before* touching paid commercial hint engines. Treat every commercial platform as a disposable **spoke** while your local `vault/` remains the permanent **hub**.

---

## 1. Portugal & Lusophone (+ Generalizable Western/Southern Europe)

### Essential Free Primary Archives
- **[Tombo.pt](https://tombo.pt/):** Cleanest parish directory indexing digitized church books (`baptismos`, `casamentos`, `óbitos`, `1580–1911`) across mainland Portugal, Azores, and Madeira.
- **[DigitArq / ANTT](https://digitarq.arquivos.pt/):** Arquivo Nacional da Torre do Tombo (Lisbon) — Inquisition dossiers (*Tribunal do Santo Ofício*), royal charters (*Chancelarias Régias*), *Registo Geral de Mercês*, and *Habilitações* (requires primary generational proof before assuming any link to nobility).
- **[AUC — Arquivo da Universidade de Coimbra](https://pesquisa.auc.uc.pt/):** Parish registers (`Coimbra` district, `1580–1911`), *Livros de Matrículas* (University student files naming fathers and home parishes), civil passports, and notarial books.
- **[ADAVR — Arquivo Distrital de Aveiro](https://digitarq.adavr.arquivos.pt/):** Parish registers (`Bairrada` / `Vagos` / `Anadia` / `Aveiro`), civil records, and notarial deeds (*Tabeliães*).
- **[CRAV — Consulta Real em Ambiente Virtual](https://crav.arquivos.pt/):** Official Portuguese archive reproduction request portal for unmicrofilmed or offline diocesan boxes.

### Hard-Won Empirical Lessons & Traps
- **Four Grandparents in One Entry (`~1770–1911`):** Late-18th and 19th-century Portuguese Catholic baptisms typically name the child, both parents (`trades` + `hamlets`), **all four grandparents** (`avós paternos e maternos`) + origin parishes, and godparents. Chain three generations per page.
- **Pre-Seeded Catalog Indexing Traps (`config/archive_traps.json`):** Real national catalogs occasionally cross-index neighboring parishes:
  - `MMV07` -> `PT/AUC/PAR/MMV05` (Liceia, Montemor-o-Velho)
  - `MMV13` -> `PT/AUC/PAR/MMV11` (Tentúgal, Montemor-o-Velho)
  - `PAND04` -> `PT/ADAVR/PAND05` (Avelãs de Cima, Anadia; `PAND04` is Avelãs de Caminho)
  - `PT/TT/RGM/C/0016/368914` -> check `PT/TT/RGM/C/0006/380283` (`liv. 6`, DigitArq typo `16` vs `6`)
- **Historical War Hiatuses (Stop Guessing Bad Ink):** During Masséna's French invasion (`Sep 8, 1810 – Feb 17, 1811` in Covões/Bairrada), parish marriage books went blank. Priests later reconstructed acts on stamped tax paper (*papel selado*, July 1811). Stepping *before* the gap (`Feb 24, 1800`) recovers intact couples immediately.
- **`Digo:` Corrections & Surname Emergence:** Watch for inline priest corrections (*"digo"* = "I mean...") before copying a misspoken grandparent name. Early 1700s compound surnames frequently crystalize at a single marriage combining paternal/maternal names.
- **Notarial Side Doors & Offline Ceilings:** When parish books start late (`post-1650/1690`), pivot to *Tabeliães* dowries/inventories, *Tombos* (monastery estate rolls), UC student dossiers, Inquisition depositions, and—offline only—Coimbra diocesan boxes or Vatican Apostolic Archive (`AAV`) marriage dispensations.

### How This Generalizes to Western & Southern Europe
The exact same Parish + Bishop Duplicate + Notarial + Emigration Passport pattern works across:
- **Spain / Latin America:** [PARES](https://pares.mcu.es/) (indies passenger lists, noble *pleitos*), diocesan *dispensas matrimoniales*, FamilySearch unindexed Spanish/Mexican church books (`Full-Text Search`).
- **Italy:** [Portale Antenati](https://antenati.cultura.gov.it/) (Napoleonic *Stato Civile* + post-1865 civil acts + *allegati* marriage packets naming 4 grandparents and death certificates of parents!).
- **France / Belgium:** Departmental archive portals (*Archives départementales* — *état civil*, tables décennales, *registres matricules* military sheets) alongside **Geneanet** (treat user trees as leads only).
- **Germany / Austria / Central Europe:** [Matricula Online](https://data.matricula-online.eu/) (Catholic dioceses, free) & [Archion](https://www.archion.de/) (Protestant, paid).

---

## 2. China & Sinophone (+ Generalizable East/Southeast Asian Diaspora)

### Essential Free & Institutional Resources
- **[Shanghai Library Genealogy Catalog](https://jiapu.library.sh.cn/):** Premier public catalog of Chinese *zupu* / *jiapu* clan genealogies worldwide.
- **Guangdong Provincial Flagships:** Zhongshan Library digital indexes (`ZSLib`), Guangzhou Library reference desk, university special collections (**Sun Yat-sen University**, **Jinan University**).
- **University Missionary & Sociology Archives (The "Side-Door" Goldmine):** When civil registries are bombed or lost (`1930s–1950s`), check 1920s–1940s sociological/medical/missionary surveys in Western university libraries: e.g., **UC Berkeley**, **Yale Divinity Library**, **Haverford College** (`William W. Cadbury Papers`, confirmed up to `500` free PDF scan pages/year of pre-1949 Lingnan/Ha-to school lists and letters).
- **[My China Roots](https://www.mychinaroots.com/):** Specialized diaspora bridge; check participating public/university library cards (`mychinarootslibrary.com`) for free access before paying.
- **Physical Clan Halls (*Huiguan* / *Tong乡会*) & Overseas Tombstones:** San Francisco Chinatown, Lima, Havana, Penang, Singapore, Honolulu, and Hong Kong cemetery stones often preserve exact village coordinates (**县 / 镇 / 村 *jiguan***) lost in English immigration files.

### Hard-Won Empirical Lessons & Traps
- **Romanization Is Ambiguous—Get Exact Hanzi First:** Pinyin/Cantonese romanizations (`Li`, `Chen`, `Baishan`, `Panyu`) collapse dozens of unrelated villages and surname lineages. **Call living elders first** to obtain handwritten Traditional Chinese characters (`繁体字`) + village nicknames (`旧村名` like pre-1911 `桂苑`) before searching catalogs.
- **Value "Honest Zero" Library Replies:** When Guangzhou Library, Jinan University, and Sun Yat-sen University run catalog checks for your village *zupu* and return **zero hits**, log those zeros immediately! That saves years of waiting on provincial shelves and redirects attention to home-village elders and specific diaspora hubs (e.g., Zhongshan / Baishan).
- **Connector-Line Paleography (`Class_E_Geom`):** Traditional vertical pedigree charts print sibling lines millimeters apart across spread folds. Always check bounding boxes and page headers carefully before claiming descent across multi-row clan spreads.
- **Avoid False Overseas Chinese Surname Clusters:** Common romanized surnames (`Lee`, `Li`, `Chan`) in Latin America/Caribbean (`e.g., 1950 Puerto Rico census`) frequently belong to unrelated lineages—always check primary household censuses and DNA triangulation (`> 15 cM`) first.

### How This Generalizes to East & Southeast Asia
- **NARA Chinese Exclusion Case Files (US):** Wealth of sworn testimonies, photos, witness maps, and ancestral village diagrams—frequently searchable via FamilySearch & NARA catalogs.
- **Korea (*Jokbo*) & Japan (*Koseki*):** Same clan-register + ancestral village seat (*bon-gwan* / *honseki*) + diaspora arrival pattern; family registers are strictly guarded by living-relative privacy laws and often require direct descendant petitions.

---

## 3. Russia & Post-Soviet (+ Generalizable Slavic & Eastern Europe)

### Essential Free Primary Archives
- **[Familio.org](https://familio.org/):** Essential free pre-revolutionary village & *uezd* / *uyezd* / parish geography matcher (`Russia`, `Ukraine`, `Belarus`) mapping defunct Soviet-era hamlets back to Imperial Orthodox church parishes (*metricheskie knigi*).
- **[Yandex Archives (`ya.ru/archive`)](https://ya.ru/archive):** AI HTR full-text search across digitized 19th-century Orthodox metric books, *revizskie skazki* (soul tax censuses), and Moscow/regional archives—**free** (treat HTR strings as unconfirmed leads; ALWAYS read the actual attached folio scan!).
- **[VGD.ru](https://vgd.ru/) (All-Russian Family Tree Forums):** Indispensable human regional researcher community—your primary bridge when regional archives block non-Russian users.
- **Repression & Military Portals (20th Century):**
  - **[OpenList](https://openlist.wiki/)** & Memorial (`lists.memo.ru`): Victims of political repression with arrest dates, patronymics, birth villages, and case file numbers.
  - **[gwar.mil.ru](https://gwar.mil.ru/):** World War I Imperial Russian army casualty, hospital, and decoration cards.
  - **[Pamyat Naroda (`pamyat-naroda.ru`)](https://pamyat-naroda.ru/):** World War II (`1941–1945`) Soviet military mobilization cards (e.g., Tula mobilization lists), award citations, and unit maps.
  - **Digitized Local Newspapers & Factory Ledgers:** Municipal/industrial papers (such as Vyksa's *Kommunar*), forestry/ironworks (`obrok`, factory rolls), and *svyato-troitskaya* parish metric books.

### Hard-Won Empirical Lessons & Traps
- **Bypass `+7` SMS Paywalls/Geo-Gates Without Breaking Rules:** Several Russian provincial portals (such as `kaisa.ru`) require a Russian `+7` phone SMS verification code. Never try to spoof verification; pivot cleanly to `VGD.ru` regional threads, `Familio.org`, `Yandex Archives`, or verified local researchers on `VGD`.
- **Two Calendars + Patronymics:** Pre-1918 Julian dates trail Gregorian dates (`+12` days in 1800s, `+13` days in 1900s). Verify exact patronymics (`Ivanov` vs `Ivanovich`) alongside *soslovie* (estate: peasant, *meshchanin*, factory worker) to prevent false village merges.

### How This Generalizes to Slavic & Central/Eastern Europe
- **Poland:** [Geneteka](https://geneteka.genealodzy.pl/) (volunteer index) + [Szukaj w Archiwach](https://www.szukajwarchiwach.gov.pl/) (free state archive scans).
- **Czechia / Slovakia:** Free regional portals ([Acta Publica](https://www.mza.cz/actapublica/), Litoměřice, Zámrsk) + FamilySearch church books.
- **Ukraine & Belarus:** `Familio.org`, FamilySearch DGS reels (CDIAK Kyiv, Lviv, Minsk), and post-2022 state archive digital viewers.

---

## 4. Universal Immigrant Playbook, Genetic DNA & Commercial Site Ranking

### Arrival-Country-First Backward Chaining
Every immigrant branch (`Portugal -> Brazil/US`, `Guangdong -> Peru/Fiji/US`, `Russia -> US/Israel/Germany`) uses the same **anchor-before-ocean** rule:
1. Never search the Old Country village until **arrival-country records exhaust exact hometown + original surname spelling**: death certificates, marriage applications, 1950/1940 US Census, Social Security `SS-5` applications, alien registration (`A-files`), naturalization declarations/petitions, WWI/WWII draft cards, and ship manifests (`Ellis Island` / `Castle Garden` / *Passaportes* of Coimbra & Lisbon).
2. Trace the historical **FAN Club** (Friends, Associates, Neighbors): witness names on US naturalizations, Chinese clan-association sponsors, or Brazilian/Portuguese *padrinhos* frequently come from the exact adjacent street in the home village.

### Genetic Genealogy Rules (`tools/` CSV & Browser Discipline)
1. **Test Oldest Living Parents/Aunts First:** One tested parent splits `996` autosomal cousin matches cleanly into paternal vs. maternal sides (`e.g. 456 shared paternal vs. 536 non-paternal`).
2. **Require Three-Way Chromosome Triangulation (`> 15 cM`):** Never trust automated green tree hints or tiny `< 15 cM` isolated segments in endogamous villages (where runs of homozygosity create braided background noise). Confirm 3+ independent cousins overlap the exact same start/end Mb coordinates on a named chromosome (`e.g. 37.5 cM on Chr 15`).
3. **Beware Genomic Map Traps:** Flag excess-IBD regions (`15q11–q13` low marker density inflating `~14 cM` false spans) and centromeric gaps (`~24 Mb` blank span on `Chr 1` bridging unrelated segments). Look up these traps automatically via `config/archive_traps.json`.

### Honest Commercial Platform Ranking (Based on 6-Window Production Audit)

| Tier | Platforms | What Actually Worked | Hard Limits & Warnings |
| --- | --- | --- | --- |
| **Tier 1: Free Primary Hubs** | `Tombo.pt`, `Digitarq`/`ANTT`, `AUC`, `ADAVR`, `FamilySearch Full-Text Search`, `Shanghai Lib`, `ZSLib`, `Familio.org`, `Yandex Archives`, `OpenList`, `gwar.mil.ru`, `Pamyat Naroda` | Highest return on real primary images ($0); AI Full-Text Search unlocks unindexed wills/deeds; Yandex AI indexes Russian church books for free. | **Never** treat **FamilySearch Global Tree** as primary (strangers merge lines overnight). Exclude offline boxes (`AUC` boxes, Vatican `AAV`, rural *zupu*). |
| **Tier 2: Commercial Subscriptions & DNA Specialists** | **Ancestry**, **MyHeritage**, **23andMe**, **Geneanet**, **My China Roots**, **FamilyTreeDNA / YFull** | **Ancestry:** US censuses, manifests, North American DNA pool.<br>**MyHeritage:** **One-to-Many Chromosome Browser**, CSV segment exports, AutoClusters, European diaspora inbox (e.g., `1950` US Census + `1941` Tula card).<br>**23andMe:** Cleanest ethnicity breakdown + Asian/diaspora matches.<br>**FTDNA/YFull:** Deep Y-DNA (`e.g. I-Y7140`) & mtDNA trees. | **MyHeritage Complete Documentary Audit Verdict:** `85.0%` (`2,832/3,330`) hints were recycled user trees; `0/80` matched records were direct ancestors; `4/4` Porto marriages false homonyms; `0` pre-1880 PT/RU/CN hits; `OldNews` still paywalled Gazettes; `Ethnicity v2.5` skewed East Asian (`64.3%` vs `51.3%`); GEDCOM exporter splits UTF-8 across `CONC`. **Playbook:** Sprint `1 month` or discounted promo strictly to export DNA CSVs + message cousins, then disable auto-renew. |
| **Tier 3: Fragile, Echo & Geo-Gated** | **Geni**, **Filae**, **KleioBase**, **Kinroll**, **Banyan**, **Zovo**, **`kaisa.ru`** | Quick lead-spotting only. | `Geni`/`Filae` loop unverified trees back into hints; **`Kinroll` vanished from DNS completely** (never store your master tree only on a SaaS site!); `kaisa.ru` blocks non-`+7` phones. |
