#!/usr/bin/env python3
"""Read-only GEDCOM model for the guard tools: dates with bounds, name keys, people and families.

- A date is kept as the first and the last day it can mean, so ABT, BEF, AFT, BET, dual years
  and "1712" never look like one certain day.
- A name key folds old Portuguese spellings and abbreviations (Frz, Glz, Roiz, Ant.o, M.a) for
  comparison only. Reports always show the name as it stands in the file.
- A date on hold is written `2 _DISPUTED_DATE 3 MAY 1750` in place of `2 DATE`. It is still tested, but never proves an error.
- A date that somebody gave up can stay as `2 _PREVIOUS_DATE 3 MAY 1750` beside the new one. No test uses it, but `readback` and `before publish` know it again on a website or in a copy.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from functools import lru_cache
import html
from itertools import combinations
from pathlib import Path
import re
import sys
import unicodedata
from typing import Iterable, Iterator

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import harness_io as hio  # noqa: E402

OPEN_LOW = -(10 ** 9)
OPEN_HIGH = 10 ** 9
YEAR = 365.2425

# --------------------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------------------

_MONTH_WORDS = {
    1: "jan january janeiro enero ene",
    2: "feb february fevereiro fev febrero",
    3: "mar march marco marzo",
    4: "apr april abril abr",
    5: "may maio mai mayo",
    6: "jun june junho junio",
    7: "jul july julho julio",
    8: "aug august agosto ago",
    9: "sep sept september setembro set septiembre",
    10: "oct october outubro out octubre",
    11: "nov november novembro noviembre",
    12: "dec december dezembro dez diciembre dic",
}
MONTHS = {word.upper(): number for number, words in _MONTH_WORDS.items() for word in words.split()}
MONTH_NAMES = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()

_CALENDAR = re.compile(r"^(?:@#D([A-Z ]+?)@|(GREGORIAN|JULIAN|FRENCH_R|HEBREW)\b)\s*(.*)$")
_BETWEEN = re.compile(r"^(?:BET(?:WEEN)?\.?|ENTRE)\s+(.+?)\s+(?:AND|E|TO|-)\s+(.+)$")
_FROM_TO = re.compile(r"^FROM\s+(.+?)\s+TO\s+(.+)$")
_YEAR_SPAN = re.compile(r"^(\d{3,4})\s*[-–]\s*(\d{3,4})$")
_BEFORE = re.compile(r"^(?:BEF(?:ORE)?\b\.?|ANTES DE|ATE\b|TO\b|<)\s*(.+)$")
_AFTER = re.compile(r"^(?:AFT(?:ER)?\b\.?|DEPOIS DE|APOS\b|FROM\b|>)\s*(.+)$")
_ABOUT = re.compile(
    r"^(?:(?:ABT|ABOUT|CIRCA|CALC|CAL|CA|EST|INT|APPROX|APROX|C)\b\.?|C(?=\d)|CERCA DE|POR VOLTA DE|~)\s*(.+)$"
)
_DAY_MONTH_YEAR = re.compile(r"^(?:(?:(\d{1,2})\s+)?([A-Z]+)\.?\s+)?(\d{3,4})(?:/(\d{1,4}))?\s*(B\.?\s?C\.?(?:E\.?)?)?$")
_MONTH_DAY_YEAR = re.compile(r"^([A-Z]+)\.?\s+(\d{1,2}),?\s+(\d{4})$")
_ISO = re.compile(r"^(\d{4})-(\d{1,2})(?:-(\d{1,2}))?$")
_NUMERIC = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$")


@dataclass(frozen=True, slots=True)
class DateValue:
    """One written date as the first (`low`) and last (`high`) day it can mean.

    `ymd` is set only when the text names one certain day. `approx` marks ABT, EST, CAL and INT:
    their bounds are a guess with a margin, so they never prove an error.
    """

    raw: str
    low: int = OPEN_LOW
    high: int = OPEN_HIGH
    ymd: tuple[int, int, int] | None = None
    approx: bool = False
    problem: str = ""

    @property
    def exact(self) -> bool:
        return self.ymd is not None

    @property
    def known(self) -> bool:
        return self.low > OPEN_LOW or self.high < OPEN_HIGH

    @property
    def closed(self) -> bool:
        """Both ends are known. "BEF 1700" and "AFT 1700" are open on one side."""
        return self.low > OPEN_LOW and self.high < OPEN_HIGH

    @property
    def sure(self) -> bool:
        """It may prove something: no guess, a day that the calendar has, and an end that is not before the beginning."""
        return self.known and not self.approx and not self.problem and self.low <= self.high


def day_number(year: int, month: int, day: int, *, julian: bool = False) -> int:
    """Julian Day Number, so that dates of both calendars can be compared."""
    shift = (14 - month) // 12
    y = year + 4800 - shift
    m = month + 12 * shift - 3
    days = day + (153 * m + 2) // 5 + 365 * y + y // 4
    return days - 32083 if julian else days - y // 100 + y // 400 - 32045


def day_of(value: date) -> int:
    return day_number(value.year, value.month, value.day)


def _calendar(day: int) -> date:
    """Python knows only the years 1 to 9999, so a day outside them counts as the first or the last one."""
    return date.fromordinal(min(max(1, day - 1721425), date.max.toordinal()))


def year_of(day: int) -> int:
    """The Gregorian year of a Julian Day Number."""
    return _calendar(day).year


def day_text(day: int) -> str:
    """A Julian Day Number as GEDCOM writes it, such as 31 DEC 1702."""
    found = _calendar(day)
    return f"{found.day} {MONTH_NAMES[found.month - 1]} {found.year}"


def years_earlier(day: int, years: int) -> int:
    """The same day of the calendar so many years before. The 29th of February becomes the 1st of March."""
    found = _calendar(day)
    year = found.year - years
    return day_number(year, *((3, 1) if (found.month, found.day) == (2, 29) and _month_length(year, 2, False) == 28 else (found.month, found.day)))


def years_between(first: int, last: int) -> float:
    """Years by the calendar. On the 14th birthday it is 14, however the leap years fall."""
    if first > last:
        return -years_between(last, first)
    if last - first > 10 ** 6:  # one side is open
        return (last - first) / YEAR
    full = year_of(last) - year_of(first)
    full -= years_earlier(first, -full) > last
    return full + (last - years_earlier(first, -full)) / 367


def _month_length(year: int, month: int, julian: bool) -> int:
    if month == 2:
        leap = year % 4 == 0 and (julian or year % 100 != 0 or year % 400 == 0)
        return 29 if leap else 28
    return 30 if month in (4, 6, 9, 11) else 31


def _dual_year(year: int, second: str) -> int:
    """1731/32 -> 1732, 1699/00 -> 1700, 1740/1 -> 1741."""
    if len(second) >= len(str(year)):
        return int(second)
    step = 10 ** len(second)
    later = year - year % step + int(second)
    return later if later >= year else later + step


def _whole_period(raw: str, first: tuple[int, int | None, int | None], last_year: int, julian: bool) -> DateValue:
    """Bounds for a day, a month or a year; `last_year` differs from the year only for 1731/32."""
    year, month, day = first
    if day is not None and month is not None:
        if not 1 <= day <= _month_length(year, month, julian):
            low = day_number(year, month, 1, julian=julian)
            return DateValue(raw, low, low + 44, problem="no-such-day")
        low = day_number(year, month, day, julian=julian)
        if last_year == year:
            return DateValue(raw, low, low, ymd=(year, month, day))
        return DateValue(raw, low, day_number(last_year, month, min(day, 28), julian=julian) + 3)
    first_month, last_month = (month, month) if month else (1, 12)
    low = day_number(year, first_month, 1, julian=julian)
    high = day_number(last_year, last_month, _month_length(last_year, last_month, julian), julian=julian)
    return DateValue(raw, low, high)


def _numeric_date(raw: str, first: int, second: int, year: int) -> DateValue:
    """14/05/1750 is clear. 04/05/1750 may be April or May, so both days stay possible."""
    options = [(year, m, d) for d, m in {(first, second), (second, first)} if m <= 12 and 1 <= d <= _month_length(year, m, False)]
    if not options:
        return DateValue(raw, problem="not-understood")
    days = sorted(day_number(*o) for o in options)
    return DateValue(raw, days[0], days[-1], ymd=options[0] if len(options) == 1 else None)


def _other_calendar(raw: str, name: str, body: str) -> DateValue:
    """French Republican and Hebrew years become safe Gregorian bounds."""
    years = re.findall(r"\d{1,4}", body)
    if name.startswith("FRENCH") and years and int(years[-1]) <= 20:
        year = 1791 + int(years[-1])
        return DateValue(raw, day_number(year, 9, 20), day_number(year + 1, 9, 25))
    if name.startswith("HEBREW") and years and int(years[-1]) >= 3762:
        year = int(years[-1]) - 3761
        return DateValue(raw, day_number(year, 8, 30), day_number(year + 1, 10, 31))
    return DateValue(raw, problem="not-understood")


def _parse_single(raw: str, text: str) -> DateValue:
    calendar = _CALENDAR.match(text)
    name, body = ("GREGORIAN", text) if not calendar else ((calendar[1] or calendar[2]).strip(), calendar[3].strip())
    if name not in {"GREGORIAN", "JULIAN"}:
        return _other_calendar(raw, name, body)
    julian = name == "JULIAN"
    body = re.sub(r"\b(?:DE|DEL|OF)\b\s*", "", body).strip()
    if m := _ISO.match(body):
        year, month, day = int(m[1]), int(m[2]), int(m[3]) if m[3] else None
        return _whole_period(raw, (year, month, day), year, julian) if 1 <= month <= 12 else DateValue(raw, problem="not-understood")
    if m := _NUMERIC.match(body):
        return _numeric_date(raw, int(m[1]), int(m[2]), int(m[3]))
    if m := _MONTH_DAY_YEAR.match(body):
        body = f"{m[2]} {m[1]} {m[3]}"
    m = _DAY_MONTH_YEAR.match(body)
    if not m or (m[2] and m[2] not in MONTHS):
        return DateValue(raw, problem="not-understood")
    year = 1 - int(m[3]) if m[5] else int(m[3])
    month, day = MONTHS.get(m[2] or ""), int(m[1]) if m[1] else None
    last_year = _dual_year(year, m[4]) if m[4] else year
    if last_year == year + 1 and month and month <= 3:
        year = last_year  # 11 FEB 1731/32: the year began on 25 March, so this is 1732.
    return _whole_period(raw, (year, month, day), max(year, last_year), julian)


def _margin(value: DateValue) -> int:
    """How far an ABT or EST date may be off: ten years for a year, one year for a full day."""
    span = value.high - value.low
    return 366 if span == 0 else 731 if span < 60 else 3653


@lru_cache(maxsize=65536)
def parse_date(raw: str) -> DateValue:
    """Parse any GEDCOM date phrase. Never raises: text it cannot read keeps open bounds."""
    text = strip_accents(" ".join(raw.split())).upper()
    if not text or text.startswith("("):
        return DateValue(raw, problem="not-understood")
    if m := _BETWEEN.match(text) or _FROM_TO.match(text) or _YEAR_SPAN.match(text):
        first, last = _parse_single(raw, _bare(m[1])), _parse_single(raw, _bare(m[2]))
        return DateValue(raw, first.low, last.high, problem=first.problem or last.problem)
    if m := _BEFORE.match(text):
        end = _parse_single(raw, _bare(m[1]))
        return DateValue(raw, OPEN_LOW, end.high, problem=end.problem)
    if m := _AFTER.match(text):
        start = _parse_single(raw, _bare(m[1]))
        return DateValue(raw, start.low, OPEN_HIGH, problem=start.problem)
    if text.endswith("?"):
        text = "ABT " + text.rstrip("? ")
    if m := _ABOUT.match(text):
        near = _parse_single(raw, _bare(re.sub(r"\s*\(.*$", "", m[1])))
        if not near.known:
            return DateValue(raw, approx=True, problem=near.problem)
        return DateValue(raw, near.low - _margin(near), near.high + _margin(near), approx=True, problem=near.problem)
    return _parse_single(raw, text)


def dates_named(raw: str) -> list[DateValue]:
    """The dates that stand in the text itself: "BEF 1700" names 1700, "BET 1700 AND 1710" names both years, "1700" names itself."""
    text = strip_accents(" ".join(raw.split())).upper().rstrip("? ")
    if m := _BETWEEN.match(text) or _FROM_TO.match(text) or _YEAR_SPAN.match(text):
        return [_parse_single(raw, _bare(part)) for part in (m[1], m[2])]
    m = _BEFORE.match(text) or _AFTER.match(text) or _ABOUT.match(text)
    return [_parse_single(raw, _bare(re.sub(r"\s*\(.*$", "", m[1]) if m else text))]


def _bare(text: str) -> str:
    """Drop a second qualifier, as in BET ABT 1700 AND 1710."""
    m = _ABOUT.match(text)
    return m[1] if m else text


# --------------------------------------------------------------------------------------
# Names
# --------------------------------------------------------------------------------------

# Written form -> modern form. Dots matter only where the form without dots is another word.
_ABBREVIATIONS = {
    "antonio": "ant anto antt antto antonyo",
    "antonia": "anta antta",
    "maria": "ma mara mra marja mria m.ia",
    "manuel": "mel mnel manl manel mael manoel",
    "joao": "j.o joam jono johao joa joan jeam jao jhoao jhoam jhoan i.o y.o",
    "jose": "j.e je joze jozeph joseph jph jos josef josefe jusef jusepe juse jusep jusefe",
    "francisco": "fro frco fran.co franco. fco franc fransisco franc.o franc.co fran.o",
    "francisca": "frca fran.ca fca fransisca franc.a franc.ca fran.a",
    "domingos": "d.os domos dgos domgos",
    "domingas": "d.as domas dgas domgas",
    "pedro": "p.o p.ro pero",
    "sebastiao": "seb sebam sebao sebastiam sbam sbao bastiao sabastiao seb.tam",
    "goncalo": "g.lo g.co gco glo gonco g.o",
    "jeronimo": "jmo jeromo jermo hieronimo hiermo jero jrmro jrm.o",
    "jeronima": "jma jeroma jerma hieronima hierma",
    "lourenco": "l.co lourco loureco lourenso",
    "miguel": "mgel migl mig.el migel",
    "margarida": "margda mgda marga marda margaida",
    "madalena": "magdalena madanela magdanela madaglena madala mag.da magda mad.a",
    "catarina": "c.na cata catna catherina catharina caterina cn.a chatarina chaterina cat.ra catra cathra cna catrina",
    "isabel": "izel isel iz.el ysabel izabel isabela iz.a iza isa isabe",
    "bernardo": "berndo bernado",
    "bernarda": "bernda",
    "barbara": "barb.a barbora barb.ra barbr.a",
    "custodio": "custo costodio",
    "custodia": "custa",
    "agostinho": "agost.o agto ago agustinho",
    "alexandre": "alexe",
    "afonso": "affo af.o a.o",
    "andre": "and.e",
    "vicente": "vte victe visente",
    "joaquim": "joaqm joachim",
    "joaquina": "joaqna joachina",
    "pascoal": "paschoal pasqual",
    "pascoa": "paschoa pasqua",
    "teresa": "tha thera thereza taresa tareja",
    "brigida": "brizida brisida brisda briseda",
    "ines": "ignes ignez",
    "bartolomeu": "bertolameu bertolameo bartolameu bartolameo bartolomeo b.meu",
    "ursula": "ursela ursola",
    "marcelina": "marsalina marcalina",
    "josefa": "josepha jozepha",
    "filipe": "felipe phelipe philippe felippe",
    "manuela": "manoela",
    "caetano": "caietano caitano caet.o",
    "caetana": "caietana caitana caet.a",
    "engracia": "ingracia emgracia",
    "belchior": "melchior",
    "gregorio": "grigorio",
    "diogo": "dgo di.o",
    "mateus": "matheos mateos",
    "fernandes": "frz fernz frnz fez fz ferz ferns fernes fernandez frez fres frs friz fris fern.des",
    "goncalves": "glz gllz glez gles gonz gonsz glvz gonces gonsalves gonzalves gls gz",
    "rodrigues": "roiz rois roz rodz rz rrz rodriges rodrigs rods rodrs riz",
    "alves": "alz alvz alvs alvares alvrz alvarez alvez alures alurez alvres alveres alvis aluis",
    "martins": "miz mrz martz mriz martinz martis martinis",
    "pires": "piz pirz pz priz pris prz p.es pyz pis",
    "pereira": "pera perra pra p.ra per.a",
    "peres": "perz perez",
    "lopes": "lopz lpz",
    "gomes": "gomz goz gmz gom.",
    "marques": "marqz marqs mqs marq. marqes marges",
    "simoes": "simz simois simoens simoins smz simonis simoniis simoi",
    "domingues": "domingz dmz dgz dom.es d.es d.ez d.oz dominges",
    "dias": "diz dis",
    "nunes": "nunz",
    "mendes": "mendz mdes",
    "antunes": "antz antunz",
    "henriques": "hrz henrz henriqz anriques",
    "esteves": "estez estevz est.es",
    "cardoso": "cardz card.o",
    "carvalho": "carvo carvlho",
    "carvalha": "carva",
    "conceicao": "concam concao",
    "oliveira": "olivra oliva. oliv.a olvra oliv.ra olra doliveira doliura dolivra dolivera olivera",
    "ferreira": "ferra frra ferr.a fr.a f.ra fer.a",
    "silva": "s.a sva dasilva",
    "santos": "stos",
    "santo": "sto",
    "ribeiro": "ribro rib.o",
    "ribeira": "ribra rib.a",
    "teixeira": "teixra txra teixa texra",
    "almeida": "almda dalmda dalmeida",
    "nogueira": "nogra",
    "loureiro": "lour.o lourro",
    "fonseca": "fonsca fonca",
    "quaresma": "coresma",
    "figueiredo": "figdo",
    "leonor": "lianor lionor leanor",
    "beatriz": "brites britis briatis",
    "cristovao": "xpao xpovao xptovao",
    "gaspar": "g.ar gpar gasp.ar",
    "cecilia": "sisilia sesilia cisilia cicilia cesilia",
    "inacio": "inasio ign.o",
    "apolonia": "polonia pelonia",
    "filipa": "felipa",
    "estevao": "stevao",
    "nicolau": "nicolao niculao",
    "batista": "bapta bauta bautista",
    "jorge": "jorze jorse jorgue jorije gorge george jorje jorie",
    "monteiro": "montro monro",
    "monteira": "montra",
    "cruz": "crux",
    "sa": "saa",
    "moco": "moso",
    "velho": "v.o",
    "sebastiana": "bastiana sabastiana",
    "inacia": "ign.a",
    "alvaro": "alv.o alu.o alvro",
    "baltasar": "b.ar baltesar",
    "tome": "tomee",
    "simao": "sim.o",
    "onofre": "inofre ignofre",
    "lourenca": "l.ca lour.ca",
    "anes": "enes eanes",
    "correia": "corra",
    "vaz": "vaaz",
    "sousa": "sosa soza",
    "migueis": "migeis migues miguis",
    "moreira": "mor.a",
    "branco": "br.co",
    "branca": "br.ca",
    "senhora": "sen.ra snra",
}
_EXPAND = {form: modern for modern, forms in _ABBREVIATIONS.items() for form in forms.split()}
# These mean a first name only where a first name stands: "C.a Jorge" is Catarina, and "Ana da C.a" can be Cunha or Costa.
_FIRST = {"c.a": "catarina", "d.o": "diogo", "r.o": "rodrigo", "martim": "martinho", "joane": "joao", "joanne": "joao", "johane": "joao", "johanne": "joao"}
# Short forms with a second sense. The tables give the usual one, and a comparison has to try the other one too.
_SECOND_SENSE = {"d.o": "Domingos", "l.ca": "Luzia", "mor.a": "Moura"}
# A raised ending: "Camarn.ra", "Pinhr.o" and "Caldr.a" are Camarneira, Pinheiro and Caldeira. "Pedr.a" and "Mour.a" stay, because they can be whole words.
_RAISED = re.compile(r"(\w{3,})\.r([oa])|(\w+(?:l[dmtuv]|[ln]h|r[bntuv]))r\.([oa])")
_WHOLE = frozenset("alexandra alvaro castro isidro leandro pedra pedro sandra".split())

_SPELLING = tuple(
    (re.compile(pattern), repl)
    for pattern, repl in (
        (r"[pf]h", "f"), (r"th", "t"), (r"chr", "cr"), (r"y", "i"), (r"z", "s"), (r"mp(?=[tc])", "n"),
        (r"^h", ""), (r"^i(?=[aeou]..)", "j"), (r"j(?=[^aeiou])", "i"), (r"^u(?=[aeiou])", "v"), (r"^v(?=[^aeiou])", "u"), (r"gu(?=[ao])", "g"), (r"qu(?=[ao])", "c"),
        (r"([bcdfgklmnprst])\1", r"\1"), (r"(?:(?<=[aeiour])|(?<=.l))u(?=[aeio])", "v"), (r"gn", "n"), (r"[cp]t", "t"), (r"am$", "ao"),
        (r"(?<=[ao])ens$", "es"), (r"aes$", "ais"), (r"(?:oes|oins)$", "ois"), (r"ea$", "eia"), (r"(?<=\w{3})aa$", "ao"), (r"(?<=[aeiou])m(?=[cdfgjlqrstvz])", "n"),
    )
)
_WORD = re.compile(r"[^\W\d_]+(?:\.[^\W\d_]+)*\.?")
_ASIDE = re.compile(r"\([^)]*\)?|\[[^\]]*\]?|[\"“”«»][^\"“”«»]*[\"“”«»]?")
_ALTERNATIVE = re.compile(r"\s(?:ou|or|alias|ali[aá]s|vulgo|aka)\s", re.IGNORECASE)


def strip_accents(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))


def _respell(word: str) -> str:
    for pattern, repl in _SPELLING:
        word = pattern.sub(repl, word)
    return word


@lru_cache(maxsize=65536)
def fold_word(word: str) -> str:
    """One word in its comparison form: `M.el`, `Manoel` and `Manuel` give the same text."""
    low = re.sub("(?<=.[^a])ã$", "ão", word.lower())  # Simã is Simão, but Saã is Sá
    low = strip_accents(re.sub("([ãẽĩõũ])(?=[b-df-hj-np-tv-z])", r"\1n", low)).lower()  # Fernãdes, Martĩs
    plain = low.replace(".", "")
    respelled = _respell(plain)
    for form in (low, low.rstrip("."), plain, plain.replace("u", "v"), respelled):
        if form in _EXPAND:
            return _respell(_EXPAND[form])
    if (m := _RAISED.fullmatch(low.rstrip("."))) and plain not in _WHOLE:
        stem = re.sub("[gq]$", r"\g<0>u", m[1] or m[3])  # Fig.ra is Figueira
        return _respell(f"{stem}eir{m[2] or m[4]}")
    return respelled


def is_short_form(word: str) -> bool:
    """`Ant.`, `Fran.co` and `Roiz` leave letters out. `Manoel` and `Thome` are only old spellings."""
    low = strip_accents(word.lower())
    full = next((table[form] for form in (low, low.rstrip(".")) for table in (_EXPAND, _FIRST) if form in table), "")
    return len(full) > len(low.replace(".", "")) + 1


def _words(text: str) -> frozenset[str]:
    """Words as written and in their comparison form, because folding changes some of them ("incognito", "y")."""
    return frozenset(text.split()) | {fold_word(w) for w in text.split()}


PARTICLES = _words("de da do das dos d e a o as os del della di la le y von van")
TITLES = _words(
    "padre pe frei fr dom dona doutor dr dra alferes capitao cap sargento licenciado ldo bacharel reverendo revdo "
    "senhor senhora sr sra snr mr mrs miss dor capam cappam captam cpam sargto lecenciado rdo"
)
GENERATION_MARKS = _words("moco velho novo junior jr filho senior")
UNKNOWN_NAME_WORDS = _words("unknown desconhecido desconhecida incognito incognita ignorado ignorada nn unnamed")
_KIN_WORDS = _words("pai mae pais father mother parents parent")
UNKNOWN_WORDS = (UNKNOWN_NAME_WORDS - {"n"}) | _words(
    "private privado living nome name surname apelido sobrenome crianca menino menina filho filha child infant baby stillborn son "
    "daughter wife mulher husband marido"
)


@dataclass(frozen=True, slots=True)
class NameKey:
    """Comparison form of a name. `first` and `rest` leave out particles, titles and nicknames.

    `marks` keeps what tells namesakes apart: "o moço", "o velho", "2.º".
    """

    raw: str
    first: str
    rest: tuple[str, ...]
    marks: frozenset[str]
    aside: frozenset[str]

    @property
    def words(self) -> tuple[str, ...]:
        return ((self.first,) if self.first else ()) + self.rest

    @property
    def full(self) -> str:
        """First name and surnames, with Cardoso and Cardosa treated alike."""
        return " ".join((self.first, *(re.sub(r"[ao]$", "", w) if len(w) > 3 else w for w in self.rest)))

    @property
    def usable(self) -> bool:
        """At least a first name and one more word, none of them a placeholder."""
        return bool(self.first and self.rest) and self.first != "n" and not UNKNOWN_WORDS & set(self.words)

    @property
    def nobody(self) -> bool:
        """The name only says that the person is unknown: "Unknown /Silva/", "N. N.", "Pai incógnito"."""
        return self.first in UNKNOWN_NAME_WORDS or self.first in _KIN_WORDS and bool(UNKNOWN_NAME_WORDS & set(self.rest))


def _plain_signs(text: str) -> str:
    text = unicodedata.normalize("NFC", text)  # some programs write ã as two signs
    return re.sub(r"\.?ª", ".a", re.sub(r"\.?º", ".o", text)).replace("’", "'")


def _written_words(text: str) -> list[str]:
    return _WORD.findall(re.sub(r"\b[dD]'", " ", _plain_signs(text)))


def fold_words(text: str) -> list[str]:
    return [fold_word(w) for w in _written_words(text)]


def _name_words(text: str) -> list[str]:
    """The words of one name without titles and particles. Some short forms count as a first name only, and "D.o" is Diogo there, not "do"."""
    words: list[str] = []
    for written in _written_words(text):
        word = fold_word(written)
        if not words:
            word = _FIRST.get(written.lower(), word)
        if word and word not in PARTICLES and word not in TITLES:
            words.append(word)
    return words


@lru_cache(maxsize=65536)
def other_senses(name: str) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """This name with its unclear short forms in their second sense, and which ones these are: (("Domingos Melro", ('"D.o" can be Domingos',)),).

    "D.o" is a first name only at the head of a name. Behind another word it is "do".
    """
    text = _plain_signs(name)
    unclear = [(m, sense) for i, m in enumerate(_WORD.finditer(text)) if (sense := _SECOND_SENSE.get(m[0].lower())) and (i == 0 or m[0].lower() != "d.o")]
    found = []
    for number in range(1, len(unclear) + 1):
        for chosen in combinations(unclear, number):
            other = text
            for m, sense in reversed(chosen):
                other = other[: m.start()] + sense + other[m.end() :]
            found.append((other, tuple(f'"{m[0]}" can be {sense}' for m, sense in chosen)))
    return tuple(found)


_ROMAN_NUMBER = re.compile(r"[IVX]+")
_NO_FIRST_NAME = PARTICLES | GENERATION_MARKS | UNKNOWN_WORDS


@lru_cache(maxsize=65536)
def name_parts(raw: str) -> tuple[str, str, str]:
    """(first names, surname, what stands behind it). In "/Chan/ Siu Ming" the first names come last, as in the name of a person in China or Hungary."""
    given, _, rest = raw.partition("/")
    surname, _, behind = rest.partition("/")
    if fold_words(surname) and not fold_words(_ASIDE.sub(" ", given)):
        words = _written_words(_ASIDE.sub(" ", behind))
        first = next((word for word in words if fold_word(word) not in TITLES), "")
        if first and fold_word(first) not in _NO_FIRST_NAME and not _ROMAN_NUMBER.fullmatch(first):
            return behind.strip(), surname.strip(), given.strip()
    return given.strip(), surname.strip(), behind.strip()


@lru_cache(maxsize=65536)
def name_key(raw: str) -> NameKey:
    given, surname, behind = name_parts(raw)
    slash = "/" in raw
    text = f"{given} {surname} {behind}".replace("/", " ") if slash else raw
    aside = {w for part in _ASIDE.findall(text) for w in fold_words(part)}
    main, *others = _ALTERNATIVE.split(_ASIDE.sub(" ", text))
    for other in others:
        aside.update(fold_words(other))
    words = _name_words(main)
    if slash and not fold_words(_ASIDE.sub(" ", given)):
        words.insert(0, "")  # "/Pires/" is a surname without a first name
    marks = {w for w in words[1:] if w in GENERATION_MARKS} | (aside & GENERATION_MARKS) | set(re.findall(r"\d+", raw))
    words = words[:1] + [w for w in words[1:] if w not in GENERATION_MARKS]
    return NameKey(raw, words[0] if words else "", tuple(words[1:]), frozenset(marks), frozenset(aside - PARTICLES))


def same_first_name(a: NameKey, b: NameKey) -> bool | None:
    """True, False, or None when one side is missing, unknown or only an initial.

    A second first name counts ("Ana Maria" is also Maria), and so does a small difference
    in spelling (Rosália and Rosária), because the aim is to report clear contradictions only.
    """
    for key in (a, b):
        if len(key.first) < 2 or key.first in UNKNOWN_WORDS:
            return None
    return has_first_name(b, a.first) or has_first_name(a, b.first)


def has_first_name(key: NameKey, first: str) -> bool:
    """The name `key` holds this first name somewhere, perhaps in an older spelling."""
    return _found_in(first, (*key.words, *key.aside))


_SOUND = str.maketrans("eocb", "iusv")


@lru_cache(maxsize=65536)
def _sound(word: str) -> str:
    """Letters that old hands used for each other become one: Felepa and Filipa, Conseisao and Conceicao, Bentura and Ventura."""
    return re.sub(r"g(?=i)", "j", word.translate(_SOUND)).replace("ss", "s")


@lru_cache(maxsize=65536)
def alike(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) >= 5 and (_sound(a) == _sound(b) or SequenceMatcher(None, a, b).ratio() >= 0.85))


def _found_in(word: str, others: tuple[str, ...]) -> bool:
    return word in others or any(alike(word, other) for other in others)


def clean_name(raw: str) -> str:
    """The name as written, without the GEDCOM slashes."""
    return " ".join(raw.replace("/", " ").split()) or "(no name)"


# --------------------------------------------------------------------------------------
# Records
# --------------------------------------------------------------------------------------

_LINE = re.compile(r"^\s*(\d{1,2})\s+(?:(@[^@\s][^@]*@)\s+)?(\w+)(?: (.*))?$")
_POINTER = re.compile(r"^@[^@#\s][^@]*@$")
_EVENT_TYPES = {
    "marriage": "MARR", "married": "MARR", "marr": "MARR", "casamento": "MARR",
    "baptism": "BAPM", "baptismo": "BAPM", "batismo": "BAPM", "christening": "CHR",
    "birth": "BIRT", "nascimento": "BIRT", "death": "DEAT", "obito": "DEAT", "falecimento": "DEAT",
    "burial": "BURI", "sepultamento": "BURI", "residence": "RESI", "census": "CENS",
}
_NATURAL = frozenset({"", "birth", "natural", "biological", "proven"})
EVENT_TAGS = frozenset(
    "BIRT CHR BAPM DEAT BURI CREM MARR DIV RESI CENS OCCU EDUC GRAD IMMI EMIG NATU CONF FCOM ORDN RETI "
    "BARM BASM CHRA ENGA MARB MARC MARL MARS ADOP EVEN PROB WILL".split()
)
# Lines with a date that shows nobody alive: about the file, work to do, an act for the dead, "it did not happen", or a date that somebody gave up
_NO_SIGN_OF_LIFE = re.compile(
    r"CHAN|CREA|OBJE|SOUR|S?NOTE|NAME|NO|ASSO|ALIA|FAM[CS]|HUSB|WIFE|CHIL|REFN|R[FI]N|EXID|UID|BAPL|CONL|WAC|INIL|ENDL|SLG[CPS]"
    r"|_\w*(?:TODO|TASK|LOG|RESEA|CHECK|VERIF|REVIEW|LINK|URL|WEB|SYNC|EXPORT|IMPORT|SCAN|MEDIA|PHOT|CREA|UPD|CHAN|MODI|EDIT"
    r"|FUN|INTE|GRAV|TOMB|OBIT|PRIOR|FORMER|DISPUT|DOUBT|REJECT|WRONG|CANDID|VARIANT)\w*")
# Private lines in which a tree keeps a date that it no longer uses: _PREVIOUS_DATE below BIRT, or a whole _PRIOR_BIRT
_NOT_USED = r"_(?:\w+_)?(?:PREV(?:IOUS)?|PRIOR|OLD|FORMER|DISPUTED|REJECTED|WRONG|SUPERSEDED|WITHDRAWN|MISATTRIBUTED)_"
_UNUSED_DATE = re.compile(rf"{_NOT_USED}(?:\w+_)?DATE")
_UNUSED_EVENT = re.compile(rf"{_NOT_USED}({'|'.join(sorted(EVENT_TAGS))})(?:_\w+)?")


class Node:
    """One GEDCOM line with the lines below it."""

    __slots__ = ("tag", "value", "kids", "xref")

    def __init__(self, tag: str, value: str, xref: str = "") -> None:
        self.tag, self.value, self.xref = tag, value, xref
        self.kids: list[Node] = []

    def get(self, *tags: str) -> list[Node]:
        return [kid for kid in self.kids if kid.tag in tags]

    def first(self, tag: str) -> str:
        return next((kid.value for kid in self.kids if kid.tag == tag), "")

    def lines(self) -> Iterator["Node"]:
        """This line and every line below it, in the order of the file."""
        waiting = [self]
        while waiting:
            node = waiting.pop()
            yield node
            waiting.extend(reversed(node.kids))


@dataclass(slots=True)
class Event:
    tag: str
    date: DateValue | None
    asserted: bool
    bare: bool = False  # only "DEAT Y" or "AFT 1990": no date with an end, no place, source or note
    held: DateValue | None = None  # a doubtful date that somebody put on hold
    cited: tuple[str, ...] = ()  # what stands in its SOUR lines: links to source records, or a source in words
    age: str = ""


@dataclass(slots=True)
class ParentLink:
    family: str
    natural: bool


@dataclass(slots=True)
class Person:
    id: str
    names: list[str] = field(default_factory=list)
    sex: str = ""
    events: list[Event] = field(default_factory=list)
    famc: list[ParentLink] = field(default_factory=list)
    fams: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    other_dates: list[DateValue] = field(default_factory=list)  # of lines that no test knows, such as FACT, PROP and _MILT. Somebody lived then
    unused_dates: list[tuple[str, DateValue]] = field(default_factory=list)  # (event, date) that the tree keeps and no longer uses, such as _PREVIOUS_DATE below BIRT
    cited: tuple[str, ...] = ()  # as in Event, for the whole record
    fields: list[tuple[str, str]] = field(default_factory=list)  # (tag, value) of names, places, causes and other short lines
    other_names: list[tuple[str, str]] = field(default_factory=list)  # (tag, value) of every line that gives a name or a part of one, except NAME itself
    associated: bool = False

    @property
    def name(self) -> str:
        return clean_name(self.names[0]) if self.names else "(no name)"

    @property
    def key(self) -> NameKey:
        return name_key(self.names[0] if self.names else "")

    def date(self, *tags: str) -> DateValue | None:
        """The first (preferred) readable date among events with these tags."""
        return next((e.date for t in tags for e in self.events if e.tag == t and e.date and e.date.known), None)

    def born_or_baptized(self) -> DateValue | None:
        """The birth, or else the baptism. "Born before 6 June 1730" has no beginning, so there the baptism of 5 June says more."""
        birth, baptism = self.date("BIRT"), self.date("BAPM", "CHR")
        return next((value for value in (birth, baptism) if value and value.low > OPEN_LOW), birth or baptism)

    def held(self, *tags: str) -> DateValue | None:
        """The first date on hold among events that have no other date."""
        return next((e.held for t in tags for e in self.events if e.tag == t and e.held and e.held.known), None)

    def has(self, *tags: str) -> bool:
        return any(e.tag in tags and e.asserted for e in self.events)


@dataclass(slots=True)
class Family:
    id: str
    husbands: list[str] = field(default_factory=list)
    wives: list[str] = field(default_factory=list)
    children: list[str] = field(default_factory=list)
    special_children: set[str] = field(default_factory=set)
    events: list[Event] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    other_dates: list[DateValue] = field(default_factory=list)  # as in Person
    unused_dates: list[tuple[str, DateValue]] = field(default_factory=list)
    cited: tuple[str, ...] = ()
    fields: list[tuple[str, str]] = field(default_factory=list)

    @property
    def spouses(self) -> list[str]:
        return self.husbands + self.wives

    def date(self, tag: str) -> DateValue | None:
        return next((e.date for e in self.events if e.tag == tag and e.date and e.date.known), None)


@dataclass
class Tree:
    people: dict[str, Person] = field(default_factory=dict)
    families: dict[str, Family] = field(default_factory=dict)
    sources: dict[str, str] = field(default_factory=dict)
    empty_sources: set[str] = field(default_factory=set)  # records that say nothing about their book or page
    titles: dict[str, str] = field(default_factory=dict)
    notes: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    unread_dates: list[tuple[str, str]] = field(default_factory=list)
    repeated: list[Person] = field(default_factory=list)  # people whose record number somebody before them has. No test reads them, but the search for names does

    def names_a_source(self, item: Event | Person | Family) -> bool:
        """A link to a source record that is missing or empty names nothing."""
        return any(value in self.sources and value not in self.empty_sources if _POINTER.match(value) else True for value in item.cited)

    def natural_children(self, family: Family) -> list[str]:
        """Children by birth: links marked adopted, step, foster or disproven are left out."""
        out = []
        for cid in dict.fromkeys(family.children):
            person = self.people.get(cid)
            if person is None or cid in family.special_children:
                continue
            if all(link.natural for link in person.famc if link.family == family.id):
                out.append(cid)
        return out

    def parents_in(self, family: Family) -> list[tuple[str, str]]:
        """(person, 'mother' or 'father'), by recorded sex first and by role second."""
        out = []
        for role, ids in (("father", family.husbands), ("mother", family.wives)):
            for pid in ids:
                if pid in self.people:
                    sex = self.people[pid].sex
                    out.append((pid, {"M": "father", "F": "mother"}.get(sex, role)))
        return out


def join_people(tree: Tree, kept: str, other: str) -> None:
    """Make one record of two, to try out what it brings. The most exact dates stand first, because many tests read only the first one."""
    both = {kept, other}
    by_birth = {family.id for family in tree.families.values() if both & {*family.children} and both & {*tree.natural_children(family)}}
    mine, theirs = tree.people[kept], tree.people.pop(other)
    mine.sex, mine.cited, mine.associated = mine.sex or theirs.sex, (*mine.cited, *theirs.cited), mine.associated or theirs.associated
    for name in ("names", "events", "fams", "texts", "sources", "other_dates", "unused_dates", "fields", "other_names"):
        getattr(mine, name).extend(getattr(theirs, name))
    mine.famc = [ParentLink(family, family in by_birth) for family in dict.fromkeys(link.family for link in (*mine.famc, *theirs.famc))]
    mine.events.sort(key=lambda event: 2 - event.date.closed - bool(event.date.ymd) if event.date else 3)
    for family in tree.families.values():
        for people in (family.husbands, family.wives, family.children):
            people[:] = dict.fromkeys(kept if pid == other else pid for pid in people)
        if both & family.special_children:
            family.special_children = family.special_children - both | ({kept} if family.id not in by_birth else set())


def circles(parents: dict[str, list[str]]) -> list[list[str]]:
    """Ways up from parent to parent that come back to the same person, each from its lowest record number. [A, B]: B is a parent of A, and A is a parent of B."""
    found: list[list[str]] = []
    done: set[str] = set()
    for start in parents:
        way, place = [(start, iter(parents[start]))] if start not in done else [], {start: 0}
        while way:
            person, left = way[-1]
            parent = next(left, None)
            if parent is None:
                way.pop()
                done.add(person)
                del place[person]
            elif parent in place:
                loop = [pid for pid, _ in way[place[parent]:]]
                first = loop.index(min(loop))
                found.append(loop[first:] + loop[:first])
            elif parent not in done:
                place[parent] = len(way)
                way.append((parent, iter(parents.get(parent, ()))))
    return found


def decode_gedcom(raw: bytes) -> tuple[str, list[str]]:
    """Decode a GEDCOM file, joining characters that a CONC line cut in two."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16"), []
    try:
        return raw.decode("utf-8-sig"), []
    except UnicodeDecodeError:
        pass
    joined = re.sub(rb"\r?\n\s*\d+\s+CONC ?(?=[\x80-\xbf])", b"", raw)
    try:
        return joined.decode("utf-8-sig"), ["A CONC line cuts a character in two."]
    except UnicodeDecodeError:
        pass
    if re.search(rb"^1 CHAR UTF-?8", raw, re.MULTILINE):
        return joined.decode("utf-8-sig", errors="replace"), ["Some bytes are not valid UTF-8; accents may be lost."]
    return raw.decode("cp1252", errors="replace"), ["The file is not UTF-8. It was read as Windows-1252; accents may be wrong."]


