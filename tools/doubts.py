#!/usr/bin/env python3
"""Doubts that stand in the notes of a tree, such as "not proved", "on hold" or "another person".

A doubt helps only when somebody reads it before the next step. `archivist before link` shows the doubts on the two cards,
and `archivist before publish` those that a public copy has lost. The notes of people who may be living are never returned.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from pathlib import Path
import re
import sys
import unicodedata

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import public_copy as pc  # noqa: E402
import tree_rules as tr  # noqa: E402

WIDTH = 220  # characters of a note that are shown

_DOUBT = re.compile(
    r"\b(?:not (?:yet |been |fully |really |quite )*(?:proved|proven|confirmed|certain|sure|settled|verified)|"
    r"un(?:proved|proven|confirmed|certain\w*|sure|settled|verified|resolved)|doubt\w*|possibl[ey]|probabl[ey]|perhaps|maybe|may be|conflict\w*|contradict\w*|"
    r"disput\w*|on hold|held back|candidates?|hypothe\w*|tentativ\w*|speculat\w*|do not (?:link|join|merge)|"
    r"(?:another|other|different|wrong) (?:person|man|woman|couple)|two (?:men|women|people|persons|children|couples)(?: \w+){0,3} names?|"
    r"em suspenso|d[uú]vid\w*|por (?:provar|confirmar|verificar|esclarecer|apurar)|n[aã]o (?:est[aá] |foi |[eé] |se )*(?:com)?(?:prov|confirm)ad[oa]s?|"
    r"incert\w*|poss[ií]ve(?:l|is|lmente)|prov[aá]ve(?:l|is|lmente)|talvez|conflit\w*|contradi[zçt]\w*|disputad[oa]s?|candidat[oa]s?|hip[oó]te\w*|n[aã]o ligar|"
    r"outr[oa] (?:pessoa|homem|mulher|casal)|d(?:ois|uas) (?:homens|mulheres|pessoas|casais)(?: \w+){0,3} nomes?|hom[oó]nim\w*)\b",
    re.IGNORECASE,
)
_NO_DOUBT = re.compile(
    r"\b(?:no|without|beyond|sem|nenhuma?) (?:\w+ )?(?:conflicts?|contradictions?|doubts?|disputes?|d[uú]vidas?|conflitos?)\b|\bno longer (?:in |on |a )?\w+|"
    r"\b(?:conflicts?|doubts?|disputes?) (?:is |are |was |were |has been |have been )?(?:now )?(?:settled|resolved|solved|answered|explained)\b|"
    r"\b(?:if|where|when|not|as \w+ as|se|logo que|assim que|n[aã]o (?:[eé]|foi)) poss[ií](?:ble|vel)\b",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+(?=[\"“'(\[]?[A-ZÀ-ÖØ-Þ])|\n+")
# A doubt about a link matters in a copy only when the copy shows such a link.
_PARENTS = re.compile(r"\b(?:fathers?|mothers?|parents?|(?:son|daughter|child) of|paternal|maternal|patern[oa]|matern[oa]|pais?|m[aã]e|filh[oa]s?)\b", re.IGNORECASE)
_IDENTITY = re.compile(
    r"\b(?:same (?:person|man|woman|couple)|identi\w+|(?:another|other|different|wrong) (?:person|man|woman|couple)|two (?:men|women|people|persons|children|couples)|namesakes?|"
    r"candidates?|(?:link|join|merg|duplicat|descen[dt]|ancest|lineage|kinship)\w*|mesm[oa] (?:pessoa|homem|mulher|casal)|outr[oa] (?:pessoa|homem|mulher|casal)|"
    r"d(?:ois|uas) (?:homens|mulheres|pessoas|casais)|hom[oó]nim\w*|candidat[oa]s?|liga[rç]\w*|filia[cç]\w*)\b",
    re.IGNORECASE,
)
_YEAR = re.compile(r"(?<![\d/])(1\d{3}|20\d\d)(?![\d/])")
_COUPLE = re.compile(r"\b(?:husband|wife|spouse|married|marriage|wedding|marido|mulher|c[oô]njuge|cas(?:ou|ad[oa]|amento))\b", re.IGNORECASE)


def doubt_in(text: str, *about: re.Pattern[str]) -> str:
    """The first sentence with a doubt and what follows it, as an excerpt of one line, or "". With `about`, only a doubt about such things."""
    sentences = _SENTENCE_END.split(unicodedata.normalize("NFC", text))
    for number, sentence in enumerate(sentences):
        found = _DOUBT.search(_NO_DOUBT.sub(lambda m: " " * len(m[0]), sentence))
        if found and (not about or any(words.search(sentence) for words in about)):
            start = sentence.rfind(" ", 0, max(0, found.start() - WIDTH // 3)) + 1 if found.start() > WIDTH // 2 else 0
            whole = " ".join([sentence, *sentences[number + 1:]])
            return hio.Excerpt(("…" if start else "") + hio.clean_excerpt(whole[start:], WIDTH, ""), whole[:start + WIDTH + 80])
    return ""


def of_person(facts: tr.Facts, pid: str) -> list[str]:
    """Every note on the card that holds a doubt, and the dates on hold."""
    person = facts.tree.people[pid]
    return [] if pid in facts.living else _doubts(person.texts, person.events)


def of_family(facts: tr.Facts, family: gm.Family) -> list[str]:
    """The same for the notes of a couple. Such notes also speak of the children."""
    return [] if any(p in facts.living for p in (*family.spouses, *family.children)) else _doubts(family.texts, family.events)


def _doubts(texts: list[str], events: list[gm.Event]) -> list[str]:
    found = [doubt_in(text) for text in texts] + [f"{event.tag} {event.held.raw} is on hold." for event in events if event.held]
    return list(dict.fromkeys(doubt for doubt in found if doubt))


def against_a_link(facts: tr.Facts, card: str | gm.Family, relation: str, parents: bool = True) -> list[str]:
    """The doubts on the card of a person or a couple that speak against this link. A doubt about the day of a burial does not.

    A wedding does not matter for the link to the parents. With parents=False the parents do not matter either, as on the card of the new parent."""
    about = [_IDENTITY, *([_PARENTS] if parents and relation != "spouse-of" else []), *([_COUPLE] if relation != "child-of" else [])]
    people = [card] if isinstance(card, str) else [*card.spouses, *card.children]
    texts = [] if any(pid in facts.living for pid in people) else (facts.tree.people[card] if isinstance(card, str) else card).texts
    return list(dict.fromkeys(filter(None, (doubt_in(text, *about) for text in texts))))


def left_out(private: tr.Facts, copy: tr.Facts) -> dict[str, str]:
    """ID in a public copy -> a doubt that the private tree holds about this person or a marriage, and the copy does not mention."""
    out: dict[str, str] = {}
    seen: set[str] = set()
    for pid, others in pc.same_people(private.tree, copy.tree).items():
        lost = [doubt for doubt in _of_both(private, pid) if doubt not in seen and any(_shows(copy, other, doubt) for other in others)]
        if lost and not any(other in copy.living or _of_both(copy, other) for other in others):
            out[others[0]] = lost[0]
            seen.update(lost)
    return out


def _of_both(facts: tr.Facts, pid: str) -> list[str]:
    return of_person(facts, pid) + [doubt for family in facts.marriages[pid] for doubt in of_family(facts, family)]


def _shows(copy: tr.Facts, pid: str, doubt: str) -> bool:
    """False when the doubt is about parents, a marriage or a year, and the copy shows none of these. "Before 1708" shows no year."""
    sentence = _SENTENCE_END.split(doubt)[0]
    if about := [shown for words, shown in ((_PARENTS, copy.homes[pid]), (_COUPLE, copy.marriages[pid])) if words.search(sentence)]:
        return any(about)
    years = [int(year) for year in _YEAR.findall(sentence)]
    events = [*copy.tree.people[pid].events, *(event for family in copy.marriages[pid] for event in family.events)]
    dates = [event.date for event in events if event.date and event.date.low > gm.OPEN_LOW and event.date.high < gm.OPEN_HIGH]
    return not years or any(date.low <= gm.day_number(year, 12, 31) and gm.day_number(year, 1, 1) <= date.high for year in years for date in dates)
