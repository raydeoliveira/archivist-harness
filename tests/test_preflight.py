"""Tests for the gate `archivist before`. All families, registers and shelf codes are invented."""
from contextlib import chdir, redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import re
import shlex
import struct
import sys
import tempfile
import unicodedata
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import harness_io as hio  # noqa: E402
import init_vault as iv  # noqa: E402
import paleographic_freeze as pf  # noqa: E402
import preflight as gate  # noqa: E402
import printed_commands as pc  # noqa: E402
import research_tasks as rt  # noqa: E402
import sample_text as sx  # noqa: E402
import tree_check as tc  # noqa: E402
from test_tree_check import family, gedcom, person  # noqa: E402


def png(width: int, height: int, mark: str = "") -> bytes:
    """The start of a PNG picture; enough for a hash and a size."""
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", width, height) + b"\x08\x00\x00\x00\x00" + mark.encode()


def whole(*records: str) -> bytes:
    """A GEDCOM file in which every family link stands on both sides."""
    back: dict[str, list[str]] = {}
    for record in records:
        if record.split()[2] == "FAM":
            for line in record.splitlines():
                _, tag, value = (line.split(" ", 2) + ["", ""])[:3]
                if tag in ("HUSB", "WIFE", "CHIL"):
                    back.setdefault(value, []).append(f"1 {'FAMC' if tag == 'CHIL' else 'FAMS'} {record.split()[1]}")
    return gedcom(*("\n".join([record, *back.get(record.split()[1], [])]) for record in records))


def short_read_of(path: Path):
    """The cloud folder delivers only the first bytes of this one file."""
    real = hio._read_once
    return mock.patch.object(hio, "_read_once", lambda p: real(p)[:5] if Path(p) == path else real(p))


class GateCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.vault = self.dir / "vault"
        iv.initialize_vault(self.vault, demo=False)

    def before(self, step: str, expected: str, **facts) -> dict:
        result = gate.run(step, self.vault, facts)
        self.assertEqual(result["answer"], expected, json.dumps(result["reasons"], ensure_ascii=False, indent=1))
        self.assertEqual(result["exit_code"], {"GO": 0, "STOP": 2, "ASK": 3}[expected])
        for command in result["next"]:
            if command.startswith("archivist "):
                self.assertEqual(pc.problem_with(command), "", command)
        return result

    def hides(self, result: dict, *secrets: str) -> None:
        """Nothing in the whole answer. Hashes and the name of the test folder are left out, because any four digits can stand there by chance."""
        text = re.sub(r"[0-9a-f]{10,}", "", json.dumps(result, ensure_ascii=False).replace(self.dir.name, ""))
        for secret in secrets:
            self.assertNotIn(secret, text)

    def says(self, result: dict, *pieces: str) -> None:
        text = "\n".join([r["text"] for r in result["reasons"]] + result["next"])
        for piece in pieces:
            self.assertIn(piece, text)

    def send_back(self, result: dict) -> None:
        """A weak model copies the printed commands as they stand. That must never open the gate."""
        commands = [c for c in result["next"] if c.startswith("archivist before")]
        self.assertTrue(commands)
        for command in commands:
            with redirect_stdout(io.StringIO()):
                self.assertEqual(gate.main(shlex.split(command)[2:]), 2, command)

    def file(self, name: str, content: bytes | str) -> Path:
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path


class CommonTests(GateCase):
    def test_a_missing_fact_is_never_guessed(self) -> None:
        for step in gate.STEPS:
            result = self.before(step, "STOP")
            self.says(result, "Do not guess", f"archivist before {step}")
            needed = [name for name, fact in gate.FACTS.items() if step in fact.needed]
            self.says(result, *("--" + name.replace("_", "-") for name in needed))
            self.assertTrue(result["rules"])
            self.send_back(result)

    def test_a_folder_of_another_archive_gets_no_empty_lists(self) -> None:
        """An empty list of readings beside a real one would answer that every page may be read again."""
        other = self.dir / "Research"
        page = self.file("Research/scans/CNT14-3-7_m0012.png", png(10, 10))
        self.file("Research/My readings.txt", "CNT14/3/7, image 12: closed.\n")
        with self.assertRaisesRegex(ValueError, "is no vault, and it holds other files .My readings.txt, scans.*NEW_FOLDER"):
            iv.initialize_vault(other)
        self.assertEqual(sorted(p.name for p in other.iterdir()), ["My readings.txt", "scans"])
        for step, facts in {
            "read": {"image": str(page), "page": "m0012", "register": "CNT14/3/7"},
            "search": {"register": "CNT14/3/7", "years": "1700-1710", "person": ["Rosa Papoila"]},
        }.items():
            result = gate.run(step, other, facts)
            self.assertEqual((result["answer"], [c for c in result["next"] if "init" in c]), ("STOP", []))
            self.says(result, "This folder is no vault", "has its own list")

    def test_an_empty_folder_and_an_old_vault_can_be_made_ready(self) -> None:
        self.file("new/.DS_Store", b"x")
        (self.vault / "Negative_Searches.md").unlink()
        for folder in (self.dir / "new", self.vault):
            iv.initialize_vault(folder)
            self.assertTrue((folder / "Negative_Searches.md").is_file())

    def test_sample_text_is_refused_at_every_step(self) -> None:
        tree = str(self.file("tree.ged", gedcom()))
        for step, facts in {
            "search": {"register": "CNT14/3", "years": "FIRST-LAST", "person": ["Rosa Papoila"]},
            "read": {"sha256": "a" * 64, "page": "m0012", "model": "MODEL"},
            "link": {"person": ["A", "B"], "relation": "child-of", "evidence": ["act=Baptism, CNT14/3/7, f. 24v"], "namesakes": "One other Rosa, born 1690"},
            "write": {"file": tree, "new": True, "task": "TASK", "owner": "ana"},
            "publish": {"file": tree, "to": "SITE"},
        }.items():
            with self.subTest(step):
                result = self.before(step, "STOP", **facts)
                self.says(result, "still holds the sample text")
                self.send_back(result)
        self.says(self.before("read", "STOP", sha256="a" * 64, page="m0012", model="MODEL"), "or leave --model out.")

    def test_a_pause_stops_every_step(self) -> None:
        file = self.file("vault/PAUSE", "Ana, until 2099-01-03: the tree is being merged.")
        for step in gate.STEPS:
            result = self.before(step, "STOP")
            self.says(result, "This vault is paused: Ana, until 2099-01-03", "archivist task status")
            self.assertEqual(len(result["reasons"]), 1)
        file.unlink()
        self.before("search", "GO", register="CNT14/3/7", years="1700-1710", person=["Rosa Papoila"])

    def test_a_wrong_vault_is_an_error_and_not_an_empty_answer(self) -> None:
        for step, facts in {
            "search": {"register": "CNT14/3", "years": "1700", "person": ["Rosa Papoila"]},
            "read": {"sha256": "a" * 64, "page": "m0012"},
            "write": {"file": "tree.ged", "new": True, "task": "T-1", "owner": "ana"},
            "publish": {"file": str(self.file("page.md", "Tomé Papoila was a miller.")), "to": "example.org"},
        }.items():
            result = gate.run(step, self.dir / "nowhere", facts)
            self.assertEqual(result["answer"], "STOP")
            self.says(result, "There is no vault folder")
        with chdir(self.dir / "vault" / "stage_a"):  # somebody without a vault can still ask about a file
            self.assertEqual(gate.run("publish", Path("vault"), facts)["answer"], "ASK")

    def test_a_check_that_fails_is_a_stop(self) -> None:
        (self.vault / "tasks.json").write_text("", encoding="utf-8")
        result = self.before("search", "STOP", register="CNT14/3", years="1700-1710", person=["Rosa Papoila"])
        self.says(result, "could not be finished", "holds no data")
        with mock.patch.dict(gate.STEPS, {"search": (lambda gate: 1 / 0, "")}):
            self.says(self.before("search", "STOP", register="CNT14/3", years="1700", person=["Rosa Papoila"]), "could not be finished")

    def test_a_damaged_list_is_a_stop(self) -> None:
        for name, step, facts in (
            ("Paleographic_Freeze_Ledger.json", "read", {"sha256": "a" * 64, "page": "m0012"}),
            ("tasks.json", "search", {"register": "CNT14/3", "years": "1700-1710", "person": ["Rosa Papoila"]}),
        ):
            key, ident = ("spans", "span_id") if step == "read" else ("tasks", "task_id")
            for damaged in ([], {}, {key: {"a": 1}}, {key: [5]}, {key: [{}]}, {key: [{ident: "X", "frontier_attempts": 3, "status": "active"}]}):
                with self.subTest(step, damaged=damaged):
                    (self.vault / name).write_text(json.dumps(damaged), encoding="utf-8")
                    self.says(self.before(step, "STOP", **facts), "could not be finished", name, "epair or restore")

    def test_facts_of_another_step_are_refused(self) -> None:
        with self.assertRaises(ValueError):
            gate.run("publish", self.vault, {"register": "X"})
        with self.assertRaises(ValueError):
            gate.run("dance", self.vault, {})

    def test_command_line_answers_and_exit_codes(self) -> None:
        def call(*argv: str) -> tuple[int, str]:
            out = io.StringIO()
            with redirect_stdout(out):
                code = gate.main(["--vault", str(self.vault), *argv])
            return code, out.getvalue()

        code, text = call("search", "--register", "CNT14/3", "--years", "1700-1710", "--person", "Rosa Papoila")
        self.assertEqual((code, text.splitlines()[0]), (0, "GO: before search"))
        code, text = call("--json", "search", "--register", "CNT14/3")
        self.assertEqual((code, json.loads(text)["answer"]), (2, "STOP"))
        for step in gate.STEPS:
            with self.assertRaises(SystemExit) as end, redirect_stdout(io.StringIO()):
                gate.main([step, "--help"])
            self.assertEqual(end.exception.code, 0)
        with self.assertRaises(SystemExit) as end, redirect_stderr(io.StringIO()):
            gate.main([])
        self.assertEqual(end.exception.code, 2)


class SearchTests(GateCase):
    def search(self, expected: str, **facts) -> dict:
        return self.before("search", expected, **{"register": "CNT14/003/0007", "years": "1700-1710", "person": ["Rosa Papoila"], **facts})

    def log(self, row: str) -> None:
        path = self.vault / "Negative_Searches.md"
        path.write_text(path.read_text(encoding="utf-8") + row + "\n", encoding="utf-8")

    def test_a_new_register_gets_a_go_a_lease_and_a_row_for_the_log(self) -> None:
        result = self.search("GO")
        self.says(result, "archivist task claim", "register:CNT14/003/0007", "| CNT14/003/0007 | 1700-1710, pictures FIRST-LAST", "not proof")

    def test_only_what_is_needed_is_reserved(self) -> None:
        result = self.search("GO", owner="ana")
        self.says(result, "--resource register:CNT14/003/0007:1700-1710", "add --pages FIRST-LAST")
        result = self.search("GO", owner="ana", pages="m0010-m0040")
        self.says(result, "--resource register:CNT14/003/0007:m0010-m0040:1700-1710", "| 1700-1710, m0010-m0040 |")
        self.assertNotIn("--pages", json.dumps(result))
        self.search("STOP", pages="FIRST-LAST")
        for pages in ("somewhere", "m0010 and more", "1700-1710"):
            with self.subTest(pages):
                self.says(self.search("STOP", pages=pages), "--pages must name pictures", "--pages FIRST-LAST")

    def test_the_printed_reservation_works_as_it_stands(self) -> None:
        for pages in ("", "m0010-m0040", "f. 12v-15r"):
            with self.subTest(pages), redirect_stdout(io.StringIO()) as out:
                claim = next(c for c in self.search("GO", owner="ana", register=f"CNT14/3/{len(pages)}", pages=pages)["next"] if "task claim" in c)
                self.assertEqual(rt.main(pc.words(claim)[2:]), 0)
                self.assertNotIn("reserves the whole book", out.getvalue())

    def test_what_earlier_reports_say_about_the_person_comes_first(self) -> None:
        self.assertEqual(self.search("GO")["facts"]["said_in_reports"], [])
        self.file("vault/stage_a/zita/Findings.md", "| Record | Name | Fact | Date or name | Source | State |\n|---|---|---|---|---|---|\n"
                  "| @I1@ | Rosa Papoila | father | Bras Papoila | Notary 5 | wait: a second look |\n| new | Tecla Melro | burial | 4 MAY 1702 | CNT14/5 | enter |\n")
        result = self.search("GO")
        self.says(result, "Your reports already say something about this person. Read it before you search: ")
        self.assertEqual(result["facts"]["said_in_reports"], [f"{Path('zita', 'Findings.md')}, line 3: father (wait)"])
        self.assertNotIn("Bras", json.dumps(result))
        self.assertEqual(self.search("GO", person=["Ivo Melro"])["facts"]["said_in_reports"], [])

    def test_an_earlier_empty_search_stops_until_something_is_different(self) -> None:
        self.log("| 2026-11-02 | CNT14/3/7 | 1695-1705, images 1-88 | small pictures | not found, for Papoila | the rest |")
        self.says(self.search("STOP"), "Negative_Searches.md", "--again")
        self.search("STOP", again="again")
        self.says(self.search("GO", again="now at full size, images 1-140"), "Searched before")

    def test_the_sample_text_of_the_printed_command_is_no_reason(self) -> None:
        self.log("| 2026-11-02 | CNT14/3/7 | 1695-1705, images 1-88 | small pictures | not found, for Papoila | the rest |")
        self.send_back(self.search("STOP"))
        for reason in ("WHAT IS DIFFERENT THIS TIME", "same as above", "not applicable"):
            result = self.search("STOP", again=reason)
            self.says(result, *(f"{begin}--again {hio.quoted(text)}" for begin, text in (("For example: ", sx.EXAMPLES["again"]), ("", "WHAT IS DIFFERENT THIS TIME"))))
            self.send_back(result)
        self.says(self.search("STOP", again="full size"), "too short")
        self.search("GO", again="now at full size, images 1-140")

    def test_a_row_that_nobody_filled_in_is_no_search(self) -> None:
        row = self.search("GO")["next"][-1].partition(": ")[2]
        self.log(row)
        self.says(self.search("GO"), "still holds the sample text \"FIRST-LAST\"", "Negative_Searches.md")
        self.log(row.replace("FIRST-LAST", "1-140").replace("HOW AND AT WHAT SIZE", "full size").replace("RESULT", "nobody").replace("WHAT IT DOES NOT RULE OUT", "image 33"))
        self.says(self.search("STOP"), "Searched before")

    def test_the_log_may_be_a_json_file(self) -> None:
        (self.vault / "negatives.json").write_text(json.dumps({"items": [{"book": "CNT14/3/7", "years": "1700-1712"}]}), encoding="utf-8")
        self.says(self.search("STOP"), "negatives.json")

    def test_other_years_or_another_book_do_not_stop(self) -> None:
        self.log("| 2026-11-02 | CNT14/3/7 | 1800-1805, images 1-88 | full size | not found | - |")
        self.log("| 2026-11-02 | CNT14/3/70 | 1700-1705 | full size | not found | - |")
        result = self.search("GO")
        self.says(result, "for other years, so it proves nothing for 1700-1710")
        self.assertNotIn("CNT14/3/70", json.dumps(result))

    def test_a_code_that_nobody_knows_is_pointed_out(self) -> None:
        unknown = "Nothing in this vault knows the register"
        self.says(self.search("GO"), unknown)
        for name, text in (("vault/stage_a/village.md", "CNT14/3/7 begins in 1683.\n"), ("vault/primaries/CNT14-3-7_m0012.jpg", png(9, 9))):
            path = self.file(name, text)
            self.assertNotIn(unknown, json.dumps(self.search("GO")))
            path.unlink()
        self.log("| 2026-11-02 | CNT14/3/7 | 1750-1760 | full size | not found, for Rosa Papoila | - |")
        self.assertNotIn(unknown, json.dumps(self.search("GO")))

    def test_a_search_for_another_name_proves_nothing(self) -> None:
        self.log("| 2026-11-02 | CNT14/3/7 | 1700-1710 | full size | not found, for Rosa Papoula and Ivo Melro | - |")
        self.says(self.search("GO"), "Searched before, for Rosa Papoula, Ivo Melro, so it proves nothing about Rosa Papoila")
        self.search("STOP", person=["Rosa Papoila", "Ivo Melro"])
        self.search("STOP", person=["Rosa Maria Papoula"])
        (self.vault / "negatives.json").write_text(json.dumps([{"book": "CNT14/3/7", "years": "1700-1712", "targets": ["@I12@ Joana Trigueira"]}]), encoding="utf-8")
        self.says(self.search("GO"), "for Joana Trigueira, so it proves nothing")
        self.search("STOP", person=["Joana Trigueira"])

    def test_the_years_that_an_earlier_search_left_out_are_named(self) -> None:
        self.log("| 2026-11-02 | CNT14/3/7 | 1695-1705, images 1-88 | full size | not found, for Rosa Papoila | - |")
        self.says(self.search("STOP"), "for a person you look for, but not for 1706-1710")
        self.assertNotIn("but not for", json.dumps(self.search("STOP", years="1700-1705")))

    def test_a_short_last_year_counts(self) -> None:
        self.log("| 2026-11-02 | CNT14/3/7 | 1723-25, images 1-88 | full size | not found, for Rosa Papoila | - |")
        for years in ("1720-24", "1724-1730", "1720s"):
            self.says(self.search("STOP", years=years), "Searched before, for a person you look for")
        self.says(self.search("GO", years="1726-30"), "register:CNT14/003/0007:1726-1730", "| 1726-1730, pictures FIRST-LAST")
        self.says(self.search("STOP", years="1798-02"), "each with four figures")

    def test_a_register_without_a_code_is_found_by_its_words(self) -> None:
        self.log("| 2026-11-02 | Vila Nova, óbitos | 1700-1712 | page by page | not found | - |")
        self.search("STOP", register="Vila Nova obitos")
        self.search("GO", register="Vila Nova casamentos")

    def test_tasks_of_others_and_finished_tasks(self) -> None:
        lease = rt.claim_task(self.vault, owner="ana", question="Read CNT14/3/7, 1700-1710", resources=["register:CNT14/3/7"])
        self.says(self.search("STOP", again="now at full size, images 1-140"), "Somebody works on this register now")
        self.search("GO", owner="ana")
        rt.release_task(self.vault, task_id=lease["task"]["task_id"], token=lease["token"], outcome="nothing", result="nobody called Papoila on images 1-60")
        self.says(self.search("STOP"), "A finished task covers this register", "Result: nobody called Papoila on images 1-60")
        self.search("GO", again="images 61-140, which nobody read")
        self.search("GO", person=["Ivo Melro"])

    def test_the_reservation_after_an_earlier_search_works_as_printed(self) -> None:
        lease = rt.claim_task(self.vault, owner="rui", question="Read CNT14/3/7", resources=["register:CNT14/3/7:m0010-m0040"])
        rt.release_task(self.vault, task_id=lease["task"]["task_id"], owner="rui", outcome="nothing", result="nobody called Papoila on images 10-40")
        self.search("STOP", owner="ana", pages="m0030-m0060")
        command = next(c for c in self.search("GO", owner="ana", pages="m0030-m0060", again="now at full size, it's sharper")["next"] if "task claim" in c)
        self.assertIn(f"--after {lease['task']['task_id']} --new", command)
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(rt.main(pc.words(command)[2:]), 0)
        self.assertEqual(json.loads(out.getvalue())["task"]["after"]["new"], "now at full size, it's sharper")

    def test_somebody_in_another_part_of_the_book_does_not_stop_you(self) -> None:
        rt.claim_task(self.vault, owner="ana", question="Weddings", resources=["register:PT/AUC/PAR/CNT14/3/7:m0041-m0060"])
        self.says(self.search("GO", pages="m0010-m0040"), "Another part of this register is reserved now", "of ana")
        self.says(self.search("STOP", pages="m0060-m0070"), "Somebody works on this register now")
        self.says(self.search("STOP"), "If you know the pictures of these years", f"{hio.quoted('Rosa Papoila')} --pages FIRST-LAST")
        rt.claim_task(self.vault, owner="rui", question="Weddings", resources=["register:CNT14/3/8:1700-1710"])
        self.search("GO", register="CNT14/3/8", years="1711-1720", pages="m0100-m0140")
        self.search("STOP", register="CNT14/3/8", years="1710-1720")

    def test_a_planned_run_and_the_last_note_of_an_abandoned_task_are_shown(self) -> None:
        rt.expect_run(self.vault, what="Second reading of CNT14/3/7, images 1-22", by="2099-01-03", owner="night-run")
        self.says(self.search("GO"), "Planned or put off, for this register", "of night-run (no result yet, due 2099-01-0")
        lease = rt.claim_task(self.vault, owner="rui", question="Weddings", resources=["register:CNT14/3/7:m0010-m0040"])["task"]["task_id"]
        rt.checkpoint_task(self.vault, task_id=lease, coverage="Images 10-25", outcome="no Papoila", next_check="Image 26")
        data = rt.load_tasks(self.vault)
        data["tasks"][-1]["expires_utc"] = "2026-01-04T10:00:00Z"
        hio.write_json_atomic(self.vault / "tasks.json", data)
        self.says(self.search("STOP"), "An earlier session stopped without a result", "Last note: Images 10-25 | no Papoila | Image 26")

    def test_what_you_hold_already_is_not_reserved_again(self) -> None:
        rt.claim_task(self.vault, owner="ana", question="Weddings", resources=["register:CNT14/3/7:m0010-m0040"])
        result = self.search("GO", owner="ana", pages="m0010-m0040")
        self.says(result, "You hold this already")
        self.assertNotIn("task claim", json.dumps(result["next"]))

    def test_notes_and_saved_pictures_are_named(self) -> None:
        self.file("vault/stage_a/village.md", "# Vila Nova\n\n- CNT14/3/7 image 12 names Rosa Papoila.\n")
        self.file("vault/primaries/CNT14_003_0007/m0012.jpg", png(10, 10))
        self.says(self.search("GO"), "stage_a/village.md:3", "already saved: 1")

    def test_a_wrong_shelf_code_stops_only_for_its_own_place(self) -> None:
        self.says(self.search("STOP", register="Liceia MMV07/001/0002"), "MMV05")
        self.says(self.search("GO", register="MMV07/001/0002"), "MMV05")

    def test_a_log_in_another_encoding_is_named_with_its_line(self) -> None:
        log = self.vault / "Negative_Searches.md"
        lines = log.read_bytes().count(b"\n")
        log.write_bytes(log.read_bytes() + "| 2026-12-01 | CNT14/3/7 | 1700-1710 | não encontrado |\n".encode("cp1252"))
        self.says(self.search("STOP"), f"Line {lines + 1} of {log} holds letters that are not UTF-8", "save it as UTF-8")

    def test_years_and_log_are_needed(self) -> None:
        self.search("STOP", years="long ago")
        (self.vault / "Negative_Searches.md").unlink()
        self.says(self.search("STOP"), "archivist init")