_LINK = re.compile(r"^@[A-Za-z0-9_][^@\s:!]*@$")
_FAMILY_LINKS = frozenset({"FAMC", "FAMS", "HUSB", "WIFE", "CHIL"})
_ONLY_ONCE = frozenset({"DATE", "PLAC"})
_GOES_ON = frozenset({"CONC", "CONT"})
_LINE_FAULTS = {  # what is wrong -> what to do
    "No such record in the file": "Add the record, or take the link out.",
    "DATE or PLAC twice in one event": "Programs read only one of them. Keep the right line, and put the other into a note.",
    "Jump in the level numbers": "A line above it is missing, so programs lose this one. Put the missing line back, or correct the number.",
    "One number for two records": "Many programs read only the first. Give one a new number, or join the two.",
}


class LineFaults:
    """Faults in single lines. A place is a record, its tags and a target: no name, no date and no line number.

    So a place can be shown to everybody, and it stays the same when other lines of the file change.
    """

    def __init__(self) -> None:
        self.records: Counter[str] = Counter()
        self.links: dict[tuple[str, str, bool], None] = {}
        self.twice: dict[str, None] = {}
        self.jumps: dict[str, None] = {}

    def add(self, stack: list[Node], line: Node, level: int, highest: int) -> None:
        """Look at one line, the lines that it stands below, and the highest level that it can have here."""
        record, tags = stack[0], [node.tag for node in stack[1:]] + [line.tag]
        place = " ".join([record.xref or record.tag, *tags])
        if level > highest:
            self.jumps[place] = None
        if level == 2 and line.tag in _ONLY_ONCE and record.tag in ("INDI", "FAM") and tags[0][0] != "_" and stack[-1].get(line.tag):
            self.twice[place] = None
        target = line.value.strip()
        if record.tag != "HEAD" and line.tag not in _GOES_ON and _LINK.match(target) and target != "@VOID@":
            self.links[(place, target, level == 1 and line.tag in _FAMILY_LINKS)] = None

    def places(self, *, family_links: bool = True) -> dict[str, list[str]]:
        missing = [f"{place} {target}" for place, target, of_a_family in self.links if target not in self.records and (family_links or not of_a_family)]
        repeated = [xref for xref, count in self.records.items() if count > 1]
        return dict(zip(_LINE_FAULTS, (missing, [*self.twice], [*self.jumps], repeated)))

    def texts(self) -> list[str]:
        """One text for every place, without the links between people and families: `audit-gedcom` has its own list of them."""
        return [f"{what}: {place}. {_LINE_FAULTS[what]}" for what, places in self.places(family_links=False).items() for place in places]

    def summary(self) -> list[str]:
        """One text for every kind of fault, with the first places."""
        return [
            f"{what}: {', '.join(places[:3])}{f' and {len(places) - 3} more' if len(places) > 3 else ''}. {_LINE_FAULTS[what]}"
            for what, places in self.places().items() if places
        ]


