#!/usr/bin/env python3
"""Lists of acts: one table for each register in the vault, `page_index/CODE.tsv`, with one line for each act.

Whoever reads a book lists the whole of it, once. Later questions find their act there without a new reading.
The list helps to find an act. It is no proof: the page decides.
Pure Python 3 standard library only. Zero network calls. Changes nothing.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date
from functools import cached_property, lru_cache
from itertools import groupby, islice, product
from pathlib import Path
import re
import sys
from typing import Iterable, Iterator

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import tree_rules as tr  # noqa: E402
import vault_lookup as vl  # noqa: E402

FOLDER = vl.ACTS_FOLDER
NAMES = ("person", "partner", "father", "mother", "partner_father", "partner_mother")
COLUMNS = ("picture", "side", "act", "date", "kind", *NAMES, "place", "sure", "reader", "remark")
PARENTS = {"person": ("father", "mother"), "partner": ("partner_father", "partner_mother")}
KINDS = {
    "baptism": "baptism bapt bap b birth christening baptismo batismo bautismo nascimento",
    "wedding": "wedding marriage marr mar m casamento matrimonio",
    "burial": "burial death bur d obito enterro sepultura",
    "confirmation": "confirmation conf crisma",
    "other": "other outro note nota",
}
_KIND = {word: kind for kind, words in KINDS.items() for word in words.split()}
_SHOWN_AS_WRITTEN = {"birth", "christening", "marriage", "death"}
_NEEDED = {"baptism": ("person",), "wedding": ("person", "partner"), "burial": ("person",), "confirmation": ("person",), "other": ()}
SEARCHED, UNREADABLE, CLOSED, EMPTY = "searched only for", "not readable", "closed", "no acts"
_STATES = (
    (SEARCHED, re.compile(r"(?:searched|looked) only(?: for)?\b[\s:]*(.*)", re.IGNORECASE)),
    (UNREADABLE, re.compile(r"(?:not readable|unreadable|illegible|ileg[ií]vel)\b", re.IGNORECASE)),
    (CLOSED, re.compile(r"(?:closed|no access|fechado)\b", re.IGNORECASE)),
    (EMPTY, re.compile(r"(?:no acts?|empty|blank|em branco)\b", re.IGNORECASE)),
)
_SIDE = {"left": "left l e esq esquerda verso v", "right": "right r d dir direita recto reto frente"}
_SIDES = {word: side for side, words in _SIDE.items() for word in words.split()} | {"": ""}
_YES, _NO = frozenset("yes y sim s true".split()), frozenset("no n nao false".split())
FIRST_YEAR = 1200
OUT_OF_ORDER_DAYS = 31
MANY_READINGS = 15  # an act with more unclear short forms than this can have is not compared in every sense
_BOOK = re.compile(r"#\s*Acts of\s+(\S.*)", re.IGNORECASE)
_PICTURE_WORD = r"(?:(?:m|img|image|imagem|picture|scan)[\s._-]*)?"
_PICTURE = re.compile(rf"{_PICTURE_WORD}0*(\d{{1,5}})(?:\s*(?:-|–|to)\s*{_PICTURE_WORD}0*(\d{{1,5}}))?", re.IGNORECASE)
_NUMBERS_ONLY = re.compile(r"\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}")
_HALF_READ = re.compile(r"\d\?(?!$)|(?<!\d{4})\?$")  # 2? MAY 1701, 1701-05-2? and 170?, but not 1701?
_MORE_THAN_A_NAME = re.compile(r"\d|\b(?:filh[oa]s? (?:de|d[oa]s?)|(?:son|daughter|child|widow|widower|wife|husband) of|vi[uú]v[oa]|casad[oa]|mulher de)\b", re.IGNORECASE)
_HIS_WIFE = r"\b(?:sua|su|his)\s+(?:(?:pr|seg|ter|first|second|third)\S*\s+)?(?:m[ou]lh|mujer\b|m\W?h?er\b|wife\b)"  # sua molher, sua segunda m.er
_NAMES_A_WIFE = re.compile(rf"[^,;(]*{_HIS_WIFE}", re.IGNORECASE)  # behind a comma it is only a note

_CAPITAL = r"[^\W\d_a-zß-öø-ÿ][\w.]*"
_NAME = rf"(?<!\w){_CAPITAL}(?:\s+(?:d[aeo]s?\s+)?{_CAPITAL})+"
WRITTEN_NAME = re.compile(_NAME)  # two words or more in a sentence
_WIDOW = r"v[ei]+[uú]+[uv]?"  # viúvo, viuuo, veuvo
_WIDOWED = re.compile(rf"\b(?:widow|{_WIDOW}[oa]\b|viud|(?:dead|late|first|former|earlier) (?:wife|husband))", re.IGNORECASE)
_LATE = re.compile(
    rf"\b(?i:(?P<he>widower|{_WIDOW}o)|widow|{_WIDOW}a)\b[^;,()]{{0,40}}?\b(?i:of|de|da|do|com)\s+(?:[a-zß-öø-ÿ.]+\s+){{0,4}}?(?P<of>{_NAME})"
    rf"|\b(?i:dead|late|first|former|earlier) (?i:(?P<his>wife)|husband)(?: was|:)? (?P<late>{_NAME})"
)

EXAMPLE = ("12", "left", "1", "3 MAY 1701", "baptism", "CHILD", "", "FATHER", "MOTHER", "", "", "VILLAGE", "yes", "YOUR NAME", "godmother NAME")
HEADER = f"""# Acts of {{book}}
# One line for each act, also when you can read only a part of it. One tab between two columns, also when a column stays empty.
# An act belongs to the page where it begins. Write names as they stand there. [..] is for letters that you cannot read, and for somebody whom the page mentions without a name.
# picture: the number in the name of the picture file. side: left or right. act: 1 is the first act that begins on this side, 0 the end of an act that began before. date: 3 MAY 1701, or only MAY 1701 when the day is a guess.
# kind: {', '.join(KINDS)}. For whole pictures (12 or 12-14) write there: searched only for NAME, not readable, closed, no acts.
# person: the child, the groom or the dead person. Twins get two lines with the same act number. partner: the bride, or the husband or wife of the dead person.
# father and mother: the parents of person. partner_father and partner_mother: the parents of partner. place: where they live, his / hers when these are two places.
# sure: yes, or no when a name or the date is a guess. reader: who read the page. remark: "widower of NAME", "widow of NAME", godparents, a guessed figure of the date, what is odd.
# Example: {chr(9).join(EXAMPLE)}
{chr(9).join(COLUMNS)}
"""


def _plain(text: str) -> str:
    return gm.strip_accents(text).lower().strip(" .")


def spans(numbers: Iterable[int], most: int = 12) -> str:
    """1, 2, 3, 7 -> "1 to 3, 7"."""
    runs = [[n for _, n in run] for _, run in groupby(enumerate(sorted(set(numbers))), key=lambda pair: pair[1] - pair[0])]
    parts = [f"{run[0]} to {run[-1]}" if len(run) > 1 else str(run[0]) for run in runs]
    return ", ".join(parts[:most]) + (f" and {len(parts) - most} more places" if len(parts) > most else "")


def _cell(text: str) -> str:
    """A field without the quotation marks that a spreadsheet puts around it. A lone hyphen is an empty field."""
    text = text.strip()
    if len(text) > 1 and text[0] == text[-1] == '"':
        text = text[1:-1].replace('""', '"').strip()
    return "" if text == "-" else text


_GUESSED = re.compile(r"\[\s*(\w+)[\s?]*\]|\[[\s?]*\?\s*\]|\?")
_GAP = re.compile(r"\S*(?:\[[\s.]*\]|\.\.|…)\S*")
_LINE_END = re.compile(r"(?<=\w)[-|](?=[a-zß-öø-ÿ])")
_NOT_THE_NAME = re.compile(rf"[,;].*|(?<=\w)\s+(?:(?:e|y|and)\s+)?{_HIS_WIFE}.*|^\W*{_HIS_WIFE}\S*|^\W*(?:outr[oa]|h?[uũ][mn]?[aã]?)\s+", re.IGNORECASE | re.DOTALL)  # "outro Manoel": another man of this name


@lru_cache(maxsize=65536)
def written(name: str) -> gm.NameKey:
    """The comparison form of a name from a page. Ma[no]el, Ma-noel and Ma|noel count as Manoel. A word with a gap, such as Pap[..]la, cannot be compared."""
    whole = _LINE_END.sub("", _GUESSED.sub(r"\1", name)).replace("/", " ")
    words = _GAP.sub("*", _NOT_THE_NAME.sub("", whole)).split()
    rest = " ".join(word for word in words if word != "*")
    return gm.name_key(f"/{rest}/" if words[:1] == ["*"] else rest)


def without_ending(word: str) -> str:
    return word[:-1] if len(word) > 3 and word[-1] in "ao" else word


def surnames_meet(a: Iterable[str], b: Iterable[str]) -> bool:
    """One surname in common. Cardoso and Cardosa are one, and a small slip of the reader does not matter."""
    return any(gm.alike(x, y) or without_ending(x) == without_ending(y) for x in a for y in b)


# --------------------------------------------------------------------------------------
# One line
# --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Act:
    """One act with the names as they are written."""

    line: int
    picture: int
    side: str
    number: int | None  # 0: the end of an act that began on an earlier page
    kind: str
    word: str  # the kind as the list calls it: a birth of the civil register is no baptism
    date: gm.DateValue
    names: dict[str, str]
    place: str
    sure: bool
    reader: str
    remark: str

    @cached_property
    def keys(self) -> dict[str, gm.NameKey]:
        """The names that can be compared."""
        return {role: key for role, name in self.names.items() if (key := written(name)).first or key.rest}

    @cached_property
    def other_readings(self) -> list[tuple[Act, list[str]]]:
        """This act with its unclear short forms in their second sense, and which ones these are."""
        names = {role: ((name, ()), *other) for role, name in self.names.items() if (other := gm.other_senses(name))}
        found = []
        for chosen in islice(product(*names.values()), 1, 1 + MANY_READINGS):  # the first one is the act itself
            found.append((replace(self, names={**self.names, **{role: name for role, (name, _) in zip(names, chosen)}}), [word for _, words in chosen for word in words]))
        return found

    @cached_property
    def mentioned(self) -> list[str]:
        """Names in the remark: a dead husband or wife, or godparents."""
        return [name for name in WRITTEN_NAME.findall(self.remark) if written(name).usable]

    @property
    def widowed(self) -> bool:
        """The remark tells of a dead husband or wife."""
        return bool(_WIDOWED.search(self.remark))

    @property
    def late(self) -> list[tuple[str, str]]:
        """The dead wife of the groom and the dead husband of the bride: ("person", NAME) for "widower of NAME", ("partner", NAME) for "widow of NAME"."""
        return [("person" if found["he"] or found["his"] else "partner", found["of"] or found["late"]) for found in _LATE.finditer(self.remark)]

    def mentions(self, people: Iterable[gm.NameKey]) -> bool:
        """The remark names one of these people."""
        return any(gm.same_first_name(person, other) and surnames_meet(person.rest, other.rest) for other in map(written, self.mentioned) for person in people)

    def surnames(self, role: str) -> tuple[str, ...]:
        """A child, a groom or a bride may also take a surname of the parents."""
        return tuple(word for one in (role, *PARENTS.get(role, ())) if one in self.keys for word in self.keys[one].rest)

    def unclear(self, roles: Iterable[str] = NAMES) -> bool:
        """The reader was not sure, or could not read one of these names."""
        return not self.sure or any("[" in self.names[role] or "?" in self.names[role] for role in roles)

    @property
    def side_of_picture(self) -> str:
        return f"picture {self.picture}" + (f", {self.side}" if self.side else "")

    @property
    def where(self) -> str:
        return self.side_of_picture + (f", act {self.number}" if self.number else ", an act that began before" if self.number == 0 else "")

    @property
    def order(self) -> tuple[int, bool, int]:
        return self.picture, self.side == "right", self.line if self.number is None else self.number

    def parents_of(self, role: str) -> str:
        return " and ".join(self.names[parent] for parent in PARENTS.get(role, ()) if self.names[parent])

    def shown(self) -> str:
        """Kind, names and date: "baptism of Zita (parents: Bras Melro and Rosa Papoila), 3 MAY 1701"."""
        people = [
            self.names[role] + (f" (parents: {parents})" if parents else "")
            for role in PARENTS if self.names[role] and (role == "person" or self.names["person"]) for parents in [self.parents_of(role)]
        ]
        return f"{self.word} of {(' and ' if self.kind == 'wedding' else ', partner ').join(people) or 'nobody named'}, {self.date.raw or 'no date'}"


@dataclass(frozen=True)
class Pages:
    """A line about whole pictures: searched for one name only, not readable, closed or without acts."""

    line: int
    pictures: range
    state: str
    name: str
    reader: str


class ActList:
    """One list. `wrong` holds what must be corrected and `doubts` what needs a second look, as (line, text)."""

    def __init__(self, path: Path, name: str = "") -> None:
        self.path, self.name, self.book = path, name or path.name, path.stem
        self.acts: list[Act] = []
        self.pages: list[Pages] = []
        self.wrong: list[tuple[int, str]] = []
        self.doubts: list[tuple[int, str]] = []
        columns: list[str] = []
        whole, warnings = gm.decode_gedcom(hio.read_verified(path))  # a spreadsheet may save UTF-16 or Windows-1252
        self.wrong += [(1, warning) for warning in warnings]
        for line, text in enumerate(re.split(r"\r\n?|\n", whole), 1):
            if text.lstrip('"').startswith("#"):
                self.book = found[1].strip() if (found := _BOOK.match(_cell(text.split("\t")[0]))) else self.book
            elif text.strip() and not columns:
                columns = self._columns(line, text)
            elif text.strip():
                self._row(line, columns, text)
        if not whole.strip():
            self.wrong.append((1, "the file is empty. Make the list again with: archivist acts new CODE"))
        elif not columns:
            self.wrong.append((1, f"the line with the names of the columns is missing. Write it below the lines that begin with #: {' '.join(COLUMNS)}"))

    def _bad(self, line: int, text: str) -> None:
        self.wrong.append((line, text))

    def _columns(self, line: int, text: str) -> list[str]:
        found = [_plain(_cell(name)) for name in text.split("\t")]
        if "picture" not in found or "kind" not in found:
            self._bad(line, f"the line with the names of the columns is missing. Write it above the first act: {' '.join(COLUMNS)}")
            self._row(line, [*COLUMNS], text)
            return [*COLUMNS]
        if missing := [name for name in COLUMNS if name not in found]:
            self._bad(line, f"these columns are missing: {', '.join(missing)}")
        return found

    def _row(self, line: int, columns: list[str], text: str) -> None:
        fields = [_cell(part) for part in text.split("\t")]
        if len(fields) == 1:
            self._bad(line, "holds no tab. Put one tab between two columns, not spaces, not | and not the two letters \\t")
        elif any(fields[len(columns):]):
            self._bad(line, f"has {len(fields)} columns, but there are only {len(columns)} names of columns. A tab too many?")
        else:
            self._read(line, dict.fromkeys(COLUMNS, "") | dict(zip(columns, fields)))

    def _read(self, line: int, row: dict[str, str]) -> None:
        kind = _KIND.get(_plain(row["kind"]))
        state = next(((name, found) for name, pattern in _STATES if (found := pattern.match(row["kind"]))), None)
        pictures = _PICTURE.fullmatch(row["picture"])
        if not kind and not state:
            self._bad(line, _unknown_kind(row))
            return
        if not pictures:
            self._bad(line, f"the picture \"{row['picture']}\" is no number. Write the number in the name of the picture file, for example 12")
            return
        if not row["reader"]:
            self._bad(line, "the column reader is empty. Write who read the page, because a second reading counts only when another reader made it")
        first, last = int(pictures[1]), int(pictures[2] or pictures[1])
        if last < first:
            self._bad(line, f"the pictures {row['picture']} are written backwards")
        elif kind:
            if last > first + 1:
                self._bad(line, f"an act cannot stand on the pictures {row['picture']}. Write one line for each act")
            self._act(line, row, kind, first)
        elif state:
            name = (state[1][1].strip() if state[0] == SEARCHED else "") or row["person"]
            if state[0] == SEARCHED and not name:
                self._bad(line, f"says \"{SEARCHED}\" without a name. Write the name behind it, or nobody knows what was looked for")
            self.pages.append(Pages(line, range(first, last + 1), state[0], name, row["reader"]))

    def _act(self, line: int, row: dict[str, str], kind: str, picture: int) -> None:
        for role in _NEEDED[kind]:
            if not row[role]:
                self._bad(line, f"this {kind} names nobody in the column {role}. Write [..] when the name cannot be read or is not given")
        for role in NAMES:
            if _NAMES_A_WIFE.match(row[role]):
                self._bad(line, f"the column {role} says \"his wife\". She has her own column. Write only her name there, or [..] when the page gives none")
            elif _MORE_THAN_A_NAME.search(row[role]):
                self._bad(line, f"the column {role} holds more than a name. Parents have their own columns, and \"widow of\" goes into the remark")
        side, sure = _SIDES.get(_plain(row["side"])), _plain(row["sure"])
        if side is None:
            self._bad(line, f"the side \"{row['side']}\" is not known. Write left or right, or nothing when the picture shows one page")
        if sure not in _YES | _NO:
            self._bad(line, "the column sure must say yes or no: no when a name or the date is a guess")
        number = re.fullmatch(r"0*(\d{1,3})\.?", row["act"])
        if row["act"] and not number:
            self._bad(line, f"the act \"{row['act']}\" is no number. Count the acts that begin on this side: 1, 2, 3")
        elif not number:
            self.doubts.append((line, "the column act is empty. Which act on this side is it? Count from the top: 1, 2, 3. The end of an act that began before is 0"))
        if kind == "baptism" and not (row["father"] or row["mother"] or row["remark"]):
            self.doubts.append((line, "this baptism names no parents. If the page names none, write that into the remark: father unknown, or foundling"))
        said = _plain(row["kind"])
        self.acts.append(Act(
            line, picture, side or "", int(number[1]) if number else None, kind, said if said in _SHOWN_AS_WRITTEN else kind, self._date(line, row["date"]),
            {role: row[role] for role in NAMES}, row["place"], sure in _YES, row["reader"], row["remark"],
        ))

    def _date(self, line: int, raw: str) -> gm.DateValue:
        value = gm.parse_date(raw)
        if not raw:
            self.doubts.append((line, "has no date. Write what you can read, at least the year: 1701, or ABT 1701 when it is a guess"))
        elif _HALF_READ.search(raw):
            self._bad(line, f"the date {raw} has a figure that is only guessed. Write what is sure, MAY 1701 or 1701, and the guess into the remark")
        elif value.problem == "no-such-day":
            self._bad(line, f"the date {raw} does not exist in the calendar. Read the day and the month again")
        elif not value.known:
            self._bad(line, f"the date \"{raw}\" cannot be understood. Write it like 3 MAY 1701, MAY 1701 or 1701")
        elif _NUMBERS_ONLY.fullmatch(raw) and not value.exact:
            self._bad(line, f"the date {raw} can be read in two ways. Write the month as a word: 3 MAY 1701")
        elif value.high < gm.day_number(FIRST_YEAR, 1, 1) or value.low > gm.day_of(date.today()):
            self._bad(line, f"the date {raw} cannot be right for a register")
        return value

    @property
    def listed(self) -> set[int]:
        """Pictures of which somebody listed the acts, or wrote that there are none to list."""
        return {act.picture for act in self.acts} | {n for pages in self.pages if pages.state != SEARCHED for n in pages.pictures}

    @property
    def searched(self) -> list[Pages]:
        """Pictures on which somebody looked for one name only."""
        return [pages for pages in self.pages if pages.state == SEARCHED]

    @property
    def last(self) -> int:
        """The last picture that has a line."""
        return max(self.listed | {n for pages in self.searched for n in pages.pictures}, default=0)

    def left_open(self, pictures: range | None = None) -> list[int]:
        """Pictures without any line: of the whole book when its pictures are known, else up to the last one that has a line."""
        told = self.listed | {n for pages in self.searched for n in pages.pictures}
        return [n for n in pictures or range(1, self.last + 1) if n not in told]

    @cached_property
    def years(self) -> tuple[int, int] | None:
        found = [act.date.raw for act in self.acts if act.date.known]
        return vl.year_range(" ".join(found)) if found else None

    def recent(self, act: Act) -> bool:
        """True when people of this act may be living. Then no name is printed."""
        last = act.date.high
        if last >= gm.OPEN_HIGH and self.years:
            last = gm.day_number(self.years[1], 12, 31)  # no date: as young as the youngest act of the book
        return last > gm.day_of(date.today()) - int(tr.LIVING_YEARS * gm.YEAR)

    def looked_for(self, pages: Pages) -> str:
        """The name of an earlier search, unless the register is so young that this person may be living."""
        years = self.years or vl.year_range(self.book)
        return "one person (name hidden)" if years and years[1] > date.today().year - tr.LIVING_YEARS else pages.name

    def shown(self, act: Act) -> str:
        """An act for a message, with the line where it stands. Names of the last 110 years stay out."""
        what = f"{act.word} of the last {tr.LIVING_YEARS} years, names hidden" if self.recent(act) else act.shown()
        return f"{act.where}: {what}{'' if act.sure else ', not sure'} ({self.name}:{act.line})"


def to_open(acts: ActList, act: Act, option: str) -> str:
    """The command to run before the page of an act is read."""
    return f"archivist before read{option} --register {hio.quoted(acts.book)} --page m{act.picture:04d} --image FILE"


def _unknown_kind(row: dict[str, str]) -> str:
    if elsewhere := next((name for name in COLUMNS if _plain(row[name]) in KINDS), ""):
        return f"the word {_plain(row[elsewhere])} stands in the column {elsewhere} instead of kind. A tab is missing, or there is one too many"
    return f"the kind is not known. Write {', '.join(KINDS)}, or for whole pictures: {SEARCHED} NAME, {UNREADABLE}, {CLOSED}, {EMPTY}"


# --------------------------------------------------------------------------------------
# The whole list
# --------------------------------------------------------------------------------------

def check(acts: ActList) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """What must be corrected and what needs a second look, by line."""
    wrong = [*acts.wrong, *_same_place(acts.acts)]
    return sorted(wrong), sorted([*acts.doubts, *_skipped(acts.acts), *_two_readers(acts.acts), *_same_act(acts.acts), *_out_of_order(acts.acts)])


def _twins(a: Act, b: Act) -> bool:
    """Two children of the same parents in one act. Each has a line, and both lines have the number of the act."""
    return a.kind == b.kind != "wedding" and a.date == b.date and a.names["person"] != b.names["person"] and a.parents_of("person") == b.parents_of("person") != ""


def _same_place(acts: list[Act]) -> Iterator[tuple[int, str]]:
    seen: dict[tuple, Act] = {}
    for act in acts:
        first = seen.setdefault((act.picture, act.side, act.number, _plain(act.reader)), act)
        if first is not act and act.number and not _twins(first, act):
            yield act.line, f"{act.where} stands in line {first.line} already. Give each act of a side its own number"


def _apart(a: Act, b: Act) -> list[str]:
    """The columns in which two readers of one act do not agree: the day, or a first name."""
    apart = ["date"] if a.date.low > b.date.high or a.date.high < b.date.low else []
    return apart + [role for role in NAMES if role in a.keys and role in b.keys and gm.same_first_name(a.keys[role], b.keys[role]) is False]


def _two_readers(acts: list[Act]) -> Iterator[tuple[int, str]]:
    """Two readers of one act who do not agree."""
    seen: dict[tuple, list[Act]] = defaultdict(list)
    for act in (act for act in acts if act.number):
        place = seen[act.picture, act.side, act.number]
        found = [(len(apart), other.line, apart) for other in place if _plain(other.reader) != _plain(act.reader) for apart in [_apart(act, other)]]
        place.append(act)
        if found and min(found)[0]:
            _, line, apart = min(found)
            yield act.line, f"two readers do not agree on this act ({', '.join(apart)}). Compare it with line {line}, and read the page once more"


def _skipped(acts: list[Act]) -> Iterator[tuple[int, str]]:
    sides: dict[str, dict[int, Act]] = defaultdict(dict)
    for act in acts:
        if act.number:
            sides[act.side_of_picture].setdefault(act.number, act)
    for side, found in sides.items():
        last = max(found)
        if missing := set(range(1, last)) - set(found):
            yield found[last].line, f"{side} has an act {last}, but no act {spans(missing)}. Was an act left out?"


def _same_act(acts: list[Act]) -> Iterator[tuple[int, str]]:
    """The same day and the same names at another place."""
    seen: dict[tuple, Act] = {}
    for act in acts:
        names = tuple(key.full for role in NAMES if (key := act.keys.get(role)))
        if act.date.exact and len(names) > 1:
            first = seen.setdefault((act.kind, act.date.low, names), act)
            if first.where != act.where:
                yield act.line, f"has the same day and the same names as line {first.line}. Is this page photographed twice, or was the line copied by mistake?"


def _longest_rise(days: list[int]) -> list[int]:
    """Positions of the longest series of days that never goes back."""
    ends: list[int] = []
    last_at: list[int] = []
    before: list[int] = []
    for position, day in enumerate(days):
        at = bisect_right(ends, day)
        before.append(last_at[at - 1] if at else -1)
        ends[at:at + 1], last_at[at:at + 1] = [day], [position]
    out, at = [], last_at[-1] if last_at else -1
    while at >= 0:
        out.append(at)
        at = before[at]
    return out[::-1]


def _out_of_order(acts: list[Act]) -> Iterator[tuple[int, str]]:
    """Acts more than a month away from the acts around them. A row of such acts gives one message."""
    for kind in KINDS:
        row = sorted((act for act in acts if act.kind == kind and act.date.exact), key=lambda act: act.order)
        days = [act.date.low for act in row]
        good = _longest_rise(days)
        odd: list[tuple[int, str]] = []
        for position in sorted(set(range(len(row))) - set(good)):
            at = bisect_left(good, position)
            around = [row[good[i]] for i in (at - 1, at) if 0 <= i < len(good)]
            if min(abs(days[position] - act.date.low) for act in around) > OUT_OF_ORDER_DAYS:
                odd.append((position, " and ".join(act.date.raw for act in around)))
        for _, group in groupby(enumerate(odd), key=lambda pair: pair[1][0] - pair[0]):
            run = [found for _, found in group]
            first, last = row[run[0][0]], row[run[-1][0]]
            what = f"the date {first.date.raw} does" if first is last else f"the {len(run)} dates from here to line {last.line} (picture {last.picture}) do"
            yield first.line, f"{what} not fit the {kind}s next to it ({run[0][1]}). Misread, or is the book bound out of order?"


def summary(acts: ActList) -> str:
    kinds = Counter(act.kind for act in acts.acts)
    years = f", {' to '.join(dict.fromkeys(map(str, acts.years)))}" if acts.years else ""
    counts = ", ".join(hio.count(kinds[kind], kind, "other acts" if kind == "other" else "") for kind in KINDS if kinds[kind])
    return f"{acts.name}, {acts.book}: {hio.count(len(acts.acts), 'act')} on {hio.count(len({act.picture for act in acts.acts}), 'picture')}{years}{f' ({counts})' if counts else ''}."


# --------------------------------------------------------------------------------------
# The lists of a vault
# --------------------------------------------------------------------------------------

def folder_of(vault: Path) -> Path:
    return vault / FOLDER


def file_name(code: str) -> str:
    """PT/AUC/PAR/CNT14/3/7 -> CNT14_3_7.tsv"""
    short = any(map(vl.is_short, vl.register_codes(code)[:1]))
    return re.sub(r"\W+", "_", gm.strip_accents("" if short else vl.written_code(code)) or gm.strip_accents(code)).strip("_") + ".tsv"


def _files(folder: Path) -> list[Path]:
    return [path for path in sorted(folder.glob("*.tsv")) if not path.name.startswith(".")]


def all_lists(folder: Path) -> list[ActList]:
    """Every list in a folder. A list that cannot be read is an error, never an empty list."""
    return [ActList(path, f"{folder.name}/{path.name}") for path in _files(folder)]


def _names_of(path: Path) -> str:
    """The register as the first lines and the file name call it."""
    head = gm.decode_gedcom(hio.read_verified(path))[0][:2000]
    return " ".join([path.stem, *_BOOK.findall(head)[:1]])


def lists_for(vault: Path, code: str) -> list[ActList]:
    """The lists of one register. The code of a whole series finds the lists of all its books."""
    register, folder = vl.Register(code), folder_of(vault)
    return [ActList(path, f"{folder.name}/{path.name}") for path in _files(folder) if register.named_in(_names_of(path))]


# --------------------------------------------------------------------------------------
# Who stands in which act
# --------------------------------------------------------------------------------------

def fit(person: gm.NameKey, act: Act, role: str) -> int:
    """3: first name and surname. 2: the first name, and one side has no surname. 1: the first name only. 0: somebody else."""
    return max(_fit(person, one, role) for one in (act, *(other for other, _ in act.other_readings)))


def read_otherwise(people: list[gm.NameKey], act: Act) -> list[str]:
    """What must be read in its second sense, so that these people stand in the act: '"D.o" can be Domingos'."""
    told = []
    for person in people:
        role = max(sorted(act.keys), key=lambda role: fit(person, act, role), default="")
        best = fit(person, act, role) if role else 0
        if best > (_fit(person, act, role) if role else 0):
            told += next(words for other, words in act.other_readings if _fit(person, other, role) == best)
    return list(dict.fromkeys(told))


def _fit(person: gm.NameKey, act: Act, role: str) -> int:
    if role not in act.keys or not gm.same_first_name(person, act.keys[role]):
        return 0
    surnames = act.surnames(role)
    return 2 if not person.rest or not surnames else 3 if surnames_meet(person.rest, surnames) else 1


def fits(people: list[gm.NameKey], act: Act) -> list[int]:
    """How well each of these people fits into the act, every one in a role of their own."""
    out, free = [], set(act.keys)
    for person in people:
        best = max(sorted(free), key=lambda role: fit(person, act, role), default="")
        out.append(fit(person, act, best) if best else 0)
        if out[-1]:
            free.discard(best)
    return out


def in_years(act: Act, years: tuple[int, int]) -> bool:
    """An act without a date may be of any year."""
    return act.date.low <= gm.day_number(years[1], 12, 31) and act.date.high >= gm.day_number(years[0], 1, 1)


def find(acts: ActList, names: Iterable[str], years: tuple[int, int]) -> tuple[list[Act], list[Act]]:
    """(acts with these people, acts of these years where only a first name fits), the best ones first."""
    people = [written(name) for name in names]
    good, weak = [], []
    for act in acts.acts:
        levels = fits(people, act)
        if max(levels, default=0) == 3 or sum(level > 0 for level in levels) > 1:
            good.append((not in_years(act, years), -sum(levels), act.order, act))
        elif max(levels, default=0) == 2 and in_years(act, years):
            weak.append(act)
    return [found[-1] for found in sorted(good, key=lambda found: found[:-1])], weak
