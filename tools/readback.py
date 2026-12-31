#!/usr/bin/env python3
"""Does the website show what you uploaded? `archivist readback FILE.ged [EXPORT.ged]`

With one file: the numbers that the website must show, and the people whom it may hide as living although they died long ago.
With two files: compares the file that you uploaded with the tree that you exported from the website. It finds people, dates,
places, parents, partners, sources and notes that were lost or changed. It also shows what changed between two editions of
your own tree: give the old one first. Record numbers differ from site to site and from edition to edition, so people are
matched by name, dates, places and relatives, never by their number alone.
Exit code 0: nothing differs. 1: something differs. 2: nothing could be compared.
An export does not say who appears as living. Look at those people on the website itself.
Pure Python 3 standard library only. Zero network calls. Changes nothing.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
import datetime as dt
from functools import cached_property
import json
from pathlib import Path
import re
import sys
from typing import Any
import unicodedata

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import tree_rules as tr  # noqa: E402

NOTHING = "Nothing was compared."
SHOWN = 10  # examples of one kind that are printed; --json lists them all
EVENTS = {"birth": ("BIRT",), "baptism": ("BAPM", "CHR"), "death": ("DEAT",), "burial": ("BURI", "CREM")}
WEDDING = ("MARR",)
KINDS = {
    "name": "Names", "birth": "Births", "baptism": "Baptisms", "death": "Deaths", "burial": "Burials", "wedding": "Weddings", "mark": "Marks of death", "place": "Places",
    "parents": "Parents", "partners": "Husbands and wives", "sources": "Sources", "notes": "Notes and details of sources",
}
_KIND_OF = {tag: kind for kind, tags in EVENTS.items() for tag in tags}
_HIDDEN = re.compile(r"\b(?:living|private|hidden|confidential|viv[oa]|viviente|vivante?|privad[oa]|privée?|privat|lebend)\b", re.IGNORECASE)


# --------------------------------------------------------------------------------------
# One tree
# --------------------------------------------------------------------------------------

class Side:
    """One of the two trees, with the relatives of each person."""

    def __init__(self, facts: tr.Facts) -> None:
        self.facts, self.tree, self.people = facts, facts.tree, facts.tree.people

    @cached_property
    def kin(self) -> dict[str, dict[str, list[str]]]:
        """ID -> parents, partners and children."""
        out: dict[str, dict[str, list[str]]] = {pid: {"parents": [], "partners": [], "children": []} for pid in self.people}
        for family in self.tree.families.values():
            couple, children = self.known(family.spouses), self.known(family.children)
            for pid in couple:
                out[pid]["partners"] += [p for p in couple if p != pid]
                out[pid]["children"] += children
            for pid in children:
                out[pid]["parents"] += couple
        return out

    @cached_property
    def couples(self) -> dict[frozenset[str], list[gm.Family]]:
        """A couple -> its family records. Some couples have two."""
        out: dict[frozenset[str], list[gm.Family]] = defaultdict(list)
        for family in self.tree.families.values():
            if couple := self.known(family.spouses):
                out[frozenset(couple)].append(family)
        return out

    def known(self, ids: Iterable[str]) -> list[str]:
        return [pid for pid in dict.fromkeys(ids) if pid in self.people]

    def name(self, pid: str) -> str:
        return "(may be living)" if pid in self.facts.living else self.people[pid].name or "(no name)"

    def born_recently(self, pid: str) -> bool:
        return pid in self.facts.living and bool(self.people[pid].date("BIRT", "BAPM", "CHR"))

    def without_dates(self) -> list[str]:
        """People who died long ago, but without a date of birth or death. Some websites take them for living and hide them."""
        return [pid for pid, person in self.people.items() if pid not in self.facts.living and not person.date("BIRT", "DEAT")]

    def counts(self) -> dict[str, int]:
        """What can be counted on a website as well."""
        out = {"people": len(self.people)}
        out |= {f"{kind}s with a date": sum(1 for person in self.people.values() if person.date(*tags)) for kind, tags in EVENTS.items()}
        return out | {
            "weddings with a date": sum(1 for family in self.tree.families.values() if family.date(*WEDDING)),
            "couples": sum(1 for couple in self.couples if len(couple) > 1),
            "people with parents": sum(1 for kin in self.kin.values() if kin["parents"]),
            "sources": len(self.tree.sources),
        }

    def card(self, person: gm.Person) -> tuple[Any, ...]:
        """All that makes two cards equal: name, dates, places, and the names of the relatives."""
        kin = self.kin[person.id].values()
        return (person.key.full, frozenset(_dated(person)), tuple(sorted(map(_plain, _places(person)))), *(tuple(sorted(self.people[p].key.full for p in ids)) for ids in kin))


def _day(value: gm.DateValue) -> tuple[Any, ...]:
    """Two spellings of one date are equal: "4 MAY 1722" and "4 May 1722", "ABT 1700" and "Abt. 1700"."""
    return (value.low, value.high, value.approx) if value.known else (" ".join(value.raw.upper().split()),)


def _dated(person: gm.Person) -> set[tuple[Any, ...]]:
    return {(person.key.full, _KIND_OF.get(event.tag, event.tag), *_day(event.date)) for event in person.events if event.date}


def _places(item: gm.Person | gm.Family) -> list[str]:
    return [value for tag, value in item.fields if tag == "PLAC"]


def _plain(text: str) -> str:
    return re.sub(r"[\s,;.]+", " ", unicodedata.normalize("NFC", text)).strip().casefold()


# --------------------------------------------------------------------------------------
# Who is who
# --------------------------------------------------------------------------------------

def match(file: Side, export: Side) -> dict[str, str]:
    """ID in the file -> ID in the export. The surest signs come first: equal cards, then the most dates in common, then a relative who is matched already.
    A record number counts only where nearly all numbers were kept, and even then a date in common comes first: numbers can move between two namesakes."""
    same = [pid for pid, person in file.people.items() if pid in export.people and person.key.full == export.people[pid].key.full]
    kept = same if len(same) >= 0.9 * min(len(file.people), len(export.people)) else []
    pairs = {pid: pid for pid in kept if _dated(file.people[pid]) & _dated(export.people[pid])}

    def by_number(_file: Side, _export: Side, pairs: dict[str, str]) -> dict[str, str]:
        taken = set(pairs.values())
        return {pid: pid for pid in kept if pid not in pairs and pid not in taken}

    while found := next(filter(None, (step(file, export, pairs) for step in (_equal_cards, _by_dates, _by_relatives, by_number, _by_name))), None):
        pairs |= found
    return pairs


def _open(side: Side, taken: Iterable[str]) -> list[gm.Person]:
    taken = set(taken)
    return [person for pid, person in side.people.items() if pid not in taken]


def _equal_cards(file: Side, export: Side, pairs: dict[str, str]) -> dict[str, str]:
    """Two people with equal cards on both sides are matched in their order. It makes no difference which is which."""
    waiting: dict[tuple[Any, ...], list[str]] = defaultdict(list)
    for person in reversed(_open(export, pairs.values())):
        waiting[export.card(person)].append(person.id)
    return {person.id: waiting[card].pop() for person in _open(file, pairs) if person.key.full.strip() and waiting.get(card := file.card(person))}


def _by_dates(file: Side, export: Side, pairs: dict[str, str]) -> dict[str, str]:
    there: dict[tuple[Any, ...], list[str]] = defaultdict(list)
    for person in _open(export, pairs.values()):
        for fact in _dated(person):
            there[fact].append(person.id)
    return _one_to_one({person.id: Counter(other for fact in _dated(person) for other in there.get(fact, ())) for person in _open(file, pairs)})


def _by_relatives(file: Side, export: Side, pairs: dict[str, str]) -> dict[str, str]:
    """One name in the same place beside the same relative. A name that the website replaced, as in "Living Papoila", counts when nobody else stands there."""
    taken = set(pairs.values())
    named: dict[str, Counter[str]] = defaultdict(Counter)
    renamed: dict[str, Counter[str]] = defaultdict(Counter)
    for pid, other in pairs.items():
        for role, ids in file.kin[pid].items():
            here, there = [p for p in ids if p not in pairs], [p for p in export.kin[other][role] if p not in taken]
            for p in here:
                same = [q for q in there if export.people[q].key.full == file.people[p].key.full]
                named[p].update(same)
                if not same and len(here) == len(there) == 1:
                    renamed[p].update(there)
    return _one_to_one(named) or _one_to_one(renamed)


def _by_name(file: Side, export: Side, pairs: dict[str, str]) -> dict[str, str]:
    """All dates and relatives differ, but nobody else on either side is left with that name."""
    here, there = ({name: ids for name, ids in _names(people).items() if len(ids) == 1} for people in (_open(file, pairs), _open(export, pairs.values())))
    return {ids[0]: there[name][0] for name, ids in here.items() if name in there}


def _names(people: list[gm.Person]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for person in people:
        if person.key.full.strip():
            out[person.key.full].append(person.id)
    return out


def _one_to_one(candidates: dict[str, Counter[str]]) -> dict[str, str]:
    """Pairs in which each side is the only best answer for the other."""
    back: dict[str, Counter[str]] = defaultdict(Counter)
    for pid, others in candidates.items():
        for other, points in others.items():
            back[other][pid] = points
    best = {pid: _best(others) for pid, others in candidates.items() if others}
    return {pid: others[0] for pid, others in best.items() if len(others) == 1 and _best(back[others[0]]) == [pid]}


def _best(points: Counter[str]) -> list[str]:
    return [name for name, number in points.items() if number == max(points.values())]


# --------------------------------------------------------------------------------------
# What differs
# --------------------------------------------------------------------------------------

def differences(file: Side, export: Side, pairs: dict[str, str]) -> Iterator[tuple[str, str, str, str]]:
    """(kind, ID in the file, what the file says, what the export says) for everybody who stands on both sides."""
    back = {other: pid for pid, other in pairs.items()}

    def there(other: str) -> str:
        """The website may show somebody as living whom the file knows to be dead for 300 years."""
        return export.name(other) if other not in back or back[other] in file.facts.living or export.born_recently(other) else export.people[other].name or "(no name)"

    for pid, other in pairs.items():
        a, b = file.people[pid], export.people[other]
        if _plain(a.name) != _plain(b.name):
            yield "name", pid, a.name, b.name or "nothing"
        for kind, tags in EVENTS.items():
            if values := _dates_differ(a.events, b.events, tags):
                yield kind, pid, *values
        if a.has("DEAT", "BURI", "CREM") and not b.has("DEAT", "BURI", "CREM"):
            yield "mark", pid, "dead", "nothing"
        if values := _places_differ(_places(a), _places(b)):
            yield "place", pid, *values
        for role in ("parents", "partners"):
            old, new = file.kin[pid][role], export.kin[other][role]
            if {pairs.get(p, "") for p in old} != set(new):
                yield role, pid, " and ".join(map(file.name, old)) or "nobody", " and ".join(map(there, new)) or "nobody"
        if len(b.cited) < len(a.cited):
            yield "sources", pid, hio.count(len(a.cited), "source line"), hio.count(len(b.cited), "source line")
        old_length, new_length = (sum(len(_plain(text)) for text in person.texts) for person in (a, b))
        if new_length < 0.9 * old_length:
            yield "notes", pid, f"{old_length:,} letters", f"{new_length:,} letters"
    for couple, families in file.couples.items():
        others = export.couples.get(frozenset(pairs.get(pid, "") for pid in couple))
        if not others:
            continue  # the lost partner is on the list already
        pid = file.known(families[0].spouses)[0]
        if values := _dates_differ((e for f in families for e in f.events), (e for f in others for e in f.events), WEDDING):
            yield "wedding", pid, *values
        if values := _places_differ([place for f in families for place in _places(f)], [place for f in others for place in _places(f)]):
            yield "place", pid, f"wedding: {values[0]}", values[1]
        cited = [sum(len(f.cited) for f in side) for side in (families, others)]
        if cited[1] < cited[0]:
            yield "sources", pid, f"wedding: {hio.count(cited[0], 'source line')}", hio.count(cited[1], "source line")


def _dates_differ(here: Iterable[gm.Event], there: Iterable[gm.Event], tags: tuple[str, ...]) -> tuple[str, str] | None:
    old, new = ({_day(event.date): event.date.raw for event in events if event.tag in tags and event.date and event.date.raw.strip()} for events in (here, there))
    return (" and ".join(old.values()) or "nothing", " and ".join(new.values()) or "nothing") if old.keys() != new.keys() else None


def _places_differ(here: list[str], there: list[str]) -> tuple[str, str] | None:
    """Only a place that the file has and the export has not. What a website adds is not a loss."""
    left = Counter(map(_plain, there))
    lost = []
    for place in here:
        if left[_plain(place)] > 0:
            left[_plain(place)] -= 1
        else:
            lost.append(place)
    return ("; ".join(lost), "; ".join(place for place in there if left[_plain(place)] > 0) or "nothing") if lost else None


def compare(file: Side, export: Side) -> dict[str, Any]:
    pairs = match(file, export)
    found: dict[str, list[dict[str, str]]] = {kind: [] for kind in KINDS}
    for kind, pid, old, new in differences(file, export, pairs):
        hidden = pid in file.facts.living or export.born_recently(pairs[pid])  # names and dates of people who may be living stay out of every report
        found[kind].append({"id": pid, "id_in_the_export": pairs[pid], "name": "(may be living)" if hidden else file.name(pid), "file": "hidden" if hidden else old, "export": "hidden" if hidden else new})
    matched = set(pairs.values())
    return {
        "file": file.counts(), "export": export.counts(), "matched": len(pairs),
        "only_in_the_file": [pid for pid in file.people if pid not in pairs], "only_in_the_export": [pid for pid in export.people if pid not in matched],
        "hidden_in_the_export": [pid for pid, other in pairs.items() if _HIDDEN.search(export.people[other].name) and not _HIDDEN.search(file.people[pid].name)],
        "differences": {kind: rows for kind, rows in found.items() if rows},
        "look_at_on_the_website": file.without_dates(),
    }


# --------------------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------------------

def _some(side: Side, ids: list[str]) -> str:
    return ", ".join(f"{pid} {side.name(pid)}" for pid in ids[:SHOWN]) + (f" and {len(ids) - SHOWN:,} more" if len(ids) > SHOWN else "")


def _living_lines(file: Side) -> Iterator[str]:
    if ids := file.without_dates():
        yield f"{hio.count(len(ids), 'person has', 'people have')} no date of birth or death. A website can take them for living and hide them, so look at each one there: {_some(file, ids)}."
    if number := len(file.facts.living):
        yield f"{hio.count(number, 'person', 'people')} in this file may really be living. They do not belong in a public file. Check it: archivist before publish --file FILE --to SITE"


def format_plan(path: Path, file: Side) -> str:
    return "\n".join([
        f"What a website must show after the upload of {path}:", *(f"- {name}: {number:,}" for name, number in file.counts().items()), *_living_lines(file),
        "Next: export the tree from the website, then run: archivist readback FILE EXPORT",
        "No export? Compare the website's own lists, for example all births or all weddings on one page. Write down the site, what you compared, and the number.",
    ])


def format_result(report: dict[str, Any], paths: tuple[Path, Path], file: Side, export: Side) -> str:
    width = max(map(len, report["file"]))
    lines = [f"{paths[0]} was compared with {paths[1]}.", f"{'':{width}}  {'file':>9}  {'export':>9}"]
    lines += [f"{name:{width}}  {number:>9,}  {report['export'][name]:>9,}{'' if number == report['export'][name] else '  <-'}" for name, number in report["file"].items()]
    for key, side, words in (("only_in_the_file", file, "only in the file"), ("only_in_the_export", export, "only in the export"), ("hidden_in_the_export", file, "hidden in the export as living or private")):
        if ids := report[key]:
            lines.append(f"- {hio.count(len(ids), 'person', 'people')} {words}: {_some(side, ids)}")
    for kind, rows in report["differences"].items():
        lines.append(f"- {KINDS[kind]}: {len(rows):,} {'differs' if len(rows) == 1 else 'differ'}")
        lines += [f"    {row['id']} {row['name']}: {hio.clean_excerpt(row['file'], 90, '')} in the file, {hio.clean_excerpt(row['export'], 90, '')} in the export" for row in rows[:SHOWN]]
        if len(rows) > SHOWN:
            lines.append(f"    and {len(rows) - SHOWN:,} more. The same command with --json lists them all.")
    if differs(report):
        lines.append("Correct the file or the website, or write down why the difference is right. Then compare again.")
    else:
        lines.append(f"Nothing differs. All {report['matched']:,} people were found on both sides.")
    lines += _living_lines(file)
    lines.append("An export does not say who appears as living, or which pictures and links are missing. The result holds for this website only.")
    return "\n".join(lines)


def differs(report: dict[str, Any]) -> bool:
    return any(report[key] for key in ("differences", "only_in_the_file", "only_in_the_export", "hidden_in_the_export"))


def _load(path: Path, today: int) -> Side:
    if path.is_dir():
        raise ValueError(f"{NOTHING} {path} is a folder. Give a GEDCOM file.")
    try:
        tree = gm.load_tree(path)
    except OSError as exc:
        raise ValueError(f"{NOTHING} {hio.reason_of(exc)}") from exc
    if not tree.people:
        raise ValueError(f"{NOTHING} {path} holds no people. Is it a GEDCOM file? If the website gave you a ZIP file, unpack it first.")
    return Side(tr.Facts(tree, today))


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    p = hio.Parser(prog="archivist readback", description="After an upload: what the website must show, and what differs in the tree that you exported from it.")
    p.add_argument("file", type=Path, metavar="FILE", help="The GEDCOM file that you uploaded, or the old edition.")
    p.add_argument("export", type=Path, nargs="?", metavar="EXPORT", help="The tree that you exported from the website after the upload, or the new edition.")
    p.add_argument("--json", action="store_true", help="Print JSON, with every difference.")
    args = p.parse_args(argv)
    today = gm.day_of(dt.date.today())
    file = _load(args.file, today)
    if args.export is None:
        plan = {"must_show": file.counts(), "look_at_on_the_website": file.without_dates(), "may_be_living": sorted(file.facts.living)}
        print(json.dumps(plan, indent=2, ensure_ascii=False) if args.json else format_plan(args.file, file))
        return 0
    export = _load(args.export, today)
    report = compare(file, export)
    if not report["matched"]:
        raise ValueError(f"{NOTHING} Nobody in {args.export} has the name and dates of anybody in {args.file}. Are these two copies of one tree?")
    print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else format_result(report, (args.file, args.export), file, export))
    return 1 if differs(report) else 0


if __name__ == "__main__":
    raise SystemExit(main())
