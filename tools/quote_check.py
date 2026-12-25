#!/usr/bin/env python3
"""Compare quotations with the text that you typed from the page: `archivist quote-check --page typed.txt --file notes.md`.

Type the page from the picture first, before you open the notes. A copy of the notes proves nothing.
The report names, for each quotation, the words that do not stand on the page and the words that stand there in
another spelling. Letter case, line breaks, punctuation and [brackets] do not count. "..." marks a gap.
Exit code 0: every word stands on the page, side by side as quoted. 1: something differs. 2: nothing could be compared.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

import argparse
from collections import Counter
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import sys
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402

_QUOTED = re.compile(r"\"([^\"\n]{3,2000})\"|“([^”]{3,2000})”|«([^»]{3,2000})»|„([^“”]{3,2000})[“”]")
_GAP = re.compile(r"\[?(?:\.{3,}|…)\]?")
_CUT_WORD = re.compile(r"(?<=\w)[-=¬][ \t]*\n\s*(\w+)")
_WORD = re.compile(r"[^\W_]+(?:[.'’][^\W_]+)*")
SHORTEST_QUOTE = 2  # words
ALIKE = 0.6


def _words(text: str) -> list[tuple[str, int]]:
    """(word, line number). A word cut at the end of a line is joined, and Ma[no]el is Manoel."""
    out = []
    for number, line in enumerate(_CUT_WORD.sub(r"\1\n", text).splitlines(), 1):
        out += [(m[0].replace("’", "'").lower(), number) for m in _WORD.finditer(re.sub(r"[\[\](){}]", "", line))]
    return out


def quotations(text: str) -> list[str]:
    """Everything between quotation marks that has at least two words."""
    found = [next(part for part in m.groups() if part) for m in _QUOTED.finditer(text)]
    return list(dict.fromkeys(q for q in found if len(_words(q)) >= SHORTEST_QUOTE))


def _best_place(page: list[str], piece: list[str]) -> int:
    """Where on the page most of the words stand together."""
    wanted, size = Counter(piece), len(piece) + 2
    return max(range(max(1, len(page) - len(piece) + 1)), key=lambda i: (sum((wanted & Counter(page[i:i + size])).values()), page[i] == piece[0]), default=0)


def compare(page_text: str, quotation: str) -> dict[str, Any]:
    """Words of one quotation that differ from the typed page."""
    page = _words(page_text)
    known = {word for word, _ in page}
    lines, missing, elsewhere, respelled, total = [], [], [], [], 0
    for part in _GAP.split(quotation):
        piece = [word for word, _ in _words(part)]
        if not piece:
            continue
        total += len(piece)
        start = _best_place([word for word, _ in page], piece)
        here = [word for word, _ in page[start:start + len(piece) + 2]]
        lines.append(page[start][1])
        for tag, a, b, c, d in SequenceMatcher(None, piece, here, autojunk=False).get_opcodes():
            left = here[c:d] if tag == "replace" else []
            for word in piece[a:b] if tag != "equal" else ():
                twin = next((w for w in left if gm.fold_word(w) == gm.fold_word(word) or SequenceMatcher(None, w, word).ratio() >= ALIKE), "")
                if twin:
                    left.remove(twin)
                    respelled.append(f"{word} (page: {twin})")
                else:
                    (elsewhere if word in known else missing).append(word)
    return {
        "quotation": quotation, "words": total, "same": not (missing or elsewhere or respelled), "line": lines[0] if lines else 0,
        "not_on_the_page": missing, "not_at_this_place": elsewhere, "other_spelling": respelled,
    }


def check(page_text: str, quotes: list[str]) -> dict[str, Any]:
    if not _words(page_text):
        raise ValueError("The typed page holds no words. Type the act from the picture first.")
    if not quotes:
        raise ValueError("There is no quotation to compare. Give --quote, or a file with words between quotation marks.")
    results = [compare(page_text, quote) for quote in quotes]
    return {"quotations": len(results), "differ": sum(not r["same"] for r in results), "results": results}


def format_result(report: dict[str, Any]) -> str:
    lines = [f"Quotations compared: {report['quotations']}. Different from the typed page: {report['differ']}."]
    for item in report["results"]:
        if item["same"]:
            continue
        lines.append(f"- \"{hio.clean_excerpt(item['quotation'], 160)}\"")
        if len(item["not_on_the_page"]) * 2 > item["words"] > 2:
            lines.append("    Most of these words do not stand on this page. Invented, or from another page?")
        for title, field in (("Not on the page", "not_on_the_page"), ("On the page, but not here", "not_at_this_place"), ("Another spelling", "other_spelling")):
            lines += [f"    {title}: {', '.join(item[field])}"] if item[field] else []
        lines.append(f"    Compare with line {item['line']} of your text.")
    lines.append("If one quotation of a report is wrong, check all the others from it. This compares with your typed text, not with the picture.")
    return "\n".join(lines)


def _quotes_in_file(path: Path, record: str) -> list[str]:
    if path.suffix.lower() not in {".ged", ".gedcom"}:
        return quotations(hio.read_text_verified(path))
    tree = gm.load_tree(path)
    key = f"@{record.strip().strip('@')}@"
    owner = tree.people.get(key) or tree.families.get(key)
    if owner is None:
        raise ValueError("For a tree file name the person or family with --record, for example --record @I12@.")
    return quotations("\n".join([*owner.texts, *(tree.sources.get(s, "") for s in getattr(owner, "sources", ()))]))


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="archivist quote-check", description="Compare quotations with the text that you typed from the page.")
    p.add_argument("--page", type=Path, required=True, metavar="FILE", help="Text file with the act as you typed it from the picture.")
    p.add_argument("--quote", action="append", default=[], metavar="TEXT", help="A quotation to compare. Repeat for more.")
    p.add_argument("--file", type=Path, metavar="FILE", help="Compare every text between quotation marks in this note or tree file.")
    p.add_argument("--record", default="", metavar="@I1@", help="The person or family, when --file is a tree.")
    p.add_argument("--json", action="store_true", help="Print JSON.")
    args = p.parse_args(argv)
    quotes = args.quote + (_quotes_in_file(args.file, args.record) if args.file else [])
    report = check(hio.read_text_verified(args.page), quotes)
    print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else format_result(report))
    return 1 if report["differ"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
