"""Tests for readback. The people are invented. The changes are the ones that websites made to real trees after an upload."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import readback as rb  # noqa: E402

FILE = """0 HEAD
1 GEDC
2 VERS 5.5.1
1 CHAR UTF-8
0 @P1@ INDI
1 NAME Tomé /Papoila/
1 SEX M
1 BIRT
2 DATE ABT 1690
1 DEAT
2 DATE 3 MAR 1741
2 PLAC Vila Nova, mas nasceu no Moinho Velho
2 SOUR @S1@
3 PAGE burials, image 40
1 NOTE Miller. The tax roll of 1732 calls him a tenant of the mill, with one ox and two goats.
1 FAMS @F1@
0 @P2@ INDI
1 NAME Zita /Melra/
1 SEX F
1 DEAT Y
1 FAMS @F1@
0 @P3@ INDI
1 NAME Rosa /Papoila/
1 SEX F
1 BIRT
2 DATE 4 MAY 1722
2 PLAC Moinho Velho
1 BAPM
2 DATE 11 MAY 1722
2 PLAC Vila Nova
2 SOUR @S1@
3 PAGE baptisms, image 12
1 FAMC @F1@
1 FAMS @F2@
0 @P4@ INDI
1 NAME Baltasar /Cotovia/
1 SEX M
1 DEAT
2 DATE BEF 1790
1 FAMS @F2@
0 @P5@ INDI
1 NAME Maria /Cotovia/
1 SEX F
1 DEAT Y
1 FAMC @F2@
0 @P6@ INDI
1 NAME Maria /Cotovia/
1 SEX F
1 DEAT Y
1 FAMC @F2@
0 @P7@ INDI
1 NAME Ivo /Melro/
1 SEX M
1 BAPM
2 DATE 2 FEB 1705
0 @F1@ FAM
1 HUSB @P1@
1 WIFE @P2@
1 CHIL @P3@
1 MARR
2 DATE 9 JUN 1720
2 PLAC Vila Nova
0 @F2@ FAM
1 HUSB @P4@
1 WIFE @P3@
1 CHIL @P5@
1 CHIL @P6@
1 MARR
2 DATE 4 MAY 1745
2 SOUR @S1@
3 PAGE weddings, image 3
0 @S1@ SOUR
1 TITL Vila Nova, parish books
0 TRLR
"""
LIVING = "0 @P8@ INDI\n1 NAME Quiteria /Rouxinol/\n1 SEX F\n1 BIRT\n2 DATE 7 JUL 1988\n"


def renumbered(text: str) -> str:
    """What every website does: other numbers, another order, other spellings of a date."""
    text = re.sub(r"@([PFS])(\d+)@", lambda m: f"@{'IFS'['PFS'.index(m[1])]}{9000 - 7 * int(m[2])}@", text)
    head, *records = re.split(r"(?m)^(?=0 )", text.removesuffix("0 TRLR\n"))[1:]
    text = head + "".join(reversed(records)) + "0 TRLR\n"
    return re.sub(r"DATE (.*)", lambda m: "DATE " + m[1].title().replace("Abt ", "Abt. ").replace("Bef ", "bef "), text)


class ReadbackTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def run_it(self, *texts: str, options: tuple[str, ...] = ()) -> tuple[int, str]:
        paths = []
        for number, text in enumerate(texts):
            paths.append(self.folder / f"tree{number}.ged")
            paths[-1].write_text(text, encoding="utf-8")
        return self.call(*map(str, paths), *options)

    def call(self, *args: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = rb.main(list(args))
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue() + err.getvalue()

    def report(self, file: str, export: str) -> dict:
        code, text = self.run_it(file, export, options=("--json",))
        report = json.loads(text)
        self.assertEqual(code, 1 if rb.differs(report) else 0)
        return report

    def test_other_numbers_and_spellings_are_no_difference(self) -> None:
        for export in (FILE, renumbered(FILE), FILE.replace("\n", "\r\n"), "\ufeff" + FILE):
            code, text = self.run_it(FILE, export)
            self.assertEqual(code, 0, text)
            self.assertIn("Nothing differs. All 7 people were found on both sides.", text)
            self.assertNotIn("<-", text)

    def test_each_kind_of_loss_is_found(self) -> None:
        for kinds, old, new, pid, file, export in (
            ("name", "Zita /Melra/", "Zita /Melo/", "@P2@", "Zita Melra", "Zita Melo"),
            ("birth", "2 DATE 4 MAY 1722\n", "2 DATE 5 APR 1722\n", "@P3@", "4 MAY 1722", "5 Apr 1722"),
            ("birth", "2 DATE ABT 1690\n", "2 DATE 1690\n", "@P1@", "ABT 1690", "1690"),
            ("baptism", "2 DATE 2 FEB 1705\n", "", "@P7@", "2 FEB 1705", "nothing"),
            ("death", "2 DATE BEF 1790\n", "2 DATE 1790\n", "@P4@", "BEF 1790", "1790"),
            ("wedding", "2 DATE 9 JUN 1720\n", "", "@P1@", "9 JUN 1720", "nothing"),
            ("mark", "1 NAME Zita /Melra/\n1 SEX F\n1 DEAT Y\n", "1 NAME Zita /Melra/\n1 SEX F\n", "@P2@", "dead", "nothing"),
            ("place", "Vila Nova, mas nasceu no Moinho Velho", "Vila Nova, Massachusetts, USA", "@P1@", "Vila Nova, mas nasceu no Moinho Velho", "Vila Nova, Massachusetts, USA"),
            ("sources", "2 DATE 4 MAY 1745\n2 SOUR @S1@\n3 PAGE weddings, image 3\n", "2 DATE 4 MAY 1745\n", "@P4@", "wedding: 1 source line", "0 source lines"),
            ("sources notes", "2 PLAC Vila Nova\n2 SOUR @S1@\n3 PAGE baptisms, image 12\n", "2 PLAC Vila Nova\n", "@P3@", "1 source line", "0 source lines"),
            ("notes", ", with one ox and two goats", "", "@P1@", "100 letters", "74 letters"),
            ("notes", "3 PAGE baptisms, image 12\n", "", "@P3@", "17 letters", "0 letters"),
        ):
            with self.subTest(kinds=kinds, file=file):
                self.assertEqual(FILE.count(old), 1)
                report = self.report(FILE, renumbered(FILE.replace(old, new)))
                self.assertEqual(report["matched"], 7)
                self.assertEqual(list(report["differences"]), kinds.split())
                row = report["differences"][kinds.split()[0]][0]
                self.assertEqual((row["id"], row["file"], row["export"]), (pid, file, export))
                self.assertEqual({len(rows) for rows in report["differences"].values()}, {1})

    def test_a_lost_link_is_named_on_both_people(self) -> None:
        report = self.report(FILE, renumbered(FILE.replace("1 WIFE @P2@\n", "").replace("1 DEAT Y\n1 FAMS @F1@\n", "1 DEAT Y\n")))
        self.assertEqual(report["matched"], 7)
        self.assertEqual({(kind, row["id"], row["file"], row["export"]) for kind, rows in report["differences"].items() for row in rows}, {
            ("partners", "@P1@", "Zita Melra", "nobody"), ("partners", "@P2@", "Tomé Papoila", "nobody"), ("parents", "@P3@", "Tomé Papoila and Zita Melra", "Tomé Papoila")})

    def test_people_on_one_side_only(self) -> None:
        less = re.sub(r"0 @P7@ INDI\n(?:[1-9].*\n)+", "", FILE)
        self.assertEqual(self.report(FILE, renumbered(less))["only_in_the_file"], ["@P7@"])
        self.assertEqual(self.report(less, FILE)["only_in_the_export"], ["@P7@"])
        code, text = self.run_it(FILE, renumbered(less))
        self.assertEqual(code, 1)
        self.assertRegex(text, r"people +7 +6  <-")
        self.assertIn("- 1 person only in the file: @P7@ Ivo Melro", text)

    def test_one_of_two_namesakes_without_dates_is_missing(self) -> None:
        less = re.sub(r"0 @P6@ INDI\n(?:[1-9].*\n)+", "", FILE).replace("1 CHIL @P6@\n", "")
        report = self.report(FILE, renumbered(less))
        self.assertEqual((report["matched"], len(report["only_in_the_file"]), report["differences"]), (6, 1, {}))
        self.assertIn(report["only_in_the_file"][0], ("@P5@", "@P6@"))

    def test_a_person_whom_the_website_hides_is_found_through_the_relatives(self) -> None:
        for name in ("Living /Melra/", "Private", "Pessoa viva"):
            with self.subTest(name):
                report = self.report(FILE, renumbered(FILE.replace("Zita /Melra/", name)))
                self.assertEqual((report["matched"], report["hidden_in_the_export"], list(report["differences"])), (7, ["@P2@"], ["name"]))
                self.assertIn("- 1 person hidden in the export as living or private: @P2@ Zita Melra", self.run_it(FILE, renumbered(FILE.replace("Zita /Melra/", name)))[1])

    def test_a_person_who_may_be_living_is_never_named(self) -> None:
        tree = FILE.replace("0 @F1@ FAM", LIVING + "0 @F1@ FAM")
        for texts, options in (((tree,), ()), ((tree,), ("--json",)), ((tree, tree.replace("7 JUL 1988", "8 JUL 1988")), ()), ((tree, tree.replace("7 JUL 1988", "8 JUL 1988")), ("--json",)), ((tree, FILE), ())):
            with self.subTest(files=len(texts), options=options):
                text = self.run_it(*texts, options=options)[1]
                self.assertNotRegex(text, "Quiteria|Rouxinol|1988")
        report = self.report(tree, tree.replace("7 JUL 1988", "8 JUL 1988"))
        self.assertEqual(report["differences"]["birth"], [{"id": "@P8@", "id_in_the_export": "@P8@", "name": "(may be living)", "file": "hidden", "export": "hidden"}])
        self.assertIn("1 person in this file may really be living. They do not belong in a public file.", self.run_it(tree)[1])

    def test_somebody_whom_only_the_export_shows_as_born_recently_is_not_printed(self) -> None:
        tree = FILE.replace("0 @F1@ FAM", LIVING.replace("1 BIRT\n2 DATE 7 JUL 1988\n", "1 DEAT Y\n") + "0 @F1@ FAM")
        report = self.report(tree, tree.replace("/Rouxinol/\n1 SEX F\n1 DEAT Y\n", "/Rouxinol/\n1 SEX F\n1 BIRT\n2 DATE 7 JUL 1988\n"))
        self.assertEqual({row["name"] for rows in report["differences"].values() for row in rows}, {"(may be living)"})
        self.assertNotIn("1988", json.dumps(report))

    def test_a_number_that_moved_to_a_namesake_is_not_followed(self) -> None:
        namesakes = "".join(f"0 @P{n}@ INDI\n1 NAME Gil /Tordo/\n1 BIRT\n2 DATE 16{n}\n" for n in range(40, 80))
        file = FILE.replace("0 @F1@ FAM", namesakes + "0 @F1@ FAM")
        shifted = re.sub(r"0 @P(\d\d)@ INDI", lambda m: f"0 @P{int(m[1]) + 1}@ INDI", file)
        self.assertEqual(self.report(file, shifted)["differences"], {})
        report = self.report(file, re.sub(r"0 @P50@ INDI\n(?:[1-9].*\n)+", "", shifted))
        self.assertEqual((report["only_in_the_file"], report["only_in_the_export"], report["differences"]), (["@P49@"], [], {}))

    def test_a_relative_whom_the_website_takes_for_living_keeps_the_name(self) -> None:
        alone = "0 @P8@ INDI\n1 NAME Gil /Tordo/\n1 DEAT Y\n1 FAMS @F8@\n0 @P9@ INDI\n1 NAME Ana /Rola/\n1 DEAT Y\n1 FAMS @F8@\n0 @F8@ FAM\n1 HUSB @P8@\n1 WIFE @P9@\n"
        tree = FILE.replace("0 @S1@ SOUR", alone + "0 @S1@ SOUR")
        other = tree.replace("1 NAME Gil /Tordo/\n1 DEAT Y\n1 FAMS @F8@\n", "1 NAME Gil /Tordo/\n").replace("1 NAME Ana /Rola/\n1 DEAT Y\n", "1 NAME Ana /Rola/\n").replace("1 HUSB @P8@\n", "1 HUSB @P7@\n")
        rows = self.report(tree, other)["differences"]["partners"]
        self.assertIn(("@P9@", "Gil Tordo", "Ivo Melro"), {(row["id"], row["file"], row["export"]) for row in rows})
        self.assertIn(("@P7@", "nobody", "Ana Rola"), {(row["id"], row["file"], row["export"]) for row in rows})
        self.assertIn(("@P8@", "Ana Rola", "nobody"), {(row["id"], row["file"], row["export"]) for row in rows})

    def test_one_file_gives_the_numbers_that_the_website_must_show(self) -> None:
        code, text = self.run_it(FILE)
        self.assertEqual(code, 0)
        for line in ("- people: 7", "- births with a date: 2", "- baptisms with a date: 2", "- deaths with a date: 2", "- weddings with a date: 2", "- couples: 2", "- people with parents: 3", "- sources: 1"):
            self.assertIn(line + "\n", text)
        self.assertIn("4 people have no date of birth or death.", text)
        plan = json.loads(self.run_it(FILE, options=("--json",))[1])
        self.assertEqual((plan["must_show"]["people"], plan["look_at_on_the_website"], plan["may_be_living"]), (7, ["@P2@", "@P5@", "@P6@", "@P7@"], []))

    def test_a_long_list_is_cut_but_json_has_all(self) -> None:
        people = "".join(f"0 @P{n}@ INDI\n1 NAME Filipe{n} /Pardal/\n1 BIRT\n2 DATE {n - 70} MAR 1700\n" for n in range(71, 85))
        tree = FILE.replace("0 @F1@ FAM", people + "0 @F1@ FAM")
        code, text = self.run_it(tree, tree.replace("MAR 1700", "APR 1700"))
        self.assertEqual(code, 1)
        self.assertIn("- Births: 14 differ\n", text)
        self.assertIn("and 4 more. The same command with --json lists them all.", text)
        self.assertEqual(len(self.report(tree, tree.replace("MAR 1700", "APR 1700"))["differences"]["birth"]), 14)

    def test_two_records_of_one_couple_are_read_together(self) -> None:
        second = "0 @F3@ FAM\n1 HUSB @P1@\n1 WIFE @P2@\n1 MARR\n2 DATE 9 JUN 1720\n"
        self.assertEqual(self.report(FILE, FILE.replace("0 @S1@ SOUR", second + "0 @S1@ SOUR"))["differences"], {})

    def test_nothing_is_never_a_pass(self) -> None:
        strangers = "0 HEAD\n0 @I1@ INDI\n1 NAME Gil /Tordo/\n1 BIRT\n2 DATE 1650\n0 TRLR\n"
        for texts, words in (((FILE, strangers), "Nobody in"), ((FILE, ""), "holds no people"), (("PK\x03\x04", FILE), "holds no people"), (("",), "holds no people")):
            with self.subTest(words):
                code, text = self.run_it(*texts)
                self.assertEqual(code, 2, text)
                self.assertIn("Nothing was compared.", text)
                self.assertIn(words, text)
        for path in (self.folder, self.folder / "missing.ged"):
            code, text = self.call(str(path))
            self.assertEqual(code, 2)
            self.assertIn("Nothing was compared.", text)
            self.assertNotIn("Traceback", text)


if __name__ == "__main__":
    unittest.main()
