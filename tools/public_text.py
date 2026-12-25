#!/usr/bin/env python3
"""Find text that must not be published: local paths, e-mail addresses, phone numbers, DNA data and internal record numbers.

Used by `archivist before publish`, by the lessons file and by the tests. A private list of names of living
relatives belongs in the vault (`living_shield_patterns.json`), never in this repository:
    {"forbidden_patterns": ["Some Name"], "allowed_patterns": ["a harmless match"]}
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import sys
from typing import Any, Iterator

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import harness_io as hio  # noqa: E402

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(
    r"(?:\+\d{1,3}[-.\s]?)?\(?\b\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b(?!-\d)"  # 555 123 4567, not the book number 978-972-8567-12-3
    r"|(?<![\w+/.-])\+[1-9](?:[\s.\-()]{0,2}\d){7,14}\b"  # +351 and 8 to 15 digits in groups of any size
    r"|(?<![\w+/.-])00[1-9]\d{0,2}(?:[\s.\-]?\(0\))?(?:[\s.\-]?[1-9]\d{0,8}(?!\d)){1,6}"  # 00351 912 345 678, not the pictures 0012 0013
)
_PHONE_DIGITS = 9  # fewer are a picture number or a year
_FILM_BEFORE = re.compile(r"\b(?:(?:micro)?film(?:s|e|es)?|DGS|image group|rolo)\b[\s:#]*(?:(?:no|nr|number)\b\.?|n\.?[ºo°])?[\s:#]*$", re.IGNORECASE)  # FamilySearch film 008185753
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

_BIRTH_IN_TEXT = re.compile(
    r"(?:\b(?:born|birth|bapti[sz]ed|nascid[oa]s?|nasceu|nascimento|bati[sz]ad[oa]s?|bapti[sz]ad[oa]s?|naci[oó]|nacid[oa]s?|née?)\b|\bb\.)"
    r"(?:(?!\b\d{4}\b)[^.;\n]){0,40}?\b((?:19|20)\d{2})\b",  # the first year after the word
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Leak:
    kind: str
    found: str
    where: str = ""


def leaks(text: str, *, where: str = "", patterns: "PrivatePatterns | None" = None) -> Iterator[Leak]:
    """Every place in `text` that should not be public."""
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            if pattern is PHONE_RE and (sum(c.isdigit() for c in match[0]) < _PHONE_DIGITS or _is_film_number(text, match)):
                continue
            if not (patterns and patterns.allows(match[0])):
                yield Leak(kind, match[0], where)
    if patterns:
        # The matched text is a private name. Say which rule hit, never the name itself.
        yield from (Leak("private pattern", f"rule {number}", where) for number in patterns.hits(text))


def _is_film_number(text: str, match: re.Match[str]) -> bool:
    """A run of digits right after the word film or DGS."""
    return match[0].isdigit() and bool(_FILM_BEFORE.search(text[max(0, match.start() - 30):match.start()]))


def holes(text: str) -> list[str]:
    """Pieces of sentences from which a name was removed."""
    return [text[max(0, m.start() - 20):m.end() + 20].replace("\n", " ").strip() for m in _HOLE.finditer(text)]


def births_since(text: str, year: int) -> list[str]:
    """Years of birth in running text, from `year` on. Such a person may be living."""
    return [m[1] for m in _BIRTH_IN_TEXT.finditer(text) if int(m[1]) >= year]


class PrivatePatterns:
    """The private list of a vault: names of living relatives, addresses, account names."""

    def __init__(self, forbidden: list[str], allowed: list[str]) -> None:
        self.forbidden = [_compiled(p) for p in forbidden]
        self.allowed = [_compiled(p) for p in allowed]

    def allows(self, text: str) -> bool:
        return any(p.search(text) for p in self.allowed)

    def hits(self, text: str) -> list[int]:
        return [number for number, p in enumerate(self.forbidden, 1) if p.search(text)]


def _compiled(pattern: str) -> re.Pattern[str]:
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise ValueError(f"A pattern in {PRIVATE_PATTERNS_FILE} is not a valid regular expression: {exc}") from exc


def read_private_patterns(path: Path) -> PrivatePatterns | None:
    """None when the vault has no private list. A broken list is an error, never an empty list."""
    data: Any = hio.read_json(path)
    if data is None:
        return None
    lists = [data.get(k, []) if isinstance(data, dict) else None for k in ("forbidden_patterns", "allowed_patterns")]
    if not all(isinstance(x, list) and all(isinstance(p, str) and p.strip() for p in x) for x in lists):
        raise ValueError(f"{path} needs the lists forbidden_patterns and allowed_patterns, each with non-empty text.")
    return PrivatePatterns(*lists)
