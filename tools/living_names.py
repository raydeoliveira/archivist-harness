#!/usr/bin/env python3
"""Look for the names of people who may be living in a text that goes to the public.

A name seldom stands in a text as it stands in the tree: "Ventoinha, Lia", "Lia M. Ventoinha", "Lia and Gil Ventoinha", lia_ventoinha.jpg, or two cells of a
table. So a hit needs a first name and a surname of the same person near each other, and this file says what may stand between them.

There are two grades. "Sure" stops a publication. "Perhaps" goes to a person, because the words can mean a namesake of long ago or something else. Each reason for
doubt takes one grade away: an old year in the same sentence, a surname that is more often a first name, a loose form such as "Lia, Ventoinha". With two of them
or more, the words are hardly ever a living person. Such places are told apart from the others, so that nobody believes that there was nothing.

Nobody finds these: a first name alone, "L. Ventoinha", a nickname or a married name that the tree does not have, a misspelled name, a name in a picture, and a
name that somebody dead in the tree has too. docs/PUBLISHING_AND_CORRECTING_TREES.md says so as well.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from bisect import bisect
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
import html
from pathlib import Path
import re
import sys
from typing import Collection, Iterable, Iterator, Mapping
import unicodedata
from urllib.parse import unquote

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402

# --------------------------------------------------------------------------------------
# One text in several views
# --------------------------------------------------------------------------------------

# Signs that no text has (they are taken out first). Only "\n" and _WRAP count as lines of the file, so a line number can be told.
_WRAP, _BREAK, _BLOCK, _CELL = "\x0b", "\x1c", "\x1e", "\x1f"
_INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
_OTHER_SIGNS = str.maketrans("\u2010\u2011⁰¹²³⁴⁵⁶⁷⁸⁹", "--0123456789")  # the small figure of a footnote, Lia¹, counts as a letter otherwise
_LINE_END = re.compile(f"[\n{_WRAP}]")
_CONTROL = re.compile("[\x0b\x0c\x1c-\x1f\x85\u2028\u2029]")
_CUT_WORD = re.compile(r"(?<=[^\W\d_])-[ \t]*\n[ \t]*([^\W\d_]+)")
_TAG = re.compile(r"<![^<>]*>|</?([a-z][\w:.-]*)(?:\"[^\"]*\"|'[^']*'|[^<>\"'])*+>", re.IGNORECASE)
_INLINE = frozenset("a abbr acronym b bdi bdo big cite code data del dfn em font i ins kbd label mark nobr q rp rt ruby s samp small span strike strong sub sup time tt u var wbr".split())
_CELLS = frozenset("td th dt dd option".split())
_ENTITY = re.compile(r"&#?\w+;")
_PERCENT = re.compile(r"(?:%[0-9A-Fa-f]{2})+")
_ESCAPE = re.compile(r"(?:\\u[0-9A-Fa-f]{4})+")
_KEY = re.compile(  # of data, of a tag (<person first="Lia" last="Ventoinha"/>), and of a web address (?first=Lia&last=Ventoinha)
    r"\"type\"\s*:\s*\"[^\"\n]*\"\s*,?|\"[^\"\\\n]{1,60}\"\s*:|(?<=[{,\s])[A-Za-z_$][\w$-]*\s*:(?=\s*[\"'\[{])|(?<=\s)[\w:.-]{1,40}=(?=[\"'])|[?&;][\w.-]{1,40}=")
_LABEL = re.compile(  # of a form: "First name: Lia", and "Surname: Ventoinha" in the next line
    r"(?<![^\W_])(?:(?:first|given|fore|christian|middle|last|family|maiden|sur)[ _-]?names?|nomes?(?: pr[oó]prios?)?|apelidos?|sobrenomes?|pr[eé]noms?|noms?(?: de famille)?"
    r"|nombres?|apellidos?|vornamen?|nachnamen?|familiennamen?|cognomi?e?)[*_ ]*(?:[:=][*_]*|(?=[\t|\x1f]))|^[ \t>-]*(?:first|given|middle|last|family)[ \t]*[:=]", re.IGNORECASE | re.MULTILINE)


def _one_line(text: str) -> str:
    """Signs that stood in the file as &#10; or %0A are no lines of the file."""
    return _CONTROL.sub(" ", text.replace("\n", " ").replace("\r", " "))


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.isascii():
        text = _INVISIBLE.sub("", unicodedata.normalize("NFC", text)).translate(_OTHER_SIGNS)
    text = _CONTROL.sub(" ", text)
    return _CUT_WORD.sub(lambda m: m[1] + "\n" if m[1].islower() else m[0], text) if "-" in text else text  # "Ven-" at the end of a line, "toinha" on the next one