class ReadTests(GateCase):
    CROP, PAGE = "c" * 64, "b" * 64

    def setUp(self) -> None:
        super().setUp()
        for model, reading in (("Gemini 4 Neon", "Pires"), ("Claude Opus 5.5", "Peres")):
            self.record("closed-0077", self.CROP, model, reading, image_id="CNT14_3_7_m0077", field_scope="entry 3, surname of the groom")

    def record(self, span: str, sha: str, model: str, reading: str, **more) -> None:
        pf.record_attempt(
            self.vault, **{"span_id": span, "source_id": "CNT14/3/7", "image_sha256": sha, "model_id": model, "reading": reading, "technique": "3x crop",
                           "confidence_level": "medium", "confidence_score": 0.6, "confidence_rationale": "pale ink", **more})

    def test_a_closed_passage_is_found_by_hash_and_by_page_name(self) -> None:
        self.says(self.before("read", "STOP", sha256=self.CROP.upper(), page="anything 5"), "closed-0077", "the same picture")
        for page in ("m0077", "00077", "image 77"):
            result = self.before("read", "STOP", sha256=self.PAGE, page=page)
            self.says(result, "closed-0077", "another picture of a page with this name", "archivist paleo settle")
            self.assertNotIn("Peres", json.dumps(result))
        self.before("read", "GO", sha256=self.PAGE, page="m0078")

    def test_another_passage_or_another_book_may_be_read(self) -> None:
        self.before("read", "GO", sha256=self.PAGE, page="m0077", other_than=["closed-0077"])
        self.before("read", "STOP", sha256=self.PAGE, page="m0077", other_than=["closed-0077", "typo"])
        self.before("read", "GO", sha256=self.PAGE, page="m0077", register="CNT14/3/8")
        self.before("read", "STOP", sha256=self.PAGE, page="m0077", register="CNT14/003/0007")

    def test_the_number_of_an_act_or_a_picture_is_no_other_book(self) -> None:
        facts = {"sha256": self.PAGE, "page": "m0090", "register": "CNT14/3/7", "model": "Claude Opus 5.5"}
        self.record("CNT15-3-7-m0090", self.CROP[:-1] + "8", "Claude Opus 5.5", "1761", source_id="Moinho Velho, baptisms", image_id="m0090")
        self.before("read", "GO", **facts)
        for number, (span, image, place) in enumerate((("mill-m0090-act3", "m0090", "entry 3"), ("mill-1", "img90", "entry 3"), ("mill-2", "m0090", "act3 line5"))):
            with self.subTest(span):
                self.record(span, f"{number}{self.CROP[1:]}", "Claude Opus 5.5", "1761", source_id="Moinho Velho, baptisms", image_id=image, field_scope=place)
                self.says(self.before("read", "STOP", **facts), span, "A model of the same family has read this passage")
                facts["other_than"] = [*facts.get("other_than", []), span]
                self.before("read", "GO", **facts)

    def test_an_open_passage_allows_one_reading_by_another_family(self) -> None:
        self.record("open-0090", self.CROP[:-1] + "9", "Gemini 4 Neon", "1761", image_id="m0090")
        facts = {"sha256": self.PAGE, "page": "m0090"}
        self.says(self.before("read", "STOP", **facts), "--model MODEL")
        self.says(self.before("read", "STOP", model="Gemini 4 Pro", **facts), "no new evidence", "better_capture")
        result = self.before("read", "GO", model="claude-fable-5-2", **facts)
        self.says(result, "Do not look at the earlier reading", f"--image-sha256 {self.PAGE}")
        self.assertNotIn("1761", json.dumps(result))

    def test_a_name_that_tells_the_reading_is_pointed_out(self) -> None:
        self.record("open-0090", self.CROP[:-1] + "9", "Gemini 4 Neon", "1761", image_id="m0090")
        ledger = pf.load_ledger(self.vault)
        ledger["spans"][-1]["span_id"] = "bapt-1761-m0090"
        pf.save_ledger(self.vault, ledger)
        self.says(self.before("read", "GO", sha256=self.PAGE, page="m0090", model="claude-fable-5-2"), "must log the reading with --knew-the-answer yes")

    def test_the_picture_must_be_a_picture(self) -> None:
        page = self.file("m0012.jpg", "<html>Service unavailable</html>")
        self.says(self.before("read", "STOP", image=str(page), page="m0012"), "is not a picture")
        page.write_bytes(png(3000, 2000))
        sha = hio.sha256_bytes(page.read_bytes())
        self.assertEqual(self.before("read", "GO", image=str(page), page="m0012")["facts"]["image_sha256"], sha)
        self.says(self.before("read", "STOP", image=str(page), page="m0012", sha256=self.CROP), "another hash")
        self.says(self.before("read", "STOP", page="m0012", sha256=hio.sha256_bytes(b"")), "empty file")
        self.before("read", "STOP", page="m0012", sha256="abc")
        self.before("read", "STOP", page="the page", sha256=sha)

    def test_a_small_picture_cannot_show_that_a_name_is_missing(self) -> None:
        page = self.file("m0012.png", png(600, 400))
        self.says(self.before("read", "GO", image=str(page), page="m0012"), "too small to search a page")

    def test_a_short_read_stops(self) -> None:
        page = self.file("m0012.png", png(3000, 2000))
        with short_read_of(page), mock.patch("time.sleep"):
            self.says(self.before("read", "STOP", image=str(page), page="m0012"), "NOT empty")

    def test_notes_about_the_page_and_a_weak_model(self) -> None:
        self.file("vault/stage_a/village.md", "- CNT14/3/7, m0012: Rosa, daughter of Tomé.\n")
        result = self.before("read", "GO", sha256=self.PAGE, page="m0012", register="CNT14/3/7", model="Gemini 3.8 Flash")
        self.says(result, "stage_a/village.md:1", "first pass, not confirmed")
        self.assertNotIn("Tomé", json.dumps(result, ensure_ascii=False))

    def test_a_year_outside_the_book_needs_a_second_look(self) -> None:
        cards = self.file("vault/books.json", json.dumps({"CNT14/3/7": {"years": "1683-1715"}}))
        crop = self.file("CNT14-3-7_m0012.png", png(3000, 2000))
        for road in (
            {"sha256": self.PAGE, "page": "m0012", "register": "PT/AUC/PAR/CNT14/003/0007"}, {"image": str(crop), "page": "m0012"},
            {"sha256": self.PAGE, "page": "CNT14-3-7 m0012"}, {"sha256": self.CROP, "page": "m0077", "other_than": ["closed-0077"]},
        ):
            with self.subTest(road):
                self.says(self.before("read", "ASK", years="1671", **road), "This book covers 1683 to 1715 (books.json:1). You look for 1671", "archivist before search --vault", "--years 1671 --person NAME")
                self.says(self.before("read", "GO", years="1670-1690", **road), "If you read another year there, it is misread")
                self.says(self.before("read", "GO", **road), "This book covers 1683 to 1715")
        self.before("read", "STOP", sha256=self.PAGE, page="m0012", register="CNT14/3/7", years="soon")
        self.says(self.before("read", "GO", sha256=self.PAGE, page="m0012", register="CNT14/3/8", years="1671"), "so 1671 was not compared")
        cards.write_text("{", encoding="utf-8")
        self.says(self.before("read", "STOP", sha256=self.PAGE, page="m0012", register="CNT14/3/7"), "books.json")

    def test_a_vault_without_a_ledger_stops(self) -> None:
        (self.vault / "Paleographic_Freeze_Ledger.json").unlink()
        self.before("read", "STOP", sha256=self.PAGE, page="m0012")


