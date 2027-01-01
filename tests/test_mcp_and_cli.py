#!/usr/bin/env python3
"""Unit & protocol regression tests for archivist-harness stdio MCP server and unified CLI."""
from __future__ import annotations

import io
import json
from pathlib import Path
import re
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
            json.dumps({"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": ["archivist_lessons"], "arguments": {}}}),
            json.dumps({"jsonrpc": "2.0", "id": 11, "method": "ping"}),
        ])
        self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11])
        self.assertEqual(replies[9]["error"]["code"], -32602)
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "archivist-harness")
        self.assertEqual(len(replies[2]["result"]["tools"]), 22)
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
        self.assertIn("tombo.pt/f/CODE", pb["content"])  # the whole chapter, not only its heading
        self.assertNotIn("Familio.org", pb["content"])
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
                        "knew_the_answer": "no", "answered_by": "Claude Opus 5.5",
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

    def test_a_tree_is_compared_with_the_one_online_without_a_shell(self):
        with tempfile.TemporaryDirectory() as folder:
            mcp._execute_tool("archivist_init_vault", {"vault_path": folder, "demo": True})
            tree = Path(folder) / "sample_tree.ged"
            export = Path(folder) / "export.ged"
            text = tree.read_text(encoding="utf-8")
            lines = text.splitlines(keepends=True)
            dates = [number for number, line in enumerate(lines) if line.startswith("2 DATE ")]
            for number in dates[:3]:
                lines[number] = "2 DATE 1 JAN 1500\n"
            export.write_text("".join(lines), encoding="utf-8")

            def call(**arguments) -> tuple[bool, dict | str]:
                answer = mcp._execute_tool("archivist_readback", {"file_path": str(tree), **arguments})
                return answer["isError"], answer.get("structuredContent") or answer["content"][0]["text"]

            _, plan = call()
            self.assertGreater(plan["must_show"]["people"], 0)
            self.assertEqual(call(export_path=str(tree))[1]["differences"], {})
            _, found = call(export_path=str(export), limit=1)
            changed = {kind: rows for kind, rows in found["differences"].items() if isinstance(rows, list)}
            self.assertEqual((len(found["correct_first"]), found["correct_first"][0]["way"]), (1, "contradicts"))
            self.assertIn("contradicts", found["ways"])
            self.assertEqual({len(rows) for rows in changed.values()}, {1})
            _, everything = call(export_path=str(export), limit=0)
            self.assertFalse(any(name.endswith("_not_shown") for name in (*everything, *everything["differences"])))
            self.assertIn("--root compares two trees", call(root="@I1@")[1])
            self.assertTrue(call(export_path=str(Path(folder) / "nowhere.ged"))[0])

    def test_the_facts_of_a_report_without_a_shell(self):
        with tempfile.TemporaryDirectory() as folder:
            mcp._execute_tool("archivist_init_vault", {"vault_path": folder, "demo": True})
            tree = str(Path(folder) / "sample_tree.ged")

            def call(**arguments) -> tuple[bool, dict | str]:
                answer = mcp._execute_tool("archivist_not_entered", {"gedcom_path": tree, "vault_path": folder, **arguments})
                return answer["isError"], answer.get("structuredContent") or answer["content"][0]["text"]

            report = "| Record | Fact | Date |\n|---|---|---|\n| @I1@ | birth | 14 MAY 1798 |\n| @I1@ | death | 2 JUN 1861 |\n"
            for arguments, facts, there in (({}, 3, 1), ({"report_paths": [str(Path(folder) / "stage_a")]}, 3, 1), ({"report_text": report}, 2, 1)):
                refused, found = call(**arguments)
                self.assertFalse(refused, found)
                self.assertEqual((found["facts"], found["in_the_tree"], len(found["not_entered"])), (facts, there, 1), arguments)
            self.assertIn("The report has no table with the columns Record, Fact and Date or name.", call(report_text="Manuel died in 1861.")[1])
            many = report + "| @I1@ | death | 3 JUN 1861 |\n" * 60
            found = call(report_text=many, report_paths=[str(Path(folder) / "stage_a")])[1]
            self.assertEqual((found["reports"], found["facts"], len(found["not_entered"]), found["not_entered_not_shown"]), (2, 65, 50, 12))
            self.assertEqual(len(call(report_text=many, limit=0)[1]["not_entered"]), 61)

    def test_the_texts_give_the_right_number_of_tools_and_name_them_all(self):
        """The badge and one list still said 20 when there were 21."""
        root = Path(cli.__file__).resolve().parents[1]
        names = [tool["name"] for tool in mcp.TOOLS]
        texts = {name: (root / name).read_text(encoding="utf-8") for name in ("README.md", "llms.txt", "SKILL.md")}
        for name, text in texts.items():
            said = [int(number) for number in re.findall(r"\b(\d+)[ _]tools\b", text)]
            self.assertTrue(said, name)
            self.assertEqual(set(said), {len(names)}, name)
        for name in ("README.md", "llms.txt"):
            self.assertEqual([tool for tool in names if f"`{tool}`" not in texts[name]], [], name)

    def test_books_acts_and_saved_pictures_without_a_shell(self):
        with tempfile.TemporaryDirectory() as folder:
            def call(tool: str, **arguments) -> tuple[bool, dict | str]:
                answer = mcp._execute_tool(tool, arguments if tool == "archivist_same_facts" else {"vault_path": folder, **arguments})
                return answer["isError"], answer.get("structuredContent") or answer["content"][0]["text"]

            mcp._execute_tool("archivist_init_vault", {"vault_path": folder, "demo": True})
            tree = str(Path(folder) / "sample_tree.ged")
            _, found = call("archivist_acts", action="match", gedcom_path=tree, limit=1)
            self.assertGreater(found["acts"], 0)
            self.assertLessEqual(len(found["probable"]), 1)
            self.assertIn("match also needs: gedcom_path", call("archivist_acts", action="match")[1])
            self.assertIn("new also needs: code", call("archivist_acts", action="new")[1])
            refused, made = call("archivist_acts", action="new", code="XYZ01/2/3")
            self.assertFalse(refused)
            self.assertTrue((Path(folder) / "page_index" / "XYZ01_2_3.tsv").is_file())
            self.assertIn("page_index/XYZ01_2_3.tsv", made["answer"][0].replace("\\", "/"))
            self.assertEqual(call("archivist_acts", action="check", code="XYZ01/2/3")[1]["lists"][0]["acts"], 0)
            self.assertTrue(call("archivist_book", code="XYZ01/2/3", values=["years=1690"])[0] is False)
            self.assertIn("1690", " ".join(call("archivist_book", code="XYZ01/2/3")[1]["answer"]))
            self.assertIn("is no field of a card", call("archivist_book", code="XYZ01/2/3", values=["colour=blue"])[1])
            (Path(folder) / "XYZ01_2_3_m0012.jpg").write_bytes(b"\xff\xd8\xff" + b"0" * 3000)
            self.assertTrue(call("archivist_held", code="XYZ01/2/3", page="m0012")[1]["here"])
            self.assertFalse(call("archivist_held", code="XYZ01/2/3", page="m0013")[1]["here"])
            _, facts = call("archivist_same_facts", old_text="Rosa Papoila casou a 4 de Mayo de 1722.", new_text="Rosa Papoila married Tomé Lagarto on 5 May 1722.")
            self.assertEqual({one["kind"] for one in facts["new"]}, {"name", "date"})

    def test_a_task_is_closed_with_one_word_and_a_result(self):
        with tempfile.TemporaryDirectory() as folder:
            def call(**arguments) -> tuple[bool, dict | str]:
                answer = mcp._execute_tool("archivist_task_lease", {"vault_path": folder, **arguments})
                return answer["isError"], answer.get("structuredContent") or answer["content"][0]["text"]

            _, lease = call(action="claim", owner="ana", scope="Baptisms of Vila Nova", resources=["register:CNT14/3/7:m0001-m0060"])
            self.assertNotIn("token", lease)
            task = {"action": "release", "task_id": lease["task"]["task_id"]}
            refused, text = call(**task, outcome="Images 1-60 read, nobody called Papoila")
            self.assertTrue(refused)
            self.assertIn('outcome="nothing" and note="Images 1-60 read, nobody called Papoila"', text)
            self.assertIn("release also needs: note", call(**task, outcome="nothing")[1])
            self.assertIn("belongs to ana", call(**task, outcome="nothing", note="Images 1-60 read, nobody called Papoila")[1])
            task["owner"] = "ana"
            self.assertIn("pages or years that you searched", call(**task, outcome="nothing", note="Nobody called Papoila is there")[1])
            refused, closed = call(**task, outcome="nothing", note="Images 1-60 read, nobody called Papoila")
            self.assertEqual((refused, closed["outcome"], closed["result"]), (False, "nothing", "Images 1-60 read, nobody called Papoila"))

    def test_tasks_without_a_resource_do_not_keep_each_other_out(self):
        with tempfile.TemporaryDirectory() as folder:
            def claim(owner: str, scope: str, *resources: str) -> dict | str:
                answer = mcp._execute_tool("archivist_task_lease", {"vault_path": folder, "action": "claim", "owner": owner, "scope": scope} | ({"resources": list(resources)} if resources else {}))
                return answer.get("structuredContent") or answer["content"][0]["text"]

            self.assertIn("No resource was named, so this keeps nobody out", claim("ana", "Baptisms of Vila Nova")["warnings"][0])
            self.assertEqual(claim("rui", "A map of Moinho Velho")["task"]["owner"], "rui")
            self.assertIn("same question", claim("eva", "A map of Moinho Velho"))
            self.assertEqual(claim("ana", "Weddings of the mill", "tree.ged")["task"]["owner"], "ana")
            self.assertIn("tree.ged is held by ana", claim("rui", "Burials of the mill", "tree.ged"))

    def test_the_facts_of_a_printed_task_command_can_be_sent_without_a_shell(self):
        fields = next(tool for tool in mcp.TOOLS if tool["name"] == "archivist_task_lease")["inputSchema"]["properties"]
        commands = next(action.choices for action in mcp.rt._build_parser()._actions if isinstance(action.choices, dict))
        others = {"question": "scope", "what": "scope", "resource": "resources", "hours": "ttl_minutes", "result": "note", "next": "next_check"}
        for name in ("claim", "checkpoint", "release", "expect"):
            for option in {action.dest for action in commands[name]._actions} - {"help", "vault"}:
                self.assertIn(others.get(option, option), fields, f"task {name}: {option}")

    def test_cli_describe_manifest(self):
        manifest = cli.describe_manifest()
        self.assertEqual(manifest["name"], "archivist-harness")
        self.assertEqual(len(manifest["mcp_tools"]), 22)
        self.assertEqual(len(manifest["mcp_prompts"]), 4)
        self.assertEqual(len(manifest["mcp_resources"]), 4)

    def test_gedcom_raw_conc_utf8_split_detection(self):
        import gedcom_history as gh
        raw = b"0 @I1@ INDI\n1 NOTE prefix\n2 CONC \xe4\xb8\n0 TRLR\n"
        rep = gh.audit_gedcom_bytes(raw)
        self.assertEqual(rep["conc_utf8_warnings"], 1)


if __name__ == "__main__":
    unittest.main()
