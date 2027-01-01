"""Tests for what `before search` and `before read` know about a book. All people and shelf codes are invented."""
from datetime import date
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import acts_index as ai  # noqa: E402
import book_cards as bc  # noqa: E402
import harness_io as hio  # noqa: E402
import printed_commands as pc  # noqa: E402
from test_acts import line  # noqa: E402
from test_preflight import GateCase, png  # noqa: E402

BOOK = "CNT14/3/7"


class HintCase(GateCase):
    def list_of(self, *lines: str, book: str = BOOK) -> None:
        """A list of acts in the vault. Its first line has the number 11."""
        path = self.vault / "page_index" / ai.file_name(book)
        path.write_text(ai.HEADER.format(book=book) + "".join(one + "\n" for one in lines), encoding="utf-8")

    def save(self, name: str, content: bytes = png(2000, 3000), folder: Path | None = None) -> Path:
        path = (folder or self.vault) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def card(self, *values: str, book: str = BOOK) -> None:
        bc.change(self.vault, book, [tuple(value.split("=", 1)) for value in values])

    def search(self, *people: str, years: str = "1700-1710", register: str = BOOK, expected: str = "GO") -> str:
        return self.told(self.before("search", expected, register=register, years=years, person=list(people)))

    def read(self, page: str, register: str = BOOK) -> str:
        return self.told(self.before("read", "GO", image=str(self.file("page.png", png(2000, 3000))), page=page, register=register))

    def told(self, result: dict) -> str:
        """The notes as text. Every command in them must work as it is printed."""
        notes = [reason["text"] for reason in result["reasons"]]
        for note in notes:
            if found := re.search(r"archivist [a-z-]+ .*$", note):
                self.assertEqual(pc.problem_with(found[0]), "", note)
                self.assertIn(f"--vault {hio.quoted(str(self.vault))}", found[0])
        return "\n".join(notes)


