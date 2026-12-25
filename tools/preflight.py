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
from dataclasses import dataclass, field
from datetime import date
import json
from pathlib import Path
import re
import shlex
import sys
from typing import Any, Callable, Iterable

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_history as gh  # noqa: E402
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import lessons as ls  # noqa: E402
import paleographic_freeze as pf  # noqa: E402
import public_text as pt  # noqa: E402
import research_tasks as rt  # noqa: E402
import tree_check as tc  # noqa: E402
import tree_rules as tr  # noqa: E402
import vault_lookup as vl  # noqa: E402

GO, ASK, STOP = "GO", "ASK", "STOP"
EXIT_CODES = {GO: 0, STOP: 2, ASK: 3}
SHORTEST_REASON = 12
SHOWN_AT_MOST = 6
SMALL_PICTURE = 1000  # pixels on the longer side; below this a page cannot be searched
EMPTY_SHA256 = hio.sha256_bytes(b"")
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
    "years": Fact("First and last year you will search, for example 1700-1710.", ("search",), ("search",), "1700-1710"),
    "person": Fact("Somebody you look for (search), or one of the two people to link. Give it once for each person.", ("search", "link"), ("search", "link"), "NAME", many=True),
    "again": Fact("What is different this time. Needed when the register was searched before.", ("search",)),
    "image": Fact("The picture file that you will read.", ("read",), example="FILE"),
    "sha256": Fact("Hash of the picture, when the file itself is not here.", ("read",), example="HASH"),
    "page": Fact("Name of the page or picture: m0012, f. 24r, p. 387.", ("read",), ("read",), "m0012"),
    "model": Fact("The AI model that will read. Needed when a passage on this page is in dispute.", ("read",), example="MODEL"),
    "other_than": Fact("A passage on this page that you will not read. Give it once for each.", ("read",), example="PASSAGE", many=True),
    "relation": Fact(f"The first person is ... the second: {', '.join(RELATIONS)}.", ("link",), ("link",), "child-of"),
    "evidence": Fact("KIND=CITATION, once for each fact that agrees. act: the act that states the relation. Then what ties it to these two people: "
                     "parents, spouse, grandparents, siblings, hamlet, by-name, age, trade, signature. Hints only: godparents, index, tree, dna, name, date, place.",
                     ("link",), ("link",), "act=CITATION", many=True),
    "namesakes": Fact("Who else has these names, and why they are not meant.", ("link",), ("link",)),
    "against": Fact("What does not fit.", ("link",)),
    "gedcom": Fact("Tree file. With record IDs as --person it checks dates, present links and namesakes.", ("link",), example="FILE"),
    "file": Fact("The file that you will write or publish.", ("write", "publish"), ("write", "publish"), "FILE"),
    "expected_sha256": Fact("Hash of the version that you read.", ("write",), example="HASH"),
    "new": Fact("The file does not exist yet.", ("write",), flag=True),
    "task": Fact("ID of your lease on the file.", ("write",), ("write",), "TASK"),
    "owner": Fact("The name under which you hold the lease.", ("search", "write"), example="NAME"),
    "token": Fact("Token of the lease, instead of --owner.", ("write",), example="TOKEN"),
    "candidate": Fact("The new version, saved beside the old one. It is compared before you replace the file. Needed for a tree.", ("write",), example="FILE"),
    "to": Fact("Where the file will be published.", ("publish",), ("publish",), "SITE"),
    "titles_out": Fact("Write the source titles to this new file, for the person who approves.", ("publish",), example="FILE"),
}
_EXAMPLES = {("link", "person"): ["A", "B"], ("link", "evidence"): ["act=CITATION", "hamlet=CITATION"]}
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
        parts = ["archivist before", self.step] + (["--vault", shlex.quote(str(self.vault))] if str(self.vault) != "vault" else [])
        examples = {name: _EXAMPLES.get((self.step, name), FACTS[name].example) for name in missing}
        for name, value in {**self.given, **examples, **changed}.items():
            for one in value if isinstance(value, list) else [value]:
                parts.append(_option(name) if one is True else f"{_option(name)} {shlex.quote(str(one))}")
        return " ".join(parts)

    def result(self) -> dict[str, Any]:
        order = (STOP, ASK, "note")
        return {
            "step": self.step, "answer": self.answer, "exit_code": EXIT_CODES[self.answer],
            "reasons": sorted(self.reasons, key=lambda r: order.index(r["answer"])), "next": self.next,
            "rules": [item["rule"] for item in ls.for_step(self.step)["lessons"]], "facts": self.facts,
        }


