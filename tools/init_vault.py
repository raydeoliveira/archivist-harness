#!/usr/bin/env python3
"""Initialize a clean local genealogy research vault (with optional 100% synthetic demo dataset).

Safe to run repeatedly on a new directory; zero network calls and zero personal data.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import harness_io as hio  # noqa: E402
import vault_index as vi  # noqa: E402


DEMO_GEDCOM = """0 HEAD
1 SOUR ARCHIVIST_HARNESS_DEMO
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Manuel /Ferreira/
1 SEX M
1 BIRT
2 DATE 14 MAY 1784
2 PLAC Covoes, Cantanhede, Portugal
1 FAMS @F1@
0 @I2@ INDI
1 NAME Maria /da Cruz/
1 SEX F
1 BIRT
2 DATE 02 FEB 1788
1 FAMS @F1@
0 @I3@ INDI
1 NAME Jose /Ferreira/
1 SEX M
1 BIRT
2 DATE 10 MAR 1811
1 FAMC @F1@
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
1 MARR
2 DATE 24 FEB 1808
0 @I4@ INDI
1 NAME Ivan /Petrov/
1 SEX M
1 BIRT
2 DATE 1852
2 PLAC Vyksa, Nizhny Novgorod, Russia
0 @I5@ INDI
1 NAME Chen /Wei-Ming/
1 SEX M
1 BIRT
2 DATE 1898
2 PLAC Zhongshan, Guangdong, China
0 TRLR
"""


def initialize_vault(target_dir: Path, *, demo: bool = False) -> dict[str, object]:
    for sub in ("primaries", "stage_a", "patches", "crops"):
        (target_dir / sub).mkdir(parents=True, exist_ok=True)

    if not (target_dir / "Negative_Searches.md").exists():
        neg = [
            "# Exhausted & Negative Search Log",
            "",
            "| Date | Region / Archive | Volume / Query | Method | Outcome | Next Discriminating Move |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        if demo:
            neg.append("| 2026-12-01 | Portugal / AUC Covoes | Marriages 1810-09 to 1811-02 (war hiatus) | Manual page scan | No acts during invasion | Check pre-invasion Feb 1808 & Jul 1811 stamped reconstructions |")
            neg.append("| 2026-12-02 | China / Provincial Library | Fictional Chen clan catalog | Reference librarian email | Honest zero in provincial collection | Verify village Hanzi with living elders first |")
        (target_dir / "Negative_Searches.md").write_text("\n".join(neg) + "\n", encoding="utf-8")

    if not (target_dir / "Correspondence_Tracker.md").exists():
        corr = [
            "# Multilingual Correspondence Tracker",
            "",
            "| Thread ID | Institution / Role | Language | Sent UTC | State | Next Action |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        if demo:
            corr.append("| T-DEMO-01 | Parish Archivist (Sample) | Portuguese | 2026-11-20 | Pending reply | Wait 21 days before polite follow-up |")
        (target_dir / "Correspondence_Tracker.md").write_text("\n".join(corr) + "\n", encoding="utf-8")

    shield_ex = target_dir / "Living_Shield_Config.example.json"
    if not shield_ex.exists():
        hio.write_json_atomic(shield_ex, {
            "_note": "Copy to living_shield_patterns.json (kept in .gitignore) and add regexes for living relatives' names, emails, or addresses.",
            "living_cutoff_year": 1925,
            "forbidden_patterns": ["ExampleLivingPersonName", "123 Example Street"],
        })

    if not (target_dir / "claims.json").exists():
        claims = {
            "schema_version": 1,
            "claims": [
                {
                    "claim_id": "C-DEMO-01",
                    "title": "Synthetic demo marriage: Manuel Ferreira x Maria da Cruz (Covoes, 1808)",
                    "status": "supported",
                    "evidence_layers": {
                        "source": "Synthetic Demo Registo de Casamento f. 12r",
                        "literal_reading": "Manoel Ferz co Maria da Cruz",
                        "relationship": "Explicit husband and wife",
                    },
                },
                {
                    "claim_id": "C-DEMO-02",
                    "title": "Synthetic demo Vyksa parish bridge for Ivan Petrov (c. 1852)",
                    "status": "hypothesis",
                    "missing_test": "Check Yandex Archives confessional register or Petrov Vyksa revision list",
                },
            ] if demo else [],
        }
        hio.write_json_atomic(target_dir / "claims.json", claims)

    if not (target_dir / "Paleographic_Freeze_Ledger.json").exists():
        spans = []
        if demo:
            spans.append({
                "span_id": "SPAN-DEMO-01",
                "source_id": "S-DEMO-01",
                "image_id": "demo_folio_12r",
                "image_sha256": "a" * 64,
                "field_scope": "Folio 12r witness surname 'S[antos/imoes]' beside entry 3",
                "status": "needs_second_frontier",
                "frontier_attempts": [
                    {
                        "model_id": "Gemini 4 Neon",
                        "family": "google-gemini-frontier",
                        "tier": "tier_1_sota_paleography",
                        "benchmark_rank": 45,
                        "image_sha256": "a" * 64,
                        "reading": "S[antos]",
                        "technique": "3x CLAHE crop + allograph exemplar check",
                        "confidence_level": "medium",
                        "confidence_score": 0.62,
                        "confidence_rationale": "Terminal descender ink is faded across water stain.",
                        "extracted_at_utc": hio.utc_stamp(),
                        "weighed_in_adjudication": True,
                    }
                ],
                "candidate_readings": ["S[antos]"],
                "authoritative_assessment": {
                    "default_reading": "S[antos]",
                    "model_id": "Gemini 4 Neon",
                    "confidence_level": "medium",
                    "confidence_score": 0.62,
                },
            })
        hio.write_json_atomic(target_dir / "Paleographic_Freeze_Ledger.json", {
            "schema_version": 2,
            "total_spans": len(spans),
            "counts_by_status": {"needs_second_frontier": len(spans)} if spans else {},
            "spans": spans,
        })

    if demo and not (target_dir / "sample_tree.ged").exists():
        (target_dir / "sample_tree.ged").write_text(DEMO_GEDCOM, encoding="utf-8")

    if demo and not (target_dir / "stage_a" / "README_Sample_Dossier.md").exists():
        (target_dir / "stage_a" / "README_Sample_Dossier.md").write_text(
            "# Stage A Sample Findings: Petrov & Chen Demo\n\n- Vyksa charcoal factory ledger lead for Ivan Petrov (1852).\n- Zhongshan village lead for Chen Wei-Ming (1898).\n",
            encoding="utf-8",
        )

    idx_info = vi.build_index(target_dir)
    return {"vault": str(target_dir), "demo": demo, "index": idx_info}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Initialize clean Archivist Harness genealogy vault")
    p.add_argument("--dir", default="vault", help="Target vault directory")
    p.add_argument("--demo", action="store_true", help="Populate 100% synthetic sample records to test every CLI command immediately")
    args = p.parse_args(argv)
    res = initialize_vault(Path(args.dir).resolve(), demo=args.demo)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
