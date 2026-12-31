#!/usr/bin/env python3
"""Which book a reservation names, and which pages or years of it, however they are written.

- `register:CNT14/003/0007:m0010-m0040` and `source:PT/AUC/PAR/CNT14/3/7/m0010-0040` are the same pages of one book.
- Pictures (`m0010`), leaves (`f. 12v-15r`), pages (`p. 12`) and years are four scales. Only the same scale can be compared.
- What is not clear counts as the whole book: two readers on one page cost more than one refusal.
Pure Python 3 standard library only. Reads no file.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
import sys

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import vault_lookup as vl  # noqa: E402

BOOK_KINDS = {"register", "source", "archive", "book", "film", "unit", "folio"}
SCALES = {
    "pictures": "m i img imgs image images imagem imagens pic pics picture pictures photo photos foto fotos frame frames scan scans",
    "leaves": "f ff fl fls fol fols folio folios folha folhas leaf leaves",
    "pages": "p pp pg pgs pag pags page pages pagina paginas",
    "years": "year years ano anos",
}
_SCALE_OF = {word: scale for scale, words in SCALES.items() for word in words.split()}
# A single letter needs its number at once, f and p may have a dot: `m0010`, `f. 12`, but not "Maria I 1777" or "m. 1725" (married).
_WORD = "|".join(word if len(word) > 1 else word + (r"(?=[.]?\s?\d)" if word in "fp" else r"(?=\d)") for word in sorted(_SCALE_OF, key=len, reverse=True))
_YEAR = r"(?:1[3-9]\d\d|20[0-4]\d)"
_END = rf"(?:({_WORD})[\s._]*)?(\d{{1,5}})(?:\s*(recto|verso|left|right|[rvl]))?"
_SPAN = re.compile(rf"{_END}(?:\s*(?:-|\bto\b)\s*{_END})?")
# Where the pages or years begin. `M1` after a stroke is a book of its own (PCDV02/004/M1), `m0001` is a picture.
# In `F. 6 Op. 2 D. 12` the F is the number of a collection (fond) and no leaf.
_BEGINS = re.compile(
    rf"(?:(?<=[:,(\s])|(?<=[/\-_.])(?![a-z]\d\d?(?![\w-])))(?!f[\s.]*\d+[\s.,]+(?:op|inv|apr?)\b)(?:{_WORD})[\s._]*\d"
    rf"|(?<=[/\-_\s]){_YEAR}-{_YEAR}(?!\d)|(?<=:)\d|(?<=/)(\d+)-(\d+)(?![\d-])"
)
# Without `register:` a name is a book only when it begins with a code in capitals and is no file.
_BARE_CODE = re.compile(r"(?:[A-Z]{2,8}/)*[A-Z]{2,6}\d{1,3}[/\-_.]\d(?!.*\.[A-Za-z]{2,4}$)")

Spans = list[tuple[int, int]]


@dataclass(frozen=True)
class Name:
    """The whole, by shelf code and by the steps of its name, and the parts of it by scale. No parts: the whole."""

    is_book: bool
    codes: tuple[tuple[str, ...], ...]
    steps: tuple[str, ...]
    parts: dict[str, Spans]


def _plain(text: str) -> str:
    return re.sub("[–—]", "-", gm.strip_accents(text)).lower().strip().strip("/")


def _read_span(piece: str, before: str) -> tuple[str, tuple[int, int]] | None:
    """`f. 12v-15r` -> ("leaves", (25, 30)): each leaf has two pages. `before` is the scale of the piece before it."""
    found = _SPAN.fullmatch(piece)
    if not found:
        return None
    ends = [(number, (side or "")[:1]) for number, side in (found.group(2, 3), found.group(5, 6)) if number]
    named = {_SCALE_OF[word] for word in found.group(1, 4) if word}
    sides, years = {side for _, side in ends}, all(re.fullmatch(_YEAR, number) for number, _ in ends)
    scale = "".join(named) or before or ("leaves" if sides & {"r", "v"} else "years" if years else "pictures")
    short = int(ends[-1][0]) < int(ends[0][0]) and len(ends[-1][0]) < len(ends[0][0])  # m0130-45 may mean 130 to 145
    if len(named) > 1 or short or scale == "years" and not years or scale == "leaves" and "l" in sides:
        return None
    if scale != "leaves":
        numbers = [int(number) for number, _ in ends]
    else:
        numbers = [2 * int(number) + half for number, side in ends for half in (0, 1) if side != "rv"[1 - half]]
    return scale, (min(numbers), max(numbers))


def read_part(text: str) -> tuple[str, Spans] | None:
    """`m0010-m0040, m0050` -> ("pictures", [(10, 40), (50, 50)]). None when a piece of it is not clear."""
    scale, spans = "", []
    for piece in re.split(r"\s*(?:[,;+&]|\band\b)\s*", _plain(text).strip(" -_.,()")):
        read = _read_span(piece, scale)
        if read is None or scale and read[0] != scale:
            return None
        scale = read[0]
        spans.append(read[1])
    return scale, spans


def names_pages(text: str) -> bool:
    """True when a sentence names a picture, leaf or page, or the first and last of them: "images 1-60", "f. 12v"."""
    plain = re.sub(rf"\b(?:\d{{4}}-\d\d-\d\d|{_YEAR}\s*(?:-|to)\s*{_YEAR})\b", " ", _plain(text))  # days and years are no pages
    return bool(re.search(rf"(?<![a-z0-9_])(?:(?:{_WORD})[\s._]*\d|\d+[rv]\b)|(?<![a-z0-9_-])\d+[rv]?\s*(?:-|\bto\b)\s*\d", plain))


def names_pages_or_years(text: str) -> bool:
    return names_pages(text) or vl.year_range(text) is not None


def _split(name: str) -> tuple[str, str]:
    """The name of the whole book, and what is written after it from the first page or year on."""
    for found in _BEGINS.finditer(name):
        first, last = found.group(1, 2)
        a_code = first and (int(first) >= int(last) or len(first) != len(last) and "0" in (first[0], last[0]))  # CNT14/003-0007
        whole = name[:found.start()].rstrip(" :/-_.,(")
        if whole and whole not in BOOK_KINDS and not a_code:
            return whole, name[found.start():]
    return name, ""


@lru_cache(maxsize=50000)
def read_name(resource: str) -> Name:
    name = _plain(resource)
    if name.partition(":")[0] not in BOOK_KINDS and not _BARE_CODE.match(resource.strip()):
        return Name(False, (), tuple(step for step in re.split("[/:]", name) if step), {})
    whole, rest = _split(name)
    parts: dict[str, Spans] = {}
    for step in re.split("[/:]", rest):
        if read := read_part(step):
            parts.setdefault(read[0], []).extend(read[1])
    steps = (re.sub(r"(?<!\d)0+(?=\d)", "", step.strip()) for step in re.split("[/:]", whole))
    return Name(True, tuple(vl.register_codes(whole)), tuple(filter(None, steps)), parts)


def is_whole_book(resource: str) -> bool:
    """True when nobody else can read in the book: no pages or years are named, or they cannot be read."""
    name = read_name(resource)
    return name.is_book and not name.parts


def _wholes(one: Name, other: Name) -> tuple[tuple[tuple[str, ...], ...], tuple[tuple[str, ...], ...]]:
    """What to compare: the shelf codes when both have one, else the names."""
    return (one.codes, other.codes) if one.codes and other.codes else ((one.steps,), (other.steps,))


def _is_part(one: tuple[str, ...], other: tuple[str, ...]) -> bool:
    shorter = min(len(one), len(other))
    return shorter > 0 and one[:shorter] == other[:shorter]


def _share(one: Spans, other: Spans) -> bool:
    return any(a[0] <= b[1] and b[0] <= a[1] for a in one for b in other)


def overlap(one: str, other: str) -> bool:
    """The same thing, or one is a part of the other. Parts of one book overlap unless they surely share nothing."""
    a, b = read_name(one), read_name(other)
    mine, theirs = _wholes(a, b)
    if mine != theirs:
        return any(_is_part(x, y) for x in mine for y in theirs)
    common = a.parts.keys() & b.parts.keys()
    return all(_share(a.parts[scale], b.parts[scale]) for scale in common - {"years"} or common)  # years count when no page can be compared


def same_page(one: str, other: str) -> bool:
    """True when both name pages of one book and share one of them."""
    a, b = read_name(one), read_name(other)
    mine, theirs = _wholes(a, b)
    return mine == theirs and any(_share(a.parts[scale], b.parts[scale]) for scale in a.parts.keys() & b.parts.keys() - {"years"})
