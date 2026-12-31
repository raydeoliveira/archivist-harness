"""Tests for the command line as a user meets it: every way to start it, options in any place, and exit codes."""
import io
import json
import os
from contextlib import chdir, redirect_stderr, redirect_stdout
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from archivist_harness import __version__, cli  # noqa: E402
from archivist_harness import mcp_server as mcp  # noqa: E402
import harness_io as hio  # noqa: E402


class CommandCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.folder = Path(self._tmp.name).resolve()

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def run_process(self, *command: str, **env: str) -> subprocess.CompletedProcess:
        """Run from a folder with a space and an accent in its name, because many family folders have them."""
        elsewhere = self.folder / "Família Papoila"
        elsewhere.mkdir(exist_ok=True)
        return subprocess.run(
            [sys.executable, "-B", *command], cwd=elsewhere, capture_output=True, text=True, encoding="utf-8", timeout=60, env={**os.environ, **env},
        )


class StartTests(CommandCase):
    def test_every_way_to_start_it(self) -> None:
        for command in (["-m", "archivist_harness", "--version"], ["-m", "archivist_harness.cli", "--version"], [str(ROOT / "archivist_harness" / "cli.py"), "--version"]):
            with self.subTest(command=command[-2]):
                done = self.run_process(*command, PYTHONPATH=str(ROOT))
                self.assertEqual((done.returncode, done.stdout.strip()), (0, __version__), done.stderr)

    def test_each_tool_starts_on_its_own(self) -> None:
        for path in sorted((ROOT / "tools").glob("*.py")):
            source = path.read_text(encoding="utf-8")
            if "hio.Parser(" in source:
                with self.subTest(tool=path.name):
                    done = self.run_process(str(path), "--help")
                    self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_program_says_how_to_call_it_where_the_command_is_missing(self) -> None:
        with mock.patch.object(hio.shutil, "which", return_value=None):
            self.assertIn("cli.py", hio.how_to_call())
        with mock.patch.object(hio.shutil, "which", return_value="archivist"):
            self.assertEqual(hio.how_to_call(), "")
            for cache in ("archive-v0", "environments-v2"):  # uvx: the command is on the PATH, but only while it runs
                with self.subTest(cache), mock.patch.object(hio.sys, "prefix", str(self.folder / cache / "a1b2")):
                    self.assertTrue(hio.how_to_call().endswith("uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist"))

    def test_the_vault_can_come_from_the_environment(self) -> None:
        vault = str(self.folder / "my vault")
        self.assertEqual(self.run_process(str(ROOT / "archivist_harness" / "cli.py"), "init", "--demo", ARCHIVIST_VAULT=vault).returncode, 0)
        done = self.run_process(str(ROOT / "archivist_harness" / "cli.py"), "search", "Silva", ARCHIVIST_VAULT=vault)
        self.assertGreater(json.loads(done.stdout)["count"], 0)

    def test_a_printed_command_names_the_vault_when_the_environment_names_another_one(self) -> None:
        cli, facts = str(ROOT / "archivist_harness" / "cli.py"), ("--register", "CNT14/3/7", "--years", "1700-1710", "--person", "Rosa Papoila")
        for name in ("vault", "other"):
            self.assertEqual(self.run_process(cli, "init", "--vault", name).returncode, 0)
        for environment, named in (("other", True), ("", False), ("vault", False)):
            with self.subTest(environment=environment):
                text = self.run_process(cli, "before", "search", "--vault", "vault", *facts, ARCHIVIST_VAULT=environment).stdout
                self.assertIs("archivist task claim --vault vault --owner" in text, named, text)
        claimed = self.run_process(cli, "task", "claim", "--vault", "vault", "--owner", "ana", "--question", "Read it", "--resource", "register:CNT14/3/7:m0001", ARCHIVIST_VAULT="other")
        self.assertRegex(json.loads(claimed.stdout)["note"], r"archivist task release T-\S+ --vault vault --owner ana")

    def test_the_home_folder_sign_works_where_no_shell_reads_it(self) -> None:
        cli, home, here = str(ROOT / "archivist_harness" / "cli.py"), {"HOME": str(self.folder), "USERPROFILE": str(self.folder)}, self.folder / "Família Papoila"
        self.assertEqual(self.run_process(cli, "init", "--demo", ARCHIVIST_VAULT="~/one vault", **home).returncode, 0)
        for command in (("init", "--vault", "~/two vaults"), ("task", "status", "--vault=~/one vault"), ("search", "Silva", "--vault", "~/one vault")):
            self.assertEqual(self.run_process(cli, *command, **home).returncode, 0, command)
        with mock.patch.dict(os.environ, home), chdir(here):
            self.assertFalse(mcp._execute_tool("archivist_task_lease", {"action": "status", "vault_path": "~/two vaults"})["isError"])
        self.assertEqual(list(here.iterdir()), [])
        self.assertTrue((self.folder / "one vault").is_dir() and (self.folder / "two vaults").is_dir())
        (here / "~" / "one vault").mkdir(parents=True)  # made by version 0.2.0
        with chdir(here):
            self.assertEqual(hio.from_home("~/one vault"), "~/one vault")

    def test_letters_that_the_console_cannot_show_do_not_lose_the_answer(self) -> None:
        done = self.run_process(str(ROOT / "archivist_harness" / "cli.py"), "traps", "Liceia 陳 MMV07", PYTHONIOENCODING="ascii")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["trap_count"], 1)


