#!/usr/bin/env python3
"""Shared verified reads, atomic writes, file locking, hashing, controlled vocabularies, and trap checks.

Two rules hold for every file the tools touch:
- A read that returns fewer bytes than the file system reports is a failed read, never an empty file.
  Cloud folders (Google Drive, iCloud, OneDrive, Dropbox) do this without any error.
- An empty or much smaller version never replaces a file with content, unless the caller says so.

Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import socket
import sys
import tempfile
import threading
import time
import unicodedata
from contextlib import contextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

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


def default_vault() -> str:
    """The vault folder when none is named: `ARCHIVIST_VAULT`, else `vault`. Same rule as the MCP server."""
    return from_home(os.environ.get("ARCHIVIST_VAULT") or "vault")


def from_home(path: str) -> str:
    """Read `~` as the home folder. No shell does it between quotation marks, after `=` or in a JSON file.

    Version 0.2.0 made a folder named `~` in such a case. A vault that lies there is still found.
    """
    return path if os.path.isdir(path) else os.path.expanduser(path)


def require_vault(vault: Path) -> Path:
    """The vault folder, or an error. A mistyped path must never answer "nothing found" or "you may go on"."""
    if not Path(vault).is_dir():
        raise FileNotFoundError(f"There is no vault folder at {vault}. Name it with --vault, or make one with: archivist init")
    return Path(vault)


class Parser(argparse.ArgumentParser):
    """When somebody guesses an option, show the options of that very command. argparse shows only those of the outer one."""

    def parse_known_args(self, args: Any = None, namespace: Any = None) -> tuple[Any, list[str]]:
        given, unknown = super().parse_known_args(args, namespace)
        if unknown:
            self.error(f"this command does not know {' '.join(unknown)}. Its options stand above, and --help explains them.")
        return given, unknown


def refusals_as_text(main: Callable[..., int]) -> Callable[..., int]:
    """A refusal is a normal answer of a tool: one sentence and exit code 2, not a Python traceback."""

    @functools.wraps(main)
    def wrapped(argv: list[str] | None = None) -> int:
        use_utf8_output()
        try:
            return main(argv)
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            reason = reason_of(exc)
            print(f"NOT DONE: {reason}", file=sys.stderr)
            if "\n  archivist " in reason and (hint := how_to_call()):
                print(hint, file=sys.stderr)
            return 2

    return wrapped


def use_utf8_output() -> None:
    """A Windows console can refuse a letter like "ã" or "陳" after the work is done, and then the answer is lost."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def quoted(text: str) -> str:
    """The text as one word of a printed command. Single quotes mean nothing on the command line of Windows."""
    if os.name != "nt" or re.fullmatch(r"[\w@%+=:,./-]+", text, re.ASCII):
        return shlex.quote(text)
    return '"' + re.sub(r'(\\*)("|\Z)', lambda found: found[1] * 2 + ('\\"' if found[2] else ""), text) + '"'


def how_to_call() -> str:
    """All printed commands begin with `archivist`. Say how to run them where that command does not exist: in a checkout,
    and after `uvx`, which keeps the program in its cache and puts it on the PATH only while it runs."""
    if any(re.fullmatch(r"(archive|environments)-v\d+", folder) for folder in Path(sys.prefix).parts):
        call = "uvx --from git+https://github.com/raydeoliveira/archivist-harness archivist"
    elif shutil.which("archivist"):
        return ""
    else:
        python = "python" if os.name == "nt" else "python3"  # Windows has no python3
        call = f"{python} {quoted(str(REPO_ROOT / 'archivist_harness' / 'cli.py'))}"
    return f"The command archivist is not installed here. Write instead: {call}"


def count(number: int, one: str, many: str = "") -> str:
    """"1 person", "2 people": the number with the right word."""
    return f"{number:,} {one if number == 1 else many or one + 's'}"


def reason_of(exc: BaseException) -> str:
    """The message of an exception in plain words."""
    if isinstance(exc, FileNotFoundError) and exc.filename:
        return f"{exc.filename} was not found. Check the path. In a cloud folder, wait and look again."
    return str(exc.args[0]) if isinstance(exc, KeyError) and exc.args else str(exc) or type(exc).__name__


