"""Tests for the rules file, for the search for private text, and for the names of registers and pages."""
import copy
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import harness_io as hio  # noqa: E402
import lessons as ls  # noqa: E402
import public_text as pt  # noqa: E402
import vault_lookup as vl  # noqa: E402


class LessonsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = hio.read_json(ls.DEFAULT_LESSONS_PATH)

    def problems(self, **changes) -> str:
        """Problems of the shipped file after a change in its first rule. None removes a field."""
        data = copy.deepcopy(self.data)
        for field, value in changes.items():
            data["lessons"][0].pop(field) if value is None else data["lessons"][0].update({field: value})
        return " ".join(ls.problems_in(data))

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = ls.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_the_shipped_rules_are_valid_and_public(self) -> None:
        self.assertEqual(ls.problems_in(self.data), [])
        self.assertEqual(self.run_cli("--check"), (0, f"{len(self.data['lessons'])} rules, no problems.\n", ""))

    def test_private_text_in_a_rule_is_refused(self) -> None:
        for text, kind in (
            ("see @I000001@", "record number"), ("task T-20000101T000000Z", "task or change number"), ("claim C0000", "internal list number"),
            ("see /Users/ana/tree.ged", "local path"), ("in My Drive/Family/tree.ged", "local path"), ("ask ana@example.org", "e-mail address"),
            ("call +351 912 345 678", "phone number"),
        ):
            for field in ("rule", "why", "guard"):
                with self.subTest(text=text, field=field):
                    self.assertIn(kind, self.problems(**{field: f"Something happened, {text}."}))

    def test_a_broken_rule_is_refused_with_a_reason(self) -> None:
        for change, part in (
            ({"why": None}, "the field why is missing"), ({"steps": ["cook"]}, "steps must be"), ({"severity": "huge"}, "severity must be"),
            ({"rule": "x" * 241}, "the limit is 240"), ({"command": "rm -rf"}, "must start with \"archivist \""), ({"colour": "red"}, "unknown field colour"),
            ({"id": "two words"}, "the id may hold"), ({"id": self.data["lessons"][1]["id"]}, "used twice"),
        ):
            with self.subTest(change=change):
                self.assertIn(part, self.problems(**change))
        self.assertIn("No rule covers the step handoff", " ".join(ls.problems_in({"lessons": [r for r in self.data["lessons"] if "handoff" not in r["steps"]]})))

    def test_a_broken_file_never_looks_like_no_rules(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rules.json"
            self.assertEqual(self.run_cli("--check", str(path))[0], 2)
            path.write_text('{"lessons": []}', encoding="utf-8")
            self.assertEqual(self.run_cli("--check", str(path))[0], 2)

    def test_each_step_gets_a_few_rules_and_the_most_serious_first(self) -> None:
        for step in ls.STEPS:
            with self.subTest(step=step):
                result = ls.for_step(step)
                self.assertLessEqual(result["shown"], ls.DEFAULT_LIMIT)
                self.assertGreaterEqual(result["shown"], 3)
                ranks = [ls.SEVERITIES.index(item["severity"]) for item in ls.for_step(step, limit=0)["lessons"]]
                self.assertEqual(ranks, sorted(ranks))
        with self.assertRaises(ValueError):
            ls.for_step("cook")

    def test_the_short_form_is_the_rule_and_its_command(self) -> None:
        code, text, _ = self.run_cli("--step", "read")
        self.assertEqual(code, 0)
        self.assertNotIn("Why:", text)
        self.assertIn("More: --limit 0", text)
        self.assertLess(len(text), 2000)
        self.assertIn("Why:", self.run_cli("--step", "read", "--full")[1])
        self.assertEqual(json.loads(self.run_cli("--json")[1])["total"], len(self.data["lessons"]))


class PublicTextTests(unittest.TestCase):
    def kinds(self, text: str) -> set[str]:
        return {leak.kind for leak in pt.leaks(text)}

    def test_private_text_is_found(self) -> None:
        for text, kind in (
            ("ana.silva@example.org", "e-mail address"), ("(555) 123-4567", "phone number"), ("+351 912 345 678", "phone number"), ("00351 912345678", "phone number"),
            ("call 00351912345678", "phone number"), ("the film is ready, call 00351912345678", "phone number"),
            ("/home/ana/tree.ged", "local path"), ("C:\\Users\\Ana\\tree.ged", "local path"), ("~/Documents/tree.ged", "local path"), ("file:///tmp/x", "local path"),
            ("@P12@ is the father", "record number of a tree file"), ("CHG-20000101T000000Z-x", "task or change number"), ("SPAN-0000-A", "internal list number"),
            ("shares 40 cM on Chr 1", "DNA data"), ("GEDmatch kit A123456", "DNA data"),
        ):
            with self.subTest(text=text):
                self.assertIn(kind, self.kinds(text))

    def test_ordinary_text_is_not_flagged(self) -> None:
        for text in (
            "Baptisms 1700-1710, CNT14/3/7, f. 24v, image 0012", "pictures 0012 0013 0014", "died 3 MAY 1750, buried 4 MAY 1750", "PT-ADAVR-PMLD08-2-4_m0010.jpg",
            "ISBN 978-972-8567-12-3", "see https://example.org/home/page", "a segment > 15 cM", "a leaf of 30 cm", "and/or", "tax roll of 1721, 1722 and 1723",
            "FamilySearch film 008185753, image 310", "DGS 008187418, image 877", "microfilme n.º 005614879", "Image group number: 008185753",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.kinds(text), set())

    def test_a_sentence_from_which_a_name_was_cut(self) -> None:
        self.assertEqual(len(pt.holes("Wife of and daughter of across seven records.")), 2)
        self.assertEqual(pt.holes("Daughter of Tomé Papoila and wife of Rui Cotovia."), [])

    def test_private_patterns_say_which_rule_hit_and_not_the_name(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / pt.PRIVATE_PATTERNS_FILE
            self.assertIsNone(pt.read_private_patterns(path))
            path.write_text(json.dumps({"forbidden_patterns": ["Graça Cotovia"], "allowed_patterns": ["archive@example.org"]}), encoding="utf-8")
            found = list(pt.leaks("Letter of graça cotovia to archive@example.org", patterns=pt.read_private_patterns(path)))
            self.assertEqual([(leak.kind, leak.found) for leak in found], [("private pattern", "rule 1")])
            for broken in ('{"forbidden_patterns": "Graça"}', '{"forbidden_patterns": [""]}', '{"forbidden_patterns": ["("]}'):
                path.write_text(broken, encoding="utf-8")
                with self.assertRaises(ValueError):
                    pt.read_private_patterns(path)


class LookupTests(unittest.TestCase):
    def test_one_register_in_several_spellings(self) -> None:
        for other in ("CNT14/3/7", "PT/AUC/PAR/CNT14/003/0007", "cnt14-003-0007", "CNT14_3_7_m0012.jpg", "CNT14/3"):
            with self.subTest(other=other):
                self.assertTrue(vl.share_a_code("CNT14/003/0007", other))
        for other in ("CNT14/3/8", "CNT15/3/7", "CNT1/43/7", "f. 14"):
            with self.subTest(other=other):
                self.assertFalse(vl.share_a_code("CNT14/003/0007", other))

    def test_a_register_without_a_code_is_known_by_its_words(self) -> None:
        register = vl.Register("Baptisms of Vila Nova, book 3")
        self.assertTrue(register.named_in("read: vila nova baptisms, book 03, all pages"))
        self.assertFalse(register.named_in("Baptisms of Vila Velha, book 3"))

    def test_a_leaf_is_not_a_picture(self) -> None:
        self.assertEqual(vl.page_names("m0318"), vl.page_names("image 318"))
        self.assertTrue(vl.same_page(vl.page_names("0318"), vl.page_names("CNT14_m0318.jpg")))
        self.assertFalse(vl.same_page(vl.page_names("f. 318"), vl.page_names("m0318")))
        self.assertTrue(vl.same_page(vl.page_names("fl. 24v"), vl.page_names("folha 24 verso")))
        self.assertFalse(vl.same_page(vl.page_names("f. 24r"), vl.page_names("f. 24v")))
        self.assertTrue(vl.same_page(vl.page_names("f. 24"), vl.page_names("24v")))

    def test_years_without_the_date_of_the_log(self) -> None:
        self.assertEqual(vl.year_range("| 2026-12-01 | CNT14 | 1700-1710 |"), (1700, 1710))
        self.assertIsNone(vl.year_range("| 2026-12-01 | m0012 to m0040 |"))


class TrapTests(unittest.TestCase):
    def test_a_code_is_certainly_wrong_only_for_its_own_place(self) -> None:
        (sure,), (open_case,) = hio.detect_archive_traps("Liceia, MMV07"), hio.detect_archive_traps("MMV07")
        self.assertEqual((sure["certain"], open_case["certain"]), (True, False))
        self.assertEqual(hio.detect_archive_traps("Avelas de Caminho, PAND04"), [])
        self.assertEqual(hio.detect_archive_traps("MMV071"), [])
        with self.assertRaises(FileNotFoundError):
            hio.detect_archive_traps("MMV07", ROOT / "config" / "no_such_file.json")


if __name__ == "__main__":
    unittest.main()
