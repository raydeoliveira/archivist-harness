"""Tests for the years of a book. All books, shelf codes and readings are invented."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import book_years as by  # noqa: E402


class YearsOfBookTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.vault = Path(folder.name)

    def years(self, name: str, content: str, *written: str) -> tuple[int, int] | None:
        path = self.vault / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(content, encoding="utf-8")
        book = by.of_book(self.vault, *written)
        path.unlink()
        return (book.first, book.last) if book else None

    def test_a_card_is_found_in_every_usual_form(self) -> None:
        for name, content in {
            "books.json": json.dumps({"CNT14/3/7": {"years": "1683-1715", "lost_years": "1700"}}),
            "Books.json": json.dumps({"books": [{"code": "PT/AUC/PAR/CNT14/003/0007", "first_year": 1683, "last_year": 1715}]}),
            "Book_Cards.tsv": "code\tlost years\tyears\nCNT14-3-7\t1700-1702\t1683-1715\n",
            "stage_a/books.csv": "register,years\nCNT14/3/8,1716-1740\nCNT14/3/7,1683-1715\n",
            "books.md": "# Books\n\n| What | Years |\n| --- | --- |\n| Taxes | 1500-1501 |\n\nParish:\n\n| Years | Register |\n| --- | --- |\n| 1683-1715 | CNT14/3/7 |\n",
            "book_cards/CNT14-3-7.json": json.dumps({"years": [1683, 1715]}),
        }.items():
            with self.subTest(name):
                for written in ("CNT14/3/7", "PT/AUC/PAR/CNT14/003/0007", "primaries/CNT14-3-7_m0012.jpg"):
                    self.assertEqual(self.years(name, content, "m0012", written), (1683, 1715), written)
                self.assertIsNone(self.years(name, content, "CNT14/3/70", "m0007", ""))

    def test_the_card_of_the_book_comes_before_the_card_of_the_parish(self) -> None:
        cards = json.dumps({"CNT14/3": {"years": "1600-1900"}, "CNT14/3/7": {"years": "1683-1715"}, "Vila Nova, óbitos": {"years": "1700-1712"}})
        self.assertEqual(self.years("books.json", cards, "CNT14/3/7"), (1683, 1715))
        self.assertEqual(self.years("books.json", cards, "CNT14/3/9"), (1600, 1900))
        self.assertEqual(self.years("books.json", cards, "Obitos de Vila Nova"), (1700, 1712))
        self.assertIsNone(self.years("notebook.json", cards, "CNT14/3/7"))

    def test_the_card_of_one_file_says_nothing_about_the_next(self) -> None:
        cards = json.dumps({"ГАСО Ф. 6 Оп. 2 Д. 12 Покровская церковь": {"years": "1820-1830"}})
        self.assertEqual(self.years("books.json", cards, "Покровская церковь, ГАСО ф. 6 оп. 2 д. 12"), (1820, 1830))
        self.assertIsNone(self.years("books.json", cards, "ГАСО Ф. 6 Оп. 2 Д. 13 Покровская церковь"))

    def test_other_files_with_book_in_the_name_do_not_stop_the_work(self) -> None:
        card = "| Years | Register |\n| --- | --- |\n| 1683-1715 | CNT14/3/7 |\n"
        self.assertEqual(self.years("Livro de notas.md", f"![](data:image/png;base64,{'A' * 200_000})\n\n{card}", "CNT14/3/7"), (1683, 1715))
        (self.vault / "livros.csv").write_bytes("cota,anos,lugar\nCNT14/3/7,1683-1715,São João\n".encode("cp1252"))
        self.assertEqual(by.of_book(self.vault, "CNT14/3/7").last, 1715)

    def test_what_else_is_bound_into_the_book_counts(self) -> None:
        for also in (["baptisms 1661-1669 on pictures 151-170", "an index"], "baptisms 1661-1669"):
            (self.vault / "books.json").write_text(json.dumps({"books": [{"code": "CNT14/3/7", "years": "1681-1717", "also": also}]}), encoding="utf-8")
            book = by.of_book(self.vault, "CNT14/3/7")
            self.assertEqual(str(book), "This book covers 1681 to 1717 and 1661 to 1669 (books.json:1).")
            self.assertEqual((book.misfits("1665"), book.misfits("1675")), ([], [1675]))
            self.assertTrue(book.holds(1665, 1665))
            self.assertFalse(book.holds(1672, 1678))

    def test_one_year_and_years_inside_the_book_are_said_once(self) -> None:
        for also, more in (("confirmations 1703", ""), ("weddings 1720", " and 1720"), ("baptisms 1710-1722", " and 1710 to 1722")):
            (self.vault / "books.json").write_text(json.dumps({"books": [{"code": "CNT14/3/7", "years": "1681-1717", "also": also}]}), encoding="utf-8")
            self.assertEqual(str(by.of_book(self.vault, "CNT14/3/7")), f"This book covers 1681 to 1717{more} (books.json:1).")

    def test_the_years_in_a_reading(self) -> None:
        for text, years in {
            "1671": [1671], "16[7]1": [1671], "4 May 1671, parents married in 1650": [1671, 1650],
            "aos tres de Mayo de mil e seiscentos e setenta e hum annos": [1671], "mil seis centos outenta & quatro": [1684], "mil settecentos e cincoenta": [1750],
            "Pires": [], "1500 reis": [], "mil e quinhentos reis": [], "dous mil reis": [], "CNT14/1700": [], "12": [],
        }.items():
            with self.subTest(text):
                self.assertEqual(by.years_in(text), years)

    def test_only_a_reading_without_any_fitting_year_does_not_fit(self) -> None:
        book = by.Book(1683, 1715, "books.json:1")
        for reading in ("1683", "1682", "1716", "born 1690, his parents married in 1650", "Pires", ""):
            self.assertEqual(book.misfits(reading), [], reading)
        self.assertEqual(book.misfits("1671"), [1671])
        self.assertEqual(book.misfits("mil e setecentos e trinta e quatro"), [1734])
        self.assertTrue(book.holds(1600, 1800))
        self.assertFalse(book.holds(1650, 1660))


if __name__ == "__main__":
    unittest.main()
