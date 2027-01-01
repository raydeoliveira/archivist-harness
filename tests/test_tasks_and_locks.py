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
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import harness_io as hio  # noqa: E402
import init_vault as iv  # noqa: E402
import printed_commands as pc  # noqa: E402
import research_tasks as rt  # noqa: E402
import task_results as results  # noqa: E402


class TaskCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.vault = Path(folder.name) / "vault"
        self.parts = 0
        iv.initialize_vault(self.vault)

    def claim(self, owner: str = "ana", question: str = "", resource: str = "stage_a/mill", **more) -> dict:
        self.parts += 1  # another number is another question
        return rt.claim_task(self.vault, owner=owner, question=question or f"Baptisms of the mill, part {self.parts}", resources=[resource], **more)

    def close(self, lease: dict, outcome: str = "nothing", result: str = "Images 1-80 read at full size: nobody called Papoila.", **more) -> dict:
        return rt.release_task(self.vault, task_id=lease["task"]["task_id"], token=lease["token"], outcome=outcome, result=result, **more)

    def run_tool(self, *argv: str, vault: Path | None = None) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = rt.main([*argv, "--vault", str(vault or self.vault)])
        return code, out.getvalue()

    def run_printed(self, text: str) -> tuple[int, str]:
        """Run the last command that a text prints, exactly as it stands."""
        command = [line.strip() for line in text.splitlines() if line.strip().startswith("archivist ")][-1]
        self.assertEqual(pc.problem_with(command), "", command)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = rt.main(pc.words(command)[2:])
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

    def test_the_sample_text_of_a_printed_command_is_no_answer(self) -> None:
        for facts in ({"owner": "NAME"}, {"question": "TEXT"}, {"question": "same as above"}, {"resource": "register:CODE"}):
            with self.subTest(facts), self.assertRaisesRegex(ValueError, "nobody can check it"):
                self.claim(**facts)
        lease = self.claim()
        task = {"task_id": lease["task"]["task_id"], "token": lease["token"]}
        with self.assertRaisesRegex(ValueError, "--coverage"):
            rt.checkpoint_task(self.vault, **task, coverage="see above", outcome="nothing", next_check="continue")
        code, text = self.run_tool("release", task["task_id"], "--token", task["token"], "--result", "n/a")
        self.assertEqual(code, 2)
        self.assertRegex(text, "For example: --result [\"']Images 1-140 read")
        rt.checkpoint_task(self.vault, **task, coverage="images 1-60", outcome="nothing", next_check="continue")
        rt.release_task(self.vault, **task, outcome="nothing", result="Nobody called Papoila on images 1-60.")

    def test_a_refusal_is_one_sentence_with_the_owner_and_the_time(self) -> None:
        first = self.claim(resource="tree.ged")["task"]
        code, text = self.run_tool("claim", "--owner", "rui", "--question", "Weddings", "--resource", "Tree.ged/")
        self.assertEqual(code, 2)
        self.assertEqual(len(text.splitlines()), 1)
        self.assertIn(f"tree.ged is held by ana until {first['expires_utc']}", text)
        self.assertEqual(len(rt.load_tasks(self.vault)["tasks"]), 1)

    def test_whoever_asks_again_for_the_own_work_can_go_on(self) -> None:
        task = self.claim(resource="tree.ged")["task"]
        code, text = self.run_tool("claim", "--owner", "ana", "--question", "Weddings", "--resource", "tree.ged")
        self.assertEqual(code, 2)
        self.assertIn("Is that your own task? Then go on with it.", text)
        code, text = self.run_printed(text)
        self.assertEqual((code, json.loads(text)["task_id"]), (0, task["task_id"]))

    def test_a_lease_on_the_whole_blocks_its_parts_and_the_other_way_round(self) -> None:
        for held, wanted in (
            ("remote:site", "remote:site:tree1"), ("remote:site:tree1", "Remote:Site"), ("tree/", "tree/people.ged"), ("register:A/3", "register:A/3/pages"),
        ):
            with self.subTest(f"{held} and {wanted}"):
                lease = self.claim(resource=held)
                with self.assertRaisesRegex(PermissionError, "held by ana"):
                    self.claim("rui", resource=wanted)
                self.close(lease)
        self.claim(resource="remote:site:tree1")
        for free in ("remote:site:tree10", "remote:site2", "register:site:tree1", "stage_a"):
            with self.subTest(free):
                self.claim("rui", resource=free)

    def test_two_readers_can_share_a_book_but_not_a_page(self) -> None:
        book = "register:CNT14/003/0007"
        self.claim(resource=f"{book}:m0010-m0040")
        self.claim("rui", resource="source:PT/AUC/PAR/CNT14/3/7/m0041-m0060")
        for wanted in (f"{book}:m0040-m0045", f"{book}:1700-1710", book):
            with self.subTest(wanted):
                code, text = self.run_tool("claim", "--owner", "eva", "--question", "Weddings", "--resource", wanted)
                self.assertEqual((code, len(text.splitlines())), (2, 1))
                self.assertIn(f"{book}:m0010-m0040 is held by ana", text)
                self.assertIn("If you need other pages, name them in the same way.", text)
        self.assertNotIn("reserves the whole book", json.dumps(self.claim("eva", "Burials", f"{book}:m0061")))

    def test_who_reserves_a_whole_book_is_told_so(self) -> None:
        for book in ("register:CNT14/3/7", "register:CNT14/3/8:Papoila", "register:Vila Nova baptisms"):
            with self.subTest(book):
                self.assertIn(f"{book} reserves the whole book", self.claim(resource=book)["warnings"][0])
        self.assertNotIn("reserves the whole book", json.dumps(self.claim(resource="tree.ged")))

    def test_closing_needs_a_result_and_a_hand_off_file_that_exists(self) -> None:
        lease = self.claim()
        close = {"task_id": lease["task"]["task_id"], "token": lease["token"]}
        lead = {"outcome": "lead", "result": "The mill stands on a map of 1750, north of the river."}
        with self.assertRaisesRegex(ValueError, "Say what came out"):
            rt.release_task(self.vault, **close, result=" ")
        with self.assertRaisesRegex(ValueError, "does not exist or is empty"):
            rt.release_task(self.vault, **close, **lead, handoff="stage_a/mill.md")
        (self.vault / "stage_a" / "mill.md").write_text("Found: ...", encoding="utf-8")
        done = rt.release_task(self.vault, **close, **lead, handoff="stage_a/mill.md")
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


