#!/usr/bin/env python3
"""Unified CLI entry point for archivist-harness (`archivist` and `archivist-mcp`)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT_DIR / "tools"
sys.path[:0] = [str(folder) for folder in (TOOLS_DIR, ROOT_DIR) if str(folder) not in sys.path]

from archivist_harness import __version__  # noqa: E402
from archivist_harness import mcp_server as mcp  # noqa: E402
import acts  # noqa: E402
import book_cards as bc  # noqa: E402
import gedcom_history as gh  # noqa: E402
import harness_io as hio  # noqa: E402
import held_pictures as hp  # noqa: E402
import init_vault as iv  # noqa: E402
import lessons as ls  # noqa: E402
import not_entered as ne  # noqa: E402
import paleo_crop as pc  # noqa: E402
import paleographic_freeze as pf  # noqa: E402
import preflight as gate  # noqa: E402
import quote_check as qc  # noqa: E402
import readback as rb  # noqa: E402
import research_tasks as rt  # noqa: E402
import same_facts as sf  # noqa: E402
import steward as st  # noqa: E402
import tree_check as tc  # noqa: E402
import vault_index as vi  # noqa: E402

# Commands that have their own options: `archivist NAME --help` shows them.
FORWARDED = {
    "before": gate.main, "tree-check": tc.main, "lessons": ls.main, "gedcom": gh.main, "task": rt.main, "paleo": pf.main,
    "crop": pc.main, "steward": st.main, "quote-check": qc.main, "same-facts": sf.main, "acts": acts.main, "held": hp.main, "book": bc.main,
    "readback": rb.main, "not-entered": ne.main,
}
TAKES_JSON = {"before", "tree-check", "lessons", "quote-check", "same-facts", "acts", "held", "book", "readback", "not-entered"}
TAKES_VAULT = {"before", "task", "paleo", "crop", "steward", "acts", "held", "book", "not-entered"}

CLI_COMMANDS: list[dict[str, str]] = [
    {"name": "init", "summary": "Make a local genealogy vault (with --demo: sample data).", "example": "archivist init --vault vault --demo"},
    {"name": "lessons", "summary": "The few rules that matter for one step: search, read, link, write, publish or handoff.",
     "example": "archivist lessons --step read"},
    {"name": "before", "summary": "A gate to run before a risky step: search, read, link, write or publish. Answers GO (0), STOP (2) or ASK (3).",
     "example": "archivist before search --register CNT14/3 --years 1700-1710 --person 'Rosa Papoila'"},
    {"name": "tree-check", "summary": "Probable errors in a GEDCOM file: children on the wrong marriage, copied dates, impossible ages, duplicates, cards of one name that do not agree, living people.",
     "example": "archivist tree-check vault/sample_tree.ged"},
    {"name": "quote-check", "summary": "Compare quotations in a note, a report or a tree with the text that you typed from the page.",
     "example": "archivist quote-check --page typed_page.txt --quote 'filho de Tomé Papoila'"},
    {"name": "same-facts", "summary": "Names, numbers and dates of a shortened or translated text that do not stand in the old text.",
     "example": "archivist same-facts vault/stage_a/README_Sample_Dossier.md typed_page.txt"},
    {"name": "readback", "summary": "Compare your own tree (FILE) with the one exported from a website (EXPORT): wrong parents and dates first, then what is missing. With --root only one person and the ancestors. Also compares two editions. FILE alone: the numbers that the website must show.",
     "example": "archivist readback vault/sample_tree.ged"},
    {"name": "not-entered", "summary": "Which facts of your reports are not in the tree yet? Compares the table \"Facts for the tree\" at the end of each report with the tree. --table prints the empty table.",
     "example": "archivist not-entered --gedcom vault/sample_tree.ged --vault vault"},
    {"name": "acts", "summary": "List a register once, act by act (new), check the list (check), and compare all acts with the tree and with the empty searches (match).",
     "example": "archivist acts match --gedcom vault/sample_tree.ged --vault vault"},
    {"name": "held", "summary": "Is this page saved already? Looks in the vault and in other folders, by shelf code in any spelling, film number, file name or content.",
     "example": "archivist held CNT14/3 m0012 --vault vault"},
    {"name": "book", "summary": "The card of a register: years, lost years, pictures, which leaf is on which picture, film, what else it holds, public index. Change it with --set.",
     "example": "archivist book CNT14/3 --vault vault"},
    {"name": "search", "summary": "Search the vault (Latin and Chinese text) and check for known shelf-code traps.",
     "example": "archivist search 'Silva 1824' --vault vault"},
    {"name": "task", "summary": "Reserve pages, say what came out, and keep what was put off: claim, checkpoint, renew, release, expect, reconcile-expired, status.",
     "example": "archivist task claim --owner ana --question 'Baptisms 1700-1710' --resource register:CNT14/3:1700-1710"},
    {"name": "paleo", "summary": "Log readings of old handwriting and close disputed passages: check, record-attempt, blind-packet, settle, unfreeze, list, summary, audit-drift.",
     "example": "archivist paleo summary --vault vault"},
    {"name": "crop", "summary": "Enlarged crops of page pictures (needs Pillow): crop, materialize; and audit-storage, which finds files that do not belong in the vault.",
     "example": "archivist crop audit-storage --vault vault"},
    {"name": "gedcom", "summary": "Undo files and checks for a new version of a tree: create-patch, verify-patch, audit-gedcom, stage-b-preflight.",
     "example": "archivist gedcom audit-gedcom vault/sample_tree.ged"},
    {"name": "audit-gedcom", "summary": "Short form of `gedcom audit-gedcom`: broken links, loops, lines that stand twice, cut letters, and with --public-check living people.",
     "example": "archivist audit-gedcom vault/sample_tree.ged --public-check"},
    {"name": "steward", "summary": "Look after the vault: audit, dream (writes a daily report), eval (tests the harness itself).", "example": "archivist steward audit --vault vault"},
    {"name": "traps", "summary": "Check a text for shelf codes that are known to be wrong for a place.", "example": "archivist traps 'Liceia MMV07'"},
    {"name": "classify-model", "summary": "Is this AI model strong enough to read old handwriting?", "example": "archivist classify-model claude-fable-5-2"},
    {"name": "playbook", "summary": "Print a guide: evidence, handwriting, choice of model, or regional archives.", "example": "archivist playbook evidence_protocol"},
    {"name": "mcp", "summary": f"Run the local MCP server on stdio ({len(mcp.TOOLS)} tools, {len(mcp.PROMPTS)} prompts, {len(mcp.RESOURCES)} resources).",
     "example": "archivist mcp"},
]
EXIT_CODES = {
    "0": "done, or GO",
    "1": "done, and problems were found",
    "2": "STOP, refused or not possible; the reason is printed",
    "3": "ASK: a person must decide",
}


def describe_manifest() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "name": "archivist-harness",
        "version": __version__,
        "zero_network": True,
        "cli_commands": CLI_COMMANDS,
        "mcp_tools": [{"name": t["name"], "title": t["title"], "annotations": t["annotations"]} for t in mcp.TOOLS],
        "mcp_prompts": [p["name"] for p in mcp.PROMPTS],
        "mcp_resources": [r["uri"] for r in mcp.RESOURCES],
        "exit_codes": EXIT_CODES,
    }


def _build_parser() -> argparse.ArgumentParser:
    p = hio.Parser(
        prog="archivist",
        description="Evidence-first AI genealogy CLI and local stdio MCP server.",
        epilog="Exit codes: " + "; ".join(f"{code} = {meaning}" for code, meaning in EXIT_CODES.items()) + ".",
    )
    p.add_argument("--version", action="store_true", help="Print package version and exit.")
    p.add_argument("--describe", action="store_true", help="Print machine-readable command & MCP capability schema.")
    p.add_argument("--json", action="store_true", help="Format output as JSON where supported.")
    sub = p.add_subparsers(dest="cmd")

    sub.add_parser("mcp", help="Run newline-delimited JSON-RPC 2.0 MCP server on stdio.")

    p_init = sub.add_parser("init", help="Initialize a local genealogy vault.")
    p_init.add_argument("--vault", type=hio.from_home, default=hio.default_vault())
    p_init.add_argument("--demo", action="store_true")

    p_search = sub.add_parser("search", help="Search the local vault SQLite FTS5 index.")
    p_search.add_argument("query")
    p_search.add_argument("--vault", type=hio.from_home, default=hio.default_vault())
    p_search.add_argument("--limit", type=int, default=8)
    p_search.add_argument("--rebuild", action="store_true")

    p_traps = sub.add_parser("traps", help="Check text for archival catalog traps.")
    p_traps.add_argument("text")

    p_cls = sub.add_parser("classify-model", help="Classify a paleographic model ID.")
    p_cls.add_argument("model_id")

    p_aud = sub.add_parser("audit-gedcom", help="Audit a GEDCOM file offline.")
    p_aud.add_argument("gedcom")
    p_aud.add_argument("--public-check", action="store_true")
    p_aud.add_argument("--living-cutoff", type=int, metavar="YEAR")

    p_pb = sub.add_parser("playbook", help="Read a bundled protocol or regional playbook.")
    p_pb.add_argument("topic", choices=sorted(mcp.PLAYBOOK_TOPICS.keys()))
    p_pb.add_argument("--section", default="")

    summaries = {c["name"]: c["summary"] for c in CLI_COMMANDS}
    for name in FORWARDED:
        sub.add_parser(name, help=summaries[name].replace("%", "%%"))
    return p


def _forwarded(raw: list[str]) -> tuple[str, list[str]] | None:
    """The command and its arguments. --json and --vault may stand before the command as well."""
    lead = list(raw)
    options: list[str] = []
    while lead and lead[0] not in FORWARDED:
        if lead[0] == "--json" or lead[0].startswith("--vault="):
            options.append(lead.pop(0))
        elif lead[0] == "--vault" and len(lead) > 1:
            options.append(f"--vault={lead[1]}")
            del lead[:2]
        else:
            return None
    if not lead:
        return None
    name, rest = lead[0], lead[1:]
    rest += [o for o in options if name in (TAKES_JSON if o == "--json" else TAKES_VAULT)]
    return name, rest


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if call := _forwarded(raw):
        return int(FORWARDED[call[0]](call[1]))

    parser = _build_parser()
    args = parser.parse_args(raw)

    if args.version:
        print(__version__)
        return 0
    if args.describe:
        print(json.dumps(describe_manifest(), indent=2, ensure_ascii=False))
        return 0
    if not args.cmd:
        parser.print_help()
        return 0
    if args.cmd == "mcp":
        return mcp.main()
    if args.cmd == "init":
        res = iv.initialize_vault(Path(args.vault), demo=args.demo)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "search":
        v = hio.require_vault(Path(args.vault))
        if args.rebuild:
            vi.build_index(v)
        print(json.dumps(vi.search_vault(v, args.query, limit=args.limit), indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "traps":
        traps = hio.detect_archive_traps(args.text)
        print(json.dumps({"query": args.text, "trap_count": len(traps), "traps": traps}, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "classify-model":
        fam, tier, rank = pf.classify_model(args.model_id)
        print(json.dumps({"model_id": args.model_id, "family": fam, "tier": tier, "rank": rank}, indent=2))
        return 0
    if args.cmd == "audit-gedcom":
        rep = gh.audit_gedcom(Path(args.gedcom), public_check=args.public_check, living_cutoff_year=args.living_cutoff)
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return gh.audit_exit_code(rep)
    if args.cmd == "playbook":
        rel, _ = mcp.PLAYBOOK_TOPICS[args.topic]
        content = hio.read_text_verified(hio.resolve_asset(rel))
        if args.section:
            content = mcp._filter_markdown_sections(content, args.section)
        print(content)
        return 0
    return 1


def mcp_main() -> int:
    return mcp.main()


if __name__ == "__main__":
    raise SystemExit(main())
