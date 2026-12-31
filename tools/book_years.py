#!/usr/bin/env python3
"""Does the year of an act fit the book in which it stands? Used by `archivist before read` and `paleo record-attempt`.

A book of 1683 to 1715 holds no baptism of 1671: the year is misread, or the page belongs to another book. The years of a
book are looked up in the vault, in every JSON, TSV, CSV or Markdown table with the word "book" in its name (books.json,
Book_Cards.tsv, book_cards/CODE.json). A card needs the shelf code and a field "years" such as 1683-1715, or "first_year"
and "last_year". Years in a reading are found in figures and in Portuguese words.
Pure Python 3 standard library only. Zero network calls. Changes nothing.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
import re
import sys
from typing import Any, Iterator

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import number_words as nw  # noqa: E402
import vault_lookup as vl  # noqa: E402

SPARE = 1  # a book often begins or ends with a few acts of the next year
_CARDS = re.compile(r"(?<![a-z])(?:books?|livros?)(?![a-z])")
_MARKS = {".tsv": "\t", ".csv": ",", ".md": "|"}
_YEARS = ("years", "year_range", "years_covered", "covers", "anos")
_FIRST_AND_LAST = (("first_year", "last_year"), ("year_from", "year_to"), ("from", "to"), ("start", "end"))
_NAMES = ("code", "register", "book", "shelf_code", "shelfmark", "cota", "id", "name", "title", "")  # "" is the key of a JSON card


@dataclass(frozen=True)
class Book:
    first: int
    last: int
    where: str  # file and line of the card
    also: tuple[tuple[int, int], ...] = ()  # what else is bound into it, such as baptisms of 1661 to 1669

    def __str__(self) -> str:
        more = [f" and {first}{f' to {last}' if last > first else ''}" for first, last in self.also if first < self.first or last > self.last]
        return f"This book covers {self.first} to {self.last}{''.join(more)} ({self.where})."

    def holds(self, first: int, last: int) -> bool:
        """True when at least one of these years can stand in the book."""
        return any(first <= end + SPARE and last >= begin - SPARE for begin, end in ((self.first, self.last), *self.also))

    def misfits(self, reading: str) -> list[int]:
        """The years in a reading when all of them lie outside the book. An act may name an older year beside its own."""
        years = years_in(reading)
        return [] if any(self.holds(year, year) for year in years) else years


def of_book(vault: Path, *written: str) -> Book | None:
    """The years of the first register in `written` for which the vault holds a card. The card with the longest code wins."""
    cards = list(_cards(vault))
    for text in filter(str.strip, written):
        codes = vl.register_codes(text)
        fits = [
            (len(code), book) for names, book in cards for name in names for code in vl.register_codes(name) or [()]
            if (code and any(code == whole[:len(code)] for whole in codes) if codes else not code and vl.alike(name, text))
        ]
        if fits:
            return max(fits, key=lambda fit: fit[0])[1]
    return None


def _cards(vault: Path) -> Iterator[tuple[list[str], Book]]:
    folders = [vault, *(folder for folder in sorted(vault.iterdir()) if folder.is_dir() and not folder.name.startswith("."))]
    for path in (path for folder in folders for path in sorted(folder.iterdir())):
        where = path.relative_to(vault).as_posix()
        if path.suffix.lower() not in {".json", *_MARKS} or not _CARDS.search(where.lower()) or not path.is_file():
            continue
        for number, row in _rows(path):
            if years := _years(row):
                yield [str(row[key]) for key in _NAMES if row.get(key)] or [path.stem], Book(*years, f"{where}:{number}", _also(row))


def _rows(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    """(line or number, fields) for each card."""
    if path.suffix.lower() == ".json":
        yield from enumerate(_objects(hio.read_json(path)), 1)
        return
    mark = _MARKS[path.suffix.lower()]
    header: list[str] = []
    for number, line in enumerate(gm.decode_gedcom(hio.read_verified(path))[0].splitlines(), 1):  # a spreadsheet may save Windows-1252
        try:
            cells = [cell.strip() for cell in next(csv.reader([line.strip().strip("|") if mark == "|" else line], delimiter=mark), [])]
        except csv.Error:
            continue  # a picture inside a note is one line of a million letters, and no card
        if len(cells) < 2:
            header = [] if mark == "|" else header  # the next table has its own header
        elif header:
            yield number, dict(zip(header, cells))
        else:
            header = [_key(cell) for cell in cells]


def _objects(data: Any, name: str = "") -> Iterator[dict[str, Any]]:
    if isinstance(data, dict):
        fields = {_key(str(key)): value for key, value in data.items()}
        if _years(fields):
            yield {**fields, "": name}
            return
        for key, value in data.items():
            yield from _objects(value, str(key))
    elif isinstance(data, list):
        for item in data:
            yield from _objects(item)


def _key(text: str) -> str:
    return re.sub(r"\W+", "_", text.strip().lower()).strip("_")


def _years(fields: dict[str, Any]) -> tuple[int, int] | None:
    texts = [str(fields[key]) for key in _YEARS if fields.get(key)]
    texts += [f"{fields[a]} {fields[b]}" for a, b in _FIRST_AND_LAST if fields.get(a) and fields.get(b)]
    return next((years for text in texts if (years := vl.year_range(text))), None)


def _also(fields: dict[str, Any]) -> tuple[tuple[int, int], ...]:
    texts = fields.get("also") or []
    return tuple(years for text in (texts if isinstance(texts, list) else [texts]) if (years := vl.year_range(str(text))))


# --------------------------------------------------------------------------------------
# The years in a reading
# --------------------------------------------------------------------------------------

_MONEY = {"reis", "rs", "cruzados", "libras"}
_FIGURES = re.compile(rf"(?<![\d/])(1[3-9]\d\d|20[0-4]\d)(?![\d/]|\s*(?:{'|'.join(_MONEY)})\b)")


def years_in(text: str) -> list[int]:
    """Every year from 1300 to 2049, in figures (16[7]1) or in words (mil e seiscentos e setenta e hum)."""
    plain = gm.strip_accents(nw.in_figures(re.sub(r"[\[\]]", "", text))).lower()
    return list(dict.fromkeys(int(year) for year in _FIGURES.findall(plain)))
