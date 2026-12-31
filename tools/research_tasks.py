#!/usr/bin/env python3
"""Reservations (leases) for shared work: claim, checkpoint, release, and closing what a stopped session left behind.

A lease helps only when every session claims before it starts. A claim also shows earlier tasks on the same register or person.
It saves the key of the task beside the list, so nobody has to keep it: checkpoint, renew and release find it there.
What is put off stays in the list as an open end with the status "waiting": a result that still has to go into a file, and a planned run.
A file PAUSE in the vault stops new work: nobody can claim until the person who wrote it takes it away.
The lock files protect a vault on one computer, not a folder that is synced between computers.
Pure Python 3 standard library only.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import sys
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import book_parts as bp  # noqa: E402
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import sample_text as sx  # noqa: E402
import task_results as results  # noqa: E402
import vault_lookup as vl  # noqa: E402

LONGEST_LEASE_HOURS = 168
WRITE_WITHIN_HOURS = 24  # A result that waits longer is overdue. By then the file is mostly free again.
LATE_SECONDS = 60  # Nobody reads a page and writes a file in a minute. So the work was done before it was reserved.
PAUSE_FILES = ("PAUSE", "PAUSE.md", "PAUSE.txt")
KEY_FOLDER = ".task_keys"  # in the vault, because a restart empties the temporary folder
SHOWN_AT_MOST = 3  # of the earlier tasks. Nobody reads a longer list.
STOPS = ("same page", "same question")
_CLOSENESS = (*STOPS, "same book and same person", "same words", "perhaps in the same book now")
_NO_NAMES = frozenset("search read find check list look baptism baptisms wedding weddings marriage marriages burial burials birth births death deaths parents the who".split())
NOTHING_NAMED = "stage_a"  # The resource of a task that names none. It holds no part of the folder, so it only warns.
NOT_SAID = "general"  # The same for a task from the MCP server. It keeps nobody out, or only one agent at a time could work.
_WHOLE_BOOK = (
    "{} reserves the whole book: nobody else can read in it until you release it. "
    "Next time name only what you need: register:CODE:m0010-m0040 (pictures), register:CODE:f. 12v-15r (leaves) or register:CODE:1700-1710 (years)."
)


def _tasks_path(vault: Path) -> Path:
    return hio.require_vault(vault) / "tasks.json"


def _in_vault(vault: Path) -> str:
    """What a printed command needs so that it works on the same vault."""
    return vl.vault_option(vault)


def pause_of(vault: Path) -> str:
    """Why nobody may start new work now, or "". The file says who paused, why and until when. It counts as long as it is there."""
    file = next((path for name in PAUSE_FILES if (path := Path(vault) / name).is_file()), None)
    if file is None:
        return ""
    try:
        says = hio.read_verified(file).decode("utf-8-sig", "replace")
    except OSError:
        says = ""
    return (f"This vault is paused: {hio.clean_excerpt(says.strip(), 300, 'the file does not say by whom, why and until when')} ({file}). Start nothing new. "
            "For work that you have reserved, `archivist task checkpoint` and `archivist task release` still work. Leave the file there: only the person who wrote it takes it away.")


def load_tasks(vault: Path) -> dict[str, Any]:
    path = _tasks_path(vault)
    data = hio.read_records(path, "tasks", "task_id")
    if data is None:
        return {"schema_version": 1, "tasks": []}
    for task in data["tasks"]:
        if task.get("status") == "active" and not isinstance(task.get("expires_utc"), str):
            raise ValueError(f"The task {task['task_id']} in {path} has no end. Repair or restore the file before you go on.")
    return data


def is_expired(task: dict[str, Any], now: datetime | None = None) -> bool:
    if task.get("status") != "active":
        return False
    return (now or datetime.now(timezone.utc)) >= datetime.fromisoformat(task["expires_utc"].replace("Z", "+00:00"))


def is_live(task: dict[str, Any], now: datetime | None = None) -> bool:
    return task.get("status") == "active" and not is_expired(task, now)


def token_matches(task: dict[str, Any], token: str) -> bool:
    return hio.sha256_bytes(token.encode("utf-8")) == task.get("token_hash")


def _key_file(vault: Path, task_id: str) -> Path:
    return vault / KEY_FOLDER / f"{task_id}.key"


def _save_key(vault: Path, task_id: str, token: str) -> str:
    """The path of the file with the key, which only its owner can read. "" when it cannot be written."""
    file = _key_file(vault, task_id)
    try:
        file.parent.mkdir(mode=0o700, exist_ok=True)
        (file.parent / ".gitignore").write_text("*\n", encoding="utf-8")
        with os.fdopen(os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
            out.write(token + "\n")
    except OSError:
        return ""
    return str(file)


def _saved_key(file: Path) -> str:
    """"" when there is none, or when it belongs to another user of this computer."""
    try:
        return file.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _forget_key(vault: Path, task_id: str) -> None:
    with suppress(OSError):
        _key_file(vault, task_id).unlink()


def without_key(lease: dict[str, Any]) -> dict[str, Any]:
    """A new lease as it may be shown. The key stays in its file, so it does not end up in a log."""
    return {name: value for name, value in lease.items() if name != "token" or not lease["key_file"]}


def _one_name(resource: str) -> str:
    return resource.strip().strip("/").lower()


def _overlap(one: str, other: str) -> bool:
    """The same thing, or one is a part of the other: `remote:site` also covers `remote:site:tree1`, a book covers its pages."""
    if _one_name(one) == _one_name(other):
        return _one_name(one) != NOT_SAID
    return NOTHING_NAMED not in (_one_name(one), _one_name(other)) and bp.overlap(one, other)


def _refuse_held(tasks: list[dict[str, Any]], resources: list[str], now: datetime, but: str = "", owner: str = "", in_vault: str = "") -> None:
    """Raise when somebody else holds one of the resources, the whole it belongs to, or a part of it."""
    for t in tasks:
        if t["task_id"] == but or not is_live(t, now):
            continue
        if held := [r for r in t.get("resources", []) if any(_overlap(r, wanted) for wanted in resources)]:
            part = " Only this part of the book is taken. If you need other pages, name them in the same way." if bp.read_name(held[0]).parts else ""
            own = f" Is that your own task? Then go on with it. For more time:\n  archivist task renew {t['task_id']}{in_vault}" if t["owner"] == owner else ""
            raise PermissionError(f"{', '.join(held)} is held by {t['owner']} until {t['expires_utc']} (task {t['task_id']}). Take other work, or wait.{part}{own}")


def _names_in(text: str) -> set[str]:
    """Words that begin like a name, in their comparison form: Manoel and Manuel are one."""
    return {gm.fold_word(w) for w in re.findall(r"[^\W\d_]{2,}", text) if w[0].isupper() and (len(w) > 4 or not w.isupper())} - _NO_NAMES


def _is_repeated(question: str, books: list[str], task: dict[str, Any], their_books: list[str]) -> bool:
    """The same words and the same numbers. The next pages, other years or another book are another question, and a changed file may need the same work again."""
    theirs = task.get("question", "")
    numbers, their_numbers = ({n.lstrip("0") for n in re.findall(r"\d+", text)} for text in (question, theirs))
    return (task.get("outcome") not in {"changed", "rework"} and numbers == their_numbers and vl.same_words(question, theirs, 0.9)
            and (not books or not their_books or any(bp.overlap(a, b) for a in books for b in their_books)))


def earlier_work(tasks: list[dict[str, Any]], question: str, resources: list[str]) -> list[tuple[str, dict[str, Any]]]:
    """(what is the same, task) for tasks that did this or nearly this, the closest and then the newest first. Only STOPS need an answer."""
    wanted, names = " ".join([question, *resources]), _names_in(question)
    books = [r for r in resources if bp.read_name(r).is_book]
    found = []
    for t in tasks:
        if t.get("kind"):
            continue  # an open end, not a piece of research
        their_question, theirs = t.get("question", ""), t.get("resources") or ()
        their_books = [r for r in theirs if bp.read_name(r).is_book]
        shared = len(names & _names_in(their_question))
        if any(bp.same_page(a, b) for a in books for b in their_books):
            why = "same page"
        elif _is_repeated(question, books, t, their_books):
            why = "same question"
        elif shared > 1 and vl.share_a_code(wanted, " ".join([their_question, *theirs])):
            why = "same book and same person"
        elif vl.same_words(question, their_question):
            why = "same words"
        elif is_live(t) and not (books and their_books) and vl.share_a_code(wanted, " ".join([their_question, *theirs])):
            why = "perhaps in the same book now"
        else:
            continue
        found.append((_CLOSENESS.index(why), -shared, -len(found), why, t))
    return [(why, t) for *_, why, t in sorted(found, key=lambda row: row[:3])]


def about(task: dict[str, Any]) -> str:
    """A task in one line: who, how it ended, what was reserved, the question, and the result or the last note."""
    waiting = task.get("status") == "waiting"
    state = (f"active until {task['expires_utc']}" if is_live(task) else "ran out without a result" if is_expired(task) else
             f"no result yet, due {task['until_utc']}" if waiting else f"closed: {task.get('outcome') or task.get('status')}")
    held = f"; {hio.clean_excerpt(', '.join(task['resources']), 100)}" if task.get("resources") else ""
    notes = task.get("checkpoints") or [{}]
    last = " | ".join(str(notes[-1][key]) for key in ("coverage", "outcome", "next") if notes[-1].get(key))
    end = f" Result: {hio.clean_excerpt(task['result'], 160)}" if task.get("result") else f" Last note: {hio.clean_excerpt(last, 160)}" if last else ""
    file = f" Findings: {task['handoff']}" if task.get("handoff") else ""
    return f"{task['task_id']} of {task.get('owner') or '?'} ({state}{held}): {hio.clean_excerpt(task.get('question', ''), 120)}.{end}{file}"


def _claim_command(vault: Path, owner: str, question: str, resources: list[str], hours: float = 2.0) -> str:
    command = f"archivist task claim{_in_vault(vault)} --owner {shlex.quote(owner)} --question {shlex.quote(question)}"
    return command + "".join(f" --resource {shlex.quote(name)}" for name in resources) + (f" --hours {hours:g}" if hours != 2 else "")


def _link_to_earlier(data: dict[str, Any], found: list[tuple[str, dict[str, Any]]], command: str, after: str, new: str, unrelated: str, why: str) -> dict[str, Any]:
    """What the new task says about earlier work. Raises when the same page or question was worked on before and the claim does not mention it."""
    named, reason = (after, new) if after else (unrelated, why)
    if named and not any(t["task_id"] == named for t in data["tasks"]):
        raise KeyError(f"There is no task {named} in this list. Look at the last lines of the refusal again, or leave the option out.")
    stopping = [t["task_id"] for what, t in found if what in STOPS]
    if after and unrelated:
        wrong = "--after and --unrelated cannot stand together: either you go on from an earlier task, or it has nothing to do with yours."
    elif named and not results.is_reason(reason):
        wrong = f"{'--new' if after else '--why'} is missing or says too little, so the next reader cannot tell the two tasks apart."
    elif stopping and named not in stopping:
        wrong = "Somebody worked on this before:\n" + "\n".join(f"  {what}: {about(t)}" for what, t in found[:SHOWN_AT_MOST])
    else:
        return {"after": {"task_id": after, "new": new.strip()}} if after else {"unrelated": {"task_id": unrelated, "why": why.strip()}} if unrelated else {}
    task_id = named if named in stopping or not stopping else stopping[0]
    raise ValueError(
        f"Nothing is reserved yet. {wrong}\nRead it first, so that you do not repeat it. Then say what is new this time:\n  {command} --after {task_id} --new TEXT\n"
        f"If it has nothing to do with your question, say why:\n  {command} --unrelated {task_id} --why TEXT"
    )


def _in_hours(now: datetime, hours: float) -> str:
    if not 0 < hours <= LONGEST_LEASE_HOURS:
        raise ValueError(f"A lease lasts more than 0 and at most {LONGEST_LEASE_HOURS} hours, not {hours}.")
    return hio.utc_stamp(now + timedelta(hours=hours))


def claim_task(
    vault: Path,
    *,
    owner: str,
    question: str,
    resources: list[str],
    hours: float = 2.0,
    after: str = "",
    new: str = "",
    unrelated: str = "",
    why: str = "",
) -> dict[str, Any]:
    """Reserve work. `after` and `new` name an earlier task and what is new this time; `unrelated` and `why` one that only looks like this."""
    if not owner.strip() or not question.strip():
        raise ValueError("A lease needs an owner and a question.")
    path = _tasks_path(vault)
    if paused := pause_of(vault):
        raise PermissionError(f"{paused}\n  archivist task status{_in_vault(vault)}")
    now = datetime.now(timezone.utc)
    names = sorted({r.strip() for r in resources if r.strip()} or {NOTHING_NAMED})
    sx.refuse(owner=owner, question=question, resource=names)

    with hio.file_lock(path):
        data = load_tasks(vault)
        _refuse_held(data["tasks"], names, now, owner=owner.strip(), in_vault=_in_vault(vault))
        found = earlier_work(data["tasks"], question, names)
        link = _link_to_earlier(data, found, _claim_command(vault, owner.strip(), question.strip(), names, hours), after.strip(), new, unrelated.strip(), why)
        token = secrets.token_hex(12)
        task = {
            "task_id": _new_id(now),
            "owner": owner.strip(),
            "question": question.strip(),
            "resources": names,
            "token_hash": hio.sha256_bytes(token.encode("utf-8")),
            "status": "active",
            "claimed_utc": hio.utc_stamp(now),
            "expires_utc": _in_hours(now, hours),
            "checkpoints": [],
        } | link
        data["tasks"].append(task)
        hio.write_json_atomic(path, data)
        key_file = _save_key(path.parent, task["task_id"], token)
    warnings = [_WHOLE_BOOK.format(name) for name in names if bp.is_whole_book(name)]
    warnings += ["No resource was named, so this keeps nobody out of the same register or file. Name it in resources next time."] if names == [NOT_SAID] else []
    warnings += [f"Earlier work, {what}: {about(t)}" for what, t in found[:SHOWN_AT_MOST] if t["task_id"] not in (after.strip(), unrelated.strip())]
    close = f"archivist task release {task['task_id']}{_in_vault(vault)} --owner {shlex.quote(task['owner'])} --outcome OUTCOME --result TEXT"
    note = (
        f"The key of this task is saved in key_file, and the next commands find it there. When you stop, also when nothing was found: {close}" if key_file else
        f"The token is shown only once, because it could not be saved in {path.parent / KEY_FOLDER}. Save it in a file now. When you stop: {close} --token {token}"
    )
    waiting = [f"{t['file']} of {t['owner']} waits since {t['claimed_utc'][:10]} to go into {t['resources'][0]}. Enter it, and close your task with --entered {shlex.quote(t['file'])}."
               for t in _waits_for(data["tasks"], names)]
    return {"task": task, "token": token, "key_file": key_file, "note": note} | ({"waiting": waiting} if waiting else {}) | ({"warnings": warnings} if warnings else {})


def _new_id(now: datetime) -> str:
    return f"T-{now.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}"


def _open_end(kind: str, now: datetime, until: datetime, owner: str, question: str, resources: list[str], **more: str) -> dict[str, Any]:
    """An entry for what was put off. It has no key, so anybody can close it with `release`."""
    return {
        "task_id": _new_id(now), "kind": kind, "owner": owner, "question": question, "resources": resources, "status": "waiting",
        "claimed_utc": hio.utc_stamp(now), "until_utc": hio.utc_stamp(until), "checkpoints": [],
    } | more


def _waits_for(tasks: list[dict[str, Any]], names: list[str]) -> list[dict[str, Any]]:
    """Results that still have to go into one of these files. A file may be named with another folder in front."""
    def same_file(a: str, b: str) -> bool:
        return _overlap(a, b) or bool(Path(a).suffix) and Path(a).name.lower() == Path(b).name.lower()
    return [t for t in tasks if t.get("status") == "waiting" and t.get("kind") == "write" and any(same_file(r, name) for r in t["resources"] for name in names)]


def _moment(text: str) -> datetime:
    """A day, or a day and a time on the clock of this computer. A day counts until it ends."""
    try:
        moment = datetime.fromisoformat(text.strip())
    except ValueError:
        soon = date.today() + timedelta(days=3)
        raise ValueError(f"--by \"{text}\" cannot be read as a time. Write a day, or a day and a time: --by {soon} or --by \"{soon} 18:00\".") from None
    try:
        return (moment + timedelta(days=1, seconds=-1) if len(text.strip()) <= 10 else moment).astimezone(timezone.utc)
    except (OverflowError, ValueError):
        raise ValueError(f"--by {text} is no time that a calendar has.") from None


def expect_run(vault: Path, *, what: str, by: str, owner: str = "") -> dict[str, Any]:
    """Note a planned run. Without this nobody notices when it ends early and leaves no result."""
    if not results.is_reason(what):
        raise ValueError("Say what will run, and for which pages or files, so that others know what is missing. For example: Second reading of CNT14/3/7, images 1-22\n"
                         f"  archivist task expect TEXT{_in_vault(vault)} --by {shlex.quote(by)}")
    path, now, until = _tasks_path(vault), datetime.now(timezone.utc), _moment(by)
    if until <= now:
        raise ValueError(f"--by {by} is over already. Give the time when the result must be there:\n"
                         f"  archivist task expect {shlex.quote(what.strip())}{_in_vault(vault)} --by {date.today() + timedelta(days=3)}")
    entry = _open_end("run", now, until, owner.strip(), what.strip(), [])
    with hio.file_lock(path):
        data = load_tasks(vault)
        data["tasks"].append(entry)
        hio.write_json_atomic(path, data)
    return {"task": entry, "note": f"Give this line to the run, so that it closes the entry with its result: archivist task release {entry['task_id']}{_in_vault(vault)} --outcome OUTCOME --result TEXT"}


def _open_task(data: dict[str, Any], task_id: str) -> dict[str, Any]:
    """The task, if it can still change."""
    task = next((t for t in data["tasks"] if t["task_id"] == task_id), None)
    if task is None:
        raise KeyError(f"Unknown task_id: {task_id}")
    if task.get("status") != "active":
        raise ValueError(f"Task {task_id} is {task.get('status')}, not active. Reserve a new task for more work.")
    return task


def _own_task(vault: Path, data: dict[str, Any], task_id: str, token: str) -> dict[str, Any]:
    """The open task, for somebody who has its key: after --token, or in the file that `claim` wrote."""
    task = _open_task(data, task_id)
    file = _key_file(vault, task_id)
    saved = _saved_key(file)
    if token_matches(task, token.strip() or saved):
        return task
    if token.strip() and token_matches(task, saved):
        raise PermissionError(f"The token does not belong to {task_id}. Send the command again without --token: the key is saved in {file}.")
    wrong = f"The token does not belong to {task_id}" if token.strip() else f"No key of {task_id} is saved in {file.parent}. It may lie on another computer"
    wait = "" if is_expired(task) else f" wait until {task['expires_utc']}, then"
    raise PermissionError(
        f"{wrong}. Give the right one after --token. If it is lost,{wait} close the task without it:\n"
        f"  archivist task reconcile-expired {task_id}{_in_vault(vault)} --reconciler NAME --result TEXT"
    )


def _refuse_stranger(task: dict[str, Any], token: str, owner: str) -> None:
    """The key lies beside the list, so the ID alone would be enough to close a task that somebody else still works on."""
    name = str(task.get("owner"))
    if token.strip() or task.get("status") != "active" or (owner or os.environ.get("ARCHIVIST_OWNER", "")).strip().lower() == name.lower():
        return
    raise PermissionError(
        f"The task is still open. {task['task_id']} belongs to {name}. If that is you, send the same command again with --owner {shlex.quote(name)}. "
        f"If it is not, leave it open: {name} may be working on it. The reservation ends by itself at {task['expires_utc']}."
    )


def _open_end_or_own_task(vault: Path, data: dict[str, Any], task_id: str, token: str) -> dict[str, Any]:
    waiting = next((t for t in data["tasks"] if t["task_id"] == task_id and t.get("status") == "waiting"), None)
    return waiting or _own_task(vault, data, task_id, token)


def _renew(data: dict[str, Any], task: dict[str, Any], now: datetime, hours: float) -> None:
    """A lease that ran out can be renewed as long as nobody else has taken the work."""
    _refuse_held(data["tasks"], task.get("resources", []), now, but=task["task_id"])
    task["expires_utc"] = _in_hours(now, hours)


def renew_task(vault: Path, *, task_id: str, token: str = "", hours: float = 2.0) -> dict[str, Any]:
    path = _tasks_path(vault)
    with hio.file_lock(path):
        data = load_tasks(vault)
        t = _own_task(vault, data, task_id, token)
        _renew(data, t, datetime.now(timezone.utc), hours)
        hio.write_json_atomic(path, data)
        return t


def checkpoint_task(
    vault: Path,
    *,
    task_id: str,
    coverage: str,
    outcome: str,
    next_check: str,
    token: str = "",
    renew_hours: float = 0.0,
) -> dict[str, Any]:
    sx.refuse(coverage=coverage, outcome=outcome, next=next_check)
    path = _tasks_path(vault)
    now = datetime.now(timezone.utc)
    with hio.file_lock(path):
        data = load_tasks(vault)
        t = _own_task(vault, data, task_id, token)
        if renew_hours:
            _renew(data, t, now, renew_hours)
        t.setdefault("checkpoints", []).append({
            "at_utc": hio.utc_stamp(now),
            "coverage": coverage.strip(),
            "outcome": outcome.strip(),
            "next": next_check.strip(),
        })
        hio.write_json_atomic(path, data)
        return t


def _filled_file(vault: Path, name: str) -> Path | None:
    return next((p for p in (Path(vault) / name, Path(name)) if p.is_file() and p.stat().st_size > 0), None)


def _problem_with_file(vault: Path, handoff: str) -> str:
    """A hand-off to a missing or empty file loses the work without a trace. One that says "in progress" keeps others away."""
    if not handoff:
        return ""
    file = _filled_file(vault, handoff)
    if file is None:
        return f"The hand-off file {handoff} does not exist or is empty. Write it first, then send this again. If there is no file, leave out --handoff."
    if file.suffix.lower() not in {".md", ".txt", ""}:
        return ""
    lines = results.unfinished_lines(hio.read_verified(file).decode("utf-8-sig", "replace"))[:5]
    if not lines:
        return ""
    return (f"{handoff} looks unfinished, so others cannot tell whether somebody still works on it:\n" + "\n".join(f"  {line}" for line in lines)
            + "\nWrite there what came out, or delete the line. Then send this again.")


def _reserved_late(vault: Path, task: dict[str, Any], handoff: str, now: datetime) -> bool:
    """True when a task ends within a minute after its claim and its findings file is new."""
    if not handoff or not task.get("claimed_utc"):
        return False
    claimed = datetime.fromisoformat(task["claimed_utc"].replace("Z", "+00:00"))
    file = _filled_file(vault, handoff) if (now - claimed).total_seconds() <= LATE_SECONDS else None
    return file is not None and file.stat().st_mtime > (claimed - timedelta(hours=1)).timestamp()


def _problem_with_rest(vault: Path, tasks: list[dict[str, Any]], pending_write: str, into: str, entered: list[str]) -> str:
    """What is wrong with the files that still have to be entered, or were entered now."""
    if bool(pending_write) != bool(into):
        return "--pending-write and --into belong together: the file that waits, and the file where it belongs."
    if pending_write and not _filled_file(vault, pending_write):
        return f"The file {pending_write} does not exist or is empty, so nobody could enter it later. Write it first, then send this again."
    waiting = sorted({t["file"] for t in tasks if t.get("status") == "waiting" and t.get("kind") == "write"})
    if unknown := [name for name in entered if _one_name(name) not in map(_one_name, waiting)]:
        return f"No result waits in {', '.join(unknown)}. These wait: {', '.join(waiting) or 'none'}. Correct the name, or leave out --entered."
    return ""


def release_task(
    vault: Path,
    *,
    task_id: str,
    result: str,
    token: str = "",
    owner: str = "",
    handoff: str = "",
    outcome: str = "",
    pending_write: str = "",
    into: str = "",
    entered: list[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    """Close a task. A refusal prints the corrected command and leaves the task open, so nothing is lost.

    `pending_write` and `into` leave an open end for a result that could not be entered. `entered` closes such open ends.
    """
    result, outcome, given = result.strip(), outcome.strip().lower(), [name.strip() for name in entered]
    handoff, pending_write, into = handoff.strip(), pending_write.strip(), into.strip()
    path, now = _tasks_path(vault), datetime.now(timezone.utc)
    with hio.file_lock(path):
        data = load_tasks(vault)
        t = _open_end_or_own_task(vault, data, task_id, token)
        _refuse_stranger(t, token, owner)
        wrong, word, text = results.problem_with(outcome, result, t) or (
            _problem_with_file(vault, handoff) or _problem_with_rest(vault, data["tasks"], pending_write, into, given), outcome, result)
        if wrong:
            rest = (pending_write or "FILE", into or "FILE") if pending_write or into else ("", "")
            options = [("owner", owner.strip()), ("token", token.strip()), ("outcome", word), ("result", text), ("handoff", handoff), ("pending-write", rest[0]), ("into", rest[1])]
            options += [("entered", name) for name in given]
            raise ValueError(f"The task is still open. {wrong}\n  archivist task release {task_id}{_in_vault(vault)}"
                             + "".join(f" --{option} {shlex.quote(value)}" for option, value in options if value))
        t |= {"status": "completed", "completed_utc": hio.utc_stamp(now), "outcome": outcome, "result": result, "handoff": handoff}
        if outcome == "blocked":
            t["next_try"] = results.next_try(result)
        for other in data["tasks"]:
            if other.get("status") == "waiting" and _one_name(other.get("file", "")) in map(_one_name, given):
                other |= {"status": "completed", "completed_utc": hio.utc_stamp(now), "outcome": "changed", "result": f"Entered with {task_id}."}
        notes = []
        if t.get("kind") is None and _reserved_late(vault, t, handoff, now):
            t["reserved_late"] = True
            notes.append("Reserved late: this task ended within a minute after its claim, and its file is new. So nobody could see the work while it was done. "
                         "Next time reserve first, then open the page.")
        if pending_write:
            entry = _open_end("write", now, now + timedelta(hours=WRITE_WITHIN_HOURS), t["owner"], f"Enter {pending_write} into {into}", [into], file=pending_write, from_task=task_id)
            data["tasks"].append(entry)
            notes.append(f"{pending_write} still has to go into {into}. It stays in the list as {entry['task_id']}, and whoever reserves {into} is told.")
        hio.write_json_atomic(path, data)
        _forget_key(vault, task_id)
        return t | ({"note": " ".join(notes)} if notes else {})


def reconcile_expired(vault: Path, *, task_id: str, reconciler: str, result: str) -> dict[str, Any]:
    if not reconciler.strip() or not result.strip():
        raise ValueError("Give the name of the reconciler and what was found of the abandoned work.")
    sx.refuse(reconciler=reconciler, result=result)
    path = _tasks_path(vault)
    now = datetime.now(timezone.utc)
    with hio.file_lock(path):
        data = load_tasks(vault)
        t = _open_task(data, task_id)
        if not is_expired(t, now):
            raise PermissionError(f"Cannot reconcile live non-expired lease {task_id}; wait until {t['expires_utc']}.")
        t["status"] = "reconciled_expired"
        t["administrative_closure"] = {
            "original_owner": t["owner"],
            "reconciler": reconciler.strip(),
            "result": result.strip(),
            "closed_utc": hio.utc_stamp(now),
        }
        hio.write_json_atomic(path, data)
        _forget_key(vault, task_id)
        return t


def _open_ends(vault: Path, tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What was put off, the oldest first: planned runs, results to be entered, and blocked work that nobody took up again."""
    taken_up = {t["after"]["task_id"] for t in tasks if t.get("after")}
    rows = []
    for t in tasks:
        if t.get("status") == "waiting" and t["kind"] == "run":
            by, what, command = t["until_utc"], "planned run without a result", f"archivist task release {t['task_id']}{_in_vault(vault)} --outcome OUTCOME --result TEXT"
        elif t.get("status") == "waiting":
            by, what, command = t["until_utc"], "result that was not entered", _claim_command(vault, "NAME", t["question"], t["resources"])
        elif t.get("next_try") and t["task_id"] not in taken_up:
            by, what = t["next_try"], "blocked work to try again"
            command = f"{_claim_command(vault, 'NAME', t['question'], t.get('resources') or [NOTHING_NAMED])} --after {t['task_id']} --new TEXT"
        else:
            continue
        rows.append({"task_id": t["task_id"], "what": what, "by": by, "owner": t.get("owner"), "question": t["question"], "next": command})
    return sorted(rows, key=lambda row: row["by"])


