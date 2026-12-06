#!/usr/bin/env python3
"""Multi-agent task leasing, checkpoints, and expired zombie-lease reconciliation.

Prevents parallel AI sessions from overwriting shared files or repeating crashed runs.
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


def _tasks_path(vault: Path) -> Path:
    return vault / "tasks.json"


def _load(vault: Path) -> dict[str, Any]:
    path = _tasks_path(vault)
    if not path.exists():
        return {"schema_version": 1, "tasks": []}
    data = hio.read_json(path, {})
    data.setdefault("tasks", [])
    return data


def _is_expired(task: dict[str, Any], now: datetime | None = None) -> bool:
    if task.get("status") != "active":
        return False
    cur = now or datetime.now(timezone.utc)
    exp = datetime.fromisoformat(task["expires_utc"].replace("Z", "+00:00"))
    return cur >= exp


def claim_task(
    vault: Path,
    *,
    owner: str,
    question: str,
    resources: list[str],
    hours: float = 2.0,
) -> dict[str, Any]:
    path = _tasks_path(vault)
    now = datetime.now(timezone.utc)
    res_set = set(resources or ["stage_a"])

    with hio.file_lock(path):
        data = _load(vault)
        for t in data["tasks"]:
            if t.get("status") == "active" and not _is_expired(t, now):
                overlap = res_set & set(t.get("resources", []))
                if overlap:
                    raise PermissionError(
                        f"Resource conflict on {sorted(overlap)}: active lease {t['task_id']} held by {t['owner']}"
                    )

        tid = f"T-{now.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}"
        token = secrets.token_hex(12)
        task = {
            "task_id": tid,
            "owner": owner,
            "question": question.strip(),
            "resources": sorted(res_set),
            "token_hash": hio.sha256_bytes(token.encode("utf-8")),
            "status": "active",
            "claimed_utc": hio.utc_stamp(now),
            "expires_utc": hio.utc_stamp(now + timedelta(hours=hours)),
            "checkpoints": [],
        }
        data["tasks"].append(task)
        hio.write_json_atomic(path, data)
        return {"task": task, "token": token}


def _verify_token(task: dict[str, Any], token: str) -> None:
    if hio.sha256_bytes(token.encode("utf-8")) != task.get("token_hash"):
        raise PermissionError("Invalid lease token for task")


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
        data = _load(vault)
        for t in data["tasks"]:
            if t["task_id"] == task_id:
                _verify_token(t, token)
                t.setdefault("checkpoints", []).append({
                    "at_utc": hio.utc_stamp(now),
                    "coverage": coverage.strip(),
                    "outcome": outcome.strip(),
                    "next": next_check.strip(),
                })
                if renew_hours > 0:
                    t["expires_utc"] = hio.utc_stamp(now + timedelta(hours=renew_hours))
                hio.write_json_atomic(path, data)
                return t
        raise KeyError(f"Unknown task_id: {task_id}")


def release_task(vault: Path, *, task_id: str, token: str, result: str, handoff: str = "") -> dict[str, Any]:
    path = _tasks_path(vault)
    with hio.file_lock(path):
        data = _load(vault)
        for t in data["tasks"]:
            if t["task_id"] == task_id:
                _verify_token(t, token)
                t["status"] = "completed"
                t["completed_utc"] = hio.utc_stamp()
                t["result"] = result.strip()
                t["handoff"] = handoff.strip()
                hio.write_json_atomic(path, data)
                return t
        raise KeyError(f"Unknown task_id: {task_id}")


def reconcile_expired(vault: Path, *, task_id: str, reconciler: str, result: str) -> dict[str, Any]:
    path = _tasks_path(vault)
    now = datetime.now(timezone.utc)
    with hio.file_lock(path):
        data = _load(vault)
        for t in data["tasks"]:
            if t["task_id"] == task_id:
                if t.get("status") != "active":
                    raise ValueError(f"Task {task_id} is {t.get('status')}, not active.")
                if not _is_expired(t, now):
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
        raise KeyError(f"Unknown task_id: {task_id}")


def get_status(vault: Path) -> dict[str, Any]:
    data = _load(vault)
    now = datetime.now(timezone.utc)
    active, expired, closed = [], [], 0
    for t in data["tasks"]:
        if t.get("status") == "active":
            if _is_expired(t, now):
                expired.append({"task_id": t["task_id"], "owner": t["owner"], "resources": t["resources"], "expired_utc": t["expires_utc"]})
            else:
                active.append({"task_id": t["task_id"], "owner": t["owner"], "resources": t["resources"], "expires_utc": t["expires_utc"]})
        else:
            closed += 1
    return {"active": active, "expired": expired, "closed_count": closed}


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Multi-agent bounded task lease registry (--vault PATH accepted anywhere)")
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


def main(argv: list[str] | None = None) -> int:
    vault_raw, clean_argv = hio.extract_vault_arg(argv)
    args = _build_parser().parse_args(clean_argv)
    vault = Path(vault_raw).resolve()
    if args.cmd == "claim":
        print(json.dumps(claim_task(vault, owner=args.owner, question=args.question, resources=args.resource, hours=args.hours), indent=2))
        return 0
    if args.cmd == "checkpoint":
        print(json.dumps(checkpoint_task(vault, task_id=args.task_id, token=args.token, coverage=args.coverage, outcome=args.outcome, next_check=args.next, renew_hours=args.renew_hours), indent=2))
        return 0
    if args.cmd == "release":
        print(json.dumps(release_task(vault, task_id=args.task_id, token=args.token, result=args.result, handoff=args.handoff), indent=2))
        return 0
    if args.cmd == "reconcile-expired":
        print(json.dumps(reconcile_expired(vault, task_id=args.task_id, reconciler=args.reconciler, result=args.result), indent=2))
        return 0
    if args.cmd == "status":
        print(json.dumps(get_status(vault), indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
