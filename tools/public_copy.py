#!/usr/bin/env python3
"""Compares a public copy with the private tree it was made from: who is the same person, and who has lost parents or partners on the way.

A program that leaves out everybody without a date also leaves out the parents whom a wedding act names. Every total looks right afterwards.
It also finds public notes that speak of somebody "who is shown here" although the copy leaves that person out, and the other way round.
`archivist before publish` uses it. Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import re
import sys
from typing import Iterable

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import tree_rules as tr  # noqa: E402

_KIN = {"father": "father", "mother": "mother", "parents": "parents?", "husband": "husband", "wife": "wife", "children": "child(?:ren)?|sons?|daughters?"}
_ANY_KIN = "|".join(_KIN.values())
_NAME = r"(?!(?:The|This|That|So|But|And|His|Her|Their|An?|If|Only)\b)[A-ZÀ-ÖØ-Þ][\w'’-]+(?:(?: (?:de|d[aeo]s?|e))* [A-ZÀ-ÖØ-Þ][\w'’-]+)+"
_HERE = r"(?:shown|listed|linked) (?:here|in this (?:tree|copy)|on this (?:card|page))\b"
_SHOWN = re.compile(rf"(?:\b({_NAME}),? |(?<!\b[Nn]o )\b(?i:({_ANY_KIN})) )(?:who )?(?:(?:is|are) )?{_HERE}")
_NOT_SHOWN = re.compile(rf"\b(?:((?i:no) (?i:{_ANY_KIN})|(?i:none|nobody)) (?:(?:is|are) )?|(?:is|are)(?: not|n[’']t) ){_HERE}")


def same_people(private: gm.Tree, copy: gm.Tree) -> dict[str, list[str]]:
    """Private ID -> the cards in the copy that can be this person: one name, and one ID or the most dated facts in common. A copy often has other record numbers."""
    by_fact: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for person in copy.people.values():
        for fact in _dated(person):
            by_fact[fact].append(person.id)
    out = {}
    for pid, person in private.people.items():
        other = copy.people.get(pid)
        if other is not None and other.key.full == person.key.full:
            out[pid] = [pid]
        elif shared := Counter(xref for fact in _dated(person) for xref in by_fact.get(fact, ())):
            out[pid] = [xref for xref, number in shared.items() if number == max(shared.values())]
    return out


def born_and_baptized_on_one_day(private: tr.Facts, copy: tr.Facts) -> set[str]:
    """People of the copy of whom a note or a source in the private tree says that the two were on one day. Such notes often stay at home."""
    people = private.tree.people
    return {other for pid, others in same_people(private.tree, copy.tree).items() if private.says_born_that_day(people[pid]) for other in others}


def _dated(person: gm.Person) -> set[tuple[str, str, str]]:
    return {(event.tag, " ".join(event.date.raw.upper().split()), person.key.full) for event in person.events if event.date and event.date.known}


def relatives_left_out(private: tr.Facts, copy: tr.Facts) -> dict[str, dict[str, list[str]]]:
    """"parents" and "partners" -> {ID in the copy: names in the private tree} for people who have such relatives there and none at all in the copy.

    Relatives who may be living do not count, because they have to be missing. Those without a name do not count either.
    """
    lost: dict[str, dict[str, list[str]]] = {"parents": {}, "partners": {}}
    for pid, others in same_people(private.tree, copy.tree).items():
        if pid in private.living or any(other in copy.living for other in others):
            continue
        for kind, there, here in (("parents", private.homes, copy.homes), ("partners", private.marriages, copy.marriages)):
            names = [name for p in _couple(private, there[pid], pid) if private.tree.people[p].key.full and (name := private.name(p))]
            if names and not any(_couple(copy, here[other], other) for other in others):
                lost[kind][others[0]] = names
    return lost


def _couple(facts: tr.Facts, families: Iterable[gm.Family], but: str) -> list[str]:
    return list(dict.fromkeys(p for family in families for p in family.spouses if p != but and p in facts.tree.people))


def notes_that_do_not_fit(facts: tr.Facts) -> dict[str, str]:
    """ID -> a sentence that says who is, or is not, "shown here", although the file shows something else."""
    out = {}
    for owner in (*facts.tree.people.values(), *facts.tree.families.values()):
        texts = [text for text in owner.texts if re.search(_HERE, text)]
        if texts and not any(pid in facts.living for pid in ((owner.id,) if isinstance(owner, gm.Person) else owner.spouses)):
            kin = _kin(facts, owner)
            if wrong := next(filter(None, (_wrong_sentence(facts, kin, text) for text in texts)), ""):
                out[owner.id] = wrong
    return out


def _kin(facts: tr.Facts, owner: gm.Person | gm.Family) -> dict[str, list[str]]:
    """The relatives on a card, by the words of _KIN. In a note on a couple, "the father" is the husband."""
    if isinstance(owner, gm.Family):
        above = [p for pid in owner.spouses for p in _couple(facts, facts.homes[pid], pid)]
        return {"father": owner.husbands, "mother": owner.wives, "parents": above, "husband": owner.husbands, "wife": owner.wives, "children": owner.children, "self": owner.spouses}
    homes, marriages = facts.homes[owner.id], facts.marriages[owner.id]
    partners = _couple(facts, marriages, owner.id)
    return {
        "father": [p for family in homes for p in family.husbands], "mother": [p for family in homes for p in family.wives], "parents": _couple(facts, homes, owner.id),
        "husband": partners, "wife": partners, "children": [c for family in marriages for c in family.children], "self": [owner.id],
    }


def _wrong_sentence(facts: tr.Facts, kin: dict[str, list[str]], text: str) -> str:
    for match in sorted([*_SHOWN.finditer(text), *_NOT_SHOWN.finditer(text)], key=re.Match.start):
        sentence = _sentence(text, match)
        if sentence.startswith("About "):  # "About Tomé Papoila: his parents are not shown here" speaks of another card
            continue
        if match.re is _SHOWN:
            wrong = not (_named(facts, match[1], [p for group in kin.values() for p in group]) if match[1] else kin[_kind(match[2])])
        else:
            before = text[max(0, match.start() - 300):match.end()]
            words = re.findall(rf"\b(?i:{_ANY_KIN})\b", before)
            there = kin[_kind(words[-1])] if words else []
            names = [] if match[1] else re.findall(_NAME, before)
            wrong = any(_named(facts, name, there) for name in names) if names else bool(there)
        if wrong:
            return sentence
    return ""


def _kind(word: str) -> str:
    return next(kind for kind, words in _KIN.items() if re.fullmatch(words, word, re.IGNORECASE))


def _named(facts: tr.Facts, name: str, people: Iterable[str]) -> bool:
    """Is one of these people called so? "Rosa Melro" is also Rosa Maria Melro."""
    key = gm.name_key(name)
    others = [facts.tree.people[pid].key for pid in people if pid in facts.tree.people]
    return any(gm.same_first_name(key, other) and {*key.rest} & {*other.rest} for other in others)


def _sentence(text: str, match: re.Match[str]) -> str:
    start = max(text.rfind(end, 0, match.start()) for end in (". ", "\n", "; ")) + 1
    return hio.Excerpt(hio.clean_excerpt(text[start:match.end() + 60], 200, ""), text[start:match.end() + 140])