class ActsBeforeSearchTests(HintCase):
    def test_an_act_is_found_in_every_spelling_and_the_list_is_called_no_proof(self) -> None:
        self.list_of(line(person="Zita", father="Thomé Papoyla", mother="M.ª Cotovia"), line(act="2", person="Ivo", father="Tome Lagarto", mother="Ines"))
        for person in ("Tomé Papoila", "Maria Cotovia", "Zita Papoila", "Zita Cotovia"):
            text = self.search(person)
            self.assertIn("In the list of acts: picture 12, left, act 1: baptism of Zita", text, person)
            self.assertIn("(page_index/CNT14_3_7.tsv:11)", text)
            self.assertNotIn("Lagarto", text)
            self.assertIn("it is no proof: open the page", text)
            self.assertIn("--register CNT14/3/7 --page m0012 --image FILE", text)

    def test_a_short_form_with_two_meanings_is_found_under_both(self) -> None:
        self.list_of(line(person="Zita", father="D.o Melro", mother="L.ca Papoila"))
        for person in ("Diogo Melro", "Domingos Melro", "Lourença Papoila", "Luzia Papoila"):
            self.assertIn("In the list of acts: picture 12, left, act 1: baptism of Zita (parents: D.o Melro and L.ca Papoila)", self.search(person), person)
        for person in ("Duarte Melro", "Luísa Papoila", "Domingos Cotovia"):
            self.assertNotIn("In the list of acts", self.search(person), person)

    def test_the_answer_says_which_short_form_was_read_otherwise(self) -> None:
        self.list_of(line(person="Zita", father="D.o Melro", mother="L.ca Papoila"))
        he, she, compare = '"D.o" can be Domingos', '"L.ca" can be Luzia', "Compare it with sure words of the same hand."
        for people, told in ((["Domingos Melro"], f"{he}. {compare}"), (["Luzia Papoila"], f"{she}. {compare}"), (["Domingos Melro", "Luzia Papoila"], f"{he} and {she}. {compare}"),
                             (["Domingos Melro", "Lourença Papoila"], f"{he}. {compare}"), (["Diogo Melro"], ""), (["Lourença Papoila", "Diogo Melro"], "")):
            with self.subTest(people=people):
                (found,) = [text for text in self.search(*people).splitlines() if "In the list of acts" in text]
                self.assertTrue(found.endswith(f"(page_index/CNT14_3_7.tsv:11). {told}".rstrip()), found)

    def test_another_surname_is_somebody_else(self) -> None:
        self.list_of(line())
        text = self.search("Zita Ventoinha")
        self.assertNotIn("In the list of acts", text)
        self.assertNotIn("Read that page first", text)

    def test_a_couple_is_found_when_the_surnames_differ(self) -> None:
        """Women in particular stand with another surname in each act."""
        self.list_of(line(), line(act="2", person="Ivo", father="Bras Lagarto", mother="Ines"))
        text = self.search("Bras Ventoinha", "Rosa Cotovia")
        self.assertIn("act 1: baptism of Zita", text)
        self.assertNotIn("act 2", text)

    def test_a_name_in_the_remark_is_found_too(self) -> None:
        """When a widower marries again, the list has the dead wife in the remark."""
        wedding = line("41", day="9 NOV 1714", kind="wedding", person="Ivo Lagarto", partner="Ana Melro", father="", mother="", remark="widower of Joanna Papoyla")
        godmothers = [line(str(n), day="3 MAY 1702", father="Rui Pisco", mother="Ines Cotovia", remark="godmother Joana Papoila") for n in range(21, 25)]
        self.list_of(line(), *godmothers, wedding)
        text = self.search("Joana Papoila @I1@")
        self.assertIn('Named in the remark "widower of Joanna Papoyla": picture 41, left, act 1: wedding of Ivo Lagarto and Ana Melro, 9 NOV 1714 (page_index/CNT14_3_7.tsv:16).', text)
        self.assertEqual(text.count('Named in the remark "godmother Joana Papoila"'), 2)
        self.assertIn("... and 2 more remarks with these names: pictures 23 to 24.", text)
        self.assertNotIn("Named in the remark", self.search("Zita Lagarto"))

    def test_a_first_name_alone_is_only_counted(self) -> None:
        self.list_of(line(mother="Rosa"), line("14", day="9 MAY 1701", person="Ivo", father="Rui Lagarto", mother="Rosa"), line("15", day="9 MAY 1741", mother="Rosa"))
        text = self.search("Rosa Ventoinha")
        self.assertIn("A first name fits, without a surname, in 2 acts of page_index/CNT14_3_7.tsv: pictures 12, 14.", text)
        self.assertNotIn("In the list of acts:", text)

    def test_the_years_asked_for_come_first_and_others_are_marked(self) -> None:
        self.list_of(line(day="3 MAY 1741"), line("13", day="1 MAY 1705", person="Ivo"))
        first, second = [part for part in self.search("Rosa Papoila").splitlines() if part.startswith("In the list of acts")]
        self.assertIn("baptism of Ivo", first)
        self.assertTrue(second.startswith("In the list of acts, outside your years: picture 12"), second)
        self.assertNotIn("Read that page first", self.search("Rosa Papoila", years="1610-1620"))

    def test_the_covered_and_the_open_pages_are_named(self) -> None:
        self.list_of(line("3"), line("4", day="1 MAY 1711", person="Ivo"), line("6-7", "", "", "", "searched only for Ana Melro", "", "", "", sure=""))
        text = self.search("Luis Ventoinha")
        for told in (
            "covers pictures 3 to 4 of CNT14/3/7, with 2 acts", "Acts of 1700 to 1710 stand on picture 3", "Nobody has listed pictures 1 to 2, 5",
            "Pictures 6 to 7 were searched only for Ana Melro", "The list ends with picture 7", "is not missing in the book",
        ):
            self.assertIn(told, text)

    def test_names_that_nobody_could_read_are_the_first_place_to_look(self) -> None:
        self.list_of(line(), line("20", day="8 MAY 1702", person="[..]", father="Rui Mel[..]", mother=""), line("30", day="8 MAY 1741", person="[..]"))
        self.assertIn("in 1 act of your years a name could not be read or is not sure: picture 20. Look there first.", self.search("Luis Ventoinha"))
        self.assertNotIn("could not be read", self.search("Rosa Papoila"))

    def test_without_a_list_the_gate_offers_to_begin_one(self) -> None:
        text = self.search("Rosa Papoila")
        self.assertIn("Nobody has listed the acts of this book yet", text)
        self.assertIn("archivist acts new CNT14/3/7", text)
        self.list_of(book=BOOK)
        self.assertIn("page_index/CNT14_3_7.tsv is still empty", self.search("Rosa Papoila"))

    def test_names_of_the_last_110_years_stay_out(self) -> None:
        year = date.today().year - 60
        self.list_of(line(day=str(year)), line("14", "", "", "", "searched only for Ana Melro", "", "", "", sure=""))
        text = self.search("Rosa Papoila", years=f"{year}-{year}")
        self.assertIn("picture 12, left, act 1: baptism of the last 110 years, names hidden", text)
        self.assertIn("Picture 14 was searched only for one person (name hidden).", text)
        self.assertNotRegex(text + self.read("m0014"), "Zita|Ana Melro")

    def test_the_acts_are_shown_also_when_the_search_must_stop(self) -> None:
        self.list_of(line())
        with (self.vault / "Negative_Searches.md").open("a", encoding="utf-8") as log:
            log.write("| 2026-12-01 | CNT14/3/7 | 1700-1710, pictures 1-64 | full size | not found, for Rosa Papoila | |\n")
        self.assertIn("In the list of acts: picture 12", self.search("Rosa Papoila", expected="STOP"))

    def test_a_long_list_of_hits_is_cut_and_the_rest_is_counted(self) -> None:
        self.list_of(*(line(str(n), day=f"{n} MAY 1701", person=f"Ana {'I' * n}") for n in range(1, 11)))
        text = self.search("Rosa Papoila")
        self.assertEqual(text.count("In the list of acts: "), 6)
        self.assertIn("... and 4 more acts with these names: pictures 7 to 10.", text)


