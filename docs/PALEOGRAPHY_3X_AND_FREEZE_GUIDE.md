# 3x Paleography & The Two-Frontier-Model Freeze Guide

Vision models do not fail on old parish registers because they lack vocabulary. They fail because users drop a 4,000-pixel archival spread into a single prompt and expect sharp letter reading, then keep re-prompting the same blurred JPEG when the first guess looks shaky.

This harness solves both sides: **how to prompt for real paleographic technique**, and **when to freeze automatically before infinite AI flip-flopping wastes your time**.

---

## Part A: The Five Paleographic Techniques You Must Explicitly Prompt For

Default vision prompts skim downsampled images and substitute statistical training priors (turning `Simões` into `Santos`). Require all five steps inside every difficult transcription prompt:

1. **Full-Folio Structural Framing First:** Confirm archive code, volume title, year header, folio side (`recto`/`verso`), column structure, and whether the act continues onto the next leaf *before* cropping.
2. **`2x–6x` Ephemeral Contrast (`CLAHE`) Crops:** Use `tools/paleo_crop.py` to generate zoomed local-contrast crops in `/tmp/` while persisting only `< 1 KB` `crop_spec.json` recipes in your vault:
   ```bash
   python3 tools/paleo_crop.py crop --vault vault --master primaries/folio_12r.jpg \
     --bbox 0.10,0.22,0.85,0.48 --scale 3.0 --enhance clahe --spec-out crops/folio_12r_entry3.json
   ```
3. **In-Situ Same-Scribe Exemplar Letters:** Force the model to locate **3–5 crystal-clear words written by the same clerk on that same page** containing the disputed letters (`S`, `r/z`, `n/u`, diacritic tildes) and compare terminal strokes explicitly.
4. **Separate Literal Ink from Normalized Spelling:** Record exact quill letters (`Frz`, `Glz`, `y[sabel]`, `[damaged]`) on one line and modern normalized spelling below. Never allow the model to fill omitted parents or surnames from your GEDCOM tree.
5. **Column & Line-Connector Geometry (`Class_E_Geom`):** On multi-column parish registers or Chinese *zupu* branch diagrams, trace explicit entry dividers and connector lines so neighboring rows never bleed across households.

---

## Part B: The Anti-Flip-Flop Freeze Policy (`tools/paleographic_freeze.py`)

When an image is genuinely blotted, worm-eaten, compressed, or faded, repeating prompts within one model family creates **"model roulette"**—oscillating between two plausible spellings (`Anes` vs. `Ares`) while fabricating `95%` confidence.

Our `schema_version: 2` ledger breaks infinite loops with four mechanical gates:

### 1. Benchmark-Anchored Flagship Default & Sub-Frontier Anti-Dilution
- Only **`tier_1_sota_paleography`** flagship multimodal models (paired with `3x` cropped technique) count toward frontier adjudication passes.
- Sub-frontier speed/budget models (`Flash`, `Haiku`, `Sonnet`, `Mini`, `Nano`, `DeepSeek`, small local weights) and standalone `HTR`/`OCR` systems (`TraPrInq`, `McCATMuS`, `Kraken`, `Tesseract`) are **great for fast batch screening** and finding which page holds a surname—but `--strict-preflight` blocks them (`exit 2`) from diluting or tie-voting Tier-1 paleography readings.

### 2. Pre-Read Preflight & One Pass Per Family Cap
Before rereading a disputed span:
```bash
python3 tools/paleographic_freeze.py check --vault vault \
  --span-id SPAN-01 --image-sha256 <64-hex> \
  --model 'Gemini 4 Neon' --strict-preflight
```
Once a Tier-1 model family records a `3x` reading on that `image_sha256`, **no model in that same family may reread those same pixels again**.

### 3. Zero-Leak Blind Cross-Family Peer Packet
To test a doubtful reading in a rival frontier family without anchoring bias, generate a sanitized blind packet:
```bash
python3 tools/paleographic_freeze.py blind-packet --vault vault \
  --span-id SPAN-01 --for-family anthropic-claude-frontier --json
```
The tool strips `frontier_attempts`, `default_reading`, `confidence_rationale`, and sanitizes `[bracketed]`/`'quoted'` candidate hints from `field_scope`.

### 4. Automatic Freeze & External Pivot
- Once **two independent Tier-1 frontier families** disagree or hedge on the same `image_sha256`, `record-attempt` automatically sets status to **`frozen`**, preserves both candidate spellings in the record, and stops further LLM rereads.
- On our 377-span reference ledger: `167` spans stayed frozen with preserved candidates, `152` queued cleanly for blind peer review, and `58` settled cleanly via external anchors.

---

## Part C: Five Solid Anchors & Three Legal Unfreeze Gates

Instead of begging an AI to squint harder at a `frozen` span, pivot immediately to one of the **Five Solid-Catching Anchor Classes** (`paleographic_freeze.py settle`):

1. **`Class_H` (External Primary Witness):** Independent notarial deed, dowry, probate inventory, tax roll, university matriculation, or chancery record naming the same person unambiguously.
2. **`Class_G_I` (Collateral / Flanking Control):** Sibling baptisms (written on cleaner days by a steadier hand), flanking quire entries, or recurring godparents/witnesses.
3. **`Class_F` (Volume Metadata):** Book date bounds or sequential folio stamping resolving `1761` vs. `1771`.
4. **`Class_K` (Chronology & Letter Math):** Age impossibility checks, abbreviation length counts (`Antam Dolinça` vs. `António de Oliveira`).
5. **`Class_E_Geom` (Crop Geometry):** Re-aligning bounding boxes across column dividers.

A `frozen` span may reopen (`paleographic_freeze.py unfreeze`) **ONLY** under three strict gates:
1. **`better_capture`:** A genuinely new higher-resolution/uncompressed scan producing a **strictly different 64-hex `image_sha256`**.
2. **`frontier_advance`:** A documented next-generation SOTA model advance passing independent paleography benchmarks (checked once monthly—never daily reruns).
3. **`external_evidence`:** An independent primary record settling the reading (`-> settled_by_anchor`).
