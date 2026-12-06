#!/usr/bin/env python3
"""Local SQLite FTS5 weighted archival search index with CJK & GEDCOM CONC support.

Indexes text/markdown/JSON/GEDCOM content and filenames locally, boosts primary
dossiers above operational clutter, rejoins GEDCOM CONC UTF-8 continuations cleanly
in memory without altering source bytes, tokenizes CJK runs, and warns on archive traps.
Pure Python 3 standard library only.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sqlite3
import sys
import unicodedata
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import harness_io as hio  # noqa: E402

TEXT_EXTS = {".md", ".txt", ".json", ".ged", ".csv", ".tsv"}
MAX_TEXT_BYTES = 16 * 1024 * 1024
CJK_RE = re.compile(r"[\u4e00-\u9fff]{2,}")


def fold_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def augment_cjk_tokens(text: str) -> str:
    """Emit overlapping 1..4 char CJK substrings alongside original text for SQLite FTS5."""
    extras: list[str] = []
    for run in CJK_RE.findall(text):
        n = len(run)
        for length in range(1, min(5, n + 1)):
            for i in range(0, n - length + 1):
                extras.append(run[i : i + length])
    if not extras:
        return text
    return text + "\n" + " ".join(extras[:2000])


def split_filename_words(rel_path: str) -> str:
    stem = rel_path.replace("/", " ").replace("_", " ").replace("-", " ")
    stem = re.sub(r"([a-z])([A-Z])", r"\1 \2", stem)
    stem = re.sub(r"([A-Za-z])(\d)", r"\1 \2", stem)
    stem = re.sub(r"(\d)([A-Za-z])", r"\1 \2", stem)
    return fold_accents(stem)


def join_gedcom_conc(raw_bytes: bytes) -> str:
    """Rejoin GEDCOM CONC continuations cleanly BEFORE UTF-8 decoding."""
    lines = raw_bytes.splitlines()
    joined: list[bytes] = []
    for line in lines:
        m = re.match(rb"^\d+\s+CONC\s?(.*)$", line)
        if m and joined:
            joined[-1] = joined[-1] + m.group(1)
        else:
            joined.append(line)
    return b"\n".join(joined).decode("utf-8", errors="replace")


def classify_tier(rel_path: str) -> tuple[str, float]:
    """Return (role, rank_multiplier) keeping primary dossiers above operational clutter."""
    low = rel_path.lower()
    if any(tok in low for tok in ("negative_searches", "claims.json", "dossier", "stage_a", "findings", "primary", ".ged")):
        return "primary_research", 3.0
    if any(tok in low for tok in ("correspondence", "freeze_ledger", "dna")):
        return "operational_registry", 1.8
    if any(tok in low for tok in ("tasks.json", "dream_report", "audit", "readme", "agents.md")):
        return "operational_reference", 0.5
    return "general", 1.0


def db_path_for(vault: Path) -> Path:
    return vault / "research_index.sqlite"


def build_index(vault: Path) -> dict[str, Any]:
    db_file = db_path_for(vault)
    if db_file.exists():
        db_file.unlink()

    conn = sqlite3.connect(str(db_file))
    try:
        conn.execute(
            """
            CREATE VIRTUAL TABLE search USING fts5(
                relpath,
                filename_tokens,
                role,
                body,
                start_line UNINDEXED,
                tier_weight UNINDEXED
            )
            """
        )
        conn.execute(
            "CREATE TABLE meta (relpath TEXT PRIMARY KEY, sha256 TEXT, bytes INTEGER, role TEXT)"
        )

        files_indexed = 0
        chunks_indexed = 0
        for f in sorted(vault.rglob("*")):
            if not f.is_file() or f.name.endswith(".lock") or f.name.startswith("."):
                continue
            if f == db_file or f.name.endswith(".sqlite") or ".git" in f.parts:
                continue
            rel = str(f.relative_to(vault))
            sz = f.stat().st_size
            fhash = hio.sha256_file(f)
            role, weight = classify_tier(rel)
            ftoks = split_filename_words(rel)
            conn.execute("INSERT INTO meta VALUES (?, ?, ?, ?)", (rel, fhash, sz, role))
            files_indexed += 1

            # Always add a filename-intent row (start_line = 0)
            conn.execute(
                "INSERT INTO search VALUES (?, ?, ?, ?, ?, ?)",
                (rel, ftoks, role, ftoks, 0, weight),
            )
            chunks_indexed += 1

            if f.suffix.lower() in TEXT_EXTS and sz <= MAX_TEXT_BYTES and sz > 0:
                if f.suffix.lower() == ".ged":
                    text = join_gedcom_conc(f.read_bytes())
                else:
                    text = f.read_text(encoding="utf-8", errors="replace")
                lines = text.splitlines()
                step = 60
                for start in range(0, len(lines), step):
                    block = "\n".join(lines[start : start + step])
                    searchable = augment_cjk_tokens(fold_accents(block))
                    conn.execute(
                        "INSERT INTO search VALUES (?, ?, ?, ?, ?, ?)",
                        (rel, ftoks, role, searchable, start + 1, weight),
                    )
                    chunks_indexed += 1
        conn.commit()
    finally:
        conn.close()

    return {"vault": str(vault), "db_path": str(db_file), "files_indexed": files_indexed, "chunks_indexed": chunks_indexed}


def _safe_fts_query(raw: str) -> str:
    folded = fold_accents(raw or "").strip()
    tokens = [t for t in re.split(r'[^0-9A-Za-z\u4e00-\u9fff]+', folded) if t]
    if not tokens:
        return '""'
    return " AND ".join(f'"{t}"' for t in tokens)


def search_vault(vault: Path, query: str, *, limit: int = 8) -> dict[str, Any]:
    db_file = db_path_for(vault)
    if not db_file.exists():
        build_index(vault)

    traps = hio.detect_archive_traps(query)
    fts_expr = _safe_fts_query(query)
    conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT relpath, role, start_line, body, tier_weight,
                   bm25(search, 2.0, 5.0, 0.5, 1.0) AS raw_bm25
            FROM search
            WHERE search MATCH ?
            ORDER BY (raw_bm25 / tier_weight) ASC
            LIMIT ?
            """,
            (fts_expr, max(limit * 4, 24)),
        ).fetchall()
    except sqlite3.OperationalError:
        rows = []
    finally:
        conn.close()

    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    for r in rows:
        rel = r["relpath"]
        if rel in seen:
            continue
        seen.add(rel)
        results.append({
            "relpath": rel,
            "role": r["role"],
            "start_line": int(r["start_line"]),
            "excerpt": hio.clean_excerpt(r["body"], 160),
        })
        if len(results) >= limit:
            break

    return {"query": query, "trap_warnings": traps, "count": len(results), "results": results}