class CardsBeforeSearchTests(HintCase):
    def test_what_the_card_knows_is_told(self) -> None:
        self.card("years=1681-1717", "lost=1690-1692,1702-1703", "also=burials 1661-1669 on pictures 151-170", "index=https://example.org/a")
        text = self.search("Zita Papoila")
        self.assertIn("CNT14/3/7 has lost these years: 1702-1703. An act of that time is not in it.", text)
        self.assertIn("CNT14/3/7 also holds: burials 1661-1669 on pictures 151-170.", text)
        self.assertIn("Search it first: it is a second reader. It has gaps, and the page decides. https://example.org/a", text)
        self.assertNotIn("Is it the right book?", text)
        self.assertNotIn("has no card yet", text)

    def test_years_outside_the_book(self) -> None:
        self.card("years=1681-1717")
        self.assertIn("CNT14/3/7 covers 1681 to 1717, by its card. You ask for 1720 to 1730. Is it the right book?", self.search("Zita Papoila", years="1720-1730"))
        self.card("also=baptisms 1718-1725")
        self.assertNotIn("Is it the right book?", self.search("Zita Papoila", years="1720-1730"))

    def test_an_act_can_hide_in_another_book_of_the_parish(self) -> None:
        self.card("years=1681-1717")
        self.card("also=baptisms 1699-1702 on pictures 1-9", "also=burials 1650", book="CNT14/9/1")
        self.card("also=baptisms 1699-1702 on pictures 1-9", book="CNT15/9/1")
        text = self.search("Zita Papoila")
        self.assertIn("Another book of this parish, CNT14/9/1, also holds: baptisms 1699-1702 on pictures 1-9.", text)
        self.assertNotIn("1650", text)
        self.assertNotIn("CNT15", text)

    def test_the_code_of_a_series(self) -> None:
        self.card("years=1681-1699", "also=leaves of 1640")
        self.card("years=1700-1715", "also=people confirmed in 1703", book="CNT14/3/8")
        text = self.search("Zita Papoila", register="CNT14/3")
        self.assertIn("CNT14/3/8 also holds: people confirmed in 1703.", text)
        self.assertNotIn("CNT14/3/7", text)
        self.assertIn("No book of CNT14/3 with a card covers 1800 to 1810: CNT14/3/7 (1681-1699), CNT14/3/8 (1700-1715).", self.search("Zita Papoila", register="CNT14/3", years="1800-1810"))

    def test_without_a_card_the_gate_offers_to_begin_one(self) -> None:
        self.assertIn(f"archivist book CNT14/3/7 --set years=FIRST-LAST pictures=NUMBER --vault {hio.quoted(str(self.vault))}", self.search("Zita Papoila"))

    def test_a_damaged_file_is_named_and_stops_nobody(self) -> None:
        (self.vault / "books.json").write_text("{\"books\": [{\"code\": \"CNT14/3/7\", \"years\": \"long ago\"}]}", encoding="utf-8")
        self.assertIn("The cards of the books cannot be used. The card of CNT14/3/7 in books.json holds a wrong value.", self.search("Zita Papoila"))
        self.assertIn("The cards of the books cannot be used.", self.read("m0012"))

    def test_the_number_of_pictures_shows_what_nobody_has_listed(self) -> None:
        self.list_of(line())
        self.card("pictures=20")
        text = self.search("Zita Papoila")
        self.assertIn("Nobody has listed pictures 1 to 11, 13 to 20.", text)
        self.assertNotIn("The list ends with", text)