def extract_vault_arg(argv: list[str] | None, default: str | None = None) -> tuple[str, list[str]]:
    """Allow `--vault PATH` or `--vault=PATH` anywhere before or after subcommands."""
    raw = list(sys.argv[1:] if argv is None else argv)
    vault_val = default or default_vault()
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
    return from_home(vault_val), rest


def utc_stamp(dt: datetime | None = None) -> str:
    val = dt or datetime.now(timezone.utc)
    return val.isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ShortReadError(OSError):
    """Fewer bytes were read than the file system reports, or the file kept changing."""


class UnsafeWriteError(ValueError):
    """A write that would lose content or overwrite somebody else's change."""


READ_ATTEMPTS = 5
READ_WAIT_SECONDS = 0.4
SMALL_FILE_BYTES = 256
_BLANK_PAYLOADS = (b"", b"{}", b"[]", b"null", b'""')


def _read_once(path: Path) -> bytes:
    with path.open("rb") as fh:
        return fh.read()


def _hash_once(path: Path) -> tuple[str, int]:
    h, count = hashlib.sha256(), 0
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
            count += len(chunk)
    return h.hexdigest(), count


def _until_complete(path: Path, read: Callable[[Path], tuple[Any, int]], attempts: int, wait: float) -> Any:
    """Repeat `read` until it saw exactly as many bytes as the file system reports."""
    count = size = 0
    for attempt in range(max(1, attempts)):
        if attempt:
            time.sleep(wait * 2 ** (attempt - 1))
        before = path.stat()
        result, count = read(path)
        after = path.stat()
        size = after.st_size
        if count == size and (before.st_size, before.st_mtime_ns) == (size, after.st_mtime_ns):
            return result
    if count == size:
        raise ShortReadError(f"{path} kept changing during {attempts} reads. Somebody is writing it. Wait, then try again.")
    raise ShortReadError(
        f"Read only {count:,} of {size:,} bytes of {path} in {attempts} tries. The file is NOT empty or damaged: "
        "the cloud folder has not delivered it. Wait or make it available offline, then try again. "
        "Do not write this file back and do not report it as empty."
    )


def read_verified(path: Path, *, attempts: int = READ_ATTEMPTS, wait: float = READ_WAIT_SECONDS) -> bytes:
    """Read a whole file or raise `ShortReadError`. Never returns a short read."""

    def read(target: Path) -> tuple[bytes, int]:
        data = _read_once(target)
        return data, len(data)

    return _until_complete(Path(path), read, attempts, wait)


class NotUtf8Error(UnicodeDecodeError):
    """A text file in another encoding. The message names the file and the line, so that somebody can save it again."""

    def __init__(self, path: Path, error: UnicodeDecodeError) -> None:
        super().__init__(*error.args)
        self.path = path

    def __str__(self) -> str:
        line = bytes(self.object[:self.start]).count(b"\n") + 1
        return f"Line {line} of {self.path} holds letters that are not UTF-8, so the file cannot be read. Open it in an editor, save it as UTF-8, and try again."


def read_text_verified(path: Path, **options: Any) -> str:
    data = read_verified(path, **options)
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise NotUtf8Error(path, exc) from exc


def sha256_file(path: Path) -> str:
    """SHA-256 of a whole file. Raises `ShortReadError` rather than hash a part of it."""
    return _until_complete(Path(path), _hash_once, READ_ATTEMPTS, READ_WAIT_SECONDS)


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    text = read_text_verified(path)
    if not text.strip():
        raise ValueError(f"{path} exists but holds no data. Restore it from a backup before you go on; do not start a new one.")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON ({exc}). Repair or restore it before you go on.") from exc


