#!/usr/bin/env python3
"""Does a date stand on a card, or come back to it, that the notes gave up? For example "Rosa was born on 3 May 1700, not 4 May 1700".

`archivist before write` asks when a correction goes back to such a date. Otherwise two people change it back and forth, and
the reason gets lost. `archivist tree-check` names the cards on which only the note was corrected, and the date never was.
`archivist before publish` names those that a public copy would show.
A date is given up only when the words right beside it say so: "not", "instead of", "the old date", "was wrong", "is that of
another child", "no entry on". Names are not compared: in our own tree no note gave up a name in such words.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import sys
from typing import Iterator

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import same_facts as sf  # noqa: E402
import tree_rules as tr  # noqa: E402

WIDTH = 220  # characters of a note that are shown

_BAPTISM = "baptism|christening|batismo|baptismo"
EVENTS = {
    "BIRT": "birth|birthday|nascimento", "CHR": _BAPTISM, "BAPM": _BAPTISM, "DEAT": "death|[oó]bito|morte", "BURI": "burial|funeral|enterro", "MARR": "wedding|marriage|casamento",
}
_BAPTISED = r"bapti[sz]ed|christened|bap?ti[sz]ad[oa]"
_VERBS = {
    "BIRT": r"born|nasce\w*", "CHR": _BAPTISED, "BAPM": _BAPTISED, "DEAT": "died|dead|mort[oa]|faleceu|morreu", "BURI": "buried|sepultad[oa]", "MARR": "married|wed|casou|casad[oa]",
}
_ANY = "|".join(dict.fromkeys(EVENTS.values()))
_BEFORE = re.compile(  # not 4 May 1700; the old date, 4 May 1700
    r"(?:\b(?:not|n[aã]o)(?: (?:born|bapti[sz]ed|buried|married|nasceu|casou))?(?: (?:on|in|em|a|the|about|ca?\.))?|\b(?:instead of|rather than|corrected from|changed from|formerly|previously|mis(?:read|dated)|supersed\w+|replac\w+|wrong(?:ly)?|"
    r"(?:old|older|earlier|previous|former|inherited) (?:value|date|reading|year)|em vez de|(?-i:errad[oa])|corrigid[oa] de)\b[^.;:\d]{0,25})[^\w.;]{0,3}$", re.IGNORECASE)
_WRONG = re.compile(  # 4 May 1700 was wrong
    r"^\W{0,3}(?:(?:is|was|[eé]|foi|est[aá]) )?(?:now )?(?:wrong|an? (?:error|mistake|misreading)|misread|given up|rejected|superseded|withdrawn|refuted|errad[oa]|um erro)\b", re.IGNORECASE)
_SOMEBODY_ELSE = re.compile(  # 4 May 1700 is that of his brother; belongs to a Rosa of Vila Nova
    rf"^[^.;:\d]{{0,30}}?\b(?:belongs? to|pertence a|(?:is|was) (?:that|the (?:{_ANY})) of (?:(?:his|her|their|the) (?!{_ANY})|an? |another )|(?:is|was) (?:(?:of|for) (?:an? |another )|another |an (?-i:[A-ZÀ-ÖØ-Þ]))|"
    r"(?:is|was) that of [^.;]{0,60}?\b(?:another|outr[oa]))", re.IGNORECASE)
_A_SIBLING = re.compile(r"^\s*,\s*(?:is|was) another (?:daughter|son|child|girl|boy|sister|brother)\b", re.IGNORECASE)  # "Rosa, baptized on 4 May 1700, was another daughter of Ivo" gives Rosa's own date
_OTHER_EVENT = re.compile(rf"^\W{{0,3}}(?:is|was) (?:(?:that|the (?:day|date)) of (?:his|her|the|their) |(?:the|his|her|their) )({_ANY})\b", re.IGNORECASE)
_NO_ACT = re.compile(  # no baptism on 4 May 1700; hard negative for 4 May 1700
    r"\b(?:negative(?: controls?)? (?:for|on|of|refuting)|(?:no|zero|0|nenhum|n[aã]o h[aá]) (?:such )?(?:entry|entries|acts?|records?|births?|baptisms?|deaths?|burials?|weddings?|marriages?|"
    r"registos?|assentos?|nascimentos?|batismos?|[oó]bitos?|casamentos?)(?: (?:is|was|were|exists?|stands?|appears?|found|there|datad[oa]|com data))* (?:on|for|of|from|under|dated|de|em|a|do dia|no dia))\b[^.;\d]{0,30}$", re.IGNORECASE)
_KEPT = re.compile(r"\b(?:accept\w*|confirm\w*|stands|settled|overrul\w*|re-?adjudicated|is right|aceit\w*|est[aá] cert[oa])\b", re.IGNORECASE)
_SAID_OF = re.compile(rf"\b(?:{_ANY}|{'|'.join(dict.fromkeys(_VERBS.values()))})s?\b", re.IGNORECASE)
_YEAR = re.compile(r"(?<![\d/.-])(1[3-9]\d\d|20[0-4]\d)(?![\d/-])")
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+(?=[\"“'(\[]?[A-ZÀ-ÖØ-Þ])|\n+")


@dataclass(frozen=True)
class StepBack:
    owner: str  # a person or a family
    people: tuple[str, ...]
    event: str
    date: str
    note: str  # the sentence that gives it up; empty when the tree keeps it in a line such as _PREVIOUS_DATE


def steps_back(old: gm.Tree, new: gm.Tree) -> Iterator[StepBack]:
    """Dates of the new version that the notes of the old one gave up."""
    for owner in (*new.people.values(), *new.families.values()):
        one = isinstance(owner, gm.Person)
        before = (old.people if one else old.families).get(owner.id)
        if before is None:
            continue
        people = (owner.id,) if one else tuple(before.spouses)
        texts = before.texts if one else before.texts + [text for pid in people if pid in old.people for text in old.people[pid].texts]
        for event in owner.events:
            if note := _note_against(texts, event, before.events):
                yield StepBack(owner.id, people, EVENTS[event.tag].split("|")[0], event.date.raw, note)


def _note_against(texts: list[str], event: gm.Event, now: list[gm.Event]) -> str:
    """The sentence in these notes that gives up the date of this event, or "". A date that the card still has is not meant."""
    had = [e.date for e in now if e.tag == event.tag and e.date and e.date.known]
    if event.tag not in EVENTS or not event.date or not event.date.known or any((d.low, d.high) == (event.date.low, event.date.high) for d in had):
        return ""
    return next(filter(None, (against(text, event.tag, event.date, had) for text in texts)), "")


def still_standing(tree: gm.Tree) -> Iterator[StepBack]:
    """Exact dates of a card that its own notes or sources give up, or for which they say that the register has no such act."""
    for owner in (*tree.people.values(), *tree.families.values()):
        one = isinstance(owner, gm.Person)
        people = (owner.id,) if one else tuple(owner.spouses)
        texts = owner.texts + [tree.sources.get(source, "") for source in owner.sources] + ([] if one else [text for pid in people if pid in tree.people for text in tree.people[pid].texts])
        for event in owner.events:
            if event.tag not in EVENTS or not event.date or not event.date.known or not event.date.ymd:
                continue
            about = [text for text in texts if str(event.date.ymd[0]) in text]
            note = next(filter(None, (against(text, event.tag, event.date, [], no_act=True) for text in about)), "")
            if note and not any(_kept(text, event.date) for text in about):
                yield StepBack(owner.id, people, EVENTS[event.tag].split("|")[0], event.date.raw, note)


def _kept_as_old(tree: gm.Tree) -> Iterator[StepBack]:
    """Dates that the tree keeps and no longer uses, such as _PREVIOUS_DATE. A copy that was made before still shows them."""
    for owner in (*tree.people.values(), *tree.families.values()):
        for tag, date in owner.unused_dates:
            if tag in EVENTS and not any(event.date and event.date.raw.split() == date.raw.split() for event in owner.events if EVENTS.get(event.tag) == EVENTS[tag]):
                yield StepBack(owner.id, (owner.id,) if isinstance(owner, gm.Person) else tuple(owner.spouses), EVENTS[tag].split("|")[0], date.raw, "")


def _given_up_since(private: tr.Facts, copy: tr.Facts, same: dict[str, str]) -> Iterator[StepBack]:
    """Dates that only the copy still has: the private tree shows another one by now, and its note gives up the old one."""
    for pid, other in same.items():
        person = private.tree.people[pid]
        for event in copy.tree.people[other].events if person.texts else ():
            if note := _note_against(person.texts, event, person.events):
                yield StepBack(pid, (pid,), EVENTS[event.tag].split("|")[0], event.date.raw, note)
    for family in private.tree.families.values():
        people = tuple(family.spouses)
        texts = family.texts + [text for pid in people if pid in private.tree.people for text in private.tree.people[pid].texts]
        for event in _weddings(copy, [same[pid] for pid in people if pid in same]) if texts else ():
            if note := _note_against(texts, event, family.events):
                yield StepBack(family.id, people, EVENTS[event.tag].split("|")[0], event.date.raw, note)


def _weddings(copy: tr.Facts, couple: list[str], both: bool = False) -> list[gm.Event]:
    """The events of these two together, not those of another marriage of one of them. `both`: only where the copy shows both."""
    families = {family.id: family for pid in couple for family in copy.marriages[pid] if set(couple).issuperset(family.spouses)}
    return [event for family in families.values() if len(set(family.spouses)) > 1 or not both for event in family.events]


def shown_in(private: tr.Facts, copy: tr.Facts, same: dict[str, str]) -> dict[str, StepBack]:
    """ID in a public copy -> a date there that the private tree has given up, in a note or in a line such as _PREVIOUS_DATE. Whoever reads the copy cannot see that.
    `same` is the list of who is who, from readback.same_people."""
    out: dict[str, StepBack] = {}
    for step in (*still_standing(private.tree), *_kept_as_old(private.tree), *_given_up_since(private, copy, same)):
        others = [same[pid] for pid in step.people if pid in same]
        if any(pid in private.living for pid in step.people) or any(other in copy.living for other in others):
            continue
        for other in others:
            events = copy.tree.people[other].events if step.owner in private.tree.people else _weddings(copy, others, both=_married_then(private, step))
            if any(event.date and event.date.raw.split() == step.date.split() and _is(event.tag, step.event) for event in events if event.tag in EVENTS):
                out[other] = step
                if step.owner in private.tree.families:
                    break  # one wedding, one question
    return out


def _married_then(private: tr.Facts, step: StepBack) -> bool:
    """Does another marriage of one of the two have this day by right? When the copy leaves the partners out, nobody can tell the two weddings apart."""
    return any(event.date and event.date.raw.split() == step.date.split() for pid in step.people for family in private.marriages[pid] if family.id != step.owner for event in family.events)


def _kept(text: str, date: gm.DateValue) -> bool:
    """Does the text confirm the date, for example after a second look?"""
    return any(date.ymd in days and _KEPT.search(text[max(0, start - 60):end + 60]) for start, end, days in sf.full_dates(text))


def against(text: str, tag: str, date: gm.DateValue, had: list[gm.DateValue], no_act: bool = False) -> str:
    """The sentence that gives up this date, or "". A bare year counts only when the year itself changes."""
    dates = list(sf.full_dates(text))
    places = [(start, end) for start, end, days in dates if date.ymd in days]
    years, known = set(_YEAR.findall(date.raw)), {year for d in had for year in _YEAR.findall(d.raw)}
    if had and len(years) == 1 and not years & known:
        places += [(m.start(), m.end()) for m in _YEAR.finditer(text) if m[1] in years and not any(start <= m.start() < end for start, end, _ in dates)]
    return next((_sentence(text, start, end) for start, end in sorted(places) if _given_up(text[:start], text[end:end + 90], tag, no_act)), "")


def _given_up(before: str, after: str, tag: str, no_act: bool) -> bool:
    if other := _OTHER_EVENT.search(after):
        return not _is(tag, other[1])
    near = before[-60:]
    if _WRONG.search(after) or _SOMEBODY_ELSE.search(after) and not _A_SIBLING.search(after):
        return True
    if not (_BEFORE.search(near) or no_act and _NO_ACT.search(near)):
        return False
    said = [m[0] for m in _SAID_OF.finditer(_SENTENCE_END.split(before)[-1])]  # "Birth is 3 May, not 4 May" says nothing about a baptism on 4 May
    return not said or _is(tag, said[-1])


def _is(tag: str, word: str) -> bool:
    return bool(re.fullmatch(f"(?:{EVENTS[tag]})(?:e?s)?|{_VERBS[tag]}", word, re.IGNORECASE))


def _sentence(text: str, start: int, end: int) -> str:
    first = max((m.end() for m in _SENTENCE_END.finditer(text, 0, start)), default=0)
    last = next((m.start() for m in _SENTENCE_END.finditer(text, end)), len(text))
    cut = text.rfind(" ", first, start - WIDTH // 2) + 1 if start - first > WIDTH // 2 else 0
    return hio.Excerpt(("… " if cut else "") + hio.clean_excerpt(text[cut or first:last], WIDTH, ""), text[first:last])
