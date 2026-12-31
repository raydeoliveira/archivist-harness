#!/usr/bin/env python3
"""What does an old empty search prove? Only something about the names and the years that it was made for.

`archivist before search` uses this to see which lines of the list answer the present question, and `archivist before write`
to find the lines that looked for a name which is now being corrected.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from pathlib import Path
import re
import sys
from typing import Iterable

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import vault_lookup as vl  # noqa: E402

_CAPITAL = r"[A-ZÀ-ÖØ-Þ][\w.'’-]*"
_NAMES = rf"((?:{_CAPITAL}|d[aeo]s?|e|and|or|[,&\s])+)"
# "not found, for Rosa Papoila": the row that `before search` prints ends like this. "for Vila Nova" may be a place, so "for" alone is not enough.
_LOOKED_FOR = re.compile(rf"(?:(?:[,;(]|\bfound|\bnothing|\bnobody|\bsearch(?:ed)?|\blook(?:ed)?)\s*\bfor|\bcalled|\bnamed)\s+(?={_CAPITAL}){_NAMES}")
_FIELD = re.compile(r'"(?:\w*(?:person|people|names?|targets?|looked_for|searched_for)\w*)": ("[^"]*"|\[[^\]]*\])')
_RANGE = re.compile(r"(?<![\d-])(1[3-9]\d\d|20[0-4]\d)\s?[-–]\s?(1[3-9]\d\d|20[0-4]\d)(?![\d-])")
_RECORD = re.compile(r"@(\w+)@|\b([IF]\d{2,})\b")


def names_in(text: str) -> list[str]:
    """The people that a line says it looked for. Empty when it does not say."""
    parts = [m[1] for m in _LOOKED_FOR.finditer(text)] + re.findall(r'"([^"]*)"', " ".join(_FIELD.findall(text)))
    names = (re.sub(r"[(/|].*", "", _RECORD.sub(" ", name)).strip(" .,;") for part in parts for name in re.split(r",|&|\band\b|\bor\b|\be\b", part))
    return list(dict.fromkeys(name for name in names if gm.name_key(name).words))


def says_name(text: str, name: str) -> bool:
    """Every word of the name stands in the text, in any spelling."""
    words = {gm.fold_word(w) for w in re.findall(r"[^\W\d_]+\.?", text)}
    return bool(gm.name_key(name).words) and set(gm.name_key(name).words) <= words


def made_for_others(text: str, people: Iterable[str]) -> list[str]:
    """The names in a line that looked only for other people. Empty when it may have looked for one of yours, or does not say."""
    names = names_in(text)
    yours = [set(gm.name_key(person).words) for person in people]
    theirs = [set(gm.name_key(name).words) for name in names]
    if any(says_name(text, person) for person in people) or any(a <= b or b <= a for a in yours for b in theirs):
        return []
    return names


def years_left(text: str, years: tuple[int, int]) -> str:
    """The part of `years` that a line does not cover, such as "1706-1710"."""
    if not (found := _RANGE.search(text)):
        return ""
    first, last = int(found[1]), int(found[2])
    left = [(years[0], min(years[1], first - 1)), (max(years[0], last + 1), years[1])]
    return " and ".join(str(a) if a == b else f"{a}-{b}" for a, b in left if a <= b)


def corrected_names(old: gm.Tree, new: gm.Tree) -> dict[str, tuple[str, str]]:
    """ID -> (old name, new name) for people whose first name or last surname is another one now. A new spelling is no other name."""
    out = {}
    for pid, person in old.people.items():
        before, after = person.key, new.people[pid].key if pid in new.people else person.key
        if before.usable and after.words and (before.first, before.words[-1]) != (after.first, after.words[-1]):
            out[pid] = (person.name, new.people[pid].name)
    return out


def looked_for_the_old_name(entries: Iterable[vl.Entry], corrected: dict[str, tuple[str, str]], new: gm.Tree) -> list[tuple[vl.Entry, str]]:
    """(line, ID) for every empty search that used the old name or the record number, and not the new name.

    When somebody else in the tree still has the old name, only the record number tells who was meant.
    """
    names = {pid: tuple(f" {' '.join(gm.name_key(name).words)} " for name in both) for pid, both in corrected.items()}
    still_used = {person.key.full for person in new.people.values()}
    unclear = {pid for pid, (before, _) in corrected.items() if gm.name_key(before).full in still_used}
    out = []
    for entry in entries:
        records = {f"@{a or b}@" for a, b in _RECORD.findall(entry.text)}
        said = _in_a_row(entry.text)
        for pid, (before, after) in names.items():
            if (pid in records or not records and pid not in unclear and before in said) and after not in said:
                out.append((entry, pid))
    return out


def _in_a_row(text: str) -> str:
    """All words in their comparison form, without "de" and "da", so that a whole name can be found in it."""
    folded = (gm.fold_word(word) for word in re.findall(r"[^\W\d_]+\.?", text))
    return f" {' '.join(word for word in folded if word not in gm.PARTICLES)} "
