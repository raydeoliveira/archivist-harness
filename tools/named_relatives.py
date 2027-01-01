#!/usr/bin/env python3
"""Find the parents and spouses that a note or a quoted record names, in Portuguese and English.

The text often speaks about somebody else ("sponsors X and Ana, wife of Y"). So each statement keeps
the name written just before the phrase, and `about()` decides whether it is about the person at hand.
When that is not clear, the statement is dropped: a missed hint costs less than a false alarm.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
import sys

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402


@dataclass(frozen=True, slots=True)
class Statement:
    """`relation` is parents or spouse. `names` holds (role, name): father, mother, parent or spouse."""

    relation: str
    subject: str
    subject_id: str
    sex: str
    names: tuple[tuple[str, str], ...]
    quote: str


# Names must start with a capital, so only the key words ignore case: (?i:...).
_SMALL = r"(?:d[aeo]s?|d['’])"
_CAPITAL = r"(?:d['’])?[A-ZÀ-ÖØ-Þ][\w'’~]*(?:\.[ªºa-z]+)*"
_NAME = rf"{_CAPITAL}\.?(?:[ \t]+(?:{_SMALL}[ \t]*)?{_CAPITAL}\.?){{0,6}}"
_ASIDE = r"(?:[ \t]*(?:\([^()]{0,60}\)|\[[^\[\]]{0,60}\]))?"
_LATE = r"(?:,?[ \t]+(?i:(?:j[aá][ \t]+)?defunt[oa]s?|deceased|falecid[oa]))?"
_PLACE = rf"(?:,?[ \t]+(?i:of|from|do lugar|da freguesia|da villa|do ca[sz]al|natural|{_SMALL})(?:[ \t]+{_SMALL})?[ \t]+{_NAME})?"
_HIS_WIFE = r"(?i:de[ \t]+)?(?i:sua|s\.a|his|her)[ \t]+(?:[\w.]+[ \t]+){0,2}?(?i:mulher|molher|m\.?er|esposa|wife),?[ \t]+"
_AND = rf"(?:,?[ \t]+(?:e|and|y|x)[ \t]+|[ \t]*[&/][ \t]*)(?:(?i:de|of|late|living)[ \t]+)*(?:{_HIS_WIFE})?(?:de[ \t]+)?"
_LEGITIMATE = r"(?:(?i:leg[ií]tim[oa]|ligitim[oa]|leg\.\w*|natural|ileg[ií]tim[oa])[ \t]+)?"

_PARENTS = re.compile(
    rf"\b(?i:(?P<male>filho|f\.o|son)|(?P<female>filha|f\.a|daughter)|child)[ \t]+{_LEGITIMATE}"
    rf"(?i:que[ \t]+ficou[ \t]+)?(?i:de|of)[ \t]+(?i:(?:the[ \t]+)?(?:late|deceased|unmarried)[ \t]+)*"
    rf"(?P<a>{_NAME})(?:{_ASIDE}{_LATE}{_PLACE}{_LATE}{_AND}(?P<b>{_NAME})|[^;:\n]{{0,70}}?[ \t](?:e|and)[ \t]+{_HIS_WIFE}(?P<b2>{_NAME}))?"
)
_SPOUSE = re.compile(
    r"\b(?i:(?P<female>casada|vi[uú]va|mulher|esposa|m\.er|wife|widow)|(?P<male>casado|vi[uú]vo|marido|husband|widower)|spouse)"
    rf"[ \t]+(?i:que[ \t]+(?:ficou|foi|he|é|era)[ \t]+)?(?i:com|de|of|to)[ \t]+(?P<a>{_NAME})"
    rf"|\b(?i:casou(?:-se)?)\b(?:(?!\bcom\b)[^.;\n]){{0,40}}\bcom[ \t]+(?P<b>{_NAME})"
    rf"|\b(?i:married)[ \t]+(?i:(?:to|first|second|secondly|firstly|1st|2nd)[ \t]+)?(?P<c>{_NAME})"
)
_LABELS = {
    "pais": "parents", "parents": "parents", "pai": "father", "father": "father", "mãe": "mother", "mae": "mother",
    "mother": "mother", "marido": "spouse", "esposa": "spouse", "cônjuge": "spouse", "conjuge": "spouse",
    "spouse": "spouse", "husband": "spouse", "wife": "spouse",
}
_LABEL_LINE = re.compile(rf"^[ \t]*({'|'.join(_LABELS)})[ \t]*:[ \t]*(\S.*)$", re.IGNORECASE | re.MULTILINE)
_WIFE_WITHOUT_NAME = re.compile(r"(?:sua|s\.a|his|her)[ \t]+(?:mulher|molher|m\.?er|esposa|wife)\b", re.IGNORECASE)
_BORN = re.compile(r"\((?:nascid[oa]|née|nee|born)[^)]*\)", re.IGNORECASE)
_RESTORED = re.compile(r"(?<=\w)\[(\w{1,8})\]|\[(\w{1,8})\](?=\w)")  # Ma[no]el
_LEADING_NAME = re.compile(rf"[ \t]*({_NAME})")

# A sentence that argues about an identity names people in order to reject them.
_DOUBT = re.compile(
    r"\b(?:not|never|no longer|instead|unlike|rather than|wrong\w*|incorrect\w*|reject\w*|disput\w*|separate[ds]?|"
    r"different|distinct|namesakes?|former\w*|previous\w*|supersed\w*|withdrawn|impossible|disproved?|conflict\w*|"
    r"candidates?|held|versus|vs|error|erro|errad[oa]|em vez|digo|hom[oó]nim\w*|homonyms?|não (?:é|era|foi)|"
    r"belongs? to|grandparents?|grandson|granddaughter|cousin|aunt|uncle|nephew|niece|av[oóô]s?|net[oa]|prim[oa]|ti[oa]|sobrinh[oa]|"
    r"godparents?|sponsors?|padrinhos?|madrinha|testemunhas?|witness\w*)\b",
    re.IGNORECASE,
)
_OTHER_PEOPLE = re.compile(r"(?i:padrinh|madrinh|testemunh|\bcom\b)")
_ID = r"@?[A-Z]+\d+@?"
_SUBJECT = re.compile(
    rf"(?:@(?P<id>\w+)@[ \t]*)?(?P<name>{_NAME})(?:[ \t]*\((?P<id2>{_ID})\)|{_ASIDE}){_LATE}[ \t]*[,:(]?[ \t]*[\"“'‘]?"
    r"(?:(?i:the|a|an|legitimate|solteir[oa]|soltr?\.[oa]|já)[ \t]+)*$"
)
_FRESH_START = re.compile(r"(?:^|[\n.;:!?|•])[ \t]*[\"“'‘(]?(?:(?i:the|a|an|legitimate)[ \t]+)*$")
_KEYWORDS = re.compile(
    r"filh[oa]|\bf\.[oa]\b|\b(?:son|daughter|child|wife|husband|widow|widower|spouse)[ \t]+of\b|casad[oa]|casou|"
    r"vi[uú]v[oa]|mulher|marido|esposa|m\.er|\bmarried\b|^[ \t]*(?:pais?|m[aã]e|parents|father|mother|c[oô]njuge|spouse|husband|wife)[ \t]*:",
    re.IGNORECASE | re.MULTILINE,
)


# What may follow a full stop after a name: "widow of Rosa Papoila. The bride ...", and not "widow of Ant. Papoila".
_STOP = re.compile(rf"(?<![\w.])([\w'’~.ªº]+)\.[ \t]+(?=({_CAPITAL}))")
_BEGINS_SENTENCE = frozenset(
    "the this that these both but and no not he she it his her its they their in on at as by for from one all read see compare born died buried "
    "baptized baptised married witness witnesses godparents godfather godmother sponsors parents bride groom o os um uma ele ela foi era no na em por "
    "padrinho padrinhos madrinha testemunha testemunhas avos pais noiva noivo".split()
)


def _ends_sentence(word: str) -> bool:
    """`Gomes.` ends a sentence. `M.el.`, `Franc.` and `S.` are short forms, and a word of fewer than four letters may be one."""
    bare = word.rstrip(".")
    return len(bare) > 3 and "." not in bare and not gm.is_short_form(f"{bare}.") and gm.strip_accents(bare.lower()) not in gm.TITLES


def _sentences_apart(text: str) -> str:
    """The text with a line break after each sentence, because no name runs over a line break. The space behind it shows that the sentence ends there too."""
    def cut(m: re.Match) -> str:
        ends = gm.strip_accents(m[2].lower()) in _BEGINS_SENTENCE or _ends_sentence(m[1])
        return f"{m[1]}.\n " if ends else m[0]
    return _STOP.sub(cut, text)


def _subject_before(text: str, start: int) -> tuple[str, str] | None:
    """(name, ID) just before the phrase; empty when a sentence starts here; None when it is unclear."""
    before = text[max(0, start - 90):start]
    m = _SUBJECT.search(before)
    if m and not (m["name"].endswith(".") and _ends_sentence(m["name"].split()[-1])):
        return m["name"].strip(" ."), (m["id"] or m["id2"] or "").strip("@")
    if m or _FRESH_START.search(before):
        return None if _in_brackets(text, start) else ("", "")
    return None


def _in_brackets(text: str, start: int) -> bool:
    """"Son of Ivo Melro (born 1850; son of Gil Melro and Ana)" names the parents of Ivo, not those of the person on whose page it stands."""
    line = text[max(text.rfind("\n", 0, start) + 1, start - 300):start]
    opened = line.rfind("(")
    return opened > line.rfind(")") and bool(line[:opened].strip())


def _doubtful(text: str, start: int, end: int) -> bool:
    before = re.split(r"[\n.;](?=\s|$)", text[max(0, start - 110):start])[-1]
    after = re.split(r"[\n.;](?=\s|$)", text[end:end + 60])[0]
    return bool(_DOUBT.search(before) or _DOUBT.search(after))


def _quote(text: str, start: int, end: int) -> str:
    return hio.Excerpt(" ".join(text[max(0, start - 30):end].split()), text[max(0, start - 110):end + 80])


def _from_phrases(text: str) -> list[Statement]:
    out = []
    for relation, pattern in (("parents", _PARENTS), ("spouse", _SPOUSE)):
        for m in pattern.finditer(text):
            subject = _subject_before(text, m.start())
            if subject is None or _doubtful(text, m.start(), m.end()):
                continue
            if relation == "spouse":
                names: tuple[tuple[str, str], ...] = (("spouse", m["a"] or m["b"] or m["c"]),)
            else:
                second = m["b"] or (m["b2"] if not _OTHER_PEOPLE.search(text, m.end("a"), m.start("b2")) else None)
                if second and _WIFE_WITHOUT_NAME.match(second):
                    second = None
                names = (("father", m["a"]), ("mother", second)) if second else (("parent", m["a"]),)
            sex = "M" if m["male"] else "F" if m["female"] else ""
            names = tuple((role, name.strip(" .,'’")) for role, name in names)
            out.append(Statement(relation, *subject, sex, names, _quote(text, m.start(), m.end())))
    return out


def _from_labels(text: str) -> list[Statement]:
    """Lines such as "Pai: X", "Pais: X, Y (nascida Z)" or "Spouse: X" in copied profile text."""
    out = []
    for m in _LABEL_LINE.finditer(text):
        role = _LABELS[m[1].casefold()]
        first_sentence = _sentences_apart(_BORN.sub("", m[2])).split("\n")[0]
        names = [found[1].strip(" .") for part in first_sentence.split(",") if (found := _LEADING_NAME.match(part))]
        if role == "parents":
            pairs = (("father", names[0]), ("mother", names[1])) if len(names) == 2 else ()
        else:
            pairs = ((role, names[0]),) if names else ()
        if pairs:
            relation, line = "spouse" if role == "spouse" else "parents", " ".join(m[0].split())
            out.append(Statement(relation, "", "", "", pairs, hio.Excerpt(line[:120], line[:200])))
    return out


@lru_cache(maxsize=32768)
def statements(text: str) -> tuple[Statement, ...]:
    """Every clear statement about parents or a spouse in a text."""
    if not _KEYWORDS.search(text):
        return ()
    text = _RESTORED.sub(r"\1\2", text)
    return tuple(_from_phrases(_sentences_apart(text)) + _from_labels(text))


def _surnames_meet(a: gm.NameKey, b: gm.NameKey) -> bool:
    if not a.rest or not b.rest:
        return True
    return bool({w.rstrip("ao") for w in (*a.rest, *a.aside)} & {w.rstrip("ao") for w in (*b.rest, *b.aside)})


def _names_person(name: str, person: gm.Person) -> bool:
    key = gm.name_key(name)
    return any(gm.same_first_name(key, own) and _surnames_meet(key, own) for own in map(gm.name_key, person.names))


def _is_subject(name: str, person: gm.Person) -> bool:
    """Stricter than `_names_person`: "José Tomé Papoila" is not Ivo José Papoila, but "José Papoila" may be."""
    key = gm.name_key(name)
    for own in map(gm.name_key, person.names):
        short, long = sorted(({*key.words}, {*own.words, *own.aside}), key=len)
        if gm.same_first_name(key, own) and _surnames_meet(key, own) and (gm.alike(key.first, own.first) or short <= long):
            return True
    return False


def rather_about(statement: Statement, person: gm.Person, relative: gm.Person) -> bool:
    """"Rui Melro Gaio, son of Gil" on the page of Rui, who has no surname there and whose father is Rui Melro Gaio, tells of the father."""
    words = {*gm.name_key(statement.subject).words}

    def has_them_all(one: gm.Person) -> bool:
        return any(words <= {*own.words, *own.aside} for own in map(gm.name_key, one.names))
    return bool(words) and not has_them_all(person) and has_them_all(relative)


def about(statement: Statement, person: gm.Person) -> bool:
    """True when the statement can only sensibly be about this person."""
    if statement.sex and person.sex in ("M", "F") and statement.sex != person.sex:
        return False
    if statement.subject_id and statement.subject_id != person.id.strip("@"):
        return False
    if statement.subject and not _is_subject(statement.subject, person):
        return False
    if statement.relation == "spouse":
        return not _names_person(statement.names[0][1], person)  # copied from the husband's or wife's page
    # "Manuel, filho de Manuel Pires" on the page of Manuel Pires is about his child.
    own_roles = {"M": ("father", "parent"), "F": ("mother", "parent")}.get(person.sex, ("father", "mother", "parent"))
    return not any(
        role in own_roles and gm.name_key(name).usable and _names_person(name, person) for role, name in statement.names
    )
