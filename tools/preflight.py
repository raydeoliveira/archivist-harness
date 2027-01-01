#!/usr/bin/env python3
"""A gate before a risky step: `archivist before search|read|link|write|publish`. It answers with one word:

    GO    exit 0   nothing speaks against the step
    STOP  exit 2   do not take it; the answer gives the reason and the next command
    ASK   exit 3   a person must decide

A missing fact is never guessed: the answer is STOP with the name of the option. `before publish` never answers
GO, because a person must approve whatever becomes public. The gate changes nothing.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from itertools import combinations
import json
import os
from pathlib import Path
import re
import sys
from typing import Any, Callable, Iterable
import unicodedata

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import book_hints as bh  # noqa: E402
import book_parts as bp  # noqa: E402
import book_years as by  # noqa: E402
import doubts  # noqa: E402
import empty_searches as es  # noqa: E402
import gedcom_history as gh  # noqa: E402
import gedcom_model as gm  # noqa: E402
import given_up as gu  # noqa: E402
import harness_io as hio  # noqa: E402
import lessons as ls  # noqa: E402
import not_entered as ne  # noqa: E402
import paleographic_freeze as pf  # noqa: E402
import parent_acts as pa  # noqa: E402
import public_copy as pc  # noqa: E402
import public_text as pt  # noqa: E402
import readback as rb  # noqa: E402
import research_tasks as rt  # noqa: E402
import same_facts as sf  # noqa: E402
import sample_text as sx  # noqa: E402
import tree_check as tc  # noqa: E402
import tree_rules as tr  # noqa: E402
import vault_lookup as vl  # noqa: E402

GO, ASK, STOP = "GO", "ASK", "STOP"
EXIT_CODES = {GO: 0, STOP: 2, ASK: 3}
SHORTEST_REASON = 12
SHOWN_AT_MOST = 6
NEW_WARNINGS_SHOWN = 10
LOST_SOURCES_LISTED = 100
SMALL_PICTURE = 1000  # pixels on the longer side; below this a page cannot be searched
EMPTY_SHA256 = hio.sha256_bytes(b"")
SAME_PICTURE = "the same picture"
RELATIONS = {"child-of": "a child of", "spouse-of": "the husband or wife of", "same-as": "the same person as"}


@dataclass(frozen=True)
class Fact:
    """One option of the command line and one field of the MCP tool."""

    help: str
    steps: tuple[str, ...]
    needed: tuple[str, ...] = ()
    example: str = "TEXT"
    many: bool = False
    flag: bool = False


FACTS: dict[str, Fact] = {
    "register": Fact("Code or name of the register.", ("search", "read"), ("search",), "CODE"),
    "years": Fact("First and last year you will search, for example 1700-1710. For read: the year of the act that you look for.", ("search", "read"), ("search",), "FIRST-LAST"),
    "pages": Fact("The pictures or leaves you will search, if you know them: m0010-m0040 or f. 12v-15r. Only they are reserved, and others can read the rest of the book.",
                  ("search",), example="FIRST-LAST"),
    "person": Fact("Somebody you look for (search), or one of the two people to link. Give it once for each person.", ("search", "link"), ("search", "link"), "NAME", many=True),
    "again": Fact("What is different this time. Needed when the register was searched before.", ("search",)),
    "image": Fact("The picture file that you will read.", ("read",), example="FILE"),
    "sha256": Fact("Hash of the picture, when the file itself is not here.", ("read",), example="HASH"),
    "page": Fact("Name of the page or picture: m0012, f. 24r, p. 387.", ("read",), ("read",), "PAGE-OR-PICTURE"),
    "model": Fact("The AI model that will read. Needed when a passage on this page is in dispute.", ("read",), example="MODEL"),
    "other_than": Fact("A passage on this page that you will not read. Give it once for each.", ("read",), example="PASSAGE", many=True),
    "relation": Fact(f"The first person is ... the second: {', '.join(RELATIONS)}.", ("link",), ("link",), "RELATION"),
    "evidence": Fact("KIND=CITATION, once for each fact that agrees. act: the act that states the relation. Then what ties it to these two people: "
                     "parents, spouse, grandparents, siblings, hamlet, by-name, age, trade, signature. Hints only: godparents, index, tree, dna, name, date, place.",
                     ("link",), ("link",), "act=CITATION", many=True),
    "namesakes": Fact("Who else has these names, and why they are not meant.", ("link",), ("link",)),
    "against": Fact("What does not fit.", ("link",)),
    "gedcom": Fact("Tree file. With record IDs as --person, link checks dates, present links and namesakes, and search names other acts that may name the parents.", ("search", "link"), example="FILE"),
    "file": Fact("The file that you will write or publish.", ("write", "publish"), ("write", "publish"), "FILE"),
    "expected_sha256": Fact("Hash of the version that you read.", ("write",), example="HASH"),
    "new": Fact("The file does not exist yet.", ("write",), flag=True),
    "task": Fact("ID of your lease on the file.", ("write",), ("write",), "TASK"),
    "owner": Fact("The name under which you hold the lease.", ("search", "write"), example="NAME"),
    "token": Fact("Token of the lease, instead of --owner.", ("write",), example="TOKEN"),
    "candidate": Fact("The new version, saved beside the old one. It is compared before you replace the file. Needed for a tree.", ("write",), example="FILE"),
    "to": Fact("Where the file will be published.", ("publish",), ("publish",), "SITE"),
    "made_from": Fact("The private tree from which this public copy was made, to see what the copy lost.", ("publish",), example="FILE"),
    "ignore": Fact("JSON file with findings of tree-check that a person has checked and accepted. Each needs a reason.", ("publish",), example="FILE"),
    "titles_out": Fact("Write the source titles to this new file, for the person who approves.", ("publish",), example="FILE"),
}
_EXAMPLES = {
    ("link", "person"): ["A", "B"], ("link", "evidence"): ["act=CITATION", "hamlet=CITATION"], ("link", "namesakes"): "WHO ELSE, AND WHY NOT",
    ("search", "again"): "WHAT IS DIFFERENT THIS TIME", ("publish", "titles_out"): "source-titles.txt",
}
# One of these is needed as well.
EITHER = {"read": (("image", "sha256"),), "write": (("expected_sha256", "new"), ("owner", "token"))}


def _option(name: str) -> str:
    return "--" + name.replace("_", "-")


@dataclass
class Gate:
    """Collects what speaks for and against one step."""

    step: str
    vault: Path
    given: dict[str, Any]
    reasons: list[dict[str, str]] = field(default_factory=list)
    next: list[str] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)

    def stop(self, text: str, *commands: str) -> None:
        self._add(STOP, text, commands)

    def ask(self, text: str, *commands: str) -> None:
        self._add(ASK, text, commands)

    def note(self, text: str) -> None:
        self._add("note", text, ())

    def _add(self, answer: str, text: str, commands: Iterable[str]) -> None:
        self.reasons.append({"answer": answer, "text": text})
        self.next += [c for c in commands if c not in self.next]

    def many(self, add: Callable[[str], None], texts: list[str]) -> None:
        """Show the first few of a long list and say how many there are."""
        for text in texts[:SHOWN_AT_MOST]:
            add(text)
        if len(texts) > SHOWN_AT_MOST:
            add(f"... and {len(texts) - SHOWN_AT_MOST} more like these.")

    @property
    def answer(self) -> str:
        answers = {reason["answer"] for reason in self.reasons}
        return STOP if STOP in answers else ASK if ASK in answers else GO

    def command(self, *missing: str, **changed: str) -> str:
        """The same call again, with the missing options filled in as an example."""
        parts = [f"archivist before {self.step}{vl.vault_option(self.vault)}"]
        examples = {name: _EXAMPLES.get((self.step, name), FACTS[name].example) for name in missing}
        for name, value in {**self.given, **examples, **changed}.items():
            for one in value if isinstance(value, list) else [value]:
                parts.append(_option(name) if one is True else f"{_option(name)} {hio.quoted(str(one))}")
        return " ".join(parts)

    def result(self) -> dict[str, Any]:
        order = (STOP, ASK, "note")
        return {
            "step": self.step, "answer": self.answer, "exit_code": EXIT_CODES[self.answer],
            "reasons": sorted(self.reasons, key=lambda r: order.index(r["answer"])), "next": self.next,
            "rules": [item["rule"] for item in ls.for_step(self.step)["lessons"]], "facts": self.facts,
        }


def _years_asked(gate: Gate) -> tuple[int, int] | None:
    """The years after --years. None when a part of them cannot be read: 1798-02 is no search of 1798 alone."""
    wanted = gate.given.get("years", "")
    years = vl.year_range(wanted)
    return None if years and years[0] == years[1] and re.search(r"\d{4}\s?[-–/]\s?\d{1,3}(?!\d)", wanted) else years


def _first_and_last(years: tuple[int, int]) -> str:
    return str(years[0]) if years[0] == years[1] else f"{years[0]}-{years[1]}"


def _no_list(gate: Gate, what: str, name: str) -> None:
    """Without its lists a vault cannot say what was done before. A folder of another archive never gets new, empty ones."""
    if vl.files_of_another_archive(gate.vault):
        gate.stop(f"This folder is no vault: it has no list of {what} ({name}). Name the vault with --vault. If this archive has its own list of {what}, look there.")
    else:
        gate.stop(f"This vault has no list of {what} ({name}). Is it the right folder?", f"archivist init{_in_vault(gate)}")


def _in_vault(gate: Gate) -> str:
    return vl.vault_option(gate.vault)


def _look_up(gate: Gate, facts: tr.Facts, people: Iterable[str]) -> list[str]:
    """Commands that show what the vault says about these people, but never the name of somebody who may be living."""
    names = dict.fromkeys(name for pid in people if pid in facts.tree.people and facts.tree.people[pid].key.words and (name := facts.name(pid)))
    return [f"archivist search{_in_vault(gate)} {hio.quoted(name)}" for name in list(names)[:3]]


# --------------------------------------------------------------------------------------
# before search
# --------------------------------------------------------------------------------------

def _search(gate: Gate) -> None:
    code, years = gate.given["register"], _years_asked(gate)
    if not years:
        gate.stop("--years must hold the first and the last year, each with four figures, for example 1700-1710.")
        return
    if not (wanted := _part_to_reserve(gate, years)):
        return
    typed = gate.given["person"]
    found = pa.look_up(gate.given.get("gedcom", ""), typed, years, gate.command("gedcom"))
    if found.problem:
        gate.stop(found.problem, gate.command(person=found.instead))
        return
    gate.given = gate.given | {"person": found.names}
    files, register = vl.VaultFiles(gate.vault), vl.Register(code)
    if not files.negative_logs:
        _no_list(gate, "empty searches", "Negative_Searches.md")
        return
    for trap in hio.detect_archive_traps(code):
        (gate.stop if trap["certain"] else gate.note)(f"Known trap with this shelf code: {trap.get('detail', '')}")
    earlier = _empty_searches(gate, files, register, years) + _earlier_tasks(gate, register, years, wanted, typed)
    reason = gate.given.get("again", "")
    if earlier and len(reason) >= SHORTEST_REASON:
        gate.many(gate.note, earlier)
        gate.facts["again"] = reason
    elif earlier:
        gate.many(gate.stop, earlier)
        if reason:
            gate.stop(f"--again \"{reason}\" is too short. Say what the earlier search did not do: other pictures, a larger size, another spelling.")
        gate.next.append(gate.command(again="WHAT IS DIFFERENT THIS TIME", person=typed))
    _said_in_reports(gate)
    notes = files.mentions(register.named_in)
    gate.many(gate.note, [f"Read first: {entry.shown()}" for entry in notes.entries])
    if notes.files_left:
        gate.note(f"{notes.files_left} notes were not read (too large, not delivered or out of time). Look there with: archivist search \"{code}\".")
    for text in found.notes + bh.before_search(files, code, years, gate.given["person"]):
        gate.note(text)
    if not (earlier or notes.entries or notes.files_left or files.empty_searches(register.named_in) or bh.knows(files, code)):
        gate.note(f"Nothing in this vault knows the register {code}, so nothing was compared. If you expected earlier work, the code is wrong: look it up in the catalog of the archive.")
    gate.note("An earlier \"nothing found\" is not proof. Look at its range, the size of the pictures and the names it was made for.")
    if gate.answer == GO:
        people, pages = ", ".join(gate.given["person"]), gate.given.get("pages", "")
        if "your_task" not in gate.facts:
            question = f"Search {code}, {years[0]}-{years[1]}{', ' * bool(pages)}{pages}, for {people}"
            owner = hio.quoted(gate.given.get("owner", "NAME"))
            repeated = [task["task_id"] for same, task in rt.earlier_work(rt.load_tasks(gate.vault)["tasks"], question, [wanted]) if same in rt.STOPS]
            new = gate.given.get("again") or f"This time for {people}, {years[0]}-{years[1]}"
            gate.next.append(
                f"archivist task claim{_in_vault(gate)} --owner {owner} --question {hio.quoted(question)} --resource {hio.quoted(wanted)}"
                + (f" --after {repeated[0]} --new {hio.quoted(new)}" if repeated else "")
            )
        gate.next.append(
            f"At the end add this row to {files.negative_logs[0][1]}, also when you covered only a part: | {date.today()} | {code} | "
            f"{years[0]}-{years[1]}, {pages or 'pictures FIRST-LAST'} | HOW AND AT WHAT SIZE | RESULT, for {people} | WHAT IT DOES NOT RULE OUT |"
        )


def _said_in_reports(gate: Gate) -> None:
    """What earlier reports already say about the people of this search. Such a line can answer the question without any search."""
    folder = gate.vault / "stage_a"
    rows = ne.about([folder], gate.given["person"]) if folder.is_dir() else []
    gate.facts["said_in_reports"] = [ne.pointer(row, folder) for row in rows]
    if rows:
        more = f", and {len(rows) - SHOWN_AT_MOST} more" if len(rows) > SHOWN_AT_MOST else ""
        gate.note(f"Your reports already say something about this person. Read it before you search: {'; '.join(gate.facts['said_in_reports'][:SHOWN_AT_MOST])}{more}.")


def _part_to_reserve(gate: Gate, years: tuple[int, int]) -> str:
    """The pictures when they are known, and the years. Never the whole book, because that keeps everybody else out."""
    pages = gate.given.get("pages")
    if not pages:
        gate.note("If you know the pictures of these years, add --pages FIRST-LAST. Then only they are reserved, and others can read the rest of the book.")
    elif (bp.read_part(pages) or ("years",))[0] == "years":
        gate.stop("--pages must name pictures, leaves or pages in one of these ways: m0010-m0040, f. 12v-15r or p. 12-20.", gate.command("pages"))
        return ""
    return ":".join(filter(None, ["register", gate.given["register"], pages, f"{years[0]}-{years[1]}"]))


def _empty_searches(gate: Gate, files: vl.VaultFiles, register: vl.Register, years: tuple[int, int]) -> list[str]:
    """Those that answer the present question. The others are shown with what they do not prove."""
    out, prove_nothing = [], []
    for entry in files.empty_searches(register.named_in):
        if sample := sx.left_in(entry.text):
            gate.note(f"This line still holds the sample text \"{sample}\", so nobody can tell what was searched. Fill it in, or take it out: {entry.shown()}")
            continue
        old = vl.year_range(entry.text)
        if old and (old[1] < years[0] or old[0] > years[1]):
            prove_nothing.append(f"Searched before, for other years, so it proves nothing for {_first_and_last(years)}: {entry.shown()}")
        elif others := es.made_for_others(entry.text, gate.given["person"]):
            prove_nothing.append(f"Searched before, for {', '.join(others)}, so it proves nothing about {' or '.join(gate.given['person'])}: {entry.shown()}")
        else:
            yours = any(es.says_name(entry.text, person) for person in gate.given["person"])
            left = es.years_left(entry.text, years)
            out.append(f"Searched before{', for a person you look for' if yours else ''}{f', but not for {left}' if left else ''}: {entry.shown()}")
    gate.many(gate.note, prove_nothing)
    return out


def _earlier_tasks(gate: Gate, register: vl.Register, years: tuple[int, int], wanted: str, typed: list[str]) -> list[str]:
    """Stops when somebody searches this part of the register now. Returns the finished and abandoned tasks."""
    out, elsewhere_now, elsewhere = [], [], []
    for task in rt.load_tasks(gate.vault)["tasks"]:
        steps = [str(value) for point in task.get("checkpoints", ()) for value in point.values()]
        text = " | ".join(filter(None, [task.get("question", ""), *task.get("resources", ()), *steps, task.get("result", ""), task.get("handoff", "")]))
        if not register.named_in(text):
            continue
        about = rt.about(task)
        if task.get("status") == "waiting":
            gate.note(f"Planned or put off, for this register: {about}")
            continue
        old, live = vl.year_range(text), rt.is_live(task)
        parts = [r for r in task.get("resources", ()) if register.named_in(r) and bp.read_name(r).is_book]
        if parts and not any(bp.overlap(r, wanted) for r in parts):
            (elsewhere_now if live else elsewhere).append(f"Another part of this register {'is' if live else 'was'} reserved{' now' * live}: {about}")
        elif live and task.get("owner") == gate.given.get("owner"):
            gate.facts["your_task"] = task["task_id"]
            gate.note(f"You hold this already. Reserve only what is missing: {about}")
        elif live:
            other_pages = any("pictures" in bp.read_name(r).parts for r in parts) and "pages" not in gate.given
            gate.stop(f"Somebody works on this register now: {about}", f"archivist task status{_in_vault(gate)}",
                      *([gate.command("pages", person=typed)] if other_pages else []))
        elif not (old and (old[1] < years[0] or old[0] > years[1])) and not es.made_for_others(text, gate.given["person"]):
            out.append(("An earlier session stopped without a result: " if task.get("status") == "active" else "A finished task covers this register: ") + about)
    gate.many(gate.note, elsewhere_now + elsewhere[::-1])
    return out


# --------------------------------------------------------------------------------------
# before read
# --------------------------------------------------------------------------------------

def _read(gate: Gate) -> None:
    page = vl.page_names(gate.given["page"])
    if not page:
        gate.stop("--page must hold the number of the picture, the leaf or the page: m0012, f. 24r or p. 387.")
        return
    if not (sha := _picture(gate)):
        return
    if not pf.ledger_path(gate.vault).exists():
        _no_list(gate, "readings", vl.READINGS_FILE)
        return
    gate.facts["image_sha256"] = sha
    register = vl.Register(gate.given["register"]) if gate.given.get("register") else None
    others = set(gate.given.get("other_than", ()))
    spans = _passages_on_page(pf.load_ledger(gate.vault), sha, page, register)
    if unknown := others - {s["span_id"] for s, _ in spans}:
        gate.stop(f"No such passage on this page: {', '.join(sorted(unknown))}.")
    for span, how in spans:
        if span["span_id"] not in others:
            _passage(gate, span, how, sha)
    _years_of_the_book(gate, [span for span, how in spans if how == SAME_PICTURE])
    if gate.answer == STOP and spans:
        gate.note("If you will read another passage of this page, run the command again and add --other-than for each passage named here.")
        if not register:
            gate.note("If this page is in another book, add --register CODE.")
    _earlier_readings(gate, register, page)
    for text in bh.before_read(vl.VaultFiles(gate.vault), register.written, page, gate.given.get("image", ""), sha) if register else ():
        gate.note(text)
    if gate.answer == GO:
        _reading_commands(gate, sha)


def _years_of_the_book(gate: Gate, same_picture: list[dict[str, Any]]) -> None:
    """An act of another time does not stand in this book: the year is wrong, or it is not the book."""
    places = [gate.given.get("register", ""), gate.given["page"], gate.given.get("image", "")]
    places += [str(span.get(key) or "") for span in same_picture for key in ("source_id", "image_id", "master_path")]
    book, wanted = by.of_book(gate.vault, *places), gate.given.get("years", "")
    years = _years_asked(gate)
    if wanted and not years:
        gate.stop("--years must hold a year with four figures, for example 1700 or 1700-1710.")
    elif years and not book:
        gate.note(f"The vault does not know which years this book covers, so {wanted} was not compared.")
    elif years and not book.holds(*years):
        gate.ask(
            f"{book} You look for {wanted}, so the year is wrong or this is not the book. An act read here would be somebody else's. "
            "Look at the years on the page and at the cover first. If it is another book, ask for that one.",
            f"archivist before search{_in_vault(gate)} --register CODE --years {_first_and_last(years)} --person NAME",
        )
    elif book:
        gate.note(f"{book} If you read another year there, it is misread, or the page belongs to another book.")


def _picture(gate: Gate) -> str:
    """The hash of the picture, or "" when there is nothing to read."""
    told = gate.given.get("sha256", "").lower()
    if told and not re.fullmatch(r"[0-9a-f]{64}", told):
        gate.stop("--sha256 must be the full hash with 64 characters.")
        return ""
    if told == EMPTY_SHA256:
        gate.stop("This is the hash of an empty file. The picture was not read. Fetch it again.")
        return ""
    if not gate.given.get("image"):
        return told
    path = Path(gate.given["image"])
    data = hio.read_verified(path)
    sha = hio.sha256_bytes(data)
    if not vl.picture_kind(data):
        start = data[:40].decode("utf-8", errors="replace").split("\n")[0]
        gate.stop(f"{path.name} is not a picture ({len(data):,} bytes, begins with \"{start}\"). Often a saved error page. Fetch it again.")
        return ""
    if told and told != sha:
        gate.stop(f"The file has another hash ({sha[:12]}...) than --sha256. This is not the picture you think it is.")
        return ""
    size = vl.pixel_size(data)
    if size and max(size) < SMALL_PICTURE:
        gate.note(f"The picture has only {size[0]} x {size[1]} pixels. That can do for one cropped passage. It is too small to search a page: never log \"not found\" from it.")
    return sha


def _passages_on_page(ledger: dict[str, Any], sha: str, page: set, register: vl.Register | None) -> list[tuple[dict[str, Any], str]]:
    """Passages in the ledger that lie on this page: by the hash of the picture and by the name of the page."""
    found = []
    for span in ledger["spans"]:
        if sha in pf.picture_hashes(span):
            found.append((span, SAME_PICTURE))
            continue
        names = [str(span.get("image_id", "")), Path(str(span.get("master_path", ""))).stem]
        loose = " ".join(str(span.get(k, "")) for k in ("span_id", "field_scope"))
        if not (any(vl.same_page(page, vl.page_names(name)) for name in names) or vl.same_page(page, vl.page_names(loose, bare=False))):
            continue
        about = " ".join([*names, loose, str(span.get("master_path", "")), str(span.get("source_id", ""))])
        codes = vl.register_codes(str(span.get("source_id", ""))) or [code for code in vl.register_codes(about) if len(code) > 2]  # act3 and img12 name no book
        if register and codes and not register.named_in(about):
            continue  # a page of the same number in another book
        found.append((span, "another picture of a page with this name"))
    return found


def _passage(gate: Gate, span: dict[str, Any], how: str, sha: str) -> None:
    """Stop when the passage is closed, or when this model family has read it already."""
    name, status = span["span_id"], span.get("status", "")
    about = f"{name} ({how}{': ' + pf.neutral_scope(span) if span.get('field_scope') else ''})"
    if status in pf.CLOSED:
        gate.stop(
            f"This passage is closed ({pf.CLOSED[status]}): {about}. Reading the same ink again brings no news. Look for another record that names the same people or date.",
            f"archivist paleo settle{_in_vault(gate)} --span-id {hio.quoted(name)} --anchor-class CLASS --reading TEXT --source-ref \"THE OTHER RECORD\"",
        )
        return
    model = gate.given.get("model")
    if not model:
        gate.stop(f"This passage is in dispute: {about}. Say which model will read it.", gate.command("model"))
        return
    if sha != str(span.get("image_sha256", "")).lower() and pf.readings_that_count(span, pf.classify_model(model)[0], model):
        gate.stop(
            f"A model of the same family has read this passage on another picture of the page: {about}. Another cut of one photograph is no new evidence. "
            "If this picture is really sharper, record that first.",
            f"archivist paleo unfreeze{_in_vault(gate)} --span-id {hio.quoted(name)} --gate better_capture --new-image-sha256 {sha} --word-px-before PIXELS --word-px-now PIXELS --justification \"WHERE IT COMES FROM\"",
        )
        return
    verdict = pf.check_preflight(gate.vault, span_id=name, image_sha256=sha, model_id=model)
    if verdict["eligible"]:
        gate.note(f"This passage is in dispute: {about}. You may read it once. Do not look at the earlier reading first.")
        if pf.telling_name(span):
            gate.note("The name of this passage holds a word of the earlier reading. Whoever has seen the name must log the reading with --knew-the-answer yes.")
    else:
        gate.stop(f"{about}: {verdict['reason']}")


def _earlier_readings(gate: Gate, register: vl.Register | None, page: set) -> None:
    if register is None:
        gate.note("Without --register the notes were not searched for an earlier reading of this page.")
        return
    found = vl.VaultFiles(gate.vault).mentions(lambda text: register.named_in(text) and vl.same_page(page, vl.page_names(text, bare=False)))
    places = list(dict.fromkeys(f"{entry.path}:{entry.line}" for entry in found.entries))
    if places:
        gate.note(f"This page is mentioned in the notes: {', '.join(places[:SHOWN_AT_MOST])}. If you need a second reading, write yours down before you open them.")


def _reading_commands(gate: Gate, sha: str) -> None:
    model = gate.given.get("model")
    if model and pf.classify_model(model)[1] != pf.STRONG_TIER:
        gate.note(f"{model} is not among the strongest readers of old hands. Mark its reading \"first pass, not confirmed\".")
    if gate.given.get("image"):
        path, vault = Path(gate.given["image"]).resolve(), gate.vault.resolve()
        if path.is_relative_to(vault):
            gate.next.append(f"archivist crop crop{_in_vault(gate)} --master {hio.quoted(path.relative_to(vault).as_posix())} --bbox 0.1,0.2,0.9,0.4")
    gate.next.append(
        f"archivist paleo record-attempt{_in_vault(gate)} --span-id NAME-OF-THE-PASSAGE --source-id {hio.quoted(gate.given.get('register', 'CODE'))} "
        f"--image-id {hio.quoted(gate.given['page'])} --image-sha256 {sha} --model-id {hio.quoted(model or 'MODEL')} --reading TEXT --technique \"3x crop\" "
        "--confidence-level medium --confidence-rationale TEXT --could-also-be TEXT --knew-the-answer YES-OR-NO"
    )


# --------------------------------------------------------------------------------------
# before link
# --------------------------------------------------------------------------------------

_ACT = {"act"}  # the act itself states the relation
_TELLING = {"parents", "spouse", "grandparents", "siblings", "hamlet", "by-name", "age", "trade", "signature"}
_WEAK = {"name", "date", "place"}
_HINTS = {"index", "tree", "dna", "godparents"}  # the same godparents serve many families
_ALSO_CALLED = {"village": "hamlet", "byname": "by-name", "nickname": "by-name", "godparent": "godparents", "witness": "godparents", "witnesses": "godparents"}
_COPY = re.compile(r"\b(?:family ?tree|online tree|public tree|trees?|smart ?match(?:es)?|geni|wikitree|gedcom|arvores?|arbol|profile|perfil)\b")
_MODEL = re.compile(r"\b(?:claude|chatgpt|gpt|gemini|llm|copilot|ai|ia)\b")
# Claude is a first name too: "baptism of Claude Morel" names an act, "Claude Opus read it" does not.
_A_PERSON = re.compile(r"\bClaude\s+(?:(?:de|du|des|la|le)\s+|d['’])*(?!(?:Opus|Sonnet|Haiku|Fable|Mythos|Code|AI|Anthropic|Vision|Reading|Image|Page)\b)[A-ZÀ-Þ][^\W\d_]+\b|(?<=\w-)Claude\b")
_NOTHING = re.compile(
    r"(?:(?:none|nothing|no|nobody|nada|nenhum[a]?)(?: (?:known|found|seen|yet|so far|contradi\w*|conflict\w*|objections?|(?:speaks )?against (?:it|this)))*|n/?a|-)\W*", re.IGNORECASE)


def _evidence(gate: Gate) -> dict[str, list[str]]:
    """Citations by kind. A tree or a model that is cited as an act counts as what it is."""
    kinds: dict[str, list[str]] = defaultdict(list)
    for item in gate.given["evidence"]:
        kind, _, citation = (part.strip() for part in item.partition("="))
        kind = _ALSO_CALLED.get(kind.lower(), kind.lower())
        if kind not in _ACT | _TELLING | _WEAK | _HINTS:
            gate.stop(f"Unknown kind of evidence in \"{item}\". Write KIND=CITATION. {FACTS['evidence'].help}")
            continue
        plain = gm.strip_accents(citation).lower()
        if kind in _ACT | _TELLING:
            if found := _MODEL.search(gm.strip_accents(_A_PERSON.sub(" ", citation)).lower()):
                person = " If Claude is a person in the act, write the whole name." if found[0] == "claude" else ""
                gate.stop(f"\"{item}\" cites an AI model. A model is not a source. Cite the page that it read.{person}")
                continue
            if _COPY.search(plain):
                gate.note(f"\"{item}\" cites a tree, so it counts as a tree and not as an act.")
                kind = "tree"
            elif len(citation) < SHORTEST_REASON or not re.search(r"\d", citation):
                gate.stop(f"\"{item}\" does not say where the act stands. Give archive, book and page or picture.")
                continue
        kinds[kind].append(citation)
    return kinds


def _link(gate: Gate) -> None:
    people, relation = gate.given["person"], gate.given["relation"]
    if len(people) != 2 or people[0].strip() == people[1].strip():
        gate.stop(f"Give --person twice, for two different people. There are {len(people)}.")
        return
    if relation not in RELATIONS:
        gate.stop(f"--relation must be one of: {', '.join(RELATIONS)}.")
        return
    kinds = _evidence(gate)
    if gate.answer != STOP:
        _weigh(gate, kinds, relation)
    if len(gate.given["namesakes"]) < SHORTEST_REASON:
        gate.stop("--namesakes is too short. List everybody with these names, and say for each why another person is not meant. If there is nobody, say where you looked.")
    against = gate.given.get("against", "")
    if against and not _NOTHING.fullmatch(against):
        gate.ask(f"Something does not fit: {against}. A person must weigh it.")
    if gate.given.get("gedcom"):
        _link_in_tree(gate, people, relation, set(kinds))
    else:
        gate.note("Without --gedcom the dates, the present links and the namesakes in the tree were not checked.")
    gate.facts["claim"] = f"{people[0]} is {RELATIONS[relation]} {people[1]}"
    if gate.answer == GO:
        gate.next.append("Write the link as a proposal: old value, new value, the page and its exact words, what speaks against it. Then: archivist before write --help")


def _weigh(gate: Gate, kinds: dict[str, list[str]], relation: str) -> None:
    telling = [kind for kind in kinds if kind in _TELLING]
    if not telling and "act" not in kinds:
        if "dna" in kinds:
            gate.ask("DNA shows that two people are related. It does not show how. A person must decide whether that is enough.")
        elif "index" in kinds:
            gate.ask("An index is somebody's reading, not the act. Open the act that it points to. If it cannot be opened, a person must decide.")
        elif "tree" in kinds:
            gate.stop("The only evidence is another tree. Trees copy each other, so ten of them are one witness. Find the act.")
        elif "godparents" in kinds:
            gate.stop("The only evidence is the godparents or witnesses. The same people served many families. Find an act that names parents, husband or wife, or hamlet.")
        else:
            gate.stop("The only evidence is an equal name, date or place. That is how strangers get joined. Write \"possible\" and look for an act that names parents, husband or wife, or hamlet.")
    elif relation == "same-as" and len(telling) + ("act" in kinds) < 2:
        gate.ask("Only one kind of fact ties the two records. Two different kinds are needed (for example parents and spouse), or a person must decide.")
    elif relation != "same-as" and "act" not in kinds:
        gate.ask("No act states this relation. It is a conclusion from other facts, so a person must decide.")
    elif relation != "same-as" and not telling:
        gate.stop("The act joins two names. Which facts show that they are these two people? Add what agrees besides name and date, for example "
                  "--evidence hamlet=CITATION or --evidence spouse=CITATION. If nothing else agrees, write \"possible\" and stop.")


_LINK_TESTS = (
    "event-order", "lifespan", "died-as-child", "parent-age", "born-after-parent-death", "same-date-relatives", "marriage-age", "births-too-close",
    "births-too-far-apart", "undated-between", "exchanged-deaths", "remarried-too-early", "kin-couple", "own-ancestor", tr.COMPARE,
)


def _link_in_tree(gate: Gate, people: list[str], relation: str, kinds: set[str]) -> None:
    raw = hio.read_verified(Path(gate.given["gedcom"]))
    tree, today = gm.parse_tree(raw), gm.day_of(date.today())
    ids = [f"@{p.split()[0].strip('@')}@" for p in people]
    if absent := [i for i in ids if i not in tree.people]:
        gate.stop(f"Not in this tree: {', '.join(absent)}. With --gedcom, give record IDs like @I12@ as --person.")
        return
    facts = tr.Facts(tree, today)
    first, second = ids
    if first == second:
        gate.stop(f"Both --person are one record, {first}. Give the IDs of two different people.")
        return
    if relation == "same-as" and any(pid in facts.living for pid in ids):
        facts.unnamed.update(ids)  # the name of the one would be that of the other
    gate.facts["people"] = facts.show(first, second)
    if kin := _kin_already(facts, first, second, relation):
        gate.stop(f"In this tree {kin}, so this link cannot be true as well. Is it the wrong person? If the other link is wrong, correct that one first.")
    if relation == "child-of":
        _present_parents(gate, facts, first, second)
        _present_children(gate, facts, first, second, kinds)
    elif relation == "spouse-of":
        _present_spouses(gate, facts, first, second)
    _namesakes(gate, facts, ids)
    _doubts(gate, facts, first, second, relation)
    if relation == "same-as":
        if tr.close_kin(facts, first, second) or tr.outlived(facts, first, second) or not tr.may_be_one(facts, first, second):
            gate.stop(f"{facts.show(first, second)} cannot be one person: sex, dates, by-names or family links contradict it. If a date is wrong, correct it first.")
            return
        _two_sets_of_parents(gate, facts, first, second)
    before = tc.run_tests(facts, _LINK_TESTS, every_comparison=False)
    stopped = _with_this_link(gate, facts, before, gm.parse_tree(raw), first, second, relation)
    if relation == "child-of" and not stopped:
        _in_each_marriage(gate, facts, before, gm.parse_tree(raw), first, second)


def _new_findings(facts: tr.Facts, before: list[tr.Finding], linked: gm.Tree, first: str, joined: str = "") -> list[tr.Finding]:
    """What the tests find in the second tree, and did not find in the first. `joined`: the record that became one with the first person."""
    after = tr.Facts(linked, facts.today)
    # Who may be living stays as it was. A wrong link can make somebody look old, and that must not show the dates of a living person.
    # It can also make somebody long dead look living, and then nothing would be compared.
    after.living = {first if pid == joined else pid: why for pid, why in facts.living.items()}
    after.unnamed = facts.unnamed

    def key(finding: tr.Finding) -> str:
        people, others = ([first if pid == joined else pid for pid in ids] for ids in (finding.people, finding.others))
        return tc.finding_key(tc.without_private_dates(after, replace(finding, people=people, others=others)))

    known = {key(finding) for finding in before}
    new = [finding for finding in tc.run_tests(after, _LINK_TESTS, every_comparison=False) if key(finding) not in known]
    if joined and (first in facts.living) != (joined in facts.living):
        # The dates of the dead one can be read. "The same date as this person" would be the date of a living relative.
        relatives = after.living.keys() - {first}
        new = [replace(finding, test=tr.COMPARE) if first in finding.compared and relatives & {*finding.compared} else finding for finding in new]
    return new


def _with_this_link(gate: Gate, facts: tr.Facts, before: list[tr.Finding], linked: gm.Tree, first: str, second: str, relation: str) -> bool:
    """Make the link on trial, in a second copy of the tree. What do the tests find there that they did not find before? True: it cannot be right."""
    one, says = relation == "same-as", "As one person" if relation == "same-as" else "With this link"
    if one:
        gm.join_people(linked, first, second)
    else:
        couple = [second] if relation == "child-of" else [first, second]
        wives = [pid for pid in couple if linked.people[pid].sex == "F"]
        linked.families[tr.NEW_FAMILY] = gm.Family(
            tr.NEW_FAMILY, children=[first] if relation == "child-of" else [], wives=wives, husbands=[pid for pid in couple if pid not in wives])
    new = _new_findings(facts, before, linked, first, second if one else "")
    twice: dict[str, None] = {}
    stopped = False
    for finding in new:
        if finding.test == "kin-couple":
            touched = finding.level == "error"  # a common ancestor further up is no mistake
        else:
            touched = finding.test != tr.COMPARE and (one or tr.NEW_FAMILY in finding.families)
        if touched and one and (pair := _relative_entered_twice(facts, finding, first)):
            twice[facts.show(*pair, alike=pair)] = None
        elif touched:
            (gate.stop if finding.level == "error" else gate.ask)(f"{says}: {finding.message}")
            stopped |= finding.level == "error"
    if any(finding.test == tr.COMPARE for finding in new):
        gate.ask(f"{says}, a date of somebody who may be living is equal or too close to another one in the family. Compare the records of this family in your tree.")
    if twice:
        gate.many(gate.note, [f"Then {pair} stand in one family. Are these two records of one person as well? If so, join them too. If not, {facts.show(first, second)} are two people." for pair in twice])
    return stopped


def _in_each_marriage(gate: Gate, facts: tr.Facts, before: list[tr.Finding], linked: gm.Tree, child: str, parent: str) -> None:
    """A child belongs to one marriage, with both parents. Which of those in the tree can it be?"""
    marriages = [family for family in facts.marriages[parent] if len(family.spouses) > 1 or family.children]
    against: dict[str, str] = {}
    for family in marriages:
        children = linked.families[family.id].children
        children.append(child)
        errors = [finding for finding in _new_findings(facts, before, linked, child) if finding.level == "error" and family.id in finding.families]
        children.pop()
        if errors:
            against[family.id] = errors[0].message
    each = "; ".join(f"{fid}: {message.rstrip('.')}" for fid, message in against.items())
    if against and len(against) < len(marriages):
        gate.note(f"This child cannot belong to {'this marriage' if len(against) == 1 else 'these marriages'} of {facts.show(parent)}: {each}.")
    elif against:
        gate.ask(f"This child does not fit {'the only marriage' if len(against) == 1 else 'any marriage'} that {facts.show(parent)} has in this tree: {each}. Was there another marriage, or is this the wrong parent?")


def _relative_entered_twice(facts: tr.Facts, finding: tr.Finding, first: str) -> tuple[str, str] | None:
    """Of two records of one person, each often has its own record of the wife and of the children. Two births or two weddings then contradict nothing."""
    if finding.test not in ("births-too-close", "exchanged-deaths", "remarried-too-early", "same-date-relatives"):
        return None
    people = [pid for pid in dict.fromkeys(finding.people) if pid != first and pid in facts.tree.people]
    for a, b in combinations(people, 2):
        children = bool(facts.homes[a] and facts.homes[b]) and finding.test in ("births-too-close", "same-date-relatives")
        alike = gm.same_first_name(facts.tree.people[a].key, facts.tree.people[b].key) if children else tr.one_name(facts, a, b)
        if alike and not {home.id for home in (*facts.homes[a], *facts.marriages[a])} & {home.id for home in (*facts.homes[b], *facts.marriages[b])}:
            return a, b
    return None


def _two_sets_of_parents(gate: Gate, facts: tr.Facts, first: str, second: str) -> None:
    """Nobody has two fathers. Two cards of one person, each with other parents, also mean one wrong link."""
    for role in ("father", "mother"):
        mine, others = tr.parent_ids(facts, first, role), tr.parent_ids(facts, second, role)
        if not mine or not others or {*mine} & {*others}:
            continue
        shown = facts.show(*mine, *others, alike=[*mine, *others])
        if tr.other_first_name(facts, mine, others):
            gate.stop(f"In this tree they have not the same {role}: {facts.show(*mine, *others)}. Either these are two people, or one of the two links is wrong. Read the acts, and correct a wrong link before you join the records.")
        elif all(not {a, b} & facts.living.keys() and tr.two_lives(facts, a, b) for a in mine for b in others):
            gate.ask(f"Their {role}s have one name, but by the dates in this tree they are two people: {shown}. Then these are two people too, or a date or a link is wrong. Settle that first.")
        elif any(tr.one_name(facts, a, b) for a in mine for b in others):
            gate.note(f"Their {role}s are two records as well: {shown}. If those are one person, join them too. If they are not, these are two people.")
        else:
            gate.ask(f"Is this one {role} with two surnames? {shown}. If not, these are two people.")


def _kin_already(facts: tr.Facts, first: str, second: str, relation: str) -> str:
    """How these two are linked in the tree already, when that rules out the new link."""
    older = [(a, b) for a, b in ((first, second), (second, first)) if a in tc.ancestors(facts.tree, b)]
    if older and (relation != "child-of" or older[0][0] == first):
        return f"{facts.show(older[0][0])} is an ancestor of {facts.show(older[0][1])}"
    parents = [{home.id for home in facts.homes[pid]} | {parent for home in facts.homes[pid] for parent in home.spouses} for pid in (first, second)]
    if relation == "spouse-of" and parents[0] & parents[1]:
        return f"{facts.show(first, second)} are brother or sister"
    if relation == "child-of" and any(second in family.spouses for family in facts.marriages[first]):
        return f"{facts.show(first, second)} are a couple"
    return ""


def _marriages(facts: tr.Facts, pid: str) -> list[tuple[str, str]]:
    """(husband or wife, how to show the marriage) for every marriage of a person."""
    return [
        (other, f"{facts.show(other)} ({family.id}, {facts.wedding(family)})")
        for family in facts.marriages[pid] for other in family.spouses if other != pid and other in facts.tree.people
    ]


def _present_spouses(gate: Gate, facts: tr.Facts, first: str, second: str) -> None:
    if (sex := facts.tree.people[first].sex) in ("M", "F") and sex == facts.tree.people[second].sex:
        gate.ask(f"In this tree {facts.show(first, second)} are both {'men' if sex == 'M' else 'women'}. Is one of them the wrong person, or is a sex recorded wrongly?")
    one, other, usual = facts.born(first), facts.born(second), tr.YEARS_LATER["husband or wife"]
    if one and other and (apart := max(one.low - other.high, other.low - one.high) / gm.YEAR) > usual:
        far = facts.distance((first, second), f"{int(apart)} years", f"more than {usual} years")
        gate.ask(f"{facts.show(first, second)} were born {far} apart. In real trees hardly any couple is. Is one of them a person of the same name from another generation?")
    for pid, new in ((first, second), (second, first)):
        for other, shown in _marriages(facts, pid):
            if other == new and pid == first:
                gate.stop(f"{facts.show(first, second)} are already linked as a couple. Add the source to that family instead.")
            elif other != new and (gone := facts.died(other)):
                gate.note(f"{facts.show(pid)} was married to {shown}, who {facts.when(other, gone.text)}. The new wedding must be later than that death.")
            elif other != new:
                gate.ask(f"{facts.show(pid)} is linked already with {shown}, and nothing shows how that marriage ended. The act of a second wedding names the dead husband or wife.")


def _present_children(gate: Gate, facts: tr.Facts, first: str, second: str, kinds: set[str]) -> None:
    """Is the child there already under another name? And which marriage does the child belong to?"""
    tree, name = facts.tree, facts.tree.people[first].key.first
    children = dict.fromkeys(c for f in facts.marriages[second] for c in tree.natural_children(f) if c != first)
    same = [c for c in children if tree.people[c].key.first == name and tr.may_be_one(facts, first, c) and not tr.outlived(facts, first, c)]
    shown, living = _with_this_name(facts, first, same)
    if shown:
        gate.ask(f"{facts.show(second)} has a child of this name already: {', '.join(_card(facts, c) for c in shown)}. Is it the same person?")
    if living:
        gate.ask(f"{facts.show(second)} has {hio.count(len(living), 'child', 'children')} already who may be living, with a name and dates that fit. Look in your tree. Is it the same person?")
    marriages = _marriages(facts, second)
    if len({other for other, _ in marriages}) > 1:
        text = f"{facts.show(second)} married more than once: {', '.join(shown for _, shown in marriages)}."
        if kinds & {"parents", "spouse"}:
            gate.note(f"{text} Link the child to the marriage with the other parent that the act names, and to no other.")
        else:
            gate.stop(f"{text} Which husband or wife does the child's own act name? Add --evidence parents=CITATION, and link the child to that marriage.")


def _present_parents(gate: Gate, facts: tr.Facts, first: str, second: str) -> None:
    tree = facts.tree
    parents = {pid: role for family in facts.homes[first] for pid, role in tree.parents_in(family)}
    if second in parents:
        gate.stop(f"{facts.show(second)} is already linked as a parent of {facts.show(first)}. Add the source instead.")
        return
    role = {"M": "father", "F": "mother"}.get(tree.people[second].sex, "")
    if same := [pid for pid, r in parents.items() if r == role or not role]:
        gate.ask(f"{facts.show(first)} already has a {role or 'parent'}: {facts.show(*same)}. A person must decide which link is right. Do not add a second one.")


def _namesakes(gate: Gate, facts: tr.Facts, ids: list[str]) -> None:
    """Everybody in the tree with the same name, up to a generation older or younger, must stand in --namesakes."""
    def told(pid: str) -> bool:
        return bool(re.search(rf"(?<!\w){re.escape(pid.strip('@'))}(?!\w)", gate.given["namesakes"], re.IGNORECASE))

    for pid in ids:
        key = facts.tree.people[pid].key
        others = [
            o.id for o in facts.tree.people.values()
            if key.usable and o.id not in ids and o.key.full == key.full and tr.may_be_meant(facts, pid, o.id)
        ]
        shown, living = _with_this_name(facts, pid, others)
        gate.many(gate.stop, [f"Same name as {facts.show(pid)}, not mentioned in --namesakes: {_card(facts, o)}." for o in shown if not told(o)])
        if left := [o for o in living if not told(o)]:
            gate.stop(f"{hio.count(len(left), 'person', 'people')} who may be living {'has' if len(left) == 1 else 'have'} the name of {facts.show(pid)} too. "
                      "Look in your tree, and say in --namesakes, with the number of the record, why somebody else is not meant.")
        gate.facts.setdefault("namesakes_in_tree", {})[pid] = shown


def _with_this_name(facts: tr.Facts, pid: str, others: list[str]) -> tuple[list[str], list[str]]:
    """(people whom an answer may show beside this one, people of whom it may only give the number). The name of a dead person is also that of a living namesake."""
    if pid in facts.living:
        facts.unnamed.update(others)
        return others, []
    return [o for o in others if o not in facts.living], [o for o in others if o in facts.living]


def _doubts(gate: Gate, facts: tr.Facts, first: str, second: str, relation: str) -> None:
    """What the notes of the two people, and of the families that the link touches, doubt already."""
    homes = {"child-of": facts.homes[first], "same-as": facts.homes[first] + facts.homes[second]}.get(relation, [])
    marriages = facts.marriages[second] + (facts.marriages[first] if relation != "child-of" else [])
    found = [(facts.show(pid), doubt) for pid in (first, second) for doubt in doubts.against_a_link(facts, pid, relation, parents=pid == first or relation != "child-of")]
    found += [(f"the family {family.id}", doubt) for family in homes + marriages for doubt in doubts.against_a_link(facts, family, relation)]
    for where, doubt in dict.fromkeys(found):
        gate.ask(f"The notes on {where} hold a doubt: {facts.quote(doubt)}")
    others = [(facts.show(pid), doubt) for pid in (first, second) for doubt in doubts.of_person(facts, pid)]
    others += [(f"the family {family.id}", doubt) for family in homes + marriages for doubt in doubts.of_family(facts, family)]
    gate.many(gate.note, [f"The notes on {where} hold a doubt about something else: {facts.quote(doubt)}" for where, doubt in dict.fromkeys(others) if (where, doubt) not in found])
    if found:
        gate.ask("A link would make this look proved. Answer each doubt with a source, or let a person decide.")
        gate.next += _look_up(gate, facts, (first, second))
    for pid in (first, second):
        if pid in facts.living:
            gate.note(f"The notes on {facts.show(pid)} were not searched for doubts, because nothing about living people is printed. Read them in the tree.")


def _card(facts: tr.Facts, pid: str) -> str:
    dates = [facts.when(pid, window.text) for window in (facts.born(pid), facts.died(pid)) if window]
    return f"{facts.show(pid)} ({', '.join(dict.fromkeys(dates)) or 'no dates'})"


# --------------------------------------------------------------------------------------
# before write
# --------------------------------------------------------------------------------------

def _write(gate: Gate) -> None:
    path = Path(gate.given["file"])
    _lease(gate, path)
    old = _current_version(gate, path)
    if gate.given.get("candidate") and gate.answer != STOP:
        _candidate(gate, path, old, Path(gate.given["candidate"]))
        if old and gate.answer != STOP and path.suffix.lower() in {".md", ".txt", ".html", ".htm"}:
            _shortened_text(gate, path, Path(gate.given["candidate"]))
    elif not gate.given.get("candidate") and path.suffix.lower() in {".ged", ".gedcom"} and old is not None:
        gate.stop("This is a tree, so do not edit it in place. Save the new version beside it and name it with --candidate. Then people, links and new errors are compared.",
                  gate.command("candidate"))
    if gate.answer == GO and gate.given.get("candidate") and old is not None:
        new = hio.quoted(gate.given["candidate"])
        if path.suffix.lower() in {".ged", ".gedcom"}:
            gate.next.append(f"archivist gedcom create-patch --before {hio.quoted(str(path))} --after {new} --out {hio.quoted(path.name + '.patch.gz')}")
        gate.next.append(f"Replace the file, read it back, and compare its hash with {gate.facts['candidate_sha256']}.")


def _lease(gate: Gate, path: Path) -> None:
    claim = f"archivist task claim{_in_vault(gate)} --owner NAME --question TEXT --resource {hio.quoted(path.name)}"
    tasks = rt.load_tasks(gate.vault)["tasks"]
    task = next((t for t in tasks if t["task_id"] == gate.given["task"]), None)
    if task is None:
        gate.stop(f"There is no lease {gate.given['task']} in this vault.", claim)
        return
    if not rt.is_live(task):
        gate.stop(f"The lease {task['task_id']} is no longer valid ({task.get('status')}, until {task.get('expires_utc')}). Somebody else may work on the file now.", claim)
    if gate.given.get("token") and not rt.token_matches(task, gate.given["token"]):
        gate.stop("The token does not belong to this lease.")
    if gate.given.get("owner") and gate.given["owner"] != task.get("owner"):
        gate.stop(f"The lease belongs to {task.get('owner')}, not to {gate.given['owner']}.", claim)
    if not any(_covers(resource, path) for resource in task.get("resources", ())):
        gate.stop(f"The lease covers {', '.join(task.get('resources', ()))}, not {path.name}.", claim)
    for other in tasks:
        if other is not task and rt.is_live(other) and any(_covers(r, path) for r in other.get("resources", ())):
            held = f"{other.get('owner')} also holds a lease on this file: {other['task_id']}, until {other['expires_utc']}."
            if other.get("owner") == task.get("owner"):
                gate.stop(f"{held} If both are yours, close the one that you no longer need.",
                          f"archivist task release {other['task_id']}{_in_vault(gate)} --owner {hio.quoted(other['owner'])} --outcome OUTCOME --result TEXT")
            else:
                gate.stop(held)


def _covers(resource: str, path: Path) -> bool:
    """A lease names the file, its path, or a folder above it. `canonical` stands for the main tree.

    A file has more than one path: `~/Google Drive` is a link, `./` may stand before it, and a Mac may write é as two characters.
    """
    text = resource.split(":", 1)[-1].strip()
    names = {_plain_path(Path(text))} | ({_plain_path(Path(text).resolve())} if text and os.path.exists(text) else set())
    if "canonical" in names:
        return path.suffix.lower() in {".ged", ".gedcom"}
    places = [f"/{_plain_path(place)}/" for place in (path.absolute(), path.resolve())]
    return any(name == _plain_path(Path(path.stem)) or any(f"/{name}/" in place for place in places) for name in names)


def _plain_path(path: Path) -> str:
    return unicodedata.normalize("NFC", path.as_posix()).strip("/").lower()


def _current_version(gate: Gate, path: Path) -> bytes | None:
    """The bytes on disk, compared with what the caller read. None for a new file."""
    if gate.given.get("new"):
        if path.exists():
            gate.stop(f"{path} exists already. Read it, then use --expected-sha256 instead of --new.")
        elif not path.parent.is_dir():
            gate.stop(f"The folder {path.parent} does not exist.")
        return None
    expected = gate.given["expected_sha256"].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        gate.stop("--expected-sha256 must be the full hash with 64 characters.")
        return None
    if expected == EMPTY_SHA256 and not (path.is_file() and path.stat().st_size == 0):
        gate.stop("--expected-sha256 is the hash of an empty file. Your read failed. Read the file again and do not write it back.")
        return None
    if not path.is_file():
        gate.stop(f"{path} was not found. If it is a new file, use --new. In a cloud folder, wait and look again.")
        return None
    data = hio.read_verified(path)
    current = hio.sha256_bytes(data)
    gate.facts |= {"bytes": len(data), "sha256": current}
    if current != expected:
        gate.stop(f"The file changed since you read it: expected {expected[:12]}, found {current[:12]}. Read it again and make your change on the new version.")
    elif not data.strip():
        gate.note("The present file is empty. Make sure that this is right.")
    return data


def _candidate(gate: Gate, path: Path, old: bytes | None, new_path: Path) -> None:
    new = hio.read_verified(new_path)
    gate.facts |= {"candidate_bytes": len(new), "candidate_sha256": hio.sha256_bytes(new)}
    if old == new:
        gate.stop("The new version is the same as the old one. There is nothing to write.")
    elif not new.strip() or (old and len(old) >= hio.SMALL_FILE_BYTES and len(new) * 2 < len(old)):
        gate.stop(f"The new version has {len(new):,} bytes, the old one {len(old or b''):,}. That usually comes from a failed read.")
    elif path.suffix.lower() == ".json":
        json.loads(new.decode("utf-8-sig"))
    elif path.suffix.lower() in {".ged", ".gedcom"}:
        _compare_trees(gate, old, new)


def _shortened_text(gate: Gate, path: Path, new_path: Path) -> None:
    """A text that became shorter should not say anything new."""
    try:
        old, new = sf.plain_text(path), sf.plain_text(new_path)
        added = [item["text"] for item in sf.compare(old, new)["new"]] if len(new) < 0.9 * len(old) else []
    except ValueError:  # no plain text, or no names and numbers in it
        return
    if added:
        gate.note(f"The new version is shorter, but it adds {hio.count(len(added), 'name, number or date', 'names, numbers and dates')}: {', '.join(added[:3])}{', …' if len(added) > 3 else ''}. "
                  f"If you only shortened the text, take them out. This shows all: archivist same-facts {hio.quoted(str(path))} {hio.quoted(str(new_path))}")


def _back_to_an_old_date(gate: Gate, old: gm.Tree, new: gm.Tree, steps: list[gu.StepBack]) -> None:
    """A date that the notes gave up should not come back without a person who looks at the page."""
    if not steps:
        return
    today = gm.day_of(date.today())
    facts = tr.Facts(new, today)
    facts.living.update(tr.Facts(old, today).living)
    asks, dead = [], []
    for step in steps:
        who = f"The {step.event} of {facts.show(*step.people) or step.owner}"
        children = old.families[step.owner].children if step.owner in old.families else ()
        if facts.living.keys() & {*step.people, *children}:
            asks.append(f"{who} goes back to a date that the notes gave up. Nothing about living people is printed, so read the notes in the tree.")
        else:
            asks.append(f"{who} goes back to {step.date}, but the notes gave this date up: {facts.quote(step.note)}")
            dead += step.people[:1]
    gate.facts["back_to_old_dates"] = asks
    gate.many(gate.ask, asks)
    gate.ask("Which page decides? If the old date is right after all, change the note too and name the page. Otherwise the next person changes the date again.")
    gate.next += _look_up(gate, facts, dead)


def _searches_with_the_old_name(gate: Gate, old: gm.Tree, new: gm.Tree) -> None:
    """When a name is corrected, the empty searches with the old name prove nothing any more."""
    corrected = es.corrected_names(old, new)
    if not corrected:
        return
    living = tr.Facts(new, gm.day_of(date.today())).living
    dead = {pid: names for pid, names in corrected.items() if pid not in living}
    found = es.looked_for_the_old_name(vl.VaultFiles(gate.vault).empty_searches(bool), dead, new)
    gate.many(gate.note, [
        f"An empty search looked for {corrected[pid][0]}. The new version calls {pid} {corrected[pid][1]}, so it proves nothing any more. Mark the line as open: {entry.shown()}"
        for entry, pid in found
    ])
    for entry, pid in found[:3]:
        code, years = vl.first_code(entry.text), vl.year_range(entry.text)
        if code and years:
            gate.next.append(f"archivist before search{_in_vault(gate)} --register {hio.quoted(code)} --years {_first_and_last(years)} --person {hio.quoted(corrected[pid][1])} "
                             f"--again {hio.quoted(f'The name is corrected. The earlier search looked for {corrected[pid][0]}.')}")


def _compare_trees(gate: Gate, old: bytes | None, new: bytes) -> None:
    if old is None:
        gate.many(gate.stop, [f"Fault in the new file: {text}" for text in gh.faults_in(gh.audit_structure(new))])
        return
    changes = gh.compare_trees(old, new)
    gate.facts["changes"] = {name: changes[name] for name in ("people", "families", "sources")}
    for kind in ("people", "families"):
        if lost := changes[f"{kind}_lost"]:
            told = gate.stop if len(lost) * 10 > changes[kind][0] else gate.ask
            told(f"In the new version {len(lost)} of {changes[kind][0]} {kind} missing: {', '.join(lost[:SHOWN_AT_MOST])}. A person must confirm that this is on purpose.")
    if lost := changes["sources_lost"]:
        gate.note(f"In the new version {len(lost)} of {changes['sources'][0]} sources missing: {', '.join(lost[:SHOWN_AT_MOST])}.")
    _lost_sources(gate, changes["facts_without_their_source"], "the new version")
    gate.many(gate.stop, [f"New fault: {text}" for text in changes["new_faults"]])
    gate.many(gate.stop, [f"New probable error: {text}" for text in changes["new_probable_errors"]])
    if gate.answer == STOP:
        _second_look(gate, changes["old_dates_on_namesakes"], changes["new_warnings"])
        return
    trees = gm.parse_tree(old), gm.parse_tree(new)
    steps = list(gu.steps_back(*trees))
    _second_look(gate, changes["old_dates_on_namesakes"], [text for text in changes["new_warnings"] if not _is_a_step_back(text, steps)])
    _back_to_an_old_date(gate, *trees, steps)
    _searches_with_the_old_name(gate, *trees)


def _is_a_step_back(warning: str, steps: list[gu.StepBack]) -> bool:
    """The date came back with this change, so `_back_to_an_old_date` asks about it."""
    return warning.startswith("given-up-date:") and any(step.owner in warning and step.date in warning for step in steps)


def _second_look(gate: Gate, old_dates: list[str], warnings: list[str]) -> None:
    """What the change leaves open: dates that a namesake still has, and warnings that were not there before."""
    gate.many(gate.ask, old_dates)
    if warnings:
        first = f", here are the first {NEW_WARNINGS_SHOWN}" if len(warnings) > NEW_WARNINGS_SHOWN else ""
        gate.ask(f"This change brings {hio.count(len(warnings), 'new warning')}{first}. Look at each one: did the change break something, "
                 "or did it show an older mistake? Correct it, or let a person accept it.")
        for text in warnings[:NEW_WARNINGS_SHOWN]:
            gate.ask(f"New warning, {text}")
    if len(old_dates) > SHOWN_AT_MOST or len(warnings) > NEW_WARNINGS_SHOWN:
        gate.next.append(f"archivist gedcom stage-b-preflight --before {hio.quoted(gate.given['file'])} --after {hio.quoted(gate.given['candidate'])}")
    if (old_dates or warnings) and gate.command() not in gate.next:
        gate.next.append(gate.command())


def _lost_sources(gate: Gate, facts: list[str], where: str) -> None:
    if not facts:
        return
    gate.facts["facts_without_their_source"] = facts[:LOST_SOURCES_LISTED]
    if len(facts) == 1:
        what = f"1 entry no longer names its source, so nobody can check it: {facts[0]}."
    else:
        what = f"{len(facts):,} entries no longer name their source ({gh.by_kind(facts)}), so nobody can check them. For example {'; '.join(facts[:3])}."
    if gate.step == "write":
        advice = "Copy the source from the old version. If you joined two cards, it stood on the one that is gone."
    else:
        advice = "A program that cleans titles often drops the whole source. Keep a clean one, such as archive, register and picture."
    listed = "" if len(facts) <= 3 else " The same command with --json lists them all." if len(facts) <= LOST_SOURCES_LISTED else f" The same command with --json lists the first {LOST_SOURCES_LISTED}."
    gate.ask(f"In {where} {what} {advice}{listed}", gate.command() + (" --json" if listed else ""))


# --------------------------------------------------------------------------------------
# before publish
# --------------------------------------------------------------------------------------

def _publish(gate: Gate) -> None:
    path = Path(gate.given["file"])
    if path.is_dir():
        gate.stop(f"{path} is a folder. Name one file. A person approves files one by one.")
        return
    raw = hio.read_verified(path)
    gate.facts |= {"bytes": len(raw), "sha256": hio.sha256_bytes(raw)}
    if not raw.strip():
        gate.stop("The file is empty.")
        return
    private = pt.read_private_patterns(gate.vault / pt.PRIVATE_PATTERNS_FILE)
    if private is None:
        gate.note(f"The vault has no {pt.PRIVATE_PATTERNS_FILE}, so nothing has looked for the nicknames, streets and e-mail addresses of your living relatives.")
    if is_tree := path.suffix.lower() in {".ged", ".gedcom"} or raw.lstrip(b"\xef\xbb\xbf \r\n").startswith(b"0 HEAD"):
        _publish_tree(gate, raw, private)
    else:
        text, warning = _as_text(raw)
        if text is None or raw.startswith(_NOT_PLAIN):
            gate.ask("This is not a plain text file, so no program has looked for private data in all of it. Look at it yourself: names, faces, addresses.")
        elif warning:
            gate.ask(f"{warning} So a name with accents can stand in it unseen. Save the file as UTF-8, and ask again.")
        texts = [("", text)] if text else []
        _internal_text(gate, texts, private)
        if at_home := _private_tree(gate):
            _living_names(gate, [("the file name", path.name), *texts], at_home, private)
        else:
            gate.note("Does this file speak of your family? Then name your own tree with --made-from, and the names of people who may be living are looked for.")
    _internal_text(gate, [("the file name", path.name)], private)
    gate.ask(
        f"Publishing needs a person. Show them the file {path.name} ({len(raw):,} bytes, SHA-256 {gate.facts['sha256'][:12]}...), the destination "
        f"{gate.given['to']}, and what changed since the last version. Wait for a clear yes for this file and this destination."
    )
    if gate.answer == ASK and is_tree:
        gate.next.append("After the yes: upload. Then export the tree from the website and compare it with this file:")
        gate.next.append(f"archivist readback {hio.quoted(gate.given['file'])} EXPORT")
    elif gate.answer == ASK:
        gate.next.append("After the yes: upload. Then open the page on the website and compare it with this file.")


# PDF and Word files: most of their text is packed, or its accents are written in another way.
_NOT_PLAIN = (b"%PDF", b"{\\rtf", b"PK\x03\x04")


def _as_text(raw: bytes) -> tuple[str | None, str]:
    """The text of a page, also when an old program saved it as Windows-1252 or UTF-16, and what may be wrong with it. No text for a picture and the like."""
    try:
        text, warnings = gm.decode_gedcom(raw)
    except UnicodeDecodeError:
        return None, ""
    return (None, "") if "\0" in text else (text, " ".join(warnings))


def _publish_tree(gate: Gate, raw: bytes, private: pt.PrivatePatterns | None) -> None:
    gate.many(gate.stop, [f"Fault in the file: {text}" for text in gh.faults_in(gh.audit_structure(raw))])
    text, warnings = gm.decode_gedcom(raw)
    if warnings:
        gate.ask(f"{' '.join(warnings)} A website can show wrong letters then. Save the file as UTF-8, and look at the accents.")
    records = list(gm.iter_records(text))
    tree, private_one = gm.parse_tree(raw), _private_tree(gate)
    facts = tr.Facts(tree, gm.day_of(date.today()))
    _internal_text(gate, _record_texts(records), private)
    for kind, places in gh.private_fields(records).items():
        gate.stop(f"Not for the public: {kind}, {hio.count(len(places), 'time')}. For example {'; '.join(places[:SHOWN_AT_MOST])}.")
    if authors := [(private_one or facts).quote(name) for record in records if record.tag == "SUBM" and (name := record.first("NAME").strip())]:
        gate.ask(f"The file names its author: {', '.join(authors)}. That may be a living person. Ask whether the name may be public.")
    if facts.living:
        some = ", ".join(list(facts.living)[:SHOWN_AT_MOST])
        gate.stop(f"{hio.count(len(facts.living), 'person', 'people')} may be living: {some}. Remove them, or find their death records.", f"archivist tree-check {hio.quoted(gate.given['file'])} --only maybe-living --limit 0")
    if private_one:
        people = [record for record in records if record.tag == "INDI"]
        names = {(f"{person.xref} {node.tag}", node.value) for person in people for node in person.lines() if node.tag in _NAMES}
        _living_names(gate, [("the file name", Path(gate.given["file"]).name), *(told for told in _record_texts(records) if told not in names)], private_one, private)
        _living_namesakes(gate, sorted(names), private_one)
        same = rb.same_people(private_one, facts)
        facts.same_day_elsewhere = pc.born_and_baptized_on_one_day(private_one, same)
    found = _not_accepted(gate, tc.run_tests(facts, tr.TESTS))
    if errors := sum(finding.level == "error" for finding in found):
        gate.ask(f"The tree has {hio.count(errors, 'probable error')}. Settle them first, or let a person accept them.", _tree_check(gate))
    _wrong_sex(gate, facts, [*dict.fromkeys(pid for finding in found if finding.test == "name-and-sex" for pid in finding.people)])
    _dates_to_settle(gate, facts, found)
    _titles(gate, tree, private_one or facts, private)
    _places(gate, [record for record in records if not facts.living.keys() & {record.xref, *(tree.families[record.xref].spouses if record.xref in tree.families else ())}], private_one or facts)
    _shown_here(gate, pc.notes_that_do_not_fit(facts), private_one or facts)
    gate.facts |= {"people": len(tree.people), "families": len(tree.families)}
    _facts_in_reports(gate, (private_one or facts).tree, gate.given.get("made_from") or gate.given["file"], own_numbers=private_one is None)
    if private_one:
        _lost_relatives(gate, pc.relatives_left_out(private_one, facts, same), facts)
        _lost_sources(gate, gh.facts_without_their_source(private_one.tree, tree), "this copy")
        _lost_doubts(gate, doubts.left_out(private_one, facts, same), facts, private_one)
        _given_up_dates(gate, gu.shown_in(private_one, facts, same), facts, private_one)
    else:
        gate.note("Is this a public copy of a private tree? Name that tree with --made-from. Then this check also looks in the notes for names of people who may be living and for dates that you have given up, and it counts the parents, sources and doubts that got lost on the way.")


def _not_accepted(gate: Gate, found: list[tr.Finding]) -> list[tr.Finding]:
    """Without the findings that a person has accepted. Living people are counted apart from this, so no list can hide them."""
    accepted = tc.read_exceptions(Path(file)) if (file := gate.given.get("ignore")) else {}
    left = [finding for finding in found if tc.finding_key(finding) not in accepted]
    if len(left) < len(found):
        gate.note(f"{hio.count(len(found) - len(left), 'finding is', 'findings are')} not counted here, because {file} says that a person has checked them.")
    return left


def _tree_check(gate: Gate, *options: str) -> str:
    ignored = f" --ignore {hio.quoted(file)}" if (file := gate.given.get("ignore")) else ""
    return " ".join([f"archivist tree-check {hio.quoted(gate.given['file'])}{ignored}", *options])


def _facts_in_reports(gate: Gate, tree: gm.Tree, name: str, own_numbers: bool) -> None:
    """What stands in the reports of the vault, but not in the tree: a new edition should not go out without it.

    `own_numbers`: nobody named the tree at home. A public copy has numbers of its own, so then a line counts only when the whole name fits its record.
    """
    folder = gate.vault / "stage_a"
    read = ne.read_reports([folder]) if folder.is_dir() else ne.Reports()
    command = f"archivist not-entered --gedcom {hio.quoted(name)}{vl.vault_option(gate.vault)}"
    gate.many(gate.note, [f"A report cannot be read, so nobody has compared it: {reason}" for reason in read.broken.values()])
    if not read.rows:
        gate.facts |= {"not_entered": [], "not_wanted": [], "disputed": []}
        gate.note(f"No report in {hio.quoted(str(folder))} has a filled table \"Facts for the tree\". So nobody has compared what your reports say with this file. "
                  f"Do they stand somewhere else? Then: archivist not-entered REPORT --gedcom {hio.quoted(name)}")
        return
    found = ne.compare(read.rows, tree)

    def sure(one: dict[str, Any]) -> bool:
        return one["way"] not in ("no record", "other name") and (not own_numbers or one["name_in_the_tree"] == "there" or one["record"] == "new")

    left = [ne.in_words(one) for key in ("does_not_fit", "not_entered") for one in found[key] if sure(one)]
    unwanted = [f"{ne.in_words(one)} ({one['state']})" for key in ("rejected_but_there", "entered_too_early") for one in found[key] if sure(one)]
    disputed = [f"{ne.in_words(one)} ({one['state']})" for one in found["disputed"] if sure(one)]
    gate.facts |= {"not_entered": left, "not_wanted": unwanted, "disputed": disputed}
    if left:
        gate.ask(f"{hio.count(len(left), 'fact')} from your reports {'is' if len(left) == 1 else 'are'} not in the tree, or {'differs' if len(left) == 1 else 'differ'} there. "
                 f"For example {'; '.join(left[:SHOWN_AT_MOST])}. Enter them before you publish, or let a person accept the gap.", command)
    if unwanted:
        gate.ask(f"{hio.count(len(unwanted), 'fact')} that your reports reject or still check {'stands' if len(unwanted) == 1 else 'stand'} in the tree. "
                 f"For example {'; '.join(unwanted[:SHOWN_AT_MOST])}. Settle them before you publish, or let a person accept them.", command)
    if disputed:
        gate.ask(f"Your reports disagree about these facts: {'; '.join(disputed[:SHOWN_AT_MOST])}{' ...' if len(disputed) > SHOWN_AT_MOST else ''}. Settle them before you publish, or let a person accept them.", command)
    strangers = sum(not sure(one) for key in ("does_not_fit", "not_entered", "disputed", "rejected_but_there", "entered_too_early") for one in found[key])
    if strangers:
        gate.note(f"{hio.count(strangers, 'line')} of your reports {'names' if strangers == 1 else 'name'} a record that is missing or somebody else here, or {'gives' if strangers == 1 else 'give'} no name. "
                  + ("Has this copy numbers of its own? Then name the tree at home with --made-from, and they can be compared." if own_numbers else f"See them with: {command}"))
    if unread := sum(len(found[key]) for key in ("unreadable", "unclear", "not_compared")):
        gate.note(f"{hio.count(unread, 'line')} of your reports could not be compared. See them with: {command}")


def _wrong_sex(gate: Gate, facts: tr.Facts, people: list[str]) -> None:
    gate.facts["name_and_sex"] = people
    if people:
        some = "; ".join(f"{facts.show(pid)} ({'man' if facts.tree.people[pid].sex == 'M' else 'woman'})" for pid in people[:SHOWN_AT_MOST])
        gate.ask(f"{hio.count(len(people), 'person has', 'people have')} a first name that in this tree nearly always belongs to the other sex. For example {some}. "
                 "A website shows such a father as the mother. Settle each one, or let a person accept it.",
                 _tree_check(gate, "--only name-and-sex --limit 0"))


def _dates_to_settle(gate: Gate, facts: tr.Facts, found: list[tr.Finding]) -> None:
    """Birthdays that may be the day of the baptism, and limits that could be closer or cannot be true."""
    copied = gate.facts["birthday_is_the_baptism"] = [f.people[0] for f in found if f.test == "birth-is-baptism" and f.level == "review"]
    if copied:
        gate.ask(f"{hio.count(len(copied), 'person has', 'people have')} birth and baptism on one day. In this tree the day after birth is rare for a baptism, and many children waited longer. "
                 "So many of these birthdays may be copies of the baptism. Only the acts show which. "
                 f"For example {'; '.join(facts.show(pid) for pid in copied[:SHOWN_AT_MOST])}. Settle them, or let a person accept them.", _tree_check(gate, "--limit 0 --only birth-is-baptism"))
    limits = [f for f in found if f.test == "loose-limit"]
    loose = gate.facts["limits_that_could_be_closer"] = [*dict.fromkeys(f.people[0] for f in limits if f.level == "advice")]
    torn = gate.facts["limits_that_cannot_be_true"] = [*dict.fromkeys(f.people[0] for f in limits if f.level == "review")]
    command = _tree_check(gate, "--limit 0 --only loose-limit")
    if torn:
        gate.ask(f"The dates of {hio.count(len(torn), 'person', 'people')} don't fit into one life. For example {'; '.join(facts.show(pid) for pid in torn[:SHOWN_AT_MOST])}. "
                 "One of the dates belongs to somebody else. Settle them, or let a person accept them.", command)
    if loose:
        gate.note(f"{hio.count(len(loose), 'person has', 'people have')} a \"before\" or \"after\" that another date in this tree makes closer. See them with: {command}")


def _places(gate: Gate, records: Iterable[gm.Node], at_home: tr.Facts) -> None:
    found = [f"{record.xref} {event.tag}: {at_home.quote(place)}" for record in records for event in record.kids if pt.remark_in_place(place := event.first("PLAC"))]
    gate.facts["remarks_in_places"] = found
    if found:
        gate.ask(f"{hio.count(len(found), 'place field says', 'place fields say')} more than the place. For example {'; '.join(found[:3])}. A website takes every word for a place. "
                 "One read the Portuguese \"mas\" (but) as Massachusetts. Keep only the place in the field, and put the remark into a note."
                 + (" The same command with --json lists them all." if len(found) > 3 else ""))


_NAMES = frozenset({"NAME", "GIVN", "SURN", "_MARNM", "_AKA"})


def _private_tree(gate: Gate) -> tr.Facts | None:
    """The tree at home, from which this copy or this text was made."""
    if not (path := gate.given.get("made_from")):
        return None
    tree = gm.load_tree(Path(path))
    if not tree.people:
        gate.stop(f"No people were found in {path}, so nobody was looked for. Is it a GEDCOM file, saved as UTF-8?")
    elif tree.warnings:
        gate.ask(f"{path} has faults, so people or names can be missing from this check. {' '.join(tree.warnings)}")
    return tr.Facts(tree, gm.day_of(date.today()))


def _living_names(gate: Gate, texts: Iterable[tuple[str, str]], at_home: tr.Facts, private: pt.PrivatePatterns | None) -> None:
    """Where the texts name somebody who may be living, by the record of that person at home. Never the name."""
    names, kinds = at_home.living_names, [defaultdict(list) for _ in range(3)]
    for where, text in texts:
        for hit in names.hits(text, private.allowed if private else ()):
            kinds[min(hit.doubts, 2)][hit.person].append(" ".join(where.split()) or f"line {hit.line}")
    sure, perhaps, hardly = kinds
    gate.facts |= {"names_of_living_people": sure, "perhaps_names_of_living_people": perhaps, "hardly_names_of_living_people": hardly}
    accept = f"Is it somebody else, or your own name that may be public? Then a person adds the words to allowed_patterns in {pt.PRIVATE_PATTERNS_FILE}."
    if sure:
        gate.stop(f"The text names {hio.count(len(sure), 'person', 'people')} who may be living, by the record number of {gate.given['made_from']}: {_places_of(sure)}. Take the names out, or find a death record. {accept}")
    if perhaps:
        gate.ask(f"These places may name somebody who is living, or a namesake of long ago: {_places_of(perhaps)}. Look at each one, and take out the name of a living person. {accept}")
    if hardly:
        gate.ask(f"Here the words hardly mean somebody who is living, because two things speak against it, such as an old year and a loose form: {_places_of(hardly)}. Look at them once. {accept}")
    if nameless := names.without_a_name:
        some = f"{', '.join(nameless[:SHOWN_AT_MOST])}{f' and {len(nameless) - SHOWN_AT_MOST} more' if len(nameless) > SHOWN_AT_MOST else ''}"
        gate.note(f"{hio.count(len(nameless), 'person', 'people')} who may be living {'has' if len(nameless) == 1 else 'have'} no first name and surname in {gate.given['made_from']}, so nothing was looked for: {some}.")
    if hidden := names.shared_with_the_dead:
        gate.note(f"{hio.count(hidden, 'person', 'people')} who may be living {'has' if hidden == 1 else 'have'} the first name and surname of somebody dead in {gate.given['made_from']}. "
                  "Where a text gives only these two words, this check says nothing. Look for them yourself.")


def _places_of(people: dict[str, list[str]]) -> str:
    some = [f"{pid} ({places[0]}{f' and {len(places) - 1} more' if len(places) > 1 else ''})" for pid, places in list(people.items())[:SHOWN_AT_MOST]]
    return "; ".join(some + [f"and {len(people) - len(some)} more. The same command with --json lists them all"] * (len(people) > len(some)))


def _living_namesakes(gate: Gate, names: Iterable[tuple[str, str]], at_home: tr.Facts) -> None:
    """Somebody in the copy has a name that only a person has who may be living."""
    found = {where.split()[0]: ", ".join(people) for where, name in names if (people := at_home.living_names.same_name(name))}
    gate.facts["names_like_living_people"] = found
    if found:
        some = "; ".join(f"{xref} ({people})" for xref, people in list(found.items())[:SHOWN_AT_MOST])
        gate.ask(f"{hio.count(len(found), 'person of this file has', 'people of this file have')} a name that {gate.given['made_from']} has only for somebody who may be living: {some}. "
                 "One person? Then find out that this person is dead, or leave the person out.")


def _shown_here(gate: Gate, found: dict[str, str], at_home: tr.Facts) -> None:
    found = {xref: at_home.quote(sentence) for xref, sentence in found.items()}
    gate.facts["notes_that_do_not_fit"] = found
    if found:
        some = "; ".join(f"{xref}: {sentence}" for xref, sentence in list(found.items())[:3])
        gate.ask(f"{hio.count(len(found), 'note says', 'notes say')} who is or isn't shown here, and this file shows something else. For example {some} "
                 "Write what this file shows. A note written for the private tree is often wrong in the copy."
                 + (" The same command with --json lists them all." if len(found) > 3 else ""))


def _lost_relatives(gate: Gate, lost: dict[str, dict[str, list[str]]], facts: tr.Facts) -> None:
    gate.facts["relatives_left_out"] = lost
    counts = [f"{hio.count(len(people), 'person has', 'people have')} lost {what}" for kind, what in (("parents", "their parents"), ("partners", "their husband or wife")) if (people := lost[kind])]
    if counts:
        some = "; ".join(f"{facts.show(pid)} ({kind}: {', '.join(names)})" for kind, people in lost.items() for pid, names in list(people.items())[:2])
        gate.ask(f"In this copy {' and '.join(counts)}, although the private tree names them. For example {some}. A program that leaves out everybody without a date also leaves out "
                 "parents whom a wedding act names. Add those who surely died long ago, or write down why they are missing. The same command with --json lists them all.", gate.command() + " --json")


def _lost_doubts(gate: Gate, lost: dict[str, str], facts: tr.Facts, at_home: tr.Facts) -> None:
    lost = {pid: at_home.quote(doubt) for pid, doubt in lost.items()}
    gate.facts["doubts_left_out"] = lost
    if lost:
        some = "; ".join(f"{facts.show(pid)}: {doubt}" for pid, doubt in list(lost.items())[:3])
        gate.ask(f"The private tree holds a doubt about {hio.count(len(lost), 'person', 'people')}, and this copy does not say so. For example {some} "
                 "Readers copy it as proved. Write the doubt into the public note, or take out the link or the date that it is about."
                 + (" The same command with --json lists them all." if len(lost) > 3 else ""))


def _given_up_dates(gate: Gate, shown: dict[str, gu.StepBack], facts: tr.Facts, at_home: tr.Facts) -> None:
    told = {pid: f"{step.event} {step.date}: {at_home.quote(step.note) if step.note else 'only an old date in the private tree, or on hold'}" for pid, step in shown.items()}
    gate.facts["given_up_dates"] = told
    if shown:
        some = "; ".join(f"{facts.show(pid)}, {text}" for pid, text in list(told.items())[:3])
        gate.ask(f"This copy shows {hio.count(len(shown), 'date')} that the private tree has given up. For example {some}{'' if some.endswith(chr(34)) else '.'} "
                 "If the private tree still uses the date, correct it there first, or put it on hold. Then make the copy again."
                 + (" The same command with --json lists them all." if len(shown) > 3 else ""))


def _record_texts(records: Iterable[gm.Node]) -> Iterable[tuple[str, str]]:
    """(place, text) for every value in a GEDCOM file that is not just a link to a record."""
    for record in records:
        for node in record.lines():
            if node.value.strip() and not re.fullmatch(r"@[^@\s]+@", node.value.strip()):
                yield f"{record.xref or record.tag} {node.tag}".strip(), node.value


def _internal_text(gate: Gate, texts: Iterable[tuple[str, str]], private: pt.PrivatePatterns | None) -> None:
    found: dict[str, list[str]] = defaultdict(list)
    cut: list[str] = []
    recent: list[str] = []
    for where, text in texts:
        recent += pt.births_since(text, date.today().year - tr.LIVING_YEARS, where=where)
        cut += pt.holes(text, where=where, patterns=private)
        for leak in pt.leaks(text, where=where, patterns=private):
            found[leak.kind].append(leak.shown)
    for kind, places in found.items():
        gate.stop(f"Not for the public: {kind}, {hio.count(len(places), 'time')}. For example {'; '.join(dict.fromkeys(places[:SHOWN_AT_MOST]))}.")
    if cut:
        gate.stop(f"A name was cut out of {hio.count(len(cut), 'sentence')}, and what is left says something wrong. For example {'; '.join(cut[:3])}.")
    if recent:
        gate.ask(f"The text speaks of {hio.count(len(recent), 'birth')} less than {tr.LIVING_YEARS} years ago: {'; '.join(recent[:SHOWN_AT_MOST])}. If nobody can show that the person is dead, take it out.")


def _titles(gate: Gate, tree: gm.Tree, at_home: tr.Facts, private: pt.PrivatePatterns | None) -> None:
    """Titles can hold names and private facts that no program recognizes. A person reads the list."""
    def shown(source: str, title: str) -> str:
        if pt.births_since(title, date.today().year - tr.LIVING_YEARS) or at_home.living_names.hits(title, private.allowed if private else ()):
            return f"the title of {source}, which may name somebody who is living"
        return f"the title of {source}, which holds something private" if any(pt.leaks(title, patterns=private)) else title

    records = {title: source for source, title in tree.titles.items() if title}
    titles = sorted(records)
    seen = gate.facts["source_titles"] = [shown(records[title], title) for title in titles]
    if not titles:
        return
    if target := gate.given.get("titles_out"):
        if Path(target).exists():
            gate.stop(f"{target} exists already. Name a new file for the list of titles.")
            return
        hio.write_text_atomic(Path(target), "\n".join(titles) + "\n")
        gate.ask(f"A person must read {hio.count(len(titles), 'source title')}: {target}. Titles can name living people.")
        return
    gate.ask(f"A person must read {hio.count(len(titles), 'source title')}, because titles can name living people. First ones: {'; '.join(t[:80] for t in seen[:3])}.",
             gate.command("titles_out"))


# --------------------------------------------------------------------------------------
# Running a step
# --------------------------------------------------------------------------------------

STEPS: dict[str, tuple[Callable[[Gate], None], str]] = {
    "search": (_search, "Has this register been searched before, is somebody at it now, and what do your reports already say about these people?"),
    "read": (_read, "Is this passage closed, by the hash of the picture and by the name of the page?"),
    "link": (_link, "Is the evidence enough to join these two people?"),
    "write": (_write, "Do you hold the lease, and is the file still the version that you read?"),
    "publish": (_publish, "Living people, internal text, source titles, and facts that wait in the reports of your vault (stage_a). Never answers GO."),
}
NEEDS_VAULT = ("search", "read", "write")


def missing_facts(step: str, given: dict[str, Any]) -> list[str]:
    missing = [name for name, fact in FACTS.items() if step in fact.needed and not given.get(name)]
    return missing + [pair[0] for pair in EITHER.get(step, ()) if not any(given.get(name) for name in pair)]


def _refuse_sample_text(gate: Gate) -> None:
    """Stop when an option holds only the sample text of a printed command. The next command shows it again, to be filled in."""
    again: dict[str, Any] = {}
    for name, value in gate.given.items():
        if FACTS[name].flag:
            continue
        texts = value if isinstance(value, list) else [value]
        problems = [sx.problem_with(name, text, gate.step in FACTS[name].needed) for text in texts]
        if any(problems):
            gate.many(gate.stop, [problem for problem in dict.fromkeys(problems) if problem])
            shown = [_sample_for(gate.step, name, text) if problem else text for text, problem in zip(texts, problems)]
            again[name] = shown if isinstance(value, list) else shown[0]
    if again:
        gate.next.append(gate.command(**again))


def _sample_for(step: str, name: str, text: str) -> str:
    """What the next command shows in place of a bad answer."""
    if sx.sample_in(name, text):
        return text
    if name == "evidence" and "=" in text:
        return f"{text.partition('=')[0]}=CITATION"
    sample = _EXAMPLES.get((step, name), FACTS[name].example)
    return sample[0] if isinstance(sample, list) else sample


def run(step: str, vault: Path, facts: dict[str, Any]) -> dict[str, Any]:
    """Answer GO, STOP or ASK for one step. A check that fails to run is a STOP, never a GO."""
    if step not in STEPS:
        raise ValueError(f"Unknown step {step!r}. Steps: {', '.join(STEPS)}.")
    given = {name: value for name, value in facts.items() if value not in (None, "", [], False)}
    if foreign := [name for name in given if name not in FACTS or step not in FACTS[name].steps]:
        raise ValueError(f"The step {step} does not use: {', '.join(foreign)}.")
    gate = Gate(step, vault, given)
    if paused := rt.pause_of(vault):
        gate.stop(paused, f"archivist task status{_in_vault(gate)}")
        return gate.result()
    if missing := missing_facts(step, given):
        gate.stop("Facts are missing. Do not guess them. Look them up or ask.", gate.command(*missing))
        for name in missing:
            gate.note(f"{_option(name)}: {FACTS[name].help}")
    else:
        _refuse_sample_text(gate)
    if gate.answer == STOP:
        return gate.result()
    if not vault.is_dir() and (step in NEEDS_VAULT or str(vault) != "vault"):  # a vault with a name was given, so its private list was meant
        gate.stop(f"There is no vault folder {vault}. Name it with --vault.")
    else:
        try:
            STEPS[step][0](gate)
        except Exception as exc:  # whatever went wrong, the answer must be STOP
            gate.stop(f"The check could not be finished, so the step is not safe: {hio.reason_of(exc)}")
    return gate.result()


def format_result(result: dict[str, Any]) -> str:
    lines = [f"{result['answer']}: before {result['step']}"]
    lines += [f"- {'' if reason['answer'] == 'note' else reason['answer'] + ': '}{reason['text']}" for reason in result["reasons"]]
    lines += ["Next:", *(f"  {command}" for command in result["next"])] if result["next"] else []
    lines += ["Rules for this step:", *(f"{number}. {rule}" for number, rule in enumerate(result["rules"], 1))]
    if any(command.startswith("archivist ") for command in result["next"]) and (hint := hio.how_to_call()):
        lines.append(hint)
    return "\n".join(lines)


def _parser() -> argparse.ArgumentParser:
    p = hio.Parser(prog="archivist before", description="Check a risky step first. Answers GO (exit 0), STOP (2) or ASK (3).")
    sub = p.add_subparsers(dest="step", required=True)
    for step, (_, purpose) in STEPS.items():
        one = sub.add_parser(step, help=purpose, description=purpose + " Add --vault FOLDER when the vault is not ./vault.")
        one.add_argument("--json", action="store_true", help="Print JSON.")
        for name, fact in FACTS.items():
            if step in fact.steps:
                options: dict[str, Any] = {"action": "store_true"} if fact.flag else {"metavar": fact.example} | ({"action": "append"} if fact.many else {})
                one.add_argument(_option(name), help=("Needed. " if step in fact.needed else "") + fact.help.replace("%", "%%"), **options)
    return p


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    vault, rest = hio.extract_vault_arg(argv)
    if "--json" in rest[:1]:
        rest = [*rest[1:], "--json"]
    args = vars(_parser().parse_args(rest))
    step, as_json = args.pop("step"), args.pop("json")
    result = run(step, Path(vault), args)
    print(json.dumps(result, indent=2, ensure_ascii=False) if as_json else format_result(result))
    return result["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
