#!/usr/bin/env python3
"""Numbers that are written in words: "mil e setecentos e vinte e dous" is 1722, "twenty-three" is 23.

Portuguese in old and new spelling, and English. "um" and "one" alone stay words, because they are mostly articles.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from pathlib import Path
import re
import sys

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402

_VALUES = {word: value for value, words in {
    1: "um uma hum huma hu one", 2: "dois dous duas two", 3: "tres trez three", 4: "quatro coatro four", 5: "cinco sinco five", 6: "seis ceis six", 7: "sete cete seven",
    8: "oito outo eight", 9: "nove nine", 10: "dez des ten", 11: "onze onse eleven", 12: "doze dose twelve", 13: "treze trese thirteen", 14: "catorze quatorze catorse quatorse fourteen",
    15: "quinze quinse fifteen", 16: "dezasseis dezaseis dezeseis dezesseis desaseis sixteen", 17: "dezassete dezasete dezesete dezessete desasete seventeen",
    18: "dezoito desoito dezouto eighteen", 19: "dezanove dezenove desanove nineteen", 20: "vinte vynte twenty", 30: "trinta thirty", 40: "quarenta corenta coarenta forty",
    50: "cinquenta cincoenta sincoenta sinquenta fifty", 60: "sessenta secenta cessenta sesenta sixty", 70: "setenta settenta seventy", 80: "oitenta outenta eighty", 90: "noventa ninety",
    100: "cem cento", 200: "duzentos dusentos", 300: "trezentos tresentos", 400: "quatrocentos", 500: "quinhentos", 600: "seiscentos seissentos",
    700: "setecentos settecentos setesentos", 800: "oitocentos outocentos", 900: "novecentos",
}.items() for word in words.split()}
_HUNDRED, _THOUSAND, _AND = {"centos", "sentos", "hundred"}, {"mil", "thousand"}, {"e", "i", "y", "&", "and"}
_NOT_ALONE = {"um", "uma", "hum", "huma", "hu", "one", "des", "dose"}
_ORDINALS = {word: value for value, words in enumerate(
    ("", "first primeiro", "second segundo", "third terceiro", "fourth quarto", "fifth quinto", "sixth sexto", "seventh setimo", "eighth oitavo", "ninth nono", "tenth decimo"),
) for word in words.split()}
_ORDINAL_DAY = re.compile(rf"\b({'|'.join(_ORDINALS)})(?=\s+(?:day\s+|dia\s+)?(?:of|de|do)\s+(?:the\s+month\s+of\s+|m[eê]s\s+de\s+)?[^\W\d_]{{3,}})", re.IGNORECASE)
_TOKEN = re.compile(r"[^\W\d_]+|&")


def in_figures(text: str) -> str:
    """The same text with figures in place of number words. The number of lines stays the same."""
    text = _ORDINAL_DAY.sub(lambda m: str(_ORDINALS[m[1].casefold()]), text)
    words = [(m.start(), m.end(), "" if "è" in m[0] else gm.strip_accents(m[0]).lower()) for m in _TOKEN.finditer(text)]  # "très" is no three
    out, done, at = [], 0, 0
    while at < len(words):
        value, used = _number_at(text, words, at)
        start, end = words[at][0], words[at + max(used, 1) - 1][1]
        month = words[at][2] == "dez" and re.search(r"\d\s*$", text[max(0, start - 9):start])  # 12 dez 1700
        if used and not month and not (used == 1 and words[at][2] in _NOT_ALONE):
            out += [text[done:start], str(value), "\n" * text[start:end].count("\n")]
            done = end
        at += max(used, 1)
    return "".join([*out, text[done:]])


def _number_at(text: str, words: list[tuple[int, int, str]], start: int) -> tuple[int, int]:
    """(value, how many words) of the number that begins at this word; (0, 0) when none does."""
    thousands, part, room, end = 0, 0, 1000, start  # room: the next word must be smaller than this
    for at in range(start, len(words)):
        word = words[at][2]
        if at > start and text[words[at - 1][1]:words[at][0]].strip(" \t\r\n-"):
            break  # a comma or a full stop stands between
        if word in _AND and at > start:
            continue
        if word in _THOUSAND and not thousands:
            thousands, part, room = 1000 * (part or 1), 0, 1000
        elif word in _HUNDRED and 0 < part < 100:  # seis centos, seventeen hundred
            part, room = 100 * part, 100
        elif _VALUES.get(word, 1000) < room:
            part += _VALUES[word]
            room = 100 if _VALUES[word] >= 100 else 10 if _VALUES[word] >= 20 else 0
        else:
            break
        end = at + 1
    return thousands + part, end - start