class CardsBeforeReadTests(HintCase):
    PAIRS = "pair=12:4r,86:41r,174:85r"

    def test_picture_and_leaf_are_worked_out_as_a_hint(self) -> None:
        self.card(self.PAIRS)
        self.assertIn("Picture 100 should show leaf 48r. That is worked out from 3 pairs of picture and leaf. It is only a hint: read the number in the corner.", self.read("m0100"))
        self.assertIn("Leaf 48r should be on picture 100.", self.read("f. 48r"))

    def test_a_leaf_number_that_was_taken_for_the_picture_number(self) -> None:
        self.card(self.PAIRS)
        wrong = self.save("CNT14_3_7_m0048.png")
        for page, image in (("m0048, f. 48r", None), ("f. 48r", wrong)):
            text = self.told(self.before("read", "GO", image=str(image or self.file("page.png", png(2000, 3000))), page=page, register=BOOK))
            self.assertIn("Leaf 48r and picture 48 do not fit together in this book. Leaf 48r should be on picture 100.", text, page)
        self.assertNotIn("do not fit together", self.read("m0101, f. 48r"))

    def test_a_picture_that_the_book_does_not_have(self) -> None:
        self.card("pictures=310")
        self.assertIn("CNT14/3/7 has the pictures 1-310, by its card, and yours is picture 399. Is it the right book?", self.read("m0399"))
        self.assertNotIn("right book", self.read("m0310"))

    def test_while_pairs_are_missing_the_gate_asks_for_one(self) -> None:
        self.assertIn("archivist book CNT14/3/7 --set pair=12:LEAF", self.read("m0012"))
        self.card("pair=12:4r,86:41r")
        self.assertIn("archivist book CNT14/3/7 --set pair=100:48r", self.read("m0100, f. 48r"))
        self.assertNotIn("--set pair", self.read("f. 48r"))
        self.card("pair=174:85r")
        self.assertNotIn("--set pair", self.read("m0100"))


class PicturesBeforeSearchTests(HintCase):
    def test_saved_pictures_are_counted_by_number(self) -> None:
        for number in (1, 2, 3, 7):
            self.save(f"primaries/CNT14_3_7_m{number:04d}.png")
        text = self.search("Zita Papoila")
        self.assertIn("already saved: 4 (pictures 1 to 3, 7), for example", text)
        self.assertIn(f"archivist held --vault {hio.quoted(str(self.vault))} CNT14/3/7", text)

    def test_no_saved_picture_is_no_proof_that_the_page_is_missing(self) -> None:
        text = self.search("Zita Papoila")
        self.assertIn(f"No picture of this register is saved under its name in {self.vault}. Before you write that a page is missing", text)
        self.assertIn("--also FOLDER", text)
        self.assertNotIn("already saved", text)

    def test_the_folders_of_the_list_are_searched_and_a_missing_one_is_named(self) -> None:
        self.save("CNT14_3_7_m0012.png", folder=self.dir / "scans")
        (self.vault / "picture_folders.txt").write_text(f"{self.dir / 'scans'}\n{self.dir / 'disk'}\n", encoding="utf-8")
        text = self.search("Zita Papoila")
        self.assertIn("already saved: 1 (picture 12)", text)
        self.assertIn(f"Not read, so pictures may be there: {self.dir / 'disk'} (not there, or not readable).", text)

    def test_a_series_names_its_books(self) -> None:
        self.save("CNT14_3_7_m0001.png")
        self.save("CNT14_3_8_m0001.png")
        self.assertIn("Pictures of 2 books of CNT14 are already saved, for example of CNT14/3/7. See which ones", self.search("Zita Papoila", register="CNT14"))

    def test_a_name_that_no_file_can_carry(self) -> None:
        self.assertNotIn("saved", self.search("Zita Papoila", register="book 3"))


