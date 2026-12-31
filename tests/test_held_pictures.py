"""Tests for `archivist held`: is a page saved already? All registers, film numbers and places are invented."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import book_cards as bc  # noqa: E402
import held_pictures as hp  # noqa: E402
import harness_io as hio  # noqa: E402
import init_vault as iv  # noqa: E402
import printed_commands as pc  # noqa: E402
from test_preflight import png  # noqa: E402

BOOK = "CNT14/3/7"
JPEG = b"\xff\xd8\xff" + b"z" * 5000


class HeldCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name).resolve()
        self.vault, self.scans = self.dir / "vault", self.dir / "scans"
        iv.initialize_vault(self.vault, demo=False)
        self.scans.mkdir()

    def save(self, name: str, content: bytes = JPEG, folder: Path | None = None) -> Path:
        path = (folder or self.vault) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def held(self, *argv: str, code: int = 0) -> str:
        """The answer. Every command in it must work as it is printed."""
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            found = hp.main(["--vault", str(self.vault), *argv])
        text = out.getvalue() + err.getvalue()
        self.assertEqual(found, code, text)
        for command in re.findall(r"archivist [a-z-]+ .*$", text, re.MULTILINE) if "--json" not in argv else ():
            self.assertEqual(pc.problem_with(command), "", command)
        return text


class BookTests(HeldCase):
    def test_one_book_in_every_spelling_of_its_code(self) -> None:
        for name in ("CNT14_3_7_m0001.jpg", "a/CNT14-003-0007_0002.tif", "CNT14-003-0007/0003.tif", "b/PT-AUC-PAR-CNT14-3-7_img 4.png", "c/cnt14 3 7 m0005.jpeg"):
            self.save(name)
        for code in (BOOK, "PT/AUC/PAR/CNT14/003/0007", "CNT14-003-0007"):
            self.assertIn(": 5 pictures are here: 1 to 5.", self.held(code), code)

    def test_a_neighbouring_book_does_not_count(self) -> None:
        for name in ("CNT14_3_70_m0001.jpg", "CNT14_3_8_m0001.jpg", "CNT14_30_7_m0001.jpg", "XCNT14_3_7_m0001.jpg", "CNT14_37_m0001.jpg"):
            self.save(name)
        self.assertIn(f"Not here: {BOOK}.", self.held(BOOK, code=1))

    def test_the_missing_pictures_between_them_are_named(self) -> None:
        for number in (1, 2, 5):
            self.save(f"CNT14_3_7_m{number:04d}.jpg")
        self.assertIn("Missing between them (2): 3 to 4.", self.held(BOOK))

    def test_a_series_is_not_one_book(self) -> None:
        self.save("CNT14_3_7_m0012.jpg")
        self.save("a/CNT14-003-0007_0013.tif")
        self.save("CNT14-004-0008/0012.jpg", JPEG * 9)
        self.save("CNT14-004-0008 1745-1760/m0030.jpg")
        answer = self.held("CNT14")
        self.assertIn("CNT14 is not one book. Pictures of 2 books are here:\n- CNT14/3/7: 2 pictures: 12 to 13\n- CNT14/4/8: 2 pictures: 12, 30\n", answer)
        self.assertNotIn("Missing", answer)
        for page in ("m0012", "10-20"):
            answer = self.held("CNT14", page, code=2)
            self.assertIn("CNT14 is not one book. This page is here from 2 books: CNT14/3/7, CNT14/4/8. Which one do you mean?", answer)
        self.assertIn("Here: picture 13 of CNT14.", self.held("CNT14", "m0013"))
        self.assertIn(str(Path("CNT14-004-0008/0012.jpg")), self.held("CNT14/4", "m0012"))
        self.save("CNT14_m0012.jpg")
        self.assertIn("- CNT14: 1 picture: 12. The names of these files give no book", self.held("CNT14"))

    def test_film_number(self) -> None:
        self.save("films/007891234_00318.jpg")
        self.save("films/7891235_00001.jpg")
        for film in ("7891234", "007891234", "film 7891234", "DGS 007891234"):
            self.assertIn("1 picture is here: 318.", self.held(film), film)
        self.assertIn("Here: picture 318 of 7891234.", self.held("7891234", "318"))
        self.held("7891230", code=1)
        self.save("007891240/CNT14_3_7/00005.jpg")
        self.assertIn("1 picture is here: 5.", self.held("7891240"))

    def test_words_of_the_name(self) -> None:
        self.save("Sample Parish/marriages 1820-1830/m0041.jpg")
        self.save("Sample Parish/baptisms 1820-1830/m0042.jpg")
        self.assertIn("1 picture is here: 41.", self.held("Sample Parish, marriages"))
        self.assertIn("Here: picture 41", self.held("marriages Sample Parish 1820", "41"))

    def test_another_book_of_the_same_archive_does_not_count(self) -> None:
        self.save("AD69 4E 5678/m0012.jpg")
        self.save("GASO F. 6 Op. 2 D. 12/m0012.jpg")
        for right, wrong in (("AD69/4E5678", "AD69 4E 1234"), ("GASO F. 6 Op. 2 D. 12", "GASO F. 6 Op. 12 D. 2")):
            self.assertIn("Here: picture 12", self.held(right, "m0012"))
            self.assertIn("Not here", self.held(wrong, "m0012", code=1))

    def test_a_number_alone_is_no_name(self) -> None:
        """Every third file has a 3 in its name."""
        self.save("CNT14_3_7_m0001.jpg")
        for name in ("book 3", "318", "of the"):
            self.assertIn("is no name for a book", self.held(name, code=2))

    def test_years_in_the_name_are_no_picture_numbers(self) -> None:
        self.save("CNT14_3_7_1701-1715_0012.jpg")
        self.save("CNT14_3_7_1701-1715.jpg")
        text = self.held(BOOK)
        self.assertIn("1 picture is here: 12.", text)
        self.assertIn("The name of the file has no number of a picture: 1, for example", text)


class PageTests(HeldCase):
    def test_a_page_with_the_command_for_the_largest_file(self) -> None:
        self.save("CNT14_3_7_m0012.png", png(20, 30))
        large = self.save("CNT14-003-0007/0012.tif", b"II*\x00" + b"x" * 9000)
        text = self.held(BOOK, "m0012")
        self.assertIn("Here: picture 12 of CNT14/3/7.", text)
        self.assertIn(f"Take the largest file. Before you read it: archivist before read --vault {hio.quoted(str(self.vault))} --register CNT14/3/7 --page m0012 --image {hio.quoted(str(large))}", text)

    def test_a_folder_that_is_no_vault_answers_without_the_next_command(self) -> None:
        """It has no list of readings, so `before read` could only stop there."""
        other = self.dir / "other archive"
        self.save("CNT14-003-0007_m0012.jpg", folder=other / "scans")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(hp.main(["--vault", str(other), BOOK, "m0012"]), 0)
        self.assertIn("Here: picture 12 of CNT14/3/7.", out.getvalue())
        self.assertNotIn("archivist", out.getvalue())

    def test_not_here_says_where_it_looked_and_what_to_do(self) -> None:
        self.save("CNT14_3_7_m0001.jpg")
        text = self.held(BOOK, "m0012", code=1)
        self.assertIn("Not here: picture 12 of CNT14/3/7.", text)
        self.assertIn("Of this book these pictures are here: 1.", text)
        self.assertIn(f"Looked in: {self.vault} (1 picture).", text)
        self.assertIn("picture_folders.txt", text)
        self.assertIn(f"archivist held --vault {hio.quoted(str(self.vault))} CNT14/3/7 m0012 --also FOLDER", text)

    def test_a_crop_or_a_preview_is_not_the_page(self) -> None:
        self.save("crops/CNT14_3_7_m0012_line3.png", png(300, 90))
        self.save("CNT14_3_7_m0012_thumb.jpg")
        text = self.held(BOOK, "m0012", code=1)
        self.assertIn("Only a part of this page or a preview is here: 2, for example", text)

    def test_a_saved_error_page_is_no_picture(self) -> None:
        broken = self.save("CNT14_3_7_m0012.jpg", b"<html>Session expired</html>")
        self.save("CNT14_3_7_m0013.jpg", b"")
        text = self.held(BOOK, "m0012", code=1)
        self.assertIn(f"No picture, but empty or a saved error page. Fetch it again: {broken}.", text)
        self.held(BOOK, code=1)
        self.save("copy/CNT14_3_7_m0012.jpg")
        self.assertIn("Here: picture 12", self.held(BOOK, "m0012"))

    def test_leaves_and_pictures_are_two_kinds_of_names(self) -> None:
        self.save("CNT14_3_7_f024r.jpg")
        self.assertIn("Here: leaf 24r of CNT14/3/7.", self.held(BOOK, "f. 24r"))
        self.assertIn(f"--page {hio.quoted('f. 24r')}", self.held(BOOK, "f. 24r"))
        self.held(BOOK, "f. 24v", code=1)
        self.held(BOOK, "m0024", code=1)
        self.save("CNT14_3_7_m0003.jpg")
        self.assertIn("The files are named by picture, not by leaf or page.", self.held(BOOK, "f. 25r", code=1))

    def test_a_row_of_pictures(self) -> None:
        for number in (12, 13, 15):
            self.save(f"CNT14_3_7_m{number:04d}.jpg")
        self.assertIn("pictures 12 to 13: all of 2 are here.", self.held(BOOK, "m0012-m0013"))
        text = self.held(BOOK, "12-15", code=1)
        self.assertIn("pictures 12 to 15: 3 of 4 are here: 12 to 13, 15.", text)
        self.assertIn("Not here (1): 14.", text)
        self.assertIn("pictures 20 to 21: none of 2 are here.", self.held(BOOK, "21 to 20", code=1))

    def test_what_is_not_one_page_is_refused(self) -> None:
        for page in ("soon", "f. 24-30", "24r-25v", "p. 12-40"):
            self.assertIn("is not one page. Write one picture (m0012)", self.held(BOOK, page, code=2), page)

    def test_a_photo_and_a_file_in_the_cloud_are_here(self) -> None:
        self.save("CNT14_3_7_m0012.heic", b"\x00\x00\x00\x18ftypheic")
        self.save(".CNT14_3_7_m0013.jpg.icloud", b"bplist00")
        self.assertIn("Save it as JPEG or PNG before you read it.", self.held(BOOK, "12"))
        text = self.held(BOOK, "13")
        self.assertIn("(only in the cloud so far)", text)
        self.assertIn("Let the cloud folder fetch the file before you read it.", text)
        self.assertNotIn("archivist before read", text)


class CardTests(HeldCase):
    def card(self, *values: str) -> None:
        bc.change(self.vault, BOOK, [tuple(value.split("=", 1)) for value in values])

    def test_the_card_finds_pictures_that_are_named_by_film(self) -> None:
        for number in (100, 130, 131, 694):
            self.save(f"films/007891234_{number:05d}.jpg")
        self.held(BOOK, code=1)
        self.card("film=7891234+118")
        text = self.held(BOOK)
        self.assertIn("3 pictures are here: 12 to 13, 576.", text)
        self.assertIn(f"Pictures of the next book on the film may be among them. How many has this book? archivist book CNT14/3/7 --set pictures=NUMBER --vault {hio.quoted(str(self.vault))}", text)
        self.card("pictures=310")
        self.assertIn("2 pictures are here: 12 to 13.", self.held(BOOK))
        self.assertIn("007891234_00130.jpg", self.held(BOOK, "m0012"))
        self.assertIn("all of 2 are here", self.held(BOOK, "12-13"))
        self.held(BOOK, "m0576", code=1)

    def test_a_film_without_an_offset_finds_nothing_for_the_book(self) -> None:
        self.save("films/007891234_00130.jpg")
        self.card("film=7891234")
        self.held(BOOK, "m0130", code=1)

    def test_the_number_of_pictures_shows_all_that_are_missing(self) -> None:
        self.save("CNT14_3_7_m0002.jpg")
        self.card("pictures=4")
        self.assertIn("Missing, because the book has the pictures 1-4 (3): 1, 3 to 4.", self.held(BOOK))

    def test_a_leaf_leads_to_its_picture(self) -> None:
        self.save("CNT14_3_7_m0100.jpg")
        self.card("pair=12:4r,86:41r,174:85r")
        self.assertIn(f"By the card of the book, leaf 48r should be near picture 100: archivist held --vault {hio.quoted(str(self.vault))} CNT14/3/7 m0100", self.held(BOOK, "f. 48r", code=1))


class OtherNameTests(HeldCase):
    def test_files_that_may_hold_the_page_are_named_but_do_not_count(self) -> None:
        for name in ("CNT14_3_7.zip", "CNT14_3_7 whole.pdf", "CNT14 baptisms.jpg", "photo of a page.jpg", "CNT14_3_8_m0001.jpg", "007891234_00012.jpg"):
            self.save(name)
        text = self.held(BOOK, "m0012", code=1)
        closed = next(line for line in text.splitlines() if line.startswith("Not opened, and may hold more pages:"))
        self.assertIn("CNT14_3_7.zip", closed)
        self.assertIn("CNT14_3_7 whole.pdf", closed)
        self.assertIn("The name gives only the series, not the book: 1, for example", text)
        self.assertIn("The name gives no book at all: 1, for example", text)
        self.assertNotIn("CNT14_3_8", text)
        self.assertNotIn("007891234", text)

    def test_the_folders_above_a_vault_say_nothing(self) -> None:
        for above in ("tmp0_l1irqo", "disk2/1745", "crops", "film 007891234", "CNT14_3_7"):
            self.vault = self.dir / above / "vault"
            iv.initialize_vault(self.vault, demo=False)
            self.save("photo of a page.jpg")
            self.assertIn("The name gives no book at all: 1, for example", self.held(BOOK, "m0012", code=1), above)

    def test_a_folder_that_somebody_named_for_one_book(self) -> None:
        self.save("0012.jpg", folder=self.dir / "CNT14_3_7")
        self.assertIn("Here: picture 12", self.held(BOOK, "m0012", "--also", str(self.dir / "CNT14_3_7")))

    def test_a_day_in_a_name_is_no_film(self) -> None:
        scans = self.vault / "scans 20261231"
        scans.mkdir()
        for name in ("IMG_20260103_120055.jpg", "20260103_120055.jpg", "photo.jpg", "z832169b.jpg"):
            self.save(name, folder=scans)
        for film in ("007891234_00012.jpg", "dgs7891234 12.jpg", "film 832169 12.jpg"):
            self.save(film)
        self.assertIn("The name gives no book at all: 4, for example", self.held(BOOK, "m0012", code=1))

    def test_a_folder_named_after_one_book_can_hold_pages_of_others(self) -> None:
        folder = "Moinho_CNT14_3_7_and_more"
        others = [self.save(f"{folder}/{name}", JPEG * 9) for name in ("CNT15-002-0001_m0012.jpg", "CNT14_3_8_0012.jpg", "CNT14-003-0009/m0012.jpg")]
        text = self.held(BOOK, "m0012", code=1)
        for other in others:
            self.assertNotIn(str(other), text)
        for name in ("m0012.jpg", "wave6_2026-11-08/m0013.jpg", "CNT14/scan0014.jpg", "CNT14-3_0015.jpg"):
            self.save(f"{folder}/{name}")
        self.assertIn(": 4 pictures are here: 12 to 15.", self.held(BOOK))
        self.assertIn("- CNT14/3/9: 1 picture: 12\n", self.held("CNT14"))

    def test_a_file_with_the_number_but_without_a_book_is_named_first(self) -> None:
        self.save("moinho_weddings_0011.jpg")
        fitting = self.save("moinho_weddings_0012.jpg")
        self.assertIn(f"The name gives no book, but it has this number: 1, for example {fitting}. Open it and see which book it is.", self.held(BOOK, "m0012", code=1))
        self.assertIn("The name gives no book at all: 2, for example", self.held(BOOK, "m0013", code=1))

    def test_the_same_picture_under_another_name(self) -> None:
        own, twin = self.save("IMG_2041.jpg", folder=self.dir), self.save("CNT14_3_7_m0012.jpg")
        self.save("CNT14_3_7_m0013.jpg", JPEG[:-1] + b"!")
        text = self.held(str(own))
        self.assertIn("The same picture is here under another name:", text)
        self.assertIn(str(twin), text)
        self.assertNotIn("m0013", text)
        sha = hashlib.sha256(JPEG).hexdigest()
        for wanted in (sha, sha[:16]):
            self.assertIn(str(twin), self.held(wanted))
        self.assertIn("in another size or format has another content", self.held("f" * 64, code=1))

    def test_a_file_is_not_its_own_twin(self) -> None:
        own = self.save("CNT14_3_7_m0012.jpg")
        self.assertIn("Not here: no other file has the content of", self.held(str(own), code=1))

    def test_a_file_name_in_another_format(self) -> None:
        found = self.save("CNT14_3_7_m0012.tif")
        self.assertIn(str(found), self.held("cnt14_3_7_M0012.jpg"))
        self.assertIn("no picture has the file name m0012, in any format", self.held("m0012.jpg", code=1))
        self.assertIn("A file needs no page.", self.held("m0012.jpg", "12", code=2))


class FolderTests(HeldCase):
    def test_other_folders_on_the_command_line_and_in_the_list(self) -> None:
        page = self.save("CNT14_3_7_m0012.jpg", folder=self.scans)
        self.held(BOOK, "m0012", code=1)
        self.assertIn(str(page), self.held(BOOK, "m0012", "--also", str(self.scans)))
        listed = self.vault / "picture_folders.txt"
        self.assertTrue(listed.read_text(encoding="utf-8").startswith("# "))
        for line in (str(self.scans), f"\"{self.scans}\"", "../scans"):
            listed.write_text(f"# pictures\n\n{line}\n", encoding="utf-8")
            self.assertIn("Here: picture 12", self.held(BOOK, "m0012"), line)

    def test_a_folder_that_is_missing_is_named(self) -> None:
        self.save("CNT14_3_7_m0001.jpg")
        for text in (self.held(BOOK, "--also", str(self.dir / "disk")), self.held(BOOK, "2", "--also", str(self.dir / "disk"), code=1)):
            self.assertIn(f"Not read, so the page may be there: {self.dir / 'disk'} (not there, or not readable).", text)

    @unittest.skipIf(os.name == "nt" or not os.geteuid(), "this user may read every folder")
    def test_a_closed_folder_is_named(self) -> None:
        closed = self.save("closed/CNT14_3_7_m0012.jpg").parent
        closed.chmod(0)
        self.addCleanup(closed.chmod, 0o700)
        self.assertIn(f"Not read, so the page may be there: {closed} (", self.held(BOOK, "12", code=1))

    @unittest.skipIf(os.name == "nt", "links need more rights on Windows")
    def test_a_link_is_named_unless_its_folder_was_read(self) -> None:
        self.save("CNT14_3_7_m0012.jpg", folder=self.scans)
        (self.vault / "linked").symlink_to(self.scans)
        (self.vault / "disk").symlink_to(self.dir / "nowhere")
        text = self.held(BOOK, "12", code=1)
        self.assertIn(f"{self.vault / 'linked'} (a link to another folder)", text)
        self.assertIn(f"{self.vault / 'disk'} (a link that leads nowhere)", text)
        text = self.held(BOOK, "12", "--also", str(self.scans))
        self.assertNotIn("a link to another folder", text)

    def test_a_folder_inside_another_one_is_counted_once(self) -> None:
        self.save("primaries/CNT14_3_7_m0012.jpg")
        text = self.held(BOOK, "12", "--also", str(self.vault / "primaries"))
        self.assertEqual(text.count("CNT14_3_7_m0012.jpg ("), 1)
        self.assertIn(f"Looked in: {self.vault} (1 picture).", text)

    def test_when_the_time_is_up_the_rest_is_named(self) -> None:
        self.save("CNT14_3_7_m0012.jpg")
        text = self.held(BOOK, "12", "--seconds", "-1", code=1)
        self.assertIn(f"{self.vault} and what comes after it (time was up)", text)

    def test_json(self) -> None:
        self.save("CNT14_3_7_m0012.jpg")
        found = json.loads(self.held(BOOK, "12", "--json"))
        self.assertTrue(found["here"])
        self.assertEqual((found["looked_in"], found["not_read"], found["pictures_seen"]), ([str(self.vault)], [], 1))

    def test_a_missing_vault_is_refused(self) -> None:
        self.vault = self.dir / "other"
        self.assertIn("NOT DONE", self.held(BOOK, code=2))


if __name__ == "__main__":
    unittest.main()
