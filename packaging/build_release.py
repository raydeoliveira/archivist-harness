#!/usr/bin/env python3
"""Build Archivist Harness's deterministic source ZIP, desktop .mcpb bundle, and SHA256SUMS.txt.

Run: python3 packaging/build_release.py --output-dir /tmp/archivist-release-0.1.0
Note: Intentionally excludes server.json and packaging/homebrew/ from the source archive
to prevent circular SHA-256 hashes when writing release digests into those manifests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import tomllib
import zipfile

PROJECT = Path(__file__).resolve().parents[1]

RUNTIME_DIRS = ("archivist_harness", "tools", "config", "docs", "prompts")
SOURCE_TOP_FILES = (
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


def manifest(version: str) -> bytes:
    entry = "server/tools/archivist_mcp.py"
    description = (
        "Evidence-first AI genealogy harness with 3x paleographic Two-Frontier Freeze gating, "
        "Stage B GEDCOM safety firewalls, CJK/Latin FTS5 indexing, and archive-trap checks."
    )
    data = {
        "manifest_version": "0.3",
        "name": "archivist-harness",
        "display_name": "Archivist Harness",
        "version": version,
        "description": description,
        "long_description": (
            "Zero-dependency Python 3.11+ local MCP server exposing 12 genealogy governance tools, "
            "4 workflow prompts, and 4 bundled archival/protocol playbooks. Runs 100% locally with "
            "zero outbound network calls so living family records never leave your machine."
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
        "tools": [
            {"name": "archivist_check_archive_traps", "description": "Detect known archival catalog indexing traps."},
            {"name": "archivist_classify_paleo_model", "description": "Classify AI models into Tier-1 vs. sub-frontier paleography tiers."},
            {"name": "archivist_audit_gedcom_text", "description": "Byte-level Stage B GEDCOM pointer, cycle, CONC UTF-8, and Living Shield audit."},
            {"name": "archivist_get_playbook", "description": "Read bundled evidence, paleography, routing, and regional archive playbooks."},
            {"name": "archivist_init_vault", "description": "Initialize a local genealogy vault non-destructively."},
            {"name": "archivist_vault_search", "description": "SQLite FTS5 Latin + CJK search with archive-trap warnings."},
            {"name": "archivist_paleo_preflight", "description": "Enforce Two-Frontier Freeze eligibility before vision rereads."},
            {"name": "archivist_paleo_record_attempt", "description": "Log cropped 3x paleographic readings and auto-freeze disagreements."},
            {"name": "archivist_paleo_blind_packet", "description": "Generate zero-leak blind second-opinion paleography packets."},
            {"name": "archivist_paleo_settle_or_unfreeze", "description": "Settle spans by catching anchor or unfreeze via 3 legal gates."},
            {"name": "archivist_task_lease", "description": "Manage O_EXCL resource-locked agent task leases."},
            {"name": "archivist_steward_audit", "description": "Run vault audits, dream reports, or retrieval benchmark evals."},
        ],
    }
    return (json.dumps(data, indent=2) + "\n").encode("utf-8")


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

    pyproject = tomllib.loads((PROJECT / "pyproject.toml").read_text(encoding="utf-8"))
    version = str(pyproject["project"]["version"])
    if not all(part.isascii() and part.isdigit() for part in version.split(".")) or len(version.split(".")) != 3:
        raise ValueError("Expected three-part numeric version in pyproject.toml")

    runtime_paths = _iter_files(RUNTIME_DIRS)
    source_paths = sorted(set([*SOURCE_TOP_FILES, *runtime_paths, *_iter_files(SOURCE_EXTRA_DIRS)]))

    source_files: dict[str, bytes] = {}
    for rel in source_paths:
        p = PROJECT / rel
        if p.resolve() != p or not p.is_file():
            raise ValueError(f"Missing or symlinked release input: {rel}")
        source_files[rel] = p.read_bytes()

    stem = f"archivist-harness-{version}"
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        staged = Path(work) / "artifacts"
        staged.mkdir()

        zip_path = staged / f"{stem}.zip"
        _write_zip(zip_path, {f"{stem}/{rel}": data for rel, data in source_files.items()})

        mcpb_path = staged / f"{stem}.mcpb"
        mcpb_entries = {f"server/{rel}": source_files[rel] for rel in runtime_paths}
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Build archivist-harness release artifacts and SHA256SUMS.txt.")
    parser.add_argument("--output-dir", required=True, type=Path, help="New or empty directory outside checkout.")
    args = parser.parse_args()
    try:
        res = build(args.output_dir)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"build_release: {exc}\n")
        return 1
    print(json.dumps({"output_dir": str(args.output_dir.resolve()), "artifacts": res}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