def _decoded(text: str) -> str:
    for _ in range(2):  # a program that saved a page twice writes "&amp;nbsp;"
        if "&" in text:
            text = _ENTITY.sub(lambda m: _one_line(html.unescape(m[0])), text)
    if "%" in text:
        text = _PERCENT.sub(lambda m: _one_line(unquote(m[0])), text)
    if "\\u" in text:
        text = _ESCAPE.sub(lambda m: _one_line(m[0].encode("ascii").decode("unicode_escape").encode("utf-16", "surrogatepass").decode("utf-16", "replace")), text)
    return _INVISIBLE.sub("", text)


def _as_shown(tag: re.Match[str]) -> str:
    name, lines = (tag[1] or "").lower(), _WRAP * tag[0].count("\n")
    if not name or name in _INLINE:
        return lines
    return (_BREAK if name == "br" else _CELL if name in _CELLS or name not in _BLOCKS else _BLOCK) + lines


_BLOCKS = frozenset(
    "address article aside blockquote body button caption details dialog div dl fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 head header hr html li link main menu meta "
    "nav ol p pre section select summary table tbody textarea tfoot thead title tr ul".split()
)


def views(text: str) -> list[str]:
    """The text as it is written and, when it has them, without its tags, without its keys ({"first": "Lia", "last": "Ventoinha"}), and without its labels."""
    written = _decoded(_clean(text))
    out = [written]
    if "<" in written and ("<!--" in written or _TAG.search(written)):
        shown = hio.without_hidden_parts(written, lambda part: _WRAP * part.count("\n"))
        out.append(_TAG.sub(_as_shown, shown).replace("\n", _WRAP))
    if (":" in written or "=" in written) and _KEY.search(written):
        keyless = _KEY.sub(lambda m: _CELL + "\n" * m[0].count("\n"), written)
        out.append(re.sub(r"\\[nrt]", _BREAK, keyless))
    return out + [_LABEL.sub(" ", view) for view in out if _LABEL.search(view)]


# --------------------------------------------------------------------------------------
# Words, and what stands between them
# --------------------------------------------------------------------------------------

