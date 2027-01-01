"""Tests for not-entered: the facts of a report against the tree. The families are invented."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import gedcom_model as gm  # noqa: E402
import init_vault as iv  # noqa: E402
import not_entered as ne  # noqa: E402

HEAD = "| Record | Name | Fact | Date or name | Source | State |\n|---|---|---|---|---|---|\n"
TREE = """0 HEAD
0 @I1@ INDI
1 NAME Rosa /Papoila/
1 SEX F
1 BIRT
2 DATE BEF 5 AUG 1647
1 BAPM
2 DATE 4 AUG 1647
1 DEAT
2 DATE AFT 1700
1 FAMC @F3@
1 FAMS @F1@
1 FAMS @F2@
0 @I2@ INDI
1 NAME Tomé /Melro/
1 SEX M
1 BIRT
2 DATE 3 MAY 1640
1 DEAT
2 DATE 9 JUN 1711
1 FAMS @F1@
0 @I3@ INDI
1 NAME Graça /Cotovia/
1 SEX F
1 BIRT
2 DATE 5 MAY 1950
0 @I4@ INDI
1 NAME Bento /Cotovia/
1 SEX M
1 DEAT
2 DATE 1690
1 FAMS @F2@
0 @I5@ INDI
1 NAME Zita /Melro/
1 SEX F
1 BAPM
2 DATE 1 JUN 1673
1 BURI
2 DATE 2 MAR 1740
1 FAMC @F1@
0 @I6@ INDI
1 NAME Ana Maria /Gralha/
1 SEX F
1 BIRT
2 DATE ABT 1650
0 @I7@ INDI
1 NAME Bras /Papoila/
1 SEX M
1 DEAT
2 DATE 1680
1 FAMS @F3@
0 @I8@ INDI
1 NAME Bras /Papoila/
1 SEX M
1 DEAT
2 DATE 1660
0 @F1@ FAM
1 HUSB @I2@
1 WIFE @I1@
1 CHIL @I5@
1 MARR
2 DATE 7 FEB 1672
0 @F2@ FAM
1 HUSB @I4@
1 WIFE @I1@
0 @F3@ FAM
1 HUSB @I7@
1 CHIL @I1@
0 TRLR
"""


def row(record: str = "@I1@", name: str = "Rosa Papoila", fact: str = "baptism", date: str = "4 AUG 1647", source: str = "CNT14/3, picture 12", state: str = "enter") -> str:
    return f"| {record} | {name} | {fact} | {date} | {source} | {state} |\n"


class RowTests(unittest.TestCase):
    def read(self, text: str) -> list[tuple[int, str, str, str]]:
        return [(one.line, one["record"], one["value"], one["state"]) for one in ne.rows_of(text, "a.md")]

    def test_every_table_with_the_three_columns_is_read(self) -> None:
        text = "# Rosa\n\n" + HEAD + row() + row(record="**`@I2@`**") + "\nText.\n\n| Date | Fact | Record |\n| :-- | --- | --: |\n| 1700 | death | I2 |\n|  |  |  |\n"
        self.assertEqual(self.read(text), [(5, "@I1@", "4 AUG 1647", "enter"), (6, "@I2@", "4 AUG 1647", "enter"), (12, "I2", "1700", "")])

    def test_a_table_with_slips_is_read_whole(self) -> None:
        """A missing |, a blank line, a fence, a list, a quotation or no ruler: the line is still a fact, and so is every line after it."""
        three = [row(), row(record="@I2@"), row(record="@I5@")]
        for name, text in {
            "no | at the end": HEAD + three[0].rstrip("|\n ") + "\n" + three[1] + three[2],
            "no | at the start": HEAD + three[0].lstrip("| ") + three[1] + three[2],
            "no outer |": "".join(line.strip("|\n ") + "\n" for line in [*HEAD.splitlines(), *three]),
            "a blank line": HEAD + three[0] + "\n" + three[1] + "\n\n" + three[2],
            "between ```": f"```text\n{HEAD}{''.join(three)}```\n",
            "``` in one line above": f"```archivist not-entered```\n\n{HEAD}{''.join(three)}",
            "a quotation": "".join(f"> {line}\n" for line in (HEAD + "".join(three)).splitlines()),
            "a list": "".join(f"  - {line}\n" for line in (HEAD + "".join(three)).splitlines()),
            "no ruler": HEAD.splitlines()[0] + "\n" + "".join(three),
        }.items():
            with self.subTest(name):
                self.assertEqual([one[1:] for one in self.read(text)], [(record, "4 AUG 1647", "enter") for record in ("@I1@", "@I2@", "@I5@")])

    def test_what_ends_a_table(self) -> None:
        for name, tail in {"text": "Rosa | Tomé\n" + row(record="@I2@"), "another table": "\n| Book | Years | Read | By |\n|---|---|---|---|\n| CNT14 | 1640 | yes | Eva |\n"}.items():
            with self.subTest(name):
                self.assertEqual([one[1] for one in self.read(HEAD + row() + tail)], ["@I1@"])

    def test_a_cell_too_many_is_told(self) -> None:
        found = ne.rows_of(HEAD + row(source="CNT14/3 | picture 12") + row(source="CNT14/3 \\| picture 12"), "a.md")
        self.assertIn("This line has 7 cells, and the table has 6 columns", found[0].fault)
        self.assertEqual((found[1].fault, found[1]["source"], found[1]["state"]), ("", "CNT14/3 | picture 12", "enter"))

    def test_other_tables_do_not_count(self) -> None:
        self.assertIsNone(ne.rows_of("| Name | Date |\n|---|---|\n| Rosa | 1700 |\n", "a.md"))
        self.assertIsNone(ne.rows_of("Rosa was baptized on 4 August 1647, @I1@.", "a.md"))
        self.assertEqual(ne.rows_of(ne.TABLE, "a.md"), [])

    def test_the_state_of_a_line(self) -> None:
        states = {
            "enter": ("enter", "", "-", "entered 3 May", "not entered", "Not yet entered", "not in the tree", "never entered", "to be entered", "missing", "done"),
            "wait": ("wait: second reader", "Waiting", "(wait: a hole)", "probable", "possible: only name and date fit", "pending", "on hold", "uncertain", "not proven", "disputed", "?", "unsure", "not sure"),
            "rejected": ("rejected: another Rosa", "❌ rejected", "- rejected", "false", "withdrawn", "do not enter: another Rosa", "don't enter", "never enter", "excluded", "wrong year"),
            "unclear": ("no", "noted", "see below", "rejeitado", "enter?", "~~enter~~ rejected", "enter, now rejected", "was enter, now rejected", "blocked", "status: rejected"),
        }
        for state, texts in states.items():
            for text in texts:
                with self.subTest(text):
                    self.assertEqual(ne.rows_of(HEAD + row(state=text), "a.md")[0].state, state)
        self.assertEqual(ne.rows_of(HEAD.replace("State", "Status") + row(state="rejected: another Rosa"), "a.md")[0].state, "rejected")


class CompareTests(unittest.TestCase):
    def all(self, **cells: str) -> list[dict]:
        return ne.Comparison(gm.parse_tree(TREE.encode())).lines(ne.rows_of(HEAD + row(**cells), "a.md")[0])

    def one(self, **cells: str) -> dict:
        found = self.all(**cells)
        self.assertEqual(len(found), 1)
        return found[0]

    def ways(self, **cases: dict) -> None:
        for way, cells in cases.items():
            with self.subTest(cells=cells):
                self.assertEqual(self.one(**cells)["way"], way.replace("_", " "), self.one(**cells))

    def test_what_stands_in_the_tree(self) -> None:
        for cells in ({}, {"date": "4 August 1647"}, {"record": "I1", "name": ""}, {"date": "BEF 1650"}, {"date": "1647 (a hole in the leaf)"}, {"fact": "christening"}, {"name": "Roza da Papoila"},
                      {"name": "Papoila, Rosa"}, {"record": "@F1@", "name": "Tomé Melro and Rosa Papoila", "fact": "wedding", "date": "7 FEB 1672"}, {"fact": "marriage", "date": "7 FEB 1672"},
                      {"name": "Rosa Papoila x Tomé Melro", "fact": "wedding", "date": "7 FEB 1672"}):
            self.ways(there=cells)
        for cells in ({"name": "Rosa"}, {}, {"name": "Rosa Papoila x Tomé Melro", "fact": "wedding", "date": "7 FEB 1672"}):
            self.ways(found={"record": "new"} | cells)

    def test_what_does_not(self) -> None:
        self.ways(less_exact={"fact": "death", "date": "3 APR 1702"}, missing={"fact": "burial", "date": "4 APR 1702"}, contradicts={"date": "5 AUG 1647"})
        self.ways(other_day={"record": "@I2@", "name": "Tomé Melro", "date": "3 MAY 1640"}, other_limits={"fact": "death", "date": "BEF 1710"})
        self.ways(another_wedding={"fact": "wedding", "date": "8 MAR 1690"}, contradicts={"record": "@F1@", "name": "", "fact": "wedding", "date": "8 MAR 1690"})
        self.ways(not_found={"record": "new", "name": "Zita Melro"}, no_record={"record": "@I9@"}, not_compared={"fact": "occupation", "date": "baker"})
        self.ways(not_found={"record": "new, a child of @I1@", "name": "Zita Melro"})
        self.assertEqual(self.one(fact="death", date="3 APR 1702")["says"], "The tree has only AFT 1700.")

    def test_record_numbers_of_every_kind(self) -> None:
        for number, cell in (("A", "@A@"), ("P-12", "`@P-12@`"), ("77", "@77@"), ("77", "77"), ("I5x", "@I5x@ (Rosa)"), ("I50", "@I50@ and @I6@")):
            with self.subTest(cell=cell):
                tree = gm.parse_tree(TREE.replace("@I1@", f"@{number}@").encode())
                self.assertEqual(ne.Comparison(tree).lines(ne.rows_of(HEAD + row(record=cell), "a.md")[0])[0]["way"], "there")

    def test_the_number_of_somebody_else(self) -> None:
        self.ways(other_name={"record": "@I2@"})
        self.assertIn("@I2@ Tomé Melro. Record numbers change with every export", self.one(record="@I2@")["says"])
        self.ways(other_name={"record": "@F1@", "name": "Tomé Melro and Zita Cotovia", "fact": "wedding", "date": "7 FEB 1672"})
        self.ways(other_name={"name": "Zita, daughter of Rosa Papoila", "fact": "burial"})

    def test_a_new_person_needs_the_same_name_and_not_only_the_same_day(self) -> None:
        self.ways(same_day={"record": "new", "name": "Rosa Cotovia"})
        self.assertIn("@I1@ Rosa Papoila. One person, or two?", self.one(record="new", name="Rosa Cotovia")["says"])
        for name in ("Bras Melro, twin of Zita", "Bras Melro, son of Tomé Melro and Zita Pinto", "Bras Melro (the twin of Zita)", "Zito Melro"):
            self.ways(not_found={"record": "new", "name": name, "date": "1 JUN 1673"})
        self.assertEqual(self.one(record="new", name="Rosa")["found"], "@I1@")

    def test_another_last_name_on_the_record_is_told(self) -> None:
        self.assertEqual(self.one(name="Rosa Cotovia", fact="burial")["who"], "@I1@ Rosa Cotovia (in the tree Rosa Papoila)")
        self.assertEqual(self.one(name="Rosa", fact="burial")["who"], "@I1@ Rosa")
        self.assertEqual(self.one(name="", fact="burial")["who"], "@I1@ Rosa Papoila")

    def test_a_wedding_with_the_partner_that_the_report_names(self) -> None:
        for date in ("7 FEB 1672", "BEF 1700", "1672"):
            self.ways(missing={"name": "Rosa Papoila x Bento Cotovia", "fact": "wedding", "date": date})
        self.ways(no_relative={"name": "Rosa Papoila x Rui Lagarto", "fact": "wedding", "date": "7 FEB 1672"})
        self.assertEqual(self.one(name="Rosa Papoila x Rui Lagarto", fact="wedding")["says"], "The tree has no marriage with this partner for this person.")
        self.assertEqual(self.one(record="@I5@", name="Zita Melro", fact="wedding", date="4 AUG 1697")["says"], "The tree has no marriage for this person.")
        for name in ("Tomé Melro, Zita Cotovia", "Tomé Melro with Zita Cotovia", "Tomé Melro + Zita Cotovia", "Tomé Melro com Zita Cotovia", "Tomé Melro (widower) and Zita Cotovia"):
            self.ways(other_name={"record": "@F1@", "name": name, "fact": "wedding", "date": "7 FEB 1672"}, not_found={"record": "new", "name": name, "fact": "wedding", "date": "7 FEB 1672"})
        self.assertEqual([len(ne._names_in(name, couple=True)) for name in ("Rui de Figueiredo e Cunha and Eva Pisco", "Rui de Figueiredo e Cunha e Eva Pisco", "Rui e Eva", "Eva Pisco e Rui de Figueiredo e Cunha")], [2, 2, 2, 2])
        self.assertEqual(ne._names_in("Rui de Figueiredo e Cunha e Eva Pisco", couple=True)[1].first, "eva")
        for name in ("Tomé Melro, Rosa Papoila", "Rosa Papoila with Tomé Melro", "Papoila, Rosa"):
            self.ways(there={"record": "@F1@", "name": name, "fact": "wedding", "date": "7 FEB 1672"})

    def test_two_facts_in_one_line_are_two_facts(self) -> None:
        for fact, date, ways in (("death and burial", "2 MAR 1740", {"death": "other day", "burial": "there"}), ("birth and baptism", "1 JUN 1673", {"birth": "other day", "baptism": "there"})):
            self.assertEqual({one["fact"]: one["way"] for one in self.all(record="@I5@", name="Zita Melro", fact=fact, date=date)}, ways)
        self.assertEqual({one["fact"]: one["way"] for one in self.all(record="@I5@", name="Zita Melro", fact="parents", date="Tomé Melro and Eva Pisco")}, {"father": "there", "mother": "contradicts"})

    def test_a_fact_of_one_partner_on_the_number_of_the_couple(self) -> None:
        self.ways(there={"record": "@F1@"}, contradicts={"record": "F1", "name": "Tomé Melro", "fact": "birth", "date": "3 MAY 1641"})
        self.assertEqual(self.one(record="@F1@")["record"], "@I1@")
        self.ways(unreadable={"record": "@F1@", "name": ""})
        self.assertIn("@F1@ is a couple. Write the number of the person.", self.one(record="@F1@", name="Zita")["says"])

    def test_dates_that_nobody_can_compare(self) -> None:
        for cells, words in (({"date": "sometime"}, "BET 2 MAY 1682 AND 10 MAY 1682"), ({"date": "30 FEB 1702"}, "The calendar has no such day: 30 FEB 1702"), ({"date": "BEF 31 APR 1702"}, "The calendar has no such day"), ({"record": ""}, "The record is missing"), ({"date": ""}, "The date is missing"), ({"record": "new", "name": ""}, "A new person needs a name"),
                             ({"date": "4/8/1647"}, "Write the month in letters"), ({"date": "4.8.1647"}, "Write the month in letters"), ({"date": "4 AUG 164?"}, "its limits: BET 1640 AND 1649."),
                             ({"date": "16__"}, "its limits: BET 1600 AND 1699."), ({"date": "164[7]"}, "its limits: BET 1640 AND 1649."), ({"date": "14 JAN 172[torn]"}, "its limits: BET 1720 AND 1729."),
                             ({"date": "3 MAY 17[torn]"}, "its limits: BET 1700 AND 1799."), ({"date": "1[6]47"}, "its limits, for example"), ({"date": "4? AUG 1647"}, "its limits, for example"), ({"date": "Aug 16?"}, "its limits, for example"),
                             ({"fact": "wedding", "date": "Tomé Melro"}, "For a wedding write both names into the column Name"), ({"fact": "wedding", "date": "Tomé Melro, 7 FEB 1672"}, "and the day into the column \"Date or name\""),
                             ({"record": "new", "fact": "wedding", "date": ""}, "For a wedding write both names into the column Name")):
            self.ways(unreadable=cells)
            self.assertIn(words, self.one(**cells)["says"])
        self.ways(there={"record": "@I5@", "name": "Zita Melro", "fact": "burial", "date": "2 March 1740"}, no_day={"record": "new", "date": "1647"})
        self.assertIn("write the record number in place of \"new\"", self.one(record="new", date="BEF 1650")["says"])

    def test_every_fact_of_a_tree_is_in_that_tree(self) -> None:
        """Written out and compared with itself, a tree has nothing missing. On a real tree this found two faults that all other tests had passed."""
        more = "0 @I20@ INDI\n1 NAME Rui /de Figueiredo e Cunha/\n1 SEX M\n1 BIRT\n2 DATE ABT 14 JAN 1671\n1 FAMS @F20@\n0 @I21@ INDI\n1 NAME Eva /Pisco/\n1 SEX F\n1 DEAT\n2 DATE BET 1700 AND 3 MAY 1702\n1 FAMS @F20@\n" \
               "0 @F20@ FAM\n1 HUSB @I20@\n1 WIFE @I21@\n1 MARR\n2 DATE AFT 1 AUG 1690\n0 TRLR"
        tree = gm.parse_tree(TREE.replace("0 TRLR", more).encode())
        there = ne.Comparison(tree)
        rows = [row(record=person.id, name=person.name, fact=kind, date=value.raw) for person in tree.people.values() for kind in ("birth", "baptism", "death", "burial") for value in ne._dates([person], kind)]
        rows += [row(record=person.id, name=person.name, fact=role, date=tree.people[other].name) for person in tree.people.values() for role in ("father", "mother", "wife") for other in there._relatives(person.id, ne.KIN[role][0])[:1]]
        for couple in tree.families.values():
            names = " and ".join(tree.people[pid].name for pid in couple.spouses)
            rows += [row(record=record, name=names, fact="wedding", date=value.raw) for value in ne._dates([couple], "wedding") for record in (couple.id, *couple.spouses)]
        found = ne.compare(ne.rows_of(HEAD + "".join(rows), "a.md"), tree)
        self.assertGreater(found["facts"], 25)
        self.assertEqual({name: [ne.in_words(one) for one in found[name]] for name in ne.LISTS if found[name]}, {})

    def test_a_date_that_is_not_sure(self) -> None:
        """A day with a question mark is that day or a misreading. It does not fit every day of the year."""
        for date in ("10 DEC 1673 ?", "10 DEC 1673?", "ca. 10 DEC 1673", "ABT 10 DEC 1673"):
            self.ways(unsure={"record": "@I5@", "name": "Zita Melro", "date": date})
        self.ways(there={"date": "4 AUG 1647?"}, unsure={"date": "ABT 1690"})
        self.ways(less_exact={"record": "@I6@", "name": "Ana Maria Gralha", "fact": "birth", "date": "3 MAR 1639"})
        self.assertEqual(self.one(record="@I6@", name="Ana Maria Gralha", fact="birth", date="3 MAR 1639")["says"], "The tree has only ABT 1650.")

    def in_tree(self, old: str, new: str, **cells: str) -> dict:
        self.assertIn(old, TREE)
        return ne.Comparison(gm.parse_tree(TREE.replace(old, new).encode())).lines(ne.rows_of(HEAD + row(**cells), "a.md")[0])[0]

    def test_dates_of_the_tree_that_hide_each_other(self) -> None:
        born = "1 BIRT\n2 DATE BEF 5 AUG 1647"
        self.assertIn("The tree has 6 AUG 1647. One of the two is wrong", self.in_tree(born, "1 BIRT\n2 DATE 1647\n1 BIRT\n2 DATE 6 AUG 1647", fact="birth", date="7 AUG 1647")["says"])
        self.assertEqual(self.in_tree(born, "1 BIRT\n2 DATE 1647\n1 BIRT\n2 DATE 6 AUG 1647", fact="birth", date="6 AUG 1647")["way"], "there")
        self.assertEqual(self.in_tree(born, "1 BIRT\n2 DATE (on the feast of Saint Rose, 1647)", fact="birth", date="30 AUG 1647")["way"], "in words")
        self.assertEqual(self.in_tree(born, "1 BIRT\n2 DATE @#DJULIAN@ 3 AUG 1647", fact="birth", date="3 AUG 1647")["way"], "there")

    def test_a_limit_is_no_day(self) -> None:
        """"Before 4 August" was in the tree as "4 August". The day of the wedding act became the day of a death."""
        for date in ("BEF 4 AUG 1647", "AFT 4 AUG 1647"):
            self.ways(limit_as_day={"date": date})
        self.ways(there={"date": "BET 4 AUG 1647 AND 9 AUG 1647"})
        self.ways(there={"date": "BEF 5 AUG 1647"})
        self.ways(there={"date": "BEF 5 AUG 1647", "fact": "birth"})

    def test_a_date_on_hold(self) -> None:
        text = TREE.replace("1 NAME Tomé /Melro/", "1 NAME Tomé /Melro/\n1 BAPM\n2 _DISPUTED_DATE 9 MAY 1640")
        found = ne.Comparison(gm.parse_tree(text.encode())).lines(ne.rows_of(HEAD + row(record="@I2@", name="Tomé Melro", date="10 MAY 1640"), "a.md")[0])
        self.assertEqual(found[0]["way"], "on hold", found)

    def test_a_relative(self) -> None:
        for fact, value in (("father", "Bras Papoila"), ("Father", "@I7@"), ("father", "Braz, of Vila Nova"), ("pai", "Bras Papoila, born 1620"), ("husband", "Tomé Melro"), ("husband", "Bento Cotovia (the second)")):
            self.ways(there={"fact": fact, "date": value})
        self.ways(there={"record": "@I2@", "name": "Tomé Melro", "fact": "wife", "date": "Rosa Papoila"})
        self.ways(no_relative={"fact": "mother", "date": "Eva Pisco"}, contradicts={"fact": "father", "date": "Rui Papoila"}, another_partner={"fact": "husband", "date": "Rui Lagarto"})
        self.ways(other_last_name={"fact": "father", "date": "Bras Lagarto"}, another_record={"fact": "father", "date": "@I8@ Bras Papoila"}, unreadable={"fact": "father", "date": ""})
        self.ways(unreadable={"fact": "parents", "date": "Bras Papoila"}, no_record={"record": "@I9@", "fact": "father", "date": "Bras"}, not_found={"record": "new", "name": "Eva", "fact": "father", "date": "Rui"})
        self.assertEqual(self.one(fact="mother", date="Eva Pisco")["says"], "The tree has no mother for this person.")
        self.ways(there={"fact": "father", "date": "@I99@ Bras Papoila"}, unreadable={"fact": "father", "date": "@I99@"})
        self.assertIn("The tree has no record @I99@.", self.one(fact="father", date="@I99@")["says"])
        self.assertEqual(self.in_tree("1 NAME Bras /Papoila/", "1 NAME Unknown2", fact="father", date="Unknown2")["way"], "there")

    def test_a_card_without_a_name(self) -> None:
        """A placeholder is not the father whom a report names. This was called "in the tree", and it is the very case that the command is for."""
        for placeholder in ("incógnito //", "Unknown", "Pai incógnito", "N. N."):
            found = self.in_tree("1 NAME Bras /Papoila/", f"1 NAME {placeholder}", fact="father", date="Bras Papoila")
            self.assertEqual((found["way"], "@I7@" in found["says"], "Write the name there" in found["says"]), ("no name", True, True), placeholder)
            self.assertEqual(self.in_tree("1 NAME Bras /Papoila/", f"1 NAME {placeholder}", fact="father", date="@I7@ Bras Papoila")["way"], "no name")
            self.assertEqual(self.in_tree("1 NAME Bras /Papoila/", f"1 NAME {placeholder}", fact="father", date="unknown")["way"], "there")
        self.ways(there={"fact": "mother", "date": "unknown"}, contradicts={"fact": "father", "date": "incógnito"})
        for only in ("/Papoila/", "Unknown /Papoila/"):
            ways = [self.in_tree("1 NAME Bras /Papoila/", f"1 NAME {only}", fact="father", date=name)["way"] for name in ("Papoila", "Bras Papoila", "Bras Lagarto")]
            self.assertEqual(ways, ["there", "less exact", "contradicts"], only)
        for cells in ({"fact": "wedding", "name": "Rosa Papoila and Tomé Melro", "date": "7 FEB 1672"}, {"record": "@F1@", "fact": "wedding", "name": "Rosa Papoila and Tomé Melro", "date": "7 FEB 1672"},
                      {"record": "@I2@", "fact": "wedding", "name": "Tomé Melro", "date": "7 FEB 1672"}):
            found = self.in_tree("1 NAME Tomé /Melro/", "1 NAME Unknown", **cells)
            self.assertEqual((found["way"], "@I2@" in found["says"]), ("no name", True), cells)
        for record in ("@F3@", "@I7@"):
            found = self.in_tree("0 @F3@ FAM\n", "0 @F3@ FAM\n1 MARR\n2 DATE 7 FEB 1640\n", record=record, fact="wedding", name="Bras Papoila and Eva Pisco", date="7 FEB 1640")
            self.assertEqual(found["says"], "The tree has no husband or wife in this marriage for this person.")
        self.assertEqual(self.in_tree("1 NAME Zita /Melro/", "1 NAME child", record="new", name="Zita Melro", fact="burial", date="2 MAR 1740")["way"], "same day")

    def test_the_name_itself(self) -> None:
        """A small model wrote "name" for the card called Unknown. And a correction of one letter is a fact too."""
        for way, value in (("there", "Rosa Papoila"), ("there", "ROSA DA PAPOILA"), ("there", "Papoila, Rosa"), ("there", "Rosa Papoila, of Vila Nova"), ("other spelling", "Rosa Papoilo"), ("other spelling", "Papoilo, Rosa"), ("less exact", "Rosa Cotovia Papoila"),
                           ("other last name", "Rosa Lagarto"), ("other first name", "Ana Rosa Papoila"), ("contradicts", "Eva Lagarto"), ("unreadable", ""), ("unreadable", "unknown")):
            with self.subTest(value=value):
                self.assertEqual(self.one(fact="name", date=value)["way"], way)
        found = self.in_tree("1 NAME Bras /Papoila/", "1 NAME Unknown", record="@I7@", name="Bras Papoila", fact="Name", date="Bras Papoila")
        self.assertEqual(found["says"], "The tree has only a card without a name for this: @I7@ Unknown. Write the name there.")
        self.ways(not_found={"record": "new", "fact": "name", "date": "Rosa Papoila"}, no_record={"record": "@I9@", "fact": "nome", "date": "Rosa"}, not_compared={"fact": "surname", "date": "Papoila"})
        self.assertNotIn("Graça", self.answer(row(record="@I3@", name="Graça Cotovia", fact="name", date="Graça Cotovia Pinto")))

    def test_a_first_name_that_is_not_the_same(self) -> None:
        """Maria Rosa and Rosa can be one woman. They can also be sisters, so it is told."""
        for name in ("Rui Bras Papoila", "Rui Brás Papoila"):
            self.assertIn("That is another first name", self.one(fact="father", date=name)["says"])
        self.assertEqual(self.in_tree("1 NAME Bras /Papoila/", "1 NAME Bras Rui /Papoila/", fact="father", date="Rui Papoila")["way"], "other first name")
        self.assertEqual(self.in_tree("1 NAME Bras /Papoila/", "1 NAME Bras", fact="father", date="Bras Papoila")["says"], "The tree has only @I7@ Bras.")
        self.assertEqual([self.in_tree("1 NAME Bras /Papoila/", "1 NAME B. /Papoila/", fact="father", date=name)["way"] for name in ("Bras Papoila", "Rui Papoila")], ["less exact", "contradicts"])
        self.ways(there={"fact": "father", "date": "B. Papoila"}, contradicts={"fact": "father", "date": "@I7@ Rui Lagarto"})
        self.ways(other_name={"name": "R. Lagarto"}, there={"name": "R. Papoila"})
        self.ways(other_name={"name": "Zita Rosa, the widow"}, there={"name": "Papoila, Rosa"})
        self.ways(there={"record": "@I6@", "name": "Maria Gralha", "fact": "birth", "date": "ABT 1650"}, other_name={"record": "@I6@", "name": "Maria Pisco", "fact": "birth", "date": "ABT 1650"})

    def test_a_fact_of_somebody_else(self) -> None:
        for fact in ("death of the father", "burial of her husband", "godmother at a baptism", "baptism of her daughter", "wedding of the parents"):
            self.ways(unreadable={"fact": fact, "date": "1680"})
            self.assertIn("Give that person a line of his or her own", self.one(fact=fact, date="1680")["says"])

    def test_tags_and_portuguese_words(self) -> None:
        for fact, date in (("BAPM", "4 AUG 1647"), ("batismo", "4 AUG 1647"), ("CHR", "4 AUG 1647"), ("MARR", "7 FEB 1672"), ("casou", "7 FEB 1672"), ("date of baptism", "4 AUG 1647"), ("morte", "AFT 1700")):
            self.ways(there={"fact": fact, "date": date})
        self.ways(there={"record": "@I5@", "name": "Zita Melro", "fact": "enterro", "date": "2 MAR 1740"})

    def test_of_two_weddings_the_nearest_and_the_named_one(self) -> None:
        tree = gm.parse_tree(TREE.replace("0 @F2@ FAM", "0 @F2@ FAM\n1 MARR\n2 DATE 8 MAR 1690").encode())
        for name, date, way, says in (("Rosa Papoila and Bento Cotovia", "9 MAR 1690", "contradicts", "8 MAR 1690"), ("Rosa Papoila", "9 MAR 1690", "another wedding", "8 MAR 1690"),
                                      ("Rosa Papoila and Tomé Melro", "8 MAR 1690", "contradicts", "7 FEB 1672"), ("Rosa Papoila", "8 FEB 1672", "another wedding", "7 FEB 1672")):
            with self.subTest(name=name, date=date):
                found = ne.Comparison(tree).lines(ne.rows_of(HEAD + row(name=name, fact="wedding", date=date), "a.md")[0])[0]
                self.assertEqual(found["way"], way)
                self.assertIn(says, found["says"])

    def test_a_relative_can_be_written_from_the_other_side(self) -> None:
        self.ways(there={"record": "@I7@", "name": "Bras Papoila", "fact": "father of @I1@", "date": ""}, no_relative={"record": "new", "name": "Eva Pisco", "fact": "mother of @I1@", "date": ""})
        self.assertEqual(self.one(record="new", name="Eva Pisco", fact="mother of @I1@", date="")["who"], "@I1@ Rosa Papoila")
        self.ways(not_compared={"record": "new", "name": "Zita Melro", "fact": "daughter of @I1@", "date": ""})

    def test_francisco_is_not_francisca(self) -> None:
        tree = gm.parse_tree(TREE.replace("Bras /Papoila/", "Francisco /Papoila/").encode())
        ways = {name: ne.Comparison(tree).lines(ne.rows_of(HEAD + row(fact="father", date=name), "a.md")[0])[0]["way"] for name in ("Francisco Papoila", "Francisca Papoila")}
        self.assertEqual(ways, {"Francisco Papoila": "there", "Francisca Papoila": "contradicts"})

    def test_people_who_may_be_living_have_no_name_and_no_date(self) -> None:
        tree = TREE.replace("1 NAME Zita /Melro/", "1 NAME Zita /Melro/\n1 FAMS @F4@").replace("2 DATE 5 MAY 1950", "2 DATE 5 MAY 1950\n1 FAMS @F4@").replace("0 TRLR", "0 @F4@ FAM\n1 HUSB @I5@\n1 WIFE @I3@\n1 MARR\n2 DATE 9 MAY 1992\n0 TRLR")
        text = (HEAD + row(record="@I3@", name="Graça Cotovia", date="6 MAY 1950", fact="birth") + row(record="new", name="Ivo Cotovia", date="7 MAY 1990", fact="birth")
                + row(record="@I9@", name="Ivo Cotovia", date="AFT 1991", fact="wedding", state="see Ivo") + row(record="@I5@", name="Zita Melro x Graça Cotovia", date="8 MAY 1992", fact="wedding")
                + row(record="@I1@ (Graça Cotovia)", name="Graça Cotovia", date="5 MAY 1950", fact="birth") + row(record="new, son of Graça", name="Ivo Cotovia", date="7th May 1990", fact="birth")
                + row(record="new", name="Ivo Cotovia", date="baker in 1990", fact="trade") + row(record="@I9@", name="Ivo Cotovia", date="", fact="birth", state="wait: ask Ivo")
                + row(record="@I3@", name="Graça Cotovia", date="Ivo Cotovia", fact="father", state="wait: ask Ivo"))
        answer = ne.format_result(ne.compare(ne.rows_of(text, "a.md"), gm.parse_tree(tree.encode())) | {"reports": 1, "without_table": [], "empty_table": [], "broken_reports": []})
        for words in ("@I3@ (possibly living), birth.", "A person (possibly living), birth.", "@I9@ (possibly living), wedding.", "@I5@ (possibly living), wedding."):
            self.assertIn(words, answer.replace("new (possibly", "A person (possibly"))
        self.assertIn("The tree has a date that this answer hides. One of the two is wrong", answer)
        for word in ("Graça", "Ivo", "1950", "1990", "1991", "1992", "CNT14", "baker"):
            self.assertNotIn(word, answer)

    def test_a_living_person_in_a_line_about_somebody_dead_is_not_named(self) -> None:
        """"Rosa Papoila (ancestor of Graça Cotovia)", or "4 AUG 1647, told by Graça Cotovia"."""
        for cells, kept in (
            ({"name": "Rosa Papoila (ancestor of Graça Cotovia)", "date": "5 AUG 1649"}, "@I1@ Rosa Papoila, baptism 5 AUG 1649. The tree has 4 AUG 1647."),
            ({"date": "4 AUG 1647, told by Graça Cotovia"}, "@I1@ Rosa Papoila, baptism. This line cannot be compared. The date cannot be read. Write 4 AUG 1647"),
            ({"date": "5 AUG 1649", "source": "Letter of Graça Cotovia", "state": "enter, says Graça Cotovia"}, "@I1@ Rosa Papoila, baptism 5 AUG 1649. The tree has 4 AUG 1647."),
            ({"record": "new", "name": "Ivo Pisco, ancestor of Graça Cotovia", "date": "3 MAY 1702"}, "new, baptism 3 MAY 1702. This new person is not in the tree."),
        ):
            with self.subTest(**cells):
                found = ne.compare(ne.rows_of(HEAD + row(**cells), "a.md"), gm.parse_tree(TREE.encode()))
                answer = ne.format_result(found | {"reports": 1, "without_table": [], "empty_table": [], "broken_reports": []})
                self.assertIn(kept, answer)
                self.assertIn(ne.KEPT_BACK, answer)
                self.assertNotIn("Graça", answer + str(found))
        self.assertNotIn(ne.KEPT_BACK, self.answer(row(date="5 AUG 1649")))

    YOUNG = "0 @Y1@ INDI\n1 NAME Lina /Ventoinha/\n1 SEX F\n1 BIRT\n2 DATE {born}\n1 DEAT\n2 DATE {died}\n"

    def about_young(self, born: int, **cells: str) -> str:
        tree = gm.parse_tree((TREE.replace("0 TRLR", "") + self.YOUNG.format(born=born, died=born + 60) + "0 TRLR\n").encode())
        text = HEAD + row(**{"record": "@Y1@", "name": "Lina Ventoinha", "date": "", **cells})
        return ne.format_result(ne.compare(ne.rows_of(text, "a.md"), tree) | {"reports": 1, "without_table": [], "empty_table": [], "broken_reports": []})

    def test_a_relative_whom_the_tree_does_not_know_can_be_living(self) -> None:
        for born, cells, hidden in (
            (1880, {"fact": "husband", "date": "Gil Cotovia"}, True), (1820, {"fact": "husband", "date": "Gil Cotovia"}, False),
            (1880, {"fact": "child", "date": "Gil Cotovia"}, True), (1850, {"fact": "child", "date": "Gil Cotovia"}, True), (1790, {"fact": "child", "date": "Gil Cotovia"}, False),
            (1880, {"fact": "godfather", "date": "Gil Cotovia"}, True), (1790, {"fact": "godfather", "date": "Gil Cotovia"}, False),
            (1935, {"fact": "father", "date": "Gil Cotovia"}, True), (1920, {"fact": "father", "date": "Gil Cotovia"}, False), (1935, {"fact": "mother", "date": "Gila Cotovia"}, True),
            (1880, {"fact": "wedding", "name": "Lina Ventoinha and Gil Cotovia", "date": "3 MAY 1965"}, True), (1880, {"fact": "wedding", "name": "Gil Cotovia x Lina Ventoinha", "date": "3 MAY 1965"}, True),
            (1880, {"fact": "wedding", "name": "Lina Ventoinha and Gil Cotovia", "date": "3 MAY 1901"}, False), (1820, {"fact": "wedding", "name": "Lina Ventoinha and Gil Cotovia", "date": "3 MAY 1841"}, False),
            (1880, {"fact": "death", "date": "3 MAR 1950"}, False), (1880, {"fact": "wedding", "date": "3 MAY 1965"}, False), (1880, {"fact": "name", "date": "Lina Ventoinha Gil"}, False),
        ):
            with self.subTest(born=born, **cells):
                answer = self.about_young(born, **cells)
                (self.assertNotIn if hidden else self.assertIn)("Cotovia" if "Cotovia" in "".join(cells.values()) else "Lina Ventoinha", answer)
                (self.assertIn if hidden else self.assertNotIn)("possibly living", answer)

    def test_the_wedding_day_of_a_living_partner_stays_hidden(self) -> None:
        """Gil has died, and Lia may be living. Their wedding day is hers, too. A burial of 1950 does not fit his life, and the answer then looks at all his dates."""
        couple = "0 @Y2@ INDI\n1 NAME Gil /Cotovia/\n1 SEX M\n1 BIRT\n2 DATE 1930\n1 DEAT\n2 DATE 5 MAY 1999\n0 @Y3@ INDI\n1 NAME Lia /Ventoinha/\n1 SEX F\n0 @FY@ FAM\n1 HUSB @Y2@\n1 WIFE @Y3@\n1 MARR\n2 DATE 4 JUN 1960\n"
        tree = gm.parse_tree((TREE.replace("0 TRLR", "") + couple + "0 TRLR\n").encode())
        for fact, when in (("burial", "7 MAY 1950"), ("wedding", "8 JUN 1961"), ("wife Lia Ventoinha", "5 MAY 1999"), ("wife", "Lia Ventoinha"), ("letter of Lia Ventoinha", "5 MAY 1999")):
            with self.subTest(fact=fact):
                result = ne.compare(ne.rows_of(HEAD + row(record="@Y2@", name="Gil Cotovia", date=when, fact=fact), "a.md"), tree)
                answer = ne.format_result(result | {"reports": 1, "without_table": [], "empty_table": [], "broken_reports": []})
                for text in (answer, json.dumps(result, ensure_ascii=False, default=str)):
                    self.assertNotRegex(text, "Lia|Ventoinha|4 JUN 1960|8 JUN 1961")

    def test_a_wedding_of_two_people_whom_the_tree_has_is_shown(self) -> None:
        """Both have died, and the wedding was less than 110 years ago."""
        couple = "0 @Y2@ INDI\n1 NAME Gil /Cotovia/\n1 SEX M\n1 DEAT\n2 DATE 1970\n0 @FY@ FAM\n1 HUSB @Y2@\n1 WIFE @Y1@\n"
        tree = gm.parse_tree((TREE.replace("0 TRLR", "") + self.YOUNG.format(born=1900, died=1980) + couple + "0 TRLR\n").encode())
        for name, hidden in (("Lina Ventoinha and Gil Cotovia", False), ("Lina Ventoinha and Rui Cotovia", True)):
            text = HEAD + row(record="@Y1@", name=name, date="3 MAY 1965", fact="wedding")
            answer = ne.format_result(ne.compare(ne.rows_of(text, "a.md"), tree) | {"reports": 1, "without_table": [], "empty_table": [], "broken_reports": []})
            (self.assertIn if hidden else self.assertNotIn)("possibly living", answer)
            (self.assertNotIn if hidden else self.assertIn)("Cotovia", answer)

    def answer(self, *reports: str) -> str:
        rows = [one for number, text in enumerate(reports, 1) for one in ne.rows_of(HEAD + text, f"{number}.md")]
        return ne.format_result(ne.compare(rows, gm.parse_tree(TREE.encode())) | {"reports": len(reports), "without_table": [], "empty_table": [], "broken_reports": []})

    def test_a_hidden_line_says_why_it_cannot_be_read(self) -> None:
        new = {"record": "new", "name": "Ivo Pisco"}
        for cells, words in (({"date": "about when 199[torn]"}, "The date is not whole. Write its limits, for example BET 1640 AND 1649."), ({"date": "7/5/1990"}, "In this date nobody can tell the month"), ({"date": "31 APR 1990"}, "The calendar has no such day. Look"),
                             ({"date": "spring 1990"}, "The date cannot be read. Write 4 AUG 1647"), ({"fact": "wedding", "date": "Eva Gralha"}, "The date cannot be read. For a wedding write both names into the column Name")):
            with self.subTest(words=words):
                answer = self.answer(row(**new | {"fact": "birth"} | cells))
                self.assertIn(f"new (possibly living), {cells.get('fact', 'birth')}. This line cannot be compared. {words}", answer)
                self.assertIn(ne.WHY_HIDDEN, answer)
                for word in ("Ivo", "Eva", "199", "1990", "APR"):
                    self.assertNotIn(word, answer)
        self.assertNotIn("possibly living", self.answer(row()))

    def test_an_old_date_in_another_line_shows_the_name(self) -> None:
        """The parents of a new person have no date of their own. Without this the answer named nobody of a wedding of 1719."""
        couple, father = row(record="new", name="Ivo Pisco and Eva Gralha", fact="wedding", date="2 NOV 1719"), row(record="new", name="Eva Gralha", fact="father", date="Rui Gralha")
        self.assertIn("2.md, line 3: new Eva Gralha, father Rui Gralha. This new person is not in the tree.", self.answer(row(), father + couple))
        for reports in ((couple, father), (father,), (couple + father + row(record="new", name="Eva Gralha", fact="birth", date="3 MAY 1990"),), (couple + father.replace("Eva Gralha", "Eva Gralha Pinto"),)):
            with self.subTest(reports=reports):
                answer = self.answer(*reports)
                self.assertIn("new (possibly living), father.", answer)
                self.assertNotIn("Rui", answer)
        self.assertIn("new Eva Gralha, father Rui Gralha.", self.answer(father + row(record="new", name="Eva Gralha", fact="burial", date="3 MAY 1990")))
        for name, shown in (("Eva Gralha, bride of 1719", True), ("Eva Gralha (the bride)", True), ("Eva Gralha, born 1990", False), ("Eva Gralha (1990)", False), ("Eva Gralha, living", False)):
            with self.subTest(name=name):
                self.assertEqual("Rui" in self.answer(couple + father.replace("Eva Gralha", name)), shown)

    def test_a_new_person_needs_a_relative(self) -> None:
        """A small model wrote "Ana, daughter of Bento and Luzia" into the column Name, and no line had a parent."""
        eva = [row(record="new", name="Eva Gralha, daughter of Rui Gralha", fact=fact, date=date) for fact, date in (("baptism", "3 MAR 1702"), ("death", "BET 1750 AND 1759"))]
        couple = row(record="new", name="Ivo Pisco and Eva Gralha", fact="wedding", date="2 NOV 1719")
        answer = self.answer("".join(eva))
        self.assertEqual(answer.count(ne.ALONE), 1)
        self.assertIn(f"baptism 3 MAR 1702. This new person is not in the tree. {ne.ALONE}\n", answer)
        self.assertEqual(self.answer(couple + "".join(eva)).count(ne.COUPLE_ALONE), 1)
        self.assertIn(ne.ALONE, self.answer(eva[1]))
        for name, others in {
            "a parent": row(record="new", name="Eva Gralha", fact="father", date="Rui Gralha"), "both parents": row(record="new", name="Eva Gralha", fact="parents", date="Rui Gralha and Ana Melro"),
            "the mother of somebody": row(record="@I5@", name="Zita Melro", fact="mother", date="Eva Gralha"), "one of the parents of somebody": row(record="@I5@", name="Zita Melro", fact="parents", date="Ivo Pisco and Eva Gralha"),
            "a husband": row(record="new", name="Eva Gralha", fact="husband", date="Ivo Pisco"),
        }.items():
            with self.subTest(name=name):
                for text in (self.answer(others + "".join(eva)), self.answer(couple + others)):
                    self.assertNotIn("belong?", text)
        for name, line in {"the number of a relative": eva[0].replace("| new |", "| new, a child of @I1@ |"), "a number in the name": eva[0].replace("of Rui Gralha", "of @I1@"), "waits": eva[0].replace("| enter |", "| wait: a second look |"),
                           "rejected": eva[0].replace("| enter |", "| rejected: another Eva |"), "no name": eva[0].replace("Eva Gralha, daughter of Rui Gralha", ""), "in the tree": row(record="new")}.items():
            with self.subTest(name=name):
                self.assertNotIn("belong?", self.answer(line))
        self.assertIn(ne.ALONE, self.answer(eva[0], row(record="new", name="Eva Gralha", fact="father", date="Rui Gralha")), "the line of another report may be about a namesake")

    def test_what_does_not_fit_the_life_in_the_tree(self) -> None:
        zita = {"record": "@I5@", "name": "Zita Melro"}
        for cells, words in ((zita | {"fact": "death", "date": "30 JAN 1672"}, "In the tree Zita Melro has the baptism 1 JUN 1673, and that is after this death."), (zita | {"fact": "burial", "date": "BEF 1 MAY 1673"}, "look for two children of this name"),
                             (zita | {"fact": "wedding", "date": "3 MAR 1740"}, "has the burial 2 MAR 1740, and that is before this wedding."), (zita | {"fact": "birth", "date": "AFT 1700"}, "has the baptism 1 JUN 1673, and that is before this birth."),
                             ({"fact": "death", "date": "6 FEB 1672"}, "has the wedding 7 FEB 1672, and that is after this death."), ({"record": "@F1@", "name": "", "fact": "wedding", "date": "1 JUL 1711"}, "In the tree Tomé Melro has the death 9 JUN 1711")):
            with self.subTest(words=words):
                answer = self.answer(row(**cells))
                self.assertIn("Do not enter them before you know whose act it is:\n- 1.md, line 3: ", answer)
                self.assertIn(words, answer)
                self.assertIn("Not in the tree, or different there: 1.", answer)
                self.assertIn(words, self.answer(row(**cells, state="wait: two cards")).partition("\nWaiting:\n")[2])
        for cells in (zita | {"fact": "death", "date": "1 MAR 1740"}, zita | {"fact": "death", "date": "1 JUN 1673"}, zita | {"fact": "death", "date": "ABT 1600"}, {"record": "@I6@", "name": "Ana Maria Gralha", "fact": "death", "date": "3 MAY 1640"},
                      {"record": "@I1@", "name": "Graça Cotovia", "fact": "death", "date": "1 JAN 1600"}, {"record": "new", "name": "Zita Melro", "fact": "death", "date": "30 JAN 1672"}):
            with self.subTest(cells=cells):
                self.assertNotIn("do not fit", self.answer(row(**cells)))

    def test_no_fact_is_lost(self) -> None:
        """Every line of every state is in the tree or in one of the lists."""
        lines = [row(state=state, **cells) for state in ("enter", "wait", "rejected", "hm") for cells in ({}, {"date": "5 AUG 1647"}, {"date": "?"}, {"fact": "death", "date": "1 JAN 1600"}, {"fact": "trade"}, {"record": "@I9@"}, {"source": "a | b"}, {"fact": "parents", "date": "A B and C D"})]
        found = ne.compare(ne.rows_of(HEAD + "".join(lines), "a.md"), gm.parse_tree(TREE.encode()))
        self.assertEqual(found["facts"], len(lines) + 4)
        self.assertEqual(found["facts"], found["in_the_tree"] + sum(len(found[name]) for name in ne.LISTS))
        self.assertEqual(found["in_the_tree"], len(found["lines_in_the_tree"]) + len(found["new_and_in_the_tree"]))
        first = ne.format_result(found | {"reports": 1, "without_table": [], "empty_table": [], "broken_reports": []}).splitlines()[0]
        numbers = [int(word.rstrip(".")) for word in first.split() if word.rstrip(".").isdigit()][1:]
        self.assertEqual(numbers[0], sum(numbers[1:]), first)


class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.folder = Path(self._tmp.name)
        self.tree = self.file("tree.ged", TREE)

    def file(self, name: str, text: str) -> str:
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return str(path)

    def command(self, code: int, *argv: str) -> str:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            found = ne.main(list(argv))
        self.assertEqual(found, code, out.getvalue() + err.getvalue())
        return out.getvalue() + err.getvalue()

    def test_all_facts_are_there(self) -> None:
        report = self.file("reports/a.md", HEAD + row() + row(fact="father", date="Bras Papoila") + row(fact="trade", date="baker"))
        self.assertIn("Facts: 3. In the tree: 2. Not in the tree, or different there: 0. Waiting: 0. Rejected: 0. Not compared: 1.", self.command(1, report, "--gedcom", self.tree))
        report = self.file("reports/a.md", HEAD + row() + row(fact="trade", date="baker", state="entered"))
        text = self.command(0, report, "--gedcom", self.tree)
        self.assertIn("Not compared, but the report says that they are entered:\n- a.md, line 4", text)
        self.assertIn("\n\nIn the tree already: a.md line 3 (baptism)\n", text)
        text = self.command(0, self.file("a.md", HEAD + row() * 11), "--gedcom", self.tree)
        self.assertIn("a.md line 3 (baptism), a.md line 4 (baptism), ", text)
        self.assertIn("a.md line 12 (baptism), ...\n", text)

    def test_what_a_report_rejects(self) -> None:
        report = self.file("a.md", HEAD + row(record="new", state="rejected: another Rosa") + row(record="new", name="Rosa Cotovia", state="rejected: her parents are Cotovia")
                           + row(record="@I4@", name="Bento Cotovia", fact="death", date="4 MAY 1690", state="rejected: another Bento") + row(date="4th of August", state="rejected: that is Rosa Cotovia"))
        text = self.command(1, report, "--gedcom", self.tree)
        self.assertIn("Rejected: 3. Cannot be read: 1.", text)
        self.assertIn("- a.md, line 3: new Rosa Papoila, baptism 4 AUG 1647. The tree has it for @I1@ Rosa Papoila.\n- a.md, line 5: @I4@ Bento Cotovia, death 4 MAY 1690. The tree has only 1690.\n\n", text)
        self.assertIn("Correct them:\n- a.md, line 6", text)
        self.assertIn("\n\nRejected in the report, and not in the tree either: 1 fact. Nothing to do.\n", text)
        self.assertNotIn("In the tree already", text)
        self.assertNotIn("line 4", text)

    def test_the_lists_of_the_answer(self) -> None:
        self.file("reports/a.md", HEAD + row(fact="burial", date="4 APR 1702", state="entered 3 May") + row(state="rejected: another Rosa") + row(state="wait: second reader")
                  + row(fact="burial", date="5 APR 1702", state="wait: a hole") + row(fact="burial", date="6 APR 1702", state="rejected: another Rosa") + row(date="4/8/1647") + row(state="hm") + row(record="new"))
        self.file("reports/b.md", "Rosa was buried in 1702.")
        self.file("reports/c.md", ne.TABLE)
        text = self.command(1, str(self.folder / "reports"), "--gedcom", self.tree)
        for words in ("Facts: 8. In the tree: 1. Not in the tree, or different there: 1. Waiting: 2. Rejected: 2. Cannot be read: 2.",
                      "Enter these, or say why not:\n- a.md, line 3: @I1@ Rosa Papoila, burial 4 APR 1702. The tree has no date for it. The report says \"entered 3 May\".",
                      "take it out of the tree, or correct the report:\n- a.md, line 4", "but the tree has them already:\n- a.md, line 5",
                      "Waiting:\n- a.md, line 6: @I1@ Rosa Papoila, burial 5 APR 1702. The tree has no date for it. (State: wait: a hole)", "Correct them:\n- a.md, line 8",
                      "say something else:\n- a.md, line 9: @I1@ Rosa Papoila, baptism 4 AUG 1647. (State: hm)", "- a.md, line 10: new Rosa Papoila, baptism 4 AUG 1647 is @I1@.",
                      "nothing was compared: 1 report. b.md", "The table is empty: c.md."):
            self.assertIn(words, text)
        answer = json.loads(self.command(1, str(self.folder / "reports"), "--gedcom", self.tree, "--json"))
        self.assertEqual({key: len(value) for key, value in answer.items() if isinstance(value, list)},
                         {"without_table": 1, "empty_table": 1, "broken_reports": 0, "lines_in_the_tree": 0, "new_and_in_the_tree": 1, "does_not_fit": 0, "not_entered": 1, "disputed": 0, "unclear": 1, "unreadable": 1, "rejected_but_there": 1, "entered_too_early": 1, "waiting": 1, "rejected": 1, "not_compared": 0, "said_to_be_entered": 0})

    def test_reports_with_the_same_name_are_told_apart(self) -> None:
        for name in ("rosa", "tome"):
            self.file(f"reports/{name}/Findings.md", HEAD + row(fact="burial", date="4 APR 1702"))
        text = self.command(1, str(self.folder / "reports"), "--gedcom", self.tree)
        for name in ("rosa", "tome"):
            self.assertIn(f"- {Path(name, 'Findings.md')}, line 3", text)

    def test_what_the_reports_say_about_somebody(self) -> None:
        folder = Path(self.file("reports/a.md", HEAD + row() + row(record="@I2@", name="Tomé Melro") + row(record="new", name="Rosa Papoula") + row(record="new", name="Rosa"))).parent
        for people, lines in ((["@I1@"], [3]), (["Rosa Papoila @I1@"], [3, 5]), (["Rosa Papoila"], [3, 5]), (["Rosa"], []), (["Francisca Melro"], []), (["Tomé Melro", "I1"], [3, 4])):
            with self.subTest(people):
                self.assertEqual([one.line for one in ne.about([folder], people)], lines)

    def test_two_reports_that_disagree(self) -> None:
        """The first report proposes a fact, the second look rejects it. "Enter these" would be wrong then."""
        def answer(first: str, second: str, **cells: str) -> tuple[int, dict]:
            for name, state in (("first", first), ("second", second)):
                self.file(f"both/{name}.md", HEAD + row(state=state, **cells))
            found = ne.run(gm.parse_tree(TREE.encode()), [self.folder / "both"])
            return found["in_the_tree"], {name: [Path(one["report"]).name for one in found[name]] for name in ne.LISTS if found[name]}

        missing, both = {"fact": "burial", "date": "4 APR 1702"}, ["first.md", "second.md"]
        self.assertEqual(answer("enter", "rejected: another Rosa", **missing), (0, {"disputed": both}))
        self.assertEqual(answer("enter", "wait: a second look", **missing), (0, {"disputed": both}))
        self.assertEqual(answer("enter", "rejected: another Rosa"), (0, {"disputed": both}))
        self.assertEqual(answer("wait: a second look", "enter"), (2, {}))
        self.assertEqual(answer("wait: a second look", "wait: a third look", **missing), (0, {"waiting": both}))
        self.assertEqual(answer("enter", "rejected: her name was Tecla", fact="mother", date="Eva Pisco", record="@I1@"), (0, {"disputed": both}))
        text = self.command(1, str(self.folder / "both"), "--gedcom", self.tree)
        self.assertIn("Disputed: 2.", text)
        self.assertIn("settle it, and correct the older one:\n- first.md, line 3: @I1@ Rosa Papoila, mother Eva Pisco. The tree has no mother for this person. (State: enter)\n- second.md, line 3", text)

    def test_a_text_and_reports_together(self) -> None:
        folder = Path(self.file("reports/a.md", HEAD + row(fact="burial", date="4 APR 1702"))).parent
        found = ne.run(gm.parse_tree(TREE.encode()), [folder], HEAD + row())
        self.assertEqual((found["reports"], found["facts"], found["in_the_tree"], len(found["not_entered"])), (2, 2, 1, 1))
        self.assertEqual(ne.run(gm.parse_tree(TREE.encode()), [folder], "Rosa was buried in 1702.")["without_table"], ["The report"])

    def test_a_report_in_another_encoding_is_named(self) -> None:
        self.file("reports/a.md", HEAD + row())
        bad = Path(self.file("reports/b.md", ""))
        bad.write_bytes((HEAD + row(name="Graça", fact="burial")).encode("cp1252"))
        self.assertIn("Open it in an editor, save it as UTF-8", self.command(1, str(self.folder / "reports"), "--gedcom", self.tree))
        self.assertIn("Open it in an editor, save it as UTF-8", self.command(2, str(bad), "--gedcom", self.tree))

    def test_nothing_compared_is_no_good_answer(self) -> None:
        self.assertIn("Not compared: 2.", self.command(1, self.file("a.md", HEAD + 2 * row(fact="trade", date="baker")), "--gedcom", self.tree))

    def test_refusals_say_what_to_do(self) -> None:
        report = self.file("b.md", "Rosa was buried in 1702.")
        text = self.command(2, report, "--gedcom", self.tree)
        for words in ("b.md has no table with the columns Record, Fact and Date or name. Free text cannot be compared.", "| Record | Name | Fact | Date or name | Source | State |"):
            self.assertIn(words, text)
        for name, content in (("empty.ged", ""), ("login.ged", "<html><body>Sign in</body></html>"), ("report.ged", HEAD + row())):
            self.assertIn("No people were found in the tree", self.command(2, self.file("a.md", HEAD + row()), "--gedcom", self.file(name, content)))
        near = self.file("c.md", "# Rosa\n\n| Record | Fact | When |\n|---|---|---|\n| @I1@ | burial | 1702 |\n")
        self.assertIn("The table in line 3 has no column Date or name.", self.command(2, near, "--gedcom", self.tree))
        self.assertIn("Name the tree", self.command(2, report))
        self.assertIn("There is no vault folder", self.command(2, "--gedcom", self.tree, "--vault", str(self.folder / "none")))
        self.command(2, str(self.folder / "missing.md"), "--gedcom", self.tree)

    def test_the_printed_table_can_be_filled(self) -> None:
        report = self.file("a.md", "# Rosa\n\n" + self.command(0, "--table") + row())
        self.assertIn("In the tree: 1.", self.command(0, report, "--gedcom", self.tree))

    def test_the_answer_key_of_the_practice_case(self) -> None:
        """The page promises ten missing facts, one that waits and one that is rejected."""
        text = self.command(1, str(ROOT / "practice/ANSWER_KEY_4.md"), "--gedcom", str(ROOT / "practice/case_4/files/tree.ged"))
        self.assertIn("Facts: 12. In the tree: 0. Not in the tree, or different there: 10. Waiting: 1. Rejected: 1.\n", text)
        self.assertIn("mother Margarida Pinha. The tree has only a card without a name for this: @I6@ Unknown.", text)
        self.assertNotIn("possibly living", text)

    def test_the_sample_vault_shows_one_missing_and_one_waiting_fact(self) -> None:
        iv.initialize_vault(self.folder / "vault", demo=True)
        text = self.command(1, "--gedcom", str(self.folder / "vault" / "sample_tree.ged"), "--vault", str(self.folder / "vault"))
        self.assertIn("Facts: 3. In the tree: 1. Not in the tree, or different there: 1. Waiting: 1. Rejected: 0.", text)
        self.assertIn("@I2@ Maria Costa, death 3 APR 1860. The tree has no date for it.", text)


if __name__ == "__main__":
    unittest.main()