def iter_records(text: str, faults: LineFaults | None = None) -> Iterator[Node]:
    """Yield one nested node for every level-0 record, with CONC and CONT already joined."""
    stack: list[Node] = []
    last = 0
    for line in text.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):  # \ufeff stands where somebody joined two files
        m = _LINE.match(line)
        if not m:
            if stack and line.strip():
                stack[-1].value += "\n" + line.strip()  # a note broken over lines without CONT
            continue
        level, tag, value = int(m[1]), m[3].upper(), m[4] or ""
        if level == 0:
            if stack:
                yield stack[0]
            stack = [Node(tag, value, m[2] or "")]
            if faults and m[2]:
                faults.records[m[2]] += 1
            last = 0
            continue
        if not stack:
            continue
        del stack[max(1, level):]
        node = Node(tag, value, m[2] or "")
        highest = last + 1 if tag in _GOES_ON else len(stack)  # some programs write CONC one level below CONT
        last = level
        if faults and (level > highest or value[:1] == "@" or tag in _ONLY_ONCE):
            faults.add(stack, node, level, highest)
        if tag in _GOES_ON:
            stack[-1].value += value if tag == "CONC" else "\n" + value
            continue
        stack[-1].kids.append(node)
        stack.append(node)
    if stack:
        yield stack[0]


