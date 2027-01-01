#!/usr/bin/env python3
"""Does a shortened or translated text say anything that the old text does not say? `archivist same-facts OLD NEW`

Every name, number and date of the new text must stand in the old one. The rest is printed with its line. Dates count in
every usual form: "4 May 1700", "4 de maio de 1700", "1700-05-04", "aos quatro dias do mes de Mayo de mil e setecentos".
Exit code 0: everything stands in the old text. 1: something is new. 2: nothing could be compared.
Swap the two files to see what the new text leaves out.
It cannot see a changed relation ("nephew" for "son"), a lost "not", or names in a script without capital letters.
In a German text it also lists nouns, because they all begin with a capital letter.
Pure Python 3 standard library only. Zero network calls. Changes nothing.
"""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, field
from difflib import get_close_matches
import html
from itertools import pairwise
import json
from pathlib import Path
import re
import sys
from typing import Any, Callable, Iterable, Iterator
import unicodedata

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import doubts  # noqa: E402
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import number_words as nw  # noqa: E402
import vault_lookup as vl  # noqa: E402

NOTHING = "Nothing was compared."
SHOWN = 30  # findings that are printed and get a hint; --json lists them all

# --------------------------------------------------------------------------------------
# Dates and numbers
# --------------------------------------------------------------------------------------

_GLUE = r"(?:[\s,.]*\b(?:of|de|do|del|the|in|no|em|year|anno|ano|month|m[eê][sz]|dit[oa]|dias?|day)\b)*[\s,.]*"
_MONTH = r"\b((?:7|8|9|10|[Xx])\.?bro|[^\W\d_]{3,10})\b\.?"
_YEAR = r"(?<!\d)(\d{4})(?!\d)"
_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_NUMERIC = re.compile(r"(?<![\d/])(\d{1,2})[./-](\d{1,2})[./-](\d{4})(?![\d/])")
_DAY_FIRST = re.compile(rf"(?<![\d/.,-])(\d{{1,2}})(?:st|nd|rd|th|[ºoª]|\.[ºo])?{_GLUE}{_MONTH}(?:{_GLUE}{_YEAR})?")
_MONTH_FIRST = re.compile(rf"{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?(?![\d/-])(?:{_GLUE}{_YEAR})?")
_MONTH_YEAR = re.compile(rf"{_MONTH}{_GLUE}{_YEAR}")
_TWO_DAYS = re.compile(rf"(?<!\d)(\d{{1,2}})\s*(?:and|e|ou|or|to|a|&|,|-|–)\s*\d{{1,2}}{_GLUE}{_MONTH}")
_SAME_MONTH = re.compile(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th|[ºoª]|\.[ºo])?\s+(?:dias?\s+)?(?:do|de|of)\s+(?:the\s+)?(?:dit[oa]|mesm[oa]|same|said)\s+(?:m[eê][sz]|month)\b", re.IGNORECASE)
_NUMBER = re.compile(r"\d{1,3}(?:[.,\u00a0\u202f]\d{3})+(?!\d)|\d+[.,]\d+|\d+")
_LEAF = re.compile(r"(?<![\w.,/-])(\d{1,3})(?:\s?([rv])[º°]?(?!\w)|\s+(recto|verso)\b)", re.IGNORECASE)  # f. 33v, 33 verso
_LIST_NUMBER = re.compile(r"^([ \t>#*]*)\d{1,3}([.)]\s)", re.MULTILINE)
_ROMAN = re.compile(r"(?=[MDCLXVI])M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})")
_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_LINK = re.compile(r"(?:https?://|www\.|data:\w+/)[^\s<>\"')\]]+")
_FILE = re.compile(r"(?<![\w./-])[\w./-]*\w\.(?:md|txt|html?|json|ged|tsv|csv|pdf|docx|jpe?g|png|tiff?|py)\b", re.IGNORECASE)


def _month_key(word: str) -> str:
    """Mayo, Maio and May; Janeyro and Janeiro; Settembro and Setembro."""
    return re.sub(r"(.)\1", r"\1", gm.strip_accents(word).lower().replace("y", "i").replace(".", ""))


