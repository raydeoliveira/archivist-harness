"""Tests for quote-check. The act and the family are invented."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import quote_check as qc  # noqa: E402

PAGE = """Rosa f.a de Thomé Papoila e de sua m.er
Zita Mel[ra] do lugar do Moinho Velho nas=
ceo aos tres dias de Mayo de mil sete centos
e trinta e foi baptizada por mim o Cura
Baltasar Cotovia. Forão padrinhos Ivo Melro
solteiro e Quiteria Papoila
"""


class CompareTests(unittest.TestCase):
    def test_words_from_the_page_pass(self) -> None:
        for quote in (
            "Rosa f.a de Thomé Papoila", "ZITA MELRA, do lugar do Moinho Velho", "Moinho Velho nasceo aos tres dias", "sete centos\ne trinta",
            "Rosa f.a de Thomé ... Forão padrinhos Ivo Melro", "foi baptizada [...] Baltasar Cotovia",
        ):
            with self.subTest(quote=quote):
                self.assertTrue(qc.compare(PAGE, quote)["same"], qc.compare(PAGE, quote))

    def test_invented_words_are_named(self) -> None:
        item = qc.compare(PAGE, "foi baptizada pelo Padre Anselmo Serrote")
        self.assertEqual(item["not_on_the_page"], ["pelo", "padre", "anselmo", "serrote"])
        self.assertEqual((item["same"], item["line"]), (False, 4))

    def test_words_from_another_line_and_modern_spellings(self) -> None:
        self.assertEqual(qc.compare(PAGE, "padrinhos Ivo Papoila solteiro")["not_at_this_place"], ["papoila"])
        self.assertEqual(qc.compare(PAGE, "Rosa filha de Tomé Papoila")["other_spelling"], ["tomé (page: thomé)"])
        self.assertEqual(qc.compare(PAGE, "Rosa filha de Tomé Papoila")["not_on_the_page"], ["filha"])

    def test_the_line_number_is_that_of_the_typed_page(self) -> None:
        self.assertEqual(qc.compare(PAGE, "padrinhos Ivo Melro")["line"], 5)

    def test_quotations_are_found_in_every_kind_of_marks(self) -> None:
        text = "He wrote \"uma casa\", “duas casas”, «tres casas» and „quatro casas“, but not \"casa\". Again \"uma casa\"."
        self.assertEqual(qc.quotations(text), ["uma casa", "duas casas", "tres casas", "quatro casas"])


class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.folder = Path(self._tmp.name)
        self.page = self.file("typed page.txt", PAGE)

    def file(self, name: str, text: str) -> str:
        path = self.folder / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = qc.main(["--page", self.page, *args])
        return code, out.getvalue(), err.getvalue()

    def test_exit_codes(self) -> None:
        self.assertEqual(self.run_cli("--quote", "Thomé Papoila")[0], 0)
        code, text, _ = self.run_cli("--file", self.file("notes.md", "The act says \"Rosa f.a de Thomé\" and \"deixou testamento aos 80 annos\"."))
        self.assertEqual(code, 1)
        for part in ("Quotations compared: 2. Different from the typed page: 1.", "Invented, or from another page?", "deixou, testamento", "check all the others"):
            self.assertIn(part, text)
        self.assertEqual(json.loads(self.run_cli("--json", "--quote", "Thomé Papoila")[1])["differ"], 0)

    def test_nothing_to_compare_is_not_a_pass(self) -> None:
        self.assertEqual(self.run_cli()[0], 2)
        self.assertEqual(self.run_cli("--file", self.file("empty.md", "No quotation here."))[0], 2)
        self.file("typed page.txt", " \n")
        self.assertIn("holds no words", self.run_cli("--quote", "Thomé Papoila")[2])

    def test_the_notes_of_one_person_in_a_tree(self) -> None:
        tree = self.file("tree.ged", "\n".join([
            "0 HEAD", "1 CHAR UTF-8", "0 @A@ INDI", "1 NAME Rosa /Papoila/", "1 NOTE The act: \"Rosa f.a de Thomé Papoila\"", "1 SOUR @S1@",
            "0 @S1@ SOUR", "1 TITL Baptisms", "1 TEXT It says \"foi baptizada pelo Padre Anselmo\"", "0 TRLR", "",
        ]))
        code, text, _ = self.run_cli("--file", tree, "--record", "@A@")
        self.assertEqual(code, 1)
        self.assertIn("Quotations compared: 2. Different from the typed page: 1.", text)
        self.assertIn("--record", self.run_cli("--file", tree)[2])


if __name__ == "__main__":
    unittest.main()