def _tasks_of(tasks: list[dict[str, Any]], owner: str) -> list[dict[str, Any]]:
    return [t for t in tasks if not owner or str(t.get("owner", "")).strip().lower() == owner.strip().lower()]


def get_outcomes(vault: Path, owner: str = "") -> dict[str, Any]:
    """How the closed tasks ended, in the last week and in all."""
    closed = [t for t in _tasks_of(load_tasks(vault)["tasks"], owner) if t.get("status") == "completed"]
    week = hio.utc_stamp(datetime.now(timezone.utc) - timedelta(days=7))

    def count(tasks: list[dict[str, Any]]) -> dict[str, int]:
        words = [t.get("outcome") or "not given" for t in tasks]
        return {word: words.count(word) for word in (*results.OUTCOMES, "not given") if word in words}
    return {
        "last_7_days": count([t for t in closed if str(t.get("completed_utc", "")) >= week]), "all": count(closed),
        "reserved_late": sum(bool(t.get("reserved_late")) for t in closed),
    }


def get_status(vault: Path, owner: str = "") -> dict[str, Any]:
    """What is overdue comes first, because nobody else asks for it. With an owner, only the tasks of this owner."""
    data = load_tasks(vault)
    now = datetime.now(timezone.utc)
    mine = _tasks_of(data["tasks"], owner)
    shown = {t["task_id"] for t in mine}
    ends = [row for row in _open_ends(vault, data["tasks"]) if row["task_id"] in shown]
    overdue = [row for row in ends if row["by"] <= hio.utc_stamp(now)]
    active, expired, closed = [], [], 0
    for t in mine:
        row = {"task_id": t["task_id"], "owner": t.get("owner"), "question": t.get("question", ""), "resources": t.get("resources", [])}
        if is_live(t, now):
            active.append(row | {"expires_utc": t["expires_utc"]})
        elif t.get("status") == "active":
            expired.append(row | {"expired_utc": t["expires_utc"]})
        elif t.get("status") != "waiting":
            closed += 1
    paused = pause_of(vault)
    return ({"paused": paused} if paused else {}) | {"overdue": overdue, "active": active, "expired": expired, "waiting": ends[len(overdue):], "closed_count": closed}


