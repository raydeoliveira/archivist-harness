"""Tests for undo files and for the checks before a tree replaces another or goes public. All families are invented."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import gedcom_history as gh  # noqa: E402
from test_preflight import whole  # noqa: E402
from test_tree_check import family, gedcom, person  # noqa: E402

THIS_YEAR = date.today().year


def village(count: int) -> bytes:
    return gedcom(*(person(f"I{n}", f"Anselmo{'abcdefghij'[n % 10]} /Ventoinha/", "M", f"BIRT {1 + n % 28} MAR {1700 + n % 90}", "+1 DEAT Y") for n in range(count)))


class TreeCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def file(self, name: str, content: bytes) -> str:
        path = self.dir / name
        path.write_bytes(content)
        return str(path)

    def run_tool(self, *argv: str) -> tuple[int, dict | str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = gh.main(list(argv))
        text = out.getvalue()
        return code, json.loads(text) if text.startswith("{") else text


class ReplaceTests(TreeCase):
    def replace(self, before: bytes, after: bytes, *more: str) -> tuple[int, dict | str]:
        return self.run_tool("stage-b-preflight", "--before", self.file("old.ged", before), "--after", self.file("new.ged", after), *more)

    def test_an_empty_or_cut_tree_is_refused(self) -> None:
        old = village(50)
        for name, new in (("empty", gedcom()), ("no bytes", b""), ("cut in the middle", old[:len(old) // 2]), ("6 of 50 people", village(6))):
            with self.subTest(name):
                code, result = self.replace(old, new)
                self.assertEqual(code, 2)
                self.assertFalse(result["pass"])
        self.assertIn("44 people and 0 families of the old version are missing", result["reason"])
        self.assertIn("--allow-removed 44", result["reason"])

    def test_a_removal_on_purpose_needs_the_number(self) -> None:
        self.assertEqual(self.replace(village(50), village(48), "--allow-removed", "1")[0], 2)
        code, result = self.replace(village(50), village(48), "--allow-removed", "2", "--patch-out", str(self.dir / "undo.gz"))
        self.assertEqual((code, result["changes"]["people"]), (0, [50, 48]))
        self.assertTrue((self.dir / "undo.gz").exists())

    def test_only_new_probable_errors_block(self) -> None:
        mother = person("W", "Rosa /Papoila/", "F", "BIRT 1 MAY 1750", "+1 DEAT Y")
        child = person("C", "Joana /Papoila/", "F", "BIRT 1 MAY 1700", "+1 DEAT Y")
        wrong, right = whole(mother, child, family("F", "", "W", "C")), whole(mother, child)
        self.assertEqual(self.replace(wrong, wrong)[0], 0)
        code, result = self.replace(right, wrong)
        self.assertEqual(code, 2)
        self.assertIn("1 new probable error.", result["reason"])

    def test_the_public_check_is_possible_in_the_same_step(self) -> None:
        old, new = village(3), gedcom(*village(3).decode().splitlines()[2:-1], person("L", "Zulmira /Papoila/", "F", f"BIRT 1 MAY {THIS_YEAR - 30}"))
        self.assertEqual(self.replace(old, new)[0], 0)
        code, result = self.replace(old, new, "--public-check")
        self.assertEqual(code, 2)
        self.assertIn("privacy", result["reason"])


class AuditTests(TreeCase):
    def audit(self, content: bytes, *more: str) -> tuple[int, dict]:
        return self.run_tool("audit-gedcom", self.file("tree.ged", content), *more)

    def test_who_may_be_living(self) -> None:
        may_live = {
            "no date at all": (), "baptism only": (f"BAPM 3 MAY {THIS_YEAR - 36}",), "no death": (f"BIRT {THIS_YEAR - 100}",),
            "only a tick": (f"BIRT {THIS_YEAR - 100}", "+1 DEAT Y"),
        }
        dead = {
            "dated death": (f"BIRT {THIS_YEAR - 96}", f"DEAT 4 JUN {THIS_YEAR - 20}"), "old": ("BIRT 1790",),
            "death with a source": (f"BIRT {THIS_YEAR - 96}", "+1 DEAT Y", "+2 SOUR Deaths, book 3, f. 4"),
        }
        for name, facts in (may_live | dead).items():
            with self.subTest(name):
                code, result = self.audit(gedcom(person("I1", "Zulmira /Papoila/", "F", *facts)), "--public-check")
                self.assertEqual(code, 2 if name in may_live else 0, result["privacy_hits"])
                self.assertNotIn("Zulmira", json.dumps(result))

    def test_an_earlier_cut_off_year_and_open_dates(self) -> None:
        """A date such as "after 1700" has no last day. That must not stop the whole check."""
        old = THIS_YEAR - 120
        tree = whole(
            person("A", "Zulmira /Papoila/", "F", f"BIRT {old}"), person("H", "Tomé /Ventoinha/", "M", "BIRT AFT 1700"), person("C", "Rui /Ventoinha/", "M", "BIRT 1725"),
            person("X", "Ivo /Melro/", "M", "BIRT AFT 1700", "DEAT 1790"), family("F", "H", "", "C"),
        )
        self.assertEqual(self.audit(tree, "--public-check")[1]["privacy_hits"], [])
        code, result = self.audit(tree, "--public-check", "--living-cutoff", str(old))
        self.assertEqual(code, 2)
        self.assertIn("1 person may be living", result["privacy_hits"][0])
        self.assertIn("@A@", result["privacy_hits"][0])

    def test_addresses_and_telephone_numbers(self) -> None:
        for text in ("+351 912 345 678", "00351 912 345 678", "(555) 123-4567", "ana@example.org", "/Users/ana/tree.ged"):
            with self.subTest(text):
                content = gedcom(person("I1", "Anselmo /Ventoinha/", "M", "BIRT 1700", f"+1 NOTE ask {text} for more"))
                self.assertEqual(self.audit(content)[0], 0)
                self.assertEqual(self.audit(content, "--public-check")[0], 2)

    def test_fields_that_are_private_whatever_they_hold(self) -> None:
        for line, kind in (
            ("1 RESN confidential", "marked as private"), ("1 _PRIV Y", "marked as private"), ("1 SSN 000-00-0000", "identity number"),
            ("1 NOTE shares 45 cM with a cousin", "DNA data"),
        ):
            with self.subTest(line):
                content = gedcom(person("I1", "Anselmo /Ventoinha/", "M", "BIRT 1700", "+" + line))
                self.assertEqual(self.audit(content)[0], 0)
                code, result = self.audit(content, "--public-check")
                self.assertEqual(code, 2)
                self.assertIn(kind.lower(), result["privacy_hits"][0].lower())
                self.assertNotIn("000-00", json.dumps(result))
        for line in ("1 RESN locked", "1 _PRIV N"):
            self.assertEqual(self.audit(gedcom(person("I1", "Anselmo /Ventoinha/", "M", "BIRT 1700", "+" + line)), "--public-check")[0], 0)

    def test_a_missing_private_list_is_an_error(self) -> None:
        code, text = self.audit(village(2), "--public-check", "--shield-config", str(self.dir / "none.json"))
        self.assertEqual(code, 2)
        self.assertIn("nobody searched for the private names", text)

    def test_a_child_older_than_the_mother_is_not_clean(self) -> None:
        tree = whole(person("W", "Rosa /Papoila/", "F", "BIRT 1750"), person("C", "Joana /Papoila/", "F", "BIRT 1700"), family("F", "", "W", "C"))
        code, result = self.audit(tree)
        self.assertEqual((code, result["clean"], result["structure_ok"]), (1, False, True))
        self.assertIn("Rosa", result["probable_errors"][0])

    def test_a_letter_that_is_cut_in_two_is_named(self) -> None:
        cut = b"0 HEAD\n1 CHAR UTF-8\n0 @I1@ INDI\n1 NAME Ana\n1 NOTE Jo\xc3\n2 CONC \xa3o\n0 TRLR\n"
        code, result = self.audit(cut)
        self.assertEqual(code, 2)
        self.assertIn("@I1@", result["file_faults"][0])

    def test_a_file_without_an_end_or_without_people(self) -> None:
        self.assertIn("cut off", self.audit(village(3).replace(b"0 TRLR", b""))[1]["file_faults"][0])
        self.assertEqual(self.audit(village(3).replace(b"\n", b"\r"))[1]["file_faults"], [])
        self.assertIn("no person", self.audit(gedcom())[1]["file_faults"][0])


class UndoTests(TreeCase):
    def undo(self, before: bytes, after: bytes) -> None:
        old, new, patch = self.file("old.ged", before), self.file("new.ged", after), str(self.dir / "undo.gz")
        self.assertEqual(self.run_tool("create-patch", "--before", old, "--after", new, "--out", patch)[0], 0)
        self.assertEqual(gh.reconstruct_before(Path(new), Path(patch)), before)
        self.assertEqual(self.run_tool("verify-patch", "--after", new, "--patch", patch)[0], 0)

    def test_damaged_bytes_and_other_line_ends_come_back_exactly(self) -> None:
        self.undo(b"0 HEAD\r\n0 @I1@ INDI\r\n1 NOTE Jo\xc3\r\n2 CONC \xa3o\x85\r\n0 TRLR", b"0 HEAD\n0 @I1@ INDI\n1 NOTE Jo\xc3\xa3o\n0 TRLR\n")

    def test_an_undo_file_of_another_change_is_kept(self) -> None:
        self.undo(village(5), village(4))
        code, text = self.run_tool("create-patch", "--before", self.file("a", village(9)), "--after", self.file("b", village(8)), "--out", str(self.dir / "undo.gz"))
        self.assertEqual(code, 2)
        self.assertIn("NOT DONE", text)
        self.assertEqual(gh.reconstruct_before(Path(self.file("new.ged", village(4))), self.dir / "undo.gz"), village(5))

    def test_an_undo_file_works_only_on_its_own_version(self) -> None:
        self.undo(village(5), village(4))
        code, text = self.run_tool("verify-patch", "--after", self.file("other.ged", village(3)), "--patch", str(self.dir / "undo.gz"))
        self.assertEqual(code, 2)
        self.assertIn("not the version to which this undo file belongs", text)

    def test_a_large_tree_takes_seconds(self) -> None:
        old = village(15000)
        new = old.replace(b"BIRT", b"BAPM", 40).replace(b"1700", b"1701", 900)
        start = time.monotonic()
        self.undo(old, new)
        self.assertLess(time.monotonic() - start, 15)


if __name__ == "__main__":
    unittest.main()
