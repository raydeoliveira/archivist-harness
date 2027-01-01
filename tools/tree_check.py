#!/usr/bin/env python3
"""Report the probable errors in a family tree (GEDCOM), worst first, with what would settle each one.

The report never changes the tree and never merges anybody. Exit code 1 means that probable errors
or damaged text were found, 2 that the file or an option could not be used.
A finding shows a conflict, not which side is wrong. No finding is no proof that the tree is right.

An exceptions file holds findings that a person has checked against the source:
    {"ignore": [{"key": "same-date-relatives:1f0c9a2b41", "reason": "Twins: one act names both, Baptisms 1750 f. 12"}]}
The key stands behind each finding. It changes with the dates, so a changed record is shown again.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

import argparse
from collections import Counter, deque
from datetime import date
import hashlib
import json
from pathlib import Path
import sys
from typing import Any, Iterable

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import tree_rules as tr  # noqa: E402

SHORTEST_REASON = 12
PRIVATE_SCORE = {"error": 80, "review": 50, "advice": 20}  # when somebody in a finding may be living


def finding_key(finding: tr.Finding) -> str:
    text = "|".join([finding.test, *sorted(finding.records), *finding.basis])
    return f"{finding.test}:{hashlib.sha256(text.encode('utf-8')).hexdigest()[:10]}"


def read_exceptions(path: Path | None) -> dict[str, str]:
    """Reviewed findings, key -> reason. Every entry needs a reason that says what was checked."""
    if path is None:
        return {}
    data = hio.read_json(path)
    entries = data.get("ignore") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise ValueError(f"{path} must look like {{\"ignore\": [{{\"key\": \"...\", \"reason\": \"...\"}}]}}.")
    out = {}
    for number, entry in enumerate(entries, 1):
        key, reason = (str(entry.get(k) or "").strip() for k in ("key", "reason")) if isinstance(entry, dict) else ("", "")
        if not key or len(reason) < SHORTEST_REASON:
            raise ValueError(f"Entry {number} in {path} needs a key and a reason that says which source was checked.")
        out[key] = reason
    return out


def _chosen_tests(only: Iterable[str]) -> list[str]:
    names = [name.strip() for item in only for name in item.split(",") if name.strip()]
    unknown = [name for name in names if name not in tr.TESTS]
    if unknown:
        raise ValueError(f"Unknown test: {', '.join(unknown)}. Tests: {', '.join(tr.TESTS)}.")
    return names or list(tr.TESTS)


def run_tests(facts: tr.Facts, names: Iterable[str], *, every_comparison: bool = True) -> list[tr.Finding]:
    """Run the chosen tests. Two test names can share one function, and every comparison can end as `compare-with-living`.

    Without `every_comparison`, that one holds only what the other chosen tests compared. This is twenty times as fast.
    """
    wanted = set(names)
    functions = dict.fromkeys(test.run for name, test in tr.TESTS.items() if name in wanted or every_comparison and tr.COMPARE in wanted)
    found = [tr.for_a_report(facts, finding) for run in functions for finding in run(facts)]
    compared = {tuple(finding.people): finding for finding in found if finding.test == tr.COMPARE}  # one line for each pair: two would say how much is equal
    chosen = [finding for finding in found if finding.test in wanted and finding.test != tr.COMPARE]
    return [_without_private_dates(facts, finding) for finding in (*chosen, *(compared.values() if tr.COMPARE in wanted else ()))]


def pairs_to_compare(number: int) -> str:
    """Beside a line with the birthday of @A@, "Compare @A@ and @B@ (possibly living)" gives the other birthday away. So a report with other lines says only how many pairs there are."""
    return (f"{hio.count(number, 'pair')} of records, one of them about somebody who may be living, {'has' if number == 1 else 'have'} something equal or too close together. "
            f"Beside other lines that would give the person away. See {'it' if number == 1 else 'them'} alone: archivist tree-check FILE --only {tr.COMPARE}")


def _without_private_dates(facts: tr.Facts, finding: tr.Finding) -> tr.Finding:
    """The key of a finding is made from its dates, and its score from ages.

    Somebody could try every day until the key fits, so the dates of people who may be living stay out of both.
    """
    couples = (facts.tree.families[fid].spouses for fid in finding.families if fid in facts.tree.families)
    if any(pid in facts.living for pid in (*finding.people, *finding.others, *(pid for couple in couples for pid in couple))):
        finding.basis, finding.score = [], PRIVATE_SCORE[finding.level]
    return finding


def person_id(tree: gm.Tree, said: str) -> str:
    """The record number that stands behind "@I1@", "I1" or a full name that only one person has."""
    root = f"@{said.strip().strip('@')}@"
    if root in tree.people:
        return root
    wanted = gm.name_key(said).full.strip()
    found = [person for person in tree.people.values() if wanted and person.key.full.strip() == wanted]
    if len(found) == 1:
        return found[0].id
    if not found:
        raise ValueError(f'"{said.strip()}" is not a person in this file. Give the record number, such as @I1@, or the full name as it stands in the file.')
    living = tr.Facts(tree, gm.day_of(date.today())).living
    shown = [person.id if person.id in living or not (known := person.date("BIRT", "BAPM", "CHR", "DEAT", "BURI")) else f"{person.id} ({known.raw})" for person in found[:10]]
    raise ValueError(f"{len(found)} people in this file have this name. Give the record number of the right one: {', '.join(shown)}{' and more' if len(found) > 10 else ''}.")


def ancestors(tree: gm.Tree, root: str) -> dict[str, int]:
    """Person ID -> generation, with the root as 1. The root is a record number or a name that only one person has."""
    root = person_id(tree, root)
    found, queue = {root: 1}, deque([root])
    while queue:
        pid = queue.popleft()
        for link in tree.people[pid].famc:
            family = tree.families.get(link.family)
            for parent in family.spouses if family else ():
                if parent in tree.people and parent not in found:
                    found[parent] = found[pid] + 1
                    queue.append(parent)
    return found


def _as_dict(finding: tr.Finding, generation: int | None) -> dict[str, Any]:
    out = {
        "key": finding_key(finding), "test": finding.test, "level": finding.level, "score": finding.score,
        "records": finding.records, "message": finding.message,
    }
    return out | ({"generation": generation} if generation else {})


def check_tree(
    raw: bytes, *, only: Iterable[str] = (), root: str = "", exceptions: dict[str, str] | None = None, today: date | None = None,
) -> dict[str, Any]:
    """Run the tests on GEDCOM bytes and return the full report."""
    names = _chosen_tests(only)
    tree = gm.parse_tree(raw)
    if not tree.people:
        raise ValueError("No people were found. Is this a GEDCOM file?")
    line = ancestors(tree, root) if root else {}
    facts = tr.Facts(tree, gm.day_of(today or date.today()))
    shown, ignored, left = [], [], dict(exceptions or {})
    for finding in run_tests(facts, names):
        generation = min((line[p] for p in finding.people if p in line), default=None)
        if root and generation is None:
            continue
        item = _as_dict(finding, generation)
        reason = left.pop(item["key"], None) or (exceptions or {}).get(item["key"])
        (ignored if reason else shown).append(item | ({"reason": reason} if reason else {}))
    pairs = [f for f in shown if f["test"] == tr.COMPARE] if names != [tr.COMPARE] else []
    shown = [f for f in shown if f not in pairs]
    ignored = [f if f["test"] != tr.COMPARE or names == [tr.COMPARE] else {part: f[part] for part in ("key", "test", "reason")} for f in ignored]
    shown.sort(key=lambda f: (tr.LEVELS.index(f["level"]), f.get("generation", 0), -f["score"], f["test"], f["records"]))
    return {
        "schema_version": 1,
        "people": len(tree.people),
        "families": len(tree.families),
        "counts": {level: sum(f["level"] == level for f in shown) for level in tr.LEVELS},
        "meaning": tr.MEANING,
        "limits": tr.LIMITS,
        "only": names if only else [],
        "tests": _test_table(names, shown),
        "findings": shown,
        "pairs_to_compare": len(pairs),
        "ignored": ignored,
        "unused_exceptions": sorted(left),
        "file_warnings": tree.warnings,
        "baptized_as_adults": [pid for pid, person in tree.people.items() if facts.baptized_grown_up(person)],
        "dates_not_understood": [f"{owner}: {'(hidden)' if _may_be_living(facts, owner) else raw}" for owner, raw in tree.unread_dates],
    }


def _may_be_living(facts: tr.Facts, owner: str) -> bool:
    """The person, or one of the couple."""
    family = facts.tree.families.get(owner)
    return any(pid in facts.living for pid in (family.spouses if family else [owner]))


def _test_table(names: Iterable[str], shown: list[dict[str, Any]]) -> dict[str, Any]:
    counts = Counter(f["test"] for f in shown)
    return {
        name: {"found": counts[name], "why": tr.TESTS[name].why, "settle": tr.TESTS[name].settle, "weight": tr.weight(name)}
        for name in names if counts[name]
    }


def check_file(path: Path, *, ignore_path: Path | None = None, **options: Any) -> dict[str, Any]:
    raw = hio.read_verified(path)
    report = check_tree(raw, exceptions=read_exceptions(ignore_path), **options)
    return {"file": str(path), "sha256": hio.sha256_bytes(raw), **report}


def format_report(report: dict[str, Any], limit: int) -> str:
    """Plain text: one block for each test, with the reason once and at most `limit` findings."""
    counts = report["counts"]
    lines = [
        f"{hio.count(report['people'], 'person', 'people')}, {hio.count(report['families'], 'family', 'families')}. "
        f"{hio.count(counts['error'], 'probable error')}, {counts['review']} to review, {counts['advice']} advice.",
    ]
    lines += [report["meaning"]] if report["findings"] else []
    lines += [f"! {warning}" for warning in report["file_warnings"][:5]]
    if report["dates_not_understood"]:
        some = "; ".join(report["dates_not_understood"][:5])
        lines.append(f"! {hio.count(len(report['dates_not_understood']), 'date')} could not be read, and nothing was compared with {'it' if len(report['dates_not_understood']) == 1 else 'them'}: {some}")
    if grown_up := report["baptized_as_adults"]:
        lines.append(f"! {hio.count(len(grown_up), 'person', 'people')} baptized as an adult, by an age or a note, so the baptism sets no limit for the birth: {', '.join(grown_up[:5])}"
                     f"{' and more' if len(grown_up) > 5 else ''}. If that is wrong, say it in other words in the note.")
    for level in tr.LEVELS:
        for name in dict.fromkeys(f["test"] for f in report["findings"] if f["level"] == level):
            found = [f for f in report["findings"] if (f["level"], f["test"]) == (level, name)]
            lines += ["", f"{level.upper()} {name} ({len(found)})", f"  Why:    {tr.TESTS[name].why}", f"  Settle: {tr.TESTS[name].settle}"]
            lines += [f"  Weight: {weight}"] if (weight := tr.weight(name, level)) else []
            for item in found[:limit] if limit else found:
                generation = f"generation {item['generation']}: " if "generation" in item else ""
                lines.append(f"  - {generation}{item['message']} [{item['key']}]")
            if limit and len(found) > limit:
                lines.append(f"  ... and {len(found) - limit} more: --only {name} --limit 0")
    if report["pairs_to_compare"]:
        lines += ["", pairs_to_compare(report["pairs_to_compare"])]
    elif report["only"] and tr.COMPARE not in report["only"]:
        lines += ["", f"A comparison with somebody who may be living has its own name and is not in this report: --only {tr.COMPARE}"]
    if report["ignored"]:
        lines += ["", f"Not shown because a person reviewed them: {len(report['ignored'])}."]
    if report["unused_exceptions"]:
        some = ", ".join(report["unused_exceptions"][:5])
        lines.append(f"Exceptions that match nothing now (record changed or fixed): {len(report['unused_exceptions'])}. {some}")
    lines += ["", report["limits"], "Before you publish a tree: archivist before publish --file FILE --to SITE"]
    return "\n".join(lines)


def _parser() -> argparse.ArgumentParser:
    p = hio.Parser(prog="archivist tree-check", description="Report the probable errors in a GEDCOM file. Changes nothing.")
    p.add_argument("gedcom", type=Path, nargs="?", help="GEDCOM file to check.")
    p.add_argument("--json", action="store_true", help="Print the full report as JSON.")
    p.add_argument("--only", action="append", default=[], metavar="TEST", help="Run only this test. Repeat, or separate with commas.")
    p.add_argument("--root", default="", metavar="PERSON", help="Show only findings about this person and the ancestors, nearest first. A record number such as @I1@, or a full name.")
    p.add_argument("--ignore", type=Path, metavar="FILE", help="JSON file with reviewed exceptions. Each needs a reason.")
    p.add_argument("--limit", type=int, default=10, help="Findings shown for each test in the text report; 0 shows all.")
    p.add_argument("--list-tests", action="store_true", help="Print the tests with their reasons.")
    return p


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.list_tests:
        for name, test in tr.TESTS.items():
            print("\n".join([name, f"  Why:    {test.why}", f"  Settle: {test.settle}", *([f"  Weight: {tr.weight(name)}"] if tr.weight(name) else [])]))
        print(f"\n{tr.MEANING}\n{tr.LIMITS}")
        return 0
    if args.gedcom is None:
        print("NOT DONE: name the GEDCOM file to check, for example: archivist tree-check FILE.ged", file=sys.stderr)
        return 2
    report = check_file(args.gedcom, ignore_path=args.ignore, only=args.only, root=args.root)
    print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else format_report(report, max(0, args.limit)))
    return 1 if report["counts"]["error"] or report["file_warnings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
