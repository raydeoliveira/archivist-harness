"""Tests for the names of books and pages in a reservation. All codes and names are invented."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import book_parts as bp  # noqa: E402

BOOK = "register:CNT14/003/0007"


class OverlapTests(unittest.TestCase):
    """Two readers on one page are the mistake. When a name is not clear, it must count as overlapping."""

    def check(self, overlap: bool, *pairs: tuple[str, str]) -> None:
        for one, other in pairs:
            for a, b in ((one, other), (other, one)):
                with self.subTest(f"{a} and {b}"):
                    self.assertEqual(bp.overlap(a, b), overlap, (bp.read_name(a), bp.read_name(b)))

    def test_ranges_of_one_book_overlap_only_when_they_share_a_page(self) -> None:
        self.check(True, *((f"{BOOK}:{one}", f"{BOOK}:{other}") for one, other in (
            ("m0010-m0040", "m0030-m0060"), ("m0010-m0040", "m0040"), ("m0012", "m0010-m0040"), ("m0010-m0040", "0040"), ("image 12", "m0012"),
            ("m0001-m0010, m0030", "m0025-m0040"), ("m10–m40", "m0040-0060"), ("p. 12-15", "pp. 15-18"), ("1700-1710", "1710-1720"),
        )))
        self.check(False, *((f"{BOOK}:{one}", f"{BOOK}:{other}") for one, other in (
            ("m0010-m0040", "m0041-m0060"), ("m0010-0040", "41-60"), ("m0012", "m0013"), ("m0001-m0010,m0030", "m0011-m0029"), ("m0095-m0105", "m0106"),
            ("p. 12-15", "p. 16"), ("1700-1710", "1711-1720"), ("m0010-m0040:Papoila", "m0041-m0060:Papoila"),
        )))

    def test_the_two_sides_of_a_leaf_are_two_pages_and_a_picture_is_one(self) -> None:
        self.check(True, *((f"{BOOK}:{one}", f"{BOOK}:{other}") for one, other in (
            ("f. 12v-15r", "f. 15r"), ("f. 12v-15r", "f. 14"), ("f. 12", "f. 12v"), ("fl. 12v", "12v"), ("m0010r", "m0010 left"), ("m0010r", "m0010-m0012"),
        )))
        self.check(False, *((f"{BOOK}:{one}", f"{BOOK}:{other}") for one, other in (
            ("f. 12r", "f. 12v"), ("f. 12v-15r", "f. 12r"), ("f. 12v-15r", "f. 15v-18r"), ("m0010r", "m0011 left"),
        )))

    def test_what_cannot_be_compared_or_read_counts_as_overlapping(self) -> None:
        self.check(True, *((f"{BOOK}:{one}", f"{BOOK}:{other}") for one, other in (
            ("f. 12", "m0300"), ("p. 12", "f. 300"), ("1700-1710", "m0300"), ("m0130-45", "m0140"), ("m0130-45", "m0200"), ("m0010 ff", "m0200"),
            ("m0010-m0040 and more", "m0200"), ("m0010-end", "m0200"), ("Papoila", "Melro"), ("m0010-m0040, f. 60", "m0200"),
        )))

    def test_years_beside_pages_help_only_when_no_page_can_be_compared(self) -> None:
        self.check(True, (f"{BOOK}:m0010-m0040:1700-1710", f"{BOOK}:m0030-m0050:1711-1720"), (f"{BOOK}:m0010-m0040:1700-1710", f"{BOOK}:1710"))
        self.check(False, (f"{BOOK}:m0010-m0040:1700-1710", f"{BOOK}:m0041-m0050:1700-1710"), (f"{BOOK}:m0010-m0040:1700-1710", f"{BOOK}:1711-1720"))

    def test_a_range_written_backwards_is_the_same_range(self) -> None:
        self.check(True, (f"{BOOK}:m0040-m0010", f"{BOOK}:m0020"), (f"{BOOK}:f. 15r-12v", f"{BOOK}:f. 13"))
        self.check(False, (f"{BOOK}:m0040-m0010", f"{BOOK}:m0050"), (f"{BOOK}:f. 15r-12v", f"{BOOK}:f. 15v"))

    def test_one_book_under_several_spellings(self) -> None:
        for other in ("register:PT/AUC/PAR/CNT14/3/7", "source:CNT14-003-0007", "archive:AUC/CNT14.3.7", "CNT14/3/7", "PT/AUC/PAR/CNT14/003/0007", "register:CNT14/3", "register:CNT14/003-0007"):
            self.check(True, (BOOK, other), (f"{BOOK}:m0010", other))
        for other in ("register:CNT14/3/7", "source:PT/AUC/PAR/CNT14/3/7", "CNT14/003/0007"):
            for mark in (":", "/", "-", " ", ", "):
                self.check(True, (f"{BOOK}:m0010-m0040", f"{other}{mark}m0040-m0050"), (f"{BOOK}:1700-1710", f"{other}{mark}1710-1720"))
                self.check(False, (f"{BOOK}:m0010-m0040", f"{other}{mark}m0041-m0050"), (f"{BOOK}:1700-1710", f"{other}{mark}1711-1720"))
        self.check(False, (BOOK, "register:CNT14/003/0008"), (BOOK, "register:CNT14/3/70"), ("source:CNT14-003-0007", "source:CNT14-003-0008"), (f"{BOOK}:m0010", "register:CNT14/3/8:m0010"))

    def test_the_end_of_a_code_is_no_page(self) -> None:
        self.check(True, (BOOK, f"{BOOK}:m0300"), ("register:ABCD02/004/M1", "register:ABCD02/004/M1/m0010-m0040"), ("register:CNT14/002/0008-0009", "register:CNT14/2/9"),
                   ("register:CNT14/3/7/0471-0490", "register:CNT14/3/7/0480-0500"), ("register:CNT14/3/7/95-105", "register:CNT14/3/7/100-110"))
        self.check(False, ("register:ABCD02/004/M1", "register:ABCD02/004/O1"), ("register:ABCD02/004/M1/m0001", "register:ABCD02/004/B1/m0001"),
                   ("register:CNT14/3/7/0471-0490", "register:CNT14/3/7/0491-0500"), ("register:m12", "register:m13"), ("register:m12", BOOK))

    def test_a_book_without_a_code(self) -> None:
        for whole in ("register:Vila Nova baptisms", "film:005614860"):
            self.check(True, (whole, f"{whole}:m0010-m0040"), (f"{whole}:m0010-m0040", f"{whole}/m0040"))
            self.check(False, (f"{whole}:m0010-m0040", f"{whole}:m0041"), (whole, f"{whole}1"))
        self.check(True, ("film:005614860:m0010", "film:5614860:m0010"), ("register:Vila Nova 1700-1710", "register:Vila Nova"), ("register:Maria I 1777-1816", "register:Maria I 1777-1816:m0010"))
        self.check(False, ("register:Vila Nova 1700-1710", "register:Vila Nova 1711-1720"))

    def test_the_number_of_a_collection_is_no_leaf(self) -> None:
        for book in ("register:Tver F. 160 Op. 5 D. ", "register:LVIA f. 604, ap. 7, b. "):
            self.check(False, (f"{book}77", f"{book}78"), (f"{book}77:m0001-m0020", f"{book}78:m0001-m0020"), (f"{book}77:m0001-m0020", f"{book}77:m0021"))
            self.check(True, (f"{book}77", f"{book}77:m0001-m0020"), (f"{book}77:f. 12v", f"{book}77:f. 12"))
        self.check(True, ("register:Vila Nova, f. 12", "register:Vila Nova, f. 12v"), ("register:Vila Nova, f. 12 and more", "register:Vila Nova, f. 60"))

    def test_people_websites_and_files_block_their_parts_and_nothing_else(self) -> None:
        self.check(True, ("remote:site", "Remote:Site:tree1"), ("tree/", "tree/people.ged"), ("person:I12", "person:I12:children"), ("register:A/3", "register:A/3/pages"), ("source:AUC", f"{BOOK.replace('register', 'source:AUC')}:m0010"))
        self.check(False, ("remote:site:tree1", "remote:site:tree10"), ("remote:one:tree1/3", "remote:two:tree1/3"), ("folder/a", "folder/ab"), ("person:I12", "person:I13"), ("stage_a/day_01.md", "stage_a/day_1.md"),
                   ("notes/CNT14/003/0007/x.md", BOOK), ("CNT14-003-0007.jpg", BOOK))

    def test_same_page(self) -> None:
        self.assertTrue(bp.same_page(f"{BOOK}:m0010-m0040", "source:CNT14/3/7/m0040"))
        for other in (BOOK, f"{BOOK}:m0041", f"{BOOK}:f. 12", "register:CNT14/3/8:m0010"):
            with self.subTest(other):
                self.assertFalse(bp.same_page(f"{BOOK}:m0010-m0040", other))
        self.assertFalse(bp.same_page(f"{BOOK}:1700-1710", f"{BOOK}:1705"))


if __name__ == "__main__":
    unittest.main()
