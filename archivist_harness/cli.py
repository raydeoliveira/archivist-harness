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
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from archivist_harness import __version__  # noqa: E402
from archivist_harness import mcp_server as mcp  # noqa: E402
import gedcom_history as gh  # noqa: E402
import harness_io as hio  # noqa: E402
import init_vault as iv  # noqa: E402
import paleo_crop as pc  # noqa: E402
import paleographic_freeze as pf  # noqa: E402
import research_tasks as rt  # noqa: E402
import steward as st  # noqa: E402
import vault_index as vi  # noqa: E402


CLI_COMMANDS: list[dict[str, str]] = [
    {"name": "mcp", "summary": "Run newline-delimited stdio JSON-RPC 2.0 MCP server (12 tools, 4 prompts, 4 resources)."},
    {"name": "init", "summary": "Initialize a local genealogy vault (optionally with --demo data)."},
    {"name": "search", "summary": "Search the vault with CJK/Latin SQLite FTS5 + archive-trap checks."},
    {"name": "traps", "summary": "Check a query or shelfmark against known archival catalog indexing traps."},
    {"name": "classify-model", "summary": "Classify a model ID into family, paleographic tier, and rank."},
    {"name": "audit-gedcom", "summary": "Audit a GEDCOM file for pointer/cycle/CONC-UTF8/Living-Shield issues."},
    {"name": "playbook", "summary": "Print a bundled evidence, paleography, model-routing, or regional archive playbook."},
    {"name": "paleo", "summary": "Forward directly to tools/paleographic_freeze.py subcommands."},
    {"name": "crop", "summary": "Forward directly to tools/paleo_crop.py subcommands."},
    {"name": "gedcom", "summary": "Forward directly to tools/gedcom_history.py subcommands."},
    {"name": "task", "summary": "Forward directly to tools/research_tasks.py subcommands."},
    {"name": "steward", "summary": "Forward directly to tools/steward.py subcommands."},
]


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
        "exit_codes": {"0": "success", "1": "runtime error", "2": "validation or policy block"},
    }


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="archivist",
        description="Evidence-first AI genealogy CLI and local stdio MCP server.",
    )
    p.add_argument("--version", action="store_true", help="Print package version and exit.")
    p.add_argument("--describe", action="store_true", help="Print machine-readable command & MCP capability schema.")
    p.add_argument("--json", action="store_true", help="Format output as JSON where supported.")
    sub = p.add_subparsers(dest="cmd")

    sub.add_parser("mcp", help="Run newline-delimited JSON-RPC 2.0 MCP server on stdio.")

    p_init = sub.add_parser("init", help="Initialize a local genealogy vault.")
    p_init.add_argument("--vault", default="vault")
    p_init.add_argument("--demo", action="store_true")

    p_search = sub.add_parser("search", help="Search the local vault SQLite FTS5 index.")
    p_search.add_argument("query")
    p_search.add_argument("--vault", default="vault")
    p_search.add_argument("--limit", type=int, default=8)
    p_search.add_argument("--rebuild", action="store_true")

    p_traps = sub.add_parser("traps", help="Check text for archival catalog traps.")
    p_traps.add_argument("text")

    p_cls = sub.add_parser("classify-model", help="Classify a paleographic model ID.")
    p_cls.add_argument("model_id")

    p_aud = sub.add_parser("audit-gedcom", help="Audit a GEDCOM file offline.")
    p_aud.add_argument("gedcom")
    p_aud.add_argument("--public-check", action="store_true")
    p_aud.add_argument("--living-cutoff", type=int, default=1925)

    p_pb = sub.add_parser("playbook", help="Read a bundled protocol or regional playbook.")
    p_pb.add_argument("topic", choices=sorted(mcp.PLAYBOOK_TOPICS.keys()))
    p_pb.add_argument("--section", default="")

    for fwd_name in ("paleo", "crop", "gedcom", "task", "steward"):
        sub.add_parser(fwd_name, help=f"Forward remaining arguments to {fwd_name} CLI.")
    return p


def _forward_tool(cmd: str, rest: list[str]) -> int:
    mapping = {"paleo": pf.main, "crop": pc.main, "gedcom": gh.main, "task": rt.main, "steward": st.main}
    return int(mapping[cmd](rest))


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] in {"paleo", "crop", "gedcom", "task", "steward"}:
        return _forward_tool(raw[0], raw[1:])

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
        return mcp.serve()
    if args.cmd == "init":
        res = iv.initialize_vault(Path(args.vault), demo=args.demo)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "search":
        v = Path(args.vault)
        if args.rebuild or not vi.db_path_for(v).exists():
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
        return 0 if rep["clean"] else 2
    if args.cmd == "playbook":
        rel, _ = mcp.PLAYBOOK_TOPICS[args.topic]
        content = hio.resolve_asset(rel).read_text(encoding="utf-8")
        if args.section:
            content = mcp._filter_markdown_sections(content, args.section)
        print(content)
        return 0
    return 1


def mcp_main() -> int:
    return mcp.serve()


if __name__ == "__main__":
    raise SystemExit(main())