_MONTHS = {_month_key(word): number for word, number in gm.MONTHS.items()} | {"7bro": 9, "8bro": 10, "9bro": 11, "10bro": 12, "xbro": 12}


def _month(word: str) -> int:
    return _MONTHS.get(_month_key(word), 0)


def _roman(word: str) -> int:
    if not _ROMAN.fullmatch(word):
        return 0
    values = [_ROMAN_VALUES[letter] for letter in word]
    return sum(-value if value < following else value for value, following in zip(values, [*values[1:], 0]))


def full_dates(text: str) -> Iterator[tuple[int, int, set[tuple[int, int, int]]]]:
    """(start, end, {(year, month, day)}) of every date with day, month and year. 4/5/1700 can mean two days."""
    for m in _ISO.finditer(text):
        yield m.start(), m.end(), {(int(m[1]), int(m[2]), int(m[3]))}
    for m in _NUMERIC.finditer(text):
        yield m.start(), m.end(), {(int(m[3]), int(m[2]), int(m[1])), (int(m[3]), int(m[1]), int(m[2]))}
    for pattern, day, month in ((_DAY_FIRST, 1, 2), (_MONTH_FIRST, 2, 1)):
        for m in pattern.finditer(text):
            if m[3] and (number := _month(m[month])):
                yield m.start(), m.end(), {(int(m[3]), number, int(m[day]))}


# --------------------------------------------------------------------------------------
# Names
# --------------------------------------------------------------------------------------

