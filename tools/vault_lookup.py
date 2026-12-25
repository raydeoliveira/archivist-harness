#!/usr/bin/env python3
"""Find earlier work on a register or a page: codes, page names and years, however they are written.

- `CNT14/003/0007`, `PT/AUC/PAR/CNT14/3/7` and `CNT14-003-0007` are one register.
- `m0318`, `0318` and `image 318` are one picture. `f. 318` is a leaf: a different thing.
Pure Python 3 standard library only. Zero network calls. Changes nothing.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
import json
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable, Iterator

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402

NOTE_SUFFIXES = {".md", ".txt", ".csv", ".tsv", ".json"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".jp2", ".webp", ".gif", ".pdf"}
OWN_FILES = {"tasks.json", "Paleographic_Freeze_Ledger.json", "living_shield_patterns.json", "Living_Shield_Config.example.json"}
MAX_NOTE_BYTES = 5 * 1024 * 1024
MAX_SECONDS = 20.0

# --------------------------------------------------------------------------------------
# Registers, years and pages
# --------------------------------------------------------------------------------------

_CODE = re.compile(r"(?<![A-Z0-9])[A-Z]{2,6}\d{1,3}(?:[/\-_.][A-Z]?\d{1,7})*(?![0-9])")
_WORDS = re.compile(r"[^\W_]+")
_SMALL_WORDS = gm.PARTICLES | {"the", "of", "and", "in", "at", "for", "from", "to", "book", "books", "livro", "liv", "register", "vol", "volume"}


def _tokens(text: str) -> tuple[str, ...]:
    """Letters and numbers apart, numbers without leading zeros: CNT14/003 -> CNT, 14, 3."""
    return tuple(t.lstrip("0") or "0" if t.isdigit() else t for t in re.findall(r"[A-Z]+|\d+", text))


def register_codes(text: str) -> list[tuple[str, ...]]:
    return [_tokens(m[0]) for m in _CODE.finditer(gm.strip_accents(text).upper())]


def _same_code(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    """One code may name the whole parish and the other one book of it."""
    short = min(len(a), len(b))
    return short >= 2 and a[:short] == b[:short]


def _word_set(text: str) -> set[str]:
    words = _WORDS.findall(gm.strip_accents(text).lower())
    return {w.lstrip("0") or "0" if w.isdigit() else w for w in words} - _SMALL_WORDS


def share_a_code(a: str, b: str) -> bool:
    """True when two texts name the same register by its shelf code."""
    return any(_same_code(x, y) for x in register_codes(a) for y in register_codes(b))


def same_words(a: str, b: str) -> bool:
    """True when two short texts say nearly the same in the same words."""
    x, y = _word_set(a), _word_set(b)
    return len(x) > 1 and len(x & y) >= 0.8 * len(x | y)


@dataclass(frozen=True)
class Register:
    """What the caller calls the register: a code, or a name in words when there is no code."""

    written: str

    @property
    def codes(self) -> list[tuple[str, ...]]:
        return register_codes(self.written)

    def named_in(self, text: str) -> bool:
        if self.codes:
            return any(_same_code(a, b) for a in self.codes for b in register_codes(text))
        words = _word_set(self.written)
        return bool(words) and words <= _word_set(text)


def year_range(text: str) -> tuple[int, int] | None:
    """First and last year in `text`. Dates of today's log (2026-12-01) do not count."""
    plain = re.sub(r"\b\d{4}-\d{2}-\d{2}(?:T[\d:]+Z?)?\b", " ", text)
    years = [int(y) for y in re.findall(r"(?<!\d)(1[3-9]\d\d|20[0-4]\d)(?!\d)", plain)]
    return (min(years), max(years)) if years else None


_LEAF = re.compile(r"(?:(?<![a-z])(?:f|fl|fls|fol|folio|folha|leaf)[\s._-]*0*(\d{1,4})[\s._-]*(r|v|recto|verso)?|(?<![a-z0-9])0*(\d{1,4})\s?(r|v|recto|verso))(?![a-z0-9])")
_PAGE = re.compile(r"(?<![a-z])(?:p|pp|pg|pag|page|pagina)[\s._-]*0*(\d{1,4})(?![0-9])")
_IMAGE = re.compile(r"(?<![a-z])(?:m|img|image|imagem|i|frame|scan|tif)[\s._-]*0*(\d{1,5})(?![0-9])")
_BARE = re.compile(r"(?<![a-z0-9])0*(\d{1,5})(?![a-z0-9])")


def page_names(text: str, *, bare: bool = True) -> set[tuple[str, int, str]]:
    """Every page name in `text` as (kind, number, side). A bare number counts as an image number."""
    low = gm.strip_accents(text).lower()
    found = {("leaf", int(m[1] or m[3]), (m[2] or m[4] or "")[:1]) for m in _LEAF.finditer(low)}
    found |= {("page", int(m[1]), "") for m in _PAGE.finditer(low)}
    found |= {("image", int(m[1]), "") for m in _IMAGE.finditer(low)}
    if bare and not found:
        found = {("image", int(m[1]), "") for m in _BARE.finditer(low)}
    return found


def same_page(a: set[tuple[str, int, str]], b: set[tuple[str, int, str]]) -> bool:
    return any(x[:2] == y[:2] and (x[2] == y[2] or not x[2] or not y[2]) for x in a for y in b)


