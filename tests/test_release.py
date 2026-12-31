"""Tests for the release files: one version everywhere, nothing forgotten, and a bundle that answers."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "packaging")]

import build_release as br  # noqa: E402
from archivist_harness import __version__  # noqa: E402
from archivist_harness import mcp_server as mcp  # noqa: E402

HAS_MANIFESTS = br.SERVER_JSON.exists() and br.FORMULA.exists()  # they are not in the source ZIP


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.folder = Path(cls._tmp.name).resolve() / "um lançamento"
        cls.built = br.build(cls.folder / "files")

    def run_python(self, *args: str, given: str = "") -> str:
        done = subprocess.run([sys.executable, "-B", *args], cwd=self.folder, input=given, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def unpack(self, kind: str) -> Path:
        target = self.folder / f"unpacked {kind}"
        with zipfile.ZipFile(self.folder / "files" / self.built[kind]["name"]) as bundle:
            bundle.extractall(target)
        return target

    def test_one_version_everywhere(self) -> None:
        self.assertEqual(br.project_version(), __version__)
        if HAS_MANIFESTS:
            data = json.loads(br.SERVER_JSON.read_text(encoding="utf-8"))
            self.assertEqual({data["version"], data["packages"][0]["version"]}, {__version__})
            self.assertEqual(data["packages"][0]["identifier"], f"{br.RELEASES}/v{__version__}/archivist-harness-{__version__}.mcpb")
            self.assertLessEqual(len(data["description"]), 100)  # limit of the MCP registry
            named = set(re.findall(r"\d+\.\d+\.\d+", br.FORMULA.read_text(encoding="utf-8")))
            self.assertEqual(named, {__version__})

    def test_the_zip_holds_only_files_that_git_knows(self) -> None:
        """What .gitignore keeps out of the repository, such as a private vault, must not reach a release either."""
        if not (ROOT / ".git").exists() or not shutil.which("git"):
            self.skipTest("not a git checkout")
        known = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
        self.assertEqual(set(br.source_paths()) - set(known), set())

    def test_homebrew_installs_everything_that_the_programs_read(self) -> None:
        if not HAS_MANIFESTS:
            self.skipTest("the source ZIP has no recipe")
        line = next(line for line in br.FORMULA.read_text(encoding="utf-8").splitlines() if "libexec.install" in line)
        self.assertEqual(set(re.findall(r'"([^"]+)"', line)), {*br.RUNTIME_DIRS, *br.RUNTIME_FILES})

    def test_homebrew_calls_a_python_that_homebrew_creates(self) -> None:
        """In the folder of python@3.12, Homebrew creates only python3.12. Up to 0.3.5 the start scripts called python3 there and failed."""
        if not HAS_MANIFESTS:
            self.skipTest("the source ZIP has no recipe")
        text = br.FORMULA.read_text(encoding="utf-8")
        needed = re.findall(r'depends_on "python@(3\.\d+)"', text)
        self.assertEqual(len(needed), 1)
        called = re.findall(r'Formula\["python@(3\.\d+)"\]\.opt_bin\}/(python[\d.]*)"', text)
        self.assertEqual(called, [(needed[0], f"python{needed[0]}")] * 2)

    def test_docker_copies_everything_that_the_programs_read(self) -> None:
        copied = {line.split()[1] for line in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines() if line.startswith("COPY ")}
        self.assertEqual({*br.RUNTIME_DIRS, *br.RUNTIME_FILES} - copied, set())

    def test_the_bundle_answers_and_its_manifest_names_the_same_tools(self) -> None:
        bundle = self.unpack("mcpb")
        manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
        asked = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "clientInfo": {}, "capabilities": {}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "archivist_lessons", "arguments": {"step": "read"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": "archivist://docs/evidence-protocol"}},
            *({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "archivist_get_playbook", "arguments": {"topic": topic}}} for topic in mcp.PLAYBOOK_TOPICS),
        ]
        text = self.run_python(str(bundle / manifest["server"]["entry_point"]), given="".join(json.dumps(a) + "\n" for a in asked))
        hello, tools, rules, guide, *playbooks = (json.loads(line)["result"] for line in text.splitlines())
        self.assertEqual(hello["serverInfo"]["version"], manifest["version"])
        self.assertEqual([t["name"] for t in tools["tools"]], [t["name"] for t in manifest["tools"]])
        self.assertIn(f"{len(tools['tools'])} tools", manifest["long_description"])
        self.assertFalse(rules["isError"])
        self.assertTrue(guide["contents"][0]["text"])
        self.assertEqual([p["isError"] for p in playbooks], [False] * len(mcp.PLAYBOOK_TOPICS))

    def test_the_source_zip_runs(self) -> None:
        program = self.unpack("zip") / f"archivist-harness-{__version__}" / "archivist_harness" / "cli.py"
        self.assertEqual(self.run_python(str(program), "--version").strip(), __version__)
        self.assertIn("rules, no problems", self.run_python(str(program), "lessons", "--check"))

    def test_the_installed_layout_finds_its_files(self) -> None:
        site = self.folder / "site-packages"
        for name in ("archivist_harness", "tools"):
            shutil.copytree(ROOT / name, site / name, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("config", "docs", "prompts"):  # as in [tool.hatch.build.targets.wheel.force-include]
            shutil.copytree(ROOT / name, site / "archivist_harness" / "_data" / name)
        shutil.copy(ROOT / "START_HERE.md", site / "archivist_harness" / "_data")
        start = f"import sys; sys.path.insert(0, {str(site)!r}); from archivist_harness.cli import main; raise SystemExit(main())"
        self.assertIn("MMV05", self.run_python("-c", start, "traps", "Liceia MMV07"))
        self.assertIn("Why:", self.run_python("-c", start, "lessons", "--step", "link", "--full"))
        for topic in mcp.PLAYBOOK_TOPICS:
            self.assertTrue(self.run_python("-c", start, "playbook", topic).startswith("# "), topic)
        self.assertEqual(json.loads(self.run_python("-c", start, "--describe"))["version"], __version__)

    def test_every_file_is_released_or_left_out_on_purpose(self) -> None:
        if not (ROOT / ".git").exists() or not shutil.which("git"):
            self.skipTest("not a git checkout")
        tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, text=True, encoding="utf-8", check=True).stdout.split("\0")
        forgotten = [f for f in tracked if f and (ROOT / f).exists() and f not in br.source_paths() and not f.startswith(br.LEFT_OUT)]
        self.assertEqual(forgotten, [], "Add these files to SOURCE_TOP_FILES or to LEFT_OUT in packaging/build_release.py")

    def test_the_stamp_writes_version_address_and_digest(self) -> None:
        if not HAS_MANIFESTS:
            self.skipTest("the manifests are not in the source ZIP")
        copies = [Path(shutil.copy(path, self.folder)) for path in (br.SERVER_JSON, br.FORMULA)]
        br.stamp("9.8.7", self.built, *copies)
        server, formula = json.loads(copies[0].read_text(encoding="utf-8")), copies[1].read_text(encoding="utf-8")
        self.assertEqual((server["version"], server["packages"][0]["fileSha256"]), ("9.8.7", self.built["mcpb"]["sha256"]))
        self.assertIn("/v9.8.7/", server["packages"][0]["identifier"])
        self.assertIn(f'  sha256 "{self.built["zip"]["sha256"]}"\n  version "9.8.7"\n', formula)

    def test_outdated_statements_are_found(self) -> None:
        right = f"Version `{__version__}`. MCP Surface ({len(mcp.TOOLS)} Tools, {len(mcp.PROMPTS)} Prompts, {len(mcp.RESOURCES)} Resources)"
        self.assertEqual(br.outdated_statements({"a.md": right}, __version__), [])
        for text in ("(`3` tools, `4` prompts)", "badge/MCP-3_tools-8B372C.svg"):  # both once kept an old number
            self.assertEqual(len(br.outdated_statements({"a.md": text}, __version__)), 1, text)
        for mark in ("", "`"):
            wrong = br.outdated_statements({"a.md": f"Version `0.0.9` with {mark}3{mark} MCP tools and {mark}2{mark} workflow prompts"}, __version__)
            self.assertEqual(len(wrong), 3)
        self.assertIn(f"a.md: \"Version `0.0.9\", but it is {__version__}", wrong)

    def test_the_output_never_lands_in_the_checkout(self) -> None:
        for folder in (ROOT / "dist", self.folder / "files"):
            with self.assertRaises(ValueError):
                br.build(folder)


if __name__ == "__main__":
    unittest.main()