# What people type into a field that they cannot fill, and into the death of somebody who is living. It says nothing about an event.
_NO_ANSWER = frozenset(
    "|n|na|n a|no|nao|none|nil|tba|unknown|not known|date unknown|place unknown|unknown date|unknown place|desconhecido|desconhecida|data desconhecida|local desconhecido"
    "|ignorado|ignorada|incerto|incerta|unbekannt|inconnu|inconnue|desconocido|desconocida|private|privado|privada|prive|privat"
    "|living|alive|still living|still alive|is living|is alive|vivo|viva|ainda vivo|ainda viva|esta vivo|esta viva|em vida|vivant|vivante|lebt|lebend".split("|"))


def says_nothing(text: str) -> bool:
    return " ".join(re.sub(r"[\W_]+", " ", strip_accents(text)).lower().split()) in _NO_ANSWER


def _event(node: Node, owner: str, tree: Tree) -> Event:
    tag = node.tag
    if tag == "EVEN":
        tag = _EVENT_TYPES.get(strip_accents(node.first("TYPE")).strip().lower(), "EVEN")
    raw = node.first("DATE").strip()
    parsed = parse_date(raw) if raw else None
    if parsed is not None and not parsed.known:
        tree.unread_dates.append((owner, raw))
    asserted = not (says_nothing(raw) and says_nothing(node.first("PLAC")) and says_nothing(node.value))
    doubtful = node.first("_DISPUTED_DATE").strip()
    ends = parsed is not None and parsed.known and parsed.high < OPEN_HIGH
    bare = all(kid.tag == "_DISPUTED_DATE" or kid.tag == "DATE" and not ends or kid.tag in _ANSWERS and not kid.kids and says_nothing(kid.value) for kid in node.kids)
    return Event(tag, parsed, asserted, bare=bare, held=parse_date(doubtful) if doubtful and not raw else None,
                 cited=_cited(node), age=node.first("AGE").strip())


