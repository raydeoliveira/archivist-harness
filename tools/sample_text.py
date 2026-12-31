#!/usr/bin/env python3
"""Is this an answer, or only the sample text of a printed command? Used by `archivist before`, `task` and `paleo`.

The programs print commands with sample text in capitals, such as --again "WHAT IS DIFFERENT THIS TIME". A model in a hurry
sends the line back as it stands, and a check that only counts letters lets it through. "n/a" and "same as above" say as
little. The examples in the messages below are refused as well when somebody copies them word for word.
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
import harness_io as hio  # noqa: E402

SHORTEST_ANSWER = 12  # letters that a free text must hold besides a sample word

# Everything that a printed command holds in place of a value. tests/test_sample_text.py reads all printed commands.
_SENTENCES = (
    "WHAT IS DIFFERENT THIS TIME", "WHO ELSE, AND WHY NOT", "THE OTHER RECORD", "WHERE IT COMES FROM", "NAME-OF-THE-PASSAGE", "PAGE-OR-PICTURE",
    "FIRST-LAST", "HOW AND AT WHAT SIZE", "WHAT IT DOES NOT RULE OUT", "YOUR-MODEL", "TYPED-PAGE", "WHY THIS YEAR STANDS THERE",
    "YES-OR-NO", "WORDS FROM THE ACT", "YEAR-MONTH-DAY",
)
_WORDS = "TEXT NAME CODE FILE HASH MODEL PASSAGE CITATION TASK TOKEN SITE CLASS PIXELS FAMILY FOLDER RELATION SPAN PATH OUTCOME TREE PERSON".split()
_SENTENCE = "|".join(r"[\W_]+".join(re.findall(r"\w+", sentence)) for sentence in _SENTENCES)
_NEVER_AN_ANSWER = re.compile(rf"\b(?:{_SENTENCE}|CITATION)\b|^\s*<[^<>]*>\s*$")
_SAMPLE = re.compile(rf"\b(?:(?i:{_SENTENCE})|{'|'.join(_WORDS)})\b")

# "Nothing" can be a true answer, for example to: what does not fit? "Same as above" never is.
_NONE = frozenset((
    "", "n a", "n d", "null", "none", "none known", "nothing", "no one", "nobody", "nobody else", "unknown", "not known", "not applicable",
    "nada", "nenhum", "nenhuma", "ninguem", "nao se aplica", "desconhecido", "desconhecida",
))
_PUT_OFF = frozenset((
    "same as above", "same as before", "the same as above", "the same as before", "as above", "as before", "see above", "see before", "ditto", "idem",
    "tbd", "tba", "todo", "to do", "to be filled in", "placeholder", "xxx", "later", "again", "try again", "search again", "once more", "como acima", "ver acima",
))
_MAY_BE_NONE = {"against", "outcome", "next", "notes", "field_scope", "model", "model_id", "answered_by"}
_ANY_WORD = {"reading", "could_also_be", "image_id", "resource"}  # a page may hold the word "name" or "idem", and `remote:site` is a resource

# A real answer for each option that takes free text.
EXAMPLES = {
    "again": "Full size this time, images 1-140, and also the spelling Papoyla",
    "namesakes": "In the index of 1690-1720 only Rosa Papoila born in 1690. Her own baptism names other parents, CNT14/3/5, f. 8",
    "evidence": "act=Baptism of 3 May 1700, CNT14/3/7, f. 24v, image 12",
    "against": "Her burial calls her single",
    "question": "Baptisms of Vila Nova, CNT14/3/7, images 1-140, for Rosa Papoila",
    "coverage": "Images 1-60 read at full size, all names",
    "next": "Images 61-140, then the burials",
    "outcome": "Nobody called Papoila on images 1-60",
    "result": "Images 1-140 read at full size: nobody called Papoila. Image 33 cannot be read",
    "confidence_rationale": "The P and the final s are clear, the r could be a v",
    "source_ref": "Wedding of 4 May 1725, CNT14/3/9, f. 12: her father signs as Pires",
    "justification": "New scan from the archive, one word is now 140 pixels wide",
    "outside_the_book": "The act of 1690 names the older wedding of the parents, 4 May 1671",
}
# Short values. They may be right by chance, so a copy of them is not refused.
_SHORT = {
    "register": "CNT14/3/7", "source_id": "CNT14/3/7", "resource": "register:CNT14/3/7", "years": "1700-1710", "page": "m0012", "image_id": "m0012",
    "person": "Rosa Papoila", "owner": "ana", "reconciler": "ana", "model": "claude-opus-5-6", "model_id": "claude-opus-5-6", "answered_by": "claude-opus-5-6",
    "relation": "child-of", "to": "ancestry.com", "span_id": "CNT14-3-7-image-12-act-3", "reading": "P[e]res", "could_also_be": "1751", "field_scope": "act 3, line 2",
    "for_family": "openai-gpt-frontier", "root": "Rosa Papoila",
}
_AFTER = {"evidence": "=", "resource": ":"}  # act=CITATION, register:CODE


def _plain(text: str) -> str:
    """The words without case, accents and punctuation, each once: "None, none!" is "none"."""
    return " ".join(dict.fromkeys(re.findall(r"[^\W_]+", gm.strip_accents(text).casefold())))


def sample_in(option: str, text: str) -> str:
    """The sample text that still stands in an answer, or ""."""
    whole = text.strip()
    if whole.upper() in _WORDS and (whole.isupper() or option not in _ANY_WORD) or option == "person" and whole in {"A", "B"}:
        return whole
    found = _NEVER_AN_ANSWER.search(text) or _SAMPLE.search(text)
    if not found or found.re is _NEVER_AN_ANSWER:
        return found[0].strip() if found else ""
    own_letters = sum(c.isalpha() for c in _SAMPLE.sub(" ", text))
    return found[0] if own_letters < (SHORTEST_ANSWER if option in EXAMPLES else 1) else ""


def problem_with(option: str, text: str, needed: bool = True) -> str:
    """Why this answer does not count, with an example of a real one. "" when it is somebody's own answer."""
    name, example = "--" + option.replace("_", "-"), EXAMPLES.get(option) or _SHORT.get(option)
    said = text.partition(_AFTER[option])[2] or text if option in _AFTER else text
    if sample := sample_in(option, said):
        wrong = f"still holds the sample text \"{sample}\""
    elif option in EXAMPLES and _plain(text) == _plain(example):
        wrong = "only repeats the example of this program"
    elif option not in _ANY_WORD and _plain(said) in (_PUT_OFF if option in _MAY_BE_NONE else _PUT_OFF | _NONE):
        wrong = f"only says \"{hio.clean_excerpt(said.strip(), 40, '')}\""
    else:
        return ""
    advice = "Write your own answer" if example else "Look up the real value"
    advice += "." if needed else f", or leave {name} out."
    return f"{name} {wrong}, so nobody can check it. {advice} {f'For example: {name} {hio.quoted(example)}' if example else 'Do not guess it.'}"


def left_in(row: str) -> str:
    """The sample text that still stands in a row of a list, or ""."""
    found = _NEVER_AN_ANSWER.search(row)
    return found[0] if found else ""


def refuse(**answers: str | Iterable[str]) -> None:
    """For the commands that write: raise ValueError for the first answer that is only sample text."""
    for option, value in answers.items():
        for text in [value] if isinstance(value, str) else value:
            if problem := problem_with(option, text):
                raise ValueError(problem)