class ResultTests(TaskCase):
    """Others search the list of tasks, not the files behind it. What stands there must help them."""

    def test_empty_words_are_no_result(self) -> None:
        lease = self.claim()
        for result in ("", " ", ".", "done", "OK", "Completed.", "Done, see the report file.", "Task completed successfully as requested.", "TEXT", "no Rosa",
                       results.EXAMPLE, results.EXAMPLE + "."):
            for outcome in ("", "found", "stopped"):
                with self.subTest(result, outcome=outcome), self.assertRaisesRegex(ValueError, '(?s)still open.*Say what came out.*For example: --result .Images 1-140.*--result TEXT'):
                    self.close(lease, outcome, result)
        self.assertEqual(len(rt.get_status(self.vault)["active"]), 1)

    def test_found_needs_a_place_nothing_a_range_and_blocked_a_day(self) -> None:
        today = datetime.now().date()
        for outcome, missing, short, enough in (
            ("found", "needs the place", "Baptism of Rosa Papoila on 3 May 1700", "Baptism of Rosa Papoila on 3 May 1700, CNT14/3/7, image 12"),
            ("found", "needs the place", "Her baptism is on page 12 of the scan", "Her will names both parents: https://example.org/wills/12"),
            ("nothing", "pages or years that you searched", "Read all of it, nobody called Papoila.", "Images 1-60 read at full size, nobody called Papoila."),
            ("nothing", "pages or years that you searched", f"Searched on {today}, nobody called Papoila", "Nobody called Papoila in the index of 1690-1720"),
            ("blocked", "day of the next try", "The site of the archive is down since 2020-01-02", f"The site of the archive is down. Next try {today + timedelta(days=3)}"),
        ):
            with self.subTest(outcome, short=short):
                lease = self.claim(resource="stage_a/rosa")
                with self.assertRaisesRegex(ValueError, missing) as refused:
                    self.close(lease, outcome, short)
                code, text = self.run_printed(str(refused.exception))
                self.assertEqual(code, 2, "a gap that was not filled in must not pass")
                self.assertIn(missing, text.replace("\n", " "))
                self.assertEqual(self.close(lease, outcome, enough)["outcome"], outcome)
        self.assertEqual(rt.load_tasks(self.vault)["tasks"][-1]["next_try"], str(today + timedelta(days=3)))

    def test_an_old_command_without_an_outcome_gets_the_corrected_one(self) -> None:
        for result, outcome in (
            ("Pictures 1-80 read, it's not there: no Papoila.", "nothing"), ("Baptism of Rosa on image 12, daughter of Tomé", "found"),
            ("The index of the family files has new numbers", "stopped"),
        ):
            for given in ("", "success"):
                with self.subTest(outcome, given=given):
                    lease = self.claim(resource=f"register:CNT14/3/{self.parts}:m0001-m0080")
                    code, text = self.run_tool("release", lease["task"]["task_id"], "--token", lease["token"], "--result", result, *(["--outcome", given] if given else []))
                    self.assertEqual(code, 2)
                    self.assertIn('"success" is not one of the outcomes' if given else "--outcome is missing", text)
                    for word in results.OUTCOMES:
                        self.assertIn(f"\n  {word} ", text)
                    code, text = self.run_printed(text)
                    self.assertEqual((code, json.loads(text)["outcome"], json.loads(text)["result"]), (0, outcome, result))

    def test_tasks_that_were_closed_without_an_outcome_stay_readable(self) -> None:
        self.close(self.claim(question="Weddings in CNT14/3", resource="stage_a/old"))
        data = rt.load_tasks(self.vault)
        del data["tasks"][0]["outcome"]
        data["tasks"][0]["result"] = "done"
        hio.write_json_atomic(self.vault / "tasks.json", data)
        self.assertEqual(rt.get_status(self.vault)["closed_count"], 1)
        with self.assertRaisesRegex(ValueError, "same question: T-.* of ana .closed: completed; stage_a/old.: Weddings in CNT14/3. Result: done"):
            self.claim("rui", "Weddings in CNT14/3", "stage_a/new")


