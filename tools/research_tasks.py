#!/usr/bin/env python3
"""Reservations (leases) for shared work: claim, checkpoint, release, and closing what a stopped session left behind.

A lease helps only when every session claims before it starts. A claim also shows earlier tasks on the same register or person.
The lock files protect a vault on one computer, not a folder that is synced between computers.
Pure Python 3 standard library only.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import secrets
import sys
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import harness_io as hio  # noqa: E402
import vault_lookup as vl  # noqa: E402

LONGEST_LEASE_HOURS = 168

def _tasks_path(vault: Path) -> Path:
    return hio.require_vault(vault) / "tasks.json"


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


def _one_name(resource: str) -> str:
    return resource.strip().strip("/").lower()


def _refuse_held(tasks: list[dict[str, Any]], resources: list[str], now: datetime, but: str = "") -> None:
    """Raise when somebody else holds one of the resources."""
    wanted = {_one_name(r) for r in resources}
    for t in tasks:
        held = [r for r in t.get("resources", []) if _one_name(r) in wanted]
        if held and t["task_id"] != but and is_live(t, now):
            raise PermissionError(f"{', '.join(held)} is held by {t['owner']} until {t['expires_utc']} (task {t['task_id']}). Take other work, or wait.")


def _similar(tasks: list[dict[str, Any]], question: str, resources: list[str]) -> list[str]:
    """Tasks about the same register, the same question or the same folder under another name. They do not block, they warn."""
    out = []
    wanted = " ".join([question, *resources])
    for t in tasks:
        theirs = " ".join([t.get("question", ""), *t.get("resources", ())])
        inside = any(f"{_one_name(a)}/".startswith(f"{_one_name(b)}/") or f"{_one_name(b)}/".startswith(f"{_one_name(a)}/") for a in resources for b in t.get("resources", ()))
        if vl.share_a_code(wanted, theirs) or vl.same_words(question, t.get("question", "")) or inside and is_live(t):
            state = f"active until {t['expires_utc']}" if is_live(t) else "ran out without a result" if is_expired(t) else str(t.get("status"))
            done = f" Result: {hio.clean_excerpt(t['result'], 120)}" if t.get("result") else ""
            out.append(f"{t['task_id']} of {t.get('owner')} ({state}) looks similar: {hio.clean_excerpt(t.get('question', ''), 120)}.{done}")
    return out[-5:]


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
) -> dict[str, Any]:
    if not owner.strip() or not question.strip():
        raise ValueError("A lease needs an owner and a question.")
    path = _tasks_path(vault)
    now = datetime.now(timezone.utc)
    names = sorted({r.strip() for r in resources if r.strip()} or {"stage_a"})

    with hio.file_lock(path):
        data = load_tasks(vault)
        _refuse_held(data["tasks"], names, now)
        similar = _similar(data["tasks"], question, names)
        token = secrets.token_hex(12)
        task = {
            "task_id": f"T-{now.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}",
            "owner": owner.strip(),
            "question": question.strip(),
            "resources": names,
            "token_hash": hio.sha256_bytes(token.encode("utf-8")),
            "status": "active",
            "claimed_utc": hio.utc_stamp(now),
            "expires_utc": _in_hours(now, hours),
            "checkpoints": [],
        }
        data["tasks"].append(task)
        hio.write_json_atomic(path, data)
    result = {"task": task, "token": token, "note": "The token is shown only once. Save it in a file now; you need it to close the task."}
    return result | ({"warnings": similar} if similar else {})


def _open_task(data: dict[str, Any], task_id: str, token: str | None = None) -> dict[str, Any]:
    """The task, if it can still change."""
    task = next((t for t in data["tasks"] if t["task_id"] == task_id), None)
    if task is None:
        raise KeyError(f"Unknown task_id: {task_id}")
    if token is not None and not token_matches(task, token):
        raise PermissionError(f"The token does not belong to {task_id}.")
    if task.get("status") != "active":
        raise ValueError(f"Task {task_id} is {task.get('status')}, not active. Reserve a new task for more work.")
    return task


def checkpoint_task(
    vault: Path,
    *,
    task_id: str,
    token: str,
    coverage: str,
    outcome: str,
    next_check: str,
    renew_hours: float = 0.0,
) -> dict[str, Any]:
    path = _tasks_path(vault)
    now = datetime.now(timezone.utc)
    with hio.file_lock(path):
        data = load_tasks(vault)
        t = _open_task(data, task_id, token)
        if renew_hours:
            _refuse_held(data["tasks"], t.get("resources", []), now, but=task_id)
            t["expires_utc"] = _in_hours(now, renew_hours)
        t.setdefault("checkpoints", []).append({
            "at_utc": hio.utc_stamp(now),
            "coverage": coverage.strip(),
            "outcome": outcome.strip(),
            "next": next_check.strip(),
        })
        hio.write_json_atomic(path, data)
        return t


def _require_handoff(vault: Path, handoff: str) -> None:
    """A hand-off that names a missing or empty file loses the work without a trace."""
    places = [Path(vault) / handoff, Path(handoff)]
    if handoff and not any(p.is_file() and p.stat().st_size > 0 for p in places):
        raise ValueError(f"The hand-off file {handoff} does not exist or is empty. Write it first, or put the outcome in the result and name no file.")


def release_task(vault: Path, *, task_id: str, token: str, result: str, handoff: str = "") -> dict[str, Any]:
    if not result.strip():
        raise ValueError("Say what came out, also when nothing was found: where you looked, for whom, and what is still open.")
    _require_handoff(vault, handoff.strip())
    path = _tasks_path(vault)
    with hio.file_lock(path):
        data = load_tasks(vault)
        t = _open_task(data, task_id, token)
        t["status"] = "completed"
        t["completed_utc"] = hio.utc_stamp()
        t["result"] = result.strip()
        t["handoff"] = handoff.strip()
        hio.write_json_atomic(path, data)
        return t


def reconcile_expired(vault: Path, *, task_id: str, reconciler: str, result: str) -> dict[str, Any]:
    if not reconciler.strip() or not result.strip():
        raise ValueError("Give the name of the reconciler and what was found of the abandoned work.")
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
        return t


def get_status(vault: Path) -> dict[str, Any]:
    data = load_tasks(vault)
    now = datetime.now(timezone.utc)
    active, expired, closed = [], [], 0
    for t in data["tasks"]:
        row = {"task_id": t["task_id"], "owner": t.get("owner"), "question": t.get("question", ""), "resources": t.get("resources", [])}
        if is_live(t, now):
            active.append(row | {"expires_utc": t["expires_utc"]})
        elif t.get("status") == "active":
            expired.append(row | {"expired_utc": t["expires_utc"]})
        else:
            closed += 1
    return {"active": active, "expired": expired, "closed_count": closed}


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="archivist task", description="Reserve work, note progress and close it (--vault PATH accepted anywhere).")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("claim")
    c.add_argument("--owner", required=True)
    c.add_argument("--question", required=True)
    c.add_argument("--resource", action="append", required=True)
    c.add_argument("--hours", type=float, default=2.0)

    cp = sub.add_parser("checkpoint")
    cp.add_argument("task_id")
    cp.add_argument("--token", required=True)
    cp.add_argument("--coverage", required=True)
    cp.add_argument("--outcome", required=True)
    cp.add_argument("--next", required=True)
    cp.add_argument("--renew-hours", type=float, default=0.0)

    r = sub.add_parser("release")
    r.add_argument("task_id")
    r.add_argument("--token", required=True)
    r.add_argument("--result", required=True)
    r.add_argument("--handoff", default="")

    re_ = sub.add_parser("reconcile-expired")
    re_.add_argument("task_id")
    re_.add_argument("--reconciler", required=True)
    re_.add_argument("--result", required=True)

    sub.add_parser("status")
    return p


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    vault_raw, clean_argv = hio.extract_vault_arg(argv)
    args = _build_parser().parse_args(clean_argv)
    vault = Path(vault_raw).resolve()
    if args.cmd == "claim":
        result = claim_task(vault, owner=args.owner, question=args.question, resources=args.resource, hours=args.hours)
    elif args.cmd == "checkpoint":
        result = checkpoint_task(
            vault, task_id=args.task_id, token=args.token, coverage=args.coverage, outcome=args.outcome,
            next_check=args.next, renew_hours=args.renew_hours,
        )
    elif args.cmd == "release":
        result = release_task(vault, task_id=args.task_id, token=args.token, result=args.result, handoff=args.handoff)
    elif args.cmd == "reconcile-expired":
        result = reconcile_expired(vault, task_id=args.task_id, reconciler=args.reconciler, result=args.result)
    else:
        result = get_status(vault)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