def _other_dates(record: Node) -> list[DateValue]:
    """Readable dates of lines that are no events for the tests, and that show somebody alive all the same."""
    dates = (parse_date(raw) for kid in record.kids if kid.tag not in EVENT_TAGS and not _NO_SIGN_OF_LIFE.fullmatch(kid.tag) and (raw := kid.first("DATE").strip()))
    return [value for value in dates if value.known]


def _unused_dates(record: Node) -> list[tuple[str, DateValue]]:
    """(event, date) for each date that the tree keeps and no longer uses."""
    out = []
    for kid in record.kids:
        whole = _UNUSED_EVENT.fullmatch(kid.tag) if kid.tag[:1] == "_" else None
        if whole or kid.tag in EVENT_TAGS:
            out += [(whole[1] if whole else kid.tag, parse_date(line.value.strip())) for line in kid.kids
                    if whole and line.tag == "DATE" or line.tag[:1] == "_" and _UNUSED_DATE.fullmatch(line.tag)]
    return [(tag, value) for tag, value in out if value.known]


_ANSWERS = frozenset({"PLAC", "NOTE", "TYPE", "CAUS", "AGE", "AGNC"})
_TEXT_TAGS = frozenset({"NOTE", "PAGE", "TEXT", "TITL", "ABBR"})
_LINE_END = re.compile(r"<br\s*/?>|</(?:p|div|li|tr)>", re.IGNORECASE)
_MARKUP = re.compile(r"</?[a-zA-Z][^<>]{0,200}>")


