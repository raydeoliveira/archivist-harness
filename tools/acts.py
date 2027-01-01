#!/usr/bin/env python3
"""`archivist acts`: list a register once, act by act, and let the list answer the later questions.

    archivist acts new CODE                 make the empty list page_index/CODE.tsv
    archivist acts check [CODE]             what is wrong in which line, and which pictures nobody has listed
    archivist acts match --gedcom TREE      compare all acts with the tree, and test the list of empty searches
Exit 0: done. Exit 1: lines or empty searches must be corrected. Exit 2: not possible; the reason is printed.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import acts_index as ai  # noqa: E402
import acts_match as am  # noqa: E402
import book_cards as bc  # noqa: E402
import harness_io as hio  # noqa: E402
import sample_text as sx  # noqa: E402
import tree_rules as tr  # noqa: E402
import vault_lookup as vl  # noqa: E402

DEFAULT_LIMIT = 20


def _limited(texts: list[str], limit: int) -> list[str]:
    if limit <= 0 or len(texts) <= limit:
        return texts
    return [*texts[:limit], f"... and {len(texts) - limit} more. Add --limit 0 to see all."]


# --------------------------------------------------------------------------------------
# new
# --------------------------------------------------------------------------------------

def new_list(vault: Path, code: str) -> str:
    """Make the empty list of a register. A second list of the same book is refused."""
    hio.require_vault(vault)
    if sx.sample_in("code", code) or not (vl.written_code(code) or vl.Register(code).named_in(code)):
        raise ValueError(f"\"{code}\" is no name for a register. Give its shelf code, for example CNT14/3/7, or its place, kind and years.")
    path = ai.folder_of(vault) / ai.file_name(code)
    lists = [acts for acts in ai.lists_for(vault, code) if vl.same_book(acts.book, code) or acts.path == path]
    held = next((acts for acts in lists if hio.read_verified(acts.path).strip()), None)  # an empty file is no list
    if held:
        raise ValueError(f"This book has a list already: {held.path}, with {hio.count(len(held.acts), 'act')}. Add your lines there, so that nobody lists a page twice.")
    hio.write_text_atomic(path, ai.HEADER.format(book=" ".join(code.split())))
    return "\n".join([
        f"Made {path}. Its first lines explain the columns.",
        "Write one line for each act, page after page, also for the acts that you do not need today. The next question then finds its act there.",
        'What to write for twins, two villages or a second marriage: archivist playbook handwriting_steps --section "The list of a book"',
        f"Afterwards: archivist acts check {hio.quoted(code)}{vl.vault_option(vault)}",
        *filter(None, [hio.how_to_call()]),
    ])


# --------------------------------------------------------------------------------------
# check
# --------------------------------------------------------------------------------------

def find_lists(vault: Path, wanted: list[str]) -> list[ai.ActList]:
    """The lists with these codes or file names. Without any, all lists of the vault."""
    if not wanted:
        hio.require_vault(vault)
        if found := ai.all_lists(ai.folder_of(vault)):
            return found
        raise FileNotFoundError(f"There is no list of acts in {ai.folder_of(vault)} yet. Make one with: archivist acts new CODE{vl.vault_option(vault)}")
    out: dict[Path, ai.ActList] = {}
    for one in wanted:
        files = [path for path in (Path(one), vault / one, ai.folder_of(vault) / one) if path.is_file()]
        lists = [ai.ActList(files[0], str(one))] if files else [] if one.endswith(".tsv") else ai.lists_for(hio.require_vault(vault), one)
        if not lists:
            code = Path(one).stem if one.endswith(".tsv") else one
            raise FileNotFoundError(f"There is no list of acts for {one}. Make one with: archivist acts new {hio.quoted(code)}{vl.vault_option(vault)}")
        out |= {acts.path.resolve(): acts for acts in lists}
    return list(out.values())


def outside_the_book(acts: ai.ActList, card: bc.Card) -> list[tuple[int, str]]:
    """Acts that the card of the book does not expect: from other years, or on a picture that the book does not have."""
    spans = [(card.years.first, card.years.last), *filter(None, map(vl.year_range, card.also))] if card.years else []
    other = [act.line for act in acts.acts if spans and act.date.known and not any(ai.in_years(act, years) for years in spans)]
    behind = [act.line for act in acts.acts if card.pictures and act.picture not in card.pictures.numbers]
    out = []
    if other:
        out.append((other[0], f"{_these('date', other)} outside the years of this book, {card.years} by its card. Misread, or is the card wrong?"))
    if behind:
        out.append((behind[0], f"{_these('picture', behind)} outside this book, which has the pictures {card.pictures} by its card. Is it the right book?"))
    return out


def _these(word: str, lines: list[int]) -> str:
    return f"the {word} is" if len(lines) == 1 else f"the {word}s in the lines {ai.spans(lines)} are"


def report(acts: ai.ActList, card: bc.Card | None = None) -> dict[str, Any]:
    wrong, doubts = ai.check(acts)
    doubts = sorted(doubts + outside_the_book(acts, card)) if card else doubts
    pictures = card.pictures.numbers if card and card.pictures else None
    return {
        "file": acts.name, "register": acts.book, "acts": len(acts.acts), "summary": ai.summary(acts),
        "wrong": [{"line": line, "text": text} for line, text in wrong],
        "look_again": [{"line": line, "text": text} for line, text in doubts],
        "without_a_line": acts.left_open(pictures), "last": acts.last, "pictures_of_the_book": len(pictures) if pictures else None,
        **{state.replace(" ", "_"): sorted({n for pages in acts.pages if pages.state == state for n in pages.pictures})
           for state in (ai.SEARCHED, ai.UNREADABLE, ai.CLOSED)},
    }


def format_report(found: dict[str, Any], limit: int, option: str) -> str:
    lines = [found["summary"]]
    for key, title in (("wrong", "Wrong. Correct these lines, or a search will miss the act"), ("look_again", "Look at the page again")):
        if found[key]:
            lines.append(f"{title} ({len(found[key])}):")
            lines += _limited([f"- Line {one['line']}: {one['text'].rstrip('.?')}{'?' if one['text'].endswith('?') else '.'}" for one in found[key]], limit)
    if left := found["without_a_line"]:
        of_all = f" of {found['pictures_of_the_book']}" if found["pictures_of_the_book"] else ""
        lines.append(f"Pictures without any line ({len(left)}{of_all}): {ai.spans(left)}. Nobody can say yet what stands there. A cover or an empty page gets a line of the kind \"{ai.EMPTY}\".")
    for state in (ai.SEARCHED, ai.UNREADABLE, ai.CLOSED):
        if pictures := found[state.replace(" ", "_")]:
            lines.append(f"{'Searched for one name only' if state == ai.SEARCHED else state.capitalize()} ({len(pictures)}): {ai.spans(pictures)}.")
    if not (found["wrong"] or found["look_again"]):
        lines.append("Every line can be used. That does not prove that the names are read correctly." if found["acts"] else "No act is listed yet.")
    if found["last"] and not found["pictures_of_the_book"]:
        lines.append(f"The list ends with picture {found['last']}. How many pictures has the book? Note it once: archivist book {hio.quoted(found['register'])} --set pictures=NUMBER{option}")
    return "\n".join(lines)


# --------------------------------------------------------------------------------------
# match
# --------------------------------------------------------------------------------------

GROUPS = {
    am.PROBABLE: "Probable",
    am.POSSIBLE: "Possible. Look for one more fact that fits, such as the village or the parents",
    am.NOBODY: "Nobody found: no couple of the tree fits, and no child with these parents. Search the tree by hand before you add somebody, because the program misses people with very common names",
}


def compare(vault: Path, gedcom: Path, wanted: list[str], folder: str = "") -> dict[str, Any]:
    """Every act of the lists beside the tree. Changes nothing."""
    lists = ai.all_lists(Path(folder)) if folder else find_lists(vault, wanted)
    if folder:
        lists = [acts for acts in lists if not wanted or any(vl.Register(code).named_in(f"{acts.book} {acts.path.stem}") for code in wanted)]
        if not lists:
            raise FileNotFoundError(f"There is no list of acts in {folder}{' for ' + ', '.join(wanted) if wanted else ''}. The folder must hold files such as CNT14_3_7.tsv.")
    tree = am.Matcher(hio.read_verified(gedcom))
    if not tree.tree.people:
        raise ValueError(f"{gedcom} holds no people. Is it the family tree, a GEDCOM file?")
    found = am.match(tree, lists)
    levels = Counter(one.hint.level for one in found)
    wrong, unclear = am.wrong_empty_searches(vl.VaultFiles(vault), lists) if vault.is_dir() else ([], 0)
    first = [pair for one in wrong[:1] for pair in one.found[:1]] + [(one.acts, one.act) for level in (am.PROBABLE, am.POSSIBLE) for one in found if one.hint.level == level][:1]
    return {
        "gedcom": str(gedcom), "people": len(tree.tree.people), "families": len(tree.tree.families),
        "lists": [acts.name for acts in lists], "acts": len(found), am.KNOWN: levels[am.KNOWN], am.HIDDEN: levels[am.HIDDEN],
        **{level: [{"act": one.acts.shown(one.act), "hint": one.hint.text, "people": one.hint.people} for one in found if one.hint.level == level] for level in GROUPS},
        "dates_without_source": [{"date": date, "act": one.acts.shown(one.act)} for one in found for date in one.no_source],
        "wrong_empty_searches": [{"row": one.entry.shown(), "acts": [acts.shown(act) for acts, act in one.found]} for one in wrong],
        "empty_searches_without_names": unclear, "empty_searches_compared": vault.is_dir(),
        "lines_not_used": sum(len(ai.check(acts)[0]) for acts in lists),
        "next": ai.to_open(*first[0], vl.vault_option(vault)) if first and vault.is_dir() else "",
    }


def format_comparison(found: dict[str, Any], limit: int, option: str) -> str:
    lines = [
        f"Compared {hio.count(found['acts'], 'act')} of {hio.count(len(found['lists']), 'list')} ({', '.join(found['lists'][:6])}{', ...' if len(found['lists']) > 6 else ''}) "
        f"with {hio.count(found['people'], 'person', 'people')} and {hio.count(found['families'], 'family', 'families')} of {found['gedcom']}.",
        f"In the tree already: {found[am.KNOWN]}.",
    ]
    if found[am.HIDDEN]:
        lines.append(f"Not compared, because people in acts of the last {tr.LIVING_YEARS} years may be living: {found[am.HIDDEN]}.")
    if found["lines_not_used"]:
        lines.append(f"Something is wrong in {hio.count(found['lines_not_used'], 'line')} of the lists, so these acts may be missed: archivist acts check{option}")
    if rows := found["wrong_empty_searches"]:
        lines += ["", f"Empty searches that a list contradicts ({len(rows)}). Open the page. When the act is there, write \"corrected\" and the picture into that row:"]
        lines += _limited([f"- {one['row']}\n" + "\n".join(f"  The list has it: {act}" for act in one["acts"][:3]) for one in rows], limit)
    if rows := found["dates_without_source"]:
        lines += ["", f"Dates of the tree that name no source, on the very day of an act ({len(rows)}). Open the page. When it is their act, cite it:"]
        lines += _limited([f"- {one['date']}\n  {one['act']}" for one in rows], limit)
    for level, title in GROUPS.items():
        if found[level]:
            lines += ["", f"{title} ({len(found[level])}):"]
            lines += _limited([f"- {one['act']}" + (f"\n  {one['hint']}" if one["hint"] else "") for one in found[level]], limit)
    lines += ["", "These are hints. The program compares names, places and years, and it does not see a name that was read wrongly."]
    if found[am.PROBABLE] or found[am.POSSIBLE]:
        lines.append(f"Open the page of a hint before you use it{', for the first one: ' + found['next'] if found['next'] else '.'}")
    if found["empty_searches_without_names"]:
        lines.append(f"{hio.count(found['empty_searches_without_names'], 'empty search', 'empty searches')} about these books could not be tested: write \"for NAME\" into the row.")
    if not found["empty_searches_compared"]:
        lines.append("The list of empty searches was not tested, because there is no vault here. Name it with --vault.")
    return "\n".join(lines)


# --------------------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------------------

def _parser() -> argparse.ArgumentParser:
    p = hio.Parser(prog="archivist acts", description="List a register once, act by act, check the list, and compare it with a family tree. Add --vault FOLDER when the vault is not ./vault.")
    sub = p.add_subparsers(dest="cmd", required=True)
    new = sub.add_parser("new", help="Make the empty list of a register: page_index/CODE.tsv.")
    new.add_argument("code", metavar="CODE", help="Shelf code of the register, for example CNT14/3/7.")
    check = sub.add_parser("check", help="What is wrong in which line, and which pictures nobody has listed.")
    check.add_argument("lists", nargs="*", metavar="CODE", help="Shelf code or file of a list. Without it, all lists of the vault.")
    check.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help=f"How many lines of each kind; 0 shows all. Default {DEFAULT_LIMIT}.")
    match = sub.add_parser("match", help="Compare all acts with a family tree. Prints hints and changes nothing.")
    match.add_argument("lists", nargs="*", metavar="CODE", help="Only the lists of these registers. Without it, all lists of the vault.")
    match.add_argument("--gedcom", required=True, metavar="TREE", help="The family tree, a GEDCOM file.")
    match.add_argument("--index", default="", metavar="FOLDER", help="A folder with lists of acts, when they are not in the vault.")
    match.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help=f"How many hints of each group; 0 shows all. Default {DEFAULT_LIMIT}.")
    for one in (new, check, match):
        one.add_argument("--json", action="store_true", help="Print JSON.")
    return p


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    vault_raw, rest = hio.extract_vault_arg(argv)
    args, vault = _parser().parse_args(rest), Path(vault_raw)
    if args.cmd == "new":
        text = new_list(vault, args.code)
        print(json.dumps({"made": str(ai.folder_of(vault) / ai.file_name(args.code))}, ensure_ascii=False) if args.json else text)
        return 0
    if args.cmd == "match":
        result = compare(vault, Path(args.gedcom), args.lists, args.index)
        print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else format_comparison(result, args.limit, vl.vault_option(vault)))
        return 1 if result["wrong_empty_searches"] else 0
    found = [report(acts, bc.card_of(vault, acts.book)) for acts in find_lists(vault, args.lists)]
    wrong = any(one["wrong"] for one in found)
    parts = [format_report(one, args.limit, vl.vault_option(vault)) for one in found]
    if not wrong and any(one["acts"] for one in found):
        parts.append(f"Compare the acts with the family tree: archivist acts match --gedcom TREE{vl.vault_option(vault)}")
    print(json.dumps(found, indent=2, ensure_ascii=False) if args.json else "\n\n".join(parts))
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
