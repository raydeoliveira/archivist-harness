"""Tests for the rules file, for the search for private text, and for the names of registers and pages."""
import copy
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import sys
import tempfile
import unicodedata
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
                critical = [item for item in self.data["lessons"] if step in item["steps"] and item["severity"] == "critical"]
                self.assertEqual(result["shown"], max(ls.DEFAULT_LIMIT, len(critical)), "every critical rule, and at least five")
                self.assertLessEqual(len(critical), 6, "more than six rules at once are not read")
                ranks = [ls.SEVERITIES.index(item["severity"]) for item in ls.for_step(step, limit=0)["lessons"]]
                self.assertEqual(ranks, sorted(ranks))
        with self.assertRaises(ValueError):
            ls.for_step("cook")

    def test_the_short_form_is_the_rule_and_its_command(self) -> None:
        code, text, _ = self.run_cli("--step", "read")
        self.assertEqual(code, 0)
        self.assertNotIn("Why:", text)
        self.assertIn("More: --limit 0", text)
        self.assertLess(len(text), 2200)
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

    def test_telephone_numbers_are_found_in_every_spelling(self) -> None:
        for text in (
            "+351 912 345 678", "+351912345678", "+351-912-345-678", "+351 (0) 912 345 678", "(+351) 912 345 678", "+351 912 045 678", "00351 912 345 678", "00 351 912 345 678", "00351-912-345-678", "00351.912.345.678",
            "00351912345678", "00351 912 045 678", "00351 91 234 56 78", "tel:00351912345678", "0044 (0)20 7946 0958", "0044 0207 946 0958", "0049 3012 3456", "001 555 123 4567", "00376123456", "00853 2888 1234",
            "(555) 123-4567", "(555)123-4567", "555-123-4567", "555.123.4567", "+1 (555) 123-4567", "tel. 912 345 678", "Tel.: (239) 123 456", "telemóvel: 912345678", "Phone 5551234567", "phone number is 2888 1234",
            "film 00351912345678", "films 008123456 and 008123467, call 00351 912 345 678", "film 008123456, tel. +351 912 345 678", "films 008123456, 00351912345678", "DGS 008123456, (555) 123-4567",
        ):
            with self.subTest(text=text):
                self.assertEqual([leak.kind for leak in pt.leaks(text)], ["phone number"])

    def test_film_and_picture_numbers_are_no_telephone_numbers(self) -> None:
        for text in (
            "films 008123456 and 008123467", "filmes 008123456, 008123467 e 008123480", "films 008123456 008123467", "film 008123456 – 008123480", "films 008123456/008123467", "filmes n.º 008123456, n.º 008123467",
            "DGS 008123456 (images 12-40) and 008123467 (images 1-20)", "film numbers 008123456 and 008123467", "films:\n- 008123456\n- 008123467", "| film | images |\n| --- | --- |\n| 008123456 | 1-40 |", "FamilySearch 008123456",
            "film (008123456)", "film 008123456 12-40", "films 008123456 310, 008123467 311", "film 008 123 456", "images 0012 0013 0014", "images 0012 1722-1730", "0012 0013 12 May", "the telephone came in 1912-1913", "born 1700 +1750-1760",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.kinds(text), set())

    def test_ordinary_text_is_not_flagged(self) -> None:
        for text in (
            "Baptisms 1700-1710, CNT14/3/7, f. 24v, image 0012", "pictures 0012 0013 0014", "died 3 MAY 1750, buried 4 MAY 1750", "PT-ADAVR-PMLD08-2-4_m0010.jpg",
            "ISBN 978-972-8567-12-3", "see https://example.org/home/page", "a segment > 15 cM", "a leaf of 30 cm", "and/or", "tax roll of 1721, 1722 and 1723",
            "FamilySearch film 008123401, image 310", "DGS 008123412, image 877", "microfilme n.º 005614879", "Image group number: 008123401",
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
            private = pt.read_private_patterns(path)
            for name in ("Graça\nCotovia", "Graça  Cotovia", "Graça /Cotovia/", "Gra&ccedil;a&nbsp;Cotovia", "&lt;b&gt;Gra&amp;ccedil;a&lt;/b&gt; Cotovia", "Graça<br>Cotovia", unicodedata.normalize("NFD", "Graça Cotovia")):
                with self.subTest(name=name):
                    self.assertEqual([leak.kind for leak in pt.leaks(f"Letter of {name}, 1890", patterns=private)], ["private pattern"])
            self.assertEqual(list(pt.leaks("Letter of Graça. Cotovia is a place, and Graça/Cotovia a brand", patterns=private)), [])
            path.write_text('{"forbidden_patterns": []}', encoding="utf-8")
            self.assertEqual(list(pt.leaks("Letter of Graça Cotovia", patterns=pt.read_private_patterns(path))), [])
            for broken in ('{"forbidden_patterns": "Graça"}', '{"forbidden_patterns": [""]}', '{"forbidden_patterns": ["("]}', '{"patterns": ["Graça"]}', '{}', '["Graça"]', '"Graça"', "5"):
                path.write_text(broken, encoding="utf-8")
                with self.subTest(broken), self.assertRaises(ValueError):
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
        self.assertFalse(register.named_in("| 2026-12-03 | Baptisms of Vila Nova, book 2 |"))
        self.assertTrue(vl.Register("ГАСО Ф. 6 Оп. 2 Д. 12").named_in("| 2026-12-01 | ГАСО ф. 6 оп. 2 д. 12 | 1820-1830, m0001-m0040 |"))
        self.assertFalse(vl.Register("ГАСО Ф. 6 Оп. 2 Д. 12").named_in("| 2026-12-01 | ГАСО Ф. 6 Оп. 2 Д. 45 | 1820-1830, m0001-m0040 |"))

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
        for text, years in {"1820-24": (1820, 1824), "1798/99": (1798, 1799), "1820s": (1820, 1829), "1700s": (1700, 1799), "1720-12": (1720, 1720), "1820-124": (1820, 1820), "in 1820-24-3": (1820, 1820)}.items():
            self.assertEqual(vl.year_range(text), years, text)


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
