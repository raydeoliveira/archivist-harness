#!/usr/bin/env python3
"""Daily Steward audit, nightly Dream synthesis report, and harness self-eval suite.

Runs cleanly with zero paid LLM API calls using local Python 3 stdlib verification.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import tempfile
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_history as gh  # noqa: E402
import harness_io as hio  # noqa: E402
import paleo_crop as pc  # noqa: E402
import paleographic_freeze as pf  # noqa: E402
import research_tasks as rt  # noqa: E402
import vault_index as vi  # noqa: E402


def _is_entered(note: Path) -> bool:
    """A finding counts as entered in the tree when its first lines hold "Status: entered", or its name "integrated"."""
    if "integrated" in note.name.lower():
        return True
    head = "\n".join(hio.read_text_verified(note).splitlines()[:20])
    return bool(re.search(r"^[\s*_#-]*status[\s*_]*:[\s*_]*(?:entered|integrated)\b", head, re.IGNORECASE | re.MULTILINE))


def run_audit(vault: Path) -> dict[str, Any]:
    task_rep = rt.get_status(vault)
    freeze_rep = pf.audit_drift(vault)
    storage_rep = pc.audit_storage(vault)
    idx_rep = vi.verify_index(vault) if vi.db_path_for(vault).exists() else {"ok": False, "reason": "index not built"}

    unintegrated = [f.relative_to(vault).as_posix() for f in sorted((vault / "stage_a").rglob("*.md")) if not _is_entered(f)]

    claims = (hio.read_records(vault / "claims.json", "claims", "claim_id") or {"claims": []})["claims"]
    open_gaps = [
        {"claim_id": c.get("claim_id"), "title": c.get("title"), "status": c.get("status")}
        for c in claims
        if c.get("status") in {"hypothesis", "unresolved", "qualified"}
    ]

    issues = 0
    issues += len(task_rep["overdue"])
    issues += len(task_rep["expired"])
    issues += len(freeze_rep["issues"])
    issues += 0 if storage_rep["clean"] else 1
    issues += 0 if idx_rep.get("ok") else 1

    return {
        "vault": str(vault),
        "issues_total": issues,
        "overdue": task_rep.pop("overdue"),
        "tasks": task_rep,
        "paleography": freeze_rep,
        "storage": {"clean": storage_rep["clean"], "total_bytes": storage_rep["total_bytes"]},
        "index": idx_rep,
        "unintegrated_stage_a": unintegrated,
        "open_proof_gaps": open_gaps,
    }


def _overdue_lines(overdue: list[dict[str, Any]]) -> list[str]:
    if not overdue:
        return []
    rows = [f"- `{row['task_id']}` {row['what']}, due {row['by']}: {hio.clean_excerpt(row['question'], 160)}" for row in overdue]
    return ["## Overdue", "", *rows, "", "`archivist task status` prints the command for each.", ""]


def write_dream_report(vault: Path) -> dict[str, Any]:
    audit = run_audit(vault)
    lines = [
        f"# Daily Steward Dream Report ({hio.utc_stamp()})",
        "",
        f"- **Vault:** `{vault.name}`",
        f"- **Things to look at:** `{audit['issues_total']}`",
        f"- **Overdue: planned runs without a result, results not entered, blocked work:** `{len(audit['overdue'])}`",
        f"- **Reserved work:** `{len(audit['tasks']['active'])}` running, `{len(audit['tasks']['expired'])}` run out",
        f"- **Stage A notes without the line \"Status: entered\":** `{len(audit['unintegrated_stage_a'])}`",
        f"- **Open questions in claims.json:** `{len(audit['open_proof_gaps'])}`",
        f"- **Open passages that a model family has not read yet:** `{json.dumps(audit['paleography']['eligible_second_frontier_by_family'])}`",
        "",
        *_overdue_lines(audit["overdue"]),
        "Are the facts of the notes in the tree? `archivist not-entered --gedcom TREE` compares them.",
        "",
        "## Open questions",
        "",
    ]
    for idx, gap in enumerate(audit["open_proof_gaps"][:5], 1):
        lines.append(f"{idx}. `{gap['claim_id']}` ({gap['status']}): {gap['title']}")
    if not audit["open_proof_gaps"]:
        lines.append("- None in claims.json.")

    out_md = vault / "Daily_Steward_Dream_Report.md"
    hio.write_text_atomic(out_md, "\n".join(lines) + "\n", allow_shrink=True)
    return {"report_path": str(out_md), "audit": audit}


def run_eval() -> dict[str, Any]:
    """Test the tools themselves on an invented vault: search, closed passages, the blind packet and the check of a tree."""
    import init_vault as iv  # noqa: E402

    with tempfile.TemporaryDirectory(prefix="archivist_eval_") as tmp:
        root = Path(tmp) / "vault"
        iv.initialize_vault(root, demo=True)
        vi.build_index(root)

        queries = [
            ("Silva 1824 River Parish", "River Parish"),
            ("Sokolov Mill Town ledger", "Sokolov"),
            ("MMV07 parish", "MMV05"),
            ("Wei Chen", "Chen"),
        ]
        hit1 = 0
        for q, expect_tok in queries:
            if q.startswith("MMV07"):
                res = vi.search_vault(root, q)
                if any(t["correction"] == expect_tok for t in res["trap_warnings"]):
                    hit1 += 1
            else:
                res = vi.search_vault(root, q)
                if res["results"] and expect_tok.lower() in (res["results"][0]["excerpt"] + res["results"][0]["relpath"]).lower():
                    hit1 += 1

        # Anti-dilution & blind-packet leak check
        sub_check = pf.check_preflight(root, span_id="SPAN-DEMO-01", image_sha256="a" * 64, model_id="Gemini 3.8 Flash", strict_preflight=True)
        pkt = pf.generate_blind_packet(root, span_id="SPAN-DEMO-01", for_family="anthropic-claude-frontier")
        no_leak = "[MASKED]" in pkt["blind_scope"] and "ousa" not in json.dumps(pkt)

        # The invented tree passes, and with a person who may be living it does not
        tree = hio.read_verified(root / "sample_tree.ged")
        living = tree.replace(b"0 TRLR", b"0 @LIVING@ INDI\n1 NAME Rui /Melro/\n1 BIRT\n2 DATE 2001\n0 TRLR")
        good, bad = (gh.audit_gedcom_bytes(raw, public_check=True) for raw in (tree, living))
        ged_ok = good["clean"] and not bad["structure_ok"]

        pillars = {
            "retrieval_hit1_and_traps": round(100.0 * hit1 / len(queries), 2),
            "paleographic_anti_dilution": 100.0 if not sub_check["eligible"] else 0.0,
            "blind_packet": 100.0 if no_leak else 0.0,
            "gedcom_firewall": 100.0 if ged_ok else 0.0,
        }
        composite = round(sum(pillars.values()) / len(pillars), 2)
        meaning = "A test of the tools on an invented vault. It says nothing about your research."
        return {"composite_score": composite, "meaning": meaning, "pillars": pillars}


def _build_parser() -> argparse.ArgumentParser:
    p = hio.Parser(prog="archivist steward", description="Daily Steward audit, Dream report, and self-eval (--vault PATH accepted anywhere)")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("audit", help="Exit 0: no problems. Exit 1: problems were found.")
    a.add_argument("--fail-on-issues", action="store_true", help="Exit 2 instead of 1 when there are problems.")

    sub.add_parser("dream")

    sub.add_parser("eval")
    return p


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    vault_raw, clean_argv = hio.extract_vault_arg(argv)
    args = _build_parser().parse_args(clean_argv)
    if args.cmd == "audit":
        rep = run_audit(Path(vault_raw).resolve())
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0 if not rep["issues_total"] else 2 if args.fail_on_issues else 1
    if args.cmd == "dream":
        print(json.dumps(write_dream_report(Path(vault_raw).resolve()), indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "eval":
        res = run_eval()
        print(json.dumps(res, indent=2))
        return 0 if res["composite_score"] == 100.0 else 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
