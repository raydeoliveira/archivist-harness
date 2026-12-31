"""Tests for the lists of acts: one table for each register, with one line for each act. All people are invented."""
from contextlib import redirect_stderr, redirect_stdout
import csv
from datetime import date
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import acts  # noqa: E402
import acts_index as ai  # noqa: E402
import book_cards as bc  # noqa: E402
import gedcom_model as gm  # noqa: E402
import init_vault as iv  # noqa: E402
import vault_lookup as vl  # noqa: E402

BOOK = "CNT14/3/7"


def line(picture="12", side="left", act="1", day="3 MAY 1701", kind="baptism", person="Zita", father="Bras Melro", mother="Rosa Papoila", **more) -> str:
    """One line of a list. Whatever is not named here stays as in a normal baptism."""
    row = {"picture": picture, "side": side, "act": act, "date": day, "kind": kind, "person": person, "father": father, "mother": mother, "sure": "yes", "reader": "ana"}
    return "\t".join((row | more).get(name, "") for name in ai.COLUMNS)


class ListCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.vault = Path(folder.name) / "vault"
        iv.initialize_vault(self.vault)

    def acts(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = acts.main([*argv, "--vault", str(self.vault)])
        return code, out.getvalue()

    def list_of(self, *lines: str, book: str = BOOK, header: bool = True) -> Path:
        path = self.vault / "page_index" / ai.file_name(book)
        text = ai.HEADER.format(book=book) if header else ""
        path.write_text(text + "".join(one + "\n" for one in lines), encoding="utf-8")
        return path

    def check(self, *lines: str, code: int = 0) -> str:
        """The answer about a list with these lines. The number of the first line is always 11."""
        self.list_of(*lines)
        got, text = self.acts("check", BOOK)
        self.assertEqual(got, code, text)
        return text


class NewTests(ListCase):
    def test_new_makes_a_file_that_the_check_can_read(self) -> None:
        code, text = self.acts("new", BOOK)
        self.assertEqual(code, 0, text)
        self.assertIn("archivist acts check CNT14/3/7", text)
        path = self.vault / "page_index" / "CNT14_3_7.tsv"
        self.assertEqual(path.read_text(encoding="utf-8").splitlines()[-1].split("\t"), list(ai.COLUMNS))
        self.assertEqual(self.acts("check", BOOK), (0, "page_index/CNT14_3_7.tsv, CNT14/3/7: 0 acts on 0 pictures.\nNo act is listed yet.\n"))

    def test_a_second_list_of_the_same_book_is_refused_in_every_spelling(self) -> None:
        self.list_of(line())
        before = (self.vault / "page_index" / "CNT14_3_7.tsv").read_bytes()
        for code in (BOOK, "PT/AUC/PAR/CNT14/003/0007", "CNT14-3-7"):
            got, text = self.acts("new", code)
            self.assertEqual(got, 2, code)
            self.assertIn("This book has a list already", text)
            self.assertIn("with 1 act.", text)
        self.assertEqual((self.vault / "page_index" / "CNT14_3_7.tsv").read_bytes(), before)
        self.assertEqual(self.acts("new", "CNT14/3/8")[0], 0)

    def test_a_register_without_a_code_gets_a_list_by_its_words(self) -> None:
        self.assertEqual(self.acts("new", "Vila Nova óbitos 1700-1712")[0], 0)
        self.assertTrue((self.vault / "page_index" / "Vila_Nova_obitos_1700_1712.tsv").exists())
        self.assertEqual(self.acts("check", "Vila Nova óbitos")[0], 0)
        self.assertEqual(self.acts("new", "Vila Nova obitos 1700-1712")[0], 2)
        self.assertEqual(self.acts("new", "???")[0], 2)

    def test_an_empty_file_is_filled_and_notes_are_kept(self) -> None:
        path = self.list_of()
        for text, told, code in (("", "the file is empty. Make the list again with: archivist acts new CODE", 0), ("# my own notes\n", "Write it below the lines that begin with #", 2)):
            with self.subTest(told):
                path.write_text(text, encoding="utf-8")
                self.assertIn(told, self.acts("check", BOOK)[1])
                self.assertEqual(self.acts("new", BOOK)[0], code)
                self.assertEqual(path.read_text(encoding="utf-8"), text if code else ai.HEADER.format(book=BOOK))

    def test_without_a_vault_nothing_is_made(self) -> None:
        self.vault = self.vault.parent / "elsewhere"
        code, text = self.acts("new", BOOK)
        self.assertEqual(code, 2)
        self.assertIn("There is no vault folder", text)
        self.assertFalse(self.vault.exists())


class CheckTests(ListCase):
    def test_a_good_list_passes_and_counts(self) -> None:
        text = self.check(
            line("1-2", "", "", "", "no acts", "", "", "", sure=""),
            line("3", "left", "1"), line("3", "left", "2", "8 MAY 1701", person="Ivo", father="Thomé Lagarto", mother="Ma[ria]"),
            line("m0003", "right", "1", "MAY 1701", "casamento", "Rui Melro", "Ivo Melro", "", partner="Ana Cotovia", sure="no"),
            line("4", "", "1", "1701", "burial", "Rosa Papoila", "", "", partner="Bras Melro"),
        )
        self.assertIn("4 acts on 2 pictures, 1701 (2 baptisms, 1 wedding, 1 burial).", text)
        self.assertIn("Every line can be used.", text)
        self.assertNotIn("Pictures without any line", text)
        self.assertIn("archivist acts match --gedcom TREE", text)

    def test_a_list_with_mistakes_or_without_acts_is_not_ready_for_the_tree(self) -> None:
        self.assertNotIn("acts match", self.check(line(day="soon"), code=1))
        self.assertNotIn("acts match", self.check(line("1-2", "", "", "", "no acts", "", "", "", sure="")))

    def test_the_card_of_the_book_shows_all_pictures_without_a_line(self) -> None:
        self.assertIn("The list ends with picture 12. How many pictures has the book? Note it once: archivist book CNT14/3/7 --set pictures=NUMBER", self.check(line()))
        bc.change(self.vault, BOOK, [("pictures", "20")])
        text = self.check(line())
        self.assertIn("Pictures without any line (19 of 20): 1 to 11, 13 to 20.", text)
        self.assertNotIn("The list ends with", text)

    def test_acts_that_the_card_does_not_expect(self) -> None:
        bc.change(self.vault, BOOK, [("years", "1681-1717"), ("pictures", "20"), ("also", "burials 1650-1655")])
        self.assertNotIn("outside", self.check(line(), line(act="2", day="3 MAY 1652", person="Ivo")))
        text = self.check(line(day="3 MAY 1671"), line(act="2", day="4 MAY 1671", person="Ivo"), line(picture="21", day="5 MAY 1701", person="Rui"))
        self.assertIn("- Line 11: the dates in the lines 11 to 12 are outside the years of this book, 1681-1717 by its card. Misread, or is the card wrong?", text)
        self.assertIn("- Line 13: the picture is outside this book, which has the pictures 1-20 by its card. Is it the right book?", text)

    def test_each_mistake_is_named_with_its_line(self) -> None:
        for wrong, told in {
            line(day="31 FEB 1701"): "31 FEB 1701 does not exist in the calendar",
            line(day="soon"): "cannot be understood. Write it like 3 MAY 1701",
            line(day="3/5/1701"): "can be read in two ways",
            line(day="3 MAY 2701"): "cannot be right for a register",
            line(day="2? MAY 1701"): "has a figure that is only guessed. Write what is sure, MAY 1701 or 1701, and the guess into the remark",
            line(day="1701-05-2?"): "has a figure that is only guessed",
            line(day="170?"): "has a figure that is only guessed",
            line(side="up"): "Write left or right",
            line(act="top"): "Count the acts that begin on this side",
            line(picture="f. 12"): "Write the number in the name of the picture file",
            line(picture="12-15"): "Write one line for each act",
            line(person=""): "names nobody in the column person",
            line(kind="wedding", person="Rui Melro", father="", mother=""): "names nobody in the column partner",
            line(person="Zita, filha de Bras Melro"): "the column person holds more than a name",
            line(father="Bras Melro e sua molher Roza Papoila", mother=""): 'the column father says "his wife". She has her own column',
            line(mother="'sua m.er'"): 'the column mother says "his wife"',
            line(kind="party"): "the kind is not known. Write baptism, wedding",
            line(sure="maybe"): "the column sure must say yes or no",
            line(reader=""): "the column reader is empty",
            line() + "\t\tx": "has 17 columns",
            line().replace("\t", " "): "holds no tab",
            line().replace("\t3 MAY 1701", ""): "the word baptism stands in the column date instead of kind",
            line("13-14", kind="searched only for", person="", father="", mother=""): "without a name",
            line("14-13", kind="closed"): "written backwards",
        }.items():
            with self.subTest(told):
                text = self.check(wrong, code=1)
                self.assertIn("Wrong. Correct these lines", text)
                self.assertRegex(text, rf"- Line 11: .*{told.replace('.', '[.]')}")

    def test_a_note_behind_a_comma_is_no_mistake(self) -> None:
        for mother in ("Roza Papoila, sua segunda molher", "Roza Papoila (sua segunda molher)", "Roza da S.ua Melro", "Roza Sua Melro"):
            with self.subTest(mother):
                self.assertNotIn("Wrong", self.check(line(mother=mother)))

    def test_dates_that_say_less_are_no_mistake(self) -> None:
        for day in ("1701", "MAY 1701", "ABT 1701", "1701?", "3 de maio de 1701", "13/05/1701", "1701-05-03"):
            with self.subTest(day):
                self.assertNotIn("Wrong", self.check(line(day=day)))

    def test_what_needs_a_second_look_is_no_mistake(self) -> None:
        for lines, told in (
            ((line(day=""),), "Line 11: has no date"),
            ((line(act=""),), "Line 11: the column act is empty"),
            ((line(father="", mother=""),), "Line 11: this baptism names no parents"),
            ((line(), line(act="3", day="9 MAY 1701", person="Ivo")), "Line 12: picture 12, left has an act 3, but no act 2"),
            ((line(), line("13")), "Line 12: has the same day and the same names as line 11"),
            ((line(), line(day="8 MAY 1701", person="Ivo", reader="berta")), "Line 12: two readers do not agree on this act (date, person). Compare it with line 11"),
        ):
            with self.subTest(told):
                self.assertIn(told, self.check(*lines))
        quiet = self.check(line(father="", mother="", remark="foundling"), line(act="2", person="Ivo", father="Tome Lagarto"), line(reader="berta", person="Sita"))
        self.assertNotIn("Look at the page again", quiet)

    def test_the_same_place_twice_by_one_reader_is_a_mistake(self) -> None:
        text = self.check(line(), line(day="8 MAY 1701", person="Ivo", father="Tome Lagarto"), code=1)
        self.assertIn("Line 12: picture 12, left, act 1 stands in line 11 already", text)

    def test_two_children_of_one_act_have_its_number(self) -> None:
        self.assertIn("Every line can be used.", self.check(line(), line(person="Ivo"), line(act="2", day="8 MAY 1701", person="Ana", father="Tome Lagarto")))
        text = self.check(line(), line(person="Ivo", father="Tome Lagarto"), code=1)
        self.assertIn("Line 12: picture 12, left, act 1 stands in line 11 already", text)

    def test_two_readers_of_twins_are_compared_child_by_child(self) -> None:
        self.assertNotIn("do not agree", self.check(line(), line(person="Ivo"), line(reader="berta"), line(person="Ivo", reader="berta")))
        self.assertIn("Line 14: two readers do not agree on this act (person)", self.check(line(), line(person="Ivo"), line(reader="berta"), line(person="Rui", reader="berta")))

    def test_the_end_of_an_act_that_began_before_has_the_number_0(self) -> None:
        text = self.check(line("13", act="0"), line("13", act="1", day="8 MAY 1701", person="Ivo"))
        self.assertIn("Every line can be used.", text)
        found = ai.ActList(self.list_of(line("13", act="1", person="Ivo"), line("13", act="0"), line("13", act="")))
        self.assertEqual([act.where for act in sorted(found.acts, key=lambda act: act.order)], ["picture 13, left, an act that began before", "picture 13, left, act 1", "picture 13, left"])

    def test_one_wrong_year_gives_one_warning(self) -> None:
        days = ["3 MAY 1701", "9 JUN 1701", "7 JUL 1791", "4 AUG 1701", "1 SEP 1701"]
        text = self.check(*(line(str(12 + n), day=day, person=name) for n, (day, name) in enumerate(zip(days, ("Zita", "Ivo", "Rui", "Ana", "Ines")))))
        self.assertIn("Line 13: the date 7 JUL 1791 does not fit the baptisms next to it (9 JUN 1701 and 4 AUG 1701)", text)
        self.assertEqual(text.count("does not fit"), 1)

    def test_pages_bound_out_of_order_give_one_warning(self) -> None:
        days = [f"{day} {month} {year}" for year in (1701, 1702) for month in ("JAN", "APR", "AUG") for day in (3, 20)] + ["5 FEB 1690", "6 MAR 1690", "9 APR 1690"]
        text = self.check(*(line(str(12 + n), day=day, person=f"Ana {'I' * n}") for n, day in enumerate(days)))
        self.assertIn("Line 23: the 3 dates from here to line 25 (picture 26) do not fit the baptisms next to it (20 AUG 1702)", text)
        self.assertEqual(text.count("not fit"), 1)

    def test_a_late_entry_and_a_new_part_of_the_book_are_no_warning(self) -> None:
        text = self.check(
            line(day="3 MAY 1701"), line(act="2", day="28 APR 1701", person="Ivo"), line("13", day="9 JUN 1702", person="Rui"),
            line("14", day="2 FEB 1701", kind="burial", person="Ana Melro"),
        )
        self.assertNotIn("not fit", text)

    def test_pictures_without_a_line_are_counted_apart_from_those_nobody_can_read(self) -> None:
        text = self.check(
            line("3"), line("4", "", "", "", "not readable", "", "", "", sure=""), line("5-6", "", "", "", "closed", "", "", "", sure=""),
            line("8-9", "", "", "", "searched only for Ana Cotovia", "", "", "", sure=""), line("11", day="8 MAY 1701", person="Ivo"),
        )
        for told in ("Pictures without any line (4): 1 to 2, 7, 10.", "Not readable (1): 4.", "Closed (2): 5 to 6.", "Searched for one name only (2): 8 to 9."):
            self.assertIn(told, text)

    def test_a_list_without_the_line_of_columns_is_still_read(self) -> None:
        self.list_of(line(), header=False)
        code, text = self.acts("check", BOOK)
        self.assertEqual(code, 1)
        self.assertIn("Line 1: the line with the names of the columns is missing", text)
        self.assertIn("1 act on 1 picture", text)

    def test_other_columns_and_another_order_are_read_by_their_names(self) -> None:
        path = self.list_of()
        path.write_text("kind\tpicture\tperson\tfather\tcolour\nbaptism\t12\tZita\tBras Melro\tred\n", encoding="utf-8")
        found = ai.ActList(path)
        self.assertEqual((found.acts[0].picture, found.acts[0].names["father"]), (12, "Bras Melro"))
        self.assertIn("these columns are missing: side, act, date", found.wrong[0][1])

    def test_a_list_from_a_spreadsheet_is_read(self) -> None:
        path = self.list_of()
        path.write_bytes(("\ufeff" + ai.HEADER.format(book=BOOK) + line(person='"Zita ""a Moça"""') + "\n").replace("\n", "\r\n").encode("utf-8"))
        self.assertEqual([act.names["person"] for act in ai.ActList(path).acts], ['Zita "a Moça"'])

    def test_a_spreadsheet_may_put_the_lines_of_the_header_in_quotation_marks(self) -> None:
        rows = [one.split("\t") for one in (ai.HEADER.format(book="Vila Nova, óbitos") + line(remark='called "o Moço"')).split("\n")]
        for quotes in (csv.QUOTE_MINIMAL, csv.QUOTE_ALL):
            with self.subTest(quotes):
                path = self.list_of(book="Vila Nova, óbitos")
                with path.open("w", encoding="utf-8", newline="") as file:
                    csv.writer(file, delimiter="\t", quoting=quotes).writerows([*row, *[""] * (len(ai.COLUMNS) - len(row))] for row in rows)
                found = ai.ActList(path)
                self.assertEqual((found.book, found.wrong, [(act.line, act.remark) for act in found.acts]), ("Vila Nova, óbitos", [], [(11, 'called "o Moço"')]))
        path.write_text(path.read_text(encoding="utf-8").replace('"kind"', '"sort"'), encoding="utf-8")
        self.assertIn("the line with the names of the columns is missing", ai.ActList(path).wrong[0][1])

    def test_the_last_column_is_read_with_every_kind_of_line_end(self) -> None:
        path = self.list_of()
        for end in ("\n", "\r\n", "\r"):
            with self.subTest(end):
                path.write_bytes((ai.HEADER.format(book=BOOK) + line(remark="widow of Ivo") + "\n").replace("\n", end).encode("utf-8"))
                self.assertEqual(self.acts("check", BOOK)[0], 0)
                self.assertEqual([(act.line, act.remark) for act in ai.ActList(path).acts], [(11, "widow of Ivo")])
        path.write_bytes((ai.HEADER.format(book=BOOK).replace("\tremark\n", "\n") + line()).replace("\n", "\r\n").encode("utf-8"))
        self.assertIn("these columns are missing: remark", self.acts("check", BOOK)[1])

    def test_a_list_is_found_by_code_file_or_none_and_a_wrong_name_is_no_empty_answer(self) -> None:
        path = self.list_of(line())
        for wanted in ([], ["CNT14/003/0007"], ["CNT14_3_7.tsv"], ["page_index/CNT14_3_7.tsv"], [str(path)]):
            self.assertIn("1 act on 1 picture", self.acts("check", *wanted)[1], wanted)
        for wanted in ("CNT14/3/8", "nothing.tsv"):
            code, text = self.acts("check", wanted)
            self.assertEqual(code, 2)
            self.assertIn("There is no list of acts for", text)

    def test_json_and_the_limit(self) -> None:
        self.list_of(*(line(str(n), day="31 FEB 1701") for n in range(1, 31)))
        code, text = self.acts("check", BOOK, "--json")
        found = json.loads(text)[0]
        self.assertEqual((code, found["acts"], len(found["wrong"]), found["without_a_line"]), (1, 30, 30, []))
        self.assertIn("... and 10 more. Add --limit 0 to see all.", self.acts("check", BOOK)[1])
        self.assertNotIn("more. Add", self.acts("check", BOOK, "--limit", "0")[1])


class ActTests(ListCase):
    def one(self, *lines: str) -> ai.ActList:
        return ai.ActList(self.list_of(*lines), "page_index/list.tsv")

    def test_an_act_is_shown_with_its_people_and_its_place(self) -> None:
        found = self.one(line(), line("13", "", "", "1750", "wedding", "Rui", partner="Ana Cotovia", partner_mother="Ines", sure="no"), line("14", kind="birth"))
        self.assertEqual(found.shown(found.acts[0]), "picture 12, left, act 1: baptism of Zita (parents: Bras Melro and Rosa Papoila), 3 MAY 1701 (page_index/list.tsv:11)")
        self.assertEqual(
            found.shown(found.acts[1]),
            "picture 13: wedding of Rui (parents: Bras Melro and Rosa Papoila) and Ana Cotovia (parents: Ines), 1750, not sure (page_index/list.tsv:12)",
        )
        self.assertIn("birth of Zita", found.acts[2].shown())

    def test_a_name_is_compared_without_the_marks_of_the_reader(self) -> None:
        for raw, name in (
            ("Ma[no]el Papoila", "Manoel Papoila"), ("Manoel [?] Papoila", "Manoel Papoila"), ("Mano[el?] Papoi[la]", "Manoel Papoila"),
            ("Mano[el ?] Papoila [ ? ]", "Manoel Papoila"), ("Mano-el Papoi|la", "Manoel Papoila"),
            ("Manoel Pap[..]la", "Manoel"), ("Manoel [...] Papoila", "Manoel Papoila"), ("outro Manoel Papoila", "Manoel Papoila"),
            ("Manoel Papoila, ferreiro, do Moinho", "Manoel Papoila"), ("Manoel Papoila; ja defunto", "Manoel Papoila"),
            ("Manoel Papoila e sua molher Ana Melro", "Manoel Papoila"), ("sua primeira m.er Ana Melro", "Ana Melro"),
        ):
            with self.subTest(raw=raw):
                self.assertEqual(ai.written(raw), gm.name_key(name))

    def test_a_first_word_with_a_gap_is_no_first_name(self) -> None:
        for raw in ("[..] Papoila", "[...]el Papoila", "Ma.. Papoila"):
            self.assertEqual((ai.written(raw).first, ai.written(raw).rest), ("", ("papoila",)), raw)
        for raw in ("[..]", "huma crianca", "outra", "sua molher"):
            self.assertFalse(ai.written(raw).usable, raw)

    def test_the_remark_names_the_dead_husband_or_wife(self) -> None:
        for remark, late in (
            ("widower of Ines Ventoinha", [("person", "Ines Ventoinha")]),
            ("viuvo que ficou de Ines da Ventoinha; ella viuva de Bras Melro", [("person", "Ines da Ventoinha"), ("partner", "Bras Melro")]),
            ("his first wife: Ines Ventoinha", [("person", "Ines Ventoinha")]), ("late husband Bras Melro", [("partner", "Bras Melro")]),
            ("widow (of the smith), witness Bras Melro", []), ("witnesses Bras Melro and Ines Ventoinha", []), ("widower", []),
        ):
            with self.subTest(remark=remark):
                found = self.one(line(kind="wedding", person="Rui Cotovia", partner="Ana Pisco", father="", mother="", remark=remark))
                self.assertEqual(found.acts[0].late, late)

    def test_names_of_the_last_110_years_stay_out(self) -> None:
        year = date.today().year
        found = self.one(line(day=str(year - 60)), line("13", day=str(year - 130)), line("14", day=""))
        self.assertEqual([found.recent(act) for act in found.acts], [True, False, True])
        self.assertNotIn("Zita", found.shown(found.acts[0]) + found.shown(found.acts[2]))
        self.assertIn("names hidden", found.shown(found.acts[0]))
        old = self.one(line(), line("14", day=""))
        self.assertFalse(old.recent(old.acts[1]), "an act without a date is as young as the youngest of its book")


class LookupTests(ListCase):
    def test_acts_do_not_stand_among_the_notes(self) -> None:
        """Else `before search` would print each line of the list as a note to read first."""
        self.list_of(line())
        self.assertEqual(vl.VaultFiles(self.vault).mentions(lambda text: "Papoila" in text).entries, [])

    def test_one_book_is_not_its_series(self) -> None:
        for a, b, same in (
            ("CNT14/3/7", "PT/AUC/PAR/CNT14/003/0007", True), ("CNT14/3/7", "CNT14/3/8", False), ("CNT14/3", "CNT14/3/7", False),
            ("Vila Nova, óbitos", "vila nova obitos", True), ("Vila Nova", "Vila Nova obitos", False), ("CNT14/3", "Vila Nova", False),
            ("Vila Nova, livro 3, 1700-1712", "1700-1712 Vila Nova livro 03", True), ("CNT14", "PT/AUC/PAR/CNT14", True), ("CNT14, baptisms", "CNT14, marriages", False),
            ("ГАСО Ф. 6 Оп. 2 Д. 2", "ГАСО, ф. 6, оп. 2, д. 2", True), ("ГАСО Ф. 6 Оп. 2 Д. 2", "ГАСО Ф. 6 Оп. 2 Д. 6", False), ("F. 6 Op. 2 D. 12", "F. 6 Op. 12 D. 2", False),
            ("AD69 4E 1234", "AD69/4E1234", True), ("AD69 4E 1234", "AD69 4E 5678", False), ("AD59 5 Mi 12 R 3", "AD59 5 Mi 012 R 003", True), ("AD59 5 Mi 12 R 3", "AD59 5 Mi 12 R 4", False),
        ):
            self.assertIs(vl.same_book(a, b), same, (a, b))
            self.assertIs(vl.same_book(b, a), same, (b, a))

    def test_two_books_of_one_archive_get_two_lists(self) -> None:
        for one, other in (("AD69 4E 1234", "AD69 4E 5678"), ("GASO F. 6 Op. 2 D. 12", "GASO F. 6 Op. 12 D. 2"), ("CNT14, baptisms", "CNT14, marriages")):
            self.assertEqual([self.acts("new", book)[0] for book in (one, other, one)], [0, 0, 2], one)
        self.assertEqual(ai.file_name("PT/AUC/PAR/CNT14/3/7, baptisms"), "CNT14_3_7.tsv")

    def test_the_code_of_a_series_finds_the_lists_of_its_books(self) -> None:
        for book in ("CNT14/3/7", "CNT14/3/8", "CNT14/4/1"):
            self.list_of(line(), book=book)
        self.assertEqual([found.book for found in ai.lists_for(self.vault, "CNT14/3")], ["CNT14/3/7", "CNT14/3/8"])


if __name__ == "__main__":
    unittest.main()