class EarlierWorkTests(TaskCase):
    """The same page is easily read twice. But an alarm that nearly everybody meets gets a standard answer."""

    BOOK = "register:CNT14/3/7"

    def test_the_same_page_or_question_needs_an_answer(self) -> None:
        for (first, held), (second, wanted), what in (
            (("Burials for Rosa Papoila", f"{self.BOOK}:m0010-m0040"), ("Weddings of the miller", "source:PT/AUC/PAR/CNT14/003/0007:m0040-m0060"), "same page"),
            (("Find the parents of Rosa Papoila", "stage_a/p"), ("find the parents of Rosa Papoila!", "stage_a/q"), "same question"),
            (("Search CNT14/3/8, 1700-1710, for Rosa", "register:CNT14/3/8:1700-1710"), ("Search CNT14/3/8, 1700-1710, for Rosa", "register:CNT14/3/8"), "same question"),
        ):
            with self.subTest(second):
                one = self.claim("rui", first, held)
                self.close(one, result="Pictures 10-40 read, nobody called Papoila.")
                count = len(rt.load_tasks(self.vault)["tasks"])
                code, text = self.run_tool("claim", "--owner", "ana", "--question", second, "--resource", wanted)
                self.assertEqual((code, len(rt.load_tasks(self.vault)["tasks"])), (2, count))
                self.assertIn(f"  {what}: {one['task']['task_id']} of rui (closed: nothing; {held})", text)
                self.assertIn("Result: Pictures 10-40 read", text)
                self.assertIn("--new is missing or says too little", self.run_printed(text.partition("If it has nothing")[0])[1])
                self.assertIn("--why is missing or says too little", self.run_printed(text)[1])
                code, text = self.run_printed(text.partition("If it has nothing")[0].replace("TEXT", "'the next pages, at full size'"))
                self.assertEqual((code, json.loads(text)["task"]["after"]), (0, {"task_id": one["task"]["task_id"], "new": "the next pages, at full size"}))
                self.assertNotIn(one["task"]["task_id"], " ".join(json.loads(text).get("warnings", ())))

    def test_two_people_with_one_question_at_the_same_time(self) -> None:
        self.claim("rui", "Sweep of 177 villages", "stage_a")
        with self.assertRaisesRegex(ValueError, "same question: T-.* of rui .active until"):
            self.claim("ana", "Sweep of 177 villages", "stage_a/sweep")

    def test_other_work_passes(self) -> None:
        old = self.claim("rui", "Search CNT14/3/7, m0010-m0040, for Rosa Papoila", f"{self.BOOK}:m0010-m0040")
        self.close(old)
        self.close(self.claim("rui", "Bring the index of the notes up to date", "stage_a/index"), "changed", "The index holds the notes of this week.")
        for question, resource in (
            ("Search CNT14/3/7, m0041-m0080, for Rosa Papoila", f"{self.BOOK}:m0041-m0080"),
            ("Search CNT14/3/7, m0010-m0040, for Rosa Papoila", "register:CNT14/3/9:m0010-m0040"),
            ("Godparents of the baker", "stage_a/baker"),
            ("Bring the index of the notes up to date", "stage_a/index"),
        ):
            with self.subTest(question):
                self.assertEqual(self.claim("ana", question, resource)["task"]["owner"], "ana")
        self.assertNotIn("warnings", self.claim("eva", "Weddings of the smith in CNT14/3/7", f"{self.BOOK}:m0100-m0110"))
        lease = self.claim("eva", "Burials for Tomé Melro", f"{self.BOOK}:m0010", unrelated=old["task"]["task_id"], why="Another person, and burials")
        self.assertEqual(lease["task"]["unrelated"]["why"], "Another person, and burials")

    def test_the_three_closest_are_shown_in_order(self) -> None:
        for question, resource in (
            ("Who are the parents of Rosa Papoila, born in Vila Nova", "stage_a/a"),
            ("Baptism of Rosa Papoila", f"{self.BOOK}:m0100-m0110"),
            ("Burials of the parish", f"{self.BOOK}:m0010-m0030"),
            ("Weddings of the parish", f"{self.BOOK}:m0030-m0040"),
        ):
            earlier = self.parts and rt.load_tasks(self.vault)["tasks"][-1]["task_id"]
            self.close(self.claim("rui", question, resource, **({"after": earlier, "new": "Weddings this time"} if "Weddings" in question else {})))
        with self.assertRaises(ValueError) as refused:
            self.claim("ana", "Who are the parents of Rosa Papoila, born in Vila Nova, CNT14/3/7", f"{self.BOOK}:m0030")
        shown = [line.strip() for line in str(refused.exception).splitlines() if " of rui (" in line]
        self.assertEqual([line.partition(":")[0] for line in shown], ["same page", "same page", "same book and same person"])
        self.assertIn("Weddings of the parish", shown[0], "the newest first")

    def test_somebody_who_did_not_reserve_the_book_is_named(self) -> None:
        self.claim("rui", "Burials in CNT14/9", "stage_a/burials")
        self.assertIn("Earlier work, perhaps in the same book now: T-", self.claim("eva", "Who married the miller?", "register:CNT14/9/2:m0001-m0020")["warnings"][0])

    def test_a_wrong_answer_is_refused(self) -> None:
        one = self.claim("rui", "Burials", f"{self.BOOK}:m0010-m0040")
        self.close(one)
        other = self.claim("rui", "Weddings", "stage_a/other")["task"]["task_id"]
        for more, said in (
            ({"after": "T-0", "new": "the next pages"}, "There is no task T-0"),
            ({"after": other, "new": "the next pages"}, f"--after {one['task']['task_id']} --new TEXT"),
            ({"after": one["task"]["task_id"], "new": "again"}, "--new is missing or says too little"),
            ({"after": one["task"]["task_id"], "unrelated": other, "new": "the next pages"}, "cannot stand together"),
        ):
            with self.subTest(said), self.assertRaisesRegex((ValueError, KeyError), said):
                self.claim("ana", "Weddings", f"{self.BOOK}:m0040", **more)
        self.assertEqual(self.claim("ana", "Weddings of the miller", "stage_a/mill", after=other, new="the wedding of the miller")["task"]["after"]["task_id"], other)


