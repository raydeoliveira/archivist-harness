#!/usr/bin/env python3
"""Find text that must not be published: local paths, e-mail addresses, phone numbers, DNA data and internal record numbers.

Used by `archivist before publish`, by the lessons file and by the tests. A private list of names of living
relatives belongs in the vault (`living_shield_patterns.json`), never in this repository:
    {"forbidden_patterns": ["Some Name"], "allowed_patterns": ["a harmless match"]}
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
import html
from pathlib import Path
import re
import sys
from typing import Any, Iterator
import unicodedata

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import harness_io as hio  # noqa: E402

EMAIL_RE = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(
    r"(?:\+\d{1,3}[-.\s]?)?\(?\b\d{3}(?:\)[-.\s]?|[-.\s])\d{3}[-.\s]\d{4}\b(?!-\d)"  # 555 123 4567, not the book number 978-972-8567-12-3
    r"|(?<![\w+/.-])(?:\+|00(?:(?<![:,]00)[\s.\-])?)[1-9](?:[\s.\-()]{0,2}\d){7,14}\b"  # after + or 00 at least 8 digits, so the film 008123401 is none
    r"|\b(?i:tel|telef\w*|telem[oó]vel|telephone|phone|mobile|fax|whatsapp)\b[^\d\n]{0,20}?\(?\d(?:[ .\-()]{0,2}\d){7,13}\b"  # tel. 912 345 678
)
_PHONE_DIGITS = 9  # fewer, without the word telephone, are a picture number or a year
_YEAR = re.compile(r"1[3-9]\d\d|20[0-4]\d")
_FILM_BEFORE = re.compile(  # films 008123401 12-40 and
    r"\b(?:(?:micro)?film(?:s|e|es)?|DGS|image group|rolo|FamilySearch)\b(?:[\s\d.,:;#()/&+ºo°–-]|\b(?:and|e|or|ou|y|numbers?|no|nr|n|images?|imagens?|pictures?)\b)*$", re.IGNORECASE,
)
PRIVATE_PATTERNS_FILE = "living_shield_patterns.json"

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("e-mail address", EMAIL_RE),
    ("phone number", PHONE_RE),
    ("local path", re.compile(
        r"file://\S+|(?<![\w/])/(?:Users|home|Volumes|private|tmp|mnt|media)/[^\s\"')\]]+|\b[A-Z]:\\[^\s\"')\]]+|(?<!\w)~/[\w.-]+/[^\s\"')\]]*"
        r"|\b(?:CloudStorage|OneDrive|iCloud Drive|My Drive)/[^\s\"')\]]*"
    )),
    ("DNA data", re.compile(r"(?<![<>≥≤~])(?<![<>≥≤~] )\b\d{1,4}(?:[.,]\d+)?\s?cM\b|(?i:\bcentimorgans?\b|\b(?:kit|gedmatch)\b[^\n.]{0,20}?\b[a-z]{1,2}\d{6,7}\b)")),
    ("record number of a tree file", re.compile(r"@[A-Z]{1,4}\d+@")),
    ("task or change number", re.compile(r"\b(?:T|CHG)-\d{8}T\d{6}Z?(?:-[\w-]+)?")),
    ("internal list number", re.compile(r"\b(?:SPAN|CLAIM|NB|EX|CHG|TASK)-[A-Z0-9][A-Z0-9-]*\b|\b[CIPS]\d{4,7}\b|\bFH\d{3}\b")),
)
# A name was cut out and the sentence was left standing: "Wife of and daughter of across seven records".
_HOLE = re.compile(
    r"\b(?:son|daughter|wife|husband|widow|widower|child|mother|father|filh[oa]|mulher|marido|vi[uú]v[oa]|m[aã]e|pai) (?:of|de|do|da)"
    r"(?: (?:and|or|e|ou|of|across|with|com|in|em|on|at)\b|\s*[,.;:)]|\s*$)",
    re.IGNORECASE | re.MULTILINE,
)
# A remark beside the place: "Vila Nova, mas moradora no Moinho" (but living at the mill). "mas de" is a farm in the south of France.
_REMARK = re.compile(
    r"\b(?:morador(?:a|as|es)?|mora(?:va|vam)|fo(?:i|ram)|casou|nasceu|faleceu|expost[oa]|ficha\d*|vecin[oa]s?|residentes?|demeurant|wohnhaft"
    r"|but|living|lived|moved|went|married|unknown|probably|perhaps)\b|(?-i:\bmas (?!d))|[?=]|-{2,}|\.{3}",
    re.IGNORECASE,
)

_BIRTH_IN_TEXT = re.compile(
    r"(?:\b(?:born|birth|bapti[sz]ed|nascid[oa]s?|nasceu|nascimento|bati[sz]ad[oa]s?|bapti[sz]ad[oa]s?|naci[oó]|nacid[oa]s?|née?)\b|\bb\.)"
    r"(?:(?!\b\d{4}\b)[^.;\n]){0,40}?\b((?:19|20)\d{2})\b",  # the first year after the word
    re.IGNORECASE,
)


# These words are no secret. An address, a telephone number or a path is one, so an answer only says where it stands.
_NO_SECRET = frozenset({"record number of a tree file", "task or change number", "internal list number", "private pattern"})


@dataclass(frozen=True, slots=True)
class Leak:
    kind: str
    found: str
    where: str = ""

    @property
    def shown(self) -> str:
        """For an answer, because answers get shared."""
        return f"{self.where}: {self.found}".strip(": ") if self.kind in _NO_SECRET else self.where


def _line_ends(text: str) -> list[int]:
    return [match.start() for match in re.finditer("\n", text)]


def _line(ends: list[int], at: int) -> str:
    return f"line {bisect_left(ends, at) + 1}"


def leaks(text: str, *, where: str = "", patterns: "PrivatePatterns | None" = None) -> Iterator[Leak]:
    """Every place in `text` that should not be public. Without `where` the place is the line."""
    text = html.unescape(text)  # a web page writes &nbsp; in a telephone number and &ccedil; in a name
    ends = [] if where else _line_ends(text)
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            if pattern is PHONE_RE and not _is_phone_number(text, match):
                continue
            if not (patterns and patterns.allows(match[0])):
                yield Leak(kind, match[0], where or _line(ends, match.start()))
    if patterns:
        # The matched text is a private name. Say which rule hit, never the name itself.
        yield from (Leak("private pattern", f"rule {number}", where) for number in patterns.hits(text))


def _is_phone_number(text: str, match: re.Match[str]) -> bool:
    """Not pictures (0012 0013), a picture and its years (0012 1722-1730), or a film and its pictures (film 008123401 12-40)."""
    first, *rest = groups = re.findall(r"\d+", match[0])
    short = sum(map(len, rest)) < _PHONE_DIGITS
    if first.startswith("00") and rest and rest[0].startswith("0") and len(rest[0]) == len(first) and (short or len({*map(len, groups)}) == 1):
        return False
    if all(_YEAR.fullmatch(group) for group in (rest if re.fullmatch(r"00\d\d", first) else groups)):
        return False
    if short and re.fullmatch(r"00\d{7}", first) and _FILM_BEFORE.search(text[max(0, match.start() - 120):match.start()]):
        return False
    return sum(map(len, groups)) >= _PHONE_DIGITS or match[0][0].isalpha()


def holes(text: str, *, where: str = "", patterns: "PrivatePatterns | None" = None) -> list[str]:
    """The places where a name was removed from a sentence, each with the words that are left: "wife of and". The words around them may name somebody."""
    found = [m for m in _HOLE.finditer(text) if not (patterns and patterns.allows(" ".join(text[max(0, m.start() - 20):m.end() + 20].split())))]
    ends = _line_ends(text) if found and not where else []
    return [f'{where or _line(ends, m.start())}: "{" ".join(m[0].split())}"' for m in found]


def remark_in_place(place: str) -> bool:
    """True when the field for a place says more than the place."""
    return bool(_REMARK.search(place))


def births_since(text: str, year: int, *, where: str = "") -> list[str]:
    """The places that speak of a birth in this year or later. Such a person may be living, so the year itself is left out."""
    found = [m.start(1) for m in _BIRTH_IN_TEXT.finditer(text) if int(m[1]) >= year]
    ends = _line_ends(text) if found and not where else []
    return [where or _line(ends, at) for at in found]


class PrivatePatterns:
    """The private list of a vault: names of living relatives, addresses, account names."""

    def __init__(self, forbidden: list[str], allowed: list[str]) -> None:
        self.forbidden = [_compiled(p) for p in forbidden]
        self.allowed = [_compiled(p) for p in allowed]

    def allows(self, text: str) -> bool:
        forms = {text, as_read(text)}
        return any(p.search(form) for p in self.allowed for form in forms)

    def hits(self, text: str) -> list[int]:
        forms = {text, as_read(text)}
        return [number for number, p in enumerate(self.forbidden, 1) if any(p.search(form) for form in forms)]


def as_read(text: str) -> str:
    """The text as a reader sees it. A name can stand on two lines, as `Graça /Cotovia/`, between HTML tags, or with ç as two characters."""
    text = re.sub(r"<[^<>]*>|(?<!\w)/|/(?!\w)", " ", html.unescape(html.unescape(text)))
    return " ".join(unicodedata.normalize("NFC", text).split())


def _compiled(pattern: str) -> re.Pattern[str]:
    try:
        return re.compile(unicodedata.normalize("NFC", pattern), re.IGNORECASE)
    except re.error as exc:
        raise ValueError(f"A pattern in {PRIVATE_PATTERNS_FILE} is not a valid regular expression: {exc}") from exc


def read_private_patterns(path: Path) -> PrivatePatterns | None:
    """None when the vault has no private list. A broken list is an error, never an empty list."""
    data: Any = hio.read_json(path)
    if data is None:
        return None
    lists = [data.get("forbidden_patterns"), data.get("allowed_patterns", [])] if isinstance(data, dict) else [None]
    if not all(isinstance(x, list) and all(isinstance(p, str) and p.strip() for p in x) for x in lists):
        raise ValueError(f"{path} needs the lists forbidden_patterns and allowed_patterns, each with non-empty text.")
    return PrivatePatterns(*lists)
