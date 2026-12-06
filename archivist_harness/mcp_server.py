#!/usr/bin/env python3
"""Zero-dependency newline-delimited JSON-RPC 2.0 stdio MCP server for archivist-harness.

Exposes 12 evidence-first genealogy governance tools, 4 workflow prompts, and
4 bundled reference resources with zero network calls and pure Python 3.11+ stdlib.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
from typing import Any, BinaryIO, TextIO

ROOT_DIR = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import gedcom_history as gh  # noqa: E402
import harness_io as hio  # noqa: E402
import init_vault as iv  # noqa: E402
import paleographic_freeze as pf  # noqa: E402
import research_tasks as rt  # noqa: E402
import steward as st  # noqa: E402
import vault_index as vi  # noqa: E402

from archivist_harness import __version__  # noqa: E402

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MAX_REQUEST_BYTES = 4 * 1024 * 1024
MAX_GEDCOM_BYTES = 2 * 1024 * 1024

PLAYBOOK_TOPICS: dict[str, tuple[str, str]] = {
    "evidence_protocol": ("docs/EVIDENCE_PROTOCOL.md", "Evidence protocol and strict claim-layer attribution rules"),
    "paleography_freeze": ("docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md", "3x CLAHE paleography workflow and Two-Frontier Freeze rule"),
    "model_routing": ("docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md", "Model routing between Tier-1 vision flagships and sub-frontier helpers"),
    "regional_archives": ("docs/REGIONAL_ARCHIVE_PLAYBOOKS.md", "Free primary archive playbooks across Lusophone, Sinophone, Slavic, and immigrant lines"),
    "limitations_escalation": ("docs/LIMITATIONS_AND_HUMAN_ESCALATION.md", "Honest automation boundaries and when to escalate offline to humans"),
    "ordered_prompts": ("prompts/ORDERED_PROMPT_PLAYBOOK.md", "Ordered research loop prompts from orientation to Stage B"),
}

RESOURCES: list[dict[str, str]] = [
    {
        "uri": "archivist://config/archive-traps",
        "name": "Archive Catalog Traps",
        "description": "Verified catalog indexing traps (e.g. MMV07->MMV05, MMV13->MMV11, PAND04->PAND05, RGM/C/0016/368914->liv. 6, Chr 15q11-q13).",
        "mimeType": "application/json",
        "_asset": "config/archive_traps.json",
    },
    {
        "uri": "archivist://docs/evidence-protocol",
        "name": "Evidence Protocol",
        "description": "Layer separation (pixels, literal reading, event person, identity, link) and strict proof standards.",
        "mimeType": "text/markdown",
        "_asset": "docs/EVIDENCE_PROTOCOL.md",
    },
    {
        "uri": "archivist://docs/regional-playbooks",
        "name": "Regional Archive Playbooks",
        "description": "Direct free primary archive checklists for Portuguese, Chinese, Russian/Slavic, and immigrant DNA triangulation.",
        "mimeType": "text/markdown",
        "_asset": "docs/REGIONAL_ARCHIVE_PLAYBOOKS.md",
    },
    {
        "uri": "archivist://docs/limitations-escalation",
        "name": "Limitations & Human Escalation",
        "description": "What web/AI research cannot replace (living relatives, phone calls, non-digitized fonds, onsite archivists).",
        "mimeType": "text/markdown",
        "_asset": "docs/LIMITATIONS_AND_HUMAN_ESCALATION.md",
    },
]

PROMPTS: list[dict[str, Any]] = [
    {
        "name": "start-genealogy-session",
        "description": "Orient an AI agent in a genealogy vault: inspect leases, check catalog traps, search local records, and surface open proof gaps.",
        "arguments": [
            {
                "name": "ancestor_or_parish",
                "description": "Target surname, parish code, or ancestor question to focus the initial orientation.",
                "required": False,
            }
        ],
    },
    {
        "name": "exhaust-free-primary-archives",
        "description": "Run a strict free-primary-first search across regional archives before any paid portal or secondary tree is touched.",
        "arguments": [
            {
                "name": "region",
                "description": "Primary archive region (e.g. Portugal, China/Guangdong, Russia/Slavic, or Immigrant/DNA).",
                "required": False,
            }
        ],
    },
    {
        "name": "paleography-blind-second-opinion",
        "description": "Generate an uncontaminated second-family blind paleography pass and enforce the Two-Frontier Freeze rule.",
        "arguments": [
            {"name": "span_id", "description": "Disputed paleographic span ID in the vault freeze ledger.", "required": True},
            {"name": "for_family", "description": "Independent model family for the second read (e.g. anthropic-claude-frontier).", "required": True},
        ],
    },
    {
        "name": "stage-b-gedcom-gate",
        "description": "Run the non-destructive Stage B GEDCOM firewall (reciprocal pointers, cycles, UTF-8 CONC splits, Living Shield privacy, and .ged.patch.gz undo).",
        "arguments": [
            {"name": "vault_path", "description": "Path to local genealogy vault (defaults to ARCHIVIST_VAULT or 'vault').", "required": False},
        ],
    },
]

_RO_ANNOTATIONS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
_IDEMPOTENT_WRITE_ANNOTATIONS = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
_MUTATE_ANNOTATIONS = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "archivist_check_archive_traps",
        "title": "Check Archive Catalog Traps",
        "description": "Check a query, shelfmark, URL, or DNA segment note against known archival indexing traps (MMV07->MMV05, MMV13->MMV11, PAND04->PAND05, RGM/C/0016/368914->liv. 6, Chr 15q11-q13).",
        "inputSchema": {
            "type": "object",
            "required": ["text"],
            "additionalProperties": False,
            "properties": {
                "text": {"type": "string", "minLength": 1, "maxLength": 16384, "description": "Shelfmark, parish name, search query, or archival URL to check for catalog traps."},
            },
        },
        "annotations": _RO_ANNOTATIONS,
    },
    {
        "name": "archivist_classify_paleo_model",
        "title": "Classify Paleographic Model Tier",
        "description": "Classify an AI model identifier into its canonical family, paleography tier (tier_1_sota_paleography vs. tier_2_sub_frontier), and numeric rank before rereading faded ink.",
        "inputSchema": {
            "type": "object",
            "required": ["model_id"],
            "additionalProperties": False,
            "properties": {
                "model_id": {"type": "string", "minLength": 1, "maxLength": 256, "description": "Model name or ID (e.g. 'Gemini 4 Neon', 'Claude Opus 5.5', 'Gemini 3.8 Flash')."},
            },
        },
        "annotations": _RO_ANNOTATIONS,
    },
    {
        "name": "archivist_audit_gedcom_text",
        "title": "Audit GEDCOM Integrity & Living Shield",
        "description": "Run a byte-level Stage B audit on inline GEDCOM text: broken pointers, missing FAMC/FAMS/CHIL reciprocity, ancestry cycles, UTF-8 CONC continuation byte splits, and optional Living Shield public-export privacy checks.",
        "inputSchema": {
            "type": "object",
            "required": ["gedcom_text"],
            "additionalProperties": False,
            "properties": {
                "gedcom_text": {"type": "string", "minLength": 1, "maxLength": 2097152, "description": "UTF-8 GEDCOM payload to validate offline."},
                "public_check": {"type": "boolean", "default": False, "description": "Also scan for emails, phone numbers, and birth years >= living_cutoff_year."},
                "living_cutoff_year": {"type": "integer", "minimum": 1850, "maximum": 2100, "default": 1925, "description": "Cutoff birth year flagged as potentially living when public_check is true."},
            },
        },
        "annotations": _RO_ANNOTATIONS,
    },
    {
        "name": "archivist_get_playbook",
        "title": "Read Regional & Protocol Playbooks",
        "description": "Read bundled evidence protocols, 3x paleography/freeze rules, model routing guidance, Portuguese/Chinese/Russian archive checklists, human escalation rules, or ordered prompt loops.",
        "inputSchema": {
            "type": "object",
            "required": ["topic"],
            "additionalProperties": False,
            "properties": {
                "topic": {
                    "type": "string",
                    "enum": list(PLAYBOOK_TOPICS.keys()),
                    "description": "Playbook topic to retrieve.",
                },
                "section_filter": {"type": "string", "maxLength": 128, "description": "Optional case-insensitive keyword to return only matching markdown sections."},
            },
        },
        "annotations": _RO_ANNOTATIONS,
    },
    {
        "name": "archivist_init_vault",
        "title": "Initialize Genealogy Vault",
        "description": "Create or safely initialize an archivist-harness local vault layout (ledger, tasks, negative searches, and starter structure) without overwriting existing files.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "vault_path": {"type": "string", "maxLength": 1024, "description": "Vault directory path (defaults to ARCHIVIST_VAULT env or 'vault')."},
                "demo": {"type": "boolean", "default": False, "description": "Include harmless synthetic bilingual demonstration records."},
            },
        },
        "annotations": _IDEMPOTENT_WRITE_ANNOTATIONS,
    },
    {
        "name": "archivist_vault_search",
        "title": "Search Local Vault (Latin + CJK FTS5)",
        "description": "Search the local vault with SQLite FTS5 accent folding, CJK 1-4 character n-grams, authority ranking, and automatic archive-trap warnings.",
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "additionalProperties": False,
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 512, "description": "Person name, place, parish code, or CJK/Latin search term."},
                "vault_path": {"type": "string", "maxLength": 1024, "description": "Vault directory path (defaults to ARCHIVIST_VAULT env or 'vault')."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 8, "description": "Maximum ranked hits to return."},
                "rebuild_index": {"type": "boolean", "default": False, "description": "Force rebuilding the SQLite FTS5 index before searching."},
            },
        },
        "annotations": _RO_ANNOTATIONS,
    },
    {
        "name": "archivist_paleo_preflight",
        "title": "Paleography Freeze Preflight Check",
        "description": "Check whether a model is allowed to read or reread a disputed handwriting span under the Two-Frontier Freeze rule before touching vision tokens.",
        "inputSchema": {
            "type": "object",
            "required": ["span_id", "image_sha256", "model_id"],
            "additionalProperties": False,
            "properties": {
                "span_id": {"type": "string", "minLength": 1, "maxLength": 128, "description": "Span identifier in the freeze ledger."},
                "image_sha256": {"type": "string", "minLength": 64, "maxLength": 64, "description": "Full 64-hex SHA-256 of the exact pixel image."},
                "model_id": {"type": "string", "minLength": 1, "maxLength": 256, "description": "Proposed reading model ID."},
                "vault_path": {"type": "string", "maxLength": 1024, "description": "Vault directory path."},
                "strict_preflight": {"type": "boolean", "default": True, "description": "Block sub-frontier models from disputed spans."},
                "require_tier1_peer": {"type": "boolean", "default": False, "description": "Require Tier-1 peer comparability when attempts already exist."},
            },
        },
        "annotations": _RO_ANNOTATIONS,
    },
    {
        "name": "archivist_paleo_record_attempt",
        "title": "Record Paleography Attempt",
        "description": "Record a cropped 3x/CLAHE paleographic attempt into the vault freeze ledger; automatically freezes the span if two independent Tier-1 model families disagree on identical pixels.",
        "inputSchema": {
            "type": "object",
            "required": [
                "span_id", "source_id", "image_sha256", "model_id", "reading",
                "technique", "confidence_level", "confidence_score", "confidence_rationale",
            ],
            "additionalProperties": False,
            "properties": {
                "span_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "source_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "image_id": {"type": "string", "maxLength": 128, "default": "folio"},
                "image_sha256": {"type": "string", "minLength": 64, "maxLength": 64},
                "model_id": {"type": "string", "minLength": 1, "maxLength": 256},
                "reading": {"type": "string", "minLength": 1, "maxLength": 2048},
                "technique": {"type": "string", "minLength": 1, "maxLength": 512, "description": "Must document crop/3x/6x/clahe/allograph/folio technique."},
                "confidence_level": {"type": "string", "enum": ["high", "medium", "low"]},
                "confidence_score": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                "confidence_rationale": {"type": "string", "minLength": 1, "maxLength": 2048},
                "field_scope": {"type": "string", "maxLength": 1024, "default": ""},
                "master_path": {"type": "string", "maxLength": 1024, "default": ""},
                "vault_path": {"type": "string", "maxLength": 1024},
            },
        },
        "annotations": _MUTATE_ANNOTATIONS,
    },
    {
        "name": "archivist_paleo_blind_packet",
        "title": "Generate Blind Second-Opinion Packet",
        "description": "Build a sanitized, zero-leak second-opinion packet for an independent Tier-1 model family with prior guesses, confidence scores, and model names stripped.",
        "inputSchema": {
            "type": "object",
            "required": ["span_id", "for_family"],
            "additionalProperties": False,
            "properties": {
                "span_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "for_family": {"type": "string", "minLength": 1, "maxLength": 128, "description": "Target independent family (e.g. 'anthropic-claude-frontier')."},
                "vault_path": {"type": "string", "maxLength": 1024},
            },
        },
        "annotations": _RO_ANNOTATIONS,
    },
    {
        "name": "archivist_paleo_settle_or_unfreeze",
        "title": "Settle by Anchor or Unfreeze Span",
        "description": "Either settle a disputed paleographic span via an independent catching anchor (Class_H, Class_G_I, Class_F, Class_K, Class_E_Geom) or unfreeze via one of the 3 legal gates (frontier_advance, better_capture, external_evidence).",
        "inputSchema": {
            "type": "object",
            "required": ["action", "span_id"],
            "additionalProperties": False,
            "properties": {
                "action": {"type": "string", "enum": ["settle", "unfreeze"]},
                "span_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "vault_path": {"type": "string", "maxLength": 1024},
                "anchor_class": {"type": "string", "enum": list(pf.ALLOWED_ANCHOR_CLASSES)},
                "anchor_ref": {"type": "string", "maxLength": 512, "description": "Source ID or citation for settle action."},
                "settled_reading": {"type": "string", "maxLength": 2048, "description": "Confirmed reading for settle action."},
                "notes": {"type": "string", "maxLength": 2048, "default": ""},
                "gate": {"type": "string", "enum": list(pf.ALLOWED_UNFREEZE_GATES)},
                "reason": {"type": "string", "maxLength": 2048, "description": "Justification for unfreeze action."},
                "new_image_sha256": {"type": "string", "maxLength": 64, "default": "", "description": "New distinct 64-hex image SHA-256 required for better_capture unfreeze."},
            },
        },
        "annotations": _MUTATE_ANNOTATIONS,
    },
    {
        "name": "archivist_task_lease",
        "title": "Manage Agent Task Leases",
        "description": "Inspect, claim, checkpoint, release, or reconcile O_EXCL resource-locked agent task leases across concurrent workers.",
        "inputSchema": {
            "type": "object",
            "required": ["action"],
            "additionalProperties": False,
            "properties": {
                "action": {"type": "string", "enum": ["status", "claim", "checkpoint", "release", "reconcile"]},
                "vault_path": {"type": "string", "maxLength": 1024},
                "task_id": {"type": "string", "maxLength": 128},
                "token": {"type": "string", "maxLength": 128},
                "owner": {"type": "string", "maxLength": 128, "description": "Agent owner (claim) or reconciler (reconcile)."},
                "scope": {"type": "string", "maxLength": 1024, "description": "Bounded research question (claim)."},
                "resources": {"type": "array", "items": {"type": "string", "maxLength": 128}, "description": "Resource lock names (e.g. ['canonical'] or ['parish:MMV05'])."},
                "ttl_minutes": {"type": "number", "minimum": 1, "maximum": 1440, "default": 120},
                "coverage": {"type": "string", "maxLength": 512},
                "outcome": {"type": "string", "maxLength": 2048},
                "next_check": {"type": "string", "maxLength": 512},
                "note": {"type": "string", "maxLength": 2048, "default": ""},
                "renew_hours": {"type": "number", "minimum": 0.0, "maximum": 24.0, "default": 0.0},
            },
        },
        "annotations": _MUTATE_ANNOTATIONS,
    },
    {
        "name": "archivist_steward_audit",
        "title": "Steward Vault Audit & Benchmark",
        "description": "Run vault health checks (broken links, stale freeze gaps, storage bloat, trap mentions), generate an overnight dream report, or run the synthetic FTS5 retrieval benchmark.",
        "inputSchema": {
            "type": "object",
            "required": ["mode"],
            "additionalProperties": False,
            "properties": {
                "mode": {"type": "string", "enum": ["audit", "dream", "eval"]},
                "vault_path": {"type": "string", "maxLength": 1024},
            },
        },
        "annotations": _RO_ANNOTATIONS,
    },
]


def _resolve_vault(args: dict[str, Any]) -> Path:
    raw = str(args.get("vault_path") or os.environ.get("ARCHIVIST_VAULT") or "vault").strip()
    return Path(raw or "vault")


def _filter_markdown_sections(text: str, section_filter: str) -> str:
    needle = section_filter.strip().lower()
    if not needle:
        return text
    lines = text.splitlines()
    sections: list[tuple[str, list[str]]] = []
    cur_heading = "(intro)"
    cur_body: list[str] = []
    for line in lines:
        if line.startswith("## ") or line.startswith("### "):
            sections.append((cur_heading, cur_body))
            cur_heading = line
            cur_body = [line]
        else:
            cur_body.append(line)
    sections.append((cur_heading, cur_body))

    matched = ["\n".join(body) for h, body in sections if needle in h.lower() or any(needle in b.lower() for b in body)]
    if matched:
        return "\n\n".join(matched)
    headings = [h for h, _ in sections if h != "(intro)"]
    return f"No sections matched {section_filter!r}. Available headings:\n" + "\n".join(f"- {h}" for h in headings)


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key {key!r}")
        out[key] = val
    return out


def _invalid_constant(val: str) -> None:
    raise ValueError(f"{val} is not valid JSON")


def decode_json(raw: bytes) -> Any:
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys, parse_constant=_invalid_constant)
    except RecursionError as exc:
        raise ValueError("JSON input nested too deeply") from exc


def _rpc_error(ident: str | int | None, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}


def _tool_ok(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "isError": False,
        "structuredContent": payload,
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, allow_nan=False)}],
    }


def _tool_err(message: str) -> dict[str, Any]:
    return {"isError": True, "content": [{"type": "text", "text": message}]}


def _execute_tool(name: str, args: Any) -> dict[str, Any]:
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return _tool_err("Tool arguments must be a JSON object.")

    try:
        if name == "archivist_check_archive_traps":
            text = args.get("text")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("'text' must be a non-empty string.")
            traps = hio.detect_archive_traps(text)
            return _tool_ok({"query": text, "trap_count": len(traps), "traps": traps})

        if name == "archivist_classify_paleo_model":
            model_id = args.get("model_id")
            if not isinstance(model_id, str) or not model_id.strip():
                raise ValueError("'model_id' must be a non-empty string.")
            family, tier, rank = pf.classify_model(model_id)
            return _tool_ok({"model_id": model_id, "family": family, "tier": tier, "rank": rank})

        if name == "archivist_audit_gedcom_text":
            ged_text = args.get("gedcom_text")
            if not isinstance(ged_text, str) or not ged_text.strip():
                raise ValueError("'gedcom_text' must be a non-empty string.")
            raw = ged_text.encode("utf-8")
            if len(raw) > MAX_GEDCOM_BYTES:
                raise ValueError(f"gedcom_text exceeds {MAX_GEDCOM_BYTES} byte cap.")
            rep = gh.audit_gedcom_bytes(
                raw,
                public_check=bool(args.get("public_check", False)),
                living_cutoff_year=int(args.get("living_cutoff_year", 1925)),
                label="<mcp-inline>",
            )
            return _tool_ok(rep)

        if name == "archivist_get_playbook":
            topic = str(args.get("topic") or "").strip()
            if topic not in PLAYBOOK_TOPICS:
                raise ValueError(f"Unknown topic {topic!r}. Expected one of {sorted(PLAYBOOK_TOPICS)}.")
            rel, desc = PLAYBOOK_TOPICS[topic]
            path = hio.resolve_asset(rel)
            if not path.exists():
                raise FileNotFoundError(f"Bundled playbook missing: {rel}")
            content = path.read_text(encoding="utf-8")
            sec_filter = str(args.get("section_filter") or "").strip()
            if sec_filter:
                content = _filter_markdown_sections(content, sec_filter)
            return _tool_ok({"topic": topic, "description": desc, "asset": rel, "content": content})

        if name == "archivist_init_vault":
            vault = _resolve_vault(args)
            res = iv.initialize_vault(vault, demo=bool(args.get("demo", False)))
            return _tool_ok(dict(res))

        if name == "archivist_vault_search":
            query = args.get("query")
            if not isinstance(query, str) or not query.strip():
                raise ValueError("'query' must be a non-empty string.")
            vault = _resolve_vault(args)
            if not vault.exists():
                raise FileNotFoundError(f"Vault directory not found: {vault}")
            rebuild = bool(args.get("rebuild_index", False)) or not vi.db_path_for(vault).exists()
            index_info = vi.build_index(vault) if rebuild else None
            limit = int(args.get("limit", 8))
            res = vi.search_vault(vault, query, limit=max(1, min(limit, 50)))
            if index_info is not None:
                res["index_rebuilt"] = index_info
            return _tool_ok(res)

        if name == "archivist_paleo_preflight":
            vault = _resolve_vault(args)
            res = pf.check_preflight(
                vault,
                span_id=str(args["span_id"]),
                image_sha256=str(args["image_sha256"]),
                model_id=str(args["model_id"]),
                strict_preflight=bool(args.get("strict_preflight", True)),
                require_tier1_peer=bool(args.get("require_tier1_peer", False)),
            )
            return _tool_ok(res)

        if name == "archivist_paleo_record_attempt":
            vault = _resolve_vault(args)
            res = pf.record_attempt(
                vault,
                span_id=str(args["span_id"]),
                source_id=str(args["source_id"]),
                image_id=str(args.get("image_id") or "folio"),
                image_sha256=str(args["image_sha256"]),
                model_id=str(args["model_id"]),
                reading=str(args["reading"]),
                technique=str(args["technique"]),
                confidence_level=str(args["confidence_level"]),
                confidence_score=float(args["confidence_score"]),
                confidence_rationale=str(args["confidence_rationale"]),
                field_scope=str(args.get("field_scope") or ""),
                master_path=str(args.get("master_path") or ""),
            )
            return _tool_ok(res)

        if name == "archivist_paleo_blind_packet":
            vault = _resolve_vault(args)
            res = pf.generate_blind_packet(
                vault,
                span_id=str(args["span_id"]),
                for_family=str(args["for_family"]),
            )
            return _tool_ok(res)

        if name == "archivist_paleo_settle_or_unfreeze":
            vault = _resolve_vault(args)
            action = str(args.get("action") or "").strip()
            span_id = str(args.get("span_id") or "").strip()
            if action == "settle":
                anchor_class = str(args.get("anchor_class") or "").strip()
                anchor_ref = str(args.get("anchor_ref") or "").strip()
                settled = str(args.get("settled_reading") or "").strip()
                if not (anchor_class and anchor_ref and settled):
                    raise ValueError("settle requires anchor_class, anchor_ref, and settled_reading.")
                res = pf.settle_by_anchor(
                    vault,
                    span_id=span_id,
                    anchor_class=anchor_class,
                    reading=settled,
                    source_ref=anchor_ref,
                    notes=str(args.get("notes") or ""),
                )
                return _tool_ok(res)
            if action == "unfreeze":
                gate = str(args.get("gate") or "").strip()
                reason = str(args.get("reason") or "").strip()
                if not (gate and reason):
                    raise ValueError("unfreeze requires gate and reason.")
                res = pf.unfreeze_span(
                    vault,
                    span_id=span_id,
                    gate=gate,
                    justification=reason,
                    new_image_sha256=str(args.get("new_image_sha256") or ""),
                )
                return _tool_ok(res)
            raise ValueError("action must be 'settle' or 'unfreeze'.")

        if name == "archivist_task_lease":
            vault = _resolve_vault(args)
            action = str(args.get("action") or "").strip()
            if action == "status":
                return _tool_ok(rt.get_status(vault))
            if action == "claim":
                owner = str(args.get("owner") or "").strip()
                scope = str(args.get("scope") or "").strip()
                if not (owner and scope):
                    raise ValueError("claim requires 'owner' and 'scope'.")
                resources = [str(r) for r in (args.get("resources") or ["general"])]
                hours = float(args.get("ttl_minutes", 120)) / 60.0
                return _tool_ok(rt.claim_task(vault, owner=owner, question=scope, resources=resources, hours=hours))
            if action == "checkpoint":
                task_id = str(args.get("task_id") or "").strip()
                token = str(args.get("token") or "").strip()
                if not (task_id and token):
                    raise ValueError("checkpoint requires 'task_id' and 'token'.")
                return _tool_ok(rt.checkpoint_task(
                    vault,
                    task_id=task_id,
                    token=token,
                    coverage=str(args.get("coverage") or args.get("note") or "checkpoint"),
                    outcome=str(args.get("outcome") or args.get("note") or "in_progress"),
                    next_check=str(args.get("next_check") or "continue"),
                    renew_hours=float(args.get("renew_hours", 0.0)),
                ))
            if action == "release":
                task_id = str(args.get("task_id") or "").strip()
                token = str(args.get("token") or "").strip()
                outcome = str(args.get("outcome") or "").strip()
                if not (task_id and token and outcome):
                    raise ValueError("release requires 'task_id', 'token', and 'outcome'.")
                return _tool_ok(rt.release_task(
                    vault,
                    task_id=task_id,
                    token=token,
                    result=outcome,
                    handoff=str(args.get("note") or ""),
                ))
            if action == "reconcile":
                task_id = str(args.get("task_id") or "").strip()
                owner = str(args.get("owner") or "steward").strip()
                outcome = str(args.get("outcome") or args.get("note") or "reconciled expired lease").strip()
                if not task_id:
                    raise ValueError("reconcile requires 'task_id'.")
                return _tool_ok(rt.reconcile_expired(vault, task_id=task_id, reconciler=owner, result=outcome))
            raise ValueError(f"Unknown task lease action {action!r}.")

        if name == "archivist_steward_audit":
            mode = str(args.get("mode") or "").strip()
            if mode == "eval":
                return _tool_ok(st.run_eval())
            vault = _resolve_vault(args)
            if mode == "audit":
                return _tool_ok(st.run_audit(vault))
            if mode == "dream":
                return _tool_ok(st.write_dream_report(vault))
            raise ValueError("mode must be 'audit', 'dream', or 'eval'.")

        raise KeyError(f"Unknown tool: {name}")
    except (ValueError, KeyError, PermissionError, FileNotFoundError, RuntimeError) as exc:
        return _tool_err(str(exc))


def _get_prompt(name: str, args: Any) -> dict[str, Any]:
    arg_map = args if isinstance(args, dict) else {}
    if name == "start-genealogy-session":
        focus = str(arg_map.get("ancestor_or_parish") or "the highest-leverage open ancestor gap").strip()
        msg = (
            f"Before editing files or searching paid portals for {focus}:\n"
            "1. Call archivist_task_lease(action='status') and claim a bounded task scope.\n"
            "2. Call archivist_check_archive_traps on every shelfmark, parish code, and DNA locus.\n"
            "3. Call archivist_vault_search to review primary scans and prior Negative_Searches before opening any website.\n"
            "4. Separate pixels, literal text, event person, identity, and link at every claim."
        )
        return {"description": "Orient an AI agent in a genealogy vault", "messages": [{"role": "user", "content": {"type": "text", "text": msg}}]}

    if name == "exhaust-free-primary-archives":
        region = str(arg_map.get("region") or "all relevant regions (Portugal/Lusophone, China/Sinophone, Russia/Slavic, Immigrant/DNA)").strip()
        msg = (
            f"Call archivist_get_playbook(topic='regional_archives') for {region}. Exhaust national/district parish folios, "
            "civil registries, military conscription books, gazetteers/jiapu catalogs, and diplomatic lists BEFORE touching secondary aggregator trees. "
            "Record every empty search (archive, collection, date span, query, method) in Negative_Searches.md."
        )
        return {"description": "Free primary archive checklist", "messages": [{"role": "user", "content": {"type": "text", "text": msg}}]}

    if name == "paleography-blind-second-opinion":
        span_id = str(arg_map.get("span_id") or "").strip()
        for_family = str(arg_map.get("for_family") or "").strip()
        if not (span_id and for_family):
            raise ValueError("paleography-blind-second-opinion requires span_id and for_family")
        msg = (
            f"Call archivist_paleo_blind_packet(span_id={span_id!r}, for_family={for_family!r}). "
            "Read ONLY the isolated 3x CLAHE crop and blind_scope without seeing the first family's candidate reading or confidence, "
            "then log the independent reading via archivist_paleo_record_attempt."
        )
        return {"description": "Clean blind second-opinion paleography workflow", "messages": [{"role": "user", "content": {"type": "text", "text": msg}}]}

    if name == "stage-b-gedcom-gate":
        vp = str(arg_map.get("vault_path") or "vault")
        msg = (
            f"Validate candidate GEDCOM changes for vault {vp!r} with archivist_audit_gedcom_text (including public_check=true for any public tree) "
            "and generate a bit-exact .ged.patch.gz undo patch before updating canonical records."
        )
        return {"description": "Stage B GEDCOM safety & privacy gate", "messages": [{"role": "user", "content": {"type": "text", "text": msg}}]}

    raise KeyError(f"Unknown prompt: {name}")


def _read_resource(uri: str) -> dict[str, Any]:
    for res in RESOURCES:
        if res["uri"] == uri:
            path = hio.resolve_asset(res["_asset"])
            text = path.read_text(encoding="utf-8")
            return {"contents": [{"uri": uri, "mimeType": res["mimeType"], "text": text}]}
    raise KeyError(f"Unknown resource URI: {uri}")


def _tool_names() -> set[str]:
    return {t["name"] for t in TOOLS}


def dispatch(request: Any, initialized: bool) -> tuple[dict[str, Any] | None, bool]:
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
        return _rpc_error(None, -32600, "Expected a JSON-RPC 2.0 request"), initialized

    # Notifications omit "id" and must receive no JSON-RPC response.
    if "id" not in request:
        return None, initialized

    ident = request["id"]
    if type(ident) not in (str, int):
        return _rpc_error(None, -32600, "Request id must be a string or integer"), initialized

    method = request["method"]
    params = request.get("params", {})
    if not isinstance(params, dict):
        return _rpc_error(ident, -32602, "Expected an object for params"), initialized

    if method == "initialize":
        if initialized:
            return _rpc_error(ident, -32600, "Session already initialized"), initialized
        version = params.get("protocolVersion")
        if not isinstance(version, str) or not all(isinstance(params.get(k), dict) for k in ("clientInfo", "capabilities")):
            return _rpc_error(ident, -32602, "initialize needs protocolVersion, clientInfo, and capabilities"), initialized
        result: dict[str, Any] = {
            "protocolVersion": version if version in PROTOCOLS else PROTOCOLS[0],
            "serverInfo": {"name": "archivist-harness", "version": __version__},
            "capabilities": {"tools": {}, "prompts": {}, "resources": {}},
        }
        return {"jsonrpc": "2.0", "id": ident, "result": result}, True

    if method == "ping":
        return {"jsonrpc": "2.0", "id": ident, "result": {}}, initialized

    if not initialized:
        return _rpc_error(ident, -32002, "Initialize this MCP session first"), initialized

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": ident, "result": {"tools": TOOLS}}, initialized

    if method == "tools/call":
        tname = params.get("name")
        if tname not in _tool_names():
            return _rpc_error(ident, -32602, f"Unknown tool {tname!r}"), initialized
        return {"jsonrpc": "2.0", "id": ident, "result": _execute_tool(tname, params.get("arguments"))}, initialized

    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": ident, "result": {"prompts": PROMPTS}}, initialized

    if method == "prompts/get":
        pname = str(params.get("name") or "")
        try:
            res = _get_prompt(pname, params.get("arguments"))
        except (KeyError, ValueError) as exc:
            return _rpc_error(ident, -32602, str(exc)), initialized
        return {"jsonrpc": "2.0", "id": ident, "result": res}, initialized

    if method == "resources/list":
        public_res = [{k: v for k, v in r.items() if not k.startswith("_")} for r in RESOURCES]
        return {"jsonrpc": "2.0", "id": ident, "result": {"resources": public_res}}, initialized

    if method == "resources/read":
        uri = str(params.get("uri") or "")
        try:
            res = _read_resource(uri)
        except (KeyError, FileNotFoundError) as exc:
            return _rpc_error(ident, -32602, str(exc)), initialized
        return {"jsonrpc": "2.0", "id": ident, "result": res}, initialized

    return _rpc_error(ident, -32601, f"Method not found: {method}"), initialized


def serve(source: BinaryIO | None = None, target: TextIO | None = None) -> int:
    """Serve newline-delimited JSON-RPC 2.0 MCP requests over stdin/stdout until EOF."""
    src = sys.stdin.buffer if source is None else source
    dst = sys.stdout if target is None else target
    initialized = False
    while raw := src.readline(MAX_REQUEST_BYTES + 1):
        if len(raw) > MAX_REQUEST_BYTES:
            while raw and not raw.endswith(b"\n"):
                raw = src.readline(65536)
            reply = _rpc_error(None, -32600, f"MCP request exceeds {MAX_REQUEST_BYTES} bytes")
        elif not raw.strip():
            continue
        else:
            try:
                request = decode_json(raw)
            except ValueError as exc:
                reply = _rpc_error(None, -32700, f"Invalid UTF-8 JSON: {exc}")
            else:
                reply, initialized = dispatch(request, initialized)
        if reply is not None:
            dst.write(json.dumps(reply, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")
            dst.flush()
    return 0


def main() -> int:
    return serve()


if __name__ == "__main__":
    raise SystemExit(main())
