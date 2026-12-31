#!/usr/bin/env python3
"""Build the release files: source ZIP, desktop bundle (.mcpb) and SHA256SUMS.txt.

Run: python3 packaging/build_release.py --output-dir /tmp/archivist-release

With --stamp it also writes the version, the addresses and the new digests into server.json and the Homebrew formula.
Do that last, when no other file will change, and upload exactly the files that it built. These two manifests are left
out of the source ZIP, because a file cannot hold its own digest. --stamp refuses while a document names another version
or another number of tools.

After the release, try it on clean computers: gh workflow run install.yml. The unit tests don't see a start script that
calls a Python which Homebrew never creates. Up to 0.3.5 ours did, and the installed program could not start.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import tomllib
from typing import Any
import zipfile

PROJECT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path[:0] = [str(folder) for folder in (PROJECT, PROJECT / "tools") if str(folder) not in sys.path]

import harness_io as hio  # noqa: E402
from archivist_harness import mcp_server as mcp  # noqa: E402

RUNTIME_DIRS = ("archivist_harness", "tools", "config", "docs", "prompts")
RUNTIME_FILES = ("START_HERE.md",)
SOURCE_TOP_FILES = (
    *RUNTIME_FILES,
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    "SKILL.md",
    "llms.txt",
    "LICENSE",
    "SECURITY.md",
    "CHANGELOG.md",
    "pyproject.toml",
    "glama.json",
    "Dockerfile",
    "packaging/build_release.py",
)
SOURCE_EXTRA_DIRS = (".cursor", "skills", "tests", "automations")
IF_PRESENT = ("family", "practice")
LEFT_OUT = (".github/", ".gitattributes", ".gitignore", "assets/", "packaging/homebrew/", "server.json")  # on purpose
SERVER_JSON, FORMULA = PROJECT / "server.json", PROJECT / "packaging/homebrew/archivist-harness.rb"
RELEASES = "https://github.com/raydeoliveira/archivist-harness/releases/download"


def _iter_files(rel_dirs: tuple[str, ...]) -> list[str]:
    paths: list[str] = []
    for d in rel_dirs:
        base = PROJECT / d
        if not base.is_dir():
            raise ValueError(f"Missing required directory: {d}")
        for p in sorted(base.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc" and p.name != ".DS_Store":
                paths.append(p.relative_to(PROJECT).as_posix())
    return paths


def source_paths() -> list[str]:
    """Every file of the source ZIP. A new top-level file must be added here by hand, so that no private file slips in."""
    extra = [name for name in IF_PRESENT if (PROJECT / name).is_file()]
    folders = tuple(name for name in IF_PRESENT if (PROJECT / name).is_dir())
    return sorted({*SOURCE_TOP_FILES, *extra, *_iter_files((*RUNTIME_DIRS, *SOURCE_EXTRA_DIRS, *folders))})


def project_version() -> str:
    version = str(tomllib.loads((PROJECT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"])
    if not re.fullmatch(r"\d+\.\d+\.\d+", version, re.ASCII):
        raise ValueError("Expected three-part numeric version in pyproject.toml")
    return version


def manifest(version: str) -> bytes:
    """The manifest of the desktop bundle. Tools and counts come from the server, so they are never out of date."""
    entry = "server/tools/archivist_mcp.py"
    data = {
        "manifest_version": "0.3",
        "name": "archivist-harness",
        "display_name": "Archivist Harness",
        "version": version,
        "description": (
            "Genealogy with AI models, and programs that stop the usual mistakes: a gate before each risky step, a check for probable "
            "errors in family trees, a log for readings of old handwriting, and a local search."
        ),
        "long_description": (
            f"Local MCP server in plain Python 3.11+ without dependencies: {len(mcp.TOOLS)} tools, {len(mcp.PROMPTS)} workflow prompts and "
            f"{len(mcp.RESOURCES)} bundled guides. The server makes no network calls. What it answers is read by the AI model that you use."
        ),
        "author": {"name": "Raymond de Oliveira"},
        "license": "MIT",
        "repository": {"type": "git", "url": "https://github.com/raydeoliveira/archivist-harness"},
        "compatibility": {"runtimes": {"python": ">=3.11"}},
        "server": {
            "type": "python",
            "entry_point": entry,
            "mcp_config": {
                "command": "python3",
                "args": ["-B", "${__dirname}/" + entry],
                "platform_overrides": {"win32": {"command": "python"}},
            },
        },
        "tools": [{"name": tool["name"], "description": tool["description"]} for tool in mcp.TOOLS],
    }
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def outdated_statements(texts: dict[str, str], version: str) -> list[str]:
    """Documents that name another version or another number of tools than the program has."""
    truth = {
        r"\bversion\W{1,4}(\d+\.\d+\.\d+)": version, r"\b(\d+)`?[\s_]+(?:MCP\s+)?tools\b": str(len(mcp.TOOLS)),
        r"\b(\d+)`?\s+(?:MCP\s+|workflow\s+)?prompts\b": str(len(mcp.PROMPTS)), r"\b(\d+)`?\s+(?:MCP\s+)?resources\b": str(len(mcp.RESOURCES)),
    }
    return [
        f"{name}: \"{' '.join(found[0].split())}\", but it is {right}"
        for name, text in texts.items() for pattern, right in truth.items() for found in re.finditer(pattern, text, re.IGNORECASE) if found[1] != right
    ]


def _write_zip(target: Path, entries: dict[str, bytes]) -> None:
    with zipfile.ZipFile(target, "w") as bundle:
        for name, contents in sorted(entries.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, contents, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def build(output: Path) -> dict[str, dict[str, str | int]]:
    output = output.resolve()
    if output.is_relative_to(PROJECT):
        raise ValueError("Select an output directory outside the source checkout.")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("Select a new or empty output directory.")

    version = project_version()
    source_files: dict[str, bytes] = {}
    for rel in source_paths():
        p = PROJECT / rel
        if p.resolve() != p or not p.is_file():
            raise ValueError(f"Missing or symlinked release input: {rel}")
        source_files[rel] = hio.read_verified(p)

    stem = f"archivist-harness-{version}"
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        staged = Path(work) / "artifacts"
        staged.mkdir()

        zip_path = staged / f"{stem}.zip"
        _write_zip(zip_path, {f"{stem}/{rel}": data for rel, data in source_files.items()})

        mcpb_path = staged / f"{stem}.mcpb"
        mcpb_entries = {f"server/{rel}": source_files[rel] for rel in (*RUNTIME_FILES, *_iter_files(RUNTIME_DIRS))}
        mcpb_entries["manifest.json"] = manifest(version)
        mcpb_entries["LICENSE"] = source_files["LICENSE"]
        _write_zip(mcpb_path, mcpb_entries)

        zip_bytes = zip_path.read_bytes()
        mcpb_bytes = mcpb_path.read_bytes()
        zip_sha = hashlib.sha256(zip_bytes).hexdigest()
        mcpb_sha = hashlib.sha256(mcpb_bytes).hexdigest()

        checksums = f"{mcpb_sha}  {mcpb_path.name}\n{zip_sha}  {zip_path.name}\n"
        (staged / "SHA256SUMS.txt").write_bytes(checksums.encode("ascii"))
        staged.replace(output)

    return {
        "mcpb": {"name": f"{stem}.mcpb", "sha256": mcpb_sha, "bytes": len(mcpb_bytes)},
        "zip": {"name": f"{stem}.zip", "sha256": zip_sha, "bytes": len(zip_bytes)},
    }


def stamp(version: str, built: dict[str, dict[str, Any]], server_json: Path = SERVER_JSON, formula: Path = FORMULA) -> None:
    """Write version, address and digest of the new files into both manifests."""
    data = json.loads(server_json.read_text(encoding="utf-8"))
    address = f"{RELEASES}/v{version}/"
    data["version"] = data["packages"][0]["version"] = version
    data["packages"][0] |= {"identifier": address + built["mcpb"]["name"], "fileSha256": built["mcpb"]["sha256"]}
    text = formula.read_text(encoding="utf-8")
    for field, value in (("url", address + built["zip"]["name"]), ("sha256", built["zip"]["sha256"]), ("version", version)):
        text, changed = re.subn(rf'^(  {field}) ".*"$', rf'\1 "{value}"', text, flags=re.MULTILINE)
        if changed != 1:
            raise ValueError(f"The formula must have one line for {field}; it has {changed}.")
    hio.write_json_atomic(server_json, data)
    hio.write_text_atomic(formula, text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build archivist-harness release artifacts and SHA256SUMS.txt.")
    parser.add_argument("--output-dir", required=True, type=Path, help="New or empty directory outside checkout.")
    parser.add_argument("--stamp", action="store_true", help="Also write version, addresses and digests into server.json and the Homebrew formula.")
    args = parser.parse_args(argv)
    try:
        version = project_version()
        outdated = outdated_statements({rel: (PROJECT / rel).read_text(encoding="utf-8") for rel in source_paths() if rel.endswith((".md", ".mdc", ".txt")) and rel != "CHANGELOG.md"}, version)
        if args.stamp and outdated:
            raise ValueError("Correct these documents first:\n  " + "\n  ".join(outdated))
        res = build(args.output_dir)
        if args.stamp:
            stamp(version, res)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"build_release: {exc}\n")
        return 1
    print(json.dumps({"output_dir": str(args.output_dir.resolve()), "artifacts": res, "stamped": args.stamp, "outdated_statements": outdated}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
