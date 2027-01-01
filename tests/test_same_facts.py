"""Tests for same-facts and for numbers in words. The acts, families and shelf codes are invented."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import number_words as nw  # noqa: E402
import same_facts as sf  # noqa: E402

ACT = """Rosa f.a de Thomé Papoila e de sua m.er Zita Melra do lugar do Moinho Velho nasceo aos quatro dias do mes de Mayo de mil e setecentos
e vinte e dous annos e foi baptizada aos onze do dito mes. Forão padrinhos Ivo Melro solteiro e Quiteria Papoila. CNT14/003/0007, f. 24v.
"""
NOTE = """# Rosa Papoila (1722-1790)

Rosa was baptised on 11 May 1722 at Vila Nova (CNT14/3/7, image 12). Her father was Tomé Papoila, perhaps the miller of that name.
On 4 May 1745 she married Baltasar Cotovia. They had nine children; Maria Rosa was baptised on 13 March 1748.

- The tax roll of 1762 lists 1,377 réis. See https://example.org/roll?page=33 and the books of 1788-95.
- The picture is primaries/CNT14_m0012.jpg, the plan stands in NEXT_STEPS.md.
"""


class SameFactsTests(unittest.TestCase):
    def new(self, old: str, new: str) -> list[str]:
        return [item["text"] for item in sf.compare(old, new)["new"]]

    def test_a_faithful_text_passes(self) -> None:
        for old, new in (
            (ACT, "Rosa, daughter of Tomé Papoila and his wife Zita Melra of Moinho Velho, was born on 4 May 1722 and baptised on 11 May 1722.\nGodparents: Ivo Melro and Quitéria Papoila (CNT14/3/7, leaf 24v)."),
            (NOTE, "However, Rosa Papoila (Vila Nova, 1722) married Baltasar Cotovia in May 1745. She had 9 children. Her daughter Maria was baptised in March of 1748."),
            (NOTE, "A Rosa foi baptizada a 11 de maio de 1722. Casou a 4/5/1745 com Baltasar Cotovia. Teve nove filhos. O rol de 1762 regista 1.377 réis; os livros de 1788 a 1795 foram lidos."),
            (NOTE, "The picture CNT14_m0012.jpg shows it, see NEXT_STEPS.md."), (NOTE, NOTE), (ACT, ACT), ("Born in the 18th century, book 4", "Nasceu no século XVIII, livro IV"), ("Rosa was born on 4 May. That was in 1722.", "Rosa was born on 4 May 1722."),
        ):
            with self.subTest(new[:40]):
                self.assertEqual(self.new(old, new), [])

    def test_what_was_added_is_named(self) -> None:
        for new, added in {
            "Rosa was baptised on 12 May 1722.": ["12 May 1722"], "Rosa casou a 4 de maio de 1746.": ["4 de maio de 1746"], "She was baptised on 1722-05-12.": ["1722-05-12"],
            "She had ten children.": ["10"], "Rosa was aged 23.": ["23"], "The roll lists 1.378 réis.": ["1.378"], "She married Joaquim Cotovia.": ["Joaquim"],
            "Rosa came from Lisbon.": ["Lisbon"], "See CNT14/3/8, image 12.": ["CNT14/3/8"], "See CNT14/3/7/2.": ["CNT14/3/7/2"], "See https://example.org/other.": ["https://example.org/other"],
            "The picture is primaries/CNT14_m0013.jpg.": ["primaries/CNT14_m0013.jpg"],
            "Rosa Cotovia died.": ["Rosa Cotovia"], "In June she was ill.": ["June"], "Nasceu no século XIX.": ["XIX"],
        }.items():
            with self.subTest(new):
                self.assertEqual(self.new(NOTE, new), added)

    def test_a_date_keeps_its_own_year(self) -> None:
        old = "- Rosa, 4 May 1700\n- Ivo, 5 June 1722\n- On 6 and 8 July Zita was ill. That was in 1731."
        self.assertEqual(self.new(old, "Rosa, 4 May 1722"), ["4 May 1722"])
        self.assertEqual(self.new(old, "Rosa, May 1700. Ivo, June 1722. Zita, 6 July 1731 and 8 July 1731."), [])

    def test_a_new_name_is_found_wherever_it_stands(self) -> None:
        old = "Rosa casou com D. Joana, filha de PAPOILA, Tomé, em 1722."
        for new, added in {
            "Rosa married D. Tiago.": ["Tiago"], "Father: Tiago.": ["Tiago"], "Rosa Papoila-Trigueira": ["Trigueira", "Rosa Papoila"], "Rosa d'Almeida": ["Almeida"], "Rosa married\nTiago in 1722.": ["Tiago"],
            "Rosa (Tiago) died.": ["Tiago"], "Tomé Papoila, 1722": [], "1. Rosa\n2. Joana": [], "Rosa's father Tomé": [], "Joana Papoila": ["Joana Papoila"],
        }.items():
            with self.subTest(new):
                self.assertEqual(self.new(old, new), added)

    def test_the_old_text_is_shown_beside_a_changed_date_or_name(self) -> None:
        items = sf.compare(NOTE, "Line one about Rosa.\nBaptised on 12 May 1722, the daughter of Tomé Papoula.")["new"]
        self.assertEqual([(i["line"], i["hint"]) for i in items], [(2, "The old text has 11 May 1722."), (2, "The old text has Papoila.")])

    def test_the_side_of_a_leaf_is_a_fact(self) -> None:
        old = "Maria Fernandes, fl. 33 verso; o irmão, f. 40."
        self.assertEqual(self.new(old, "Maria Fernandes, f. 33v, and her brother, f. 40."), [])
        self.assertEqual(self.new(old, "Maria Fernandes, f. 33."), [])  # less exact, but nothing new
        self.assertEqual(self.new(old, "Maria Fernandes, f. 33r, and her brother, f. 40v."), ["33r", "40v"])

    def test_a_word_at_the_start_of_a_sentence_is_only_mentioned(self) -> None:
        report = sf.compare(NOTE, "# Marriage and Work\n\nTiago knew Rosa. Widowed early, she lived in Vila Nova.")
        self.assertEqual((report["new"], report["perhaps_names"]), ([], ["Work", "Tiago", "Widowed"]))
        self.assertEqual(self.new(NOTE, "Tiago Melro knew Rosa."), ["Tiago", "Melro"])

    def test_a_lost_doubt_and_chinese_names_are_remarked(self) -> None:
        self.assertIn("holds a doubt, the new one none", sf.compare(NOTE, "Her father was Tomé Papoila.")["remarks"][0])
        self.assertEqual(sf.compare(NOTE, "Her father was perhaps Tomé Papoila.")["remarks"], [])
        self.assertIn("were not compared", sf.compare(ACT, "Rosa 陳大文, 1722")["remarks"][0])


class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def run_cli(self, old: str | bytes, new: str | bytes, *options: str, ending: str = ".md") -> tuple[int, str, str]:
        for name, content in (("old.md", old), ("new" + ending, new)):
            (self.folder / name).write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = sf.main([str(self.folder / "old.md"), str(self.folder / ("new" + ending)), *options])
        return code, out.getvalue(), err.getvalue()

    def test_exit_codes_and_text(self) -> None:
        code, text, _ = self.run_cli(NOTE, "Rosa married Baltasar Cotovia.")
        self.assertEqual(code, 0)
        self.assertIn("All of them stand in", text)
        self.assertIn("It cannot see a changed relation", text)
        code, text, _ = self.run_cli(NOTE, "Rosa\nmarried Joaquim Cotovia in 1746.")
        self.assertEqual(code, 1)
        for piece in ("2 do not stand in", "- line 2, name: Joaquim", "- line 2, number: 1746", "Take these out, or show where the old text says them."):
            self.assertIn(piece, text)
        self.assertEqual(json.loads(self.run_cli(NOTE, "Rosa", "--json")[1])["new"], [])

    def test_nothing_compared_is_not_a_pass(self) -> None:
        for old, new in ((NOTE, "nothing here"), ("nothing here", "Rosa married Baltasar."), (NOTE, ""), (b"\xff\xfe\x00", NOTE)):
            code, out, err = self.run_cli(old, new)
            self.assertEqual((code, out), (2, ""))
            self.assertTrue(err.startswith("NOT DONE: Nothing was compared. "), err)
        (self.folder / "tree.ged").write_text("0 HEAD\n0 @A@ INDI\n1 NAME Rosa /Papoila/\n0 TRLR\n", encoding="utf-8")
        for old, reason in (("missing.md", "was not found"), (".", "is a folder"), ("tree.ged", "is a family tree")):
            with redirect_stderr(io.StringIO()) as err:
                self.assertEqual(sf.main([str(self.folder / old), str(self.folder / "old.md")]), 2)
            self.assertIn("Nothing was compared. ", err.getvalue())
            self.assertIn(reason, err.getvalue())

    def test_the_tags_of_a_web_page_do_not_count(self) -> None:
        page = "<html><style>p { margin: 17px }</style>\n<p class=\"Big\"><b>Rosa</b> &amp; Baltasar</p><p>Widowed</p>\n<p>in 1746</p></html>"
        code, text, _ = self.run_cli(NOTE, page, ending=".html")
        self.assertEqual(code, 1)
        self.assertIn("1 does not stand in", text)
        self.assertIn("- line 3, number: 1746", text)
        self.assertIn("perhaps names that are new: Widowed.", text)

    def test_a_broken_page_is_read_in_seconds_and_keeps_its_words(self) -> None:
        """A page with many tags that never end took minutes, because each of them was searched to the end of the page."""
        page = self.folder / "page.html"
        began = time.monotonic()
        for part in ("<!-- ", "<script>", "<style>", "<a ", "<p "):
            page.write_text(f"{part * 60_000}Rosa was ill in 1746.", encoding="utf-8")
            with self.subTest(part):
                self.assertIn("Rosa was ill in 1746.", sf.plain_text(page))
        self.assertLess(time.monotonic() - began, 20)
        page.write_text("<p>Rosa <b>Papoila</b></p>", encoding="utf-8")
        self.assertEqual(sf.plain_text(page).split(), ["|", "Rosa", "Papoila", "|"])

    def test_many_findings_are_cut_and_the_place_in_a_long_line_is_shown(self) -> None:
        code, text, _ = self.run_cli(NOTE, "Rosa was baptised in 1722. " * 9 + "She paid " + ", ".join(str(n) for n in range(2000, 2040)) + " reis.")
        self.assertEqual(code, 1)
        self.assertIn("baptised in 1722. She paid 2000, 2001", text)
        self.assertEqual(text.count("- line 1, number: "), 30)
        self.assertIn("... and 10 more. The same command with --json lists them all.", text)


class NumberWordTests(unittest.TestCase):
    def test_numbers_in_words(self) -> None:
        for text, figures in {
            "mil e setecentos e vinte e dous annos": "1722 annos", "mil seis centos outenta & quatro": "1684", "twenty-three children": "23 children", "seventeen hundred and four": "1704",
            "one hundred and five": "105", "dois mil e quinhentos reis": "2500 reis", "dous, tres e quatro": "2, 3 e 4", "um filho e uma filha": "um filho e uma filha", "vinte e um": "21",
            "the fourth of May": "the 4 of May", "the ſecond day of May": "the 2 day of May", "the second wife of Ivo": "the second wife of Ivo", "12 dez 1700": "12 dez 1700", "très bien": "très bien", "vinte\ne dois\nx": "22\n\nx",
        }.items():
            with self.subTest(text):
                self.assertEqual(nw.in_figures(text), figures)


if __name__ == "__main__":
    unittest.main()