def _in_vault(gate: Gate) -> str:
    return "" if str(gate.vault) == "vault" else f" --vault {shlex.quote(str(gate.vault))}"


# --------------------------------------------------------------------------------------
# before search
# --------------------------------------------------------------------------------------

def _names(text: str, person: str) -> bool:
    words = {gm.fold_word(w) for w in re.findall(r"[^\W\d_]+\.?", text)}
    return bool(gm.name_key(person).words) and set(gm.name_key(person).words) <= words


def _search(gate: Gate) -> None:
    code, years = gate.given["register"], vl.year_range(gate.given["years"])
    if not years:
        gate.stop("--years must hold the first and the last year, for example 1700-1710.")
        return
    files, register = vl.VaultFiles(gate.vault), vl.Register(code)
    if not files.negative_logs:
        gate.stop("This vault has no list of empty searches (Negative_Searches.md). Is it the right folder?", f"archivist init{_in_vault(gate)}")
        return
    for trap in hio.detect_archive_traps(code):
        (gate.stop if trap["certain"] else gate.note)(f"Known trap with this shelf code: {trap.get('detail', '')}")
    earlier = _empty_searches(gate, files, register, years) + _earlier_tasks(gate, register, years)
    reason = gate.given.get("again", "")
    if earlier and len(reason) >= SHORTEST_REASON:
        gate.many(gate.note, earlier)
        gate.facts["again"] = reason
    elif earlier:
        gate.many(gate.stop, earlier)
        gate.next.append(gate.command(again="WHAT IS DIFFERENT THIS TIME"))
    notes = files.mentions(register.named_in)
    gate.many(gate.note, [f"Read first: {entry.shown()}" for entry in notes.entries])
    if notes.files_left:
        gate.note(f"{notes.files_left} notes were not read (too large, not delivered or out of time). Look there with: archivist search \"{code}\".")
    if pictures := files.pictures(register):
        gate.note(f"Pictures of this register are already saved: {len(pictures)}, for example {pictures[0]}.")
    gate.note("An earlier \"nothing found\" is not proof. Look at its range, the size of the pictures and the names it was made for.")
    if gate.answer == GO:
        people = ", ".join(gate.given["person"])
        question = f"Search {code}, {years[0]}-{years[1]}, for {people}"
        owner = shlex.quote(gate.given.get("owner", "NAME"))
        gate.next += [
            f"archivist task claim{_in_vault(gate)} --owner {owner} --question {shlex.quote(question)} --resource {shlex.quote('register:' + code)}",
            f"At the end add this row to {files.negative_logs[0][1]}, also when you covered only a part: | {date.today()} | {code} | "
            f"{years[0]}-{years[1]}, pictures FIRST-LAST | HOW AND AT WHAT SIZE | RESULT, for {people} | WHAT IT DOES NOT RULE OUT |",
        ]


def _empty_searches(gate: Gate, files: vl.VaultFiles, register: vl.Register, years: tuple[int, int]) -> list[str]:
    out = []
    for entry in files.empty_searches(register.named_in):
        old = vl.year_range(entry.text)
        if old and (old[1] < years[0] or old[0] > years[1]):
            gate.note(f"Searched before, for other years: {entry.shown()}")
            continue
        yours = any(_names(entry.text, person) for person in gate.given["person"])
        out.append(f"Searched before{', for a person you look for' if yours else ''}: {entry.shown()}")
    return out