def _plain(text: str) -> str:
    """Exports of websites hold HTML, often escaped twice, with <br> between "Father: X" and "Mother: Y"."""
    if "&" not in text and "<" not in text:
        return text
    return _MARKUP.sub("", _LINE_END.sub("\n", html.unescape(html.unescape(text))))


def _texts(node: Node, tree: Tree) -> list[str]:
    """Free text below a record: notes, citation pages and quoted source text."""
    out = []
    for kid in node.kids:
        if kid.tag in _TEXT_TAGS and kid.value.strip():
            if not _POINTER.match(kid.value.strip()):
                out.append(_plain(kid.value))
            elif kid.value.strip() in tree.notes:
                out.append(tree.notes[kid.value.strip()])
        if kid.kids:
            out.extend(_texts(kid, tree))
    return out


_SAYS_WHAT_IT_IS = ("TITL", "ABBR", "AUTH", "PUBL", "TEXT", "NOTE", "REPO", "OBJE")


def _cited(node: Node) -> tuple[str, ...]:
    """What stands in the SOUR lines of a record or a fact."""
    return tuple(line.value.strip() for line in node.lines() if line.tag == "SOUR" and line.value.strip())


def _source_links(cited: Iterable[str]) -> list[str]:
    return [value for value in dict.fromkeys(cited) if _POINTER.match(value)]