class OptionTests(CommandCase):
    def test_json_and_vault_may_stand_before_the_command(self) -> None:
        vault = str(self.folder / "vault")
        self.run_cli("init", "--vault", vault, "--demo")
        facts = ("search", "--register", "ZZZ9/1", "--years", "1700-1710", "--person", "Rosa Papoila")
        for args in (("--json", "--vault", vault, "before", *facts), (f"--vault={vault}", "--json", "before", *facts), ("before", *facts, "--json", "--vault", vault)):
            with self.subTest(args=args[:3]):
                code, text, _ = self.run_cli(*args)
                self.assertEqual((code, json.loads(text)["answer"]), (0, "GO"))
        self.assertEqual(json.loads(self.run_cli("--json", "lessons", "--step", "read")[1])["step"], "read")

    def test_exit_codes(self) -> None:
        good, bad = self.folder / "good.ged", self.folder / "bad.ged"
        people = "0 HEAD\n1 CHAR UTF-8\n0 @A@ INDI\n1 NAME Tomé /Papoila/\n1 SEX M\n1 BIRT\n2 DATE 1700\n1 DEAT\n2 DATE {death}\n0 TRLR\n"
        good.write_text(people.format(death=1770), encoding="utf-8")
        bad.write_text(people.format(death=1690), encoding="utf-8")
        self.assertEqual(self.run_cli("tree-check", str(good))[0], 0)
        self.assertEqual(self.run_cli("tree-check", str(bad))[0], 1)
        code, _, error = self.run_cli("tree-check", str(self.folder / "missing.ged"))
        self.assertEqual(code, 2)
        self.assertTrue(error.startswith("NOT DONE: "), error)
        self.assertNotIn("Traceback", error)
        act, hamlet = "act=Baptism, CNT14/3/7, f. 24v", "hamlet=Moinho Velho, tax roll of 1701"
        link = ("before", "link", "--person", "Rosa", "--person", "Tomé", "--relation", "child-of", "--namesakes", "nobody else in 1690-1720", "--evidence", act)
        self.assertEqual(self.run_cli(*link)[0], 2)
        self.assertEqual(self.run_cli(*link, "--evidence", hamlet)[0], 0)
        self.assertEqual(self.run_cli(*link, "--evidence", hamlet, "--against", "another surname")[0], 3)

    def test_the_manifest_names_every_command_and_exit_code(self) -> None:
        manifest = json.loads(self.run_cli("--describe")[1])
        parser = next(a for a in cli._build_parser()._actions if a.dest == "cmd")
        self.assertEqual({c["name"] for c in manifest["cli_commands"]}, set(parser.choices))
        self.assertEqual(set(manifest["exit_codes"]), {"0", "1", "2", "3"})
        self.assertEqual(manifest["version"], __version__)
        self.assertEqual(len(manifest["mcp_tools"]), len(mcp.TOOLS))

    def test_every_command_names_itself_in_its_help(self) -> None:
        for name in cli.FORWARDED:
            with self.subTest(command=name), self.assertRaises(SystemExit) as stop, redirect_stdout(io.StringIO()) as text:
                cli.main([name, "--help"])
            self.assertEqual(stop.exception.code, 0)
            self.assertTrue(text.getvalue().startswith(f"usage: archivist {name} "), text.getvalue()[:80])

    def test_a_guessed_option_brings_the_options_of_that_command(self) -> None:
        for args, right in (
            (("before", "search", "--register", "CNT14/3/7", "--years", "1700-1710", "--names", "Rosa Papoila"), "[--person NAME]"),
            (("task", "status", "--owner", "ana"), "usage: archivist task status "), (("tree-check", "tree.ged", "--vault=vault"), "[--ignore FILE]"),
            (("search", "Papoila", "--json"), "[--limit LIMIT]"),
        ):
            with self.subTest(args=args[:2]), self.assertRaises(SystemExit) as stop, redirect_stderr(io.StringIO()) as said:
                cli.main(list(args))
            self.assertEqual(stop.exception.code, 2)
            self.assertIn(right, said.getvalue())
            self.assertRegex(said.getvalue(), r"this command does not know --\w+")

    def test_a_missing_program_name_is_explained(self) -> None:
        with mock.patch("harness_io.shutil.which", return_value=None):
            self.assertIn("Write instead: python", self.run_cli("lessons", "--step", "read")[1])
        with mock.patch("harness_io.shutil.which", return_value="/usr/bin/archivist"):
            self.assertNotIn("Write instead", self.run_cli("lessons", "--step", "read")[1])

    def test_the_command_line_of_windows_knows_only_double_quotes(self) -> None:
        cases = {
            r"C:\Users\Ana Rosa\vault": r'"C:\Users\Ana Rosa\vault"', "C:\\scans\\": '"C:\\scans\\\\"', 'Who is "o velho"?': r'"Who is \"o velho\"?"',
            "CNT14/3/7": "CNT14/3/7", "": '""',
        }
        with mock.patch("harness_io.os.name", "nt"):
            self.assertEqual({text: hio.quoted(text) for text in cases}, cases)
        for text, word in cases.items():
            self.assertEqual(shlex.split(word), [text])


