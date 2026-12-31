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
import shlex
import sys
import time
from typing import Any, Callable, Iterator

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402

NOTE_SUFFIXES = {".md", ".txt", ".csv", ".tsv", ".json"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".jp2", ".webp", ".gif", ".pdf"}
ACTS_FOLDER = "page_index"  # lists of acts, one for each register: acts_index.py reads them
FOLDERS_FILE = "picture_folders.txt"  # other folders with pictures: held_pictures.py reads it
BOOKS_FILE = "books.json"  # one card for each register: book_cards.py reads it
READINGS_FILE = "Paleographic_Freeze_Ledger.json"  # what was read, and which passages are closed: paleographic_freeze.py reads it
OWN_FILES = {"tasks.json", READINGS_FILE, "living_shield_patterns.json", "Living_Shield_Config.example.json", FOLDERS_FILE, BOOKS_FILE}
MAX_NOTE_BYTES = 5 * 1024 * 1024
MAX_SECONDS = 20.0


def is_vault(folder: Path) -> bool:
    """A vault holds at least one of its own lists. Another folder can hold pictures, but it cannot say what was read before."""
    return any((folder / name).is_file() for name in (READINGS_FILE, "claims.json", "tasks.json"))


def files_of_another_archive(folder: Path) -> list[str]:
    """What lies in a folder that is no vault. Hidden files do not count, and an empty or a new folder has none."""
    if is_vault(folder) or not folder.is_dir():
        return []
    return sorted(entry.name for entry in folder.iterdir() if not entry.name.startswith("."))


def vault_option(vault: Path | str) -> str:
    """What a printed command needs so that it works on the same vault, also when ARCHIVIST_VAULT names another one."""
    return "" if str(vault) == hio.default_vault() == "vault" else f" --vault {shlex.quote(str(vault))}"


# --------------------------------------------------------------------------------------
# Registers, years and pages
# --------------------------------------------------------------------------------------

_GAP = r"[\s,/\-_.]{0,3}"
_FRENCH = rf"AD\d{{2,3}}{_GAP}\d{{1,2}}{_GAP}[A-Z]{{1,2}}{_GAP}\d{{1,7}}(?:{_GAP}R{_GAP}\d{{1,4}})?"  # AD69 4E 1234: AD69 alone is the whole archive
_CODE = re.compile(rf"(?<![A-Z0-9])(?:{_FRENCH}|[A-Z]{{2,6}}\d{{1,3}})(?:[/\-_.][A-Z]?\d{{1,7}})*(?![0-9])")
_WORDS = re.compile(r"[^\W_]+")
_DAY = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:T[\d:]+Z?)?\b")  # dates of today's log, such as 2026-12-01
_YEAR = re.compile(r"(?<!\d)(1[3-9]\d\d|20[0-4]\d)(?!\d)")
_SHORT_END = re.compile(r"(?<!\d)(1[3-9]|20)(\d\d)\s?[-–/]\s?(\d\d)(?![\d./-])")  # 1820-24
_DECADE = re.compile(r"(?<!\d)((?:1[3-9]\d|20[0-4])0)s\b")  # 1820s
_SMALL_WORDS = gm.PARTICLES | {"the", "of", "and", "in", "at", "for", "from", "to", "book", "books", "livro", "liv", "register", "vol", "volume"}


def _tokens(text: str) -> tuple[str, ...]:
    """Letters and numbers apart, numbers without leading zeros: CNT14/003 -> CNT, 14, 3."""
    return tuple(t.lstrip("0") or "0" if t.isdigit() else t for t in re.findall(r"[A-Z]+|\d+", text))


def register_codes(text: str) -> list[tuple[str, ...]]:
    return [_tokens(m[0]) for m in _CODE.finditer(gm.strip_accents(text).upper())]


def first_code(text: str) -> str:
    """The first shelf code in a text, as it is written there."""
    found = _CODE.search(text)
    return found[0] if found else ""