_SHORT_TAGS = frozenset("NAME GIVN SURN NICK NPFX NSFX _MARNM _AKA PLAC CAUS OCCU TITL TYPE AGE".split())
_OTHER_THINGS = frozenset({"SOUR", "OBJE", "NOTE"})  # the lines below them describe a source, a picture or a note


def _short_fields(node: Node) -> list[tuple[str, str]]:
    """Fields that should hold a few words only: names with the lines below them, places, causes and the like."""
    out = []
    for kid in node.kids:
        if kid.tag in _OTHER_THINGS:
            continue
        if kid.tag in _SHORT_TAGS and kid.value.strip():
            out.append((kid.tag, kid.value.strip()))
        if kid.kids:
            out.extend(_short_fields(kid))
    return out


# Programs have many lines for a nickname, a married name or a name in another script, and most of them stand below NAME. These stand beside it too.
NAME_LINES = frozenset("ALIA ROMN FONE NICK _AKA _AKAN _MARNM _MARN".split())
_NO_NAME_BELOW = re.compile(r"\w*(?:NPFX|NSFX|SPFX|TYPE|DATE|PLAC)|LANG|CHAN|CREA|_?UID|EXID|_PRIM|_PREF")
_IS_A_NAME = re.compile(r"[^\W\d_]{2}|[\u3400-\u9fff]")