class McpToolTests(unittest.TestCase):
    TREE = "0 HEAD\n1 CHAR UTF-8\n0 @A@ INDI\n1 NAME Tomé /Papoila/\n1 SEX M\n1 BIRT\n2 DATE 1700\n1 DEAT\n2 DATE 1690\n0 TRLR\n"

    def call(self, name: str, **arguments) -> dict:
        replies, asked = io.StringIO(), [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "clientInfo": {}, "capabilities": {}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": arguments}},
        ]
        mcp.serve(source=io.BytesIO("".join(json.dumps(a) + "\n" for a in asked).encode()), target=replies)
        return json.loads(replies.getvalue().splitlines()[1])["result"]

    def test_the_schemas_and_the_handlers_fit_together(self) -> None:
        self.assertEqual([t["name"] for t in mcp.TOOLS], list(mcp.HANDLERS))
        for tool in mcp.TOOLS:
            with self.subTest(tool=tool["name"]):
                schema = tool["inputSchema"]
                self.assertFalse(schema["additionalProperties"])
                self.assertLessEqual(set(schema.get("required", ())), set(schema["properties"]))
                self.assertEqual(set(tool["annotations"]), {"readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"})
                for name, spec in schema["properties"].items():
                    self.assertIn(spec["type"], mcp._TYPES, name)

    def test_the_new_tools_answer(self) -> None:
        rules = self.call("archivist_lessons", step="link")["structuredContent"]
        self.assertEqual(rules["shown"], 5)
        found = self.call("archivist_tree_check", gedcom_text=self.TREE)["structuredContent"]
        self.assertEqual((found["counts"]["error"], found["findings"][0]["test"]), (1, "event-order"))
        self.assertIn("not which side is wrong", found["meaning"])
        self.assertIn("no proof", found["limits"])
        gate = self.call("archivist_before_step", step="link", person=["Rosa", "Tomé"], relation="child-of", evidence=["tree=somebody's tree"], namesakes="nobody else in 1690-1720")
        self.assertEqual((gate["isError"], gate["structuredContent"]["answer"]), (False, "STOP"))
        quotes = self.call("archivist_quote_check", page_text="Rosa f.a de Thomé Papoila", quotations=["Rosa f.a de Baltasar"])
        self.assertEqual(quotes["structuredContent"]["results"][0]["not_on_the_page"], ["baltasar"])

    def test_wrong_arguments_are_refused_and_named(self) -> None:
        for name, arguments, part in (
            ("archivist_audit_gedcom_text", {"gedcom_text": self.TREE, "publiccheck": True}, "Unknown: publiccheck"),
            ("archivist_before_step", {}, "Missing: step"),
            ("archivist_before_step", {"step": "cook"}, "must be one of"),
            ("archivist_tree_check", {"gedcom_text": self.TREE, "limit": "10"}, "a whole number"),
            ("archivist_tree_check", {}, "Give either gedcom_path or gedcom_text"),
            ("archivist_paleo_preflight", {"span_id": "S", "image_sha256": "abc", "model_id": "m"}, "full SHA-256"),
            ("archivist_quote_check", {"page_text": "Rosa", "quotations": "Rosa"}, "must be a list"),
        ):
            with self.subTest(name=name, arguments=list(arguments)):
                result = self.call(name, **arguments)
                self.assertTrue(result["isError"])
                self.assertIn(part, result["content"][0]["text"])

    def test_the_prompts_name_tools_that_exist(self) -> None:
        names = {t["name"] for t in mcp.TOOLS}
        for prompt in mcp.PROMPTS:
            text = mcp._get_prompt(prompt["name"], {a["name"]: "X" for a in prompt["arguments"]})["messages"][0]["content"]["text"]
            for word in set(re.findall(r"archivist_[a-z_]+", text)):
                self.assertIn(word, names, prompt["name"])


if __name__ == "__main__":
    unittest.main()
