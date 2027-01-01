#!/usr/bin/env python3
"""Initialize a clean local genealogy research vault (with optional 100% synthetic demo dataset).

Safe to run repeatedly on a new directory; zero network calls and zero personal data.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import acts_index as ai  # noqa: E402
import harness_io as hio  # noqa: E402
import not_entered as ne  # noqa: E402
import vault_index as vi  # noqa: E402
import vault_lookup as vl  # noqa: E402


DEMO_BOOKS = [{
    "code": "CNT14/3", "years": "1698-1715", "lost": ["1706"], "pictures": "1-40", "pair": ["12:11r", "20:19r", "30:29r"], "film": ["7891234+118"],
    "also": ["people confirmed in 1703, on pictures 36-40"], "index": ["https://example.org/sample-index"],
}]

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
# picture, side, act, date, kind, person, partner, father, mother, partner_father, partner_mother, place, sure, reader, remark
DEMO_ACTS = {
    "CNT14/3": (
        ("12", "left", "1", "3 MAY 1701", "baptism", "Zita", "", "Bras Melro", "Rosa Papoila", "", "", "Vila Nova", "yes", "ana", "godmother Ines Cotovia"),
        ("12", "left", "2", "8 MAY 1701", "baptism", "Ivo", "", "Thome Lagarto", "Maria [..]", "", "", "Moinho Velho", "no", "ana", "a stain on the name of the mother"),
        ("12", "right", "1", "16 MAY 1701", "baptism", "Rui", "", "Tome Papoila", "Ines Cotovia", "", "", "Vila Nova", "yes", "ana", ""),
        ("13", "", "", "", ai.UNREADABLE, "", "", "", "", "", "", "", "", "ana", "water"),
        ("14-15", "", "", "", f"{ai.SEARCHED} Bras Melro", "", "", "", "", "", "", "", "", "ana", ""),
    ),
    "Sample Parish, marriages": (
        ("41", "left", "1", "24 FEB 1824", "wedding", "Manoel da Sylva", "Maria da Costa", "Antonio da Sylva", "Josefa Papoila", "Joze da Costa", "Anna [..]", "River Parish", "yes", "ana", ""),
        ("41", "right", "1", "2 MAR 1824", "wedding", "Rui Cotovia", "Luisa Ventoinha", "Bras Cotovia", "Ines Melro", "Tome Ventoinha", "Zita Lagarto", "Mill Town", "yes", "ana", ""),
    ),
}


DEMO_REPORT = f"""# Stage A Sample Findings: Sokolov & Chen Demo

Status: open

- Mill Town factory ledger lead for Ivan Sokolov (1860).
- Harbor County village index lead for Wei Chen (1895).

{ne.TABLE}| @F1@ | Manuel Silva and Maria Costa | wedding | 24 FEB 1824 | Sample Parish, marriages, picture 41 left, act 1 | enter |
| @I2@ | Maria Costa | death | 3 APR 1860 | Sample Parish, burials, picture 12 right, act 2 | enter |
| @I4@ | Ivan Sokolov | baptism | 9 MAY 1860 | Mill Town, baptisms, picture 7 | wait: the page must be read a second time |
"""


def initialize_vault(target_dir: Path, *, demo: bool = False) -> dict[str, object]:
    if others := vl.files_of_another_archive(target_dir):
        # An empty list of readings beside a real one would answer that every page may be read again.
        raise ValueError(f"{target_dir} is no vault, and it holds other files ({', '.join(others[:3])}{', ...' if len(others) > 3 else ''}). Nothing was made there. "
                         "Name a new folder: archivist init --vault NEW_FOLDER. If this archive has its own list of readings and searches, keep to that list.")
    for sub in ("primaries", "stage_a", "patches", "crops", ai.FOLDER):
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
            neg.append("| 2026-12-01 | Sample Parish, marriages | 1823-1825, pictures 30-64 | small previews | not found, for Manuel Silva and Maria Costa | the previews are too small to read a name with certainty |")
            neg.append("| 2026-12-02 | Sample provincial library, clan catalog | whole catalog, by surname | question to the librarian | no book of the clan Chen from this village | books that stand under another village name |")
        hio.write_text_atomic(target_dir / "Negative_Searches.md", "\n".join(neg) + "\n")

    if not (target_dir / vl.FOLDERS_FILE).exists():
        hio.write_text_atomic(target_dir / vl.FOLDERS_FILE, "# Other folders with pictures of registers, one in each line. `archivist held` and the gates look there too.\n")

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

    if demo and not (target_dir / vl.BOOKS_FILE).exists():
        hio.write_json_atomic(target_dir / vl.BOOKS_FILE, {"schema_version": 1, "books": DEMO_BOOKS})

    for book, rows in DEMO_ACTS.items() if demo else ():
        acts = target_dir / ai.FOLDER / ai.file_name(book)
        if not acts.exists():
            hio.write_text_atomic(acts, ai.HEADER.format(book=book) + "".join("\t".join(row) + "\n" for row in rows))

    if demo and not (target_dir / "stage_a" / "README_Sample_Dossier.md").exists():
        hio.write_text_atomic(
            target_dir / "stage_a" / "README_Sample_Dossier.md",
            DEMO_REPORT,
        )

    idx_info = vi.build_index(target_dir)
    return {"vault": str(target_dir), "demo": demo, "index": idx_info}


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    p = hio.Parser(description="Initialize clean Archivist Harness genealogy vault")
    p.add_argument("--dir", "--vault", type=hio.from_home, default=hio.default_vault(), help="Target vault directory")
    p.add_argument("--demo", action="store_true", help="Populate 100% synthetic sample records to test every CLI command immediately")
    args = p.parse_args(argv)
    res = initialize_vault(Path(args.dir).resolve(), demo=args.demo)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
