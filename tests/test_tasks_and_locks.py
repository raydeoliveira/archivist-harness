"""Tests for leases and file locks. All names are invented."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import harness_io as hio  # noqa: E402
import init_vault as iv  # noqa: E402
import research_tasks as rt  # noqa: E402


class TaskCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.vault = Path(folder.name) / "vault"
        iv.initialize_vault(self.vault)

    def claim(self, owner: str = "ana", question: str = "Baptisms of the mill", resource: str = "stage_a/mill", **more) -> dict:
        return rt.claim_task(self.vault, owner=owner, question=question, resources=[resource], **more)

    def run_tool(self, *argv: str, vault: Path | None = None) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = rt.main([*argv, "--vault", str(vault or self.vault)])
        return code, out.getvalue()

    def age(self, task_id: str) -> None:
        """Let a lease run out."""
        data = rt.load_tasks(self.vault)
        for task in data["tasks"]:
            if task["task_id"] == task_id:
                task["expires_utc"] = hio.utc_stamp(datetime.now(timezone.utc) - timedelta(minutes=1))
        hio.write_json_atomic(self.vault / "tasks.json", data)


class LeaseTests(TaskCase):
    def test_a_wrong_vault_is_an_error_and_not_an_empty_list(self) -> None:
        code, text = self.run_tool("status", vault=self.vault / "nowhere")
        self.assertEqual(code, 2)
        self.assertIn("There is no vault folder", text)

    def test_a_refusal_is_one_sentence_with_the_owner_and_the_time(self) -> None:
        first = self.claim(resource="tree.ged")["task"]
        code, text = self.run_tool("claim", "--owner", "rui", "--question", "Weddings", "--resource", "Tree.ged/")
        self.assertEqual(code, 2)
        self.assertEqual(len(text.splitlines()), 1)
        self.assertIn(f"tree.ged is held by ana until {first['expires_utc']}", text)
        self.assertEqual(len(rt.load_tasks(self.vault)["tasks"]), 1)

    def test_similar_work_under_another_name_gives_a_warning(self) -> None:
        for first, second in (
            (("Sweep of 177 villages", "stage_a"), ("Sweep of 177 villages", "stage_a/sweep")),
            (("Weddings in CNT14/3", "x"), ("Who married the miller?", "register:CNT14/003")),
            (("Find the parents of Rosa", "p"), ("find the parents of rosa", "q")),
        ):
            with self.subTest(second[0]):
                one = self.claim("ana", *first)
                two = self.claim("rui", *second)
                self.assertIn(one["task"]["task_id"], " ".join(two["warnings"]))
                for lease in (one, two):
                    rt.release_task(self.vault, task_id=lease["task"]["task_id"], token=lease["token"], result="Read all of it, nothing found.")
        self.assertNotIn("warnings", self.claim("eva", "Godparents of the baker", "stage_a/baker"))

    def test_a_finished_task_is_named_with_its_result(self) -> None:
        one = self.claim(question="Weddings in CNT14/3")
        rt.release_task(self.vault, task_id=one["task"]["task_id"], token=one["token"], result="Pictures 1-80 read, no Papoila.")
        self.assertIn("Pictures 1-80 read", self.claim("rui", "Weddings in CNT14/3", "stage_a/new")["warnings"][0])

    def test_closing_needs_a_result_and_a_hand_off_file_that_exists(self) -> None:
        lease = self.claim()
        close = {"task_id": lease["task"]["task_id"], "token": lease["token"]}
        with self.assertRaisesRegex(ValueError, "Say what came out"):
            rt.release_task(self.vault, **close, result=" ")
        with self.assertRaisesRegex(ValueError, "does not exist or is empty"):
            rt.release_task(self.vault, **close, result="Done", handoff="stage_a/mill.md")
        (self.vault / "stage_a" / "mill.md").write_text("Found: ...", encoding="utf-8")
        done = rt.release_task(self.vault, **close, result="Done", handoff="stage_a/mill.md")
        self.assertEqual(done["status"], "completed")
        with self.assertRaisesRegex(ValueError, "not active"):
            rt.checkpoint_task(self.vault, **close, coverage="x", outcome="y", next_check="z")

    def test_length_and_renewal_of_a_lease(self) -> None:
        for hours in (0, -1, 1000):
            with self.subTest(hours), self.assertRaisesRegex(ValueError, "A lease lasts"):
                self.claim(hours=hours)
        lease = self.claim()
        self.age(lease["task"]["task_id"])
        self.claim("rui")
        with self.assertRaisesRegex(PermissionError, "held by rui"):
            rt.checkpoint_task(
                self.vault, task_id=lease["task"]["task_id"], token=lease["token"], coverage="x", outcome="y", next_check="z", renew_hours=2,
            )

    def test_only_a_lease_that_ran_out_can_be_closed_by_somebody_else(self) -> None:
        lease = self.claim()["task"]
        with self.assertRaisesRegex(PermissionError, "Cannot reconcile live"):
            rt.reconcile_expired(self.vault, task_id=lease["task_id"], reconciler="rui", result="x")
        self.age(lease["task_id"])
        status = rt.get_status(self.vault)
        self.assertEqual((len(status["active"]), len(status["expired"])), (0, 1))
        self.assertEqual(rt.reconcile_expired(self.vault, task_id=lease["task_id"], reconciler="rui", result="Nothing on disk")["status"], "reconciled_expired")

    def test_a_damaged_task_list_is_an_error(self) -> None:
        for damaged in ("[]", "{}", '{"tasks": [{"owner": "ana"}]}', '{"tasks": [{"task_id": "T-1", "status": "active"}]}'):
            (self.vault / "tasks.json").write_text(damaged, encoding="utf-8")
            code, text = self.run_tool("status")
            self.assertEqual(code, 2)
            self.assertRegex(text, r"^NOT DONE: .*tasks\.json.*[Rr]epair or restore")


class LockTests(TaskCase):
    def write_lock(self, pid: int, *, host: str = "", minutes_old: int = 60) -> Path:
        lock = Path(f"{self.vault / 'tasks.json'}.lock")
        lock.write_text(json.dumps({"pid": pid, "tid": 1, "host": host or socket.gethostname()}), encoding="utf-8")
        then = time.time() - minutes_old * 60
        os.utime(lock, (then, then))
        return lock

    def test_a_lock_is_never_taken_from_a_program_that_still_runs(self) -> None:
        running = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
        try:
            lock = self.write_lock(running.pid)
            with self.assertRaisesRegex(TimeoutError, "Another program is writing"), hio.file_lock(self.vault / "tasks.json", timeout=0.3):
                self.fail("the lock was taken")
        finally:
            running.communicate(b"\n")
        with hio.file_lock(self.vault / "tasks.json", timeout=0.3):
            self.assertNotEqual(json.loads(lock.read_text(encoding="utf-8"))["pid"], running.pid)
        self.assertFalse(lock.exists())

    def test_a_lock_of_another_computer_ends_with_its_age(self) -> None:
        self.write_lock(1, host="another-computer", minutes_old=0)
        with self.assertRaises(TimeoutError), hio.file_lock(self.vault / "tasks.json", timeout=0.3):
            self.fail("the lock was taken")
        self.write_lock(1, host="another-computer", minutes_old=60)
        with hio.file_lock(self.vault / "tasks.json", timeout=0.3):
            pass

    def test_an_error_inside_a_second_lock_of_the_same_thread_is_not_swallowed(self) -> None:
        target = self.vault / "tasks.json"
        with self.assertRaisesRegex(ValueError, "the real error"), hio.file_lock(target, timeout=0.3):
            with hio.file_lock(target, timeout=0.3):
                raise ValueError("the real error")
        self.assertFalse(Path(f"{target}.lock").exists())


if __name__ == "__main__":
    unittest.main()
