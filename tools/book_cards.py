#!/usr/bin/env python3
"""`archivist book`: a card for each register, with what everybody needs to know before opening it.

    archivist book                              all books that have a card
    archivist book CNT14/3/7                    the card of one book
    archivist book CNT14/3/7 "f. 86v"           on which picture should this leaf be? Also: which leaf should m0174 show?
    archivist book CNT14/3/7 --set years=1681-1717 pictures=310 pair=174:86v
A card holds what somebody noted. It helps to find a page and is no proof.
Exit 0: done. Exit 1: the card does not know it yet. Exit 2: not possible; the reason is printed.
Pure Python 3 standard library only. Zero network calls. Only --set changes something: books.json in the vault.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re
import shlex
import sys
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import acts_index as ai  # noqa: E402
import harness_io as hio  # noqa: E402
import sample_text as sx  # noqa: E402
import vault_lookup as vl  # noqa: E402

Page = tuple[str, int, str]
NEEDED_PAIRS = 3  # with fewer pairs nobody knows whether a picture shows one page or two
STEADY = 2  # pictures by which the rule of a book may shift from one pair to the next
WIDE = 6
FIELDS = {
    "years": "first and last year: years=1681-1717",
    "lost": "years that are missing in the book: lost=1690-1692",
    "pictures": "how many pictures it has: pictures=310, or pictures=5-310 when it begins on picture 5",
    "pair": "a picture and the leaf number that you saw in its corner: pair=174:86v, or pair=174:p.387 for a page number",
    "film": "the number of a film and what to add: film=7891234+118 when picture 1 of the book is picture 119 of the film",
    "also": "what the title of the book does not say: also=\"baptisms 1661-1669 on pictures 151-170\"",
    "index": "a public index that somebody made of this book: index=LINK",
    "note": "anything else: note=\"TEXT\"",
}
_REPLACED = {"years", "pictures", "note"}  # the others are added to what is there
_TITLES = {"years": "Years", "lost": "Lost years", "pictures": "Pictures", "pair": "Pairs of picture and leaf", "film": "Film", "also": "Also holds", "index": "Index", "note": "Note"}
_SPAN = re.compile(r"0*(\d{1,5})(?:\s*(?:-|–|to)\s*0*(\d{1,5}))?", re.IGNORECASE)
_PAIR = re.compile(r"(?:m|picture)?\s*0*(\d{1,5})\s*[:=]\s*(.+)", re.IGNORECASE)
_FILM = re.compile(r"(?:film)?\s*0*(\d{5,10})(?:\s*([+-])\s*(\d{1,5}))?", re.IGNORECASE)


# --------------------------------------------------------------------------------------
# Values
# --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Span:
    first: int
    last: int

    def __str__(self) -> str:
        return f"{self.first}-{self.last}" if self.first != self.last else str(self.first)

    @property
    def numbers(self) -> range:
        return range(self.first, self.last + 1)

    def meets(self, first: int, last: int) -> bool:
        return self.first <= last and first <= self.last


@dataclass(frozen=True)
class Pair:
    picture: int
    page: Page

    @property
    def written_page(self) -> str:
        kind, number, side = self.page
        return f"{'p.' if kind == 'page' else ''}{number}{side}"

    def __str__(self) -> str:
        return f"{self.picture}:{self.written_page}"


@dataclass(frozen=True)
class Film:
    number: int
    offset: int | None

    def __str__(self) -> str:
        return f"{self.number}{'' if self.offset is None else f'{self.offset:+d}'}"


def _years(text: str) -> Span:
    found = _SPAN.fullmatch(text)
    span = Span(int(found[1]), int(found[2] or found[1])) if found else Span(0, 0)
    if not 1300 <= span.first <= span.last <= date.today().year:
        raise ValueError(f"\"{text}\" is no span of years. Write the first and the last year, for example 1681-1717.")
    return span


def _pictures(text: str) -> Span:
    found = _SPAN.fullmatch(text)
    span = Span(int(found[1]) if found[2] else 1, int(found[2] or found[1])) if found else Span(0, 0)
    if not 1 <= span.first <= span.last:
        raise ValueError(f"\"{text}\" is no number of pictures. Write 310, or 5-310 when the book begins on picture 5.")
    return span


def _pair(text: str) -> Pair:
    found = _PAIR.fullmatch(text)
    pages = sorted(vl.page_names(f"f. {found[2]}" if found[2].isdigit() else found[2], bare=False), key=place) if found else []
    if not pages or any(kind == "image" for kind, *_ in pages) or place(pages[-1]) - place(pages[0]) > 1:
        raise ValueError(f"\"{text}\" is no pair of picture and leaf. Write the picture, a colon and the leaf, for example 174:86v, or 174:p.387 for a page number.")
    if pages[-1][0] == "leaf" and not pages[-1][2]:
        raise ValueError(f"\"{text}\" does not say which side of the leaf. The number stands in the corner of the front, so write {found[1]}:{pages[-1][1]}r. The back of the leaf is {pages[-1][1]}v.")
    return Pair(int(found[1]), pages[-1])


def _film(text: str) -> Film:
    if not (found := _FILM.fullmatch(text)):
        raise ValueError(f"\"{text}\" is no film. Write its number and what to add, for example 7891234+118 when picture 1 of the book is picture 119 of the film.")
    return Film(int(found[1]), int(found[2] + found[3]) if found[3] else None)


_READ = {"years": _years, "lost": _years, "pictures": _pictures, "pair": _pair, "film": _film, "also": str, "index": str, "note": str}


def place(page: Page) -> int:
    """Pages counted from the beginning of the book: 1r, 1v, 2r, 2v."""
    kind, number, side = page
    return 2 * number + (side == "v") if kind == "leaf" else number


def page_name(page: Page) -> str:
    """"picture 12", "leaf 24r", "page 387"."""
    kind, number, side = page
    return f"{'picture' if kind == 'image' else kind} {number}{side}"


# --------------------------------------------------------------------------------------
# On which picture is a leaf?
# --------------------------------------------------------------------------------------

def _on_double(page: Page) -> int:
    """The place among pictures that show two pages: 23v and 24r stand on one."""
    return (place(page) + 1) // 2 if page[0] == "leaf" else page[1] // 2


def _near(at: int, points: list[tuple[int, int]]) -> list[int]:
    """The offsets of the pairs on both sides. Beyond the last pair, those of the two nearest."""
    before, after = [offset for where, offset in points if where <= at], [offset for where, offset in points if where >= at]
    return [before[-1], after[0]] if before and after else before[-2:] or after[:2]


class Rule:
    """How the pictures and the pages of a book go together, from pairs that somebody saw. Pages are missing and pages are photographed twice, so it is a hint."""

    def __init__(self, pairs: list[Pair]) -> None:
        self.pairs = sorted(pairs, key=lambda pair: place(pair.page))
        ways = []
        for pages, count in ((1, place), (2, _on_double)):
            offsets = [pair.picture - count(pair.page) for pair in self.pairs]
            steady = sum(abs(b - a) <= STEADY for a, b in zip(offsets, offsets[1:]))
            ways.append((steady, min(offsets) - max(offsets), -pages, count, offsets))
        steady, _, pages, self._count, self._offsets = max(ways, key=lambda way: way[:3])
        self.pages, self.holds = -pages, steady > 0  # pages on one picture; does any rule fit at all?

    def pictures(self, page: Page) -> tuple[int, int]:
        """First and last picture on which this page should be."""
        sides = [page] if page[2] or page[0] != "leaf" else [(*page[:2], side) for side in "rv"]
        found = [at + offset for at in map(self._count, sides) for offset in _near(at, list(zip([self._count(pair.page) for pair in self.pairs], self._offsets)))]
        return min(found), max(found)

    def shown_on(self, picture: int) -> tuple[Page, Page]:
        """First and last page that this picture should show."""
        offsets = [offset for offset in _near(picture, sorted(zip([pair.picture for pair in self.pairs], self._offsets)))]
        first, last = picture - max(offsets), picture - min(offsets)
        leaves = self.pairs[0].page[0] == "leaf"
        if self.pages == 2:
            first, last = (2 * first - 1, 2 * last) if leaves else (2 * first, 2 * last + 1)
        return tuple(("leaf", at // 2, "rv"[at % 2]) if leaves else ("page", at, "") for at in (first, last))


# --------------------------------------------------------------------------------------
# Cards
# --------------------------------------------------------------------------------------

class Card:
    """What somebody noted about one book. A value that cannot be read is refused, with the name of the book."""

    def __init__(self, record: dict[str, Any]) -> None:
        self.record, self.code = record, " ".join(record["code"].split())
        try:
            values = {name: [_READ[name](str(text)) for text in _texts(record.get(name))] for name in FIELDS}
        except ValueError as exc:
            raise ValueError(f"The card of {self.code} in {vl.BOOKS_FILE} holds a wrong value. {exc}") from exc
        self.years: Span | None = next(iter(values["years"]), None)
        self.pictures: Span | None = next(iter(values["pictures"]), None)
        self.lost: list[Span] = values["lost"]
        self.pairs: list[Pair] = values["pair"]
        self.films: list[Film] = values["film"]
        self.also: list[str] = values["also"]
        self.indexes: list[str] = values["index"]

    def rule(self, kind: str = "") -> Rule | None:
        """The rule for leaf or page numbers. None while the card has too few pairs, or when they fit no rule."""
        kinds = [pair.page[0] for pair in self.pairs]
        pairs = [pair for pair in self.pairs if pair.page[0] == (kind or max(kinds, key=kinds.count))]
        rule = Rule(pairs) if len(pairs) >= NEEDED_PAIRS else None
        return rule if rule and rule.holds else None

    def on_pictures(self, page: Page) -> tuple[int, int] | None:
        """First and last picture on which this leaf should be. None when the pairs leave it open or put it outside the book."""
        rule = self.rule(page[0]) if page[0] != "image" else None
        first, last = rule.pictures(page) if rule else (0, 0)
        inside = self.pictures.meets(first, last) if self.pictures else last > 0
        return (max(first, 1), last) if rule and inside and last - first <= WIDE else None

    def where(self, page: Page) -> tuple[bool, str]:
        """(does the card know it, a hint in words): on which picture this leaf should be, or which leaf this picture should show."""
        pairs = [pair for pair in self.pairs if page[0] in ("image", pair.page[0])]
        if len(pairs) < NEEDED_PAIRS:
            return False, ""
        if not (rule := self.rule("" if page[0] == "image" else page[0])):
            return False, f"The pairs of picture and leaf on the card of {self.code} fit no rule ({', '.join(map(str, pairs))}). Read the numbers in the corners again."
        end = f"That is worked out from {len(rule.pairs)} pairs of picture and {rule.pairs[0].page[0]}. It is only a hint: read the number in the corner"
        if page[0] == "image":
            first, last = rule.shown_on(page[1])
            told = f"{page_name(first)}{'' if first == last else f' and {page_name(last)}' if place(last) - place(first) == 1 else f' to {page_name(last)}'}"
            return first[1] > 0, f"Picture {page[1]} should show {told}. {end}." if first[1] > 0 else ""
        if found := self.on_pictures(page):
            return True, f"{page_name(page).capitalize()} should be on picture {found[0]}{'' if found[0] == found[1] else f' to {found[1]}'}. {end}."
        first, last = rule.pictures(page)
        if last - first > WIDE:
            return False, f"The pairs of {self.code} do not agree near {page_name(page)}: it may be on any picture from {first} to {last}. Read the corners again ({', '.join(map(str, rule.pairs))}), or note a pair near this {page[0]}."
        return False, f"By the pairs {page_name(page)} is outside this book. Is it the right one?"

    def odd_pair(self) -> str:
        """The first pair that does not fit the others, with what they say about it."""
        for pair in self.pairs:
            others = [other for other in self.pairs if other is not pair and other.page[0] == pair.page[0]]
            if len(others) >= NEEDED_PAIRS - 1 and (rule := Rule(others)).holds:
                first, last = rule.pictures(pair.page)
                if not first - WIDE <= pair.picture <= last + WIDE:
                    return f"The pair {pair} does not fit the others. By them {page_name(pair.page)} should be near picture {first}. Read the number in the corner again."
        return ""

    def shown(self) -> list[str]:
        """The card as lines."""
        lines = [self.code]
        for name, title in _TITLES.items():
            if texts := _texts(self.record.get(name)):
                more = f". {NEEDED_PAIRS - len(texts)} more and the program works out where a leaf is" if name == "pair" and len(texts) < NEEDED_PAIRS else ""
                lines.append(f"- {title}: {'; '.join(texts) if name in ('also', 'index') else ', '.join(texts)}{more}")
        return lines


def _texts(value: Any) -> list[str]:
    values = value if isinstance(value, list) else [value]
    return [" ".join(str(one).split()) for one in values if one not in (None, "")]


def cards_path(vault: Path) -> Path:
    return vault / vl.BOOKS_FILE


def _records(vault: Path) -> dict[str, Any]:
    return hio.read_records(cards_path(vault), "books", "code") or {"schema_version": 1, "books": []}


def all_cards(vault: Path) -> list[Card]:
    return [Card(record) for record in _records(vault)["books"]]


def card_of(vault: Path, code: str) -> Card | None:
    """The card of exactly this book, in any spelling of its code."""
    return next((Card(record) for record in _records(vault)["books"] if vl.same_book(record["code"], code)), None)


def years_of(vault: Path, code: str) -> tuple[int, int] | None:
    """First and last year of a book, when its card knows them."""
    card = card_of(vault, code)
    return (card.years.first, card.years.last) if card and card.years else None


def change(vault: Path, code: str, values: list[tuple[str, str]]) -> Card:
    """Note values on the card of a book. An empty value clears the field."""
    with hio.file_lock(cards_path(vault)):
        data = _records(vault)
        record = next((one for one in data["books"] if vl.same_book(one["code"], code)), None)
        if record is None:
            record = {"code": " ".join(code.split())}
            data["books"].append(record)
        for name, text in values:
            _put(record, name, text)
        card = Card(record)
        hio.write_json_atomic(cards_path(vault), data, allow_shrink=True)
    return card


def _put(record: dict[str, Any], name: str, text: str) -> None:
    if not text:
        record.pop(name, None)
        return
    new = [_READ[name](part.strip()) for part in (text.split(",") if name in ("lost", "pair") else [text]) if part.strip()]
    if name in _REPLACED:
        record[name] = str(new[0])
        return
    old = [_READ[name](one) for one in _texts(record.get(name))]
    kept = [one for one in old if all(_key(one) != _key(other) for other in new)]
    record[name] = [str(one) for one in (sorted(kept + new, key=_key) if name in ("lost", "pair") else kept + new)]


def _key(value: Any) -> Any:
    """What makes two values the same entry: a second leaf for the same picture corrects the first."""
    return value.picture if isinstance(value, Pair) else value.number if isinstance(value, Film) else (value.first, value.last) if isinstance(value, Span) else value


# --------------------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------------------

def _values(given: list[str], code: str) -> list[tuple[str, str]]:
    """NAME=VALUE pairs. A plural or a singular of a name is understood."""
    out = []
    for one in given:
        name, sign, text = one.partition("=")
        field = next((field for field in FIELDS if field.rstrip("s") == name.strip().lower().rstrip("s")), "")
        if not (sign and field):
            wrong = f"\"{name.strip()}\" is no field of a card" if sign else f"\"{one}\" has no \"=\""
            raise ValueError(f"{wrong}. Write NAME=VALUE, for example: archivist book {shlex.quote(code)} --set years=1681-1717 pictures=310\nThe fields:\n{_fields()}")
        out.append((field, " ".join(text.split())))
    return out


def _fields() -> str:
    return "\n".join(f"- {name}: {text}" for name, text in FIELDS.items())


def _all(vault: Path, option: str) -> tuple[int, list[str], list[Card]]:
    cards = all_cards(vault)
    lines = []
    for card in cards:
        told = [str(card.years) if card.years else "years not noted", hio.count(card.pictures.last - card.pictures.first + 1, "picture") if card.pictures else "number of pictures not noted", hio.count(len(card.pairs), "pair")]
        lines.append(f"- {card.code}: {', '.join(told)}")
    if not cards:
        return 1, [f"No book has a card yet. Make one with what you know: archivist book CODE --set years=FIRST-LAST pictures=NUMBER{option}"], cards
    return 0, [f"{hio.count(len(cards), 'book has', 'books have')} a card:", *lines, f"See one: archivist book CODE{option}"], cards


def _one(vault: Path, code: str, page: str, option: str) -> tuple[int, list[str], list[Card]]:
    card, quoted = card_of(vault, code), shlex.quote(code)
    asked = sorted(vl.page_names(page))
    if page and len(asked) != 1:
        raise ValueError(f"\"{page}\" is not one page. Write one leaf (f. 86v), one page (p. 387) or one picture (m0174).")
    if not card:
        return 1, [f"{code} has no card yet. Note what you know: archivist book {quoted} --set years=FIRST-LAST pictures=NUMBER{option}", "The fields:", _fields()], []
    if not page:
        lists = [f"- List of acts: {acts.name}, {hio.count(len(acts.acts), 'act')}" for acts in ai.lists_for(vault, card.code)]
        missing = {name: value for name, value in (("years", "FIRST-LAST"), ("pictures", "NUMBER")) if not card.record.get(name)}
        more = [f"Not noted yet: {' and '.join(missing)}. When you know it: archivist book {quoted} --set {' '.join(map('='.join, missing.items()))}{option}"] if missing else []
        return 0, [*card.shown(), *lists, *more], [card]
    known, told = card.where(asked[0])
    if told:
        picture = asked[0][1] if asked[0][0] == "image" else card.on_pictures(asked[0])[0] if known else 0
        return 0 if known else 1, [told, *([f"Is it saved? archivist held {quoted} m{picture:04d}{option}"] if known else [])], [card]
    kind, form = ("page", "p.NUMBER") if asked[0][0] == "page" else ("leaf", "LEAF")
    return 1, [
        f"The card of {card.code} cannot say it yet. It needs {NEEDED_PAIRS} pairs of picture and {kind} that fit together, and has {len(card.pairs)}. "
        f"Open a picture, read the number in the corner and note it: archivist book {quoted} --set pair=PICTURE:{form}{option}",
    ], [card]


def answer(vault: Path, code: str = "", page: str = "", values: list[str] | tuple[str, ...] = ()) -> tuple[int, dict[str, Any]]:
    """The card of a book, or all cards. With values such as "years=1681-1717" they are noted first."""
    vault = hio.require_vault(vault)
    option = vl.vault_option(vault)
    if values:
        if sx.sample_in("code", code) or not vl.Register(code).named_in(code):
            raise ValueError(f"\"{code}\" is no name for a book. Write it before the values, for example: archivist book CNT14/3/7 --set years=1681-1717{option}")
        odd = change(vault, code, _values(list(values), code)).odd_pair()
        known, lines, cards = _one(vault, code, page, option)
        lines += [odd] if odd else []
    else:
        known, lines, cards = _one(vault, code, page, option) if code else _all(vault, option)
    return known, {"answer": lines, "cards": [card.record for card in cards]}


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    p = hio.Parser(
        prog="archivist book", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=f"Fields for --set:\n{_fields()}\nAn empty value clears a field: --set pair=",
        description="The card of a register: years, lost years, pictures, which leaf is on which picture, film, what else it holds, public index.\nAdd --vault FOLDER when the vault is not ./vault.")
    p.add_argument("code", nargs="?", default="", metavar="CODE", help="Shelf code or name of the book. Without it, all books that have a card.")
    p.add_argument("page", nargs="?", default="", metavar="PAGE", help="f. 86v, p. 387 or m0174: where should this page be, or what should this picture show?")
    p.add_argument("--set", nargs="+", action="extend", default=[], metavar="NAME=VALUE", help="Note values on the card, for example years=1681-1717 pictures=310 pair=174:86v.")
    p.add_argument("--json", action="store_true", help="Print JSON.")
    vault_raw, rest = hio.extract_vault_arg(argv)
    args = p.parse_args(rest)
    code, found = answer(Path(vault_raw), args.code, args.page, args.set)
    print(json.dumps(found, indent=2, ensure_ascii=False) if args.json else "\n".join(found["answer"]))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