class LinkTests(GateCase):
    ACT = "act=Baptism, CNT14/3/7, f. 24v, image 12"
    HAMLET = "hamlet=Moinho Velho in the act and in the tax roll of 1701"
    PARENTS = "parents=both named in the act, CNT14/3/7, f. 24v"
    WHO = "One other Rosa Papoila, born 1690, parents named in another act"

    def link(self, expected: str, *evidence: str, **facts) -> dict:
        return self.before("link", expected, **{
            "person": ["Rosa Papoila", "Tomé Papoila"], "relation": "child-of", "namesakes": self.WHO, "evidence": list(evidence), **facts})

    def test_name_and_date_or_a_tree_never_join_two_people(self) -> None:
        self.says(self.link("STOP", "name=same", "date=same year"), "equal name, date or place")
        self.says(self.link("STOP", "tree=somebody's tree"), "one witness")
        self.says(self.link("STOP", "act=Online family tree of J. S., 2019, no. 12345"), "counts as a tree")
        self.says(self.link("STOP", "act=Claude read it on image 12 in 2026"), "not a source")
        self.says(self.link("STOP", "act=the baptism"), "does not say where")
        self.says(self.link("STOP", "guess=because 12 of them fit well"), "Unknown kind")
        self.says(self.link("STOP", "godparents=the same two in 1701 and 1703"), "served many families")

    def test_an_act_with_one_more_fact_is_enough_and_weaker_evidence_needs_a_person(self) -> None:
        self.says(self.link("GO", self.ACT, self.HAMLET), "proposal")
        self.link("ASK", "index=Index of baptisms 1700-1710")
        self.link("ASK", "dna=shared segment, 40 cM")
        self.link("ASK", "parents=both named in the will of 1722, book 4, f. 8", "village=same farm in the tax roll of 1721")
        self.link("ASK", self.ACT, self.HAMLET, against="the mother has another surname")
        for nothing in ("none", "None known.", "nothing found so far", "no contradictions found", "nothing speaks against it", "n/a"):
            self.link("GO", self.ACT, self.HAMLET, against=nothing)
        for something in ("no father is named", "none of the dates fits", "nothing but the mother's name"):
            self.link("ASK", self.ACT, self.HAMLET, against=something)

    def test_a_person_called_claude_is_no_model(self) -> None:
        for act in ("Baptism of Claude Morel", "Wedding of Jean-Claude and Anne", "Burial of Claude de La Tour", "Baptism of Claude DUPONT"):
            self.link("GO", f"act={act}, AD69 4E 1234, f. 24v", self.HAMLET)
        for act in ("Read by Claude", "Claude Opus 5.6", "Claude Code", "Claude AD69", "Reading of claude", "Gemini on Claude Morel"):
            self.says(self.link("STOP", f"act={act}, 4E 1234, f. 24v", self.HAMLET), "cites an AI model")
        self.says(self.link("STOP", "act=Baptism of Claude, son of Jean Morel, f. 24v", self.HAMLET), "If Claude is a person in the act, write the whole name.")

    def test_an_act_joins_names_and_one_more_fact_joins_people(self) -> None:
        self.says(self.link("STOP", self.ACT), "Which facts show that they are these two people?")
        self.link("STOP", self.ACT, "date=same year", "godparents=the same two in 1701 and 1703")
        for fact in ("village=Moinho Velho, tax roll of 1701", "by-name=o Melro, burial of 1750, f. 3", "spouse=named in the burial of 1750, f. 3"):
            with self.subTest(fact=fact):
                self.link("GO", self.ACT, fact)

    def test_one_person_needs_two_kinds_of_facts(self) -> None:
        self.link("ASK", "spouse=named in the burial of 1750, f. 3", relation="same-as")
        self.link("ASK", "spouse=named in the burial of 1750, f. 3", "godparents=the same two in 1701 and 1703", relation="same-as")
        self.link("GO", "spouse=named in the burial of 1750, f. 3", "parents=named in the wedding of 1720, f. 9", relation="same-as")

    def test_two_people_a_relation_and_namesakes(self) -> None:
        self.link("STOP", self.ACT, person=["Rosa Papoila"])
        self.link("STOP", self.ACT, person=["Rosa Papoila", "Rosa Papoila"])
        self.link("STOP", self.ACT, relation="cousin")
        self.says(self.link("STOP", self.ACT, namesakes="one other"), "--namesakes is too short")

    def test_the_printed_examples_are_no_evidence(self) -> None:
        for evidence, namesakes in (
            ((self.ACT, self.HAMLET), "WHO ELSE, AND WHY NOT"), ((self.ACT, self.HAMLET), "none"), ((self.ACT, "hamlet=CITATION"), self.WHO),
            (("act=CITATION 1", self.HAMLET), self.WHO), ((self.ACT, "hamlet=same as above"), self.WHO),
        ):
            with self.subTest(evidence=evidence, namesakes=namesakes):
                result = self.link("STOP", *evidence, namesakes=namesakes)
                self.says(result, "For example: --")
                self.send_back(result)
        self.says(self.link("STOP", self.ACT, "hamlet=n/a"), f"--evidence {hio.quoted(self.ACT)} --evidence hamlet=CITATION")
        self.link("GO", self.ACT, self.HAMLET, namesakes=self.WHO)

    def tree(self, *records: str) -> str:
        return str(self.file("tree.ged", gedcom(*records)))

    def test_the_tree_shows_namesakes_dates_and_present_links(self) -> None:
        tree = self.tree(
            person("C", "Rosa /Papoila/", "F", "BIRT 3 MAY 1700"), person("D", "Rosa /Papoila/", "F", "BIRT 9 JUN 1705"),
            person("F", "Tomé /Papoila/", "M", "BIRT 1670"), person("Y", "Ivo /Papoila/", "M", "BIRT 1698"),
            person("G", "Rui /Cotovia/", "M", "BIRT 1672"), person("S", "Inês /Cotovia/", "F", "BIRT 1701"),
            family("F1", "G", "", "S"),
        )
        proof, two = (self.ACT, self.HAMLET), {"gedcom": tree}
        self.says(self.link("STOP", *proof, person=["@C@", "@F@"], **two), "Same name as @C@ Rosa Papoila", "@D@")
        self.link("GO", *proof, person=["@C@", "@F@"], namesakes="@D@ is a sister, baptised 1705", **two)
        self.says(self.link("STOP", *proof, person=["@C@", "@Y@"], namesakes="@D@ is a sister, baptised 1705", **two), "With this link")
        self.says(self.link("ASK", *proof, person=["@S@", "@F@"], **two), "already has a father", "@G@")
        self.says(self.link("STOP", *proof, person=["@S@", "@G@"], **two), "already linked as a parent")
        self.says(self.link("STOP", *proof, person=["@C@", "@X9@"], **two), "Not in this tree")
        self.says(self.link("STOP", self.ACT, "parents=named in the wedding of 1720, f. 9", person=["@S@", "@G@"], relation="same-as", **two), "cannot be one person")

    def test_a_new_link_through_somebody_without_a_date(self) -> None:
        """Her father would have been born in 1850, and her own daughter in 1860. She has no date herself. An older mistake in the same family hides nothing."""
        for name, more in (("only this", []), ("an older one", [person("N", "Rui /Melro/", "M", "BIRT 1858"), person("O", "Eva /Melro/", "F"), family("F3", "N", "", "O"), family("F4", "", "O", "K")])):
            tree = self.tree(
                person("C", "Rosa /Papoila/", "F"), person("F", "Tomé /Papoila/", "M", "BIRT 1850"), person("K", "Ana /Melro/", "F", "BIRT 1860"), family("F2", "", "C", "K"), *more)
            with self.subTest(name):
                self.says(
                    self.link("STOP", self.ACT, self.HAMLET, gedcom=tree, person=["@C@", "@F@"], namesakes="nobody else of this name"),
                    "With this link: These dates do not fit together: @F@ Tomé Papoila (born 1850), father of @C@ Rosa Papoila (no date), mother of @K@ Ana Melro (born 1860).")

    def test_a_couple_that_can_never_have_met(self) -> None:
        """He died before she was born, or her son was born a hundred years after his death. More than 50 years between the two births is only a question."""
        def answer(expected: str, man: str, woman: str, *more: str) -> dict:
            tree = self.tree(person("M", "Gil /Melro/", "M", *filter(None, [man])), person("W", "Ana /Gaio/", "F", *filter(None, [woman])), *more)
            return self.link(expected, self.ACT, self.PARENTS, gedcom=tree, person=["@M@", "@W@"], relation="spouse-of")

        self.says(answer("STOP", "DEAT 1700", "BIRT 1750"), "With this link: These dates do not fit together: @W@ Ana Gaio (born 1750), wife of @M@ Gil Melro (died 1700).")
        self.says(answer("STOP", "BIRT 1700", "BIRT 1880"), "These dates do not fit together", "were born 179 years apart")
        self.says(answer("STOP", "DEAT 1700", "", person("C", "Ivo /Melro/", "M", "BIRT 1800"), family("F", "", "W", "C")), "@C@ Ivo Melro (born 1800), child of @W@ Ana Gaio (no date), wife of @M@")
        self.says(answer("ASK", "BIRT 1700", "BIRT 1752"), "@M@ Gil Melro and @W@ Ana Gaio were born 51 years apart.", "from another generation?")
        self.assertNotIn("years apart", json.dumps(answer("GO", "BIRT 1700", "BIRT 1750")))
        living = answer("ASK", "BIRT 1830", "BIRT 1950")
        self.says(living, "were born more than 50 years apart")
        self.assertNotIn("119", json.dumps(living))

    def test_a_parent_who_may_be_living_and_a_child_of_long_ago(self) -> None:
        """Whoever is living was born less than 110 years ago. So this is a question, and the answer shows no date of the parent."""
        tree = self.tree(person("C", "Ivo /Melro/", "M", "BIRT 1850", "DEAT 1900"), person("L", "Lia /Papoila/", "F", "CENS 1976"))
        result = self.link("ASK", self.ACT, self.HAMLET, gedcom=tree, person=["@C@", "@L@"], namesakes="nobody else of this name")
        self.says(result, "With this link: These dates do not fit together: @L@ (possibly living), mother of @C@ Ivo Melro (born 1850). If the first one is living, the last one was born in",
                  "One date or one link is wrong, or the first one died long ago.")
        self.assertNotIn("1976", json.dumps(result))
        self.assertNotIn("Lia", json.dumps(result))

    def test_a_new_link_beside_somebody_who_may_be_living(self) -> None:
        """Born four months after the sister. Her date is hidden, so the answer says only that something is too close."""
        def answer(death: str) -> dict:
            tree = self.tree(
                person("C", "Rosa /Papoila/", "F", "BIRT 1 JUN 1971", "DEAT 1999"), person("M", "Eva /Melro/", "F", "BIRT 1946", "DEAT 1999"),
                person("B", "Ana /Papoila/", "F", "BIRT 1 OCT 1971", *([death] if death else [])), family("F", "", "M", "B"))
            return self.link("STOP" if death else "ASK", self.ACT, self.HAMLET, gedcom=tree, person=["@C@", "@M@"], namesakes="nobody else of this name")

        self.says(answer("DEAT 1998"), "With this link: @C@ Rosa Papoila", "are 122 days apart")
        hidden = answer("")
        self.says(hidden, "With this link, a date of somebody who may be living is equal or too close to another one in the family.")
        self.assertNotIn("apart", json.dumps(hidden))

    def test_a_namesake_with_a_hyphen_in_the_number_can_be_named(self) -> None:
        tree = self.tree(
            person("KWZ1-AB2", "Rosa /Papoila/", "F", "BIRT 1700"), person("KWZ1-AB23", "Rosa /Papoila/", "F", "BIRT 1705"), person("F", "Tomé /Papoila/", "M", "BIRT 1670"),
        )
        two = {"gedcom": tree, "person": ["@KWZ1-AB2@", "@F@"]}
        self.link("GO", self.ACT, self.HAMLET, namesakes="kwz1-ab23 is a sister, baptised 1705", **two)
        for other in ("KWZ1-AB2 is the person herself", "KWZ1-AB234 is a sister, baptised 1705"):
            self.says(self.link("STOP", self.ACT, self.HAMLET, namesakes=other, **two), "not mentioned in --namesakes: @KWZ1-AB23@")

    def test_a_dead_child_and_a_later_one_of_the_same_name(self) -> None:
        tree = self.tree(
            person("H", "Tomé /Papoila/", "M", "BIRT 1700"), person("W", "Zita /Melro/", "F", "BIRT 1702"), person("L", "Rosa /Papoila/", "F", "BIRT 3 MAY 1726", "DEAT 9 MAY 1727"),
            person("C", "Rosa /Papoila/", "F", "BIRT 8 AUG 1728"), family("F1", "H", "W", "L", wedding="4 MAY 1725"),
        )
        who, proof = "@L@ is the elder sister, died 1727, burials f. 30", ("parents=named in the wedding of 1750, f. 9", "spouse=named in the burial of 1780, f. 3")
        self.says(self.link("STOP", *proof, person=["@C@", "@L@"], relation="same-as", gedcom=tree), "cannot be one person")
        self.link("GO", self.ACT, self.PARENTS, person=["@C@", "@H@"], gedcom=tree, namesakes=who)

    def joined(self, expected: str, *records: str) -> dict:
        """Two records, @A@ and @B@, as one person."""
        proof = "parents=named in the wedding of 1750, f. 9", "spouse=named in the burial of 1780, f. 3"
        return self.link(expected, *proof, person=["@A@", "@B@"], relation="same-as", gedcom=self.tree(*records), namesakes="Nobody else of this name in the books of 1690 to 1760")

    def test_two_records_are_joined_on_trial(self) -> None:
        """One record has the birth, the other one a wedding or children. Each of them is right, and together they are impossible."""
        def man(xref: str, *facts: str) -> str:
            return person(xref, "Tomé /Papoila/", "M", *facts)

        def child(name: str, *facts: str) -> str:
            return person("C", f"{name} /Papoila/", "F", *facts)

        wife, his = person("W", "Zita /Melro/", "F"), family("F", "B", "W", "C")
        self.says(self.joined("STOP", man("A", "BIRT 31 OCT 1722"), man("B"), wife, family("F", "B", "W", wedding="12 MAY 1723")), "As one person: @A@ Tomé Papoila (born 31 OCT 1722) was at most 0 at the wedding (12 MAY 1723)")
        self.says(self.joined("STOP", man("A", "BIRT 1700"), man("B"), wife, child("Rosa", "BIRT 1690"), his), "As one person: Age of the father @A@ Tomé Papoila (born 1700) does not fit", "not yet born")
        self.says(self.joined("STOP", man("A", "DEAT 1720"), man("B"), wife, child("Rosa", "BIRT 1730"), his), "As one person: The father @A@ Tomé Papoila (died 1720) was dead at the birth")
        parents = person("H", "Rui /Papoila/", "M"), person("M", "Inês /Cotovia/", "F")
        self.says(self.joined("STOP", man("A"), man("B"), *parents, child("Rosa"), family("F1", "H", "M", "A", "C"), family("F2", "B", "C")), "As one person: ", "have the same parents")
        line = [person("C", "Rui /Papoila/", "M"), person("D", "Gil /Papoila/", "M"), person("E", "Ivo /Papoila/", "M")]
        line += [family("F1", "A", "", "C"), family("F2", "C", "", "D"), family("F3", "D", "", "E"), family("F4", "E", "", "B")]
        self.says(self.joined("STOP", man("A"), man("B"), *line), "As one person: ", "own ancestor")
        self.joined("GO", man("A", "BIRT 31 OCT 1700"), man("B"), wife, child("Rosa", "BIRT 1730"), his)
        # @A@ is no child of @B@, so nobody asks in which marriage he was born
        mother = person("W", "Zita /Melro/", "F", "BIRT 1705", "DEAT 1770")
        self.assertEqual(self.joined("GO", man("A", "BIRT 1700"), man("B"), mother, child("Rosa", "BIRT 1730", "DEAT 1790"), his)["reasons"], [])

    def test_an_old_fault_of_one_record_is_not_blamed_on_the_link(self) -> None:
        for facts in ((), ("DEAT 1770",)):  # without any date @A@ may be living, and then the finding hides its dates
            with self.subTest(facts):
                result = self.joined("GO", person("A", "Tomé /Papoila/", "M", *facts), person("B", "Tomé /Papoila/", "M", "BIRT 3 MAY 1700", "BAPM 1 MAY 1700"))
                self.assertNotIn("As one person", str(result["reasons"]))

    def test_two_wives_are_two_people_also_with_one_first_name(self) -> None:
        """Two records of one wife have one name. Two wives with other surnames and other parents are two weddings of one man within a week."""
        records = [record for n, surname, father, day in (("A", "Melro", "Ivo", "3 MAY 1725"), ("B", "Cotovia", "Gil", "10 MAY 1725")) for record in (
            person(n, "Tomé /Papoila/", "M"), person(f"W{n}", f"Zita /{surname}/", "F", "+1 DEAT Y"), person(f"P{n}", f"{father} /{surname}/", "M"),
            family(f"G{n}", f"P{n}", "", f"W{n}"), family(f"F{n}", n, f"W{n}", wedding=day))]
        result = self.joined("ASK", *records)
        self.says(result, "As one person: @A@ Tomé Papoila married @WA@ Zita Melro on 3 MAY 1725 and @WB@ Zita Cotovia only 7 days later, and no death stands between the two.")
        self.assertNotIn("stand in one family", str(result["reasons"]))

    def test_father_and_son_of_one_name_are_not_one_person_entered_twice(self) -> None:
        records = (
            person("F", "Rui /Papoila/", "M", "DEAT 1750"), person("A", "Tomé /Papoila/", "M", "BIRT 1700", "DEAT 3 MAY 1740"), family("F0", "F", "", "A"),
            person("B", "Tomé /Papoila/", "M"), person("C", "Tomé /Papoila/", "M", "BIRT 1725", "DEAT 3 MAY 1740"), family("F1", "B", "", "C"))
        proof = "parents=named in the wedding of 1750, f. 9", "spouse=named in the burial of 1780, f. 3"
        result = self.link("ASK", *proof, person=["@A@", "@B@"], relation="same-as", gedcom=self.tree(*records), namesakes="@C@ is the son, born in 1725")
        self.says(result, "As one person: ", "3 MAY 1740")
        self.assertNotIn("stand in one family", str(result["reasons"]))

    def test_only_one_of_two_records_has_a_father(self) -> None:
        for child in "AB":
            with self.subTest(child):
                result = self.joined("GO", person("F", "Rui /Papoila/", "M", "DEAT 1750"), person("A", "Tomé /Papoila/", "M", "DEAT 1790"), person("B", "Tomé /Papoila/", "M", "DEAT 1790"), family("F0", "F", "", child))
                self.assertEqual(result["reasons"], [])

    def test_the_wife_and_the_child_can_stand_twice_as_well(self) -> None:
        records = [record for n, day in (("A", "BIRT 3 MAY 1730"), ("B", "BAPM 12 MAY 1730")) for record in (
            person(n, "Tomé /Papoila/", "M", *["BIRT 1700"] * (n == "A")), person(f"W{n}", "Zita /Melro/", "F", "DEAT 1760"), person(f"C{n}", "Rosa /Papoila/", "F", day), family(f"F{n}", n, f"W{n}", f"C{n}"))]
        self.says(self.joined("GO", *records), "Then @WA@ Zita Melro and @WB@ Zita Melro stand in one family. Are these two records of one person as well?", "If not, @A@ Tomé Papoila and @B@ Tomé Papoila are two people.")
        other = [record.replace("Zita", "Inês") if "@WB@ INDI" in record else record for record in records]
        self.says(self.joined("ASK", *other), "As one person: @A@ Tomé Papoila was with @WB@ Inês Melro by the first child")

    def test_two_records_with_other_parents(self) -> None:
        def parents(first: str, second: str, *years: str) -> dict:
            facts = [[f"BIRT {year}"] for year in years] or [["+1 DEAT Y"]] * 2
            return self.tree_with_fathers(person("X", first, "M", *facts[0]), person("Y", second, "M", *facts[1]))

        self.says(self.joined("STOP", *parents("Rui /Papoila/", "Gil /Papoila/")), "they have not the same father: @X@ Rui Papoila and @Y@ Gil Papoila", "correct a wrong link before you join")
        self.says(self.joined("GO", *parents("Rui /Papoila/", "Rui /Papoila/")), "Their fathers are two records as well: @X@ Rui Papoila and @Y@ Rui Papoila", "join them too")
        self.says(self.joined("ASK", *parents("Rui /Papoila/", "Rui /Papoila/", "1650", "1680")), "by the dates in this tree they are two people")
        self.says(self.joined("STOP", *parents("Rui /Papoila/", "Rui /Papoila/", "1650", "1720")), "As one person: These dates do not fit together")
        self.says(self.joined("ASK", *parents("Rui /Papoila/", "Rui /Lagarto/")), "Is this one father with two surnames? @X@ Rui Papoila and @Y@ Rui Lagarto")
        living = self.joined("GO", *parents("Rui /Gaio/", "Rui /Gaio/", "1950", "1650"))
        self.says(living, "Their fathers are two records as well: @X@")
        self.hides(living, "Rui", "Gaio", "1950")

    @staticmethod
    def tree_with_fathers(*fathers: str) -> tuple[str, ...]:
        return (*fathers, person("A", "Tomé /Papoila/", "M", "+1 DEAT Y"), person("B", "Tomé /Papoila/", "M", "+1 DEAT Y"), family("F1", "X", "", "A"), family("F2", "Y", "", "B"))

    def test_a_child_is_tried_in_each_marriage_of_the_parent(self) -> None:
        def link(expected: str, *second: str) -> dict:
            tree = self.tree(
                person("C", "Rosa /Papoila/", "F", "BIRT 3 MAY 1740"), person("H", "Tomé /Papoila/", "M", "BIRT 1700"), person("W", "Zita /Melro/", "F", "DEAT 1735"), person("V", "Inês /Cotovia/", "F"),
                family("F1", "H", "W", wedding="4 MAY 1725"), *second)
            return self.link(expected, self.ACT, self.PARENTS, person=["@C@", "@H@"], gedcom=tree)

        why = "@F1@: The mother @W@ Zita Melro (died 1735) was dead at the birth of the only child: @C@ Rosa Papoila (born 3 MAY 1740)"
        self.says(link("ASK"), f"This child does not fit the only marriage that @H@ Tomé Papoila has in this tree: {why}. Was there another marriage, or is this the wrong parent?")
        self.says(link("GO", family("F2", "H", "V", wedding="8 JAN 1737")), f"This child cannot belong to this marriage of @H@ Tomé Papoila: {why}.")

    def test_when_a_child_is_tried_in_a_marriage(self) -> None:
        def link(expected: str, born: str, *mother: str) -> str:
            tree = self.tree(
                person("C", "Rosa /Papoila/", "F", f"BIRT {born}"), person("H", "Tomé /Papoila/", "M", "BIRT 1700"), person("W", "Zita /Melro/", "F", *mother), family("F1", "H", "W", wedding="4 MAY 1725"))
            return "; ".join(reason["text"] for reason in self.link(expected, self.ACT, self.PARENTS, person=["@C@", "@H@"], gedcom=tree)["reasons"])

        marriage = "This child does not fit the only marriage"
        impossible = link("STOP", "1698", "DEAT 1735")  # the father is too young, so no marriage of his matters
        self.assertIn("With this link: ", impossible)
        self.assertNotIn(marriage, impossible)
        old = link("ASK", "1773", "DEAT 1735")  # a father of 73 is rare, and the wife was dead by then
        self.assertIn("With this link: ", old)
        self.assertIn(marriage, old)
        self.assertEqual(link("GO", "1742", "BIRT 1690", "DEAT 1780"), "")  # a mother of 51 is rare, and no error

    def test_a_child_who_died_as_a_father(self) -> None:
        """Without a birth date, the death of somebody with children still says something."""
        def link(expected: str, died: str) -> dict:
            tree = self.tree(
                person("C", "Gil /Papoila/", "M", f"DEAT {died}"), person("H", "Tomé /Papoila/", "M", "BIRT 4 MAY 1697"), person("D", "Zita /Papoila/", "F"), family("F1", "C", "", "D"))
            return self.link(expected, self.ACT, self.HAMLET, person=["@C@", "@H@"], gedcom=tree)

        self.says(link("STOP", "13 NOV 1719"), "With this link: These dates do not fit together", "(died 13 NOV 1719 as a father)")
        link("GO", "13 NOV 1749")

    def test_a_father_with_signs_of_life_long_after_the_child(self) -> None:
        """With the link the child of 1690 would count as possibly living. Then nothing was compared."""
        def link(expected: str, *last: str) -> dict:
            tree = self.tree(person("C", "Rui /Papoila/", "M", "BIRT 11 MAR 1690"), person("H", "Tomé /Papoila/", "M", *last))
            return self.link(expected, self.ACT, self.HAMLET, person=["@C@", "@H@"], gedcom=tree)

        self.says(link("STOP", "DEAT AFT 1850"), "With this link: These dates do not fit together")
        self.hides(link("ASK", "+1 RESI", "+2 DATE AFT 1850"), "1850")
        link("GO", "DEAT AFT 1750")

    def test_a_parent_who_married_twice_needs_the_name_of_the_other_parent(self) -> None:
        tree = self.tree(
            person("C", "Rosa /Papoila/", "F", "BIRT 3 MAY 1730"), person("H", "Tomé /Papoila/", "M", "BIRT 1700"),
            person("W", "Zita /Melro/", "F", "BIRT 1702", "DEAT 1735"), person("V", "Inês /Cotovia/", "F", "BIRT 1712"),
            family("F1", "H", "W", wedding="4 MAY 1725"), family("F2", "H", "V", wedding="8 JAN 1737"),
        )
        child = {"person": ["@C@", "@H@"], "gedcom": tree}
        self.says(self.link("STOP", self.ACT, self.HAMLET, **child), "married more than once", "@W@ Zita Melro (@F1@, 4 MAY 1725)", "@V@ Inês Cotovia (@F2@, 8 JAN 1737)")
        self.says(self.link("GO", self.ACT, self.PARENTS, **child), "and to no other")
        self.link("GO", self.ACT, self.HAMLET, person=["@C@", "@W@"], gedcom=tree)

    def test_the_child_may_be_in_the_tree_already(self) -> None:
        tree = self.tree(
            person("C", "Rosa /Papoila/", "F", "BIRT 3 MAY 1730"), person("H", "Tomé /Papoila/", "M", "BIRT 1700"),
            person("K", "Rosa Lagarto /Papoila/", "F", "BAPM 9 MAY 1730"), person("L", "Rosa /Papoila/", "F", "BIRT 1721", "DEAT 1722"), family("F1", "H", "", "K", "L"),
        )
        self.says(self.link("ASK", self.ACT, self.PARENTS, person=["@C@", "@H@"], gedcom=tree, namesakes="@L@ died in 1722, burials f. 30"), "a child of this name already: @K@", "Is it the same person?")

    def test_a_second_marriage_needs_the_end_of_the_first(self) -> None:
        def couple(*first_wife: str) -> str:
            return self.tree(
                person("H", "Tomé /Papoila/", "M", "BIRT 1700"), person("W", "Zita /Melro/", "F", "BIRT 1702", *first_wife),
                person("V", "Inês /Cotovia/", "F", "BIRT 1712"), family("F1", "H", "W", wedding="4 MAY 1725"),
            )
        new = {"person": ["@H@", "@V@"], "relation": "spouse-of"}
        self.says(self.link("ASK", self.ACT, self.PARENTS, gedcom=couple(), **new), "nothing shows how that marriage ended")
        self.says(self.link("GO", self.ACT, self.PARENTS, gedcom=couple("DEAT 1735"), **new), "must be later than that death")
        self.says(self.link("STOP", self.ACT, self.PARENTS, gedcom=couple(), person=["@W@", "@H@"], relation="spouse-of"), "already linked as a couple")

    def test_a_link_that_the_tree_itself_rules_out(self) -> None:
        tree = str(self.file("tree.ged", whole(
            person("G", "Tomé /Papoila/", "M", "DEAT 1770"), person("P", "Rui /Papoila/", "M", "DEAT 1790"), person("C", "Ivo /Papoila/", "M", "DEAT 1810"), person("S", "Zita /Papoila/", "F", "DEAT 1811"),
            person("W", "Rosa /Melro/", "F", "DEAT 1795"), person("H", "Ana /Papoila/", "F", "DEAT 1799"), person("X", "Inês /Cotovia/", "F", "DEAT 1812"), person("O", "Bras /Lagarto/", "M", "DEAT 1809"),
            family("F1", "G", "", "P"), family("F2", "P", "W", "C", "S"), family("F3", "G", "X", "H"),
        )))
        for one, other, relation, told in (
            ("C", "C", "same-as", "one record, @C@"), ("C", "C", "spouse-of", "one record, @C@"), ("G", "C", "child-of", "@G@ Tomé Papoila is an ancestor of @C@ Ivo Papoila"),
            ("G", "C", "same-as", "is an ancestor of"), ("S", "P", "spouse-of", "@P@ Rui Papoila is an ancestor of @S@ Zita Papoila"), ("G", "S", "spouse-of", "is an ancestor of"),
            ("C", "S", "spouse-of", "are brother or sister"), ("P", "H", "spouse-of", "are brother or sister"), ("W", "P", "child-of", "@W@ Rosa Melro and @P@ Rui Papoila are a couple"),
        ):
            with self.subTest(f"{one} {relation} {other}"):
                self.says(self.link("STOP", self.ACT, self.PARENTS, person=[f"@{one}@", other], relation=relation, gedcom=tree), told)
        for one, other, relation in (("C", "X", "spouse-of"), ("O", "S", "spouse-of"), ("O", "G", "child-of")):
            with self.subTest(f"{one} {relation} {other}"):
                self.assertNotIn("In this tree", json.dumps(self.link("GO", self.ACT, self.PARENTS, person=[f"@{one}@", other], relation=relation, gedcom=tree)))

    def test_a_doubt_in_the_notes_asks_before_the_link(self) -> None:
        def ask(expected: str, relation: str = "child-of", child: str = "", father: str = "", home: str = "", marriage: str = "", own_home: str = "") -> dict:
            def note(text: str) -> tuple:
                return (f"1 NOTE {text}",) if text else ()
            tree = self.tree(
                person("C", "Rosa /Papoila/", "F", "BIRT 3 MAY 1730", *("+" + line for line in note(child))), person("H", "Tomé /Papoila/", "M", "BIRT 1700", *("+" + line for line in note(father))),
                person("W", "Zita /Melro/", "F", "BIRT 1702"), person("G", "Rui /Papoila/", "M", "BIRT 1660"),
                family("F0", "", "", "C", extra=note(home)), family("F1", "H", "W", wedding="4 MAY 1725", extra=note(marriage)), family("F2", "G", "", "H", extra=note(own_home)),
            )
            return self.link(expected, self.ACT, self.PARENTS, person=["@C@", "@H@"], relation=relation, gedcom=tree)

        ask("GO")
        ask("GO", child="Baptism, image 12. The conflict was settled by the burial of 1780.")
        result = ask("ASK", child="Baptism, image 12. On hold: the father is disputed.")
        self.says(result, "The notes on @C@ Rosa Papoila hold a doubt: \"On hold: the father is disputed.\"", "let a person decide")
        self.assertEqual([shlex.split(command)[-1] for command in result["next"]], ["Rosa Papoila", "Tomé Papoila"])
        self.says(ask("ASK", father="Dois homens deste nome em 1700."), "@H@ Tomé Papoila", "Dois homens deste nome")
        self.says(ask("ASK", home="Parents not proved."), "the family @F0@")
        self.says(ask("ASK", marriage="The wedding is a candidate only."), "the family @F1@")
        ask("GO", own_home="His own parents are not proved.")

        # A doubt about something else does not stop the work, but it is shown.
        self.says(ask("GO", child="Burial of 9 May 1790 probably, the leaf is torn."), "a doubt about something else: \"Burial of 9 May 1790 probably")
        self.says(ask("GO", father="His father is uncertain."), "@H@ Tomé Papoila hold a doubt about something else")
        self.says(ask("ASK", child="Burial of 9 May 1790 probably. Another person may be the father."), "\"Another person may be the father.\"")
        self.says(ask("GO", child="Her wedding of 1755 is unconfirmed."), "something else")
        self.says(ask("GO", marriage="The day may be the ninth."), "the family @F1@ hold a doubt about something else")
        self.says(ask("ASK", relation="spouse-of", child="Her wedding of 1755 is unconfirmed."), "@C@ Rosa Papoila hold a doubt: ")

    def test_a_child_that_died_cannot_marry(self) -> None:
        tree = self.tree(person("C", "Rosa /Papoila/", "F", "BIRT 3 MAY 1730", "DEAT 9 JUN 1733"), person("H", "Rui /Cotovia/", "M", "BIRT 1725"))
        self.says(self.link("STOP", self.ACT, self.PARENTS, person=["@C@", "@H@"], relation="spouse-of", gedcom=tree), "died before the age of 12")

    def test_both_people_of_a_couple_are_checked_whatever_their_sex(self) -> None:
        for one, other in (("", ""), ("M", "M"), ("F", "F"), ("U", "U"), ("", "M")):
            tree = self.tree(person("C", "Rosa /Papoila/", one, "BIRT 3 MAY 1730", "DEAT 9 JUN 1733"), person("H", "Rui /Cotovia/", other, "BIRT 1725"), person("G", "Ivo /Melro/", one, "BIRT 1728"))
            for people in (["@C@", "@H@"], ["@H@", "@C@"]):
                with self.subTest(sexes=(one, other), people=people):
                    self.says(self.link("STOP", self.ACT, self.PARENTS, person=people, relation="spouse-of", gedcom=tree), "@C@ Rosa Papoila died before the age of 12")
            same = one == other != "" and one != "U"
            result = self.link("ASK" if same else "GO", self.ACT, self.PARENTS, person=["@G@", "@H@"], relation="spouse-of", gedcom=tree)
            self.assertIs("Is one of them the wrong person" in json.dumps(result), same)

    def test_living_people_stay_unnamed(self) -> None:
        tree = self.tree(person("C", "Graça /Cotovia/", "F", "BIRT 3 MAY 1990", "+1 NOTE The father is not proved, she says."), person("F", "Hélder /Cotovia/", "M", "BIRT 1960"))
        result = self.link("GO", self.ACT, self.HAMLET, person=["@C@", "@F@"], gedcom=tree)
        self.says(result, "were not searched for doubts")
        self.hides(result, "Graça", "Hélder", "1990", "she says")
        tree = self.tree(person("C", "Graça /Cotovia/", "F", "BIRT 3 MAY 1990"), person("F", "Hélder /Cotovia/", "M", "BIRT 1960", "DEAT 2001", "+1 NOTE Two men of this name."))
        result = self.link("ASK", self.ACT, self.HAMLET, person=["@C@", "@F@"], gedcom=tree)
        self.assertEqual([shlex.split(command)[-1] for command in result["next"]], ["Hélder Cotovia"])
        self.assertNotIn("Graça", json.dumps(result, ensure_ascii=False))

    def test_a_living_namesake_is_only_counted(self) -> None:
        """Somebody dead has the name of the living one. So that name beside the number of the living one would give it away."""
        mother = person("M", "Rosa /Melro/", "F", "BIRT 1905", "DEAT 1990")
        tree = self.tree(person("L", "Lia /Ventoinha/", "F", "CENS 1950"), person("D", "Lia /Ventoinha/", "F", "BIRT 1930", "DEAT 1931"), mother)
        about_the_dead = self.link("STOP", self.ACT, self.HAMLET, person=["@D@", "@M@"], gedcom=tree)
        self.says(about_the_dead, "1 person who may be living has the name of @D@ Lia Ventoinha too. Look in your tree, and say in --namesakes, with the number of the record")
        self.assertEqual(about_the_dead["facts"]["namesakes_in_tree"], {"@D@": [], "@M@": []})
        self.hides(about_the_dead, "@L@")
        self.link("GO", self.ACT, self.HAMLET, person=["@D@", "@M@"], gedcom=tree, namesakes="@L@ was seen in 1950, the child of this act died in 1931")
        about_the_living = self.link("STOP", self.ACT, self.HAMLET, person=["@L@", "@M@"], gedcom=tree)
        self.says(about_the_living, "Same name as @L@ (possibly living), not mentioned in --namesakes: @D@ (born 1930, died 1931).")
        self.hides(about_the_living, "Lia", "Ventoinha")
        for evidence in ((self.PARENTS, "spouse=named in the burial of 1980, f. 3"), (self.ACT,)):
            self.hides(self.link("STOP", *evidence, person=["@D@", "@L@"], relation="same-as", gedcom=tree), "Lia", "Ventoinha")

    def test_a_living_child_of_the_same_name_is_only_counted(self) -> None:
        mother = person("M", "Rosa /Melro/", "F", "BIRT 1905", "DEAT 1990")
        living, dead = person("L", "Lia /Ventoinha/", "F", "CENS 1950"), person("D", "Lia Graça /Ventoinha/", "F", "BIRT 1930", "DEAT 1999")
        tree = self.tree(living, dead, mother, family("F", "", "M", "L"))
        result = self.link("ASK", self.ACT, self.PARENTS, person=["@D@", "@M@"], gedcom=tree, namesakes="nobody else of this name")
        self.says(result, "@M@ Rosa Melro has 1 child already who may be living, with a name and dates that fit. Look in your tree. Is it the same person?")
        self.hides(result, "@L@")
        tree = self.tree(living, dead, mother, family("F", "", "M", "D"))
        result = self.link("ASK", self.ACT, self.PARENTS, person=["@L@", "@M@"], gedcom=tree, namesakes="nobody else of this name")
        self.says(result, "@M@ Rosa Melro has a child of this name already: @D@ (born 1930, died 1999). Is it the same person?")
        self.hides(result, "Lia", "Ventoinha")