_WORD = re.compile(r"[^\W\d_]+(?:\.[^\W\d_]+)*\.?")
_ASIDE = re.compile(r"\([^)]*\)?|\[[^\]]*\]?|[\"“”„«»][^\"“”«»]*[\"“”«»]?")
_ENDINGS = frozenset(
    "jpg jpeg png gif pdf tif tiff webp heic svg bmp htm html php asp aspx txt md rtf doc docx odt xls xlsx ged csv tsv json xml mp3 mp4 mov avi wav zip "
    "com org net info eu gov edu app dev pt br es fr de it uk us ca ch at be nl pl cn hk mo ao mz cv".split()
)
_IDEOGRAPHS = re.compile("[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
_AND = frozenset("and und et or ou oder og och".split())
_E = frozenset(("e", "i"))  # Portuguese "e" and Spanish "y" in comparison form: "and" between two people, and a part of the surname in "Costa e Silva"
_BORN = frozenset("nee geb geborene born nascida nacida nata solteira maiden formerly".split())
_FAMILY = frozenset(gm.fold_word(word) for word in "family familia famille familie famiglia household house children brothers sisters siblings filhos irmaos irmas enfants hijos hermanos kinder".split())
_SAINTS = frozenset("s sao san santo santa sto sta st saint".split())  # "São Miguel de Oliveira" is a parish
# As surnames these are also names of chapels, feasts and given names: "Maria da Conceição" has no surname that tells a family.
_DEVOTIONAL = frozenset(
    gm.fold_word(word) for word in
    "anjos anunciacao apresentacao ascensao assuncao conceicao dores encarnacao gloria jesus nascimento natividade patrocinio piedade purificacao ressurreicao rosario trindade "
    "ana antonio francisco joao jose manuel maria".split()
)

_SPACE, _SOFT, _AMPERSAND, _COMMA, _LINE, _TABLE, _BORDER, _COLON, _STOP = range(9)
_OPENERS = {"(": ")", "[": "]", "\"": "\"", "“": "”", "„": "“", "«": "»", "'": "'", "‘": "’"}
_LONGEST_ASIDE = 42
_IGNORED = re.compile(r"[\s\"'“”„‘’«»()\[\]*#~^`´]+")
_BULLET = re.compile(r"(?<=\n)[ \t>]*(?:[-–—•·+]|\d{1,3}[.)])[ \t]+$")  # in front of each name of a list
_FOOTNOTE = re.compile(r"^\d{1,3}(?!\d)|[(\[]\s*\d{1,4}\s*[)\]]")
_SOFT_SIGNS = re.compile(r"[_\-/@.+]+(?:\d{1,4}[_\-/@.+]+)*")  # lia-ventoinha, lia_2_ventoinha
_TABLE_SIGN = re.compile(r"[\t|\x1f]|[,;](?=[^\s,;]|$)|[\"']\s*,\s*[\"']")
_TABLE_FILL = re.compile(r"[\s\"'|,;\d./\x1f-]*")


@lru_cache(maxsize=16384)
def _gap(between: str, short: bool) -> int:
    """How firmly two words stand apart. `short`: the first one is a short form, so its full stop ends no sentence."""
    if between.startswith("."):
        if not short:
            return _SOFT if between == "." else _STOP
        between = between[1:]
    between = _FOOTNOTE.sub("", between)
    if bullet := _BULLET.search(between):
        between = between[:bullet.start()]
    lines = 2 if _BLOCK in between else between.count("\n") + between.count(_BREAK)
    if (sign := _TABLE_SIGN.search(between)) and _TABLE_FILL.fullmatch(between) and (not lines or lines == 1 and len(sign[0]) > 1):
        return _TABLE
    rest = _IGNORED.sub("", between).replace(_CELL, "")
    if rest == ":" and between[-1].isspace() and lines < 3:
        return _COLON
    if rest == "},{" or lines == 1 and set(rest) == {"|"} or bullet and not rest:  # the next part of some data, the next row of a table
        return _BORDER
    if lines:
        return _COMMA if rest == "," and lines == 1 else _STOP if rest else _LINE if lines == 1 else _BORDER
    if not rest or set(rest) <= {"{", "}"}:  # \\textbf{Lia} Ventoinha
        return _SPACE
    if between in (":", "="):
        return _SOFT
    if rest in ("&", "+") and between != "+":
        return _AMPERSAND
    if _SOFT_SIGNS.fullmatch(rest):
        return _SOFT if not between[0].isspace() and not between[-1].isspace() or set(rest) == {"/"} and len(between.strip()) == len(between) - 1 else _COMMA if rest in "-/" else _STOP
    return _COMMA if rest in (",", "–", "—", "·", "•") else _STOP


@dataclass(frozen=True, slots=True)
class _Word:
    fold: str
    kind: str = ""  # "link" (de, Dr.), "and", "born", "given" (a first name of the tree), "initial"
    saint: bool = False
    small: bool = False  # "rosa branca" can be two ordinary words
    shouted: bool = False  # in capitals, which hide whether it is a name
    short: bool = False
    whole: tuple[tuple[str, int, bool], ...] = ()  # people whose first name and surname stand in this one word: (record, doubt, does somebody dead have the name too?)


@dataclass(slots=True)
class _Own:
    """The names of one person who may be living, in comparison form."""

    firsts: dict[str, int] = field(default_factory=dict)  # with a doubt for a word such as "Son", which is a name in Vietnam
    seconds: dict[str, None] = field(default_factory=dict)
    surnames: dict[str, None] = field(default_factory=dict)
    whole: set[str] = field(default_factory=set)
    marked: bool = False  # a name line shows which words are the surname. Otherwise "Vila" of "Rui Vila Nova" looks like a given name

    def first(self, *words: str, doubt: int = 0) -> None:
        for word in words:
            self.firsts[word] = min(doubt, self.firsts.get(word, doubt))


# Words in the place of a first name that say: the name is not known, or not shown.
_NO_NAME = gm.UNKNOWN_NAME_WORDS | {gm.fold_word(word) for word in "private privado living nome name surname apelido sobrenome".split()}


def _folded(text: str) -> list[str]:
    words = (gm.fold_word(word) for word in _WORD.findall(text) if word[-1] != "." or len(word) > 4)  # without "Jn." and "Sr."
    return [word for word in words if len(word) > 1 and word not in gm.PARTICLES and word not in gm.TITLES and word not in gm.GENERATION_MARKS]


def _kept(text: str) -> list[str]:
    """The words of a first name or a surname without titles, "de" and "o velho". Where nothing else stands, they are the name: Gil /Velho/, Mai /Le/, Kam /O/."""
    return _folded(text) or [gm.fold_word(word) for word in _WORD.findall(text) if word[-1] != "."]


_MARKED = re.compile(r"/\s*[^\W\d_]")


def _squeezed(text: str) -> str:
    """As in an address: liaventoinha."""
    return gm.strip_accents("".join(_WORD.findall(text))).replace(".", "").lower()


def _given_and_surname(name: str) -> tuple[str, str]:
    """Without slashes, or with nothing between them, the surname is the last word.

    "Unknown" in front of a first name is no part of it. A name that stands in quotes or brackets as a whole counts as well.
    """
    plain = _ASIDE.sub(" ", name)
    if not _WORD.search(plain):
        plain = re.sub(r"[()\[\]\"“”„«»]", " ", name)
    given, surname, _ = gm.name_parts(plain)
    words = given.split()
    while len(words) > 1 and gm.fold_word(words[0]) in _NO_NAME:
        del words[0]
    if _WORD.search(surname):
        return " ".join(words), surname
    at = len(words) - 1
    while at > 1 and (gm.fold_word(words[at]) in gm.GENERATION_MARKS or gm.fold_word(words[at]) in gm.PARTICLES):  # Rui Ventoinha o Velho
        at -= 1
    return (" ".join(words[:at]), " ".join(words[at:])) if at > 0 else (" ".join(words), "")


def _in_one_word(name: str) -> set[str]:
    """liaventoinha, ventoinhalia, liagracaventoinha"""
    given, surname = (_WORD.findall(part) for part in _given_and_surname(name))
    out = {word for word in _WORD.findall(name) if len(word) > 1 and _IDEOGRAPHS.search(word)}
    if given and gm.fold_word(given[0]) in _NO_NAME:
        return out
    for one in {given[0], "".join(given)} if given and surname else ():
        for other in {surname[0], surname[-1], "".join(surname)}:
            out |= {word for word in (_squeezed(one + other), _squeezed(other + one)) if len(word) > (1 if _IDEOGRAPHS.search(word) else 4)}
    return out


def _add_person(own: _Own, person: gm.Person) -> None:
    for name in person.names:
        _add_name(own, name)
    for tag, value in person.other_names:
        words = _kept(value)
        if "GIVN" in tag:
            _add_first_names(own, value)
        elif "SURN" in tag or "MARN" in tag:  # a married name stands there alone, or with the first names
            words = words if "/" not in value else _kept(_given_and_surname(value)[1])
            own.surnames |= dict.fromkeys(word for word in words if word not in own.firsts and word not in own.seconds)
        elif "/" in value or len(words) > 1:
            _add_name(own, value)
        elif words:  # a nickname, or a surname of earlier times
            own.first(*words)
            own.surnames |= dict.fromkeys(() if "NICK" in tag else words)


def _add_first_names(own: _Own, given: str) -> None:
    first, *more = _kept(given) or [""]
    if first and first not in _NO_NAME:
        own.first(first, doubt=int(first in gm.UNKNOWN_WORDS))
    own.seconds |= dict.fromkeys(more)
    if more and own.firsts:  # MO Fengche for Feng Che /Mo/, and Annamaria
        own.first(gm.fold_word("".join(_WORD.findall(given))))


def _add_name(own: _Own, name: str) -> None:
    given, surname = _given_and_surname(name)
    _add_first_names(own, given)
    own.surnames |= dict.fromkeys(_kept(surname))
    own.marked |= bool(_MARKED.search(name))
    for aside in _ASIDE.finditer(name):  # Lia "Lili" /Cotovia/ (born Ventoinha), but not "(died in Brazil)"
        if all(word[0].isupper() or (fold := gm.fold_word(word)) in gm.PARTICLES or fold in _BORN for word in _WORD.findall(aside[0])):
            if "/" in name[:aside.start()] or not surname:  # also Lia (Ventoinha)
                own.surnames |= dict.fromkeys(word for word in _folded(aside[0]) if word not in _BORN)
            else:
                own.first(*_folded(aside[0])[:1])
    own.whole |= _in_one_word(name)


# --------------------------------------------------------------------------------------
# The search
# --------------------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Hit:
    person: str  # the record number. An answer must never show the name
    doubts: int  # reasons for doubt: 0 is sure, 1 is "perhaps", and with more it is hardly ever this person
    line: int

    @property
    def sure(self) -> bool:
        return not self.doubts


_Words = list[tuple[int, int, _Word]]  # where each word starts and ends, without a full stop behind it
_YEAR = re.compile(r"(?<!\d)(?:1\d{3}|20\d{2})(?!\d)")
_OLD_IN_WORDS = re.compile(r"\bmil\s*,?\s*(?:[ey]\s+)?(?:quinh|quini|sei[sc]|se[ts]|oit|och)", re.IGNORECASE)  # "mil e sette centos", as the acts write it
_SENTENCE_END = re.compile(r"[.!?;](?=\s|$)|\n(?![ \t]*[a-zß-ÿ])|[<>{}\x1c\x1e]")  # a line that goes on in small letters belongs to the same sentence
_NOBODY = _Word("")


class LivingNames:
    """The names of everybody in a tree who may be living, ready to be looked for. Who was born before `first_year` is dead by now.

    `also`: more people who may be living, whose number the tree uses for somebody else as well.
    """

    def __init__(self, tree: gm.Tree, living: Collection[str], first_year: int, this_year: int, also: Iterable[gm.Person] = ()) -> None:
        self._first_year, self._this_year = first_year, this_year
        self._people: dict[str, _Own] = {}
        alive, dead = [[person for pid, person in tree.people.items() if (pid in living) is here] for here in (True, False)]
        alive += also
        for person in alive:
            _add_person(self._people.setdefault(person.id, _Own()), person)
        self.without_a_name = [  # nothing to look for
            pid for pid, own in self._people.items() if not (own.firsts and own.surnames or any(map(_IDEOGRAPHS.search, own.whole)))
        ]
        self.shared_with_the_dead = 0  # so many of them have the first name and the surname of somebody dead. Two words alone do not show who is meant
        self._all_words = {pid: frozenset((*own.firsts, *own.seconds, *own.surnames)) for pid, own in self._people.items()}
        # first name -> surname -> record -> 0, or 1 for a pair that is a weaker sign: a second given name, the surname of the husband or wife
        self._pairs: dict[str, dict[str, dict[str, int]]] = {}
        self._both_given: dict[str, dict[str, dict[str, int]]] = {}
        self._whole: dict[str, dict[str, None]] = {}
        self._dead: dict[tuple[str, str], dict[frozenset[str], None]] = {}
        self._dead_whole: set[str] = set()
        self._known: dict[str, _Word] = {}
        self._meant: dict[tuple[object, ...], list[tuple[str, int, int]]] = {}  # texts repeat the same names again and again
        as_first: Counter[str] = Counter()
        as_surname: Counter[str] = Counter()
        for person, name, gone in [(person, name, people is dead) for people in (alive, dead) for person in people for name in person.names]:
            given, surname = (_kept(part) for part in _given_and_surname(name))
            as_first.update(given[:1])
            as_surname.update(surname)
            if gone and given:
                for word in dict.fromkeys(given[1:] + surname):
                    self._dead.setdefault((given[0], word), {})[frozenset(given + surname)] = None
                self._dead_whole |= _in_one_word(name)
        self._given = frozenset(as_first) | {second for own in self._people.values() for second in own.seconds if second not in as_surname}
        self._surnames = frozenset(as_surname)
        self._given_rather = _DEVOTIONAL | {word for word, times in as_first.items() if times > as_surname[word]}
        for pid, own in self._people.items():
            seconds = [second for second in own.seconds if second in self._given_rather or own.marked and second not in self._surnames]
            for surname in own.surnames:
                self._pair(self._pairs, own.firsts, surname, pid, 0)
                self._pair(self._pairs, dict.fromkeys(seconds, 1), surname, pid, 0)
            for second in seconds:
                self._pair(self._both_given, own.firsts, second, pid, 1)
            for word in own.whole:
                self._whole.setdefault(word, {})[pid] = None
        for name in (person.names[0] for person in alive if person.names):
            given, surname = (_kept(part) for part in _given_and_surname(name))
            self.shared_with_the_dead += bool(given and surname and (given[0], surname[-1]) in self._dead)
        for family in tree.families.values():
            for pid in family.spouses:
                for other in family.spouses if pid in self._people else ():
                    if other != pid and other in tree.people and (names := tree.people[other].names):
                        for surname in _kept(_given_and_surname(names[0])[1])[-1:]:
                            self._pair(self._pairs, self._people[pid].firsts, surname, pid, 1)

    @staticmethod
    def _pair(pairs: dict[str, dict[str, dict[str, int]]], firsts: Mapping[str, int], surname: str, pid: str, doubt: int) -> None:
        for first, unsure in firsts.items():
            people = pairs.setdefault(first, {}).setdefault(surname, {})
            people[pid] = min(doubt + unsure, people.get(pid, doubt + unsure))

    def people(self, text: str) -> list[str]:
        """Everybody who may be living and whom these words may name."""
        return list(dict.fromkeys(hit.person for hit in self.hits(text)))

    def same_name(self, name: str) -> list[str]:
        """Everybody who may be living and has this name, when nobody else in the tree has it."""
        return list(dict.fromkeys(pid for view in views(name) for pid, _, _, form, _ in self._found(view) if not form))

    def hits(self, text: str, allowed: Iterable[re.Pattern[str]] = ()) -> list[Hit]:
        """One hit for each person and line. `allowed`: patterns of words that somebody has looked at. A match has to cover the whole name."""
        found: dict[tuple[int, str], int] = {}
        for view in views(text):
            if hits := [(pid, start, end, unsure) for pid, start, end, _, unsure in self._found(view)]:
                line_ends = [match.start() for match in _LINE_END.finditer(view)]
                accepted = [match.span() for pattern in allowed for match in pattern.finditer(view)]
                for pid, start, end, unsure in hits:
                    if not any(first <= start and end <= last for first, last in accepted):
                        at = (bisect(line_ends, start) + 1, pid)
                        found[at] = min(unsure, found.get(at, unsure))
        return [Hit(pid, unsure, line) for (line, pid), unsure in sorted(found.items(), key=lambda item: item[0][0])]

    # ---- words

    def _words(self, text: str) -> _Words:
        out: _Words = []
        for match in _WORD.finditer(text):
            raw, at = match[0], match.start()
            parts = raw.split(".") if "." in raw[:-1] else ()
            if parts and _is_address([part for part in parts if part]):
                for part in parts:
                    if part:
                        out.append((at, at + len(part), self._word(part)))
                    at += len(part) + 1
            else:
                out.append((at, at + len(raw.rstrip(".")), self._word(raw)))
        return out

    def _word(self, raw: str) -> _Word:
        if (word := self._known.get(raw)) is None:
            bare, fold = raw.rstrip("."), gm.fold_word(raw)
            if bare.endswith("s") and fold not in self._surnames and (one := gm.fold_word(bare[:-1])) in self._surnames:  # the Ventoinhas, Lia Ventoinhas Foto
                fold = one
            initial = len(bare) == 1 and not _IDEOGRAPHS.match(bare)
            kind = (
                "link" if fold in gm.PARTICLES or fold in gm.TITLES else "and" if fold in _AND else "born" if fold in _BORN
                else "initial" if initial else "given" if fold in self._given else ""
            )
            squeezed = _squeezed(bare)
            whole = [(pid, 0, squeezed in self._dead_whole) for pid in self._whole.get(squeezed, ())]
            if _IDEOGRAPHS.search(bare):  # no space stands between the words. Two signs in a longer row can belong to two words
                whole += [(pid, int(len(name) == 2), name in self._dead_whole) for name, people in self._whole.items() if name != squeezed and name in bare for pid in people]
            word = self._known[raw] = _Word(
                fold, kind, saint=fold in _SAINTS, small=bare.islower(), shouted=len(bare) > 1 and bare.isupper(),
                short=initial or kind in ("link", "and", "born") or fold in _SAINTS, whole=tuple(dict.fromkeys(whole)),
            )
        return word

    @staticmethod
    def _before(text: str, words: _Words, at: int) -> int:
        """What stands in front of this word."""
        return _gap(text[words[at - 1][1]:words[at][0]], words[at - 1][2].short) if at else _STOP

    # ---- names

    def _found(self, text: str) -> Iterator[tuple[str, int, int, int, int]]:
        """(record, where the name starts and ends, reasons for doubt in its form, all reasons for doubt)"""
        words = self._words(text)
        for i, (start, end, word) in enumerate(words):
            for pid, unsure, dead in word.whole:
                old = self._old_year(text, words, i, i)
                if not dead:
                    yield pid, start, end, unsure, unsure + (old is True)
                elif old is False:
                    yield pid, start, end, 1, 1
            surnames, seconds = self._pairs.get(word.fold), self._both_given.get(word.fold)
            if surnames is None and seconds is None:
                continue
            saint = int(self._behind_a_saint(text, words, i))
            places: dict[int, tuple[int, bool]] = {}
            for j, form, several in (*self._behind(text, words, i, surnames), *self._in_front(text, words, i, surnames), *self._in_a_list(text, words, i, surnames)) if surnames else ():
                places[j] = min((form, several), places.get(j, (9, True)))
            for j, (form, several) in places.items():
                yield from self._named(text, words, i, j, form + saint, several)
            j = i + 1
            if seconds and j < len(words) and j not in places and words[j][2].fold in seconds and self._before(text, words, j) == _SPACE and not self._goes_on(text, words, j):
                yield from self._named(text, words, i, j, saint, False, surname=False)

    def _behind_a_saint(self, text: str, words: _Words, at: int) -> bool:
        """"São Miguel de Oliveira" is a parish, most of the time. The "s" of "That's Lia" is no saint."""
        if not at or not words[at - 1][2].saint or self._before(text, words, at) != _SPACE:
            return False
        begin, end, _ = words[at - 1]
        before = text[begin - 1] if begin else " "
        return not before.isalnum() and (before not in "'’‘`´" or end - begin > 1)

    def _other_cell(self, text: str, words: _Words, at: int, step: int) -> int:
        """In a table: the first word of the cell behind the one that begins with this word, or with step -1 the last word of the cell in front. -1 when this cell is long, or the row ends."""
        for n in range(at, at + 3 * step, step):
            if not 0 <= n + step < len(words):
                return -1
            gap = self._before(text, words, max(n, n + step))
            if gap == _TABLE:
                return n + step
            if gap not in (_SPACE, _SOFT):
                return -1
        return -1

    def _goes_on(self, text: str, words: _Words, at: int) -> bool:
        """Does a name go on behind this word?"""
        for j in range(at + 1, min(at + 4, len(words))):
            word = words[j][2]
            if self._before(text, words, j) not in (_SPACE, _SOFT) or word.kind in ("and", "born") or word.small and word.kind != "link":
                return False
            if word.kind != "link":
                return True
        return False

    def _behind(self, text: str, words: _Words, i: int, surnames: Collection[str]) -> Iterator[tuple[int, int, bool]]:
        """A surname behind the first name: (its place, reasons for doubt, do several people share it?)"""
        first = words[i][2]
        names = others = little = cells = 0
        named = listed = linked = False
        j, gap = i + 1, self._before(text, words, i + 1) if i + 1 < len(words) else _STOP
        while gap not in (_COLON, _STOP) and j < min(i + 16, len(words)):
            start, _, word = words[j]
            hit = word.fold in surnames
            if gap in (_TABLE, _BORDER):
                if others or little or named:
                    return
                if hit:
                    yield j, int(gap == _BORDER or cells > 0 or listed or linked), listed or linked
                    return
                if listed or linked:
                    return
                if gap == _BORDER or cells == 2 or (j := self._other_cell(text, words, j, 1)) < 0:
                    return
                cells += 1  # Lia | F | Ventoinha
                continue
            if (close := _aside_ends(text, words[j - 1][1], start)) and gap in (_SPACE, _LINE):
                after = next((n for n in range(j, len(words)) if words[n][0] > close), len(words))
                inside = next((n for n in range(j, after) if words[n][2].kind not in ("link", "born")), after)
                if inside < after and words[inside][2].fold in surnames:  # Lia (born Ventoinha) Cotovia
                    yield inside, 0, False
                if after < len(words) and inside - j < 3:
                    j, gap = after, _gap(text[close + 1:words[after][0]], True)
                    continue
                return
            if gap == _LINE:
                if others or named or not (hit or word.kind in ("link", "given", "initial", "born")):
                    return
                listed = listed or word.kind == "given" and not hit
            elif gap == _COMMA and word.kind != "born":
                if others or little or named or not (hit or word.kind == "given"):
                    return
                if hit:
                    yield j, 1, False
                    return
                listed = True
            elif gap == _AMPERSAND or word.kind == "and":
                if others or named:
                    return
                linked = True
            elif word.fold in _E:
                if not others and not named:
                    linked = True
                elif self._somebody_new(words, j):
                    return
            if hit:
                plain = gap != _SOFT and (first.small or word.small) or word.fold in gm.GENERATION_MARKS and words[j - 1][2].kind == "link"  # Gil o Velho
                yield j, int(plain or listed and not linked or little > 0 or first.shouted and others > 0), listed or linked
                named = True
            elif word.kind in ("given", "initial"):
                names += 1
            elif word.kind not in ("link", "and", "born"):
                if not word.small and not first.small:
                    others += 1
                elif linked and little < 3:
                    little += 1
                else:
                    return
            if names + others > (6 if listed or linked else 3):
                return
            j += 1
            gap = self._before(text, words, j) if j < len(words) else _STOP

    @staticmethod
    def _somebody_new(words: _Words, at: int) -> bool:
        """Lia Costa e Silva is one person. In "Lia Costa e de Maria" and "Lia Costa e Maria" the "e" means "and"."""
        return words[at][2].fold in _E and (at + 1 == len(words) or words[at + 1][2].kind != "")

    def _in_front(self, text: str, words: _Words, i: int, surnames: Collection[str]) -> Iterator[tuple[int, int, bool]]:
        """"Ventoinha, Lia", "VENTOINHA Lia Maria", ventoinha_lia: the surname in front of the first name."""
        j, gap = i - 1, self._before(text, words, i)
        if gap in (_STOP, _COLON, _AMPERSAND):
            return
        if gap == _TABLE and words[j][2].fold not in surnames:  # Ventoinha | F | Lia
            for _ in range(2):
                if (j := self._other_cell(text, words, j, -1)) < 0:
                    return
                if words[j][2].fold in surnames:
                    yield j, 1, False
                    return
        if words[j][2].fold not in surnames:
            return
        start = j
        while start and self._before(text, words, start) in (_SPACE, _SOFT) and (words[start - 1][2].kind == "link" or words[start - 1][2].fold in surnames):
            start -= 1
        before, previous = self._before(text, words, start), words[start - 1][2] if start else _NOBODY
        after, following = (self._before(text, words, i + 1), words[i + 1][2]) if i + 1 < len(words) else (_STOP, _NOBODY)
        if before in (_SPACE, _SOFT) and previous.kind in ("given", "initial"):  # Rui Ventoinha, Lia Cotovia
            return
        name_follows = not following.small and following.kind == "" and following.fold not in surnames
        another = name_follows and after in (_SPACE, _SOFT)
        alone = before not in (_SPACE, _SOFT, _COMMA, _AMPERSAND)
        if gap in (_LINE, _BORDER):  # a heading, and below it the first names
            if alone and not another and _TABLE not in (before, after):
                yield j, 1, False
        elif gap == _TABLE:
            yield j, int(another or before == _TABLE and previous.kind == "given" and name_follows and after == _TABLE), False
        elif gap == _SOFT:
            yield j, int(another), False
        elif gap == _COMMA:
            yield j, int(another or not alone), False
        elif alone or previous.small:
            yield j, int(another or not (words[j][2].shouted and not words[i][2].shouted)), False

    def _in_a_list(self, text: str, words: _Words, i: int, surnames: Collection[str]) -> Iterator[tuple[int, int, bool]]:
        """"Família Ventoinha: Lia, Gil", "the Ventoinha children: Lia and Gil", a heading with first names in the lines below it, or several first names in the next cell."""
        for j in range(i, max(i - 24, 0), -1):
            gap, before = self._before(text, words, j), words[j - 1][2]
            if gap in (_COLON, _LINE, _BORDER, _TABLE) and before.kind == "":
                family = before.fold in _FAMILY and j > 1 and self._before(text, words, j - 1) == _SPACE
                start = at = j - 2 if family else j - 1
                while start and at - start < 2 and self._before(text, words, start) == _SPACE and (family or start < at or words[start - 1][2].fold in _FAMILY):
                    start -= 1  # A família Ventoinha, The Ventoinha family
                if words[at][2].fold in surnames and (gap == _COLON or start == 0 or self._before(text, words, start) not in (_SPACE, _SOFT, _COMMA, _AMPERSAND, _TABLE)):
                    yield at, 1, True
                return
            if gap in (_COLON, _TABLE, _STOP) or before.kind not in ("given", "and", "link", "initial"):
                return

    def _named(self, text: str, words: _Words, i: int, j: int, form: int, several: bool, surname: bool = True) -> Iterator[tuple[str, int, int, int, int]]:
        """Who is meant by a first name and a surname. The words around them belong to the name too."""
        front: list[str] = []
        for n in range(i - 1, max(i - 6, -1), -1) if i < j else ():
            if words[n][2].kind not in ("given", "link") or self._before(text, words, n + 1) not in (_SPACE, _SOFT) or words[n][2].fold in _E:
                break
            if words[n][2].kind == "given":
                front.append(words[n][2].fold)
        phrase = {words[i][2].fold, words[j][2].fold, *front}
        if not several:
            phrase |= {word.fold for _, _, word in words[min(i, j):max(i, j)] if word.kind in ("", "given")}
        for n in range(max(i, j) + 1, min(max(i, j) + 5, len(words))):
            word = words[n][2]
            if self._before(text, words, n) != _SPACE or word.kind not in ("", "given", "link") or word.small and word.kind != "link" or self._somebody_new(words, n):
                break
            if word.kind != "link":
                phrase.add(word.fold)
        key = words[i][2].fold, words[j][2].fold, tuple(front), frozenset(phrase), form, self._old_year(text, words, min(i, j), max(i, j)), surname
        if (meant := self._meant.get(key)) is None:
            meant = self._meant[key] = list(self._who(*key))
        for pid, own_form, doubts in meant:
            yield pid, words[min(i, j)][0], words[max(i, j)][1], own_form, doubts

    def _who(self, first: str, last: str, front: tuple[str, ...], phrase: frozenset[str], form: int, old: bool | None, surname: bool) -> Iterator[tuple[str, int, int]]:
        """Nobody, when somebody dead has the name as well: "Ana Rosa Melro" can be a dead woman, and Rosa Melro a living one."""
        closest = 99  # words of this name that the closest dead namesake does not have
        for dead in (dead for one in (first, *front) for dead in self._dead.get((one, last), ())):
            if (strangers := len(phrase - dead)) < closest and not (closest := strangers):
                break
        for pid, weaker in (self._pairs if surname else self._both_given)[first][last].items():
            own = self._all_words[pid]
            own_form, strangers = form + weaker + any(word not in own for word in front), len(phrase - own)
            if strangers == closest and old is False:  # the name fits both, and with a year of our time the dead one is rarely meant
                yield pid, max(own_form, 1), max(own_form, 1)
            elif strangers < closest:
                yield pid, own_form, own_form + (old is True) + (surname and last in self._given_rather)

    def _old_year(self, text: str, words: _Words, i: int, j: int) -> bool | None:
        """Does this sentence speak of a time long ago? None: it names no year."""
        start, end = words[i][0], words[j][1]
        for n in range(i, max(i - 60, 0), -1):
            between = text[words[n - 1][1]:words[n][0] + 1]
            if stops := [m.end() for m in _SENTENCE_END.finditer(between)]:
                if stops != [1] or not between.startswith(".") or not words[n - 1][2].short:
                    start = words[n - 1][1] + stops[-1]
                    break
            start = words[n - 1][0]
        else:
            start = 0 if i < 60 else start
        for n in range(j, min(j + 60, len(words))):
            between = text[words[n][1]:words[n + 1][0] + 1 if n + 1 < len(words) else len(text)]
            stop = next((m.start() for m in _SENTENCE_END.finditer(between) if m.start() or between[0] != "." or not words[n][2].short), None)
            end = words[n][1] + (len(between) if stop is None else stop)
            if stop is not None:
                break
        years = [int(year) for year in _YEAR.findall(text, start, end)]
        if any(self._first_year <= year <= self._this_year + 1 for year in years):
            return False
        return True if any(year < self._first_year for year in years) or _OLD_IN_WORDS.search(text, start, end) else None


def _is_address(parts: list[str]) -> bool:
    """ventoinha.jpg and lia.ventoinha are several words, and M.el is one."""
    return len(parts) > 1 and (min(map(len, parts)) > 2 or parts[-1].lower() in _ENDINGS and (len(parts[-1]) > 2 or len(parts[-2]) > 4))


def _aside_ends(text: str, start: int, end: int) -> int:
    """Where the brackets or quotation marks close that open right in front of a word. 0: none do, or they hold a whole sentence."""
    if end - start < 2 or (sign := text[end - 1]) not in _OPENERS or not (text[end - 2].isspace() or text[end - 2] in "(["):
        return 0
    return max(text.find(_OPENERS[sign], end, end + _LONGEST_ASIDE), 0)