class FindingsFileTests(TaskCase):
    """A finished report that still says "in progress" keeps others away from work that nobody does."""

    def test_a_file_that_looks_unfinished_is_refused_with_its_lines(self) -> None:
        lease = self.claim()
        file = self.vault / "stage_a" / "rosa.md"
        for text, line in (
            ("# Rosa Papoila (in progress)\n\nBaptism on image 12.\n", 'line 1 still says "in progress"'),
            ("# Rosa Papoila\n\n**Status:** \U0001f7e1 In progress\n\nBaptism on image 12.\n", 'line 3 still says "In progress"'),
            ("---\nstatus: work in progress\n---\nBaptism on image 12.\n", 'line 2 still says "work in progress"'),
            ("# Rosa\n\nNothing found yet.\n", 'line 3 still says "Nothing found yet"'),
            ("# Rosa\n\n## Result\n(to be filled)\n", 'line 4 still says "to be filled"'),
            ("Looking for: Rosa\nRead: CNT14/3/7, images __ to __\n", 'line 2 still says "__ to __"'),
            ("# Rosa\n\n## Read\n\n## Not read\nImages 61-80\n", "line 3 is a heading with nothing below it: ## Read"),
            ("# Rosa\n\nImages 1-60 read.\n\n## 3. Next step\n\n- [ ]\n<!-- what comes next? -->\n", "line 5 is a heading with nothing below it: ## 3. Next step"),
            ("# Rosa\n", "line 1 is a heading with nothing below it: # Rosa"),
        ):
            with self.subTest(text):
                file.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "still open.*looks unfinished") as refused:
                    self.close(lease, handoff="stage_a/rosa.md")
                self.assertIn(f"\n  {line}", str(refused.exception))
        file.write_text("# Rosa\n\nImages 1-60 read: nobody called Papoila.\n", encoding="utf-8")
        code, text = self.run_printed(str(refused.exception))
        self.assertEqual((code, json.loads(text)["handoff"]), (0, "stage_a/rosa.md"))

    def test_tags_in_a_findings_file_hide_nothing_and_cost_no_time(self) -> None:
        self.assertEqual(results.unfinished_lines("# Rosa\n\n<script>\nStatus: in progress\n</script>\n"), ['line 4 still says "in progress": Status: in progress'])
        began = time.monotonic()
        for part in ("<!-- ", "<script>", "<style>", "<a "):
            self.assertEqual(results.unfinished_lines(f"# Rosa\n\n{part * 60_000}\nStatus: in progress\n"), ['line 4 still says "in progress": Status: in progress'])
        self.assertLess(time.monotonic() - began, 20)

    def test_a_finished_file_passes(self) -> None:
        file = self.vault / "stage_a" / "rosa.md"
        for text in (
            "# Rosa Papoila\n\nStatus: open\n\nBaptism on image 12.\n",
            "# Rosa\n\nThe archive writes that the scanning of this book is in progress.\n",
            "# Rosa\n# Images 1-60\nNobody called Papoila.\n",
            "# Rosa\n\n## Image 12: no entry\n## Image 13\n## Not read\nImage 14\n",
            "# Rosa\n\n## How\n```\n# from the vault\n# with the crops\n```\n",
            "# Rosa\n" + "Image read.\n" * 20 + "\n## Later\nStatus: in progress\n",
        ):
            with self.subTest(text):
                file.write_text(text, encoding="utf-8")
                self.assertEqual(self.close(self.claim(), handoff="stage_a/rosa.md")["status"], "completed")
        (self.vault / "stage_a" / "page.jpg").write_bytes(b"\xff\xd8 in progress")
        self.assertEqual(self.close(self.claim(), handoff="stage_a/page.jpg")["status"], "completed")