_TOKEN = "Only when the key of the task is not saved in this vault."


def _build_parser() -> argparse.ArgumentParser:
    p = hio.Parser(prog="archivist task", description="Reserve work, note progress and close it (--vault PATH accepted anywhere).")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("claim")
    c.add_argument("--owner", required=True)
    c.add_argument("--question", required=True)
    c.add_argument("--resource", action="append", required=True)
    c.add_argument("--hours", type=float, default=2.0)
    c.add_argument("--after", default="", metavar="TASK", help="The earlier task that you go on from. Needed when it had the same page or the same question.")
    c.add_argument("--new", default="", metavar="TEXT", help="With --after: what is new this time.")
    c.add_argument("--unrelated", default="", metavar="TASK", help="An earlier task that only looks like yours.")
    c.add_argument("--why", default="", metavar="TEXT", help="With --unrelated: why it has nothing to do with your question.")

    n = sub.add_parser("renew", help="Keep the task for some more hours.")
    n.add_argument("task_id")
    n.add_argument("--hours", type=float, default=2.0)
    n.add_argument("--token", default="", help=_TOKEN)

    cp = sub.add_parser("checkpoint")
    cp.add_argument("task_id")
    cp.add_argument("--token", default="", help=_TOKEN)
    cp.add_argument("--coverage", required=True)
    cp.add_argument("--outcome", required=True)
    cp.add_argument("--next", required=True)
    cp.add_argument("--renew-hours", type=float, default=0.0)

    r = sub.add_parser("release")
    r.add_argument("task_id")
    r.add_argument("--token", default="", help=_TOKEN)
    r.add_argument("--owner", default="", metavar="NAME", help="Needed without --token: the name under which you reserved the task.")
    r.add_argument("--outcome", default="", metavar="|".join(results.OUTCOMES), help="Needed. What came out, in one word.")
    r.add_argument("--result", required=True, help="What came out, with book and page, the pages that you searched, or the day of the next try.")
    r.add_argument("--handoff", default="", help="The file with your findings.")
    r.add_argument("--pending-write", default="", metavar="FILE", help="A result that you could not enter now, for example because somebody holds the file.")
    r.add_argument("--into", default="", metavar="TARGET", help="With --pending-write: the file where it belongs.")
    r.add_argument("--entered", action="append", default=[], metavar="FILE", help="A waiting result that you have entered now. Give it once for each.")

    e = sub.add_parser("expect", help="Note a planned run and when its result must be there.")
    e.add_argument("what", help="What will run, and for which pages or files.")
    e.add_argument("--by", required=True, metavar="TIME", help="When the result must be there: a day such as 2027-06-30, or a day and a time: \"2027-06-30 18:00\".")
    e.add_argument("--owner", default="", help="Who runs it.")

    re_ = sub.add_parser("reconcile-expired")
    re_.add_argument("task_id")
    re_.add_argument("--reconciler", required=True)
    re_.add_argument("--result", required=True)

    s = sub.add_parser("status", help="What is overdue, reserved, abandoned and put off.")
    s.add_argument("--mine", nargs="?", const="", metavar="NAME", help="Only the tasks of this owner. Without a name: the one in ARCHIVIST_OWNER.")
    s.add_argument("--outcomes", action="store_true", help="Only how the closed tasks ended.")
    return p