def verify_index(vault: Path) -> dict[str, Any]:
    db_file = db_path_for(vault)
    if not db_file.exists():
        return {"ok": False, "reason": "research_index.sqlite not built yet"}
    conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
    stale: list[str] = []
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        rows = conn.execute("SELECT relpath, sha256 FROM meta").fetchall()
        for rel, expected in rows:
            target = vault / rel
            if not target.exists() or hio.sha256_file(target) != expected:
                stale.append(rel)
    finally:
        conn.close()
    return {"ok": integrity == "ok" and not stale, "integrity": integrity, "stale_files": stale}


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Local SQLite FTS5 genealogy vault search")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build")
    b.add_argument("--vault", default="vault")

    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--vault", default="vault")
    s.add_argument("--limit", type=int, default=8)

    v = sub.add_parser("verify")
    v.add_argument("--vault", default="vault")
    return p


def main(argv: list[str] | None = None) -> int:
    vault_raw, clean_argv = hio.extract_vault_arg(argv)
    args = _build_parser().parse_args(clean_argv)
    vault = Path(vault_raw).resolve()
    if args.cmd == "build":
        print(json.dumps(build_index(vault), indent=2))
        return 0
    if args.cmd == "search":
        print(json.dumps(search_vault(vault, args.query, limit=args.limit), indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "verify":
        rep = verify_index(vault)
        print(json.dumps(rep, indent=2))
        return 0 if rep["ok"] else 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