_HEADING = re.compile(r"[ \t]*#")
_BLOCK = re.compile(r"</?(?:p|div|br|hr|h\d|li|ul|ol|dl|dt|dd|table|tr|td|th|section|article|title|figcaption|blockquote)\b[^>]*>", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")
_NAME = re.compile(r"[^\W\d_]+(?:[.'’][^\W\d_]+)*")
_JOINS = {"de", "da", "do", "das", "dos", "del", "della", "di", "von", "van", "la", "le"}  # Rosa da Silva is one name
# Words that begin a sentence, titles, days and peoples: written with a capital letter, but no names.
_NO_NAMES = frozenset((
    "a an the he she it they we you i his her its their our my this that these those there here in on at by for from with without of to as if when where while who whose which what why "
    "how and or but nor so yet not no only also both each every all any some many most few more one two three either neither other another such same after before since until during "
    "between about because although though however therefore then thus still now later earlier once again first second third last next is are was were be been has have had do does did "
    "may might can could will would should must see note nothing nobody somebody write read look use born baptised baptized married buried died son daughter child children wife husband "
    "father mother parents brother sister widow widower witness witnesses godfather godmother godparents saint st mr mrs miss dr sir king queen captain priest church parish book page "
    "image act record family village town city god birth baptism marriage wedding death burial source sources january february monday tuesday wednesday thursday friday saturday sunday "
    "easter christmas portuguese spanish french english german latin chinese russian italian dutch brazilian o os um uma ele ela eles elas em na nos nas por para com sem que quem qual "
    "quando onde como porque se mas ou e nem este esta estes estas esse essa isto isso aquele aquela seu sua seus suas depois antes durante entre sobre desde ate ainda ja tambem nao sim "
    "foi foram era eram ser estar ha havia tem tinha nasceu nasceo casou cazou morreu faleceu falleceo baptizado baptizada batizado batizada sepultado sepultada filho filha filhos "
    "filhas mulher marido pai mae pais irmao irma viuvo viuva testemunha testemunhas padrinho padrinhos madrinha padre dom dona sr sra nascimento baptismo batismo casamento obito "
    "enterro fonte fontes senhor senhora santo santa sao igreja freguesia livro folha imagem assento registo familia aldeia lugar vila cidade deus domingo segunda terca quarta quinta "
    "sexta sabado"
).split())


@dataclass(frozen=True)
class Fact:
    kind: str
    shown: str
    line: int
    keys: frozenset  # the old text must hold one of these


@dataclass
class Text:
    """The names, numbers and dates of a text."""

    facts: list[Fact] = field(default_factory=list)
    known: set = field(default_factory=set)
    runs: list[tuple[tuple[str, ...], str, int]] = field(default_factory=list)  # (words of one full name, as written, line)
    surname_first: list[tuple[str, ...]] = field(default_factory=list)  # Rosa Papoila, from "PAPOILA, Rosa"
    perhaps: list[str] = field(default_factory=list)  # one word with a capital letter at the start of a sentence


class _Lines:
    """The line that holds a position of a text."""

    def __init__(self, text: str, first: int) -> None:
        self.ends, self.first = [m.start() for m in re.finditer("\n", text)], first

    def number(self, position: int) -> int:
        return self.first + bisect_left(self.ends, position)

    def start(self, position: int) -> int:
        before = bisect_left(self.ends, position)
        return self.ends[before - 1] + 1 if before else 0


def read(text: str) -> Text:
    out, lines = Text(), text.splitlines()
    first = 0
    for number, line in enumerate([*lines, ""]):
        if not line.strip():
            if number > first:
                _read_paragraph(out, "\n".join(lines[first:number]), first + 1)
            first = number + 1
    return out


def _read_paragraph(out: Text, text: str, first: int) -> None:
    start = len(out.facts)

    def take(pattern: re.Pattern[str], rest: str, make: Callable[[re.Match[str]], tuple[str, set] | None]) -> str:
        """Note every fact of one kind and put dots in its place, so that its parts are not read a second time."""
        lines = _Lines(rest, first)

        def one(m: re.Match[str]) -> str:
            made = make(m)
            if not made:
                return m[0]
            out.facts.append(Fact(made[0], " ".join(m[0].split()).rstrip(" ,."), lines.number(m.start()), frozenset(made[1])))
            return re.sub(r"[^\n]", "·", m[0])
        return pattern.sub(one, rest)

    def date(year: Any, month: int, day: Any) -> tuple[str, set] | None:
        fits = month and int(day or 0) <= 31
        return ("date", {("date", int(year or 0), month, int(day or 0))}) if fits else None

    rest = take(_LINK, text, lambda m: ("link", {("link", m[0].rstrip(".,;:"))}))
    rest = take(_FILE, rest, lambda m: ("file", {("file", part) for part in (m[0].lower(), m[0].lower().rpartition("/")[2])}))
    rest = take(vl._CODE, rest, lambda m: ("code", {("code", *vl.register_codes(m[0])[0])}))
    rest = nw.in_figures(rest)
    first_days = [(0, month, int(m[1])) for m in _TWO_DAYS.finditer(rest) if (month := _month(m[2]))]  # 4 and 8 May
    same_month = [int(m[1]) for m in _SAME_MONTH.finditer(rest)]  # onze do dito mes
    rest = take(_ISO, rest, lambda m: date(m[1], int(m[2]) if 0 < int(m[2]) < 13 else 0, m[3]))
    rest = take(_NUMERIC, rest, lambda m: ("date", {("date", int(m[3]), b, a) for a, b in ((int(m[1]), int(m[2])), (int(m[2]), int(m[1]))) if 0 < b < 13 and 0 < a < 32}))
    rest = take(_DAY_FIRST, rest, lambda m: date(m[3], _month(m[2]), m[1]))
    rest = take(_MONTH_FIRST, rest, lambda m: date(m[3], _month(m[1]) if m[1][0].isupper() else 0, m[2]))
    rest = take(_MONTH_YEAR, rest, lambda m: date(m[2], _month(m[1]), 0))
    rest = _LIST_NUMBER.sub(r"\1·\2", rest)
    rest = take(_LEAF, rest, lambda m: ("side of a leaf", {("leaf", str(int(m[1])), (m[2] or m[3])[0].lower())}))
    rest = take(_NUMBER, rest, lambda m: ("number", _number_keys(m)))
    _names_in(out, rest, first)
    _parts_of_dates(out, out.facts[start:], first_days, same_month)


def _number_keys(m: re.Match[str]) -> set:
    """1,377 is also 1377 and 1.377. In 1700-10 the second number is also 1710."""
    plain = m[0].replace("\u00a0", ".").replace("\u202f", ".").replace(",", ".")
    keys = {plain.replace(".", "").lstrip("0") or "0"} if re.fullmatch(r"\d+|\d{1,3}(?:\.\d{3})+", plain) else set()
    keys |= {plain} if plain.count(".") == 1 else set()
    before = re.search(r"(\d\d)\d\d\s?[-–/]\s?$", m.string[max(0, m.start() - 8):m.start()])
    return {("number", key) for key in keys} | ({("number", before[1] + m[0])} if before and len(m[0]) == 2 else set())


def _parts_of_dates(out: Text, facts: list[Fact], first_days: list[tuple[int, int, int]], same_month: list[int]) -> None:
    """4 May 1700 also tells 4 May, May 1700 and 1700. A date without a year may belong to every year of its paragraph."""
    dates = {key[1:] for fact in facts for key in fact.keys if key[0] == "date"} | set(first_days)
    years = {year for year, _, _ in dates if year} | {int(key[1]) for fact in facts for key in fact.keys if key[0] == "number" and re.fullmatch(r"1\d{3}|20\d\d", key[1])}
    for own, month, day in dates:
        out.known |= {("date", year, month, d) for year in (0, own, *(() if own else years)) for d in (0, day, *same_month)} | {("number", str(day))}
    out.known |= {("number", str(year)) for year in years}
    for fact in facts:
        out.known |= fact.keys
        for key in fact.keys:
            if key[0] == "leaf":
                out.known.add(("number", key[1]))
            if key[0] == "code":
                out.known |= {key[:end] for end in range(3, len(key))} | {("number", part) for part in key[1:] if part.isdigit()} | {("word", gm.fold_word(part)) for part in key[1:] if part.isalpha()}


def _names_in(out: Text, text: str, first: int) -> None:
    lines, words = _Lines(text, first), list(_NAME.finditer(text))
    runs: list[list[re.Match[str]]] = []
    open_run = False
    for number, m in enumerate(words):
        word, value = _bare(m[0]), _roman(m[0])
        keys = {("word", gm.fold_word(word)), ("word", gm.strip_accents(word).lower())} | ({("number", str(value))} if value else set())
        month = _month(word) if word[0].isupper() else 0
        keys |= {("date", 0, month, 0)} if month else set()
        out.known |= keys
        if not word[0].isupper() or len(word) < 2 or gm.strip_accents(word).lower() in _NO_NAMES:
            open_run = open_run and m[0].lower() in _JOINS
            continue
        if _begins_a_sentence(text, lines, m.start()) and not _more_of_the_name(text, lines, words[number:number + 3]):
            out.perhaps.append(word)
        else:
            out.facts.append(Fact("date" if month else "name", word, lines.number(m.start()), frozenset(keys)))
        if not open_run or _without_joins(text[runs[-1][-1].end():m.start()]):
            runs.append([])
        runs[-1].append(m)
        open_run = True
    for run in runs:
        out.runs.append((_folded(run), " ".join(text[run[0].start():run[-1].end()].replace("/", " ").split()), lines.number(run[0].start())))
    out.surname_first += [_folded(b) + _folded(a) for a, b in pairwise(runs) if text[a[-1].end():b[0].start()].strip() == ","]


def _bare(word: str) -> str:
    """Rosa's is Rosa, d'Almeida is Almeida."""
    return re.sub(r"^[dlDL]['’](?=[^\W\d_a-z])|['’]s?$", "", word)


def _folded(run: list[re.Match[str]]) -> tuple[str, ...]:
    return tuple(gm.fold_word(_bare(m[0])) for m in run)


def _without_joins(between: str) -> str:
    return re.sub(rf"\b(?:{'|'.join(_JOINS)})\b", "", between).strip(" \t\n/")


def _begins_a_sentence(text: str, lines: _Lines, at: int) -> bool:
    """Is the word at `at` the first one of a sentence, a table cell or a list item, or does it stand in a heading?"""
    start = lines.start(at)
    if _HEADING.match(text, start):
        return True
    before = text[max(start, at - 40):at].rstrip(" \t\"“«'(*_[")
    if not before and start:  # a sentence may run on from the line above
        if _HEADING.match(text, lines.start(start - 1)):
            return True
        before = text[max(0, start - 40):start].rstrip()
    if before.endswith("."):
        return not re.search(r"(?<![^\W\d_])[^\W\d_a-z][^\W\d_]{0,2}\.$", before)  # D. Rosa, Sr. Melro
    return not before.strip("-–—") or before[-1] in "!?|#>*•"


def _more_of_the_name(text: str, lines: _Lines, words: list[re.Match[str]]) -> bool:
    """Rosa Papoila, Rosa da Silva: the next word has a capital letter too."""
    following = [w for w in words[1:] if w[0].lower() not in _JOINS][:1]
    if not following or _HEADING.match(text, lines.start(words[0].start())):
        return False
    return following[0][0][0].isupper() and not _without_joins(text[words[0].end():following[0].start()]) and gm.strip_accents(following[0][0]).lower() not in _NO_NAMES


# --------------------------------------------------------------------------------------
# The comparison
# --------------------------------------------------------------------------------------

def compare(old_text: str, new_text: str) -> dict[str, Any]:
    old, new = read(old_text), read(new_text)
    if not old.facts:
        raise ValueError(f"{NOTHING} The old text holds no name, number or date.")
    if not new.facts and not new.perhaps:
        raise ValueError(f"{NOTHING} The new text holds no name, number or date.")
    lines = new_text.splitlines()
    unknown = list(_once(fact for fact in new.facts if not fact.keys & old.known))
    found = [_found(fact.line, fact.kind, fact.shown, _hint(fact, old) if number < SHOWN else "", lines) for number, fact in enumerate(unknown)]
    strange = {fact.shown for fact in unknown if fact.kind == "name"}
    found += [_found(line, "name", shown, "Each word stands in the old text, but not together as one name.", lines) for shown, line in _put_together(old, new)]
    perhaps = [word for word in dict.fromkeys(new.perhaps) if ("word", gm.fold_word(word)) not in old.known and word not in strange]
    return {
        "compared": len(new.facts), "new": sorted(found, key=lambda item: item["line"]), "perhaps_names": perhaps, "remarks": list(_remarks(old_text, new_text)),
    }


def _once(facts: Iterable[Fact]) -> Iterator[Fact]:
    seen = set()
    for fact in facts:
        if (fact.kind, fact.shown) not in seen:
            seen.add((fact.kind, fact.shown))
            yield fact


def _put_together(old: Text, new: Text) -> Iterator[tuple[str, int]]:
    """Full names of the new text whose words the old text knows, but never in one name."""
    names: dict[str, set[tuple[str, ...]]] = {}
    for name in {*(words for words, _, _ in old.runs), *old.surname_first}:
        for word in name:
            names.setdefault(word, set()).add(name)
    seen = set()
    for words, shown, line in new.runs:
        if len(words) > 1 and words not in seen and all(("word", word) in old.known for word in words):
            seen.add(words)
            if not any(_in_order(words, name) for name in names.get(words[0], ())):
                yield shown, line


def _in_order(words: tuple[str, ...], run: tuple[str, ...]) -> bool:
    """Rosa Papoila is in Rosa Maria Papoila."""
    rest = iter(run)
    return all(word in rest for word in words)


def _found(line: int, kind: str, shown: str, hint: str, lines: list[str]) -> dict[str, Any]:
    whole = lines[line - 1] if line <= len(lines) else ""
    start = max(0, whole.find(shown) - 40)  # a paragraph is often one long line
    start = whole.find(" ", start) + 1 if start else 0
    return {"line": line, "kind": kind, "text": hio.clean_excerpt(shown, 100, ""), "hint": hint, "in_line": ("… " if start else "") + hio.clean_excerpt(whole[start:start + 140].strip(), 120, "")}


def _hint(fact: Fact, old: Text) -> str:
    """What the old text has in its place."""
    near: list[str] = []
    if fact.kind == "date":
        (_, year, month, day), *_ = sorted(fact.keys)
        for other in old.facts:
            near += [other.shown for key in other.keys if key[0] == "date" and sum((year and key[1] == year, key[2] == month, day and key[3] == day)) >= 2]
    elif fact.kind == "name":
        near = get_close_matches(fact.shown, sorted({other.shown for other in old.facts if other.kind == "name"}), 1, 0.7)
    return f"The old text has {' and '.join(dict.fromkeys(near[:2]))}." if near else ""


def _remarks(old_text: str, new_text: str) -> Iterator[str]:
    if (doubt := doubts.doubt_in(old_text)) and not doubts.doubt_in(new_text):
        yield f"The old text holds a doubt, the new one none: \"{hio.clean_excerpt(doubt, 140, '')}\" If you keep that statement, keep the doubt."
    if any(unicodedata.category(c) == "Lo" and c not in "ªº" for c in new_text):
        yield "Names in letters without capitals, such as Chinese, were not compared. Read them yourself."


def plain_text(path: Path) -> str:
    """The text of a file; from a web page without its tags. The line numbers stay."""
    if path.is_dir():
        raise ValueError(f"{NOTHING} {path} is a folder. Give two text files.")
    if path.suffix.lower() in {".ged", ".gedcom"}:
        raise ValueError(f"{NOTHING} {path} is a family tree, and this compares two texts. Compare two trees with: archivist gedcom stage-b-preflight --before FILE --after FILE")
    try:
        text = hio.read_text_verified(path)
    except UnicodeDecodeError:
        raise ValueError(f"{NOTHING} {path} is no plain text. Save its text in a text file and give that file.") from None
    if path.suffix.lower() in {".html", ".htm"}:
        text = hio.without_hidden_parts(text, lambda part: "\n" * part.count("\n"))
        text = html.unescape(_without_tags(_TAG, " ", _without_tags(_BLOCK, " | ", text)))
    return text


def _without_tags(tags: re.Pattern[str], put: str, text: str) -> str:
    end = text.rfind(">") + 1  # no tag ends behind it, and on a broken page the search from every "<" to the end would take minutes
    return tags.sub(lambda m: put + "\n" * m[0].count("\n"), text[:end]) + text[end:]


def format_result(report: dict[str, Any], old: Path, new: Path) -> str:
    found, compared = report["new"], hio.count(report["compared"], "name, number or date", "names, numbers and dates")
    lines = [f"{compared} in {new}. {hio.count(len(found), 'does', 'do')} not stand in {old}." if found else f"{compared} in {new}. All of them stand in {old}."]
    for item in found[:SHOWN]:
        lines.append(f"- line {item['line']}, {item['kind']}: {item['text']}{'. ' + item['hint'] if item['hint'] else ''}")
        lines.append(f"    {item['in_line']}")
    if len(found) > SHOWN:
        lines.append(f"... and {len(found) - SHOWN} more. The same command with --json lists them all.")
    if found:
        lines.append("A text that only shortens or translates adds nothing. Take these out, or show where the old text says them.")
    if report["perhaps_names"]:
        lines.append(f"At the start of a sentence, so perhaps names that are new: {', '.join(report['perhaps_names'][:12])}{', …' if len(report['perhaps_names']) > 12 else ''}.")
    lines += report["remarks"]
    lines.append("This compares names, numbers and dates only. It cannot see a changed relation (\"nephew\" for \"son\") or a lost \"not\". Swap the two files to see what the new text leaves out.")
    return "\n".join(lines)


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    p = hio.Parser(prog="archivist same-facts", description="Names, numbers and dates of a shortened or translated text that do not stand in the old text. In German it also lists nouns.")
    p.add_argument("old", type=Path, metavar="OLD", help="The text from which the new one was made.")
    p.add_argument("new", type=Path, metavar="NEW", help="The shortened or translated text.")
    p.add_argument("--json", action="store_true", help="Print JSON.")
    args = p.parse_args(argv)
    try:
        report = compare(plain_text(args.old), plain_text(args.new))
    except OSError as exc:
        raise ValueError(f"{NOTHING} {hio.reason_of(exc)}") from exc
    print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else format_result(report, args.old, args.new))
    return 1 if report["new"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
