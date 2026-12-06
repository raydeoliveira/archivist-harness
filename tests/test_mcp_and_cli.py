#!/usr/bin/env python3
"""Unit & protocol regression tests for archivist-harness stdio MCP server and unified CLI."""
from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from archivist_harness import cli  # noqa: E402
from archivist_harness import mcp_server as mcp  # noqa: E402


def _run_mcp_session(lines: list[str]) -> list[dict]:
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    src = io.BytesIO(payload)
    dst = io.StringIO()
    rc = mcp.serve(source=src, target=dst)
    assert rc == 0
    return [json.loads(line) for line in dst.getvalue().splitlines() if line.strip()]


class McpAndCliTestSuite(unittest.TestCase):
    def test_mcp_uninitialized_error_and_protocol_codes(self):
        replies = _run_mcp_session([
            "{not-json",
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": None, "method": "ping"}),
        ])
        self.assertEqual(replies[0]["error"]["code"], -32700)
        self.assertEqual(replies[1]["error"]["code"], -32002)
        self.assertEqual(replies[2]["error"]["code"], -32600)

    def test_mcp_initialize_prompts_resources_and_notifications(self):
        replies = _run_mcp_session([
            json.dumps({
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-11-25", "clientInfo": {"name": "test", "version": "1.0"}, "capabilities": {}},
            }),
            # Notification without id must not emit a response
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 4, "method": "prompts/list", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 5, "method": "prompts/get", "params": {"name": "start-genealogy-session", "arguments": {"ancestor_or_parish": "MMV05"}}}),
            json.dumps({"jsonrpc": "2.0", "id": 6, "method": "resources/list", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 7, "method": "resources/read", "params": {"uri": "archivist://config/archive-traps"}}),
            json.dumps({"jsonrpc": "2.0", "id": 8, "method": "nonexistent/method", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "unknown_tool", "arguments": {}}}),
        ])
        self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4, 5, 6, 7, 8, 9])
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "archivist-harness")
        self.assertEqual(len(replies[2]["result"]["tools"]), 12)
        self.assertEqual(len(replies[3]["result"]["prompts"]), 4)
        self.assertIn("MMV05", replies[4]["result"]["messages"][0]["content"]["text"])
        self.assertEqual(len(replies[5]["result"]["resources"]), 4)
        self.assertIn("MMV07", replies[6]["result"]["contents"][0]["text"])
        self.assertEqual(replies[7]["error"]["code"], -32601)
        self.assertEqual(replies[8]["error"]["code"], -32602)

    def test_stateless_mcp_tools(self):
        # Trap detection + model classification + playbook + GEDCOM CONC/Privacy audit
        ged = "0 @I1@ INDI\n1 NAME Joao /Silva/\n1 BIRT\n2 DATE 1995\n1 NOTE test@example.com\n0 TRLR\n"
        replies = _run_mcp_session([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "clientInfo": {"name": "test", "version": "1.0"}, "capabilities": {}}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "archivist_check_archive_traps", "arguments": {"text": "Check MMV07 and PAND04"}}}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "archivist_classify_paleo_model", "arguments": {"model_id": "Gemini 4 Neon"}}}),
            json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "archivist_get_playbook", "arguments": {"topic": "regional_archives", "section_filter": "Lusophone"}}}),
            json.dumps({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "archivist_audit_gedcom_text", "arguments": {"gedcom_text": ged, "public_check": True}}}),
        ])
        traps = replies[1]["result"]["structuredContent"]
        self.assertEqual(traps["trap_count"], 2)
        cls = replies[2]["result"]["structuredContent"]
        self.assertEqual(cls["tier"], "tier_1_sota_paleography")
        pb = replies[3]["result"]["structuredContent"]
        self.assertIn("Lusophone", pb["content"])
        aud = replies[4]["result"]["structuredContent"]
        self.assertFalse(aud["clean"])
        self.assertGreaterEqual(len(aud["privacy_hits"]), 2)

    def test_stateful_mcp_vault_paleo_tasks_and_steward(self):
        with tempfile.TemporaryDirectory() as td:
            vpath = str(Path(td) / "vault")
            sha1 = "a" * 64
            replies = _run_mcp_session([
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "clientInfo": {"name": "test", "version": "1.0"}, "capabilities": {}}}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "archivist_init_vault", "arguments": {"vault_path": vpath, "demo": True}}}),
                json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "archivist_vault_search", "arguments": {"vault_path": vpath, "query": "Silva River Parish"}}}),
                json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "archivist_paleo_preflight", "arguments": {"vault_path": vpath, "span_id": "SP-MCP", "image_sha256": sha1, "model_id": "Gemini 4 Neon"}}}),
                json.dumps({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {
                    "name": "archivist_paleo_record_attempt",
                    "arguments": {
                        "vault_path": vpath, "span_id": "SP-MCP", "source_id": "S1", "image_sha256": sha1,
                        "model_id": "Gemini 4 Neon", "reading": "Silva", "technique": "3x CLAHE crop",
                        "confidence_level": "medium", "confidence_score": 0.65,
                        "confidence_rationale": "Faded ascender", "field_scope": "Surname 'Silva/Sousa' [Silva|Sousa]",
                    },
                }}),
                json.dumps({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "archivist_paleo_blind_packet", "arguments": {"vault_path": vpath, "span_id": "SP-MCP", "for_family": "anthropic-claude-frontier"}}}),
                json.dumps({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {
                    "name": "archivist_paleo_record_attempt",
                    "arguments": {
                        "vault_path": vpath, "span_id": "SP-MCP", "source_id": "S1", "image_sha256": sha1,
                        "model_id": "Claude Opus 5.5", "reading": "Sousa", "technique": "3x CLAHE crop",
                        "confidence_level": "medium", "confidence_score": 0.62, "confidence_rationale": "No tilde",
                    },
                }}),
                json.dumps({"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "archivist_paleo_settle_or_unfreeze", "arguments": {"vault_path": vpath, "action": "settle", "span_id": "SP-MCP", "anchor_class": "Class_G_I", "anchor_ref": "S2-INDEX", "settled_reading": "Silva"}}}),
                json.dumps({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "archivist_task_lease", "arguments": {"vault_path": vpath, "action": "claim", "owner": "agent-a", "scope": "Verify MMV05"}}}),
                json.dumps({"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "archivist_steward_audit", "arguments": {"vault_path": vpath, "mode": "audit"}}}),
            ])
            self.assertFalse(replies[1]["result"]["isError"])
            self.assertGreaterEqual(replies[2]["result"]["structuredContent"]["count"], 1)
            self.assertTrue(replies[3]["result"]["structuredContent"]["eligible"])
            self.assertTrue(replies[5]["result"]["structuredContent"]["field_scope_sanitized"])
            self.assertNotIn("Sousa", replies[5]["result"]["structuredContent"]["blind_scope"])
            self.assertEqual(replies[6]["result"]["structuredContent"]["span"]["status"], "frozen")
            self.assertEqual(replies[7]["result"]["structuredContent"]["status"], "settled_by_anchor")
            claim_res = replies[8]["result"]["structuredContent"]
            self.assertEqual(claim_res["task"]["owner"], "agent-a")
            self.assertFalse(replies[9]["result"]["isError"])

    def test_cli_describe_manifest(self):
        manifest = cli.describe_manifest()
        self.assertEqual(manifest["name"], "archivist-harness")
        self.assertEqual(len(manifest["mcp_tools"]), 12)
        self.assertEqual(len(manifest["mcp_prompts"]), 4)
        self.assertEqual(len(manifest["mcp_resources"]), 4)

    def test_gedcom_raw_conc_utf8_split_detection(self):
        import gedcom_history as gh
        raw = b"0 @I1@ INDI\n1 NOTE prefix\n2 CONC \xe4\xb8\n0 TRLR\n"
        rep = gh.audit_gedcom_bytes(raw)
        self.assertEqual(rep["conc_utf8_warnings"], 1)


if __name__ == "__main__":
    unittest.main()