def written_code(text: str) -> str:
    """The first shelf code in `text` as it is written, or "" when there is none."""
    found = _CODE.search(gm.strip_accents(text).upper())
    return found[0] if found else ""


def _same_code(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    """One code may name the whole parish and the other one book of it."""
    short = min(len(a), len(b))
    return short >= 2 and a[:short] == b[:short]


def _word_set(text: str) -> set[str]:
    words = _WORDS.findall(gm.strip_accents(text).lower())
    return {w.lstrip("0") or "0" if w.isdigit() else w for w in words} - _SMALL_WORDS


def _numbers(text: str) -> str:
    """The numbers of a name in their order, without days and years: " 6 2 12 ". File 12 of list 2 is not file 2 of list 12."""
    numbers = re.findall(r"\d+", _DAY.sub(" ", text))
    return "".join(f" {n.lstrip('0') or '0'}" for n in numbers if not _YEAR.fullmatch(n)) + " "


def share_a_code(a: str, b: str) -> bool:
    """True when two texts name the same register by its shelf code."""
    return any(_same_code(x, y) for x in register_codes(a) for y in register_codes(b))


def is_short(code: tuple[str, ...]) -> bool:
    """CNT14 names a parish and no book. Then the words behind it tell which book is meant."""
    return len(code) == 2


def same_book(a: str, b: str) -> bool:
    """True when two texts name the same book: the same code down to its last number, or the same words and numbers."""
    x, y = register_codes(a), register_codes(b)
    if bool(x) != bool(y) or x and x[0] != y[0]:
        return False
    if x and not is_short(x[0]):
        return True
    a, b = (_CODE.split(gm.strip_accents(text).upper(), maxsplit=1)[-1] for text in (a, b))
    return _word_set(a) == _word_set(b) and _numbers(a) == _numbers(b)


def same_words(a: str, b: str, share: float = 0.8) -> bool:
    """True when two short texts say nearly the same in the same words."""
    x, y = _word_set(a), _word_set(b)
    return len(x) > 1 and len(x & y) >= share * len(x | y)


def alike(a: str, b: str) -> bool:
    """True when two names without a code mean one book: nearly the same words, and the same numbers."""
    return same_words(a, b) and _numbers(a) == _numbers(b)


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
        return bool(words) and words <= _word_set(text) and _numbers(self.written) in _numbers(text)


def year_range(text: str) -> tuple[int, int] | None:
    """First and last year in `text`, also when it says 1820-24 or 1820s. Dates of today's log (2026-12-01) do not count."""
    plain = _DAY.sub(" ", text)
    years = [int(y) for y in _YEAR.findall(plain)]
    years += [int(century + end) for century, start, end in _SHORT_END.findall(plain) if end > start]
    years += [int(y) + (99 if y.endswith("00") else 9) for y in _DECADE.findall(plain)]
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
            if path.suffix.lower() not in NOTE_SUFFIXES or path.name in OWN_FILES or "negative" in path.name.lower() or name.startswith(ACTS_FOLDER + "/"):
                continue
            try:
                if time.monotonic() > end or path.stat().st_size > MAX_NOTE_BYTES:
                    raise TimeoutError
                out.entries.extend(e for e in _entries(path, name) if wanted(e.text))
                out.files_read += 1
            except (OSError, ValueError):
                out.files_left += 1
        return out


# --------------------------------------------------------------------------------------
# Pictures
# --------------------------------------------------------------------------------------

_MAGIC = (
    (b"\x89PNG\r\n\x1a\n", "PNG"), (b"\xff\xd8\xff", "JPEG"), (b"GIF8", "GIF"), (b"II*\x00", "TIFF"), (b"MM\x00*", "TIFF"),
    (b"II+\x00", "TIFF"), (b"MM\x00+", "TIFF"), (b"%PDF", "PDF"), (b"\x00\x00\x00\x0cjP", "JPEG 2000"), (b"\xff\x4f\xff\x51", "JPEG 2000"), (b"BM", "BMP"),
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