def _other_names(nodes: Iterable[Node], *, below: bool = False) -> list[tuple[str, str]]:
    out = []
    for node in nodes:
        value = node.value.strip()
        if node.tag in _OTHER_THINGS or _NO_NAME_BELOW.fullmatch(node.tag):
            continue
        if (below or node.tag in NAME_LINES) and _IS_A_NAME.search(value) and not _POINTER.match(value) and not re.search(r"\d", value):
            out.append((node.tag, value))
        if below or node.tag == "NAME" or node.tag in NAME_LINES:
            out += _other_names(node.kids, below=True)
    return out


def _is_natural(node: Node, *tags: str) -> bool:
    return all(kid.value.strip().lower() in _NATURAL for kid in node.get(*tags))


def _person(record: Node, tree: Tree) -> Person:
    person = Person(record.xref)
    person.names = [kid.value for kid in record.get("NAME")]
    person.sex = record.first("SEX").strip().upper()[:1]
    person.fams = [kid.value.strip() for kid in record.get("FAMS")]
    adoptions, families = record.get("ADOP"), record.get("FAMC")
    adopted = dict.fromkeys(link.value.strip() for event in adoptions for link in (event.get("FAMC") or (families if len(families) == 1 else ())))
    person.famc = [ParentLink(family := kid.value.strip(), family not in adopted and _is_natural(kid, "PEDI", "STAT")) for kid in families]
    person.famc += [ParentLink(family, False) for family in adopted if all(link.family != family for link in person.famc)]
    person.events = [_event(kid, person.id, tree) for kid in record.kids if kid.tag in EVENT_TAGS]
    person.other_dates, person.unused_dates = _other_dates(record), _unused_dates(record)
    person.texts = _texts(record, tree)
    person.cited = _cited(record)
    person.sources = _source_links(person.cited)
    person.fields = _short_fields(record)
    person.other_names = _other_names(record.kids)
    person.associated = bool(record.get("ASSO", "ALIA"))
    return person


def _family(record: Node, tree: Tree) -> Family:
    family = Family(record.xref)
    family.husbands = [kid.value.strip() for kid in record.get("HUSB")]
    family.wives = [kid.value.strip() for kid in record.get("WIFE")]
    family.children = [kid.value.strip() for kid in record.get("CHIL")]
    family.special_children = {
        kid.value.strip() for kid in record.get("CHIL") if not _is_natural(kid, "PEDI", "_FREL", "_MREL", "STAT")
    }
    family.events = [_event(kid, family.id, tree) for kid in record.kids if kid.tag in EVENT_TAGS]
    family.other_dates, family.unused_dates = _other_dates(record), _unused_dates(record)
    family.texts = _texts(record, tree)
    family.cited = _cited(record)
    family.sources = _source_links(family.cited)
    family.fields = _short_fields(record)
    return family


def _complete_links(tree: Tree) -> None:
    """Some programs write a link on one side only. Add the other side in memory."""
    for family in tree.families.values():
        for cid in family.children:
            person = tree.people.get(cid)
            if person and all(link.family != family.id for link in person.famc):
                person.famc.append(ParentLink(family.id, cid not in family.special_children))
    for person in tree.people.values():
        for link in person.famc:
            family = tree.families.get(link.family)
            if family and person.id not in family.children:
                family.children.append(person.id)
        for fid in person.fams:
            family = tree.families.get(fid)
            if family and person.id not in family.spouses:
                (family.wives if person.sex == "F" else family.husbands).append(person.id)


def parse_tree(raw: bytes) -> Tree:
    """Read a whole GEDCOM file. The bytes are never changed."""
    text, warnings = decode_gedcom(raw)
    tree, faults = Tree(), LineFaults()
    waiting: list[Node] = []
    for record in iter_records(text, faults):
        if record.tag == "NOTE":
            tree.notes.setdefault(record.xref, _plain(record.value))
        elif record.tag in ("INDI", "FAM") or record.tag == "SOUR" and record.xref:
            waiting.append(record)
    for record in waiting:  # only now, because a note may stand at the end of the file
        if record.tag == "SOUR" and record.xref not in tree.titles:
            tree.titles[record.xref] = " ".join(record.first("TITL").split())
            tree.sources[record.xref] = "\n".join(_texts(record, tree))
            if not any(kid.value.strip() or kid.kids for kid in record.get(*_SAYS_WHAT_IT_IS)):
                tree.empty_sources.add(record.xref)
        elif record.tag == "INDI":
            person = _person(record, tree)
            if tree.people.setdefault(record.xref, person) is not person:
                tree.repeated.append(person)
        elif record.tag == "FAM" and record.xref not in tree.families:
            tree.families[record.xref] = _family(record, tree)
    tree.warnings = warnings + faults.summary()
    _complete_links(tree)
    return tree


def load_tree(path: Path) -> Tree:
    return parse_tree(hio.read_verified(path))
