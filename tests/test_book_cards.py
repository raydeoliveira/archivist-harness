"""Tests for `archivist book`: the card of a register. All registers, films and numbers are invented."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import book_cards as bc  # noqa: E402
import init_vault as iv  # noqa: E402
import printed_commands as pc  # noqa: E402

BOOK = "CNT14/3/7"
SINGLE = "pair=12:4r,86:41r,174:85r"  # one page on each picture
DOUBLE = "pair=12:11r,20:19r,30:29r"  # 10v and 11r on one picture


class CardCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.vault = Path(folder.name) / "vault"
        iv.initialize_vault(self.vault, demo=False)

    def book(self, *argv: str, code: int = 0) -> str:
        """The answer. Every command in it must work as it is printed."""
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            found = bc.main(["--vault", str(self.vault), *argv])
        text = out.getvalue() + err.getvalue()
        self.assertEqual(found, code, text)
        for command in re.findall(r"archivist [a-z-]+ .*$", text, re.MULTILINE) if "--json" not in argv else ():
            self.assertEqual(pc.problem_with(command), "", command)
        return text

    def where(self, page: str, *values: str, code: int = 0) -> str:
        self.book(BOOK, "--set", "pair=", *values)
        return self.book(BOOK, page, code=code).splitlines()[0]


class CardTests(CardCase):
    def test_a_card_is_made_shown_and_found_in_every_spelling(self) -> None:
        self.assertIn("has no card yet. Note what you know: archivist book CNT14/3/7 --set years=FIRST-LAST pictures=NUMBER", self.book(BOOK, code=1))
        self.book(BOOK, "--set", "years=1681-1717", "--set", "pictures=310", "film=007891234 + 118", "index=https://example.org/a")
        for code in (BOOK, "PT/AUC/PAR/CNT14/003/0007", "CNT14-3-7"):
            text = self.book(code)
            for line in ("- Years: 1681-1717", "- Pictures: 1-310", "- Film: 7891234+118", "- Index: https://example.org/a"):
                self.assertIn(line, text, code)
        self.assertIn("has no card yet", self.book("CNT14/3/8", code=1))
        self.assertEqual(len(json.loads((self.vault / "books.json").read_text(encoding="utf-8"))["books"]), 1)

    def test_the_card_of_another_book_is_never_changed(self) -> None:
        for one, other in (("AD69 4E 1234", "AD69 4E 5678"), ("ГАСО Ф. 6 Оп. 2 Д. 2", "ГАСО Ф. 6 Оп. 2 Д. 6")):
            self.book(one, "--set", "years=1700-1750")
            self.book(other, "--set", "years=1800-1850")
            self.assertIn("- Years: 1700-1750", self.book(one))
            self.assertIn("- Years: 1800-1850", self.book(other.upper()))

    def test_all_cards(self) -> None:
        self.assertIn("No book has a card yet.", self.book(code=1))
        self.book(BOOK, "--set", "years=1681-1717")
        self.book("Sample Parish, marriages", "--set", "pictures=64")
        text = self.book()
        self.assertIn("2 books have a card:", text)
        self.assertIn("- CNT14/3/7: 1681-1717, number of pictures not noted, 0 pairs", text)
        self.assertIn("- Sample Parish, marriages: years not noted, 64 pictures, 0 pairs", text)

    def test_one_value_is_replaced_and_others_are_added(self) -> None:
        self.book(BOOK, "--set", "years=1681-1717", "lost=1690-1692, 1700", "pair=174:86v", "film=7891234", "also=baptisms 1661-1669")
        text = self.book(BOOK, "--set", "years=1682-1717", "lost=1688", "pair=12:4r", "pair=174:85r", "film=7891234+118", "also=baptisms 1661-1669")
        for line in ("- Years: 1682-1717", "- Lost years: 1688, 1690-1692, 1700", "- Pairs of picture and leaf: 12:4r, 174:85r. 1 more", "- Film: 7891234+118\n"):
            self.assertIn(line, text)
        self.assertEqual(text.count("baptisms 1661-1669"), 1)

    def test_an_empty_value_clears_a_field(self) -> None:
        self.book(BOOK, "--set", "years=1681-1717", SINGLE)
        text = self.book(BOOK, "--set", "pair=", "years=")
        self.assertNotIn("Pairs", text)
        self.assertIn("Not noted yet: years and pictures. When you know it: archivist book CNT14/3/7 --set years=FIRST-LAST pictures=NUMBER", text)

    def test_wrong_values_are_refused_and_change_nothing(self) -> None:
        self.book(BOOK, "--set", "years=1681-1717")
        before = (self.vault / "books.json").read_bytes()
        for value, told in {
            "years": "has no \"=\"", "yeras=1681": "is no field of a card", "years=1717-1681": "is no span of years", "years=683": "is no span of years",
            "pictures=many": "is no number of pictures", "pictures=0": "is no number of pictures", "film=12": "is no film",
            "pair=174": "is no pair of picture and leaf", "pair=174:m0012": "is no pair", "pair=174:80r-86v": "is no pair", "pair=174:86": "so write 174:86r. The back of the leaf is 86v",
        }.items():
            self.assertIn(told, self.book(BOOK, "--set", "pictures=310", value, code=2), value)
        self.assertEqual((self.vault / "books.json").read_bytes(), before)

    def test_the_book_must_be_named(self) -> None:
        self.assertIn("is no name for a book. Write it before the values", self.book("--set", "years=1681-1717", BOOK, code=2))

    def test_a_damaged_card_is_named(self) -> None:
        (self.vault / "books.json").write_text(json.dumps({"books": [{"code": BOOK, "years": "long ago"}]}), encoding="utf-8")
        self.assertIn("The card of CNT14/3/7 in books.json holds a wrong value. \"long ago\" is no span of years.", self.book(BOOK, code=2))
        (self.vault / "books.json").write_text("{\"books\": 3}", encoding="utf-8")
        self.assertIn("NOT DONE", self.book(BOOK, code=2))

    def test_years_for_other_tools(self) -> None:
        self.assertIsNone(bc.years_of(self.vault, BOOK))
        self.book(BOOK, "--set", "years=1681-1717")
        self.assertEqual(bc.years_of(self.vault, "CNT14_3_7"), (1681, 1717))
        self.assertIsNone(bc.years_of(self.vault, "CNT14/3"))

    def test_json(self) -> None:
        found = json.loads(self.book(BOOK, "--set", "years=1681-1717", "--json"))
        self.assertEqual(found["cards"], [{"code": BOOK, "years": "1681-1717"}])


class PairTests(CardCase):
    def test_one_page_on_each_picture(self) -> None:
        for page, picture in {"f. 4v": 13, "f. 40r": 84, "f. 85v": 175, "f. 1r": 6, "f. 100r": 204}.items():
            self.assertIn(f"should be on picture {picture}. That is worked out from 3 pairs", self.where(page, SINGLE), page)
        self.assertIn("Picture 100 should show leaf 48r.", self.where("m0100", SINGLE))
        self.assertIn("It is only a hint: read the number in the corner.", self.where("m0100", SINGLE))

    def test_two_pages_on_each_picture(self) -> None:
        for page, picture in {"f. 15v": 17, "f. 16r": 17, "f. 16v": 18, "f. 29r": 30}.items():
            self.assertIn(f"should be on picture {picture}.", self.where(page, DOUBLE), page)
        self.assertIn("Picture 17 should show leaf 15v and leaf 16r.", self.where("m0017", DOUBLE))
        self.assertIn("should be on picture 17.", self.where("f. 16r", "pair=12:10v-11r,20:18v-19r,30:28v-29r"))

    def test_page_numbers(self) -> None:
        self.assertIn("Page 100 should be on picture 101.", self.where("p. 100", "pair=11:p.10,51:p.50,201:p.200"))
        self.assertIn("Page 101 should be on picture 51.", self.where("p. 101", "pair=6:p.10,26:p.51,101:p.200"))
        self.assertIn("Picture 51 should show page 100 and page 101.", self.book(BOOK, "m0051"))

    def test_a_rule_that_shifts_inside_the_book(self) -> None:
        """Pages are missing and pages are photographed twice. Between two pairs the answer is then a span."""
        shift = "pair=12:4r,86:41r,172:85r,252:125r"
        self.assertIn("Leaf 60r should be on picture 122 to 124.", self.where("f. 60r", shift))
        self.assertIn("Leaf 100r should be on picture 202.", self.where("f. 100r", shift))

    def test_a_leaf_without_its_side(self) -> None:
        self.assertIn("Leaf 40 should be on picture 84 to 85.", self.where("f. 40", SINGLE))

    def test_fewer_than_three_pairs_say_nothing(self) -> None:
        text = self.where("f. 40r", "pair=12:4r,86:41r", code=1)
        self.assertIn("It needs 3 pairs of picture and leaf that fit together, and has 2.", text)
        self.assertIn("--set pair=PICTURE:LEAF", text)
        self.assertIn("--set pair=PICTURE:p.NUMBER", self.where("p. 40", SINGLE, code=1))

    def test_a_pair_that_does_not_fit_the_others(self) -> None:
        self.assertNotIn("does not fit", self.book(BOOK, "--set", SINGLE))
        self.assertIn("The pair 200:89r does not fit the others. By them leaf 89r should be near picture 182.", self.book(BOOK, "--set", "pair=200:89r"))
        self.assertIn("The pair 174:68v does not fit the others.", self.book(BOOK, "--set", "pair=", "pair=12:4r,86:41r,174:68v"))

    def test_pairs_that_fit_no_rule_and_places_without_an_answer(self) -> None:
        self.assertIn("fit no rule (12:4r, 60:41r, 300:68v).", self.where("f. 50r", "pair=12:4r,60:41r,300:68v", code=1))
        self.assertIn("do not agree near leaf 60r: it may be on any picture from 124 to 157", self.where("f. 60r", "pair=12:4r,86:41r,174:68v", code=1))
        self.assertIn("By the pairs leaf 300r is outside this book.", self.where("f. 300r", SINGLE, "pictures=310", code=1))
        self.assertNotIn("archivist held", self.book(BOOK, "f. 300r", code=1))

    def test_what_is_not_one_page_is_refused(self) -> None:
        self.book(BOOK, "--set", SINGLE)
        for page in ("soon", "f. 24r-25v"):
            self.assertIn("is not one page", self.book(BOOK, page, code=2))


if __name__ == "__main__":
    unittest.main()