class PicturesBeforeReadTests(HintCase):
    def before_reading(self, image: Path, page: str = "m0012", register: str = BOOK) -> str:
        return self.told(self.before("read", "GO", image=str(image), page=page, register=register))

    def test_the_largest_file_is_the_one_to_read(self) -> None:
        small = self.save("CNT14_3_7_m0012.png")
        self.assertNotIn("larger", self.before_reading(small))
        large = self.save("best/CNT14_3_7_m0012.png", png(4000, 6000, "x" * 200))
        self.assertIn(f"A larger file of this page is saved: {large} (229 bytes). Yours has 29 bytes.", self.before_reading(small))
        self.assertNotIn("larger", self.before_reading(large))

    def test_a_larger_file_of_another_book_is_no_better_one(self) -> None:
        small = self.save("CNT14_3_7_m0012.png")
        self.save("CNT14_3_8_m0012.png", png(4000, 6000, "x" * 200))
        self.assertNotIn("larger", self.before_reading(small, register="CNT14"))

    def test_a_crop_is_smaller_and_that_is_right(self) -> None:
        self.save("CNT14_3_7_m0012.png", png(4000, 6000, "x" * 200))
        self.assertNotIn("larger", self.before_reading(self.save("crops/CNT14_3_7_m0012_line3.png")))

    def test_the_name_of_the_file_and_the_page_must_agree(self) -> None:
        picture = self.save("CNT14_3_7_m0013.png")
        self.assertIn("The name of your file says picture 13, and you say picture 12.", self.before_reading(picture))
        for page in ("m0013", "f. 24r"):
            self.assertNotIn("Which one is right?", self.before_reading(picture, page))

    def test_the_name_of_the_file_and_the_book_must_agree(self) -> None:
        picture = self.save("CNT14_3_8_m0012.png")
        self.assertIn("gives another book than CNT14/3/7: vault/CNT14_3_8_m0012.png.", self.before_reading(picture))
        for register in ("CNT14/3/8", "CNT14/3", "Sample Parish"):
            self.assertNotIn("another book", self.before_reading(picture, register=register))

    def test_the_same_picture_under_another_number(self) -> None:
        twin, loose = self.save("CNT14_3_7_m0013.png"), self.save("page.png", folder=self.dir)
        self.assertIn(f"The same picture is saved as {twin}, and that name says picture 13. Which page is it?", self.before_reading(loose))
        self.assertNotIn("The same picture", self.before_reading(loose, "m0013"))


class ActsBeforeReadTests(HintCase):
    def test_a_listed_page_is_named_without_its_names(self) -> None:
        """Whoever sees the first reading cannot give an independent second one."""
        self.list_of(line(), line(act="2", person="Ivo"))
        for register in (BOOK, "PT/AUC/PAR/CNT14/003/0007"):
            text = self.read("m0012", register)
            self.assertIn("Picture 12 is in the list of acts already: 2 acts, page_index/CNT14_3_7.tsv, lines 11 to 12.", text)
            self.assertIn("before you open the list", text)
            self.assertNotIn("Zita", text)
            self.assertNotIn("Nobody has listed", text)

    def test_a_page_that_nobody_has_listed_is_an_offer(self) -> None:
        self.list_of(line(), line("14", "", "", "", "searched only for Ana Melro", "", "", "", sure=""))
        for page in ("m0013", "m0014"):
            text = self.read(page)
            self.assertIn(f"Nobody has listed the acts of picture {int(page[1:])}", text)
            self.assertIn("archivist acts check CNT14/3/7", text)
        self.assertIn("Picture 14 was searched only for Ana Melro by ana", text)

    def test_what_others_found_on_the_page_is_told(self) -> None:
        self.list_of(line("13", "", "", "", "not readable", "", "", "", sure=""), line("1", "", "", "", "no acts", "", "", "", sure=""))
        self.assertIn("Picture 13 was noted as \"not readable\" by ana (page_index/CNT14_3_7.tsv:11).", self.read("m0013"))
        self.assertNotIn("Nobody has listed", self.read("m0001"))

    def test_without_a_list_and_with_several(self) -> None:
        self.assertIn("archivist acts new CNT14/3/7", self.read("m0012"))
        for book in ("CNT14/3/7", "CNT14/3/8"):
            self.list_of(line(), book=book)
        self.assertIn("CNT14/3 fits several lists of acts: CNT14/3/7, CNT14/3/8", self.read("m0012", "CNT14/3"))
        self.assertIn("Picture 12 is in the list", self.read("m0012", "CNT14/3/8"))

    def test_a_leaf_number_is_no_picture_number(self) -> None:
        self.list_of(line())
        self.assertNotIn("Picture 12", self.read("f. 12r"))


if __name__ == "__main__":
    unittest.main()