# --------------------------------------------------------------------------------------
# Entries in the files of a vault
# --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Entry:
    """One row, paragraph or JSON record, with the place where a person can find it."""

    path: str
    line: int
    text: str

    def shown(self, width: int = 200) -> str:
        return f"{self.path}:{self.line}: {hio.clean_excerpt(self.text.strip().strip('|'), width)}"


def _json_records(data: Any) -> Iterator[str]:
    """Each object in a list, or in a table of objects, as one text."""
    if isinstance(data, dict):
        tables = [v for v in data.values() if isinstance(v, list) and any(isinstance(item, dict) for item in v)]
        if not tables and data and all(isinstance(v, dict) for v in data.values()):
            tables = [list(data.values())]
        if tables:
            yield from (record for table in tables for record in _json_records(table))
        else:
            yield json.dumps(data, ensure_ascii=False)
    elif isinstance(data, list):
        yield from (json.dumps(item, ensure_ascii=False) for item in data)


def _entries(path: Path, name: str) -> Iterator[Entry]:
    if path.suffix.lower() == ".json":
        yield from (Entry(name, number, record) for number, record in enumerate(_json_records(hio.read_json(path)), 1))
        return
    by_line = path.suffix.lower() in {".csv", ".tsv"}
    paragraph: list[str] = []
    for number, line in enumerate([*hio.read_text_verified(path).splitlines(), ""], 1):
        own_line = by_line or re.match(r"\s*(?:\||[-*+] |\d+\. |#)", line)
        if paragraph and (own_line or not line.strip()):
            yield Entry(name, number - len(paragraph), " ".join(paragraph))
            paragraph = []
        if own_line and line.strip():
            yield Entry(name, number, line)
        elif line.strip():
            paragraph.append(line.strip())


@dataclass
class Mentions:
    entries: list[Entry]
    files_read: int
    files_left: int


class VaultFiles:
    """The files of a vault, listed once. Hidden folders are left out."""

    def __init__(self, vault: Path) -> None:
        self.vault = vault

    @cached_property
    def files(self) -> list[tuple[Path, str]]:
        found = []
        for path in sorted(self.vault.rglob("*")):
            rel = path.relative_to(self.vault)
            if path.suffix.lower() in NOTE_SUFFIXES | IMAGE_SUFFIXES and not any(p.startswith(".") for p in rel.parts) and path.is_file():
                found.append((path, rel.as_posix()))
        return found

    @property
    def negative_logs(self) -> list[tuple[Path, str]]:
        """Files that list empty searches: every note with "negative" in its name."""
        return [(p, name) for p, name in self.files if "negative" in p.name.lower() and p.suffix.lower() in NOTE_SUFFIXES]

    def empty_searches(self, wanted: Callable[[str], bool]) -> list[Entry]:
        return [entry for path, name in self.negative_logs for entry in _entries(path, name) if wanted(entry.text)]

    def mentions(self, wanted: Callable[[str], bool], *, seconds: float = MAX_SECONDS) -> Mentions:
        """Entries in the notes that fit. Stops after `seconds` and says how many files were left out."""
        out = Mentions([], 0, 0)
        end = time.monotonic() + seconds
        for path, name in self.files:
            if path.suffix.lower() not in NOTE_SUFFIXES or path.name in OWN_FILES or "negative" in path.name.lower():
                continue
            try:
                if time.monotonic() > end or path.stat().st_size > MAX_NOTE_BYTES:
                    raise TimeoutError
                out.entries.extend(e for e in _entries(path, name) if wanted(e.text))
                out.files_read += 1
            except (OSError, ValueError):
                out.files_left += 1
        return out

    def pictures(self, register: Register) -> list[str]:
        """Pictures of the register that already stand in the vault, by folder or file name."""
        return [name for path, name in self.files if path.suffix.lower() in IMAGE_SUFFIXES and register.named_in(name)]


# --------------------------------------------------------------------------------------
# Pictures
# --------------------------------------------------------------------------------------

_MAGIC = (
    (b"\x89PNG\r\n\x1a\n", "PNG"), (b"\xff\xd8\xff", "JPEG"), (b"GIF8", "GIF"), (b"II*\x00", "TIFF"), (b"MM\x00*", "TIFF"),
    (b"%PDF", "PDF"), (b"\x00\x00\x00\x0cjP", "JPEG 2000"), (b"BM", "BMP"),
)


def picture_kind(data: bytes) -> str:
    """The real kind of a picture file, or "" when it is none (for example a saved error page)."""
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WebP"
    return next((kind for magic, kind in _MAGIC if data.startswith(magic)), "")


def pixel_size(data: bytes) -> tuple[int, int] | None:
    """Width and height of a PNG or JPEG file; None for other kinds."""
    if data.startswith(_MAGIC[0][0]) and len(data) >= 24:
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if not data.startswith(b"\xff\xd8"):
        return None
    at = 2
    while at + 9 < len(data):
        if data[at] != 0xFF:
            at += 1
            continue
        marker = data[at + 1]
        if marker == 0xFF:
            at += 1
        elif 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[at + 7:at + 9], "big"), int.from_bytes(data[at + 5:at + 7], "big")
        elif 0xD0 <= marker <= 0xD9 or marker == 0x01:
            at += 2
        else:
            at += 2 + int.from_bytes(data[at + 2:at + 4], "big")
    return None
