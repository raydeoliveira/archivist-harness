#!/usr/bin/env python3
"""Show the few rules that matter for the step you are about to take: `archivist lessons --step read`.

The rules stand in `config/lessons.json`. Each is an object with these fields:
    id        short unique name: letters, digits and hyphens
    title     a few words, at most 80 characters
    rule      what to do, one or two sentences, at most 240 characters
    why       what went wrong without the rule, at most 600 characters
    guard     how to check that the rule was kept, at most 600 characters
    steps     one or more of: search, read, link, write, publish, handoff
    severity  critical, high or normal
    command   optional: the command that does the check, starting with "archivist "
Order in the file is order of use: within one severity the first rule is shown first.
The file is public. `archivist lessons --check` refuses internal record numbers, local paths and addresses.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import harness_io as hio  # noqa: E402
import public_text as pt  # noqa: E402

DEFAULT_LESSONS_PATH = hio.resolve_asset("config/lessons.json")
STEPS = ("search", "read", "link", "write", "publish", "handoff")
SEVERITIES = ("critical", "high", "normal")
DEFAULT_LIMIT = 5
_LONGEST = {"title": 80, "rule": 240, "why": 600, "guard": 600, "command": 200}
_REQUIRED = ("id", "title", "rule", "why", "guard", "steps", "severity")
_ID = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,47}")


def problems_in(data: Any) -> list[str]:
    """Everything that is wrong with a lessons file, in plain words. Empty when it can be used."""
    items = data.get("lessons") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        return ["The file must be an object with a list \"lessons\" that has at least one entry."]
    found, seen = [], set()
    for number, item in enumerate(items, 1):
        if not isinstance(item, dict):
            found.append(f"Entry {number} is not an object.")
            continue
        name = str(item.get("id") or f"entry {number}")
        found += [f"{name}: {problem}" for problem in _problems_in_one(item)]
        if name in seen:
            found.append(f"{name}: the id is used twice.")
        seen.add(name)
    covered = {step for item in items if isinstance(item, dict) for step in item.get("steps") or ()}
    return found + [f"No rule covers the step {step}." for step in STEPS if step not in covered]


def _problems_in_one(item: dict[str, Any]) -> list[str]:
    found = [f"the field {field} is missing or empty." for field in _REQUIRED if not item.get(field)]
    found += [f"unknown field {field}." for field in item if field not in _REQUIRED and field != "command"]
    if item.get("id") and not _ID.fullmatch(str(item["id"])):
        found.append("the id may hold letters, digits and hyphens only, and must begin with a letter.")
    for field, longest in _LONGEST.items():
        value = item.get(field)
        if value and not isinstance(value, str):
            found.append(f"the field {field} must be text.")
        elif value and len(value) > longest:
            found.append(f"the field {field} has {len(value)} characters; the limit is {longest}.")
    steps = item.get("steps")
    if steps and (not isinstance(steps, list) or any(step not in STEPS for step in steps)):
        found.append(f"steps must be a list with names from: {', '.join(STEPS)}.")
    if item.get("severity") and item["severity"] not in SEVERITIES:
        found.append(f"severity must be one of: {', '.join(SEVERITIES)}.")
    if isinstance(item.get("command"), str) and not item["command"].startswith("archivist "):
        found.append("the command must start with \"archivist \".")
    text = "\n".join(str(value) for key, value in item.items() if key != "id")
    return found + [f"{leak.kind} in public text: {leak.shown}" for leak in pt.leaks(text)]


def load_lessons(path: Path | None = None) -> list[dict[str, Any]]:
    source = path or DEFAULT_LESSONS_PATH
    data = hio.read_json(source)
    if data is None:
        raise FileNotFoundError(f"The lessons file is missing: {source}")
    problems = problems_in(data)
    if problems:
        raise ValueError(f"{source} cannot be used:\n- " + "\n- ".join(problems))
    return data["lessons"]


def for_step(step: str = "", *, limit: int | None = None, path: Path | None = None) -> dict[str, Any]:
    """The rules for one step, most serious first: every critical one, and at least five. `limit` 0 returns all of them."""
    if step and step not in STEPS:
        raise ValueError(f"Unknown step {step!r}. Steps: {', '.join(STEPS)}.")
    chosen = [item for item in load_lessons(path) if not step or step in item["steps"]]
    chosen.sort(key=lambda item: SEVERITIES.index(item["severity"]))
    if limit is None:
        limit = max(DEFAULT_LIMIT, sum(item["severity"] == "critical" for item in chosen))
    shown = chosen[:limit] if limit > 0 else chosen
    return {"step": step or "all", "shown": len(shown), "total": len(chosen), "lessons": shown}


def format_lessons(result: dict[str, Any], *, full: bool = False) -> str:
    """The rule first, because a reader in a hurry stops after one line."""
    lines = [f"Rules for the step \"{result['step']}\" ({result['shown']} of {result['total']}):"]
    for number, item in enumerate(result["lessons"], 1):
        lines.append(f"{number}. {item['rule']}")
        if full:
            lines += [f"   Why:   {item['why']}", f"   Guard: {item['guard']}"]
        if item.get("command"):
            lines.append(f"   Run:   {item['command']}")
        if full:
            lines.append(f"   [{item['id']}, {item['severity']}, {', '.join(item['steps'])}]")
    if result["shown"] < result["total"]:
        lines.append("More: --limit 0. Reasons: --full.")
    if any(item.get("command") for item in result["lessons"]) and (hint := hio.how_to_call()):
        lines.append(hint)
    return "\n".join(lines)


def _parser() -> argparse.ArgumentParser:
    p = hio.Parser(prog="archivist lessons", description="Print the rules that matter for one step, most serious first.")
    p.add_argument("--step", choices=STEPS, default="", help="The step you are about to take. Without it, all rules are listed.")
    p.add_argument("--limit", type=int, default=None, help=f"How many rules; 0 shows all. For one step the default is every critical rule, and at least {DEFAULT_LIMIT}.")
    p.add_argument("--full", action="store_true", help="Also print the reason and the guard of each rule.")
    p.add_argument("--json", action="store_true", help="Print JSON.")
    p.add_argument("--check", nargs="?", const=str(DEFAULT_LESSONS_PATH), metavar="FILE", help="Only validate a lessons file.")
    return p


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.check:
        print(f"{len(load_lessons(Path(args.check)))} rules, no problems.")
        return 0
    limit = max(0, args.limit) if args.limit is not None else None if args.step else 0
    result = for_step(args.step, limit=limit)
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else format_lessons(result, full=args.full))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
