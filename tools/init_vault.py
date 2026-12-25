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
1 NAME Manuel /Silva/
1 SEX M
1 BIRT
2 DATE 14 MAY 1798
2 PLAC River Parish, Portugal
1 FAMS @F1@
0 @I2@ INDI
1 NAME Maria /Costa/
1 SEX F
1 BIRT
2 DATE 02 FEB 1802
1 FAMS @F1@
0 @I3@ INDI
1 NAME Jose /Silva/
1 SEX M
1 BIRT
2 DATE 10 MAR 1826
1 FAMC @F1@
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
1 MARR
2 DATE 24 FEB 1824
0 @I4@ INDI
1 NAME Ivan /Sokolov/
1 SEX M
1 BIRT
2 DATE 1860
2 PLAC Mill Town, Russia
0 @I5@ INDI
1 NAME Wei /Chen/
1 SEX M
1 BIRT
2 DATE 1895
2 PLAC Harbor County, Guangdong, China
0 TRLR
"""


def initialize_vault(target_dir: Path, *, demo: bool = False) -> dict[str, object]:
    for sub in ("primaries", "stage_a", "patches", "crops"):
        (target_dir / sub).mkdir(parents=True, exist_ok=True)

    if not (target_dir / "Negative_Searches.md").exists():
        neg = [
            "# Searches Without a Result",
            "",
            "An empty search covers only these pictures, this size and these names. Another question may need the same book again.",
            "",
            "| Date | Register | Years, first and last picture | How, and at what size | Result, and for which names | What it does not rule out |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        if demo:
            neg.append("| 2026-12-01 | Sample Parish, marriages | 1810-1812, pictures 1-64 | page by page at full size | not found, for Manuel Silva and Maria Costa | pictures 33 and 34 are unreadable; a wedding in the parish of the bride |")
            neg.append("| 2026-12-02 | Sample provincial library, clan catalogue | whole catalogue, by surname | question to the librarian | no book of the clan Chen from this village | books that stand under another village name |")
        hio.write_text_atomic(target_dir / "Negative_Searches.md", "\n".join(neg) + "\n")

    if not (target_dir / "Correspondence_Tracker.md").exists():
        corr = [
            "# Multilingual Correspondence Tracker",
            "",
            "| Thread ID | Institution / Role | Language | Sent UTC | State | Next Action |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        if demo:
            corr.append("| T-DEMO-01 | Parish Archivist (Sample) | Portuguese | 2026-11-20 | Pending reply | Wait 21 days before polite follow-up |")
        hio.write_text_atomic(target_dir / "Correspondence_Tracker.md", "\n".join(corr) + "\n")

    shield_ex = target_dir / "Living_Shield_Config.example.json"
    if not shield_ex.exists():
        hio.write_json_atomic(shield_ex, {
            "_note": "Copy to living_shield_patterns.json (kept in .gitignore) and add regular expressions for the names, e-mail addresses and streets of living relatives. allowed_patterns are harmless matches.",
            "forbidden_patterns": ["ExampleLivingPersonName", "123 Example Street"],
            "allowed_patterns": [],
        })

    if not (target_dir / "claims.json").exists():
        claims = {
            "schema_version": 1,
            "claims": [
                {
                    "claim_id": "C-DEMO-01",
                    "title": "Synthetic demo marriage: Manuel Silva x Maria Costa (River Parish, 1824)",
                    "status": "supported",
                    "evidence_layers": {
                        "source": "Synthetic Demo Parish Register p. 12",
                        "literal_reading": "Manoel Sa co Maria Costa",
                        "relationship": "Explicit husband and wife",
                    },
                },
                {
                    "claim_id": "C-DEMO-02",
                    "title": "Synthetic demo Mill Town parish bridge for Ivan Sokolov (c. 1860)",
                    "status": "hypothesis",
                    "missing_test": "Check regional church register or Mill Town factory ledger",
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
                "field_scope": "Page 12 witness surname 'S[ilva/ousa]' beside entry 3",
                "status": "needs_second_frontier",
                "frontier_attempts": [
                    {
                        "model_id": "Gemini 4 Neon",
                        "family": "google-gemini-frontier",
                        "tier": "tier_1_sota_paleography",
                        "benchmark_rank": 45,
                        "image_sha256": "a" * 64,
                        "reading": "S[ilva]",
                        "technique": "3x CLAHE crop + allograph exemplar check",
                        "confidence_level": "medium",
                        "confidence_rationale": "Terminal descender ink is faded across water stain.",
                        "extracted_at_utc": hio.utc_stamp(),
                        "weighed_in_adjudication": True,
                    }
                ],
                "candidate_readings": ["S[ilva]"],
                "authoritative_assessment": {
                    "default_reading": "S[ilva]",
                    "model_id": "Gemini 4 Neon",
                    "confidence_level": "medium",
                },
            })
        hio.write_json_atomic(target_dir / "Paleographic_Freeze_Ledger.json", {
            "schema_version": 2,
            "total_spans": len(spans),
            "counts_by_status": {"needs_second_frontier": len(spans)} if spans else {},
            "spans": spans,
        })

    if demo and not (target_dir / "sample_tree.ged").exists():
        hio.write_text_atomic(target_dir / "sample_tree.ged", DEMO_GEDCOM)

    if demo and not (target_dir / "stage_a" / "README_Sample_Dossier.md").exists():
        hio.write_text_atomic(
            target_dir / "stage_a" / "README_Sample_Dossier.md",
            "# Stage A Sample Findings: Sokolov & Chen Demo\n\nStatus: open\n\n- Mill Town factory ledger lead for Ivan Sokolov (1860).\n- Harbor County village index lead for Wei Chen (1895).\n",
        )

    idx_info = vi.build_index(target_dir)
    return {"vault": str(target_dir), "demo": demo, "index": idx_info}


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Initialize clean Archivist Harness genealogy vault")
    p.add_argument("--dir", "--vault", default=hio.default_vault(), help="Target vault directory")
    p.add_argument("--demo", action="store_true", help="Populate 100% synthetic sample records to test every CLI command immediately")
    args = p.parse_args(argv)
    res = initialize_vault(Path(args.dir).resolve(), demo=args.demo)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