def _earlier_tasks(gate: Gate, register: vl.Register, years: tuple[int, int]) -> list[str]:
    """Stops when somebody searches this register now. Returns the finished and abandoned tasks."""
    out = []
    for task in rt.load_tasks(gate.vault)["tasks"]:
        steps = [str(value) for point in task.get("checkpoints", ()) for value in point.values()]
        text = " | ".join([task.get("question", ""), *task.get("resources", ()), *steps, task.get("result", ""), task.get("handoff", "")])
        if not register.named_in(text):
            continue
        about = f"{task['task_id']} of {task.get('owner', '?')}: {hio.clean_excerpt(text, 160)}"
        old = vl.year_range(text)
        if rt.is_live(task):
            if task.get("owner") != gate.given.get("owner"):
                gate.stop(f"Somebody works on this register now, until {task['expires_utc']}: {about}", f"archivist task status{_in_vault(gate)}")
        elif not (old and (old[1] < years[0] or old[0] > years[1])):
            out.append(("An earlier session stopped without a result: " if task.get("status") == "active" else "A finished task covers this register: ") + about)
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
        gate.stop("This vault has no list of readings (Paleographic_Freeze_Ledger.json). Is it the right folder?", f"archivist init{_in_vault(gate)}")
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
    if gate.answer == STOP and spans:
        gate.note("If you will read another passage of this page, run the command again and add --other-than for each passage named here.")
        if not register:
            gate.note("If this page is in another book, add --register CODE.")
    _earlier_readings(gate, register, page)
    if gate.answer == GO:
        _reading_commands(gate, sha)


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
            found.append((span, "the same picture"))
            continue
        names = [str(span.get("image_id", "")), Path(str(span.get("master_path", ""))).stem]
        loose = " ".join(str(span.get(k, "")) for k in ("span_id", "field_scope"))
        if not (any(vl.same_page(page, vl.page_names(name)) for name in names) or vl.same_page(page, vl.page_names(loose, bare=False))):
            continue
        about = " ".join([*names, loose, str(span.get("master_path", "")), str(span.get("source_id", ""))])
        if register and vl.register_codes(about) and not register.named_in(about):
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
            f"archivist paleo settle{_in_vault(gate)} --span-id {shlex.quote(name)} --anchor-class CLASS --reading TEXT --source-ref \"THE OTHER RECORD\"",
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
            f"archivist paleo unfreeze{_in_vault(gate)} --span-id {shlex.quote(name)} --gate better_capture --new-image-sha256 {sha} --word-px-before PIXELS --word-px-now PIXELS --justification \"WHERE IT COMES FROM\"",
        )
        return
    verdict = pf.check_preflight(gate.vault, span_id=name, image_sha256=sha, model_id=model)
    if verdict["eligible"]:
        gate.note(f"This passage is in dispute: {about}. You may read it once. Do not look at the earlier reading first.")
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
            gate.next.append(f"archivist crop crop{_in_vault(gate)} --master {shlex.quote(path.relative_to(vault).as_posix())} --bbox 0.1,0.2,0.9,0.4")
    gate.next.append(
        f"archivist paleo record-attempt{_in_vault(gate)} --span-id NAME-OF-THE-PASSAGE --source-id {shlex.quote(gate.given.get('register', 'CODE'))} "
        f"--image-id {shlex.quote(gate.given['page'])} --image-sha256 {sha} --model-id {shlex.quote(model or 'MODEL')} --reading TEXT --technique \"3x crop\" "
        "--confidence-level medium --confidence-rationale TEXT --could-also-be TEXT"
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
_NOTHING = re.compile(r"(?:none|nothing|no|nada|nenhum[a]?|n/?a|-)\W*", re.IGNORECASE)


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
            if _MODEL.search(plain):
                gate.stop(f"\"{item}\" cites an AI model. A model is not a source. Cite the page that it read.")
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
        gate.stop("--namesakes is too short. List everybody with these names, and say for each why another person is not meant.")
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
    "event-order", "died-as-child", "parent-age", "born-after-parent-death", "same-date-relatives", "marriage-age", "births-too-close",
    "births-too-far-apart", "exchanged-deaths", "remarried-too-early",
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
    gate.facts["people"] = facts.show(first, second)
    if relation == "child-of":
        _present_parents(gate, facts, first, second)
        _present_children(gate, facts, first, second, kinds)
    elif relation == "spouse-of":
        _present_spouses(gate, facts, first, second)
    _namesakes(gate, facts, ids)
    if relation == "same-as":
        if tr.close_kin(facts, first, second) or tr.outlived(facts, first, second) or not tr.may_be_one(facts, first, second):
            gate.stop(f"{facts.show(first, second)} cannot be one person: sex, dates, by-names or family links contradict it. If a date is wrong, correct it first.")
        return
    before = {tc.finding_key(f) for f in tc.run_tests(facts, _LINK_TESTS)}
    linked = gm.parse_tree(raw)
    couple = {"wives" if linked.people[p].sex == "F" else "husbands": [p] for p in ([second] if relation == "child-of" else ids)}
    linked.families["@NEW@"] = gm.Family("@NEW@", children=[first] if relation == "child-of" else [], **couple)
    for finding in tc.run_tests(tr.Facts(linked, today), _LINK_TESTS):
        if "@NEW@" in finding.families and tc.finding_key(finding) not in before:
            (gate.stop if finding.level == "error" else gate.ask)(f"With this link: {finding.message}")


def _marriages(facts: tr.Facts, pid: str) -> list[tuple[str, str]]:
    """(husband or wife, how to show the marriage) for every marriage of a person."""
    return [
        (other, f"{facts.show(other)} ({family.id}, {facts.wedding(family)})")
        for family in facts.marriages[pid] for other in family.spouses if other != pid and other in facts.tree.people
    ]


def _present_spouses(gate: Gate, facts: tr.Facts, first: str, second: str) -> None:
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
    if same := [c for c in children if tree.people[c].key.first == name and tr.may_be_one(facts, first, c) and not tr.outlived(facts, first, c)]:
        gate.ask(f"{facts.show(second)} has a child of this name already: {', '.join(_card(facts, c) for c in same)}. Is it the same person?")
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
    told = set(re.findall(r"\w+", gate.given["namesakes"].upper()))
    for pid in ids:
        key = facts.tree.people[pid].key
        others = [
            o.id for o in facts.tree.people.values()
            if key.usable and o.id not in ids and o.key.full == key.full and tr.may_be_one(facts, pid, o.id, years=30)
        ]
        if open_ids := [o for o in others if o.strip("@").upper() not in told]:
            gate.many(gate.stop, [f"Same name as {facts.show(pid)}, not mentioned in --namesakes: {_card(facts, o)}." for o in open_ids])
        gate.facts.setdefault("namesakes_in_tree", {})[pid] = others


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
    elif not gate.given.get("candidate") and path.suffix.lower() in {".ged", ".gedcom"} and old is not None:
        gate.stop("This is a tree, so do not edit it in place. Save the new version beside it and name it with --candidate. Then people, links and new errors are compared.",
                  gate.command("candidate"))
    if gate.answer == GO and gate.given.get("candidate") and old is not None:
        new = shlex.quote(gate.given["candidate"])
        if path.suffix.lower() in {".ged", ".gedcom"}:
            gate.next.append(f"archivist gedcom create-patch --before {shlex.quote(str(path))} --after {new} --out {shlex.quote(path.name + '.patch.gz')}")
        gate.next.append(f"Replace the file, read it back, and compare its hash with {gate.facts['candidate_sha256']}.")


def _lease(gate: Gate, path: Path) -> None:
    claim = f"archivist task claim{_in_vault(gate)} --owner NAME --question TEXT --resource {shlex.quote(path.name)}"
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
            gate.stop(f"{other.get('owner')} also holds a lease on this file: {other['task_id']}, until {other['expires_utc']}.")


def _covers(resource: str, path: Path) -> bool:
    """A lease names the file, its path, or a folder above it. `canonical` stands for the main tree."""
    name = resource.split(":", 1)[-1].strip().strip("/").lower()
    whole = path.resolve().as_posix().lower()
    if name == "canonical":
        return path.suffix.lower() in {".ged", ".gedcom"}
    return bool(name) and (name == path.stem.lower() or f"/{name}/" in f"{whole}/")


def _current_version(gate: Gate, path: Path) -> bytes | None:
    """The bytes on disk, compared with what the caller read. None for a new file."""
    if gate.given.get("new"):
        if path.exists():
            gate.stop(f"{path} exists already. Read it, then use --expected-sha256 instead of --new.")
        elif not path.parent.is_dir():
            gate.stop(f"The folder {path.parent} does not exist.")
        return None
    expected = gate.given["expected_sha256"].lower()
    if expected == EMPTY_SHA256:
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
    gate.many(gate.stop, [f"New fault: {text}" for text in changes["new_faults"]])
    gate.many(gate.stop, [f"New probable error: {text}" for text in changes["new_probable_errors"]])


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
        gate.note(f"The vault has no {pt.PRIVATE_PATTERNS_FILE}, so names of living relatives inside notes were not searched.")
    if path.suffix.lower() in {".ged", ".gedcom"} or raw.lstrip(b"\xef\xbb\xbf \r\n").startswith(b"0 HEAD"):
        _publish_tree(gate, raw, private)
    else:
        try:
            _internal_text(gate, [("", raw.decode("utf-8-sig"))], private)
        except UnicodeDecodeError:
            gate.ask("This is not a text file, so no program has looked for private data in it.")
    _internal_text(gate, [("file name", path.name)], private)
    gate.ask(
        f"Publishing needs a person. Show them the file {path.name} ({len(raw):,} bytes, SHA-256 {gate.facts['sha256'][:12]}...), the destination "
        f"{gate.given['to']}, and what changed since the last version. Wait for a clear yes for this file and this destination."
    )
    if gate.answer == ASK:
        gate.next.append("After the yes: upload, then export the published version again and compare it with this file.")


def _publish_tree(gate: Gate, raw: bytes, private: pt.PrivatePatterns | None) -> None:
    gate.many(gate.stop, [f"Fault in the file: {text}" for text in gh.faults_in(gh.audit_structure(raw))])
    records = list(gm.iter_records(gm.decode_gedcom(raw)[0]))
    _internal_text(gate, _record_texts(records), private)
    for kind, places in gh.private_fields(records).items():
        gate.stop(f"Not for the public: {kind}, {hio.count(len(places), 'time')}. For example {'; '.join(places[:SHOWN_AT_MOST])}.")
    if authors := [name for record in records if record.tag == "SUBM" and (name := record.first("NAME").strip())]:
        gate.ask(f"The file names its author: {', '.join(authors)}. That may be a living person. Ask whether the name may be public.")
    tree = gm.parse_tree(raw)
    facts = tr.Facts(tree, gm.day_of(date.today()))
    if facts.living:
        some = ", ".join(list(facts.living)[:SHOWN_AT_MOST])
        gate.stop(f"{hio.count(len(facts.living), 'person', 'people')} may be living: {some}. Remove them, or find their death records.", f"archivist tree-check {shlex.quote(gate.given['file'])} --only maybe-living --limit 0")
    errors = sum(finding.level == "error" for finding in tc.run_tests(facts, tr.TESTS))
    if errors:
        gate.ask(f"The tree has {hio.count(errors, 'probable error')}. Settle them first, or let a person accept them.", f"archivist tree-check {shlex.quote(gate.given['file'])}")
    _titles(gate, tree)
    gate.facts |= {"people": len(tree.people), "families": len(tree.families)}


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
        recent += [f"{where} ({year})".strip() for year in pt.births_since(text, date.today().year - tr.LIVING_YEARS)]
        for leak in pt.leaks(text, where=where, patterns=private):
            found[leak.kind].append(f"{where}: {leak.found}".strip(": "))
        cut += [f"{where}: \"{piece}\"".strip(": ") for piece in pt.holes(text) if not (private and private.allows(piece))]
    for kind, places in found.items():
        gate.stop(f"Not for the public: {kind}, {hio.count(len(places), 'time')}. For example {'; '.join(dict.fromkeys(places[:SHOWN_AT_MOST]))}.")
    if cut:
        gate.stop(f"A name was cut out of {hio.count(len(cut), 'sentence')}, and what is left says something wrong. For example {'; '.join(cut[:3])}.")
    if recent:
        gate.ask(f"The text speaks of {hio.count(len(recent), 'birth')} less than {tr.LIVING_YEARS} years ago: {'; '.join(recent[:SHOWN_AT_MOST])}. If nobody can show that the person is dead, take it out.")


def _titles(gate: Gate, tree: gm.Tree) -> None:
    """Titles can hold names and private facts that no program recognises. A person reads the list."""
    titles = sorted({title for title in tree.titles.values() if title})
    gate.facts["source_titles"] = titles
    if not titles:
        return
    if target := gate.given.get("titles_out"):
        if Path(target).exists():
            gate.stop(f"{target} exists already. Name a new file for the list of titles.")
            return
        hio.write_text_atomic(Path(target), "\n".join(titles) + "\n")
        gate.ask(f"A person must read {hio.count(len(titles), 'source title')}: {target}. Titles can name living people.")
        return
    gate.ask(f"A person must read {hio.count(len(titles), 'source title')}, because titles can name living people. First ones: {'; '.join(t[:80] for t in titles[:3])}.",
             gate.command("titles_out"))


# --------------------------------------------------------------------------------------
# Running a step
# --------------------------------------------------------------------------------------

STEPS: dict[str, tuple[Callable[[Gate], None], str]] = {
    "search": (_search, "Has this register been searched before, or is somebody at it now?"),
    "read": (_read, "Is this passage closed, by the hash of the picture and by the name of the page?"),
    "link": (_link, "Is the evidence enough to join these two people?"),
    "write": (_write, "Do you hold the lease, and is the file still the version that you read?"),
    "publish": (_publish, "Living people, internal text and source titles. Never answers GO."),
}
NEEDS_VAULT = ("search", "read", "write")


def missing_facts(step: str, given: dict[str, Any]) -> list[str]:
    missing = [name for name, fact in FACTS.items() if step in fact.needed and not given.get(name)]
    return missing + [pair[0] for pair in EITHER.get(step, ()) if not any(given.get(name) for name in pair)]


def run(step: str, vault: Path, facts: dict[str, Any]) -> dict[str, Any]:
    """Answer GO, STOP or ASK for one step. A check that fails to run is a STOP, never a GO."""
    if step not in STEPS:
        raise ValueError(f"Unknown step {step!r}. Steps: {', '.join(STEPS)}.")
    given = {name: value for name, value in facts.items() if value not in (None, "", [], False)}
    if foreign := [name for name in given if name not in FACTS or step not in FACTS[name].steps]:
        raise ValueError(f"The step {step} does not use: {', '.join(foreign)}.")
    gate = Gate(step, vault, given)
    if missing := missing_facts(step, given):
        gate.stop("Facts are missing. Do not guess them. Look them up or ask.", gate.command(*missing))
        for name in missing:
            gate.note(f"{_option(name)}: {FACTS[name].help}")
    elif step in NEEDS_VAULT and not vault.is_dir():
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
    p = argparse.ArgumentParser(prog="archivist before", description="Check a risky step first. Answers GO (exit 0), STOP (2) or ASK (3).")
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