class WriteTests(GateCase):
    TREE = whole(
        person("A", "Tomé /Papoila/", "M", "BIRT 1670", "DEAT 1740"), person("B", "Rosa /Papoila/", "F", "BIRT 3 MAY 1700"),
        *(person(f"N{n}", f"Ivo{n} /Melro/", "M", f"BIRT {1700 + n}") for n in range(20)), family("F", "A", "", "B"),
    )

    def setUp(self) -> None:
        super().setUp()
        self.path = self.file("vault/tree.ged", self.TREE)
        self.lease = rt.claim_task(self.vault, owner="ana", question="Correct one birth", resources=["tree.ged"])["task"]["task_id"]

    def write(self, expected: str, **facts) -> dict:
        new = str(self.file("changed.ged", self.TREE.replace(b"3 MAY 1700", b"4 MAY 1700")))
        given = {"file": str(self.path), "expected_sha256": hio.sha256_bytes(self.TREE), "task": self.lease, "owner": "ana", "candidate": new, **facts}
        return self.before("write", expected, **given)

    def test_the_lease_must_be_yours_valid_and_for_this_file(self) -> None:
        self.write("GO")
        self.says(self.write("STOP", task="T-0"), "There is no lease", "archivist task claim")
        self.says(self.write("STOP", owner="rui"), "belongs to ana")
        self.write("STOP", owner="", token="wrong")
        self.says(self.write("STOP", file=str(self.file("vault/other.md", "x")), expected_sha256=hio.sha256_bytes(b"x")), "The lease covers tree.ged")
        data = hio.read_json(self.vault / "tasks.json")
        data["tasks"][0]["expires_utc"] = hio.utc_stamp(datetime.now(timezone.utc) - timedelta(minutes=1))
        hio.write_json_atomic(self.vault / "tasks.json", data)
        self.says(self.write("STOP"), "no longer valid")

    @unittest.skipIf(os.name == "nt", "links need more rights on Windows")
    def test_one_file_has_many_paths(self) -> None:
        name = "João notas.md"
        path = self.file(f"vault/{unicodedata.normalize('NFC', name)}", "x")
        (self.dir / "drive").symlink_to(self.vault, target_is_directory=True)
        paths = [p for p in (path, self.dir / "drive" / path.name, path.with_name(unicodedata.normalize("NFD", name))) if p.exists()]
        given = {"expected_sha256": hio.sha256_bytes(b"x"), "candidate": str(self.file("new.md", "y"))}
        forms = (unicodedata.normalize("NFC", name), unicodedata.normalize("NFD", name), str(path), str(self.dir / "drive" / path.name), f"./{os.path.relpath(self.dir / 'drive')}")
        for number, resource in enumerate(forms):
            lease = rt.claim_task(self.vault, owner="rui", question=f"Write part {number}", resources=[resource])["task"]["task_id"]
            for file in paths:
                with self.subTest(resource=resource, file=str(file)):
                    self.write("GO", file=str(file), task=lease, owner="rui", **given)
                    self.says(self.write("STOP", file=str(file), **given), "rui also holds a lease on this file")
            rt.release_task(self.vault, task_id=lease, owner="rui", outcome="stopped", result="The notes on page 3 of the book were not written yet.")

    def test_a_file_that_is_really_empty_can_be_filled(self) -> None:
        path = self.file("vault/notes.md", "")
        lease = rt.claim_task(self.vault, owner="ana", question="Write the notes", resources=["notes.md"])["task"]["task_id"]
        result = self.write("GO", file=str(path), task=lease, expected_sha256=hio.sha256_bytes(b""), candidate=str(self.file("new.md", "a first line")))
        self.says(result, "The present file is empty. Make sure that this is right.")

    def test_a_corrected_name_opens_the_old_empty_searches_again(self) -> None:
        log = self.vault / "Negative_Searches.md"
        log.write_text(log.read_text(encoding="utf-8") + "| 2026-11-02 | CNT14/3/7 | 1715-1725 | full size | no wedding found, for Rosa Papoila | - |\n"
                       "| 2026-11-02 | CNT14/3/8 | 1726-1730 | full size | no wedding of @N7@ | - |\n", encoding="utf-8")
        new = str(self.file("new.ged", self.TREE.replace("Rosa /Papoila/".encode(), "Rosa /Trigueira/".encode())))
        result = self.write("GO", candidate=new)
        self.says(result, "An empty search looked for Rosa Papoila. The new version calls @B@ Rosa Trigueira, so it proves nothing any more. Mark the line as open: Negative_Searches.md")
        self.assertNotIn("CNT14/3/8", json.dumps(result))
        command = next(c for c in result["next"] if c.startswith("archivist before search"))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(gate.main(shlex.split(command)[2:]), 0, command)
        for old, new_name in (("Rosa /Papoila/", "Rosa /Papoyla/"), ("Rosa /Papoila/", "Rosa Maria /Papoila/"), ("Tomé /Papoila/", "Tomé /Trigueira/")):
            changed = str(self.file("new.ged", self.TREE.replace(old.encode(), new_name.encode())))
            self.assertNotIn("An empty search", json.dumps(self.write("GO", candidate=changed)))
        changed = str(self.file("new.ged", self.TREE.replace(b"Ivo7 /Melro/", b"Rui /Melro/")))
        self.says(self.write("GO", candidate=changed), "The new version calls @N7@ Rui Melro", "CNT14/3/8")
        namesake = str(self.file("new.ged", self.TREE.replace("Rosa /Papoila/".encode(), "Rosa /Trigueira/".encode()).replace(b"Ivo8 /Melro/", "Rosa /Papoila/".encode())))
        self.assertNotIn("An empty search looked for Rosa", json.dumps(self.write("GO", candidate=namesake)))

    def test_a_date_that_the_notes_gave_up_is_asked_about(self) -> None:
        def change(expected: str, year: int, birth: str) -> dict:
            note = f"+1 NOTE Rosa was born on 3 May {year}, not 4 May {year}."
            old = whole(person("B", "Rosa /Papoila/", "F", f"BIRT 3 MAY {year}", note), person("N", "Ivo /Melro/", "M", "BIRT 1700"))
            self.path.write_bytes(old)
            new = old.replace(f"3 MAY {year}".encode(), f"{birth} {year}".encode())
            return self.write(expected, expected_sha256=hio.sha256_bytes(old), candidate=str(self.file("new.ged", new)))

        result = change("ASK", 1700, "4 MAY")
        self.says(result, "The birth of @B@ Rosa Papoila goes back to 4 MAY 1700, but the notes gave this date up: \"Rosa was born on 3 May 1700, not 4 May 1700.\"", "Which page decides?")
        self.assertEqual(shlex.split(result["next"][0])[:2] + shlex.split(result["next"][0])[-1:], ["archivist", "search", "Rosa Papoila"])
        change("GO", 1700, "5 MAY")
        living = change("ASK", 1990, "4 MAY")
        self.says(living, "The birth of @B@ (possibly living) goes back to a date that the notes gave up. Nothing about living people is printed")
        self.assertNotRegex(json.dumps([living["reasons"], living["next"], living["facts"]["back_to_old_dates"]]), "1990|Rosa")

    def test_many_dates_that_go_back_are_counted(self) -> None:
        note = "+1 NOTE Born on 3 May 1700, not 4 May 1700."
        old = whole(*(person(f"B{n}", f"Rosa{'abcdefghij'[n]} /Papoila/", "F", "BIRT 3 MAY 1700", note) for n in range(9)))
        self.path.write_bytes(old)
        result = self.write("ASK", expected_sha256=hio.sha256_bytes(old), candidate=str(self.file("new.ged", old.replace(b"3 MAY 1700", b"4 MAY 1700"))))
        self.says(result, "... and 3 more like these.")
        self.assertEqual((len(result["facts"]["back_to_old_dates"]), len(result["next"])), (9, 3))

    def test_a_shortened_text_may_not_add_facts(self) -> None:
        old = "# Rosa Papoila\n\nRosa Papoila was baptised on 3 May 1700. Her father was Tomé Papoila, and the act does not name her mother. The rest of the page is blank.\n"
        notes = self.file("vault/stage_a/rosa.md", old)
        lease = rt.claim_task(self.vault, owner="ana", question="Shorten the note", resources=["rosa.md"])["task"]["task_id"]

        def change(text: str) -> dict:
            return self.write("GO", file=str(notes), expected_sha256=hio.sha256_file(notes), task=lease, candidate=str(self.file("short.md", text)))

        self.says(change("Rosa Papoila was baptised on 4 May 1700, daughter of Tomé Papoila.\n"), "The new version is shorter, but it adds 1 name, number or date: 4 May 1700.", "archivist same-facts")
        for harmless in ("Rosa Papoila was baptised on 3 May 1700, daughter of Tomé Papoila.\n", old + "She married Baltasar Cotovia on 5 May 1725.\n", "It is short.\n"):
            self.assertNotIn("same-facts", json.dumps(change(harmless)))
        self.file("vault/stage_a/rosa.md", "Tomé Papoila, 1700. This is an old file in another encoding.\n".encode("latin-1"))
        self.assertNotIn("same-facts", json.dumps(change("Rosa Papoila, 4 May 1701\n")))

    def test_a_second_lease_on_the_same_file_stops(self) -> None:
        rt.claim_task(self.vault, owner="rui", question="Another change", resources=["canonical"])
        self.says(self.write("STOP"), "rui also holds a lease")

    def test_a_second_lease_of_your_own_says_how_to_close_it(self) -> None:
        second = rt.claim_task(self.vault, owner="ana", question="Another change", resources=["canonical"])["task"]["task_id"]
        self.says(self.write("STOP"), "ana also holds a lease", "If both are yours, close the one", f"archivist task release {second} --vault {hio.quoted(str(self.vault))} --owner ana --outcome OUTCOME")
        rt.release_task(self.vault, task_id=second, owner="ana", outcome="found", result="The birth of Rosa Papoila was right: CNT14/3/7, f. 24v.")
        self.write("GO")

    def test_the_file_must_be_the_version_that_was_read(self) -> None:
        self.says(self.write("STOP", expected_sha256="0" * 64), "changed since you read it")
        self.says(self.write("STOP", expected_sha256=hio.sha256_bytes(b"")), "empty file", "Your read failed")
        short = self.write("STOP", expected_sha256=hio.sha256_bytes(self.TREE)[:12])  # as the other messages print it
        self.says(short, "must be the full hash with 64 characters")
        self.assertNotIn("changed since", json.dumps(short))
        with short_read_of(self.path), mock.patch("time.sleep"):
            self.says(self.write("STOP"), "NOT empty")
        self.says(self.write("STOP", expected_sha256="", new=True), "exists already")
        self.write("GO", expected_sha256="", new=True, candidate="", file=str(self.vault / "stage_a" / "tree.ged"))

    def test_a_tree_is_never_edited_in_place(self) -> None:
        self.says(self.write("STOP", candidate=""), "do not edit it in place", "--candidate FILE")
        notes = self.file("vault/stage_a/notes.md", "# Notes\n")
        lease = rt.claim_task(self.vault, owner="ana", question="Add a line", resources=["notes.md"])["task"]["task_id"]
        self.write("GO", candidate="", file=str(notes), expected_sha256=hio.sha256_file(notes), task=lease)

    def test_the_new_version_is_compared_before_it_replaces_the_old_one(self) -> None:
        def candidate(expected: str, content: bytes, *pieces: str) -> None:
            self.says(self.write(expected, candidate=str(self.file("new.ged", content))), *pieces)

        text = self.TREE.decode()
        candidate("GO", text.replace("3 MAY 1700", "4 MAY 1700").encode(), "gedcom create-patch", "compare its hash")
        candidate("STOP", b"", "comes from a failed read")
        candidate("STOP", self.TREE[:300], "comes from a failed read")
        candidate("STOP", self.TREE[: len(self.TREE) * 3 // 4], "people missing", "cut off")
        candidate("STOP", self.TREE, "nothing to write")
        candidate("STOP", text.replace("3 MAY 1700", "3 MAY 1650").encode(), "New probable error")
        candidate("STOP", text.replace("1 CHIL @B@", "1 CHIL @B9@").encode(), "New fault")
        candidate("STOP", text.replace("2 DATE 3 MAY 1700", "2 DATE 3 MAY 1700\n2 DATE 4 MAY 1700").encode(), "New fault: DATE or PLAC twice in one event: @B@ BIRT DATE.", "Keep the right line")
        candidate("STOP", text.replace("2 DATE 3 MAY 1700", "2 DATE 4 MAY 1700\n2 SOUR @S9@").encode(), "New fault: No such record in the file: @B@ BIRT SOUR @S9@.")
        gone = person("N7", "Ivo7 /Melro/", "M", "BIRT 1707")
        candidate("ASK", text.replace(gone + "\n", "").encode(), "1 of 22 people missing", "@N7@")

    def test_a_fact_that_loses_its_source(self) -> None:
        def cards(first: str, second: str = "", *more: str) -> bytes:
            cards = [person(xref, "Rosa /Papoila/", "F", "BIRT 3 MAY 1700", *([lines] if lines != "-" else [])) for xref, lines in (("B", first), ("C", second)) if lines]
            return whole(*cards, *more, "0 @S@ SOUR\n1 TITL Baptisms of Vila Nova, 1690-1710", *(person(f"N{n}", f"Ivo{n} /Melro/", "M", f"BIRT {1700 + n}") for n in range(20)))
        cited = "+2 SOUR @S@"
        result = self.change("ASK", cards(cited), cards("-"))
        self.says(
            result, "In the new version 1 entry no longer names its source, so nobody can check it: birth 3 MAY 1700 of @B@ Rosa Papoila. Copy the source from the old version. "
            "If you joined two cards, it stood on the one that is gone.", "archivist before write",
        )
        self.assertNotIn("--json", " ".join(result["next"]))
        self.says(self.change("ASK", cards(cited, "-"), cards("", "-")), "birth 3 MAY 1700 of @C@ Rosa Papoila", "1 of 22 people missing: @B@")
        joined = self.change("ASK", cards(cited, "-"), cards("", cited))
        self.assertNotIn("no longer name", json.dumps(joined))
        self.change("GO", cards(cited), cards(cited, "", person("M", "Gil /Melro/", "M", "BIRT 1700")))
        both = self.change("ASK", cards(cited, "-"), cards("-", "-").replace(b"3 MAY 1700", b"4 MAY 1700", 1))
        self.says(both, "no longer names its source, so nobody can check it: person @B@ Rosa Papoila", "You changed the birth date of @B@")
        self.assertEqual(sum(command.startswith("archivist before write") for command in both["next"]), 1)

    def test_an_old_fault_of_the_file_does_not_stop_a_change(self) -> None:
        old = self.TREE.replace(b"1 BIRT\n2 DATE 3 MAY 1700", b"1 NOTE @N9@\n1 BIRT\n2 DATE 3 MAY 1700")
        self.assertNotEqual(old, self.TREE)
        self.change("GO", old, old.replace(b"3 MAY 1700", b"4 MAY 1700"))

    def change(self, expected: str, old: bytes, new: bytes) -> dict:
        self.path.write_bytes(old)
        return self.write(expected, expected_sha256=hio.sha256_bytes(old), candidate=str(self.file("new.ged", new)))

    def test_a_changed_date_that_another_card_of_the_name_still_has(self) -> None:
        def cards(first: str, second: str, name: str = "Rosa /Papoila/", sex: str = "F") -> bytes:
            return whole(
                person("A", "Tomé /Papoila/", "M", "BIRT 1670", "DEAT 1740"), person("B", "Rosa /Papoila/", "F", first), family("F", "A", "", "B"),
                person("C", name, sex, second), person("V", "Ivo /Melro/", "M"), family("G", "V", "C"),
            )
        old, new = "BIRT 3 MAY 1700", "BIRT 4 MAY 1700"
        result = self.change("ASK", cards(old, old), cards(new, old))
        self.says(
            result, "You changed the birth date of @B@ Rosa Papoila (born 4 MAY 1700, child of @A@ Tomé Papoila), but @C@ Rosa Papoila (born 3 MAY 1700, "
            "married to @V@ Ivo Melro) still has the old one (3 MAY 1700).", "Is it the same person? Then correct every card.",
            "If the date belongs to @C@, say so in the note.", "archivist before write",
        )
        self.assertNotIn("wrong", result["reasons"][0]["text"])
        self.says(self.change("ASK", cards(old, old), cards("OCCU 1720", old)), "still has the old one (3 MAY 1700)")
        self.change("GO", cards(old, old), cards(new, new))
        self.change("GO", cards(old, "BIRT 1702"), cards(new, old))  # the date went to its owner in the same change
        for name, sex in (("Tecla /Papoila/", "F"), ("Rosa /Melro/", "F"), ("Rosa /Papoila/", "M")):
            with self.subTest(name + sex):
                self.change("GO", cards(old, old, name, sex), cards(new, old, name, sex))

    def test_a_changed_wedding_that_a_couple_of_the_same_names_still_has(self) -> None:
        def couples(first: str, second: str, wife: str = "Rosa /Papoila/") -> bytes:
            people = person("A", "Tomé /Cotovia/", "M", "DEAT 1740"), person("B", "Rosa /Papoila/", "F"), person("C", "Tomé /Cotovia/", "M"), person("D", wife, "F")
            return whole(*people, family("F", "A", "B", wedding=first), family("G", "C", "D", wedding=second))
        result = self.change("ASK", couples("4 MAY 1725", "4 MAY 1725"), couples("9 JUN 1731", "4 MAY 1725"))
        self.says(
            result, "You changed the wedding day of @F@ (@A@ Tomé Cotovia and @B@ Rosa Papoila), but @G@ (@C@ Tomé Cotovia and @D@ Rosa Papoila), a couple of the same names, "
            "still has the old one (4 MAY 1725). Is it the same couple?", "If the date belongs to @G@, say so in the note.",
        )
        self.change("GO", couples("4 MAY 1725", "4 MAY 1725"), couples("9 JUN 1731", "9 JUN 1731"))
        self.change("GO", couples("4 MAY 1725", "4 MAY 1725", "Zita /Melro/"), couples("9 JUN 1731", "4 MAY 1725", "Zita /Melro/"))

    def test_an_old_date_of_a_living_person_is_not_shown(self) -> None:
        def cards(first: str) -> bytes:
            return whole(
                person("A", "Zulmira /Cotovia/", "F", first), person("B", "Zulmira /Cotovia/", "F", "BIRT 3 MAY 1971", "DEAT 1980"),
                person("H", "Hélder /Melro/", "M", "DEAT 1999"), family("F", "H", "A"),
            )
        result = self.change("ASK", cards("BIRT 3 MAY 1971"), cards("BIRT 4 MAY 1971"))
        self.says(result, "You changed the birth date of @A@ (possibly living), but @B@ still has the old one (date hidden).")
        self.hides(result, "Zulmira", "1971")

    def test_a_change_names_the_warnings_that_it_brings(self) -> None:
        def mother_and(*births: str) -> bytes:
            children = [person(f"C{n}", f"Ivo{n} /Melro/", "M", f"BIRT {birth}") for n, birth in enumerate(births)]
            return whole(person("M", "Rosa /Papoila/", "F", "BIRT 1 JAN 1700"), *children, family("F", "", "M", *(f"C{n}" for n in range(len(births)))))
        result = self.change("ASK", mother_and("3 MAY 1725"), mother_and("3 MAY 1715"))
        self.says(result, "This change brings 1 new warning. Look at each one", "New warning, parent-age: Age of the mother @M@ Rosa Papoila", "archivist before write")
        self.change("GO", mother_and("3 MAY 1725"), mother_and("3 MAY 1724"))
        self.change("GO", mother_and("3 MAY 1715"), mother_and("8 MAY 1715"))  # the warning was there before, with another date
        self.change("GO", mother_and("3 MAY 1715", "9 JUN 1725"), mother_and("3 MAY 1715", "9 JUN 1726"))
        grown = self.change("ASK", mother_and("1 FEB 1714", "9 JUN 1725"), mother_and("1 FEB 1714", "1 DEC 1715"))
        self.says(grown, "This change brings 1 new warning.", "2 of 2 children")

    def test_at_most_ten_new_warnings_are_shown(self) -> None:
        def people(names: int) -> bytes:
            """`names` people whose name holds one word twice."""
            return whole(*(person(f"P{n}", f"Ivo {'Melro ' * (1 + (n < names))}/Papoila/", "M", "DEAT 1770") for n in range(30)))
        result = self.change("ASK", people(0), people(12))
        self.says(result, "This change brings 12 new warnings, here are the first 10.", "archivist gedcom stage-b-preflight --before")
        self.assertEqual(sum(reason["text"].startswith("New warning, odd-name") for reason in result["reasons"]), 10)
        self.assertNotIn("first 10", json.dumps(self.change("ASK", people(0), people(10))))

    def test_a_date_left_on_a_second_card_is_told_once(self) -> None:
        """The two cards also give a new warning of `copies-differ`. The question about the old date says it already."""
        def cards(first: str) -> bytes:
            return whole(
                person("A", "Rosa /Papoila/", "F", first), person("V", "Ivo /Melro/", "M"), family("F", "V", "A"),
                person("B", "Rosa /Papoila/", "F", "BIRT 3 MAY 1700"), person("V2", "Ivo /Melro/", "M"), family("G", "V2", "B"),
            )
        result = self.change("ASK", cards("BIRT 3 MAY 1700"), cards("BIRT 3 MAY 1701"))
        self.says(result, "You changed the birth date of @A@")
        self.assertNotIn("new warning", json.dumps(result))

    def test_a_json_file_must_stay_valid(self) -> None:
        path = self.file("vault/list.json", '{"a": 1}')
        lease = rt.claim_task(self.vault, owner="ana", question="Edit the list", resources=["list.json"])["task"]["task_id"]
        facts = {"file": str(path), "expected_sha256": hio.sha256_file(path), "task": lease}
        self.write("STOP", candidate=str(self.file("new.json", '{"a": 1,')), **facts)
        self.write("GO", candidate=str(self.file("new.json", '{"a": 2}')), **facts)


class PublishTests(GateCase):
    PEOPLE = (person("A", "Tomé /Papoila/", "M", "BIRT 1670", "DEAT 1740"), person("B", "Rosa /Papoila/", "F", "BIRT 3 MAY 1700", "+1 SOUR @S@"))
    SOURCE = "0 @S@ SOUR\n1 TITL Baptisms of Vila Nova, 1690-1710"

    def publish(self, expected: str, content: bytes | str, name: str = "public.ged", **facts) -> dict:
        return self.before("publish", expected, file=str(self.file(name, content)), to="example.org", **facts)

    def test_the_best_answer_is_ask(self) -> None:
        result = self.publish("ASK", whole(*self.PEOPLE, family("F", "A", "", "B"), self.SOURCE))
        self.says(result, "Publishing needs a person", "example.org", "Baptisms of Vila Nova", "--titles-out")
        self.publish("ASK", "Three books of Vila Nova were read.", "note.md")
        self.publish("ASK", png(9, 9) + b"\xff\xfe", "page.png")

    def test_the_comparison_after_the_upload_fits_the_file(self) -> None:
        """A web page cannot be exported as a tree, so the command for a tree would only fail."""
        self.assertEqual(self.publish("ASK", "Three books of Vila Nova were read.", "note.md")["next"], ["After the yes: upload. Then open the page on the website and compare it with this file."])
        tree = self.publish("ASK", whole(*self.PEOPLE, self.SOURCE))
        self.assertEqual(tree["next"][-1], f"archivist readback {hio.quoted(str(self.dir / 'public.ged'))} EXPORT")

    def test_what_no_program_can_read_needs_a_person(self) -> None:
        text = "Thanks to the archive of São João."
        for name, content in (("page.png", png(9, 9) + b"\xff\xfe"), ("book.pdf", b"%PDF-1.7\n" + text.encode()), ("letter.rtf", b"{\\rtf1 " + text.encode("cp1252")), ("letter.docx", b"PK\x03\x04" + text.encode()),
                              ("letter.txt", text.encode("utf-16-le")), ("letter.txt", text.encode("utf-16-be")), ("letter.txt", text.encode("utf-32"))):
            with self.subTest(name=name, content=content[:12]):
                self.says(self.publish("ASK", content, name), "This is not a plain text file, so no program has looked for private data in all of it.")
        self.says(self.publish("ASK", text.encode("mac_roman"), "letter.txt"), "It was read as Windows-1252; accents may be wrong. So a name with accents can stand in it unseen.")
        for encoding in ("utf-8", "utf-8-sig", "utf-16"):
            self.assertEqual(len(self.publish("ASK", text.encode(encoding), "letter.txt")["reasons"]), 3, encoding)  # the yes of a person, and two notes
        self.says(self.publish("ASK", whole(*self.PEOPLE, self.SOURCE).decode().encode("mac_roman")), "accents may be lost. A website can show wrong letters then.")

    def test_living_people_stop_the_release(self) -> None:
        for lines in (
            ("BIRT 5 MAY 1950",), ("BAPM 1990",), ("BIRT 1920",), (), ("BIRT 1950", "+1 DEAT Y"), ("BIRT 1950", "DEAT AFT 1990"), ("BIRT 1950", "DEAT unknown"),
        ):
            result = self.publish("STOP", gedcom(*self.PEOPLE, person("L", "Graça /Cotovia/", "F", *lines)))
            self.says(result, "1 person may be living: @L@", "archivist tree-check")
            self.assertNotIn("Graça", json.dumps(result, ensure_ascii=False))
        self.publish("ASK", gedcom(*self.PEOPLE, self.SOURCE, person("L", "Graça /Cotovia/", "F", "BIRT 1930", "DEAT 1950")))

    def test_internal_text_stops_the_release(self) -> None:
        for note, kind in (
            ("see /Users/ana/tree/notes.md", "local path"), ("write to ana@example.com", "e-mail address"), ("tel. +351 912 345 678", "phone number"),
            ("as in S00000", "internal list number"), ("task T-20000101T000000Z-ab12", "task or change number"), ("same as @I000001@", "record number"),
        ):
            result = self.publish("STOP", gedcom(*self.PEOPLE, person("P", "Ivo /Melro/", "M", "BIRT 1700", f"+1 NOTE {note.replace('@I', '@@I')}")))
            self.says(result, kind)
            self.says(self.publish("STOP", note, "note.md"), kind)
            for encoding in ("cp1252", "utf-16"):
                self.says(self.publish("STOP", f"São João: {note}".encode(encoding), "note.md"), kind)

    def test_what_the_owner_marked_as_private_stays_private(self) -> None:
        for line, kind in (("1 RESN privacy", "marked as private"), ("1 _PRIV Y", "marked as private"), ("1 IDNO 000 111", "identity number"), ("1 NOTE shares 45 cM", "DNA data")):
            result = self.publish("STOP", gedcom(*self.PEOPLE, person("P", "Ivo /Melro/", "M", "BIRT 1700", "+" + line)))
            self.says(result, kind, "@P@")
            self.assertNotIn("000 111", json.dumps(result))

    def test_an_answer_never_repeats_a_private_value(self) -> None:
        """Answers are copied into chats and reports. So they tell only where a value stands."""
        lia = person("L", "Lia /Ventoinha/", "F", "BIRT 17 SEP 1977", "+1 EMAIL lia.melro@example.com", "+1 PHON +351 912 345 678", "+1 NOTE /Users/lia/tree/a.md")
        couple = family("F", "A", "L", wedding="3 MAY 1999", extra=("2 PLAC Rua das Flores 7, but living at the mill",))
        title = "0 @T@ SOUR\n1 TITL Letters of the archive to lia.melro@example.com"
        result = self.publish("STOP", whole(*self.PEOPLE, self.SOURCE, title, lia, couple))
        self.says(result, "e-mail address, 2 times. For example @T@ TITL; @L@ EMAIL.", "phone number, 1 time. For example @L@ PHON.", "local path, 1 time. For example @L@ NOTE.", "the title of @T@, which holds something private")
        self.hides(result, "lia", "Lia", "912", "Flores", "1977", "1999")
        result = self.publish("STOP", "The mill\nWrite to lia.melro@example.com\nor call +351 912 345 678 (born 1977)", "page.txt")
        self.says(result, "e-mail address, 1 time. For example line 2.", "phone number, 1 time. For example line 3.", "1 birth less than 110 years ago: line 3.")
        self.hides(result, "lia", "912", "1977")

    def test_a_recent_birth_in_a_title_or_a_note_needs_a_person(self) -> None:
        tree = gedcom(*self.PEOPLE, self.SOURCE, "0 @T@ SOUR\n1 TITL Letter from Zulmira Cotovia (born 1984) to the archive")
        result = self.publish("ASK", tree)
        self.says(result, "1 birth less than 110 years ago: @T@ TITL.", "First ones: Baptisms of Vila Nova, 1690-1710; the title of @T@, which may name somebody who is living.")
        self.hides(result, "Zulmira", "1984")
        for text, asked in (("Rui Melro, b. 3 MAY 1950, a grandson", True), ("nascida em Vila Nova em 1961", True), ("born 1850, seen again in 1990", False), ("born 1750", False)):
            shown = json.dumps(self.publish("ASK", text, "note.md")["reasons"])
            self.assertEqual("years ago" in shown, asked, text)
            self.assertNotIn("Melro", shown)

    def test_the_author_of_a_tree_may_be_a_living_person(self) -> None:
        tree = gedcom(*self.PEOPLE, self.SOURCE, "0 @U@ SUBM\n1 NAME Zulmira Cotovia")
        self.says(self.publish("ASK", tree), "names its author: \"Zulmira Cotovia\". That may be a living person.")
        private = self.file("private.ged", whole(*self.PEOPLE, self.SOURCE, person("Z", "Zulmira /Cotovia/", "F", "BIRT 1984")))
        result = self.publish("STOP", tree, made_from=str(private))
        self.says(result, "@Z@ (@U@ NAME)", "names its author: (these words may name somebody who is living. Read them in the tree)")
        self.hides(result, "Zulmira")
        result = self.publish("STOP", gedcom(*self.PEOPLE, "0 @U@ SUBM\n1 NAME Zulmira Cotovia\n1 ADDR Rua do Moinho 3"))
        self.says(result, "postal address of the author", "@U@ ADDR")
        self.assertNotIn("Rua do Moinho", json.dumps(result))

    def test_a_place_field_holds_only_the_place(self) -> None:
        def tree(*places: str) -> bytes:
            return whole(*self.PEOPLE, self.SOURCE, *(person(f"P{n}", "Ivo /Melro/", "M", "BIRT 1700", f"+2 PLAC {place}") for n, place in enumerate(places)))
        for place, asked in (
            ("Vila Nova, mas moradora no Moinho", True), ("Vila Nova. MORADORES no Moinho", True), ("Vila Nova, but living at the mill", True), ("Vila Nova (?)", True),
            ("Vila Nova--Moinho", True), ("Vila Nova... twin of Rosa", True), ("Vila Nova, ficha137", True), ("Exposto da Misericórdia", True),
            ("Igreja de Vila Nova, Casal do Moinho", False), ("Arles, mas de la Cure", False), ("Mas-d'Azil", False), ("Livingston, Montana", False), ("Vila-Nova-o-Velho (Moinho)", False),
        ):
            self.assertEqual("more than the place" in json.dumps(self.publish("ASK", tree(place))["reasons"]), asked, place)
        result = self.publish("ASK", tree("Vila Nova", *["Vila Nova, mas morador no Moinho"] * 4))
        self.says(result, "4 place fields say more than the place. For example @P1@ BIRT: \"Vila Nova, mas morador no Moinho\"; @P2@", "as Massachusetts", "--json lists them all")
        self.assertEqual(len(result["facts"]["remarks_in_places"]), 4)
        hidden = self.publish("STOP", whole(*self.PEOPLE, self.SOURCE, person("L", "Graça /Cotovia/", "F", "BIRT 1950", "+2 PLAC Vila Nova, mas moradora no Moinho")))
        self.assertNotIn("Moinho", json.dumps(hidden))

    def test_a_note_says_who_is_shown_here(self) -> None:
        def tree(*families: str) -> bytes:
            return whole(*self.PEOPLE, self.SOURCE, person("C", "Ivo /Melro/", "M", "BIRT 1702", "+1 NOTE So Tomé Papoila, who is shown here, is probably not his father."), *families)
        self.says(self.publish("ASK", tree()), "1 note says who is or isn't shown here", "@C@: \"So Tomé Papoila, who is shown here")
        self.assertNotIn("shown here", json.dumps(self.publish("ASK", tree(family("F", "A", "", "C")))["reasons"]))

    def test_a_name_cut_out_of_a_sentence_stops_the_release(self) -> None:
        self.says(self.publish("STOP", "Wife of and daughter of across seven records.", "note.md"), "A name was cut out")

    def test_private_names_are_found_but_not_repeated(self) -> None:
        (self.vault / "living_shield_patterns.json").write_text(json.dumps({"forbidden_patterns": ["Zulmira"]}), encoding="utf-8")
        result = self.publish("STOP", "A visit to Zulmira in Vila Nova.", "note.md")
        self.says(result, "private pattern", "rule 1")
        self.assertNotIn("Zulmira", json.dumps(result))

    def test_a_damaged_tree_stops_and_probable_errors_need_a_person(self) -> None:
        intact = gedcom(*self.PEOPLE)
        self.says(self.publish("STOP", intact.replace(b"0 TRLR\n", b"")), "cut off")
        self.publish("STOP", b"")
        self.says(self.publish("ASK", whole(*self.PEOPLE, self.SOURCE, person("C", "Ivo /Papoila/", "M", "BIRT 1674"), family("F", "A", "", "C"))), "has 1 probable error.")
        self.says(self.publish("STOP", whole(*self.PEOPLE)), "Fault in the file: No such record in the file: @B@ SOUR @S@. Add the record, or take the link out.")
        circle = (person("C", "Ivo /Papoila/", "M", "DEAT 1770"), person("D", "Gil /Papoila/", "M", "DEAT 1790"), family("F", "C", "", "D"), family("G", "D", "", "C"))
        self.says(self.publish("STOP", whole(*self.PEOPLE, self.SOURCE, *circle)), "Fault in the file: These links make somebody their own ancestor: @C@, child of @D@, child of @C@. One of them is wrong.")

    def test_a_first_name_of_the_other_sex_needs_a_person(self) -> None:
        roses = [person(f"R{n}", "Rosa /Melro/", "F", "DEAT 1770") for n in range(6)]
        result = self.publish("ASK", whole(*self.PEOPLE, self.SOURCE, *roses, person("C", "Rosa /Cotovia/", "M", "DEAT 1770")))
        self.says(result, "1 person has a first name that in this tree nearly always belongs to the other sex", "@C@ Rosa Cotovia (man)", "--only name-and-sex")
        self.assertEqual(result["facts"]["name_and_sex"], ["@C@"])
        fine = self.publish("ASK", whole(*self.PEOPLE, self.SOURCE, *roses))
        self.assertNotIn("other sex", json.dumps(fine))
        # A wife who is recorded as a man, with two husbands who are recorded as women, is one person and not two.
        ivos = [person(f"V{n}", "Ivo /Melro/", "M", "DEAT 1770") for n in range(11)]
        twice = [person("C", "Rosa /Cotovia/", "M", "DEAT 1770"), *(person(x, "Ivo /Papoila/", "F", "DEAT 1770") for x in "DE"), family("F1", "C", "D"), family("F2", "C", "E")]
        self.assertEqual(sorted(self.publish("ASK", whole(*self.PEOPLE, self.SOURCE, *roses, *ivos, *twice))["facts"]["name_and_sex"]), ["@C@", "@D@", "@E@"])

    @staticmethod
    def children(same: int, later: int, *more: str) -> list[str]:
        """Children with birth and baptism on one day, and others who were baptized a week later."""
        return [person(f"T{n}", f"Tecla /Melro {n}/", "F", f"BIRT {n % 20 + 1} JUN {1730 + n // 20}", f"BAPM {n % 20 + 1 + 7 * (n > same)} JUN {1730 + n // 20}", "DEAT 1790", *(more if n <= same else ()))
                for n in range(1, same + later + 1)]

    def test_birthdays_copied_from_the_baptism_need_a_person(self) -> None:
        result = self.publish("ASK", whole(*self.PEOPLE, self.SOURCE, *self.children(5, 20)))
        self.says(result, "5 people have birth and baptism on one day", "So many of these birthdays may be copies of the baptism. Only the acts show which.", "For example @T1@ Tecla Melro 1", "--limit 0 --only birth-is-baptism")
        self.assertEqual(len(result["facts"]["birthday_is_the_baptism"]), 5)
        for same, later in ((4, 20), (5, 5)):
            quiet = self.publish("ASK", whole(*self.PEOPLE, self.SOURCE, *self.children(same, later)))
            with self.subTest(same=same, later=later):
                self.assertEqual(quiet["facts"]["birthday_is_the_baptism"], [], "too few to tell")
                self.assertNotIn("on one day", json.dumps(quiet))

    def test_the_private_tree_proves_that_a_child_was_baptized_at_once(self) -> None:
        note = "+1 NOTE The act says: born and baptized the same day."
        private = str(self.file("private.ged", whole(*self.PEOPLE, self.SOURCE, *self.children(6, 20, note))))
        copy = whole(*self.PEOPLE, self.SOURCE, *self.children(6, 20))
        self.assertEqual(len(self.publish("ASK", copy)["facts"]["birthday_is_the_baptism"]), 6)
        self.assertEqual(self.publish("ASK", copy, made_from=private)["facts"]["birthday_is_the_baptism"], [], "the copy has no notes, but the tree at home has them")

    def test_dates_of_somebody_who_may_be_living_stay_out_of_the_questions(self) -> None:
        living = person("L", "Zita /Cotovia/", "F", "BIRT 3 MAY 1985", "BAPM 3 MAY 1985")
        husband, wife = person("M", "Rui /Cotovia/", "M", "BIRT BEF 1965", "DEAT 1999", "+2 PLAC Vila Nova"), person("N", "Graça /Melro/", "F", "BIRT 1950")
        result = self.publish("STOP", whole(*self.PEOPLE, self.SOURCE, *self.children(6, 20), living, husband, wife, "0 @F9@ FAM\n1 HUSB @M@\n1 WIFE @N@\n1 MARR\n2 DATE 7 AUG 1977"))
        self.hides(result, "1985", "1977", "Zita", "Graça")

    COUPLE = ("0 @F9@ FAM\n1 HUSB @G@\n1 WIFE @H@\n1 MARR\n2 DATE 7 FEB 1673", person("H", "Rosa /Melro/", "F", "BIRT BEF 1662", "DEAT 1741"))

    def test_limits_that_could_be_closer_are_named(self) -> None:
        result = self.publish("ASK", whole(*self.PEOPLE, self.SOURCE, person("G", "Ivo /Papoila/", "M", "BIRT BEF 1700", "DEAT 1740"), *self.COUPLE))
        notes = [r["text"] for r in result["reasons"] if r["answer"] == "note"]
        self.assertIn("1 person has a \"before\" or \"after\" that another date in this tree makes closer.", " ".join(notes))
        self.assertIn("--limit 0 --only loose-limit", " ".join(notes))
        self.assertEqual((result["facts"]["limits_that_could_be_closer"], result["facts"]["limits_that_cannot_be_true"]), (["@G@"], []))

    def test_dates_that_do_not_fit_into_one_life_need_a_person(self) -> None:
        result = self.publish("ASK", whole(*self.PEOPLE, self.SOURCE, person("G", "Ivo /Papoila/", "M", "BIRT BEF 1700", "DEAT 1790"), *self.COUPLE))
        questions = " ".join(r["text"] for r in result["reasons"] if r["answer"] == gate.ASK)
        self.assertIn("The dates of 1 person don't fit into one life. For example @G@ Ivo Papoila. One of the dates belongs to somebody else.", questions)
        self.assertEqual((result["facts"]["limits_that_could_be_closer"], result["facts"]["limits_that_cannot_be_true"]), ([], ["@G@"]))

    def test_findings_that_a_person_has_accepted_are_not_asked_again(self) -> None:
        tree = whole(*self.PEOPLE, self.SOURCE, *self.children(6, 20))
        findings = tc.check_file(self.file("public.ged", tree), only=["birth-is-baptism"])["findings"]
        accepted = self.file("accepted.json", json.dumps({"ignore": [{"key": f["key"], "reason": "Read the act"} for f in findings[:5]]}))
        result = self.publish("ASK", tree, ignore=str(accepted))
        self.says(result, "1 person has birth and baptism on one day", "5 findings are not counted here, because", f"--ignore {hio.quoted(str(accepted))} --limit 0 --only birth-is-baptism")
        self.assertEqual(result["facts"]["birthday_is_the_baptism"], findings[5]["records"])
        living = person("L", "Zita /Cotovia/", "F", "BIRT 3 MAY 1985")
        keys = [f["key"] for f in tc.check_tree(whole(living))["findings"]]
        everything = self.file("accepted.json", json.dumps({"ignore": [{"key": key, "reason": "I want to"} for key in keys]}))
        self.publish("STOP", whole(*self.PEOPLE, self.SOURCE, living), ignore=str(everything))

    def test_facts_that_wait_in_the_reports_need_a_person(self) -> None:
        def report(*rows: str) -> None:
            self.file("vault/stage_a/rosa.md", "\n".join(["| Record | Name | Fact | Date | State |", "|---|---|---|---|---|", *rows]))

        there = "| @A@ | Tomé Papoila | death | 1740 | enter |"
        report(there, "| @B@ | Rosa Papoila | death | 9 JUN 1771 | enter |", "| @B@ | Rosa Papoila | burial | 10 JUN 1771 | wait: a hole |", "| @Z@ | Ivo Melro | death | 1700 | enter |")
        result = self.publish("ASK", whole(*self.PEOPLE, self.SOURCE))
        self.says(result, "1 fact from your reports is not in the tree, or differs there. For example @B@ Rosa Papoila, death 9 JUN 1771.", "archivist not-entered --gedcom ")
        self.assertEqual(result["facts"]["not_entered"], ["@B@ Rosa Papoila, death 9 JUN 1771"])
        # The numbers of the reports are those of the tree at home, not those of the public copy.
        private = str(self.file("private.ged", whole(*self.PEOPLE, self.SOURCE)))
        public = whole(*(one.replace("@A@", "@P1@").replace("@B@", "@P2@") for one in self.PEOPLE), self.SOURCE)
        self.says(self.publish("ASK", public, made_from=private), "1 fact from your reports is not in the tree", f"archivist not-entered --gedcom {hio.quoted(private)}")
        report(there)
        self.assertEqual(self.publish("ASK", whole(*self.PEOPLE, self.SOURCE))["facts"]["not_entered"], [])
        report("| @A@ | Tomé Papoila | death | 1740 | rejected: another Tomé |", "| @A@ | Tomé Papoila | death | the feast of Saint John | enter |", "| @A@ | Tomé Papoila | death | 1740 | hm |")
        self.says(self.publish("ASK", whole(*self.PEOPLE, self.SOURCE)), "1 fact that your reports reject or still check stands in the tree. For example @A@ Tomé Papoila, death 1740 (rejected: another Tomé).",
                  "2 lines of your reports could not be compared.")
        report("| @A@ | Tomé Papoila | burial | 11 JUN 1740 | enter |", "| @A@ | Tomé Papoila | burial | 11 JUN 1740 | rejected: another Tomé |")
        result = self.publish("ASK", whole(*self.PEOPLE, self.SOURCE))
        self.says(result, "Your reports disagree about these facts: @A@ Tomé Papoila, burial 11 JUN 1740 (enter); @A@ Tomé Papoila, burial 11 JUN 1740 (rejected: another Tomé).")
        self.assertEqual((result["facts"]["not_entered"], len(result["facts"]["disputed"])), ([], 2))

    def test_the_numbers_of_a_public_copy_are_not_those_of_the_reports(self) -> None:
        """The report said Rosa, @A@. In the public copy @A@ was another Rosa, and the gate said that her baptism was missing."""
        self.file("vault/stage_a/rosa.md", "| Record | Name | Fact | Date | State |\n|---|---|---|---|---|\n| @A@ | Rosa Melro | baptism | 4 AUG 1647 | enter |\n| @A@ |  | baptism | 4 AUG 1647 | enter |\n")
        public = whole(person("A", "Rosa /Cotovia/", "F", "BAPM 9 SEP 1701", "DEAT 1770"), person("B", "Rosa /Melro/", "F", "BAPM 4 AUG 1647", "DEAT 1702"))
        result = self.publish("ASK", public)
        self.assertEqual(result["facts"]["not_entered"], [])
        self.says(result, "2 lines of your reports name a record that is missing or somebody else here, or give no name.", "with --made-from")

    def test_no_report_to_compare_is_told(self) -> None:
        bad = self.file("vault/stage_a/rosa.md", "")
        bad.write_bytes("| Record | Fact | Date |\n|---|---|---|\n| @A@ | morte de Graça | 1740 |\n".encode("cp1252"))
        self.says(self.publish("ASK", whole(*self.PEOPLE, self.SOURCE)), "A report cannot be read, so nobody has compared it: ", "save it as UTF-8", "So nobody has compared what your reports say with this file.")
        bad.unlink()
        self.says(self.publish("ASK", whole(*self.PEOPLE, self.SOURCE)), "has a filled table \"Facts for the tree\". So nobody has compared what your reports say with this file.")

    def test_a_copy_that_lost_sources_on_the_way(self) -> None:
        def tree(xref: str, *cited: str, title: str = "Baptisms of Vila Nova, 1690-1710, /Users/ana/m0012.jpg") -> bytes:
            people = [person(f"{xref}{n}", f"{name} /Papoila/", "F", f"BIRT {1700 + n}", *cited, f"DEAT {1760 + n}", *cited) for n, name in enumerate(("Rosa", "Tecla", "Zita"))]
            return whole(*people, f"0 @S@ SOUR\n1 TITL {title}")
        private = str(self.file("private.ged", tree("I", "+2 SOUR @S@")))
        result = self.publish("ASK", tree("P", title="Baptisms of Vila Nova"), made_from=private)
        self.says(
            result, "In this copy 6 entries no longer name their source (3 births, 3 deaths), so nobody can check them. For example birth 1700 of @P0@ Rosa Papoila; death 1760 of @P0@ Rosa Papoila; "
            "birth 1701 of @P1@ Tecla Papoila. A program that cleans titles often drops the whole source. Keep a clean one, such as archive, register and picture. The same command with --json lists them all.",
            f"--made-from {hio.quoted(str(private))} --json",
        )
        self.assertEqual(len(result["facts"]["facts_without_their_source"]), 6)
        clean = self.publish("ASK", tree("P", "+2 SOUR @S@", title="Baptisms of Vila Nova"), made_from=private)
        self.assertNotIn("no longer name", json.dumps(clean))
        self.assertNotIn("--made-from", json.dumps(clean["reasons"]))
        self.says(self.publish("ASK", tree("P", "+2 SOUR @S@", title="Baptisms of Vila Nova")), "Name that tree with --made-from")

    def test_a_copy_that_lost_parents_and_partners(self) -> None:
        def tree(xref: str, *more: str) -> bytes:
            return whole(person(f"{xref}1", "Rosa /Papoila/", "F", "BIRT 1701"), person(f"{xref}2", "Ivo /Melro/", "M", "BIRT 1699"), *more, self.SOURCE)
        bare = person("I3", "Tomé /Papoila/", "M"), person("I4", "Zulmira /Cotovia/", "F")
        private = str(self.file("private.ged", tree("I", *bare, family("F1", "I3", "I4", "I1"), family("F2", "I2", "I4"))))
        result = self.publish("ASK", tree("P"), made_from=private)
        self.says(
            result, "In this copy 1 person has lost their parents and 1 person has lost their husband or wife, although the private tree names them. "
            "For example @P1@ Rosa Papoila (parents: Tomé Papoila, Zulmira Cotovia); @P2@ Ivo Melro (partners: Zulmira Cotovia).", "write down why they are missing", f"--made-from {hio.quoted(str(private))} --json",
        )
        self.assertEqual(result["facts"]["relatives_left_out"], {"parents": {"@P1@": ["Tomé Papoila", "Zulmira Cotovia"]}, "partners": {"@P2@": ["Zulmira Cotovia"]}})
        whole_copy = tree("P", *(card.replace("@I", "@P") for card in bare), family("F1", "P3", "P4", "P1"), family("F2", "P2", "P4"))
        self.assertNotIn("has lost", json.dumps(self.publish("ASK", whole_copy, made_from=private)))

    def test_many_lost_sources_give_a_short_list(self) -> None:
        def tree(*cited: str) -> bytes:
            return whole(*(person(f"I{n}", f"Ivo{n} /Melro/", "M", f"BIRT {1700 + n % 90}", *cited) for n in range(130)), self.SOURCE)
        result = self.publish("ASK", tree(), made_from=str(self.file("private.ged", tree("+2 SOUR @S@"))))
        self.says(result, "130 entries no longer name their source (130 births)", "The same command with --json lists the first 100.")
        self.assertEqual(len(result["facts"]["facts_without_their_source"]), 100)

    def test_the_private_tree_gives_no_living_name_away(self) -> None:
        private = whole(*self.PEOPLE, self.SOURCE, person("L", "Zulmira /Cotovia/", "F", "BIRT 3 MAY 1971", "+2 SOUR @S@"))
        copy = whole(*self.PEOPLE, self.SOURCE, person("L", "Zulmira /Cotovia/", "F", "BIRT 3 MAY 1971", "DEAT 1980"))
        result = self.publish("ASK", copy, made_from=str(self.file("private.ged", private)))
        self.says(result, "1 entry no longer names its source, so nobody can check it: birth (date hidden) of @L@ (possibly living).")
        self.assertNotIn("Zulmira", json.dumps([r["text"] for r in result["reasons"]] + result["next"]))

    LIA = person("L", "Lia Graça /Ventoinha/", "F", "BIRT 17 SEP 1977")

    def test_no_text_may_name_somebody_who_may_be_living(self) -> None:
        private = str(self.file("private.ged", whole(*self.PEOPLE, self.SOURCE, self.LIA)))
        copy = whole(*self.PEOPLE, self.SOURCE)
        for note in ("Her daughter Lia Ventoinha, who is shown here, has the photo.", "Perhaps born earlier, as Lia da Ventoinha told.", "(LIA GRAÇA VENTOINHA)", "Lia\u00a0Ventoinha"):
            with self.subTest(note=note):
                result = self.publish("STOP", copy.replace(b"1 BIRT", f"1 NOTE {note}\n1 BIRT".encode(), 1), made_from=private)
                self.says(result, f"names 1 person who may be living, by the record number of {private}: @L@ (@A@ NOTE).", "Take the names out, or find a death record.")
                self.hides(result, "Lia", "LIA", "Ventoinha", "VENTOINHA")
        for name, text in (("page.html", "<p>Our cousin Lia <b>Ventoinha</b> sent this.</p>"), ("page.md", "Thanks to Lia&nbsp;Ventoinha.")):
            with self.subTest(name=name):
                self.says(self.publish("STOP", text, name, made_from=private), "private.ged: @L@ (line 1). Take the names out")
                self.says(self.publish("ASK", text, name), "name your own tree with --made-from")
        for harmless in ("Her daughter Lia has the photo.", "Family Ventoinha", "Lia Papoila"):
            with self.subTest(harmless=harmless):
                result = self.publish("ASK", copy.replace(b"1 BIRT", f"1 NOTE {harmless}\n1 BIRT".encode(), 1), made_from=private)
                self.assertEqual((result["facts"]["names_of_living_people"], result["facts"]["perhaps_names_of_living_people"]), ({}, {}))

    def test_a_tree_is_a_tree_under_any_file_name(self) -> None:
        private = str(self.file("private.ged", whole(*self.PEOPLE, self.SOURCE, self.LIA)))
        tree = whole(*self.PEOPLE, self.SOURCE, self.LIA)
        as_tree, as_text = (self.publish("STOP", tree, name, made_from=private) for name in ("public.ged", "public.txt"))
        self.assertEqual([reason["text"].replace("public.ged", "public.txt") for reason in as_tree["reasons"]], [reason["text"] for reason in as_text["reasons"]])
        self.says(self.publish("STOP", b"The mill stood here.", "public.ged", made_from=private), "public.ged")

    def test_words_that_may_name_somebody_living_go_to_a_person(self) -> None:
        private = str(self.file("private.ged", whole(*self.PEOPLE, self.SOURCE, self.LIA)))
        for note in ("The act of 1841 names Lia Ventoinha.", "Lia, Ventoinha", "Photo: Lia Graça, Porto", "The parish of Santa Lia Ventoinha"):
            with self.subTest(note=note):
                result = self.publish("ASK", whole(*self.PEOPLE, self.SOURCE).replace(b"1 BIRT", f"1 NOTE {note}\n1 BIRT".encode(), 1), made_from=private)
                self.says(result, "These places may name somebody who is living, or a namesake of long ago: @L@ (@A@ NOTE).", "take out the name of a living person")
                self.assertEqual((result["facts"]["names_of_living_people"], result["facts"]["perhaps_names_of_living_people"]), ({}, {"@L@": ["@A@ NOTE"]}))
                self.hides(result, "Lia", "Ventoinha")

    def test_words_that_hardly_name_somebody_living_are_told_apart(self) -> None:
        """Two things speak against it. Silence would be wrong, and so would the same weight as for the others."""
        private = str(self.file("private.ged", whole(*self.PEOPLE, self.SOURCE, self.LIA)))
        for note in ("The act of 1841 names Lia, Ventoinha.", "In 1841 the parish of Santa Lia Ventoinha", "In 1841 the parish of Santa Lia, Ventoinha"):
            with self.subTest(note=note):
                result = self.publish("ASK", whole(*self.PEOPLE, self.SOURCE).replace(b"1 BIRT", f"1 NOTE {note}\n1 BIRT".encode(), 1), made_from=private)
                self.says(result, "Here the words hardly mean somebody who is living, because two things speak against it, such as an old year and a loose form: @L@ (@A@ NOTE).")
                self.assertEqual([result["facts"][f"{how}names_of_living_people"] for how in ("", "perhaps_", "hardly_")], [{}, {}, {"@L@": ["@A@ NOTE"]}])
                self.hides(result, "Lia", "Ventoinha")

    def test_the_answer_says_for_whom_nothing_was_looked_for(self) -> None:
        page, name = "Our cousin Lia Ventoinha sent this.", "page.txt"
        nobody = "0 @N@ INDI\n1 SEX F\n1 BIRT\n2 DATE 1980"
        for people, answer, text in (
            ((self.LIA, nobody), "STOP", "1 person who may be living has no first name and surname in"), ((nobody,), "ASK", "so nothing was looked for: @N@."),
            ((self.LIA, person("P", "/Ventoinha/", "F", "BIRT 1985"), person("Q", "Zita", "F", "BIRT 1986")), "STOP", "2 people who may be living have no first name and surname in"),
            ((self.LIA,), "STOP", ""),
            ([nobody.replace("@N@", f"@N{n}@") for n in range(1, 7)], "ASK", "so nothing was looked for: @N1@, @N2@, @N3@, @N4@, @N5@, @N6@."),
            ([nobody.replace("@N@", f"@N{n}@") for n in range(1, 9)], "ASK", "so nothing was looked for: @N1@, @N2@, @N3@, @N4@, @N5@, @N6@ and 2 more."),
        ):
            result = self.publish(answer, page, name, made_from=str(self.file("private.ged", whole(*self.PEOPLE, self.SOURCE, *people))))
            self.says(result, text)
            self.assertEqual("nothing was looked for" in json.dumps(result), bool(text))

    def test_faults_of_the_tree_at_home_can_hide_people(self) -> None:
        page, private = "Our cousin Lia Ventoinha sent this.", whole(*self.PEOPLE, self.SOURCE, self.LIA)
        twice = whole(*self.PEOPLE, self.SOURCE, self.LIA.replace("@L@", "@A@"))
        result = self.publish("STOP", page, "page.txt", made_from=str(self.file("twice.ged", twice)))
        self.says(result, "twice.ged has faults, so people or names can be missing from this check. One number for two records: @A@.", "twice.ged: @A@ (line 1). Take the names out")
        marked = private.replace(b"0 @L@", "\ufeff0 @L@".encode())
        self.says(self.publish("STOP", page, "page.txt", made_from=str(self.file("marked.ged", marked))), "marked.ged: @L@ (line 1). Take the names out")
        for encoding in ("utf-16-le", "utf-32"):
            unread = self.file("unread.ged", private.decode().encode(encoding))
            self.says(self.publish("STOP", page, "page.txt", made_from=str(unread)), f"No people were found in {unread}, so nobody was looked for.")

    def test_a_web_page_is_searched_line_by_line_and_so_is_its_name(self) -> None:
        private = str(self.file("private.ged", whole(*self.PEOPLE, self.SOURCE, self.LIA)))
        page = "<html>\n<p>The mill</p>\n<img src='a.jpg' alt='Lia Ventoinha'>\n<p>Lia Papoila</p>\n<p>Thanks to Lia &amp; Gil Ventoinha</p>\n</html>"
        result = self.publish("STOP", page, "page.html", made_from=private)
        self.says(result, "private.ged: @L@ (line 3 and 1 more). Take the names out")
        self.assertEqual(result["facts"]["names_of_living_people"], {"@L@": ["line 3", "line 5"]})
        for name, content in (("Lia Ventoinha.html", "<p>The mill</p>"), ("lia_ventoinha.ged", whole(*self.PEOPLE, self.SOURCE)), ("lia_ventoinha.png", png(9, 9) + b"\xff\xfe"), ("Lia-Ventoinha.pdf", b"%PDF-1.7")):
            with self.subTest(name=name):
                self.assertEqual(self.publish("STOP", content, name, made_from=private)["facts"]["names_of_living_people"], {"@L@": ["the file name"]})

    def test_a_person_can_accept_words(self) -> None:
        private = str(self.file("private.ged", whole(*self.PEOPLE, self.SOURCE, self.LIA)))
        page = "<p>The mill of Lia Ventoinha stood here.</p>"
        for allowed, answer in (("mill of Lia Ventoinha", "ASK"), ("lia ventoinha", "ASK"), ("Ventoinha", "STOP"), ("mill of Lia", "STOP")):
            with self.subTest(allowed=allowed):
                (self.vault / "living_shield_patterns.json").write_text(json.dumps({"forbidden_patterns": ["Zulmira"], "allowed_patterns": [allowed]}), encoding="utf-8")
                result = self.publish(answer, page, "page.html", made_from=private)
                self.assertEqual(result["facts"]["names_of_living_people"], {} if answer == "ASK" else {"@L@": ["line 1"]})
        self.says(result, "Then a person adds the words to allowed_patterns in living_shield_patterns.json.")

    def test_a_name_that_somebody_dead_has_too_gives_nobody_away(self) -> None:
        for name, note, answer in (
            ("Lia /Ventoinha Melro/", "The act of 1841 names Lia Ventoinha.", "ASK"), ("Lia /Ventoinha Melro/", "Told by Lia Graça Ventoinha.", "STOP"),
            ("Ana Lia /Ventoinha/", "The act of 1841 names Ana Lia Ventoinha.", "ASK"), ("Ana Lia /Ventoinha/", "The act names Lia Ventoinha.", "STOP"),
            ("Lia /Ventoinha/", "Lia Ventoinha stands in the act of 1841.", "ASK"), ("Ana Lia /Ventoinha/", "Ana Lia Ventoinha stands in the act of 1841.", "ASK"),
        ):
            with self.subTest(name=name, note=note):
                dead = person("D", name, "F", "BIRT 1802", "DEAT 1870")
                private = str(self.file("private.ged", whole(*self.PEOPLE, self.SOURCE, self.LIA, dead)))
                self.publish(answer, whole(*self.PEOPLE, self.SOURCE, dead).replace(b"1 BIRT", f"1 NOTE {note}\n1 BIRT".encode(), 1), made_from=private)

    def test_a_person_of_the_copy_with_the_name_of_somebody_living_needs_a_look(self) -> None:
        private = str(self.file("private.ged", whole(*self.PEOPLE, self.SOURCE, self.LIA)))
        result = self.publish("ASK", whole(*self.PEOPLE, self.SOURCE, person("P7", "Lia /Ventoinha/", "F", "BIRT 1702", "DEAT 1760")), made_from=private)
        self.says(result, f"1 person of this file has a name that {private} has only for somebody who may be living: @P7@ (@L@).", "One person?")
        self.assertEqual((result["facts"]["names_of_living_people"], result["facts"]["names_like_living_people"]), ({}, {"@P7@": "@L@"}))

    def test_a_quoted_note_names_nobody_who_may_be_living(self) -> None:
        tree = whole(*self.PEOPLE, family("F", "A", "", "B"), self.SOURCE)
        for note in ("Not proved: Lia Ventoinha says that the father is another man.", "Rosa was born on 4 May 1700, not 3 May 1700, as Lia Ventoinha found."):
            with self.subTest(note=note):
                private = str(self.file("private.ged", whole(*self.PEOPLE, family("F", "A", "", "B"), self.SOURCE, self.LIA).replace(b"1 FAMC @F@", f"1 NOTE {note}\n1 FAMC @F@".encode())))
                result = self.publish("ASK", tree, made_from=private)
                self.hides(result, "Lia", "Ventoinha")
                self.says(result, "(these words may name somebody who is living. Read them in the tree)")

    def test_a_quotation_that_ends_inside_a_name_gives_nothing_away(self) -> None:
        """An answer shows only the first part of a long note. The cut can fall between the words of a name, and "Lia Vent..." alone is no name for the search."""
        tree = whole(*self.PEOPLE, family("F", "A", "", "B"), self.SOURCE)
        hidden = 0
        for start, end in (("Not proved: another man can be the father,", "as Lia Ventoinha says"), ("Rosa was born on 4 May 1700, not 3 May 1700,", "as Lia Ventoinha found"), ("So Ivo Melro, who is shown here, is not her father,", "as Lia Ventoinha told")):
            for length in range(0, 260, 5):
                note = f"{start} {'and so on ' * 26}"[:len(start) + 1 + length] + f" {end}."
                private = str(self.file("private.ged", whole(*self.PEOPLE, family("F", "A", "", "B"), self.SOURCE, self.LIA).replace(b"1 FAMC @F@", f"1 NOTE {note}\n1 FAMC @F@".encode())))
                copy = tree if "shown here" not in start else tree.replace(b"1 FAMC @F@", f"1 NOTE {note}\n1 FAMC @F@".encode())
                result = self.before("publish", "ASK" if copy == tree else "STOP", file=str(self.file("public.ged", copy)), to="example.org", made_from=private)
                self.hides(result, "Lia", "Vent")
                hidden += "these words may name somebody who is living" in json.dumps(result)
        self.assertGreater(hidden, 60)

    def test_a_copy_that_drops_a_doubt_needs_a_person(self) -> None:
        tree = whole(*self.PEOPLE, family("F", "A", "", "B"), self.SOURCE)
        private = str(self.file("private.ged", tree.replace(b"1 FAMC @F@", b"1 NOTE Candidate only: the father of this woman is disputed.\n1 FAMC @F@")))
        result = self.publish("ASK", tree, made_from=private)
        self.says(result, "The private tree holds a doubt about 1 person, and this copy does not say so.", "@B@ Rosa Papoila: \"Candidate only: the father", "Readers copy it as proved")
        for copy in (tree.replace(b"1 FAMC @F@", b"1 NOTE Her father is not proved.\n1 FAMC @F@"), whole(*self.PEOPLE, self.SOURCE)):
            self.assertNotIn("Readers copy it as proved", json.dumps(self.publish("ASK", copy, made_from=private)))

    def test_titles_go_to_a_new_file_for_the_person(self) -> None:
        tree, target = gedcom(*self.PEOPLE, self.SOURCE), self.dir / "titles.txt"
        self.publish("ASK", tree, titles_out=str(target))
        self.assertEqual(target.read_text(encoding="utf-8"), "Baptisms of Vila Nova, 1690-1710\n")
        self.says(self.publish("STOP", tree, titles_out=str(target)), "exists already")

    def test_a_folder_is_refused(self) -> None:
        self.before("publish", "STOP", file=str(self.vault), to="example.org")


if __name__ == "__main__":
    unittest.main()