def read_records(path: Path, key: str, name: str) -> dict[str, Any] | None:
    """A JSON file with a list of records under `key`, each with a `name`. None when there is no file; a damaged list is refused."""
    data = read_json(path)
    if data is None and not path.exists():
        return None
    records = data.get(key) if isinstance(data, dict) else None
    if not isinstance(records, list):
        raise ValueError(f"{path} holds no list of {key}. Repair or restore it before you go on.")
    for number, record in enumerate(records, 1):
        if not (isinstance(record, dict) and isinstance(record.get(name), str) and record[name].strip()):
            raise ValueError(f"Entry {number} in {path} has no {name}. Repair or restore the file before you go on.")
    return data


def _refuse_loss(path: Path, payload: bytes) -> None:
    old_size = path.stat().st_size if path.exists() else 0
    blank = payload.strip() in _BLANK_PAYLOADS
    much_smaller = old_size >= SMALL_FILE_BYTES and len(payload) * 2 < old_size
    if (blank and old_size > 8) or much_smaller:
        raise UnsafeWriteError(
            f"Refused to replace {old_size:,} bytes of {path} with {len(payload):,} bytes. A much smaller version "
            "usually comes from a failed read. Read the file again and compare; allow the loss only if you intend it."
        )


def _refuse_stale(path: Path, expected_sha256: str) -> None:
    current = sha256_file(path) if path.exists() else "(no file)"
    if current != expected_sha256.strip().lower():
        raise UnsafeWriteError(
            f"{path} changed since you read it (expected {expected_sha256[:12]}, found {current[:12]}). "
            "Read it again and redo your change on the new version."
        )