class KeyTests(TaskCase):
    """A restart empties the temporary folder. A key that lay there is gone, and its owner cannot close the task."""

    def reserve(self, owner: str = "ana", resource: str = "register:CNT14/3/7:m0001-m0080") -> dict:
        code, text = self.run_tool("claim", "--owner", owner, "--question", f"Weddings for {owner}", "--resource", resource)
        self.assertEqual(code, 0, text)
        return json.loads(text)

    def test_the_key_saves_itself_and_every_later_command_finds_it(self) -> None:
        lease = self.reserve()
        task, file = lease["task"]["task_id"], Path(lease["key_file"])
        self.assertEqual(file.parent.parent, self.vault)
        self.assertNotIn("token", lease)
        self.assertNotIn(file.read_text(encoding="utf-8").strip(), json.dumps(lease))
        if os.name == "posix":
            self.assertEqual((file.stat().st_mode & 0o777, file.parent.stat().st_mode & 0o777), (0o600, 0o700))
        self.assertEqual(self.run_tool("checkpoint", task, "--coverage", "Images 1-40", "--outcome", "no Papoila", "--next", "Image 41")[0], 0)
        self.age(task)
        code, text = self.run_tool("renew", task, "--hours", "3")
        self.assertEqual((code, rt.is_live(json.loads(text))), (0, True))
        code, text = self.run_printed(lease["note"].replace("OUTCOME", "nothing").replace("TEXT", "'Images 1-80 read, nobody called Papoila'").replace("archivist", "\narchivist"))
        self.assertEqual((code, json.loads(text)["status"]), (0, "completed"))
        self.assertFalse(file.exists(), "a closed task needs no key")

    def test_a_token_still_works_and_a_wrong_one_is_explained(self) -> None:
        lease = self.claim()
        task = lease["task"]["task_id"]
        with self.assertRaisesRegex(PermissionError, "does not belong to .* without --token"):
            self.close({**lease, "token": "wrong"})
        Path(lease["key_file"]).unlink()
        for given, said in (("wrong", "The token does not belong"), ("", "No key of")):
            with self.assertRaisesRegex(PermissionError, f"(?s){said}.*after --token.*wait until .*reconcile-expired {task}") as refused:
                self.close({**lease, "token": given})
            command = str(refused.exception).replace("NAME", "bia").replace("TEXT", "'Images 1-40 read, the rest is open'")
            self.assertIn("Cannot reconcile live", self.run_printed(command)[1])
        self.assertEqual(self.close(lease)["status"], "completed")

    def test_a_key_that_cannot_be_saved_is_shown(self) -> None:
        (self.vault / rt.KEY_FOLDER).write_text("not a folder", encoding="utf-8")
        lease = self.reserve()
        self.assertEqual(lease["key_file"], "")
        self.assertIn(f"--token {lease['token']}", lease["note"])
        self.assertEqual(self.close(lease)["status"], "completed")

    def test_a_key_opens_only_its_own_task(self) -> None:
        ana, rui = self.claim(resource="register:CNT14/3/7:m0001-m0080"), self.claim("rui", "Burials", "register:CNT14/9/1:m0001-m0010")
        with self.assertRaises(PermissionError):
            self.close({**ana, "token": rui["token"]})
        self.age(ana["task"]["task_id"])
        self.claim("rui", "Burials", "register:CNT14/3/7:m0040-m0050", after=ana["task"]["task_id"], new="burials instead")
        with self.assertRaisesRegex(PermissionError, "held by rui"):
            rt.renew_task(self.vault, task_id=ana["task"]["task_id"])


