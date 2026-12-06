#!/usr/bin/env python3
"""Shared atomic file locking, safe JSON I/O, hashing, controlled vocabularies, and trap checks.

Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import socket
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]


def resolve_asset(rel_path: str) -> Path:
    """Resolve bundled config, docs, or prompts across git checkouts and installed wheels."""
    rel = Path(rel_path)
    candidates = (
        REPO_ROOT / rel,
        REPO_ROOT / "archivist_harness" / "_data" / rel,
        Path(__file__).resolve().parent / "_data" / rel,
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return REPO_ROOT / rel


DEFAULT_TRAPS_PATH = resolve_asset("config/archive_traps.json")

CANONICAL_SOURCE_KINDS: tuple[str, ...] = (
    "primary_archival_scan",
    "primary_civil_record",
    "primary_notarial_record",
    "primary_correspondence",
    "primary_print_or_gazetteer",
    "primary_dna_export",
    "primary_web_capture",
    "derived_paleographic_crop",
    "derived_crop_spec",
    "derived_screening_manifest",
    "derived_gedcom_snapshot",
    "raw_gedcom_export",
    "analytical_report",
    "research_findings_dossier",
    "source_transcription",
    "unadjudicated_htr_output",
    "capture_manifest",
    "exhibit_or_submission",
)

_KIND_EXACT_ALIASES: dict[str, str] = {
    "archival_register_scan": "primary_archival_scan",
    "primary_archive_scan": "primary_archival_scan",
    "primary_digital_image": "primary_archival_scan",
    "primary_image": "primary_archival_scan",
    "original_image": "primary_archival_scan",
    "primary_capture": "primary_archival_scan",
    "notarial_register_primary_master": "primary_notarial_record",
    "civil_birth_certificate": "primary_civil_record",
    "civil_marriage_certificate": "primary_civil_record",
    "civil_death_certificate": "primary_civil_record",
    "derived_crop_image": "derived_paleographic_crop",
    "derived_crop": "derived_paleographic_crop",
    "research_report": "analytical_report",
    "findings_dossier": "research_findings_dossier",
}


def extract_vault_arg(argv: list[str] | None, default: str = "vault") -> tuple[str, list[str]]:
    """Allow `--vault PATH` or `--vault=PATH` anywhere before or after subcommands."""
    raw = list(sys.argv[1:] if argv is None else argv)
    vault_val = default
    rest: list[str] = []
    i = 0
    while i < len(raw):
        tok = raw[i]
        if tok == "--vault" and i + 1 < len(raw):
            vault_val = raw[i + 1]
            i += 2
        elif tok.startswith("--vault="):
            vault_val = tok.split("=", 1)[1]
            i += 1
        else:
            rest.append(tok)
            i += 1
    return vault_val, rest


def utc_stamp(dt: datetime | None = None) -> str:
    val = dt or datetime.now(timezone.utc)
    return val.isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json_atomic(path: Path, payload: Any, *, indent: int = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, indent=indent, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def clean_excerpt(value: Any, width: int, fallback: str = "unrecorded") -> str:
    """Truncate cleanly on a word boundary instead of slicing mid-word."""
    if isinstance(value, dict):
        value = json.dumps(value, ensure_ascii=False)
    line = " ".join(str(value or fallback).split())
    if width <= 1 or len(line) <= width:
        return line[:width] if width > 0 else ""
    cut = line[: width - 1]
    if len(line) > width - 1 and not line[width - 1].isspace():
        sp = cut.rfind(" ")
        if sp >= max(8, (width - 1) // 2):
            cut = cut[:sp]
    return cut.rstrip(" ,;:-") + "…"


def normalize_source_kind(kind: str | None) -> str:
    """Map freeform source-kind strings to the canonical 18-kind vocabulary."""
    if not isinstance(kind, str) or not kind.strip():
        return "analytical_report"
    low = re.sub(r"[^a-z0-9]+", "_", kind.strip().lower()).strip("_")
    if low in CANONICAL_SOURCE_KINDS:
        return low
    if low in _KIND_EXACT_ALIASES:
        return _KIND_EXACT_ALIASES[low]
    if "crop_spec" in low:
        return "derived_crop_spec"
    if "crop" in low or "clahe" in low or "3x" in low:
        return "derived_paleographic_crop"
    if "manifest" in low or "inventory" in low:
        return "capture_manifest"
    if "finding" in low or "dossier" in low:
        return "research_findings_dossier"
    if "transcri" in low or "ocr" in low:
        return "source_transcription"
    if "htr" in low:
        return "unadjudicated_htr_output"
    if "gedcom" in low and ("raw" in low or "export" in low):
        return "raw_gedcom_export"
    if "gedcom" in low:
        return "derived_gedcom_snapshot"
    if "dna" in low or "chr" in low or "cluster" in low:
        return "primary_dna_export"
    if "mail" in low or "letter" in low or "correspond" in low or "wechat" in low:
        return "primary_correspondence"
    if "notarial" in low or "deed" in low or "will" in low:
        return "primary_notarial_record"
    if "civil" in low or "certificate" in low or "census" in low:
        return "primary_civil_record"
    if "parish" in low or "archive" in low or "scan" in low or "folio" in low or "primary" in low:
        return "primary_archival_scan"
    return "analytical_report"


def load_archive_traps(traps_path: Path | None = None) -> list[dict[str, str]]:
    path = traps_path or DEFAULT_TRAPS_PATH
    if not path.exists():
        return []
    data = read_json(path, {})
    return list(data.get("traps", []))


def detect_archive_traps(text: str, traps_path: Path | None = None) -> list[dict[str, str]]:
    """Return matching archive-code trap warnings for a query or catalog string."""
    hits: list[dict[str, str]] = []
    if not text:
        return hits
    for trap in load_archive_traps(traps_path):
        pat = trap.get("pattern", "")
        if pat and re.search(pat, text, flags=re.IGNORECASE):
            hits.append(dict(trap))
    return hits


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


@contextmanager
def file_lock(
    target_path: Path,
    *,
    timeout: float = 15.0,
    stale_after_seconds: float = 120.0,
):
    """Advisory POSIX O_EXCL lockfile safe across processes AND sibling threads."""
    lock_path = Path(f"{target_path}.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    host = socket.gethostname()
    pid = os.getpid()
    tid = threading.get_ident()

    if lock_path.exists():
        try:
            info = json.loads(lock_path.read_text(encoding="utf-8"))
            if (
                int(info.get("pid", -1)) == pid
                and int(info.get("tid", -1)) == tid
                and info.get("host") == host
            ):
                yield lock_path
                return
        except Exception:
            pass

    deadline = time.monotonic() + max(0.2, timeout)
    payload = json.dumps({"pid": pid, "tid": tid, "host": host, "acquired_utc": utc_stamp()})

    while True:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            try:
                os.write(fd, payload.encode("utf-8"))
            finally:
                os.close(fd)
            break
        except FileExistsError:
            stale = False
            try:
                raw = lock_path.read_text(encoding="utf-8")
                info = json.loads(raw) if raw.strip() else {}
                owner_pid = int(info.get("pid", -1))
                owner_host = info.get("host")
                age = time.time() - lock_path.stat().st_mtime
                if owner_host == host and owner_pid > 0 and not _pid_alive(owner_pid):
                    stale = True
                elif age > stale_after_seconds:
                    stale = True
            except FileNotFoundError:
                continue
            except Exception:
                try:
                    if time.time() - lock_path.stat().st_mtime > stale_after_seconds:
                        stale = True
                except OSError:
                    pass

            if stale:
                try:
                    lock_path.unlink()
                    continue
                except OSError:
                    pass

            if time.monotonic() >= deadline:
                raise TimeoutError(f"Timed out waiting for file lock: {lock_path}")
            time.sleep(min(0.15, 0.02 + random.uniform(0.0, 0.04)))

    try:
        yield lock_path
    finally:
        try:
            if lock_path.exists():
                info = json.loads(lock_path.read_text(encoding="utf-8"))
                if int(info.get("pid", -1)) == pid and int(info.get("tid", -1)) == tid:
                    lock_path.unlink()
        except Exception:
            try:
                lock_path.unlink()
            except OSError:
                pass
