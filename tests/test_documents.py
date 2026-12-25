"""Every command that a document prints must work, because a weak model copies it letter by letter.

The real parsers read each command. Then all commands without a placeholder run in a small sample vault. There a command
may be refused, for example because a picture is missing, but it must not end with a usage error or a traceback.
"""
from collections.abc import Iterator
from contextlib import chdir, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from archivist_harness import cli  # noqa: E402
import printed_commands as pc  # noqa: E402

FOLDERS = ("docs", "prompts", "skills", "automations", "family", "practice", ".cursor")
HISTORY = {"CHANGELOG.md"}  # names the commands of old versions


def _strings(value) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, dict)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _strings(item)


def _texts() -> Iterator[tuple[str, str]]:
    """(where, text) of every document, and of the commands that the program itself shows."""
    paths = [*ROOT.glob("*.md"), *ROOT.glob("*.txt"), *(p for name in FOLDERS for p in (ROOT / name).rglob("*") if p.is_file())]
    for path in sorted(paths):
        if path.name not in HISTORY and path.suffix in {".md", ".mdc", ".txt", ".json"}:
            text = path.read_text(encoding="utf-8")
            yield path.relative_to(ROOT).as_posix(), "\n".join(_strings(json.loads(text))) if path.suffix == ".json" else text
    for item in json.loads((ROOT / "config" / "lessons.json").read_text(encoding="utf-8"))["lessons"]:
        yield f"rule {item['id']}", f"```\n{item.get('command', '')}\n```"


PRINTED = sorted({(where, command, complete) for where, text in _texts() for command, complete in pc.commands_in(text)})


class DocumentTests(unittest.TestCase):
    def run_in(self, folder: str, command: str) -> tuple[int, str]:
        """Exit code and everything printed. A fault in the program comes out as an exception, and the test fails."""
        main, rest = pc.program(pc.words(command))
        text, no_input = io.StringIO(), mock.Mock(buffer=io.BytesIO())
        with chdir(folder), redirect_stdout(text), redirect_stderr(text), mock.patch.object(sys, "stdin", no_input), mock.patch.dict("os.environ", {"ARCHIVIST_VAULT": ""}):
            try:
                return main(rest), text.getvalue()
            except SystemExit as exc:  # argparse: --help or a missing option
                return int(exc.code or 0), text.getvalue()

    def test_the_commands_are_found(self) -> None:
        text = "Run `archivist lessons` or\n```bash\n$ archivist init --vault a \\\n   --demo && archivist traps X # why\n```\nThe archivist is kind. `python3 tools/steward.py eval`"
        found = list(pc.commands_in(text))
        self.assertEqual([command for command, complete in found if complete], ["archivist init --vault a  --demo", "archivist traps X # why"])
        self.assertEqual([command for command, complete in found if not complete], ["archivist lessons", "python3 tools/steward.py eval"])
        self.assertEqual(pc.words("archivist traps 'a # b' # why"), ["archivist", "traps", "a # b"])
        self.assertGreater(len({where for where, _, _ in PRINTED}), 8)

    def test_a_wrong_command_is_noticed(self) -> None:
        for command in ("archivist tree-chek FILE", "archivist before search --registr X", "python3 tools/no_such_tool.py", "archivist task claim --owner ana", "archivist lessons --step reed"):
            with self.subTest(command=command):
                self.assertTrue(pc.problem_with(command))
        self.assertEqual(pc.problem_with("archivist task claim --owner ana", complete=False), "")

    def test_a_placeholder_may_stand_for_anything(self) -> None:
        for command in ("archivist <command> --help", "archivist paleo <command> --help", "archivist before <step>", "python3 tools/<tool>.py", "archivist lessons --step <STEP> --limit <N>",
                        "archivist paleo settle --span-id X --anchor-class CLASS --reading TEXT --source-ref TEXT", "archivist before search ..."):
            with self.subTest(command=command):
                self.assertEqual(pc.problem_with(command), "")

    def test_the_real_parsers_accept_every_printed_command(self) -> None:
        for where, command, complete in PRINTED:
            with self.subTest(where=where, command=command):
                self.assertEqual(pc.problem_with(command, complete), "", f"{where} prints a command that does not work: {command}")

    def test_the_examples_of_the_help_work_in_the_sample_vault(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "typed_page.txt").write_text("Rosa filha de Tomé Papoila\n", encoding="utf-8")
            for item in cli.CLI_COMMANDS:
                with self.subTest(example=item["example"]):
                    self.assertEqual(pc.problem_with(item["example"]), "")
                    code, text = self.run_in(folder, item["example"])
                    self.assertIn(code, (0, 1), text[-2000:])

    def test_printed_commands_run_or_are_refused_with_a_reason(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            self.run_in(folder, "archivist init --vault vault --demo")
            for command in dict.fromkeys(command for _, command, _ in PRINTED):
                if "<" in command or pc.OMITTED & set(pc.words(command)):
                    continue
                with self.subTest(command=command):
                    code, text = self.run_in(folder, command)
                    self.assertIn(code, (0, 1, 2, 3), text[-2000:])
                    if code == 2:
                        self.assertRegex(text, r"STOP|NOT DONE: |arguments are required")


if __name__ == "__main__":
    unittest.main()