class OpenEndTests(TaskCase):
    """Put off is not done. A result in a side folder is forgotten, and nobody asks for a run that ended at once."""

    def later(self, **delta) -> None:
        """Move every open end into the past."""
        data = rt.load_tasks(self.vault)
        for task in data["tasks"]:
            if task["status"] == "waiting":
                task["until_utc"] = hio.utc_stamp(datetime.now(timezone.utc) - timedelta(**delta))
        hio.write_json_atomic(self.vault / "tasks.json", data)

    def test_nobody_closes_the_task_of_somebody_else(self) -> None:
        lease = self.claim("Ana")
        close = ["release", lease["task"]["task_id"], "--outcome", "nothing", "--result", "Images 1-80 read at full size: nobody called Papoila."]
        self.assertIn("--owner Ana --outcome OUTCOME", lease["note"])
        for argv in (close, [*close, "--owner", "rui"]):
            code, text = self.run_tool(*argv)
            self.assertEqual(code, 2)
            self.assertIn("belongs to Ana. If that is you, send the same command again with --owner Ana. If it is not, leave it open", text)
        self.assertEqual([t["owner"] for t in rt.get_status(self.vault)["active"]], ["Ana"])
        with mock.patch.dict(os.environ, {"ARCHIVIST_OWNER": "ana"}):
            self.assertEqual(self.run_tool(*close)[0], 0)
        self.assertEqual(self.run_tool("release", self.claim("rui")["task"]["task_id"], "--owner", "RUI", *close[2:])[0], 0)

    def test_a_result_that_could_not_be_entered_waits_until_somebody_enters_it(self) -> None:
        (self.vault / "stage_a" / "readings.json").write_text("[1]", encoding="utf-8")
        lease = self.claim(resource="stage_a/rosa")
        with self.assertRaisesRegex(ValueError, "belong together.*\\n.*--pending-write stage_a/readings.json --into FILE"):
            self.close(lease, pending_write="stage_a/readings.json")
        with self.assertRaisesRegex(ValueError, "stage_a/nothing.json does not exist"):
            self.close(lease, pending_write="stage_a/nothing.json", into="claims.json")
        self.assertIn("whoever reserves claims.json is told", self.close(lease, pending_write="stage_a/readings.json", into="claims.json")["note"])
        status = rt.get_status(self.vault)
        self.assertEqual((len(status["waiting"]), status["overdue"], status["closed_count"]), (1, [], 1))
        self.assertNotIn("waiting", self.claim("rui", resource="stage_a/other"))
        code, text = self.run_printed(status["waiting"][0]["next"].replace("NAME", "rui"))
        self.assertEqual(code, 0, text)
        self.assertRegex(json.loads(text)["waiting"][0], "stage_a/readings.json of ana waits since .* to go into claims.json.*--entered stage_a/readings.json")
        close = ["release", json.loads(text)["task"]["task_id"], "--owner", "rui", "--outcome", "changed", "--result", "The readings stand in the list of claims now."]
        code, text = self.run_tool(*close, "--entered", "stage_a/reading.json")
        self.assertEqual(code, 2)
        self.assertIn("No result waits in stage_a/reading.json. These wait: stage_a/readings.json", text)
        self.assertEqual(self.run_tool(*close, "--entered", "stage_a/readings.json")[0], 0)
        self.assertEqual(rt.get_status(self.vault)["waiting"], [])

    def test_whoever_reserves_the_file_is_told_also_under_another_path(self) -> None:
        (self.vault / "stage_a" / "readings.json").write_text("[1]", encoding="utf-8")
        self.close(self.claim(), pending_write="stage_a/readings.json", into="claims.json")
        self.assertIn("waiting", self.claim("rui", resource="vault/Claims.json"))
        self.assertNotIn("waiting", self.claim("rui", resource="vault/other_claims.json"))

    def test_a_planned_run_is_open_until_its_result_arrives(self) -> None:
        code, text = self.run_tool("expect", "Second reading of CNT14/3/7, images 1-22", "--by", "2099-01-03", "--owner", "night-run")
        self.assertEqual(code, 0, text)
        self.assertEqual([row["owner"] for row in rt.get_status(self.vault)["waiting"]], ["night-run"])
        self.later(hours=1)
        self.claim()
        status = rt.get_status(self.vault)
        self.assertEqual((next(iter(status)), status["overdue"][0]["what"], status["waiting"]), ("overdue", "planned run without a result", []))
        self.assertIn("tells the next reader nothing", self.run_printed(status["overdue"][0]["next"])[1])
        code, text = self.run_printed(status["overdue"][0]["next"].replace("OUTCOME", "stopped").replace("TEXT", "'It ended at once: the limit of the week was used up.'"))
        self.assertEqual((code, rt.get_status(self.vault)["overdue"]), (0, []))

    def test_a_time_that_is_over_or_cannot_be_read_is_refused(self) -> None:
        for by, said in (
            ("2020-01-03", "is over already"), ("tomorrow", "cannot be read as a time"), ("3 Jan", "cannot be read as a time"),
            ("9999-12-31", "no time for a plan"), ("0001-01-01T00:00:00+12:00", "no time for a plan"),
        ):
            with self.subTest(by), self.assertRaisesRegex(ValueError, said):
                rt.expect_run(self.vault, what="Second reading of image 12", by=by)
        with self.assertRaisesRegex(ValueError, "Say what will run"):
            rt.expect_run(self.vault, what="run", by="2099-01-03")
        today = datetime.now().strftime("%Y-%m-%d")
        self.assertEqual(rt.expect_run(self.vault, what="Second reading of image 12", by=today)["task"]["status"], "waiting")

    def test_blocked_work_comes_back_on_its_day_until_somebody_takes_it_up(self) -> None:
        today = datetime.now().strftime("%Y-%m-%d")
        lease = self.claim(question="Wedding of Rosa Papoila", resource="register:CNT14/3/7:m0010")
        self.close(lease, "blocked", f"The site of the archive is down. Next try {today}")
        row = rt.get_status(self.vault)["overdue"][0]
        self.assertEqual((row["what"], row["by"]), ("blocked work to try again", today))
        code, text = self.run_printed(row["next"].replace("NAME", "rui").replace("TEXT", "'the site is up again'"))
        self.assertEqual((code, rt.get_status(self.vault)["overdue"]), (0, []), text)
        run = rt.expect_run(self.vault, what="Second reading of image 12", by="2099-01-03")["task"]["task_id"]
        rt.release_task(self.vault, task_id=run, outcome="blocked", result=f"The limit of the week was used up. Next try {today}")
        code, text = self.run_printed(rt.get_status(self.vault)["overdue"][0]["next"].replace("NAME", "rui").replace("TEXT", "'the limit is new again'"))
        self.assertEqual((code, rt.get_status(self.vault)["overdue"]), (0, []), text)

    def test_an_open_end_is_no_reservation_and_no_earlier_work(self) -> None:
        entry = rt.expect_run(self.vault, what="Weddings of the miller", by="2099-01-03")["task"]["task_id"]
        self.assertNotIn("warnings", self.claim(question="Weddings of the miller"))
        with self.assertRaisesRegex(ValueError, "is waiting, not active"):
            rt.renew_task(self.vault, task_id=entry)


