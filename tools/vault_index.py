#!/usr/bin/env python3
"""Local search in a vault: SQLite FTS5 over notes, tables, GEDCOM files and file names.

- The index follows the files: every search first adds new and changed files and drops deleted ones.
- A search never answers "0 results" when it could not search. A broken index is an error, and files that were left out
  are named in `not_searched`.
- GEDCOM files are indexed record by record, other texts in overlapping blocks of 60 lines. Accents do not matter.
  Chinese text is indexed in pieces of one to four characters.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import unicodedata
from typing import Any, Iterator

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402

TEXT_EXTS = {".md", ".txt", ".json", ".ged", ".gedcom", ".csv", ".tsv"}
MAX_TEXT_BYTES = 64 * 1024 * 1024  # a tree is always indexed, whatever its size
BLOCK_LINES, BLOCK_STEP = 60, 50
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0003ffff]+")
LAYOUT = 2  # raise this number when the tables change; an index with another number is built again
_REBUILD = "Build it again: archivist search QUERY --rebuild"


def fold_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def augment_cjk_tokens(text: str) -> str:
    """Emit overlapping 1..4 char CJK substrings alongside original text for SQLite FTS5."""
    pieces = dict.fromkeys(
        run[i:i + length] for run in CJK_RE.findall(text) for length in range(1, min(4, len(run)) + 1) for i in range(len(run) - length + 1)
    )
    return text + "\n" + " ".join(pieces) if pieces else text


def split_filename_words(rel_path: str) -> str:
    stem = rel_path.replace("/", " ").replace("_", " ").replace("-", " ")
    stem = re.sub(r"([a-z])([A-Z])", r"\1 \2", stem)
    stem = re.sub(r"([A-Za-z])(\d)", r"\1 \2", stem)
    stem = re.sub(r"(\d)([A-Za-z])", r"\1 \2", stem)
    return fold_accents(stem)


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


@dataclass(frozen=True)
class Block:
    """A piece of a file that is found as one: a GEDCOM record or some lines of a note."""

    line: int
    text: str


def _gedcom_blocks(raw: bytes) -> Iterator[Block]:
    """One block for each level-0 record, with CONC lines joined, at its true line number."""
    text, _ = gm.decode_gedcom(raw)
    first, lines = 1, []
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("0 ") and lines:
            yield Block(first, "\n".join(lines))
            first, lines = number, []
        joined = re.match(r"\s*\d+\s+CONC ?(.*)$", line)
        if joined and lines:
            lines[-1] += joined[1]
        else:
            lines.append(line)
    if lines:
        yield Block(first, "\n".join(lines))


def _text_blocks(raw: bytes) -> Iterator[Block]:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    lines = text.splitlines()
    for start in range(0, len(lines), BLOCK_STEP):
        yield Block(start + 1, "\n".join(lines[start:start + BLOCK_LINES]))
        if start + BLOCK_LINES >= len(lines):
            return


def _vault_files(vault: Path) -> dict[str, os.stat_result]:
    found = {}
    for path in sorted(vault.rglob("*")):
        rel = path.relative_to(vault)
        if any(part.startswith(".") for part in rel.parts) or path.name.endswith((".lock", ".sqlite", ".sqlite-journal")) or not path.is_file():
            continue
        found[rel.as_posix()] = path.stat()
    return found


def _connect(db_file: Path, *, read_only: bool = False) -> sqlite3.Connection:
    if read_only:
        return sqlite3.connect(db_file.resolve().as_uri() + "?mode=ro", uri=True)
    return sqlite3.connect(str(db_file))


def _create_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE VIRTUAL TABLE search USING fts5(relpath, filename_tokens, role, body, start_line UNINDEXED, tier_weight UNINDEXED, original UNINDEXED)"
    )
    conn.execute(f"PRAGMA user_version = {LAYOUT}")
    # first_row and last_row are the rows of this file in `search`. A file without a hash was not read; `problem` says why.
    conn.execute(
        "CREATE TABLE meta (relpath TEXT PRIMARY KEY, bytes INTEGER, mtime_ns INTEGER, sha256 TEXT, problem TEXT, first_row INTEGER, last_row INTEGER)"
    )


def _add_file(conn: sqlite3.Connection, vault: Path, rel: str, stat: os.stat_result) -> None:
    path, suffix = vault / rel, Path(rel).suffix.lower()
    role, weight = classify_tier(rel)
    names = split_filename_words(rel)
    blocks, sha, problem = [Block(0, names)], "", ""
    if suffix in TEXT_EXTS:
        is_tree = suffix in {".ged", ".gedcom"}
        if stat.st_size > MAX_TEXT_BYTES and not is_tree:
            problem = f"larger than {MAX_TEXT_BYTES // 1024 ** 2} MiB"
        else:
            try:
                raw = hio.read_verified(path)
            except OSError as exc:
                problem = f"could not be read: {exc}"
            else:
                sha = hio.sha256_bytes(raw)
                blocks += _gedcom_blocks(raw) if is_tree else _text_blocks(raw)
    first = conn.execute("SELECT COALESCE(MAX(rowid), 0) + 1 FROM search").fetchone()[0]
    conn.executemany(
        "INSERT INTO search VALUES (?, ?, ?, ?, ?, ?, ?)",
        ((rel, names, role, augment_cjk_tokens(fold_accents(b.text)), b.line, weight, b.text) for b in blocks),
    )
    conn.execute(
        "INSERT INTO meta VALUES (?, ?, ?, ?, ?, ?, ?)",
        (rel, stat.st_size, stat.st_mtime_ns, sha, problem, first, first + len(blocks) - 1),
    )


def _delete_unfinished(db_file: Path) -> None:
    """A program that was killed, for example by a time limit, leaves its unfinished index. It is as large as the index."""
    for left in db_file.parent.glob(f".{db_file.name}.*.tmp*"):
        pid = left.name.removeprefix(f".{db_file.name}.").partition(".")[0]
        if pid.isdigit() and hio._pid_alive(int(pid)) is False:
            left.unlink(missing_ok=True)


def build_index(vault: Path) -> dict[str, Any]:
    """Build the index beside the old one and replace it in one step."""
    db_file, files = db_path_for(hio.require_vault(vault)), _vault_files(vault)
    fresh = db_file.with_name(f".{db_file.name}.{os.getpid()}.tmp")
    _delete_unfinished(db_file)
    fresh.unlink(missing_ok=True)
    try:
        conn = _connect(fresh)
        try:
            _create_tables(conn)
            for rel, stat in files.items():
                _add_file(conn, vault, rel, stat)
            conn.commit()
            chunks = conn.execute("SELECT COUNT(*) FROM search").fetchone()[0]
            left_out = _not_searched(conn)
        finally:
            conn.close()
        os.replace(fresh, db_file)
    except sqlite3.Error as exc:
        raise OSError(f"The search index could not be written into {db_file.parent} ({exc}). Is the disk full, or the folder read-only?") from exc
    finally:
        fresh.unlink(missing_ok=True)
        fresh.with_name(f"{fresh.name}-journal").unlink(missing_ok=True)
    return {"vault": str(vault), "db_path": str(db_file), "files_indexed": len(files), "chunks_indexed": chunks, "not_searched": left_out}


def _layout(db_file: Path) -> int:
    conn = _connect(db_file)
    try:
        return conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()


def _refresh(vault: Path) -> None:
    """Add new and changed files and drop deleted ones."""
    db_file = db_path_for(vault)
    with hio.file_lock(db_file):
        _delete_unfinished(db_file)
        if not db_file.exists() or _layout(db_file) != LAYOUT:
            build_index(vault)
            return
        conn = _connect(db_file)
        try:
            known = {row[0]: row[1:] for row in conn.execute("SELECT relpath, bytes, mtime_ns, problem, first_row, last_row FROM meta")}
            files = _vault_files(vault)
            for rel, (size, mtime, problem, first, last) in known.items():
                now = files.get(rel)
                if now and (now.st_size, now.st_mtime_ns) == (size, mtime) and not problem.startswith("could not"):
                    del files[rel]
                    continue
                conn.execute("DELETE FROM search WHERE rowid BETWEEN ? AND ?", (first, last))
                conn.execute("DELETE FROM meta WHERE relpath = ?", (rel,))
            for rel, stat in files.items():
                _add_file(conn, vault, rel, stat)
            conn.commit()
        finally:
            conn.close()


def _not_searched(conn: sqlite3.Connection) -> list[str]:
    return [f"{rel}: {problem}" for rel, problem in conn.execute("SELECT relpath, problem FROM meta WHERE problem <> '' ORDER BY relpath")]


def _query_words(raw: str) -> list[str]:
    """The words of a query in the pieces under which they are indexed. Works for every script."""
    words = []
    for word in re.findall(r"[^\W_]+", fold_accents(raw or "")):
        for part in re.split(f"({CJK_RE.pattern})", word):
            if CJK_RE.fullmatch(part) and len(part) > 4:
                words += [part[i:i + 4] for i in range(len(part) - 3)]
            elif part:
                words.append(part)
    return words


def _best_rows(conn: sqlite3.Connection, words: list[str], joiner: str) -> dict[str, list[tuple[float, int]]]:
    """relpath -> (score, row), best first. bm25 is negative, and lower is better, so a weight above 1 lifts a file."""
    found: dict[str, list[tuple[float, int]]] = {}
    rows = conn.execute(
        "SELECT relpath, bm25(search, 2.0, 5.0, 0.5, 1.0) * tier_weight, rowid FROM search WHERE search MATCH ?",
        (joiner.join(f'"{word}"' for word in words),),
    )
    for rel, score, row in rows:
        found.setdefault(rel, []).append((score, row))
    for places in found.values():
        places.sort()
    return found


def _show(block: str, words: list[str], is_tree: bool) -> tuple[int, str]:
    """(offset of the line that fits best, excerpt)."""
    lines = block.splitlines() or [""]
    folded = [fold_accents(line).lower() for line in lines]
    best = max(range(len(lines)), key=lambda i: (sum(w.lower() in folded[i] for w in words), -i))
    head = " | ".join(lines[:2]) + " ... " if is_tree and best > 1 else ""
    return best, hio.clean_excerpt(head + " | ".join(line.strip() for line in lines[best:best + 4] if line.strip()), 240, fallback="")


def search_vault(vault: Path, query: str, *, limit: int = 8) -> dict[str, Any]:
    words = _query_words(query)
    if not words:
        raise ValueError("The query holds no word to search for.")
    if limit < 1:
        raise ValueError("limit must be at least 1.")
    hio.require_vault(vault)
    traps = hio.detect_archive_traps(query)
    try:
        _refresh(vault)
        conn = _connect(db_path_for(vault), read_only=True)
        try:
            all_words = True
            found = _best_rows(conn, words, " AND ")
            if not found and len(words) > 1:
                all_words, found = False, _best_rows(conn, words, " OR ")
            results = []
            for rel, places in sorted(found.items(), key=lambda item: item[1][0])[:limit]:
                role, start, original = conn.execute("SELECT role, start_line, original FROM search WHERE rowid = ?", (places[0][1],)).fetchone()
                offset, excerpt = _show(original, words, rel.lower().endswith((".ged", ".gedcom")))
                results.append({"relpath": rel, "role": role, "start_line": int(start), "line": int(start) + offset if start else 0, "excerpt": excerpt})
                if len(places) > 1:
                    lines = [conn.execute("SELECT start_line FROM search WHERE rowid = ?", (row,)).fetchone()[0] for _, row in places[1:11]]
                    results[-1] |= {"places_in_file": len(places), "other_lines": sorted(lines)}
            left_out = _not_searched(conn)
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"The search index is broken ({exc}). Nothing was searched. {_REBUILD}") from exc
    answer: dict[str, Any] = {"query": query, "trap_warnings": traps, "count": len(results), "files_found": len(found), "results": results}
    if left_out:
        answer["not_searched"] = left_out
    if not all_words and results:
        answer["note"] = "No entry holds all the words. These hold some of them."
    if not results:
        answer["note"] = "Nothing found. Test the search with a name that you know is in the vault. An empty answer is not proof."
    return answer


def verify_index(vault: Path) -> dict[str, Any]:
    """Compare the index with the files: changed, missing and new files."""
    db_file = db_path_for(hio.require_vault(vault))
    if not db_file.exists():
        return {"ok": False, "reason": "research_index.sqlite not built yet"}
    try:
        conn = _connect(db_file, read_only=True)
        try:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
            rows = conn.execute("SELECT relpath, bytes, mtime_ns, sha256 FROM meta").fetchall()
            left_out = _not_searched(conn)
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        return {"ok": False, "reason": f"The index is broken ({exc}). {_REBUILD}"}
    files = _vault_files(vault)
    stale = [
        rel for rel, size, mtime, sha in rows
        if rel not in files or files[rel].st_size != size or files[rel].st_mtime_ns != mtime and (not sha or hio.sha256_file(vault / rel) != sha)
    ]
    new = sorted(set(files) - {row[0] for row in rows})
    return {"ok": integrity == "ok" and not stale and not new, "integrity": integrity, "stale_files": stale, "new_files": new, "not_searched": left_out}


def _build_parser() -> argparse.ArgumentParser:
    p = hio.Parser(description="Local SQLite FTS5 genealogy vault search (--vault PATH accepted anywhere)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("build")

    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=8)

    sub.add_parser("verify")
    return p


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    vault_raw, clean_argv = hio.extract_vault_arg(argv)
    args = _build_parser().parse_args(clean_argv)
    vault = Path(vault_raw).resolve()
    code = 0
    if args.cmd == "build":
        result = build_index(vault)
    elif args.cmd == "search":
        result = search_vault(vault, args.query, limit=args.limit)
    else:
        result = verify_index(vault)
        code = 0 if result["ok"] else 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
