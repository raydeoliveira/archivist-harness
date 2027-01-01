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


def small_tree(*lines: str) -> str:
    """A tree in short form: "P1 Rosa /Papoila/ F; BIRT 4 MAY 1722" is a person, "F1 P2 + P3 = P1 P4; MARR 9 JUN 1720" a family. A partner "-" is not known."""
    people: dict[str, list[str]] = {}
    families: list[list[str]] = []
    for line in lines:
        head, *events = line.split("; ")
        facts = [row for event in events for row in (f"1 {event.split()[0]}", f"2 DATE {event.partition(' ')[2]}")]
        number, _, rest = head.partition(" ")
        if number.startswith("P"):
            people[number] = [f"0 @{number}@ INDI", f"1 NAME {rest[:-2]}", f"1 SEX {rest[-1]}", *facts]
            continue
        couple, _, children = rest.partition(" =")
        members = [(tag, role, pid) for tag, role, ids in (("HUSB", "FAMS", couple.split(" + ")[:1]), ("WIFE", "FAMS", couple.split(" + ")[1:]), ("CHIL", "FAMC", children.split())) for pid in ids if pid != "-"]
        families.append([f"0 @{number}@ FAM", *(f"1 {tag} @{pid}@" for tag, _, pid in members), *facts])
        for _, role, pid in members:
            people[pid].append(f"1 {role} @{number}@")
    return "\n".join(["0 HEAD", "1 CHAR UTF-8", *(row for record in (*people.values(), *families) for row in record), "0 TRLR", ""])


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
        self.assertEqual({row["way"] for rows in report["differences"].values() for row in rows}, {"missing"})
        text = self.run_it(FILE, FILE.replace("Tomé /Papoila/", "Gaspar /Papoila/").replace("3 MAR 1741", "8 AUG 1745"))[1]
        self.assertIn("Correct first: 1 child of other parents, 1 other husband or wife.\n    @P3@ Rosa Papoila, parents: Tomé Papoila and Zita Melra in the file, Gaspar Papoila and Zita Melra in the export (contradicts the file)\n", text)
        self.assertIn("    @P2@ Zita Melra, husband or wife: Tomé Papoila in the file, Gaspar Papoila in the export (contradicts the file)\nBegin with the parents: with a wrong parent the whole line above is wrong.\n", text)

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
        self.assertEqual(report["differences"]["birth"], [{"id": "@P8@", "id_in_the_export": "@P8@", "name": "(may be living)", "file": "hidden", "export": "hidden", "way": "contradicts"}])
        self.assertIn("1 person in this file may really be living. They do not belong in a public file.", self.run_it(tree)[1])

    def test_a_name_that_also_names_somebody_living_is_not_printed(self) -> None:
        """Zita's name on the website also tells who her daughter is."""
        tree = FILE.replace("0 @F1@ FAM", LIVING + "0 @F1@ FAM")
        export = tree.replace("1 NAME Zita /Melra/", "1 NAME Zita /Melra/ aunt of Quiteria Rouxinol")
        for options in ((), ("--json",)):
            text = self.run_it(tree, export, options=options)[1]
            self.assertNotRegex(text, "Quiteria|Rouxinol")
            self.assertIn("Zita Melra", text)
        name = "1 NAME Zita /Melra/", "1 NAME Zita /Melra/ aunt of Quiteria Rouxinol"
        for file, back in ((tree, export), (FILE, export), (tree, FILE.replace(*name))):  # both know the living one, or only the website does, or only the file
            self.assertEqual([(row["id"], row["export"]) for row in self.report(file, back)["differences"]["name"]], [("@P2@", "(name not shown)")])
        self.assertEqual([row["export"] for row in self.report(FILE, FILE.replace(*name))["differences"]["name"]], ["Zita Melra aunt of Quiteria Rouxinol"], "nobody of this name is known as living")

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
        less = re.sub(r"2 DATE \d+ MAR 1700\n", "", tree)
        code, text = self.run_it(tree, less)
        self.assertEqual(code, 1)
        self.assertIn("- Births: 14 differ (missing in the export: 14)\n", text)
        self.assertEqual(text.count(" MAR 1700 in the file, nothing in the export\n"), 10)
        self.assertIn("    and 4 more. The same command with --json lists them all.\n", text)
        self.assertEqual(len(self.report(tree, less)["differences"]["birth"]), 14)
        text = self.run_it(tree, tree.replace("MAR 1700", "APR 1700"))[1]
        self.assertIn("Correct first: 14 dates.\n", text)
        self.assertEqual(text.count(" APR 1700 in the export (contradicts the file)\n"), 14)

    def test_each_way_in_which_a_date_can_differ(self) -> None:
        birth, baptism, death, wedding = "2 DATE 4 MAY 1722\n", "2 DATE 11 MAY 1722\n", "2 DATE BEF 1790\n", "2 DATE 9 JUN 1720\n"
        for kind, old, new, way in (
            ("birth", birth, "2 DATE 4 MAY 1732\n", "contradicts"),
            ("birth", birth, baptism, "other event"),
            ("birth", birth, "", "missing"),
            ("birth", birth, "2 DATE MAY 1722\n", "less exact"),
            ("birth", birth, "2 DATE ABT 1722\n", "less exact"),
            ("birth", "2 DATE ABT 1690\n", "2 DATE 1690\n", "limit as date"),
            ("birth", "2 DATE ABT 1690\n", "2 DATE 3 FEB 1691\n", "more exact"),
            ("birth", "2 DATE ABT 1690\n", "2 DATE BET 1695 AND 1720\n", "differs"),
            ("birth", "2 DATE ABT 1690\n", "2 DATE somewhere in spring\n", "differs"),
            ("baptism", baptism, birth, "other event"),
            ("death", death, "2 DATE 1790\n", "limit as date"),
            ("death", death, "2 DATE BET 1700 AND 1790\n", "more exact"),
            ("death", death, "2 DATE 5 MAR 1788\n", "more exact"),
            ("death", death, "2 DATE 1791\n", "contradicts"),
            ("wedding", wedding, "2 DATE 9 JUN 1702\n", "contradicts"),
        ):
            with self.subTest(kind=kind, old=old, new=new):
                self.assertEqual(FILE.count(old), 1)
                row = self.report(FILE, FILE.replace(old, new))["differences"][kind][0]
                self.assertEqual(row["way"], way)
        report = self.report(FILE.replace("1 BIRT\n2 DATE 4 MAY 1722\n2 PLAC Moinho Velho\n", ""), FILE.replace(birth, baptism))
        self.assertEqual(report["differences"]["birth"][0]["way"], "other event")
        self.assertEqual(self.report(FILE.replace(baptism, ""), FILE)["differences"]["baptism"][0]["way"], "only there")

    def test_a_date_that_the_file_has_given_up_is_named(self) -> None:
        """The old day lies before the new limit, so the two dates fit together, and nobody sees that the website still has the mistake."""
        birth, baptism, wedding = "2 DATE 4 MAY 1722\n", "1 BAPM\n2 DATE 11 MAY 1722\n", "2 DATE 9 JUN 1720\n"
        for kind, old, new in (
            ("birth", birth, "2 DATE BEF 12 MAY 1722\n2 _PREVIOUS_DATE 4 MAY 1722\n"),
            ("birth", birth, "2 _DISPUTED_DATE 4 MAY 1722\n"),
            ("birth", birth, "2 DATE BEF 12 MAY 1722\n1 NOTE She was born before 12 May 1722, not on 4 May 1722.\n"),
            ("baptism", baptism, "1 _X7_PRIOR_BAPM\n2 DATE 11 MAY 1722\n"),
            ("wedding", wedding, "2 DATE BEF 1722\n2 _PREVIOUS_DATE 9 JUN 1720\n"),
            ("wedding", wedding, "2 DATE BEF 1722\n1 NOTE They were not married on 9 June 1720.\n"),
        ):
            with self.subTest(new=new):
                self.assertEqual(FILE.count(old), 1)
                file = FILE.replace(old, new)
                report = self.report(file, FILE)
                self.assertEqual([(row["kind"], row["way"]) for row in report["correct_first"]], [(kind, "given up")])
                self.assertIn("(the file has given up this date or put it on hold)\n", self.run_it(file, FILE)[1])
        on_his_card = FILE.replace(wedding, "2 DATE BEF 1722\n").replace("1 NOTE Miller.", "1 NOTE The wedding of 9 June 1720 was wrong. Miller.")
        self.assertEqual(self.report(on_his_card, FILE)["differences"]["wedding"][0]["way"], "given up")
        for new, other, way in (("BEF 12 MAY 1722", "4 MAY 1722", "more exact"), ("BEF 12 MAY 1722\n2 _SDATE 4 MAY 1722", "4 MAY 1722", "more exact"), ("6 MAY 1722\n2 _PREVIOUS_DATE 1722", "1722", "less exact"),
                                ("4 MAY 1723\n2 _PREVIOUS_DATE 4 MAY 1722", "4 MAY 1722", "contradicts"), ("BEF 12 MAY 1722\n2 _PREVIOUS_DATE 3 MAY 1722", "4 MAY 1722", "more exact")):
            with self.subTest(new=new):
                self.assertEqual(self.report(FILE.replace(birth, f"2 DATE {new}\n"), FILE.replace(birth, f"2 DATE {other}\n"))["differences"]["birth"][0]["way"], way)

    def test_wrong_dates_come_before_missing_ones(self) -> None:
        people = "".join(f"0 @P{n}@ INDI\n1 NAME Filipe{n} /Pardal/\n1 BIRT\n2 DATE {n} MAR 1700\n1 BAPM\n2 DATE {n + 5} MAR 1700\n" for n in range(10, 25))
        tree = FILE.replace("0 @F1@ FAM", people + "0 @F1@ FAM")
        other = tree
        for n in range(10, 22):
            other = other.replace(f"1 BIRT\n2 DATE {n} MAR 1700\n", "")
        other = other.replace("2 DATE 22 MAR 1700\n1 BAPM", "2 DATE 27 MAR 1700\n1 BAPM").replace("2 DATE 23 MAR 1700\n1 BAPM", "2 DATE 23 MAR 1701\n1 BAPM").replace("2 DATE ABT 1690\n", "2 DATE 1690\n")
        report = self.report(tree, other)
        self.assertEqual([(row["id"], row["way"]) for row in report["differences"]["birth"]][:4],
                         [("@P23@", "contradicts"), ("@P22@", "other event"), ("@P1@", "limit as date"), ("@P10@", "missing")])
        self.assertEqual({(row["kind"], row["id"], row["way"]) for row in report["correct_first"]}, {("birth", "@P23@", "contradicts"), ("birth", "@P22@", "other event"), ("birth", "@P1@", "limit as date")})
        self.assertEqual(set(report["ways"]), {"contradicts", "other event", "limit as date", "missing"})
        text = self.run_it(tree, other)[1]
        self.assertIn("Correct first: 3 dates.\n", text)
        self.assertIn("    @P22@ Filipe22 Pardal, birth: 22 MAR 1700 in the file, 27 MAR 1700 in the export (the day of the baptism)\n", text)
        self.assertIn("After that, what is missing or differs in another way:\n- Births: 12 differ (missing in the export: 12)\n    @P10@ Filipe10 Pardal: 10 MAR 1700 in the file, nothing in the export\n", text)
        self.assertNotIn("Correct first", self.run_it(FILE, FILE.replace("2 DATE 9 JUN 1720\n", ""))[1])

    def test_root_compares_only_the_ancestors_the_nearest_first(self) -> None:
        other = FILE.replace("4 MAY 1722", "4 MAY 1732").replace("ABT 1690", "ABT 1600").replace("2 FEB 1705", "2 FEB 1706").replace("BEF 1790", "1791")
        self.assertEqual(len(self.report(FILE, other)["differences"]["birth"]), 2)
        code, text = self.run_it(FILE, renumbered(other), options=("--root", "P5", "--json"))
        report = json.loads(text)
        self.assertEqual((code, report["root"], report["matched"], report["file"]["people"], report["export"]["people"]), (1, "@P5@", 5, 5, 5))
        self.assertEqual({kind: [row["id"] for row in rows] for kind, rows in report["differences"].items()}, {"birth": ["@P3@", "@P1@"], "death": ["@P4@"]})
        self.assertNotIn("sources", report["file"])
        text = self.run_it(FILE, renumbered(other), options=("--root", "@P3@"))[1]
        self.assertIn("Only @P3@ Rosa Papoila and the ancestors, the nearest first.", text)
        self.assertRegex(text, r"people +3 +3\n")
        self.assertNotRegex(text, "Ivo|Baltasar")
        self.assertEqual(self.run_it(FILE, renumbered(FILE), options=("--root", "@P5@"))[0], 0)

    def test_root_finds_a_person_who_stands_there_twice_by_the_place_in_the_line(self) -> None:
        """The second card has the dates, but it is not the card of the father."""
        twice = "0 @P20@ INDI\n1 NAME Tomé /Papoila/\n1 SEX M\n1 BIRT\n2 DATE ABT 1690\n1 DEAT\n2 DATE 3 MAR 1741\n"
        other = FILE.replace("2 DATE ABT 1690\n", "2 DATE 1670\n").replace("2 DATE 3 MAR 1741\n", "2 DATE 3 MAR 1714\n").replace("0 @F1@ FAM", twice + "0 @F1@ FAM")
        self.assertEqual([row["id_in_the_export"] for row in self.report(FILE, other)["differences"].get("birth", [])], [])
        report = json.loads(self.run_it(FILE, other, options=("--root", "@P3@", "--json"))[1])
        self.assertEqual([(row["id"], row["id_in_the_export"], row["export"]) for row in report["differences"]["birth"]], [("@P1@", "@P1@", "1670")])

    def test_another_father_in_the_export_is_another_person(self) -> None:
        """The place in the family is the same, but the first name and the dates are not. That is no other spelling."""
        other = FILE.replace("Tomé /Papoila/", "Gaspar /Papoila/").replace("ABT 1690", "ABT 1650").replace("3 MAR 1741", "8 AUG 1745")
        second = "0 @P9@ INDI\n1 NAME Gaspar /Papoila/\n1 SEX M\n1 DEAT Y\n1 FAMS @F9@\n0 @F9@ FAM\n1 HUSB @P9@\n1 CHIL @P3@\n"
        two = FILE.replace("0 @S1@ SOUR", second + "0 @S1@ SOUR").replace("1 FAMC @F1@\n", "1 FAMC @F1@\n1 FAMC @F9@\n")
        for export, matched, lost, added, parents in ((other, 2, ["@P1@"], ["@P1@"], "Zita Melra and Gaspar Papoila"), (two, 3, [], ["@P9@"], "Tomé Papoila and Zita Melra and Gaspar Papoila")):
            for options in (("--json",), ("--root", "@P3@", "--json")):
                with self.subTest(parents=parents, options=options):
                    report = json.loads(self.run_it(FILE, export, options=options)[1])
                    self.assertEqual((report["matched"], report["only_in_the_file"], report["only_in_the_export"]), (matched + (0 if "--root" in options else 4), lost, added))
                    row = report["correct_first"][0]
                    self.assertEqual((row["kind"], row["id"], row["way"], row["file"], sorted(row["export"].split(" and "))),
                                     ("parents", "@P3@", "contradicts", "Tomé Papoila and Zita Melra", sorted(parents.split(" and "))))

    def test_root_needs_somebody_who_stands_in_both(self) -> None:
        less = re.sub(r"0 @P7@ INDI\n(?:[1-9].*\n)+", "", FILE)
        for texts, root, words in (((FILE, less), "@P7@", "@P7@ Ivo Melro was not found in the export, and no ancestor either. Give --root somebody who stands in both."),
                                   ((FILE, FILE), "@P77@", '"@P77@" is not a person in this file. Give the record number, such as @I1@, or the full name'), ((FILE,), "@P3@", "--root compares two trees.")):
            with self.subTest(root):
                code, text = self.run_it(*texts, options=("--root", root))
                self.assertEqual(code, 2)
                self.assertIn(words, text)
                self.assertNotIn("Traceback", text)

    def test_people_who_may_be_living_are_counted_and_not_listed(self) -> None:
        """A website that shows no living person has left them out on purpose. If it shows others, somebody was lost."""
        tree = FILE.replace("0 @F1@ FAM", LIVING + "0 @F1@ FAM")
        self.assertIn("1 person who may be living is hidden in the export or not in it. That is right.\n", self.run_it(tree, FILE)[1])
        self.assertEqual(self.run_it(tree, FILE)[0], 0)
        text = self.run_it(tree, re.sub(r"0 @P7@ INDI\n(?:[1-9].*\n)+", "", FILE))[1]
        self.assertIn("- 1 person only in the file: @P7@ Ivo Melro\n", text)
        two = tree.replace("0 @F1@ FAM", "0 @P9@ INDI\n1 NAME Gil /Tordo/\n1 SEX M\n1 BIRT\n2 DATE 1 JAN 1990\n0 @F1@ FAM")
        code, text = self.run_it(two, tree)
        self.assertEqual(code, 1)
        self.assertIn("- 1 person only in the file: 1 who may be living\n", text)
        self.assertNotRegex(text, "Gil|Tordo|1990|@P9@")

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
    def test_a_generation_between_men_of_one_name_is_not_skipped(self) -> None:
        """Father, grandfather and great-grandfather have one name. On one side the father is missing. The grandfather is not a father with wrong dates."""
        people = ("P1 Rosa /Papoila/ F; BIRT 4 MAY 1722; DEAT 1790", "P2 Manuel /Papoila/ M; BIRT 1690; DEAT 1750", "P3 Manuel /Papoila/ M; BIRT 1660; DEAT 1720", "P4 Manuel /Papoila/ M; BIRT 1630; DEAT 1690")
        full = small_tree(*people, "F1 P2 + - = P1", "F2 P3 + - = P2", "F3 P4 + - = P3")
        gap = small_tree(people[0], *people[2:], "F1 P3 + - = P1", "F3 P4 + - = P3")
        for file, export, side in ((full, gap, "only_in_the_file"), (gap, full, "only_in_the_export")):
            for options in (("--json",), ("--json", "--root", "@P1@")):
                with self.subTest(side=side, options=options):
                    report = json.loads(self.run_it(file, export, options=options)[1])
                    self.assertEqual((report["matched"], report[side]), (3, ["@P2@"]))
                    self.assertEqual({kind: [(row["id"], row["way"]) for row in rows] for kind, rows in report["differences"].items() if kind == "parents"}, {"parents": [("@P1@", "contradicts")]})
                    self.assertEqual({"birth", "death"} & set(report["differences"]), set())
        row = json.loads(self.run_it(full, gap, options=("--json", "--root", "@P1@"))[1])["correct_first"][0]
        self.assertEqual((row["file"], row["export"], row["remark"]), ("Manuel Papoila (@P2@)", "Manuel Papoila (@P3@)", "Manuel Papoila stands in the file as well: @P3@."))
    def test_the_same_first_name_with_another_life_is_another_man(self) -> None:
        file = small_tree("P1 Rosa /Papoila/ F; BIRT 4 MAY 1722", "P2 Manuel /Papoila/ M; BIRT 1 FEB 1690; DEAT 3 MAR 1741", "F1 P2 + - = P1")
        for name, dates, matched in (("Manuel /Tordo/", "BIRT 7 OCT 1650; DEAT 9 JUN 1700", 1), ("Manuel /Tordo/", "BIRT 1 FEB 1690; DEAT 3 MAR 1741", 2), ("Manuel /Tordo/", "DEAT 13 MAR 1741", 2), ("Manuel da /Papoila (my 9th great-grandfather)/", "BIRT ABT 1690", 2)):
            for options in (("--json",), ("--json", "--root", "@P1@")):
                with self.subTest(name=name, dates=dates, options=options):
                    report = json.loads(self.run_it(file, small_tree("P5 Rosa /Papoila/ F; BIRT 4 MAY 1722", f"P6 {name} M; {dates}", "F1 P6 + - = P5"), options=options)[1])
                    self.assertEqual(report["matched"], matched)
                    self.assertEqual("parents" in report["differences"], matched == 1)
    def test_a_corrected_or_translated_first_name_with_the_same_days_is_one_person(self) -> None:
        file = small_tree("P1 Rosa /Papoila/ F; BIRT 4 MAY 1722", "P2 João /Papoila/ M; BIRT 1 FEB 1690; DEAT 3 MAR 1741", "F1 P2 + - = P1")
        for options in (("--json",), ("--json", "--root", "@P1@")):
            report = json.loads(self.run_it(file, small_tree("P5 Rosa /Papoila/ F; BIRT 4 MAY 1722", "P6 John /Papoila/ M; BIRT 1 FEB 1960; DEAT 3 MAR 1741", "F1 P6 + - = P5"), options=options)[1])
            self.assertEqual((report["matched"], [(row["kind"], row["way"], row["export"]) for row in report["correct_first"]]), (2, [("birth", "contradicts", "1 FEB 1960"), ("name", "other name", "John Papoila")]))
    def test_remarks_in_the_names_of_both_parents_do_not_hide_them(self) -> None:
        """Families write "(10th great-grandfather)" into the surname. A mother with only an estimate of her birth is not another woman of the same name and year."""
        file = small_tree("P1 Rosa /Papoila/ F; BIRT 4 MAY 1622", "P2 Tomé /Papoila/ M; BIRT ABT 1595; DEAT AFT 1649", "P3 Zita /Melra/ F; BIRT ABT 1595", "P4 Zita /Melra/ F; BIRT 8 AUG 1597", "F1 P2 + P3 = P1")
        export = small_tree("P5 Rosa /Papoila/ F; BIRT 4 MAY 1622", "P6 Tomé /Papoila (10th great-grandfather)/ M; BIRT ABT 1595", "P7 Zita /[Melra] (10th great-grandmother)/ F", "P8 Zita /Melra/ F; BIRT ABT 1595", "F1 P6 + P7 = P5")
        for options in (("--json",), ("--json", "--root", "@P1@")):
            report = json.loads(self.run_it(file, export, options=options)[1])
            self.assertEqual({row["id"]: row["id_in_the_export"] for row in report["differences"]["name"]}, {"@P2@": "@P6@", "@P3@": "@P7@"})
            self.assertNotIn("parents", report["differences"])
    def test_a_wedding_stands_with_the_partner_who_is_in_the_line(self) -> None:
        for options, name, partner in ((("--root", "@P5@"), "@P4@ Baltasar Cotovia", "Rosa Papoila"), (("--root", "@P3@"), "@P3@ Rosa Papoila", "Baltasar Cotovia"), ((), "@P4@ Baltasar Cotovia", "Rosa Papoila")):
            with self.subTest(options=options):
                text = self.run_it(FILE, FILE.replace("4 MAY 1745", "4 MAY 1755"), options=options)[1]
                self.assertIn(f"Correct first: 1 date.\n    {name}, wedding with {partner}: 4 MAY 1745 in the file, 4 MAY 1755 in the export (contradicts the file)\n", text)
    def test_no_message_shows_a_name_or_date_of_somebody_who_may_be_living(self) -> None:
        """One tree knows that somebody may be living, the other does not. Two living people have one name, and --root asks which one."""
        rouxinol = "P8 Quiteria /Rouxinol/ F; BIRT 7 JUL 1988"
        two = small_tree(rouxinol, rouxinol.replace("P8", "P9").replace("7 JUL", "8 JUL"), "P1 Gil /Tordo/ M; DEAT 1790")
        code, text = self.run_it(two, two, options=("--root", "Quiteria Rouxinol"))
        self.assertEqual(code, 2)
        self.assertRegex(text, "@P8@.*@P9@")
        self.assertNotRegex(text, "1988|7 JUL|8 JUL")
        file = small_tree("P1 Gil /Tordo/ M; BIRT 1950; DEAT 2001", rouxinol, "F1 P1 + P8 =; MARR 5 MAY 2010")
        for export in (file.replace("7 JUL 1988", "7 JUL 1888").replace("5 MAY 2010", "6 MAY 1910"), file.replace("7 JUL 1988\n", "7 JUL 1988\n1 DEAT\n2 DATE 3 MAR 2020\n"), file.replace("5 MAY 2010", "6 MAY 2010"), file.replace("Quiteria /Rouxinol/", "Maria /Rola/")):
            for options in ((), ("--json",), ("--root", "@P1@"), ("--root", "@P8@", "--json")):
                with self.subTest(options=options):
                    self.assertNotRegex(self.run_it(file, export, options=options)[1], "Quiteria|Rouxinol|Rola|1988|1888|2010|1910|2020")
    def test_the_root_may_be_hidden_when_the_ancestors_are_there(self) -> None:
        file = small_tree("P1 Quiteria /Rouxinol/ F; BIRT 7 JUL 1988", "P2 Tomé /Rouxinol/ M; BIRT 1 MAY 1930; DEAT 2 JUN 2001", "P3 Gil /Rouxinol/ M; BIRT 1900; DEAT 1970", "F1 P2 + - = P1", "F2 P3 + - = P2")
        hidden = file.replace("Quiteria /Rouxinol/", "Living /Rouxinol/").replace("1 BIRT\n2 DATE 7 JUL 1988\n", "")
        gone = small_tree("P2 Tomé /Rouxinol/ M; BIRT 1 MAY 1930; DEAT 2 JUN 2001", "P3 Gil /Rouxinol/ M; BIRT 1900; DEAT 1970", "F2 P3 + - = P2")
        for export in (hidden, gone):
            code, text = self.run_it(file, export, options=("--root", "@P1@"))
            self.assertEqual(code, 0, text)
            self.assertIn("Nothing differs. All 2 people were found on both sides.\n1 person who may be living is hidden in the export or not in it. That is right.\n", text)
            self.assertEqual(self.run_it(file, export.replace("1 MAY 1930", "1 MAY 1939"), options=("--root", "@P1@"))[0], 1)
    def test_a_second_card_is_no_other_parent(self) -> None:
        """The same couple stands in one tree twice. The child hangs on the other card. Nobody has to be corrected first: the two cards should be joined."""
        couple = ("Tomé /Papoila/ M; BIRT 1690; DEAT 3 MAR 1741", "Zita /Melra/ F; BIRT 1692; DEAT 1750")
        one = small_tree("P1 Rosa /Papoila/ F; BIRT 4 MAY 1722", f"P2 {couple[0]}", f"P3 {couple[1]}", "P4 Bento /Papoila/ M; BIRT 1 JAN 1730", "F1 P2 + P3 = P1 P4")
        two = small_tree("P1 Rosa /Papoila/ F; BIRT 4 MAY 1722", f"P2 {couple[0]}", f"P3 {couple[1]}", "P4 Bento /Papoila/ M; BIRT 1 JAN 1730", f"P12 {couple[0]}", f"P13 {couple[1]}", "F1 P12 + P13 = P1", "F2 P2 + P3 = P4")
        for file, export, remark in ((one, two, "Tomé Papoila stands in the export already: @P2@."), (two, one, "Tomé Papoila stands in the file as well: @P2@.")):
            report = json.loads(self.run_it(file, export, options=("--json",))[1])
            rows = {row["id"]: row for row in report["differences"]["parents"]}
            self.assertEqual((report["correct_first"], {row["way"] for row in rows.values()}), ([], {"second card"}))
            self.assertTrue(any(remark in row["remark"] for row in rows.values()), rows)
    def test_father_and_mother_are_told_apart(self) -> None:
        """Only the father here and only the mother there: both are right, and one is missing. Another husband after the first one is not wrong either."""
        rosa = "P1 Rosa /Papoila/ F; BIRT 4 MAY 1722; DEAT 1790"
        cases = (((rosa, "P2 Tomé /Papoila/ M; DEAT 1741", "F1 P2 + - = P1"), (rosa, "P3 Zita /Melra/ F; DEAT 1750", "F1 - + P3 = P1"), "parents", "missing"),
                 ((rosa, "P2 Gil /Tordo/ M; DEAT 1741", "F1 P2 + P1 =; MARR 1740"), (rosa, "P3 Ivo /Melro/ M; DEAT 1780", "F1 P3 + P1 =; MARR 1745"), "partners", "missing"),
                 ((rosa, "P2 Gil /Tordo/ M; DEAT 1741", "F1 P2 + P1 =; MARR 2 MAY 1740"), (rosa, "P3 Ivo /Melro/ M; DEAT 1780", "F1 P3 + P1 =; MARR 2 MAY 1740"), "partners", "contradicts"))
        for file, export, kind, way in cases:
            with self.subTest(kind=kind, way=way):
                rows = self.report(small_tree(*file), small_tree(*export))["differences"][kind]
                self.assertEqual([(row["id"], row["way"]) for row in rows], [("@P1@", way)])
    def test_a_relative_who_only_hangs_elsewhere_is_named(self) -> None:
        people = ("P1 Rosa /Papoila/ F; BIRT 4 MAY 1722", "P2 Tomé /Papoila/ M; BIRT 1690; DEAT 3 MAR 1741", "P6 Ivo /Melro/ M; BIRT 1688; DEAT 5 JAN 1730")
        report = self.report(small_tree(*people, "F1 P2 + - = P1"), small_tree(*people, "F1 P6 + - = P1"))
        self.assertEqual((report["only_in_the_file"], report["only_in_the_export"]), ([], []))
        self.assertEqual(report["correct_first"][0]["remark"], "Tomé Papoila stands in the export already: @P2@. Ivo Melro stands in the file as well: @P6@.")
    def test_one_name_two_hundred_years_apart_is_two_people(self) -> None:
        rosa, gil = "P1 Rosa /Papoila/ F; BIRT 4 MAY 1722", "P2 Gil /Tordo/ M; BIRT 5 JUN 1650; DEAT 1700"
        file, export = small_tree(rosa, gil), small_tree(rosa, "P7 Gil /Tordo/ M; BIRT 8 AUG 1850; DEAT 1910")
        report = self.report(file, export)
        self.assertEqual((report["matched"], report["only_in_the_file"], report["only_in_the_export"]), (1, ["@P2@"], ["@P7@"]))
        self.assertEqual(self.run_it(file, export, options=("--root", "Gil Tordo"))[0], 2)
        for early in ("DEAT 1700", "BIRT 1650"):
            for later in ("BAPM 5 JUN 1730", "BIRT BEF 6 JUN 1730; BAPM 5 JUN 1730"):
                with self.subTest(early=early, later=later):
                    self.assertEqual(self.report(small_tree(rosa, f"P2 Gil /Tordo/ M; {early}"), small_tree(rosa, f"P7 Gil /Tordo/ M; {later}"))["matched"], 1)

    def test_every_date_of_a_person_is_compared(self) -> None:
        """Some cards have two births. A wrong second one is not covered by a right first one."""
        file, both = "P1 Rosa /Papoila/ F; BIRT 4 MAY 1722; BAPM 11 MAY 1722; DEAT 1790", "P1 Rosa /Papoila/ F; BIRT 4 MAY 1722; {}; BAPM 11 MAY 1722; DEAT 1790"
        for second, way in (("BIRT 4 MAY 1732", "contradicts"), ("BIRT 11 MAY 1722", "other event"), ("BIRT 1722", "less exact")):
            with self.subTest(second):
                row = self.report(small_tree(file), small_tree(both.format(second)))["differences"]["birth"][0]
                self.assertEqual((row["way"], row["export"]), (way, "4 MAY 1722 and " + second.removeprefix("BIRT ")))
        self.assertEqual(self.report(small_tree(both.format("BIRT ABT 1722")), small_tree(file))["differences"]["birth"][0]["way"], "missing")
    def test_a_limit_is_not_the_date_itself(self) -> None:
        for old, new, way in (("BEF 12 MAY 1722", "12 MAY 1722", "limit as date"), ("BET 1700 AND 1710", "1700", "limit as date"), ("BET 1700 AND 1710", "1710", "limit as date"), ("BET 1700 AND 1710", "1705", "more exact"),
                              ("AFT 1700", "1700", "limit as date"), ("BEF 1700", "AFT 1700", "contradicts"), ("BEF 1700", "BET 1690 AND 1700", "more exact"), ("BEF 1691", "1690", "more exact"), ("BET 1 JAN 1700 AND 31 DEC 1700", "1700", None)):
            with self.subTest(old=old, new=new):
                rows = self.report(small_tree(f"P1 Rosa /Papoila/ F; BIRT {old}; DEAT 3 MAR 1790"), small_tree(f"P1 Rosa /Papoila/ F; BIRT {new}; DEAT 3 MAR 1790"))["differences"].get("birth")
                self.assertEqual(rows and rows[0]["way"], way)
    def test_what_to_correct_first_goes_up_the_line(self) -> None:
        """Other parents before other partners and dates, and in each group the nearest ancestor first. The list says nothing about a name that only has another spelling."""
        people = ["P1 Rosa /Papoila/ F; BIRT 4 MAY 1722; DEAT 1790", "P2 Tomé /Papoila/ M; BIRT 1 FEB 1690; DEAT 3 MAR 1741", "P3 Zita /Melra/ F; BIRT 2 FEB 1692; DEAT 1750", "P4 Bento /Papoila/ M; BIRT 1 JAN 1660; DEAT 9 SEP 1720", "P5 Gaspar /Cuco/ M; BIRT 3 JAN 1655; DEAT 1 SEP 1719"]
        file = small_tree(*people, "F1 P2 + P3 = P1; MARR 9 JUN 1720", "F2 P4 + - = P2")
        export = small_tree(people[0].replace("4 MAY", "5 MAY"), people[1].replace("1 FEB 1690", "1 FEB 1680"), people[2].replace("Zita", "Zitta").replace(" F;", " M;"), *people[3:], "F1 P2 + P3 = P1; MARR 9 JUN 1721", "F2 P5 + - = P2")
        report = json.loads(self.run_it(file, export, options=("--root", "@P1@", "--json"))[1])
        self.assertEqual([(row["kind"], row["id"]) for row in report["correct_first"]], [("parents", "@P2@"), ("birth", "@P1@"), ("birth", "@P2@"), ("wedding", "@P2@"), ("sex", "@P3@")])
        self.assertEqual([row["way"] for row in report["differences"]["name"]], ["differs"])
    def test_only_a_number_that_differs_is_a_difference_too(self) -> None:
        two = FILE.replace("0 TRLR", "0 @S2@ SOUR\n1 TITL Vila Nova, tax roll\n0 TRLR")
        code, text = self.run_it(two, FILE)
        self.assertEqual(code, 1)
        self.assertRegex(text, r"sources +2 +1  <-")
        self.assertIn("The people agree. The numbers marked with <- do not: find out why.\n", text)
        self.assertNotIn("Nothing differs", text)


if __name__ == "__main__":
    unittest.main()
