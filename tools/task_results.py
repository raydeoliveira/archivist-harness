#!/usr/bin/env python3
"""What a closed task must tell the next reader: the outcome in one word, a result that says where or how far, and a finished file.

Others search the list of tasks, not the files behind it. When it says "done", they learn nothing and do the work again.
Pure Python 3 standard library only. Changes nothing.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import re
import sys
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import book_parts as bp  # noqa: E402
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import vault_lookup as vl  # noqa: E402

OUTCOMES = {
    "found": "a new fact. The result names book and page, or a link.",
    "lead": "a hint that still needs a record.",
    "nothing": "searched and not found. The result names the pages or years.",
    "rework": "known material checked, corrected or copied. No new fact.",
    "changed": "a file, the tree or a website is different now.",
    "blocked": "not possible now. The result names the day of the next try.",
    "stopped": "ended before the work was complete.",
}
SHORTEST_RESULT = 16  # letters, without the empty words
SHORTEST_REASON = 8
EXAMPLE = "Images 1-140 read at full size: nobody called Papoila. Image 33 cannot be read"  # refused when somebody copies it
_EMPTY = frozenset(
    "done ok okay complete completed finished closed ended ready success successful successfully task work job all everything good fine is was the a as and "
    "see file files report notes note handoff result results attached above below planned requested feito pronto concluido terminado completo".split()
)
_LINK = re.compile(r"https?://\S|\bwww\.\w|\bark:/\d", re.IGNORECASE)
_ENTRY = re.compile(r"\b(?:entry|act|item|line|certificate|number|no|nr|grave|plot|assento|registo|registro)\b[.:\s]*\d", re.IGNORECASE)
_BOOK = re.compile(
    r"\b(?:books?|registers?|volumes?|vol|films?|rolls?|reels?|census|piece|bundle|newspaper|gazette|bible|certificates?|cemetery|livros?|liv|maco|caixa|"
    r"registre|kirchenbuch)\b|фонд|дело|[卷册冊谱譜]", re.IGNORECASE)
_NOT_FOUND = re.compile(
    r"\b(?:[Nn]othing|[Nn]obody|[Nn]o one|[Nn]one|[Nn]ot (?:found|there|listed|named)|(?:[Nn]o|0) (?:match|hit|entr|trace|record|result|sign)\w*|[Nn]o [A-Z]\w+|"
    r"[Nn]ada|[Nn]inguem|[Nn]enhuma?|[Nn]ao (?:encontrad[oa]|consta|ha))\b")


FIRST_LINES = 20  # of a findings file: here a reader sees whether somebody is still at work
_UNFINISHED = re.compile(
    r"(?:\b(?:work |still )?in progress|\bwip|\bnothing (?:found )?yet|\bno (?:findings?|results?|entries) yet|\bto be (?:filled|completed|written)|\btbd|"
    r"\bem (?:curso|andamento)|\b(?:por|a) preencher)\b", re.IGNORECASE)
_BLANKS = re.compile(r"_{2,} (?:to|-) _{2,}")  # "images __ to __" in a form that nobody filled in
_HEADING = re.compile(r"\s{0,3}(#{1,6})\s+[\d.)]*\s*(.*)")


def _says(result: str) -> int:
    """How many letters are left without words such as "done". A Chinese sign counts for two."""
    words = re.findall(r"[^\W_]+", gm.strip_accents(result).lower())
    return sum(2 if letter > "\u2e7f" else 1 for word in words if word not in _EMPTY for letter in word)


def is_reason(text: str) -> bool:
    return _says(text) >= SHORTEST_REASON


def _names_a_place(result: str, task: dict[str, Any]) -> bool:
    """A link, or a page. The book may stand in the question or in what was reserved."""
    if _LINK.search(result):
        return True
    known = [result, task.get("question", ""), *task.get("resources", ())]
    in_a_book = any(vl.register_codes(text) or vl.year_range(text) or _BOOK.search(gm.strip_accents(text)) or bp.read_name(text).is_book for text in known)
    return in_a_book and (bp.names_pages(result) or bool(_ENTRY.search(result)))


def next_try(result: str) -> str:
    """The first day in the text that is not over yet, or ""."""
    days = []
    for text in re.findall(r"\b\d{4}-\d{2}-\d{2}\b", result):
        try:
            days.append(date.fromisoformat(text))
        except ValueError:
            continue
    return min((day.isoformat() for day in days if day >= date.today()), default="")


def likely_outcome(result: str, task: dict[str, Any]) -> str:
    """For a command that names no outcome. The careful word is "stopped": it promises nothing."""
    empty = _NOT_FOUND.search(gm.strip_accents(result))
    if empty:
        return "nothing" if bp.names_pages_or_years(result) else "stopped"
    return "found" if _names_a_place(result, task) else "stopped"


def _and(result: str, more: str) -> str:
    return f"{result}{'' if result[-1] in '.!?。' else '.'} {more}"


def problem_with(outcome: str, result: str, task: dict[str, Any]) -> tuple[str, str, str] | None:
    """(what is wrong, the outcome and the result to print in the corrected command), or None when the result can stand."""
    copied = result.strip(" .") == EXAMPLE
    if copied or _says(result) < SHORTEST_RESULT:
        said = "This is only the example of this program" if copied else f"\"{result.strip()}\" tells the next reader nothing" if result.strip() else "The result is empty"
        return (f"{said}. Others search this list, not your files. Say what came out, also when nothing was found: where you looked, for whom, and what is still open. "
                f"For example: --result {hio.quoted(EXAMPLE)}", outcome if outcome in OUTCOMES else "stopped", "TEXT")
    if outcome not in OUTCOMES:
        words = "\n".join(f"  {word:<8} {meaning}" for word, meaning in OUTCOMES.items())
        wrong = f"\"{outcome}\" is not one of the outcomes" if outcome else "--outcome is missing"
        return (f"{wrong}. The outcome tells others in one word what came out:\n{words}\n"
                "This is your command with a word that may fit. Change the word if another one is true.", likely_outcome(result, task), result)
    if outcome == "found" and not _names_a_place(result, task):
        return ("\"found\" needs the place, or nobody can check it: book and page, or a link. Without a record it is a \"lead\".", outcome, _and(result, "It stands in CODE, PAGE."))
    if outcome == "nothing" and not bp.names_pages_or_years(result):
        return ("\"nothing\" needs the pages or years that you searched, or somebody will search them again.", outcome, _and(result, "Searched: FIRST-LAST."))
    if outcome == "blocked" and not next_try(result):
        return (f"\"blocked\" needs the day of the next try, or nobody comes back to it. Write it like {date.today() + timedelta(days=7)}.", outcome, _and(result, "Next try: YEAR-MONTH-DAY."))
    return None


def _still_open(line: str) -> str:
    """The words in a heading, or at the beginning of a line, that say the work goes on. A sentence may mention them."""
    if blanks := _BLANKS.search(line):
        return blanks[0]
    if not (found := _UNFINISHED.search(line)):
        return ""
    before = re.sub(r"^[^:|]{0,30}[:|]", "", line[:found.start()])  # without a label such as "Status:"
    return found[0] if _HEADING.match(line) or len(re.findall(r"\w+", before)) <= 2 else ""


def unfinished_lines(text: str) -> list[str]:
    """What the first lines of a findings file still leave open: "in progress", blanks of a form, and headings with nothing below them."""
    text = re.sub(r"<!--.*?-->", lambda note: "\n" * note[0].count("\n"), text, flags=re.DOTALL)
    rows, in_code = [], False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(("```", "~~~")):
            in_code = not in_code
        if re.search(r"[^\W_]", line):
            heading = None if in_code else _HEADING.match(line)
            rows.append((number, line.strip(), len(heading[1]) if heading else 0, heading[2] if heading else ""))
    title = next((number for number, _, level, _ in rows if level), 0)
    out = []
    for at, (number, line, level, words) in enumerate(rows):
        if number > FIRST_LINES:
            break
        last = at + 1 == len(rows)
        below = 1 if last else rows[at + 1][2]
        if words_left := _still_open(line):
            out.append(f"line {number} still says \"{words_left}\": {line[:80]}")
        elif level and 0 < below <= level and (last or number != title) and not re.search(r"\d|[:\u2013\u2014-]\s+\S", words):  # "Image 12: no entry" says enough
            out.append(f"line {number} is a heading with nothing below it: {line[:80]}")
    return out