def _owner_of(vault: Path, mine: str | None) -> str:
    """The owner after --mine, or "" when the option was not given."""
    if mine is None:
        return ""
    if name := mine.strip() or os.environ.get("ARCHIVIST_OWNER", "").strip():
        return name
    names = sorted({str(t.get("owner")) for t in load_tasks(vault)["tasks"] if t.get("status") in {"active", "waiting"}})
    raise ValueError(f"Whose tasks? Give the name that you use after --owner. Names with open tasks: {', '.join(names) or 'none'}.\n  archivist task status{_in_vault(vault)} --mine NAME")


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    vault_raw, clean_argv = hio.extract_vault_arg(argv)
    args = _build_parser().parse_args(clean_argv)
    vault = Path(vault_raw)
    if args.cmd == "claim":
        result = without_key(claim_task(
            vault, owner=args.owner, question=args.question, resources=args.resource, hours=args.hours, after=args.after, new=args.new, unrelated=args.unrelated, why=args.why,
        ))
    elif args.cmd == "renew":
        result = renew_task(vault, task_id=args.task_id, token=args.token, hours=args.hours)
    elif args.cmd == "checkpoint":
        result = checkpoint_task(
            vault, task_id=args.task_id, token=args.token, coverage=args.coverage, outcome=args.outcome,
            next_check=args.next, renew_hours=args.renew_hours,
        )
    elif args.cmd == "release":
        result = release_task(
            vault, task_id=args.task_id, token=args.token, owner=args.owner, outcome=args.outcome, result=args.result, handoff=args.handoff,
            pending_write=args.pending_write, into=args.into, entered=args.entered,
        )
    elif args.cmd == "expect":
        result = expect_run(vault, what=args.what, by=args.by, owner=args.owner)
    elif args.cmd == "reconcile-expired":
        result = reconcile_expired(vault, task_id=args.task_id, reconciler=args.reconciler, result=args.result)
    else:
        owner = _owner_of(vault, args.mine)
        result = get_outcomes(vault, owner) if args.outcomes else get_status(vault, owner)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
