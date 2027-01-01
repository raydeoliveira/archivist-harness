#!/usr/bin/env python3
"""Undo files for GEDCOM changes (.ged.patch.gz), and checks before a new version replaces the old one or goes public.

- audit-gedcom: links that point nowhere or only one way, loops, letters cut in two by a CONC line, a missing end; with
  --public-check also people who may be living and text that is not for the public. It is a help, not a release:
  `archivist before publish` checks more, and a person decides.
- stage-b-preflight: the same for a new version, plus what it loses and which new errors it brings against the old one.
- create-patch and verify-patch: an undo file that restores the old version byte for byte.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import difflib
import gzip
import json
from pathlib import Path
import re
import sys
from typing import Any, Iterable, Iterator
import zlib

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import public_text as pt  # noqa: E402
import tree_check as tc  # noqa: E402
import tree_rules as tr  # noqa: E402

# Bytes that are not valid UTF-8 survive a round trip with this.
_BYTES = {"encoding": "utf-8", "errors": "surrogateescape"}


def _records(lines: list[str]) -> list[tuple[int, int]]:
    """(first line, end) of every level-0 record."""
    starts = [number for number, line in enumerate(lines) if line.startswith("0 ")]
    if not starts or starts[0] > 0:
        starts.insert(0, 0)
    return list(zip(starts, [*starts[1:], len(lines)]))


def _compute_reverse_ops(before_text: str, after_text: str) -> list[list[Any]]:
    """Line edits that turn the new version back into the old one.

    Records are matched by their first line and compared one by one. Comparing two large trees line by line takes hours.
    """
    a, b = after_text.splitlines(keepends=True), before_text.splitlines(keepends=True)
    a_records, b_records = _records(a), _records(b)
    ops: list[list[Any]] = []

    def bounds(records: list[tuple[int, int]], first: int, last: int, end: int) -> tuple[int, int]:
        begin = records[first][0] if first < len(records) else end
        return begin, records[last - 1][1] if last > first else begin

    heads = difflib.SequenceMatcher(None, [a[i] for i, _ in a_records if a], [b[j] for j, _ in b_records if b], autojunk=False)
    for tag, i1, i2, j1, j2 in heads.get_opcodes():
        if tag != "equal":
            (a1, a2), (b1, b2) = bounds(a_records, i1, i2, len(a)), bounds(b_records, j1, j2, len(b))
            ops.append([tag, a1, a2, b[b1:b2]])
            continue
        for (a1, a2), (b1, b2) in zip(a_records[i1:i2], b_records[j1:j2]):
            if a[a1:a2] != b[b1:b2]:
                inner = difflib.SequenceMatcher(None, a[a1:a2], b[b1:b2], autojunk=False)
                ops += [[t, a1 + x1, a1 + x2, b[b1 + y1:b1 + y2]] for t, x1, x2, y1, y2 in inner.get_opcodes() if t != "equal"]
    return ops


def _apply_ops(after_bytes: bytes, ops: list[list[Any]]) -> bytes:
    a_lines = after_bytes.decode(**_BYTES).splitlines(keepends=True)
    out: list[str] = []
    pos = 0
    for tag, i1, i2, repl in ops:
        if i1 < pos:
            raise ValueError(f"Overlapping patch operation at line {i1}")
        out.extend(a_lines[pos:i1])
        if tag in {"replace", "insert"}:
            out.extend(repl)
        pos = i2
    out.extend(a_lines[pos:])
    return "".join(out).encode(**_BYTES)


def _read_patch(path: Path) -> dict[str, Any]:
    try:
        patch = json.loads(gzip.decompress(hio.read_verified(path)).decode(**_BYTES))
    except (gzip.BadGzipFile, EOFError, zlib.error, json.JSONDecodeError) as exc:
        raise ValueError(f"{path} is not an undo file, or it is damaged: {exc}") from exc
    if not (isinstance(patch, dict) and {"before_sha256", "after_sha256"} <= patch.keys() and isinstance(patch.get("ops"), list)):
        raise ValueError(f"{path} is not an undo file. Give the file that create-patch wrote.")
    return patch


def _refuse_other_patch(path: Path, before_sha: str, after_sha: str) -> None:
    """An undo file is the only way back. A new one never replaces the undo file of another change."""
    if path.exists():
        old = _read_patch(path)
        if (old.get("before_sha256"), old.get("after_sha256")) != (before_sha, after_sha):
            raise FileExistsError(f"{path} is the undo file of another change. Choose a new name, or that change cannot be undone any more.")


def create_patch(before_path: Path, after_path: Path, out_path: Path) -> dict[str, Any]:
    before_bytes, after_bytes = hio.read_verified(before_path), hio.read_verified(after_path)
    before_sha, after_sha = hio.sha256_bytes(before_bytes), hio.sha256_bytes(after_bytes)
    _refuse_other_patch(out_path, before_sha, after_sha)
    ops = _compute_reverse_ops(before_bytes.decode(**_BYTES), after_bytes.decode(**_BYTES))
    if hio.sha256_bytes(_apply_ops(after_bytes, ops)) != before_sha:
        raise RuntimeError("The undo file would not restore the old version. Nothing was written.")

    envelope = {
        "schema_version": 1,
        "format": "reverse_line_ops_v1",
        "before_sha256": before_sha,
        "after_sha256": after_sha,
        "before_bytes": len(before_bytes),
        "after_bytes": len(after_bytes),
        "ops": ops,
        "created_utc": hio.utc_stamp(),
    }
    raw_gz = gzip.compress(json.dumps(envelope, ensure_ascii=False).encode(**_BYTES), compresslevel=9)
    hio.write_bytes_atomic(out_path, raw_gz, allow_shrink=True)
    return {
        "patch_path": str(out_path),
        "before_bytes": len(before_bytes),
        "patch_bytes": len(raw_gz),
        "savings_pct": round(100.0 * (1.0 - len(raw_gz) / max(1, len(before_bytes))), 2),
        "before_sha256": before_sha,
        "after_sha256": after_sha,
    }


def reconstruct_before(after_path: Path, patch_path: Path) -> bytes:
    env = _read_patch(patch_path)
    after_bytes = hio.read_verified(after_path)
    if hio.sha256_bytes(after_bytes) != env["after_sha256"]:
        raise RuntimeError(f"{after_path} is not the version to which this undo file belongs. It was changed since.")
    restored = _apply_ops(after_bytes, env["ops"])
    if hio.sha256_bytes(restored) != env["before_sha256"]:
        raise RuntimeError("The restored version does not have the recorded hash. Do not use it.")
    return restored


def _cut_letters(raw: bytes) -> list[str]:
    """Records in which a CONC line starts or ends in the middle of a letter."""
    record, found = "", []
    if re.search(rb"[\r\n]1 CHAR (?!UTF|UNICODE)", raw) and any("Windows-1252" in note for note in gm.decode_gedcom(raw)[1]):
        return found  # the file says that it is no UTF-8, and in Windows-1252 each letter is one byte
    for line in raw.splitlines():
        if line.startswith(b"0 "):
            record = line.split(b" ")[1].decode("utf-8", "replace")
        if line.endswith(b"\xef\xbf\xbd") or re.match(rb"^\s*\d+\s+CONC\s", line) and not _is_utf8(line):
            found.append(record)
    return found


def _is_utf8(line: bytes) -> bool:
    try:
        line.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


_PRIVATE_MARKS = ("_PRIV", "_PRIVATE", "_CONFIDENTIAL")


def private_fields(records: Iterable[gm.Node]) -> dict[str, list[str]]:
    """Fields that are private whatever they hold: kind -> places. Their values are never repeated."""
    found: dict[str, list[str]] = defaultdict(list)
    for record in records:
        for node in record.lines():
            value = node.value.strip()
            if node.tag == "RESN" and re.search("confidential|privacy", value, re.IGNORECASE) or node.tag in _PRIVATE_MARKS and value.upper() not in ("N", "NO"):
                kind = "marked as private by its owner"
            elif node.tag in ("SSN", "IDNO") and value:
                kind = "identity number"
            elif record.tag == "SUBM" and node.tag in ("ADDR", "ADR1", "ADR2", "ADR3", "POST") and re.search(r"\d", value):
                kind = "postal address of the author"
            else:
                continue
            found[kind].append(f"{record.xref or record.tag} {node.tag}")
    return found


def _privacy_hits(raw: bytes, text: str, living_cutoff_year: int | None, patterns_path: Path | None) -> list[str]:
    """People who may be living, addresses, telephone numbers and the private patterns of the vault."""
    facts = _facts(raw)
    hits = []
    living = set(facts.living)
    if living_cutoff_year:
        first_day = gm.day_number(living_cutoff_year, 1, 1)
        living |= {
            pid for pid, latest in facts.births.latest.items()
            if first_day <= latest < gm.OPEN_HIGH and (pid in facts.births.deaths_not_believed or not tr.shown_dead(facts.tree.people[pid], facts.today))
        }
    if living:
        hits.append(f"{hio.count(len(living), 'person', 'people')} may be living: no death with a date, place or source, and born less than {tr.LIVING_YEARS} years ago or without any date ({', '.join(sorted(living)[:5])})")
    patterns = None
    if patterns_path is not None:
        if (patterns := pt.read_private_patterns(patterns_path)) is None:
            raise FileNotFoundError(f"{patterns_path} was not found, so nobody searched for the private names in it.")
    kinds: dict[str, int] = defaultdict(int, {kind: len(places) for kind, places in private_fields(gm.iter_records(text)).items()})
    for leak in pt.leaks(text, patterns=patterns):
        if leak.kind in ("e-mail address", "phone number", "local path", "DNA data"):
            kinds[leak.kind] += 1
        elif leak.kind == "private pattern":
            kinds[f"private pattern, {leak.found}"] += 1
    return hits + [f"{kind[0].upper()}{kind[1:]}: {hio.count(count, 'time')}" for kind, count in kinds.items()]


def audit_structure(raw_bytes: bytes) -> dict[str, Any]:
    """Faults of the file itself: cut off, cut letters, broken or one-sided links, loops, and faults in single lines."""
    cut_letters = _cut_letters(raw_bytes)
    text = raw_bytes.decode("utf-8", errors="replace") if raw_bytes[:2] not in (b"\xff\xfe", b"\xfe\xff") else gm.decode_gedcom(raw_bytes)[0]
    mark = text.find("\ufeff", 1)  # the first letter of a file may be one
    text, joined = text.replace("\ufeff", ""), text[:mark].count("\n") + 1 if mark > 0 else 0
    indis: dict[str, dict[str, Any]] = {}
    fams: dict[str, dict[str, Any]] = {}
    sours: set[str] = set()
    cur_type, cur_id = "", ""

    for line in text.splitlines():
        m0 = re.match(r"^0\s+(@[^@]+@)\s+(\S+)", line)
        if m0:
            cur_id, cur_type = m0.group(1), m0.group(2)
            if cur_type == "INDI":
                indis[cur_id] = {"famc": [], "fams": []}
            elif cur_type == "FAM":
                fams[cur_id] = {"husb": None, "wife": None, "chil": []}
            elif cur_type == "SOUR":
                sours.add(cur_id)
            continue

        if cur_type == "INDI" and cur_id in indis:
            mc = re.match(r"^1\s+FAMC\s+(@[^@]+@)", line)
            if mc:
                indis[cur_id]["famc"].append(mc.group(1))
            ms = re.match(r"^1\s+FAMS\s+(@[^@]+@)", line)
            if ms:
                indis[cur_id]["fams"].append(ms.group(1))
        elif cur_type == "FAM" and cur_id in fams:
            mh = re.match(r"^1\s+(HUSB|WIFE|CHIL)\s+(@[^@]+@)", line)
            if mh:
                role, ptr = mh.group(1), mh.group(2)
                if role == "CHIL":
                    fams[cur_id]["chil"].append(ptr)
                else:
                    fams[cur_id][role.lower()] = ptr

    broken_pointers: list[str] = []
    reciprocity_errors: list[str] = []
    parents_of: dict[str, list[str]] = defaultdict(list)

    for iid, idata in indis.items():
        for fptr in idata["famc"]:
            if fptr not in fams:
                broken_pointers.append(f"{iid} FAMC -> missing {fptr}")
            else:
                if iid not in fams[fptr]["chil"]:
                    reciprocity_errors.append(f"{iid} FAMC {fptr} missing CHIL back-pointer")
                for role in ("husb", "wife"):
                    if fams[fptr][role]:
                        parents_of[iid].append(fams[fptr][role])
        for fptr in idata["fams"]:
            if fptr not in fams:
                broken_pointers.append(f"{iid} FAMS -> missing {fptr}")
            elif iid not in (fams[fptr]["husb"], fams[fptr]["wife"]):
                reciprocity_errors.append(f"{iid} FAMS {fptr} missing HUSB/WIFE back-pointer")

    for fid, fdata in fams.items():
        for role in ("husb", "wife"):
            ptr = fdata[role]
            if ptr and ptr not in indis:
                broken_pointers.append(f"{fid} {role.upper()} -> missing {ptr}")
            elif ptr and fid not in indis[ptr]["fams"]:
                reciprocity_errors.append(f"{fid} {role.upper()} {ptr} missing FAMS back-pointer")
        for ptr in fdata["chil"]:
            if ptr not in indis:
                broken_pointers.append(f"{fid} CHIL -> missing {ptr}")
            elif fid not in indis[ptr]["famc"]:
                reciprocity_errors.append(f"{fid} CHIL {ptr} missing FAMC back-pointer")

    cycles = [
        f"These links make somebody their own ancestor: {', child of '.join((*loop, loop[0]))}. One of them is wrong."
        for loop in gm.circles({child: list(dict.fromkeys(parents)) for child, parents in parents_of.items()})
    ]
    faults = []
    if not indis:
        faults.append("There is no person in this file.")
    if not re.search(r"(?:^|\r)0 TRLR", text, re.MULTILINE):
        faults.append("The last line \"0 TRLR\" is missing. The file is cut off.")
    if joined:
        faults.append(f"A byte order mark, which belongs at the beginning of a file, stands in line {joined}. Somebody joined two files. Some programs lose the record behind it, so take it out.")
    if cut_letters:
        faults.append(f"A CONC line cuts a letter in two in {len(cut_letters)} places, for example in {', '.join(list(dict.fromkeys(cut_letters))[:5])}. Join the lines.")
    return {
        "indi": len(indis),
        "fam": len(fams),
        "sour": len(sours),
        "file_faults": faults,
        "broken_pointers": broken_pointers,
        "reciprocity_errors": reciprocity_errors,
        "cycles": cycles,
        "line_faults": _line_faults(text),
        "conc_utf8_warnings": len(cut_letters),
    }


def _line_faults(text: str) -> list[str]:
    faults = gm.LineFaults()
    for _ in gm.iter_records(text, faults):
        pass
    return faults.texts()


_BROKEN = ("file_faults", "broken_pointers", "reciprocity_errors", "cycles")


def faults_in(audit: dict[str, Any], kinds: Iterable[str] = (*_BROKEN, "line_faults")) -> list[str]:
    return [text for name in kinds for text in audit[name]]


def _facts(raw: bytes, before: tr.Facts | None = None) -> tr.Facts:
    """A wrong link or date in a new version can make a living person look dead. Only a death that the version `before` did not have takes the cover away."""
    facts = tr.Facts(gm.parse_tree(raw), gm.day_of(date.today()))
    if before:
        people = facts.tree.people
        facts.living |= {pid: why for pid, why in before.living.items() if pid in people and not tr.shown_dead(people[pid], facts.today)}
    return facts


def audit_gedcom_bytes(
    raw_bytes: bytes,
    *,
    public_check: bool = False,
    living_cutoff_year: int | None = None,
    extra_patterns_path: Path | None = None,
    label: str = "<inline>",
    before: bytes | None = None,
) -> dict[str, Any]:
    """`structure_ok`: people and families hang together, and nothing private was found. `clean`: also no fault in a single line and no probable error.

    `before`: the version that this one replaces. It may know better who is living.
    """
    audit = audit_structure(raw_bytes)
    text, _ = gm.decode_gedcom(raw_bytes)
    private = _privacy_hits(raw_bytes, text, living_cutoff_year, extra_patterns_path) if public_check else []
    errors = [f.message for f in _findings(_facts(raw_bytes, _facts(before) if before else None)) if f.level == "error"] if audit["indi"] else []
    structure_ok = not (faults_in(audit, _BROKEN) or private)
    return {
        "source": label, **audit, "privacy_hits": private, "probable_errors": errors,
        "structure_ok": structure_ok, "clean": structure_ok and not errors and not audit["line_faults"],
        "note": "Clean does not mean true. It means that no program found a fault. For the reasons and for doubtful cases: archivist tree-check FILE",
    }


def audit_exit_code(audit: dict[str, Any]) -> int:
    """0 no fault found, 1 the file can be read but has probable errors or faults in single lines, 2 do not use this file."""
    return 0 if audit["clean"] else 1 if audit["structure_ok"] else 2


def audit_gedcom(ged_path: Path, **options: Any) -> dict[str, Any]:
    return audit_gedcom_bytes(hio.read_verified(ged_path), label=str(ged_path), **options)


_KINDS = {
    "BIRT": "birth", "BAPM": "baptism", "CHR": "baptism", "DEAT": "death", "BURI": "burial", "CREM": "burial", "MARR": "wedding", "RESI": "residence", "OCCU": "occupation",
}
_WHOLE = ("person", "couple")
_Entries = dict[tuple, dict[str, tuple[list[str], str, bool]]]  # key -> number of the record -> (its people, date, names a source)


def _same_numbers(old: gm.Tree, new: gm.Tree) -> bool:
    """A public copy often has new record numbers. Then one number stands for two people with different first names."""
    shared = old.people.keys() & new.people.keys()
    others = sum(gm.same_first_name(old.people[i].key, new.people[i].key) is False for i in shared)
    return bool(shared) and others * 10 <= len(shared)


def _entries(tree: gm.Tree, by_number: bool) -> _Entries:
    """Every dated fact by its date and names, and every person and couple as a whole."""
    found: _Entries = defaultdict(dict)
    for record in (*tree.people.values(), *tree.families.values()):
        person = isinstance(record, gm.Person)
        ids = [record.id] if person else [i for i in record.spouses if i in tree.people]
        names = tuple(sorted(tree.people[i].key.full for i in ids))
        if not any(names):
            continue
        days = set()
        for event in record.events:
            if event.date and event.date.known:
                days.add(day := (_KINDS.get(event.tag, "fact"), event.date.low, event.date.high))
                twin = found[(*day, names)].get(record.id)  # a baptism may stand there as BAPM and as CHR
                found[(*day, names)][record.id] = (ids, event.date.raw, tree.names_a_source(event) or bool(twin and twin[2]))
        homes = [tree.families[link.family] for link in record.famc if link.family in tree.families] if person else []
        parents = frozenset(tree.people[p].key.full for home in homes for p in home.spouses if p in tree.people)
        whole = (record.id,) if by_number else (names, frozenset(days), parents)
        found[(_WHOLE[not person], *whole)][record.id] = (ids, "", tree.names_a_source(record))
    return found


def _lost(before: _Entries, after: _Entries, still_there: set[str]) -> Iterator[tuple[tuple, str]]:
    """(key, number of the record) for the entries that named a source and now name none."""
    for key, was in before.items():
        had = {xref for xref, (_, _, sourced) in was.items() if sourced}
        now = after.get(key, {})
        bare = [xref for xref, (_, _, sourced) in now.items() if not sourced]
        lost = [xref for xref in bare if xref in had]
        if had and bare and not lost and len(bare) == len(now) and had.isdisjoint(still_there):  # two cards were joined, or the copy has new record numbers
            lost = bare[:1]
        for xref in lost:
            yield key, xref


def facts_without_their_source(old: gm.Tree, new: gm.Tree) -> list[str]:
    """Dated facts that named a source in the old tree and stand in the new one, with the same names and date, without any.
    Then people and couples that had a source and now have none at all.

    Nobody notices when a program that cleans titles for the public throws the whole source away, or when two cards are joined and the one with the source goes.
    """
    by_number = _same_numbers(old, new)
    before, after = _entries(old, by_number), _entries(new, by_number)
    lost = list(_lost(before, after, {*new.people, *new.families} if by_number else set()))
    if not lost:
        return []
    today = gm.day_of(date.today())
    facts, private = tr.Facts(new, today), tr.Facts(old, today).living
    told, out = {xref for key, xref in lost if key[0] not in _WHOLE}, []
    for key, xref in lost:
        ids, day, _ = after[key][xref]
        hidden = any(pid in facts.living for pid in ids) or any(pid in private for group, _, _ in before[key].values() for pid in group)
        who = f"{' and '.join(ids)} (possibly living)" if hidden else facts.show(*ids)
        if day:
            out.append(f"{key[0]} {'(date hidden)' if hidden else day} of {who}")
        elif xref not in told:
            out.append(f"{key[0]} {who}")
    return out


def by_kind(facts: Iterable[str]) -> str:
    """'406 deaths, 349 births, 2 people' for a list of facts."""
    counts = Counter(fact.split(" ", 1)[0] for fact in facts)
    return ", ".join(hio.count(number, kind, "people" if kind == "person" else "") for kind, number in counts.most_common())


def _findings(facts: tr.Facts) -> list[tr.Finding]:
    return sorted(tc.run_tests(facts, tr.TESTS), key=lambda f: (tr.LEVELS.index(f.level), -f.score, f.test, f.records))


def _new_warnings(before: list[tr.Finding], after: list[tr.Finding], told: list[tr.Finding]) -> list[str]:
    """Findings of the level review about people of whom the same test said nothing before.

    A warning that only got another date is not new, but a group that has grown is. `told` holds what another check says already.
    """
    def about(finding: tr.Finding) -> set[str]:
        return {*(finding.people or finding.families), *finding.others}

    same = {tc.finding_key(finding) for finding in before}  # nothing about these people has changed, even if the whole file now makes it more serious
    known: dict[str, list[tuple[set[str], int]]] = defaultdict(list)
    for finding in before:
        if finding.level != "advice":
            known[finding.test].append(({*finding.records, *finding.others}, len(finding.families)))

    def is_new(finding: tr.Finding) -> bool:
        who, families = about(finding), len(finding.families)
        return not any(who <= records and families <= count for records, count in known[finding.test]) and not any(who <= set(t.records) for t in told)

    new = [f for f in after if f.level == "review" and tc.finding_key(f) not in same and is_new(f)]
    pairs = sum(f.test == tr.COMPARE for f in new)
    return [f"{f.test}: {f.message}" for f in new if f.test != tr.COMPARE] + [f"{tr.COMPARE}: {tc.pairs_to_compare(pairs)}"] * bool(pairs)


def _dated_people(finding: tr.Finding) -> set[str]:
    """Who stands in a contradiction of `undated-between`, with the dates. When one of them leaves the tree, the rest is no new mistake."""
    if finding.test != "undated-between" or not finding.basis:
        return {finding.test, tc.finding_key(finding)}
    first, last, *more = finding.basis
    return {f"{finding.people[0]} {first}", f"{finding.people[-1]} {last}", *more}


def compare_trees(before: bytes, after: bytes) -> dict[str, Any]:
    """What a new version loses against the old one, and which faults and warnings are new. Old ones are not repeated."""
    facts_after = _facts(after, facts_before := _facts(before))
    old, new = facts_before.tree, facts_after.tree
    found_before, found_after = _findings(facts_before), _findings(facts_after)
    known = {tc.finding_key(f) for f in found_before if f.level == "error"}
    groups = [_dated_people(f) for f in found_before if f.test == "undated-between"]
    left_behind = list(tr.old_date_on_a_namesake(facts_before, facts_after))
    return {
        "people": [len(old.people), len(new.people)],
        "families": [len(old.families), len(new.families)],
        "sources": [len(old.titles), len(new.titles)],
        "people_lost": sorted(set(old.people) - set(new.people)),
        "families_lost": sorted(set(old.families) - set(new.families)),
        "sources_lost": sorted(set(old.titles) - set(new.titles)),
        "facts_without_their_source": facts_without_their_source(old, new),
        "old_dates_on_namesakes": [f.message for f in left_behind],
        "new_faults": sorted(set(faults_in(audit_structure(after))) - set(faults_in(audit_structure(before)))),
        "new_probable_errors": [f.message for f in found_after if f.level == "error" and tc.finding_key(f) not in known and not any(_dated_people(f) <= group for group in groups)],
        "new_warnings": _new_warnings(found_before, found_after, left_behind),
    }


def stage_b_preflight(
    *,
    before_path: Path,
    after_path: Path,
    patch_out: Path | None = None,
    public_ged: Path | None = None,
    public_check: bool = False,
    allow_removed: int = 0,
    extra_patterns_path: Path | None = None,
) -> dict[str, Any]:
    """Refuse a new version that is damaged, loses people or families, or brings new probable errors."""
    before, after = hio.read_verified(before_path), hio.read_verified(after_path)
    rep = audit_gedcom_bytes(after, public_check=public_check, extra_patterns_path=extra_patterns_path if public_check else None, label=str(after_path), before=before)
    result: dict[str, Any] = {"pass": False, "audit": rep}
    if not rep["structure_ok"]:
        why = "privacy check" if rep["privacy_hits"] else "structural audit"
        return result | {"reason": f"The new version failed the {why}."}
    result["changes"] = changes = compare_trees(before, after)
    removed = len(changes["people_lost"]) + len(changes["families_lost"])
    if removed > allow_removed:
        return result | {"reason": (
            f"{hio.count(len(changes['people_lost']), 'person', 'people')} and {hio.count(len(changes['families_lost']), 'family', 'families')} of the old version are missing in the new one. "
            f"That usually comes from a failed read. If you removed them on purpose, add --allow-removed {removed}."
        )}
    for name, what in (("new_faults", "new fault"), ("new_probable_errors", "new probable error")):
        if changes[name]:
            return result | {"reason": f"The new version brings {hio.count(len(changes[name]), what)}. First: {changes[name][0]}"}
    if public_ged:
        result["public_audit"] = audit_gedcom(public_ged, public_check=True, extra_patterns_path=extra_patterns_path)
        if not result["public_audit"]["structure_ok"]:
            return result | {"reason": "The public GEDCOM failed the privacy or structural check."}
    return result | {"pass": True, "patch": create_patch(before_path, after_path, patch_out) if patch_out else None}


def _build_parser() -> argparse.ArgumentParser:
    p = hio.Parser(prog="archivist gedcom", description="GEDCOM undo files, and checks before a version replaces another or goes public. Exit 0 = in order, 1 = the file can be read but has probable errors or faults in single lines, 2 = refused.")
    sub = p.add_subparsers(dest="cmd", required=True)

    cp = sub.add_parser("create-patch")
    cp.add_argument("--before", required=True)
    cp.add_argument("--after", required=True)
    cp.add_argument("--out", required=True)

    vp = sub.add_parser("verify-patch")
    vp.add_argument("--after", required=True)
    vp.add_argument("--patch", required=True)

    au = sub.add_parser("audit-gedcom")
    au.add_argument("gedcom")
    au.add_argument("--public-check", action="store_true", help="Also look for people who may be living and for private text.")
    au.add_argument("--living-cutoff", type=int, metavar="YEAR", help="Also report everybody born in or after YEAR whose death is not shown.")
    au.add_argument("--shield-config", default="", metavar="FILE", help="Private list of names, usually living_shield_patterns.json of the vault.")

    sb = sub.add_parser("stage-b-preflight")
    sb.add_argument("--before", required=True)
    sb.add_argument("--after", required=True)
    sb.add_argument("--patch-out", default="")
    sb.add_argument("--public", default="", metavar="FILE", help="Also check this public version for living people and private text.")
    sb.add_argument("--public-check", action="store_true", help="Check the new version itself for living people and private text.")
    sb.add_argument("--allow-removed", type=int, default=0, metavar="N", help="People and families that you removed on purpose.")
    sb.add_argument("--shield-config", default="", metavar="FILE")
    return p


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    code = 0
    if args.cmd == "create-patch":
        result = create_patch(Path(args.before), Path(args.after), Path(args.out))
    elif args.cmd == "verify-patch":
        restored = reconstruct_before(Path(args.after), Path(args.patch))
        result = {"verified": True, "before_bytes": len(restored), "before_sha256": hio.sha256_bytes(restored)}
    elif args.cmd == "audit-gedcom":
        shield = Path(args.shield_config) if args.shield_config else None
        result = audit_gedcom(Path(args.gedcom), public_check=args.public_check, living_cutoff_year=args.living_cutoff, extra_patterns_path=shield)
        code = audit_exit_code(result)
    else:
        result = stage_b_preflight(
            before_path=Path(args.before),
            after_path=Path(args.after),
            patch_out=Path(args.patch_out) if args.patch_out else None,
            public_ged=Path(args.public) if args.public else None,
            public_check=args.public_check,
            allow_removed=args.allow_removed,
            extra_patterns_path=Path(args.shield_config) if args.shield_config else None,
        )
        code = 0 if result["pass"] else 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