class StatusTests(TaskCase):
    def test_mine_shows_only_the_tasks_of_one_owner(self) -> None:
        self.claim(), self.claim("Rui", resource="stage_a/b")
        rt.expect_run(self.vault, what="Second reading of image 12", by="2099-01-03", owner="rui")
        code, text = self.run_tool("status", "--mine", "rui")
        status = json.loads(text)
        self.assertEqual((code, [t["owner"] for t in status["active"]], [t["owner"] for t in status["waiting"]]), (0, ["Rui"], ["rui"]))
        code, text = self.run_tool("status", "--mine")
        self.assertEqual(code, 2)
        self.assertIn("Names with open tasks: Rui, ana, rui", text)
        self.assertEqual(len(json.loads(self.run_printed(text.replace("NAME", "ana"))[1])["active"]), 1)
        with mock.patch.dict(os.environ, {"ARCHIVIST_OWNER": "ana"}):
            self.assertEqual(len(json.loads(self.run_tool("status", "--mine")[1])["active"]), 1)

    def test_outcomes_are_counted_also_for_old_tasks_without_one(self) -> None:
        self.close(self.claim())
        self.close(self.claim(), "lead", "A map of 1750 shows the mill")
        self.close(self.claim())
        self.claim()
        data = rt.load_tasks(self.vault)
        data["tasks"][0]["completed_utc"] = "2026-01-04T10:00:00Z"
        del data["tasks"][2]["outcome"]
        hio.write_json_atomic(self.vault / "tasks.json", data)
        code, text = self.run_tool("status", "--outcomes")
        self.assertEqual((code, json.loads(text)), (0, {
            "last_7_days": {"lead": 1, "not given": 1}, "all": {"lead": 1, "nothing": 1, "not given": 1}, "reserved_late": 0,
        }))

    def test_work_that_was_reserved_only_at_its_end_is_marked(self) -> None:
        file = self.vault / "stage_a" / "rosa.md"
        file.write_text("Images 1-80 read: nobody called Papoila.\n", encoding="utf-8")
        late = self.close(self.claim(), handoff="stage_a/rosa.md")
        self.assertIn("reserve first, then open the page", late["note"])
        self.assertEqual(rt.get_outcomes(self.vault)["reserved_late"], 1)
        slow = self.claim()
        data = rt.load_tasks(self.vault)
        data["tasks"][-1]["claimed_utc"] = hio.utc_stamp(datetime.now(timezone.utc) - timedelta(minutes=20))
        hio.write_json_atomic(self.vault / "tasks.json", data)
        self.assertNotIn("note", self.close(slow, handoff="stage_a/rosa.md"))
        os.utime(file, (time.time() - 90000,) * 2)
        self.assertNotIn("reserved_late", self.close(self.claim(), handoff="stage_a/rosa.md"), "an old file that is only entered now")


