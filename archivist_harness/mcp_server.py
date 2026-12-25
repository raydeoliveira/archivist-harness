#!/usr/bin/env python3
"""Zero-dependency newline-delimited JSON-RPC 2.0 stdio MCP server for archivist-harness.

Offers the checks of the command line as tools, and some workflow prompts and bundled documents as resources.
Arguments are checked against the schema of the tool first: an unknown or misspelled field is refused, because a
silent default (another vault, no privacy check) would answer a question that nobody asked.
Zero network calls and pure Python 3.11+ stdlib.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
import sys
from typing import Any, BinaryIO, Callable, TextIO

ROOT_DIR = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT_DIR / "tools"
sys.path[:0] = [str(folder) for folder in (TOOLS_DIR, ROOT_DIR) if str(folder) not in sys.path]

import gedcom_history as gh  # noqa: E402
import harness_io as hio  # noqa: E402
import init_vault as iv  # noqa: E402
import lessons as ls  # noqa: E402
import paleographic_freeze as pf  # noqa: E402
import preflight as gate  # noqa: E402
import quote_check as qc  # noqa: E402
import research_tasks as rt  # noqa: E402
import steward as st  # noqa: E402
import tree_check as tc  # noqa: E402
import tree_rules as tr  # noqa: E402
import vault_index as vi  # noqa: E402

from archivist_harness import __version__  # noqa: E402

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MAX_REQUEST_BYTES = 4 * 1024 * 1024
MAX_GEDCOM_BYTES = 2 * 1024 * 1024

PLAYBOOK_TOPICS: dict[str, tuple[str, str]] = {
    "start_here": ("START_HERE.md", "One page: ten rules, eight steps, three forms, and when to stop"),
    "handwriting_steps": ("docs/HANDWRITING_STEP_BY_STEP.md", "Reading an old page in 15 steps, with tables of words that look alike"),
    "lessons_learned": ("docs/LESSONS_FROM_REAL_MISTAKES.md", "What went wrong, how to check, and a table for: is it the same person?"),
    "publishing_trees": ("docs/PUBLISHING_AND_CORRECTING_TREES.md", "What the tree websites do to a file, and how to repair a mistake that is already online"),
    "evidence_protocol": ("docs/EVIDENCE_PROTOCOL.md", "Six layers from the page to the conclusion, empty searches, living people"),
    "paleography_freeze": ("docs/PALEOGRAPHY_3X_AND_FREEZE_GUIDE.md", "When two readings disagree: second opinions, and when to stop"),
    "model_routing": ("docs/MODEL_ROUTING_AND_CHEAPER_MODELS.md", "Which model for which job"),
    "regional_archives": ("docs/REGIONAL_ARCHIVE_PLAYBOOKS.md", "Free archives for Portugal, China and Russia, immigrants, DNA"),
    "limitations_escalation": ("docs/LIMITATIONS_AND_HUMAN_ESCALATION.md", "What AI cannot do here, and who can"),
    "ordered_prompts": ("prompts/ORDERED_PROMPT_PLAYBOOK.md", "Prompts to copy, from the first day to the first upload"),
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
        "description": "Check a new version of a tree before it replaces the old one: links, lost people, new probable errors, living people, and an undo file.",
        "arguments": [
            {"name": "vault_path", "description": "Path to local genealogy vault (defaults to ARCHIVIST_VAULT or 'vault').", "required": False},
        ],
    },
]

_RO_ANNOTATIONS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
_IDEMPOTENT_WRITE_ANNOTATIONS = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
_MUTATE_ANNOTATIONS = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}


def _text(description: str = "", *, longest: int = 1024, **more: Any) -> dict[str, Any]:
    return {"type": "string", "maxLength": longest} | ({"description": description} if description else {}) | more


def _needed(description: str = "", *, longest: int = 1024) -> dict[str, Any]:
    return _text(description, longest=longest, minLength=1)


def _schema(required: tuple[str, ...] = (), **properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "properties": properties} | ({"required": list(required)} if required else {})


def _tool(name: str, title: str, description: str, schema: dict[str, Any], annotations: dict[str, bool]) -> dict[str, Any]:
    return {"name": name, "title": title, "description": description, "inputSchema": schema, "annotations": annotations}


_VAULT = _text("Vault folder. Default: ARCHIVIST_VAULT, else 'vault'.")
_SHA = {"type": "string", "pattern": "^[0-9A-Fa-f]{64}$"}
_GEDCOM_PATH = _text("Path of a GEDCOM file. Give this or gedcom_text.")
_GEDCOM_TEXT = _text("GEDCOM text of a small tree. Give this or gedcom_path.", longest=MAX_GEDCOM_BYTES)


def _fact_schema(fact: gate.Fact) -> dict[str, Any]:
    """The options of `archivist before` as fields, so that both ways in ask for the same facts."""
    steps = ", ".join(f"{step} (needed)" if step in fact.needed else step for step in fact.steps)
    about = f"For {steps}. {fact.help}"
    if fact.flag:
        return {"type": "boolean", "description": about}
    if fact.many:
        return {"type": "array", "items": _needed(), "description": about}
    return _text(about, longest=4096)


TOOLS: list[dict[str, Any]] = [
    _tool(
        "archivist_lessons", "Rules for One Step",
        "The few rules that matter for the step you are about to take, most serious first. Call this at the start of a session and before each new kind of work.",
        _schema(
            step=_text("The step. Without it, all rules.", enum=list(ls.STEPS)),
            limit={"type": "integer", "minimum": 0, "maximum": 200, "default": ls.DEFAULT_LIMIT, "description": "How many rules; 0 returns all."},
        ),
        _RO_ANNOTATIONS,
    ),
    _tool(
        "archivist_before_step", "Gate Before a Risky Step",
        "Call this before you search a register, read a page, link two people, write a shared file or publish. It answers GO, STOP or ASK (a person must decide), "
        "with the reason and what to do next. On STOP, do not take the step. It never guesses a missing fact, and publish never gets GO. "
        "Commands in `next` are for a shell. Here, use the tool of the same name: before = archivist_before_step, task = archivist_task_lease, "
        "paleo = archivist_paleo_..., tree-check = archivist_tree_check.",
        _schema(
            ("step",), step=_text("The step you want to take.", enum=list(gate.STEPS)), vault_path=_VAULT,
            **{name: _fact_schema(fact) for name, fact in gate.FACTS.items() if name != "titles_out"},
        ),
        _RO_ANNOTATIONS,
    ),
    _tool(
        "archivist_tree_check", "Probable Errors in a Tree",
        "Report the probable errors in a family tree (GEDCOM), worst first: children on the wrong marriage, one date on several relatives, impossible ages, duplicates, "
        "people who may be living, and more. Each finding has the record IDs, the reason and what would settle it. A finding shows a conflict, not which side is wrong. "
        "No finding is no proof that the tree is right. It changes nothing.",
        _schema(
            gedcom_path=_GEDCOM_PATH, gedcom_text=_GEDCOM_TEXT,
            only={"type": "array", "items": _text(enum=list(tr.TESTS)), "description": "Run only these tests."},
            root=_text("Record ID such as @I1@. Shows only findings about this person and the ancestors, nearest first.", longest=64),
            ignore_path=_text("JSON file with findings that a person has reviewed. Each needs a reason."),
            limit={"type": "integer", "minimum": 0, "maximum": 10000, "default": 10, "description": "Findings for each test; 0 returns all."},
        ),
        _RO_ANNOTATIONS,
    ),
    _tool(
        "archivist_quote_check", "Compare Quotations With the Typed Page",
        "Before you quote an act: which words of a quotation do not stand on the page, or stand there in another spelling? "
        "Type the page from the picture first, before you look at the quotation. The tool compares two texts; it does not see the picture.",
        _schema(
            ("page_text", "quotations"), page_text=_needed("The act as you typed it from the picture.", longest=200_000),
            quotations={"type": "array", "items": _needed(longest=20_000), "description": "Quotations from a report, a note or a tree."},
        ),
        _RO_ANNOTATIONS,
    ),
    _tool(
        "archivist_check_archive_traps", "Check Archive Catalog Traps",
        "Check a query, shelfmark, URL, or DNA segment note against known archival indexing traps (MMV07->MMV05, MMV13->MMV11, PAND04->PAND05, RGM/C/0016/368914->liv. 6, Chr 15q11-q13). "
        "`certain` is true only when the text also names the place of the trap.",
        _schema(("text",), text=_needed("Shelfmark, parish name, search query, or archival URL to check for catalog traps.", longest=16384)),
        _RO_ANNOTATIONS,
    ),
    _tool(
        "archivist_classify_paleo_model", "Classify Paleographic Model Tier",
        "Classify an AI model identifier into its canonical family, paleography tier (tier_1_sota_paleography vs. tier_2_sub_frontier), and numeric rank before rereading faded ink.",
        _schema(("model_id",), model_id=_needed("Model name or ID (e.g. 'Gemini 4 Neon', 'Claude Fable 5.2', 'Gemini 3.8 Flash').", longest=256)),
        _RO_ANNOTATIONS,
    ),
    _tool(
        "archivist_audit_gedcom_text", "Audit GEDCOM Integrity & Living Shield",
        "Check the file of a tree before it replaces another or goes public: cut off, cut letters, broken or one-sided links, loops, probable errors, and with public_check "
        "people who may be living, addresses and telephone numbers.",
        _schema(
            gedcom_text=_GEDCOM_TEXT, gedcom_path=_GEDCOM_PATH,
            public_check={"type": "boolean", "default": False, "description": "Also look for people who may be living and for private text. Needed before anything is published."},
            living_cutoff_year={"type": "integer", "minimum": 1850, "maximum": 2100, "description": "With public_check, also report everybody born in or after this year whose death is not shown."},
        ),
        _RO_ANNOTATIONS,
    ),
    _tool(
        "archivist_get_playbook", "Read Regional & Protocol Playbooks",
        "Read bundled evidence protocols, handwriting and freeze rules, model routing guidance, Portuguese/Chinese/Russian archive checklists, human escalation rules, or ordered prompt loops.",
        _schema(
            ("topic",), topic=_text("Playbook topic to retrieve.", enum=list(PLAYBOOK_TOPICS)),
            section_filter=_text("Optional case-insensitive keyword to return only matching markdown sections.", longest=128),
        ),
        _RO_ANNOTATIONS,
    ),
    _tool(
        "archivist_init_vault", "Initialize Genealogy Vault",
        "Create or safely initialize an archivist-harness local vault layout (ledger, tasks, negative searches, and starter structure) without overwriting existing files.",
        _schema(vault_path=_VAULT, demo={"type": "boolean", "default": False, "description": "Include harmless synthetic bilingual demonstration records."}),
        _IDEMPOTENT_WRITE_ANNOTATIONS,
    ),
    _tool(
        "archivist_vault_search", "Search Local Vault (Latin + CJK FTS5)",
        "Search the local vault. Accents do not matter, Chinese works, primary findings come first. The index follows the files. `not_searched` names files that were left out. "
        "An empty answer is not proof.",
        _schema(
            ("query",), query=_needed("Person name, place, parish code, or CJK/Latin search term.", longest=512), vault_path=_VAULT,
            limit={"type": "integer", "minimum": 1, "maximum": 50, "default": 8, "description": "Maximum ranked hits to return."},
            rebuild_index={"type": "boolean", "default": False, "description": "Build the index again from nothing. Only needed when it is broken."},
        ),
        _IDEMPOTENT_WRITE_ANNOTATIONS,
    ),
    _tool(
        "archivist_paleo_preflight", "Paleography Freeze Preflight Check",
        "Check whether a model is allowed to read or reread a disputed handwriting span under the Two-Frontier Freeze rule before touching vision tokens. "
        "It knows only the picture with this hash. archivist_before_step with step=read also finds the same page under another picture.",
        _schema(
            ("span_id", "image_sha256", "model_id"),
            span_id=_needed("Span identifier in the freeze ledger.", longest=128), image_sha256=_SHA | {"description": "Full 64-hex SHA-256 of the exact pixel image."},
            model_id=_needed("Proposed reading model ID.", longest=256), vault_path=_VAULT,
            strict_preflight={"type": "boolean", "default": True, "description": "Block sub-frontier models from disputed spans."},
            require_tier1_peer={"type": "boolean", "default": False, "description": "Require Tier-1 peer comparability when attempts already exist."},
            other_than={"type": "array", "items": _needed(longest=128), "default": [], "description": "Closed passages on this picture that are not meant."},
        ),
        _RO_ANNOTATIONS,
    ),
    _tool(
        "archivist_paleo_record_attempt", "Record Paleography Attempt",
        "Record a reading of an enlarged crop in the vault freeze ledger. When two model families have read the same picture, the passage is closed: `frozen` if they differ, "
        "`agreed_not_settled` if they agree. Two readers of one picture are one witness; only another record settles it.",
        _schema(
            ("span_id", "source_id", "image_sha256", "model_id", "reading", "technique", "confidence_level", "confidence_rationale"),
            span_id=_needed(longest=128), source_id=_needed(longest=128), image_id=_text("Name of the page or picture.", longest=128, default="folio"), image_sha256=_SHA,
            model_id=_needed(longest=256), reading=_needed(longest=2048), technique=_needed("Must name the method: crop, 3x, 6x, clahe, allograph or folio.", longest=512),
            confidence_level=_text(enum=["high", "medium", "low"]), confidence_rationale=_needed("Which letters are clear, which are not.", longest=2048),
            could_also_be=_text("The second candidate, for example the other year that these letters allow.", longest=1024, default=""),
            confidence_score={"type": "number", "minimum": 0.0, "maximum": 1.0, "description": "Optional. A number proves nothing."}, field_scope=_text("Where the passage stands: act, line, words.", default=""), master_path=_text(default=""), vault_path=_VAULT,
        ),
        _MUTATE_ANNOTATIONS,
    ),
    _tool(
        "archivist_paleo_blind_packet", "Generate Blind Second-Opinion Packet",
        "Prepare a request for a second reader of another model family. Send only `neutral_prompt` and the picture under the name in `send_as`; every other field is for you.",
        _schema(("span_id", "for_family"), span_id=_needed(longest=128), for_family=_needed("Target independent family (e.g. 'anthropic-claude-frontier').", longest=128), vault_path=_VAULT),
        _RO_ANNOTATIONS,
    ),
    _tool(
        "archivist_paleo_settle_or_unfreeze", "Settle by Anchor or Unfreeze Span",
        "settle: close a disputed passage with another record (never with another reader): anchor_class, anchor_ref and settled_reading. "
        "unfreeze: open it for one more reading, for a much stronger model (frontier_advance) or a sharper picture (better_capture).",
        _schema(
            ("action", "span_id"), action=_text(enum=["settle", "unfreeze"]), span_id=_needed(longest=128), vault_path=_VAULT,
            anchor_class=_text("Class_H: another record. Class_G_I: neighbouring or related acts. Class_F: the book itself, its years and leaves. Class_K: arithmetic of dates and ages. Class_E_Geom: position on the page.", enum=list(pf.ALLOWED_ANCHOR_CLASSES)),
            anchor_ref=_text("settle: the other record, with archive, book and page.", longest=512), settled_reading=_text("settle: the reading that it proves.", longest=2048),
            notes=_text(longest=2048, default=""), gate=_text(enum=[g for g in pf.ALLOWED_UNFREEZE_GATES if g != "external_evidence"]),
            reason=_text("unfreeze: why.", longest=2048), new_image_sha256=_SHA | {"description": "better_capture: hash of the sharper picture."},
            word_px_before={"type": "integer", "minimum": 1, "description": "better_capture: width in pixels of one word of the passage in the old picture."},
            word_px_now={"type": "integer", "minimum": 1, "description": "better_capture: width of the same word in the new picture."},
        ),
        _MUTATE_ANNOTATIONS,
    ),
    _tool(
        "archivist_task_lease", "Manage Agent Task Leases",
        "Reserve work so that two agents never do the same. claim: owner, scope, resources; save the token, it is shown once. checkpoint: task_id, token, coverage, outcome, next_check. "
        "release: task_id, token, outcome. reconcile: close a lease that ran out: task_id, owner, outcome. status: who does what now.",
        _schema(
            ("action",), action=_text(enum=["status", "claim", "checkpoint", "release", "reconcile"]), vault_path=_VAULT, task_id=_text(longest=128), token=_text(longest=128),
            owner=_text("Agent owner (claim) or reconciler (reconcile).", longest=128), scope=_text("Bounded research question (claim)."),
            resources={"type": "array", "items": _needed(longest=256), "description": "What you reserve: a register, a file or a folder (e.g. ['register:CODE'] or ['tree.ged'])."},
            ttl_minutes={"type": "number", "minimum": 1, "maximum": 1440, "default": 120}, coverage=_text("What was covered: pages, years, names.", longest=2048),
            outcome=_text("What came out, also when nothing was found.", longest=4096), next_check=_text("What should be done next.", longest=2048),
            note=_text(longest=2048, default=""), handoff=_text("release: file with the findings. It must exist.", default=""),
            renew_hours={"type": "number", "minimum": 0.0, "maximum": 24.0, "default": 0.0},
        ),
        _MUTATE_ANNOTATIONS,
    ),
    _tool(
        "archivist_steward_audit", "Steward Vault Audit & Benchmark",
        "audit: health of the vault (expired leases, open passages, storage, index, findings not entered). dream: the same, written as a daily report into the vault. eval: test the harness itself.",
        _schema(("mode",), mode=_text(enum=["audit", "dream", "eval"]), vault_path=_VAULT),
        _IDEMPOTENT_WRITE_ANNOTATIONS,
    ),
]


# --------------------------------------------------------------------------------------
# Checking arguments
# --------------------------------------------------------------------------------------

_TYPES: dict[str, tuple[Callable[[Any], bool], str]] = {
    "string": (lambda v: isinstance(v, str), "text"),
    "boolean": (lambda v: isinstance(v, bool), "true or false"),
    "integer": (lambda v: isinstance(v, int) and not isinstance(v, bool), "a whole number"),
    "number": (lambda v: isinstance(v, (int, float)) and not isinstance(v, bool), "a number"),
    "array": (lambda v: isinstance(v, list), "a list"),
}


def _problems_with(name: str, value: Any, spec: dict[str, Any]) -> list[str]:
    fits, kind = _TYPES[spec["type"]]
    if not fits(value):
        return [f"{name} must be {kind}."]
    if "enum" in spec and value not in spec["enum"]:
        return [f"{name} must be one of: {', '.join(spec['enum'])}."]
    if isinstance(value, list):
        return [problem for number, item in enumerate(value, 1) for problem in _problems_with(f"{name}, entry {number},", item, spec["items"])]
    if isinstance(value, str):
        if spec.get("minLength") and not value.strip():
            return [f"{name} is empty."]
        if len(value) > spec.get("maxLength", len(value)):
            return [f"{name} has {len(value):,} characters; at most {spec['maxLength']:,} are allowed."]
        if "pattern" in spec and not re.search(spec["pattern"], value):
            return [f"{name} must be a full SHA-256 hash with 64 characters."]
    elif not isinstance(value, bool) and not spec.get("minimum", value) <= value <= spec.get("maximum", value):
        return [f"{name} must be between {spec.get('minimum', 'any')} and {spec.get('maximum', 'any')}."]
    return []


def argument_problems(schema: dict[str, Any], args: dict[str, Any]) -> list[str]:
    """What is wrong with the arguments of a call, in plain words. Nothing is guessed or dropped."""
    fields = schema["properties"]
    unknown = [name for name in args if name not in fields]
    found = [f"Unknown: {', '.join(unknown)}. This tool knows: {', '.join(fields)}."] if unknown else []
    found += [f"Missing: {name}." for name in schema.get("required", ()) if name not in args]
    return found + [problem for name, value in args.items() if name in fields for problem in _problems_with(name, value, fields[name])]


def _vault_of(args: dict[str, Any]) -> Path:
    return Path(args.get("vault_path", "").strip() or hio.default_vault())


def _require(args: dict[str, Any], action: str, *names: str) -> None:
    if missing := [name for name in names if not str(args.get(name, "")).strip()]:
        raise ValueError(f"{action} also needs: {', '.join(missing)}.")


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


# --------------------------------------------------------------------------------------
# One function for each tool. The arguments are checked, and defaults are filled in.
# --------------------------------------------------------------------------------------

def _check_archive_traps(a: dict[str, Any]) -> dict[str, Any]:
    traps = hio.detect_archive_traps(a["text"])
    return {"query": a["text"], "trap_count": len(traps), "traps": traps}


def _classify_model(a: dict[str, Any]) -> dict[str, Any]:
    family, tier, rank = pf.classify_model(a["model_id"])
    return {"model_id": a["model_id"], "family": family, "tier": tier, "rank": rank}


def _gedcom_bytes(a: dict[str, Any]) -> tuple[bytes, str]:
    text, path = a.get("gedcom_text", ""), a.get("gedcom_path", "").strip()
    if bool(text.strip()) == bool(path):
        raise ValueError("Give either gedcom_path or gedcom_text.")
    return (hio.read_verified(Path(path)), path) if path else (text.encode("utf-8"), "<mcp-inline>")


def _audit_gedcom(a: dict[str, Any]) -> dict[str, Any]:
    raw, label = _gedcom_bytes(a)
    return gh.audit_gedcom_bytes(raw, public_check=a["public_check"], living_cutoff_year=a.get("living_cutoff_year"), label=label)


def _tree_check(a: dict[str, Any]) -> dict[str, Any]:
    raw, label = _gedcom_bytes(a)
    exceptions = tc.read_exceptions(Path(a["ignore_path"]) if a.get("ignore_path") else None)
    report = tc.check_tree(raw, only=a.get("only", ()), root=a.get("root", ""), exceptions=exceptions)
    seen: Counter[str] = Counter()
    shown = []
    for finding in report["findings"]:
        seen[finding["test"]] += 1
        if not a["limit"] or seen[finding["test"]] <= a["limit"]:
            shown.append(finding)
    return {"file": label, **report, "findings": shown, "findings_not_shown": len(report["findings"]) - len(shown)}


def _lessons(a: dict[str, Any]) -> dict[str, Any]:
    return ls.for_step(a.get("step", ""), limit=a["limit"])


def _quote_check(a: dict[str, Any]) -> dict[str, Any]:
    return qc.check(a["page_text"], a["quotations"])


def _before_step(a: dict[str, Any]) -> dict[str, Any]:
    return gate.run(a["step"], _vault_of(a), {name: value for name, value in a.items() if name in gate.FACTS})


def _playbook(a: dict[str, Any]) -> dict[str, Any]:
    rel, description = PLAYBOOK_TOPICS[a["topic"]]
    content = hio.read_text_verified(hio.resolve_asset(rel))
    if a.get("section_filter", "").strip():
        content = _filter_markdown_sections(content, a["section_filter"])
    return {"topic": a["topic"], "description": description, "asset": rel, "content": content}


def _init_vault(a: dict[str, Any]) -> dict[str, Any]:
    return iv.initialize_vault(_vault_of(a), demo=a["demo"])


def _vault_search(a: dict[str, Any]) -> dict[str, Any]:
    vault = _vault_of(a)
    rebuilt = {"index_rebuilt": vi.build_index(vault)} if a["rebuild_index"] else {}
    return vi.search_vault(vault, a["query"], limit=a["limit"]) | rebuilt


def _paleo_preflight(a: dict[str, Any]) -> dict[str, Any]:
    return pf.check_preflight(
        _vault_of(a), span_id=a["span_id"], image_sha256=a["image_sha256"], model_id=a["model_id"], strict_preflight=a["strict_preflight"],
        require_tier1_peer=a["require_tier1_peer"], other_than=tuple(a["other_than"]),
    )


def _paleo_record(a: dict[str, Any]) -> dict[str, Any]:
    return pf.record_attempt(_vault_of(a), **{name: value for name, value in a.items() if name != "vault_path"})


def _paleo_blind(a: dict[str, Any]) -> dict[str, Any]:
    return pf.generate_blind_packet(_vault_of(a), span_id=a["span_id"], for_family=a["for_family"])


def _paleo_settle(a: dict[str, Any]) -> dict[str, Any]:
    if a["action"] == "settle":
        _require(a, "settle", "anchor_class", "anchor_ref", "settled_reading")
        return pf.settle_by_anchor(
            _vault_of(a), span_id=a["span_id"], anchor_class=a["anchor_class"], reading=a["settled_reading"], source_ref=a["anchor_ref"], notes=a["notes"],
        )
    _require(a, "unfreeze", "gate", "reason")
    return pf.unfreeze_span(
        _vault_of(a), span_id=a["span_id"], gate=a["gate"], justification=a["reason"], new_image_sha256=a.get("new_image_sha256", ""),
        word_px_before=a.get("word_px_before", 0), word_px_now=a.get("word_px_now", 0),
    )


def _task_lease(a: dict[str, Any]) -> dict[str, Any]:
    vault, action = _vault_of(a), a["action"]
    if action == "status":
        return rt.get_status(vault)
    if action == "claim":
        _require(a, action, "owner", "scope")
        return rt.claim_task(vault, owner=a["owner"], question=a["scope"], resources=a.get("resources") or ["general"], hours=a["ttl_minutes"] / 60)
    if action == "checkpoint":
        _require(a, action, "task_id", "token")
        return rt.checkpoint_task(
            vault, task_id=a["task_id"], token=a["token"], coverage=a.get("coverage") or a["note"] or "checkpoint",
            outcome=a.get("outcome") or a["note"] or "in_progress", next_check=a.get("next_check") or "continue", renew_hours=a["renew_hours"],
        )
    _require(a, action, "task_id", "outcome", "token" if action == "release" else "owner")
    if action == "release":
        result = f"{a['outcome']} {a['note']}".strip()
        return rt.release_task(vault, task_id=a["task_id"], token=a["token"], result=result, handoff=a["handoff"])
    return rt.reconcile_expired(vault, task_id=a["task_id"], reconciler=a["owner"], result=a["outcome"])


def _steward(a: dict[str, Any]) -> dict[str, Any]:
    if a["mode"] == "eval":
        return st.run_eval()
    return st.run_audit(_vault_of(a)) if a["mode"] == "audit" else st.write_dream_report(_vault_of(a))


HANDLERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "archivist_lessons": _lessons,
    "archivist_before_step": _before_step,
    "archivist_tree_check": _tree_check,
    "archivist_quote_check": _quote_check,
    "archivist_check_archive_traps": _check_archive_traps,
    "archivist_classify_paleo_model": _classify_model,
    "archivist_audit_gedcom_text": _audit_gedcom,
    "archivist_get_playbook": _playbook,
    "archivist_init_vault": _init_vault,
    "archivist_vault_search": _vault_search,
    "archivist_paleo_preflight": _paleo_preflight,
    "archivist_paleo_record_attempt": _paleo_record,
    "archivist_paleo_blind_packet": _paleo_blind,
    "archivist_paleo_settle_or_unfreeze": _paleo_settle,
    "archivist_task_lease": _task_lease,
    "archivist_steward_audit": _steward,
}


def _execute_tool(name: str, args: Any) -> dict[str, Any]:
    schema = next(tool["inputSchema"] for tool in TOOLS if tool["name"] == name)
    args = {} if args is None else args
    if not isinstance(args, dict):
        return _tool_err("Tool arguments must be a JSON object.")
    if problems := argument_problems(schema, args):
        return _tool_err("NOT DONE: " + " ".join(problems))
    defaults = {field: spec["default"] for field, spec in schema["properties"].items() if "default" in spec}
    try:
        return _tool_ok(HANDLERS[name](defaults | args))
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        return _tool_err(f"NOT DONE: {hio.reason_of(exc)}")
    except Exception as exc:  # a fault in one tool must not end the session
        return _tool_err(f"NOT DONE, because of a fault in the tool: {type(exc).__name__}: {exc}")


def _get_prompt(name: str, args: Any) -> dict[str, Any]:
    arg_map = args if isinstance(args, dict) else {}
    if name == "start-genealogy-session":
        focus = str(arg_map.get("ancestor_or_parish") or "the highest-leverage open ancestor gap").strip()
        msg = (
            f"Before editing files or searching paid portals for {focus}:\n"
            "1. Call archivist_get_playbook(topic='start_here') once. Then call archivist_lessons(step='search') and keep to these rules. Call it again for each new kind of step.\n"
            "2. Call archivist_task_lease(action='status'), then claim one bounded question. Save the token in a file.\n"
            "3. Call archivist_vault_search to review primary scans and earlier searches before opening any website.\n"
            "4. Call archivist_before_step before each search, reading, link, change of a shared file and publication. On STOP, do not go on. On ASK, ask a person.\n"
            "5. Separate pixels, literal text, event person, identity, and link at every claim."
        )
        return {"description": "Orient an AI agent in a genealogy vault", "messages": [{"role": "user", "content": {"type": "text", "text": msg}}]}

    if name == "exhaust-free-primary-archives":
        region = str(arg_map.get("region") or "all relevant regions (Portugal/Lusophone, China/Sinophone, Russia/Slavic, Immigrant/DNA)").strip()
        msg = (
            f"Call archivist_get_playbook(topic='regional_archives') for {region}. Exhaust national/district parish folios, "
            "civil registries, military conscription books, gazetteers/jiapu catalogs, and diplomatic lists BEFORE touching secondary aggregator trees. "
            "Call archivist_before_step(step='search') for each register. Record every empty search in Negative_Searches.md: register, years, first and last picture, "
            "picture size, names, and what the search does not rule out."
        )
        return {"description": "Free primary archive checklist", "messages": [{"role": "user", "content": {"type": "text", "text": msg}}]}

    if name == "paleography-blind-second-opinion":
        span_id = str(arg_map.get("span_id") or "").strip()
        for_family = str(arg_map.get("for_family") or "").strip()
        if not (span_id and for_family):
            raise ValueError("paleography-blind-second-opinion requires span_id and for_family")
        msg = (
            f"Call archivist_paleo_blind_packet(span_id={span_id!r}, for_family={for_family!r}). "
            "Give the second reader only neutral_prompt and the enlarged crop, saved under the name in send_as. No names, no dates, no earlier reading. "
            "Log the answer with archivist_paleo_record_attempt. If both readers agree, the passage is still not settled: look for another record and call archivist_paleo_settle_or_unfreeze."
        )
        return {"description": "Clean blind second-opinion paleography workflow", "messages": [{"role": "user", "content": {"type": "text", "text": msg}}]}

    if name == "stage-b-gedcom-gate":
        vp = str(arg_map.get("vault_path") or "vault")
        msg = (
            f"Save the new version of the tree beside the old one and call archivist_before_step(step='write', vault_path={vp!r}, candidate=...). It compares people, links and new errors. "
            "Then run archivist_tree_check on it and settle every new probable error. Make an undo file with `archivist gedcom create-patch` before you replace the old version. "
            "For a public tree also call archivist_audit_gedcom_text with public_check=true and archivist_before_step(step='publish'), and wait for the yes of a person."
        )
        return {"description": "Stage B GEDCOM safety & privacy gate", "messages": [{"role": "user", "content": {"type": "text", "text": msg}}]}

    raise KeyError(f"Unknown prompt: {name}")


def _read_resource(uri: str) -> dict[str, Any]:
    for res in RESOURCES:
        if res["uri"] == uri:
            path = hio.resolve_asset(res["_asset"])
            text = hio.read_text_verified(path)
            return {"contents": [{"uri": uri, "mimeType": res["mimeType"], "text": text}]}
    raise KeyError(f"Unknown resource URI: {uri}")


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
        if tname not in HANDLERS:
            return _rpc_error(ident, -32602, f"Unknown tool {tname!r}"), initialized
        return {"jsonrpc": "2.0", "id": ident, "result": _execute_tool(tname, params.get("arguments"))}, initialized

    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": ident, "result": {"prompts": PROMPTS}}, initialized

    if method == "prompts/get":
        pname = str(params.get("name") or "")
        try:
            res = _get_prompt(pname, params.get("arguments"))
        except (KeyError, ValueError) as exc:
            return _rpc_error(ident, -32602, hio.reason_of(exc)), initialized
        return {"jsonrpc": "2.0", "id": ident, "result": res}, initialized

    if method == "resources/list":
        public_res = [{k: v for k, v in r.items() if not k.startswith("_")} for r in RESOURCES]
        return {"jsonrpc": "2.0", "id": ident, "result": {"resources": public_res}}, initialized

    if method == "resources/read":
        uri = str(params.get("uri") or "")
        try:
            res = _read_resource(uri)
        except (KeyError, OSError) as exc:
            return _rpc_error(ident, -32602, hio.reason_of(exc)), initialized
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
    hio.use_utf8_output()
    return serve()


if __name__ == "__main__":
    raise SystemExit(main())
