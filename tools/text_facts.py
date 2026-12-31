#!/usr/bin/env python3
"""Read what a title or a note says about one act: exact days, kinds of act, first names, the page, and names beside record numbers.

People write these texts in many ways. What is not clear gives two answers or none, so that a test keeps silent:
"27 and 30 March 1750" holds two days, and 3/5/1750 can be 3 May or 5 March.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import re
import sys
from typing import Iterator

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import vault_lookup as vl  # noqa: E402

Day = tuple[int, int, int]  # year, month, day

# These patterns read text in capitals and without accents.
_MONTH = "|".join(sorted(gm.MONTHS, key=len, reverse=True))
_ORDINAL = r"(?:ST|ND|RD|TH|\.?[OA]\b|\.)?"
_OF = r"(?:(?:DE|DEL|DO|OF)\s+)?"
_DAY_FIRST = re.compile(
    rf"(?<![\w/.-])(\d{{1,2}}{_ORDINAL}(?:\s*(?:[,&/–-]|\b(?:AND|E|Y|OR|OU|TO|A)\b)\s*\d{{1,2}}{_ORDINAL})*)[\s-]*{_OF}({_MONTH})\b[\s.,-]*{_OF}(\d{{4}})?(?!\d)(/\d{{1,4}}\b)?"
)
_MONTH_FIRST = re.compile(rf"\b({_MONTH})\.?\s+(\d{{1,2}})(?:ST|ND|RD|TH)?,?\s+(\d{{4}})(?!\d)")
_YEAR_FIRST = re.compile(r"(?<![\w/.-])(\d{4})([-/.])(\d{1,2})\2(\d{1,2})(?![\w/-])")
_NUMBERS = re.compile(r"(?<![\w/.-])(\d{1,2})([-/.])(\d{1,2})\2(\d{4})(?![\w/-])")
_BAPTISED = re.compile(r"\b(?:bapti[sz]ed|christened|bap?ti[sz]ad[oa])\s+(?:(?:on|the|a|aos|em|no|dia)\s+)*(?=\w)", re.IGNORECASE)


def _plain(text: str) -> str:
    return gm.strip_accents(text).upper()


def _day_first(m: re.Match) -> set[Day]:
    years = [int(m[3] or 0) + later for later in ((0, 1) if m[4] else (0,))]  # 11 February 1731/32
    return {(year, gm.MONTHS[m[2]], int(day)) for year in years for day in re.findall(r"\d+", m[1])}


_FORMS = (
    (_DAY_FIRST, _day_first),
    (_MONTH_FIRST, lambda m: {(int(m[3]), gm.MONTHS[m[1]], int(m[2]))}),
    (_YEAR_FIRST, lambda m: {(int(m[1]), int(m[3]), int(m[4]))}),
    (_NUMBERS, lambda m: {(int(m[4]), int(m[3]), int(m[1])), (int(m[4]), int(m[1]), int(m[3]))}),
)


def _real(days: set[Day]) -> set[Day]:
    return {day for day in days if 1 <= day[1] <= 12 and 1 <= day[2] <= 31}


@lru_cache(maxsize=65536)
def exact_days(text: str) -> frozenset[Day]:
    """Every day that a text names. A day without a year counts too, with the year 0, unless a full date repeats it."""
    plain = _plain(text)
    found = _real({day for pattern, read in _FORMS for m in pattern.finditer(plain) for day in read(m)})
    full = {day[1:] for day in found if day[0]}
    return frozenset(day for day in found if day[0] or day[1:] not in full)


def shown(day: Day) -> str:
    return f"{day[2]} {'JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split()[day[1] - 1]} {day[0]}"


def baptism_days(text: str) -> set[Day]:
    """The days that stand directly behind "baptized on" or "baptizado a"."""
    if not _BAPTISED.search(text):
        return set()
    plain = _plain(text)
    ends = [m.end() for m in _BAPTISED.finditer(plain)]
    return _real({day for end in ends for pattern, read in _FORMS if (m := pattern.match(plain, end)) for day in read(m)})


_KINDS = {
    "birth": re.compile(r"\bbirth|\bborn\b|\bnasc(?:imento|id|eu)|\bnaci(?:miento|d|o\b)|\bnaissance|\bgebor|\bgeburt"),
    "baptism": re.compile(r"\bbapt|\bbati[sz]|\bbaut[iy]|\bchristen|\bgetauft|\btauf"),
    "wedding": re.compile(r"\bmarr[iy]|\bwedding|\bcasa(?:mento|miento|ram)|\bmatrim|\brecebimento|\bmariage|\bheirat|\btrauung"),
    "death": re.compile(r"\bdeath|\bdied\b|\bobito|\bfalec|\bdefun|\bdeces\b|\bgestorben|\bsterbe"),
    "burial": re.compile(r"\bburia|\bburied|\bsepult|\bentierro|\bbegrab"),
}


@lru_cache(maxsize=65536)
def kinds_of_act(text: str) -> frozenset[str]:
    low = gm.strip_accents(text).lower()
    return frozenset(kind for kind, pattern in _KINDS.items() if pattern.search(low))


_CAPITAL = r"[A-ZÀ-ÖØ-Þ][\w'’]+"
_CAPITALS = re.compile(rf"{_CAPITAL}(?:\.\w+)?|\b[A-Z]\.\w+")
_SAINT = re.compile(r"\b(?:São|Santo|Santa|San|Saint|Sankt|Ste?|Sta|Sto|S)\b\.?\s+\w+")


@lru_cache(maxsize=65536)
def capital_words(text: str) -> frozenset[str]:
    """The words with a capital, in the form in which names are compared. Places and "Baptism" are among them."""
    return frozenset(gm.fold_word(word) for word in _CAPITALS.findall(text))


_PAGE_LETTERS = frozenset("MFPI")


def names_in_order(text: str) -> list[str]:
    """The same words as they stand in the text, without those of a saint: "Santa Maria" is a parish or a surname."""
    return [gm.fold_word(word) for word in _CAPITALS.findall(_SAINT.sub(" ", text))]


@lru_cache(maxsize=65536)
def book_and_pages(text: str) -> tuple[tuple[str, ...], frozenset] | None:
    """The one shelf code in a text and the pages or pictures it names. None without a book, without a page, or with two books."""
    codes = {code[:-2] if code[-2] in _PAGE_LETTERS else code for code in vl.register_codes(text) if len(code) > 2}  # CNT14-3-7_m0012
    pages = vl.page_names(text, bare=False) if len(codes) == 1 else None
    return (codes.pop(), frozenset(pages)) if pages else None


# --------------------------------------------------------------------------------------
# A record number with a name beside it
# --------------------------------------------------------------------------------------

_NAME = rf"{_CAPITAL}(?:[ \t]+(?:(?:d[aeo]s?|del?|van|von)[ \t]+)?{_CAPITAL}){{1,6}}"
_JOINING = r"(?:[x×&]|and|e|y)"
_NUMBER_NAME = re.compile(rf"(?<![/@\w])@([^@\s]{{1,22}})@ ((?>{_NAME}))(?![ \t]*{_JOINING}[ \t]+[^@])")
_NAME_NUMBER = re.compile(rf"({_NAME}) ?\(@([^@\s]{{1,22}})@\)")
_NOT_THE_OWNER = re.compile(
    r"(?:[x×&]|\b(?i:widow|widower|vi[uú]v[ao]|wife|husband|spouse|mulher|marido|esposa|son|daughter|child|filh[ao]|mother|father|parents?|m[aã]e|pai|pais|"
    r"brother|sister|irm[aã]o?)[ \t]+(?:of|de|d[aeo]s?))[ \t]*$"
)


def numbered_names(text: str) -> Iterator[tuple[str, str]]:
    """(record ID, name) for "@I5@ Rosa Papoila" and "Rosa Papoila (@I5@)".

    Left out, because the number can belong to another person: a comma between them, "A x B", and "widow of Rosa Papoila (@I5@)".
    """
    if "@" not in text:
        return
    for m in _NUMBER_NAME.finditer(text):
        yield f"@{m[1]}@", m[2]
    for m in _NAME_NUMBER.finditer(text):
        if not _NOT_THE_OWNER.search(text[max(0, m.start() - 30):m.start()]):
            yield f"@{m[2]}@", m[1]