def write_bytes_atomic(
    path: Path, payload: bytes, *, expected_sha256: str | None = None, allow_shrink: bool = False
) -> None:
    """Replace a file in one step, so that a reader never sees half of it.

    Refuses to replace content with nothing or with less than half of it, unless `allow_shrink` is set.
    With `expected_sha256`, also refuses when the file is no longer the version the caller read.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not allow_shrink:
        _refuse_loss(path, payload)
    if expected_sha256 is not None:
        _refuse_stale(path, expected_sha256)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)


def write_text_atomic(path: Path, text: str, **options: Any) -> None:
    write_bytes_atomic(path, text.encode("utf-8"), **options)


def write_json_atomic(path: Path, payload: Any, *, indent: int = 2, **options: Any) -> None:
    write_text_atomic(path, json.dumps(payload, indent=indent, ensure_ascii=False) + "\n", **options)


_HIDDEN_PART = re.compile(r"<!--|<(script|style)\b", re.IGNORECASE)


def without_hidden_parts(page: str, put: Callable[[str], str], *, scripts: bool = True) -> str:
    """A web page or a text without its comments, and without scripts and styles. `put` says what stands there instead, such as the line ends.

    A part that is never closed stays: readers may see what follows it. Each end is looked for once, so many unclosed ones cost no time.
    """
    out, at, endless = [], 0, set()
    for begin in _HIDDEN_PART.finditer(page):
        kind = (begin[1] or "").lower()
        if begin.start() < at or kind in endless or kind and not scripts:
            continue
        end = re.compile(rf"</{kind}\s*>" if kind else "-->", re.IGNORECASE).search(page, begin.end())
        if end is None:
            endless.add(kind)
            continue
        out += [page[at:begin.start()], put(page[begin.start():end.end()])]
        at = end.end()
    return "".join(out) + page[at:]


class Excerpt(str):
    """A piece of a text for an answer. `whole` is the text around it: a name that the cut goes through is only found there."""

    whole: str

    def __new__(cls, shown: str, whole: str) -> Excerpt:
        piece = super().__new__(cls, shown)
        piece.whole = whole
        return piece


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


def load_archive_traps(traps_path: Path | None = None) -> list[dict[str, Any]]:
    path = traps_path or DEFAULT_TRAPS_PATH
    data = read_records(path, "traps", "code")
    if data is None:
        raise FileNotFoundError(f"The list of known traps is missing: {path}. Install the harness again.")
    return list(data["traps"])


def _plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


def detect_archive_traps(text: str, traps_path: Path | None = None) -> list[dict[str, Any]]:
    """Return matching archive-code trap warnings for a query or catalog string.

    A shelf code can be wrong for one place and right for another. So `certain` is true only when the text also names the
    place of the trap, and a text that names a place in `right_for` gives no warning.
    """
    plain, hits = _plain(text or ""), []
    for trap in load_archive_traps(traps_path):
        if not trap.get("pattern") or not re.search(trap["pattern"], text or "", flags=re.IGNORECASE):
            continue
        if not any(_plain(place) in plain for place in trap.get("right_for", ())):
            hits.append({**trap, "certain": bool(trap.get("place")) and _plain(trap["place"]) in plain})
    return hits


def _lock_owner(lock_path: Path) -> tuple[str, int, int]:
    """(computer, process, thread) that holds the lock. ("", 0, 0) when nobody holds it or the file cannot be read."""
    try:
        info = json.loads(lock_path.read_text(encoding="utf-8"))
        return str(info["host"]), int(info["pid"]), int(info["tid"])
    except (OSError, ValueError, KeyError, TypeError):
        return "", 0, 0


def _pid_alive_on_windows(pid: int) -> bool | None:
    """os.kill does not ask there, it ends the process. So ask the system whether one could wait for its end."""
    import ctypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes, kernel.OpenProcess.restype = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32), ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes, kernel.WaitForSingleObject.restype = (ctypes.c_void_p, ctypes.c_uint32), ctypes.c_uint32
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    if not (handle := kernel.OpenProcess(0x00100000, False, pid)):  # the right to wait, and no other
        return {5: True, 87: False}.get(ctypes.get_last_error())  # 5: it belongs to somebody else. 87: there is none
    try:
        return {0: False, 258: True}.get(kernel.WaitForSingleObject(handle, 0))  # 0: it has ended. 258: it still runs
    finally:
        kernel.CloseHandle(handle)


def _pid_alive(pid: int) -> bool | None:
    """None when this cannot be known."""
    if pid <= 0:
        return False
    if os.name == "nt":
        return _pid_alive_on_windows(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _left_behind(lock_path: Path, stale_after_seconds: float) -> bool:
    """The program that made this lock is gone. When nobody can know that, the age of the lock decides."""
    host, pid, _ = _lock_owner(lock_path)
    alive = _pid_alive(pid) if host == socket.gethostname() else None
    try:
        return alive is False or alive is None and time.time() - lock_path.stat().st_mtime > stale_after_seconds
    except FileNotFoundError:
        return False


def _take_away(lock_path: Path, stale_after_seconds: float) -> None:
    """Delete a lock that was left behind. One program at a time, and after a second look: the lock may be a new one by now."""
    guard = Path(f"{lock_path}.guard")
    try:
        os.close(os.open(guard, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except OSError:
        with suppress(OSError):
            if time.time() - guard.stat().st_mtime > stale_after_seconds:
                guard.unlink()
        return
    try:
        if _left_behind(lock_path, stale_after_seconds):
            lock_path.unlink()
    except OSError:
        pass
    finally:
        guard.unlink(missing_ok=True)


@contextmanager
def file_lock(
    target_path: Path,
    *,
    timeout: float = 15.0,
    stale_after_seconds: float = 120.0,
):
    """Advisory POSIX O_EXCL lockfile safe across processes AND sibling threads.

    A lock is never taken from a program that still runs on this computer, however old the lock is: the program may have
    slept with the computer. A lock does not protect a folder that is synced between computers; leases do.
    """
    lock_path = Path(f"{target_path}.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    host = socket.gethostname()
    pid = os.getpid()
    tid = threading.get_ident()

    if _lock_owner(lock_path) == (host, pid, tid):
        yield lock_path  # this thread holds the lock already
        return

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
            if _left_behind(lock_path, stale_after_seconds):
                _take_away(lock_path, stale_after_seconds)
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Another program is writing {target_path}. Try again. If none is running, delete {lock_path}")
            time.sleep(min(0.15, 0.02 + random.uniform(0.0, 0.04)))

    try:
        yield lock_path
    finally:
        if _lock_owner(lock_path) == (host, pid, tid):
            lock_path.unlink(missing_ok=True)