class PauseTests(TaskCase):
    def test_a_pause_stops_new_work_and_lets_running_work_end(self) -> None:
        lease = self.claim()
        for name, text in (("PAUSE", "Ana, until 2099-01-03: the tree is being merged.\n"), ("PAUSE.md", "# Eva\nuntil 2020-01-03, which is over\n"), ("PAUSE.txt", "")):
            with self.subTest(name):
                file = self.vault / name
                file.write_text(text, encoding="utf-8")
                code, refused = self.run_tool("claim", "--owner", "rui", "--question", "Weddings", "--resource", "stage_a/b")
                self.assertEqual(code, 2)
                self.assertIn(" ".join(text.split()) or "does not say by whom, why and until when", refused)
                code, status = self.run_printed(refused)
                self.assertEqual((code, len(json.loads(status)["active"])), (0, 1))
                self.assertIn("This vault is paused", json.loads(status)["paused"])
                self.assertEqual(self.run_tool("checkpoint", lease["task"]["task_id"], "--coverage", "Images 1-40", "--outcome", "none", "--next", "Image 41")[0], 0)
                file.unlink()
        (self.vault / "PAUSE").write_text("Ana: stop", encoding="utf-8")
        self.assertEqual(self.close(lease)["status"], "completed")
        (self.vault / "PAUSE").unlink()
        self.assertNotIn("paused", rt.get_status(self.vault))
        self.claim("rui")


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

    def test_of_two_programs_that_find_a_dead_lock_only_one_gets_it(self) -> None:
        ended = subprocess.Popen([sys.executable, "-c", ""])
        ended.wait()
        lock, ask, seen = self.write_lock(ended.pid), hio._lock_owner, []

        def ask_and_lose_a_moment(path: Path) -> tuple[str, int, int]:
            owner = ask(path)
            seen.extend([owner] if owner[1] == ended.pid else [])
            if len(seen) == 2:  # the other program takes the dead lock away now and makes its own
                seen.append(owner)
                self.write_lock(os.getpid(), minutes_old=0)
            return owner

        with mock.patch("harness_io._lock_owner", ask_and_lose_a_moment):
            with self.assertRaises(TimeoutError), hio.file_lock(self.vault / "tasks.json", timeout=0.3):
                self.fail("both have the lock")
        self.assertEqual(ask(lock)[1], os.getpid())
        self.assertEqual([path.name for path in self.vault.glob("*.guard")], [])

    def test_an_error_inside_a_second_lock_of_the_same_thread_is_not_swallowed(self) -> None:
        target = self.vault / "tasks.json"
        with self.assertRaisesRegex(ValueError, "the real error"), hio.file_lock(target, timeout=0.3):
            with hio.file_lock(target, timeout=0.3):
                raise ValueError("the real error")
        self.assertFalse(Path(f"{target}.lock").exists())


if __name__ == "__main__":
    unittest.main()
