"""Tests for the check that a printed command was filled in. All families, registers and shelf codes are invented."""
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import acts  # noqa: E402
import book_cards as bc  # noqa: E402
import harness_io as hio  # noqa: E402
import held_pictures as hp  # noqa: E402
import preflight as gate  # noqa: E402
import printed_commands as pc  # noqa: E402
import sample_text as sx  # noqa: E402
from test_documents import PRINTED  # noqa: E402

IN_CAPITALS = r"[A-Z][A-Z]+(?:[ ,-]+[A-Z]+)*"


class SampleTextTests(unittest.TestCase):
    def test_sample_text_and_empty_phrases_are_no_answers(self) -> None:
        for option, texts in {
            "again": ("WHAT IS DIFFERENT THIS TIME", "what is different this time?", "WHAT IS DIFFERENT THIS TIME: full size, images 1-140", "TEXT", "text", "[TEXT]", "<your reason>",
                      "TEXT TEXT TEXT TEXT", "n/a", "N.A.", "none none none none", "Same as above.", "idem", "TBD", "...", "Não se aplica", "again", sx.EXAMPLES["again"]),
            "namesakes": ("WHO ELSE, AND WHY NOT", "who else and why not", "nobody", "none known"),
            "evidence": ("act=CITATION", "act=CITATION 1", "act=CITATION CITATION 1", "act=Baptism of Rosa, CITATION, f. 24", "act=citation", "hamlet=same as above", "CITATION"),
            "against": ("TEXT", "same as above"),
            "register": ("CODE", "code"), "person": ("NAME", "A", "B", "unknown"), "model": ("MODEL", "YOUR-MODEL"), "years": ("FIRST-LAST",), "page": ("PAGE-OR-PICTURE",),
            "question": ("TEXT", "Search CODE, 1700-1710, for NAME"), "resource": ("register:CODE", "FOLDER"), "result": ("none", "Nothing.", "see above"),
            "reading": ("TEXT",), "source_ref": ("THE OTHER RECORD",), "justification": ("WHERE IT COMES FROM",), "file": ("FILE",), "outcome": ("ditto",),
        }.items():
            for text in texts:
                with self.subTest(option, text=text):
                    self.assertIn("nobody can check it", sx.problem_with(option, text))

    def test_an_own_answer_passes(self) -> None:
        for option, texts in {
            "again": ("now at full size, images 1-140", "FULL TEXT SEARCH, NOT THE INDEX", "TODO O LIVRO, PAGINA POR PAGINA", "none of the earlier searches used the spelling Papoyla",
                      "What is different this time: images 61-140, which nobody read"),
            "namesakes": ("none in the tree or in the index of 1690-1720",), "against": ("none", "nothing", "n/a", "-"),
            "evidence": ("act=Baptism, CNT14/3/7, f. 24v, image 12", "name=the same", "date=same year"),
            "register": ("FAMILY BOOK 3", "File 12", "CNT14/3"), "person": ("Rosa Papoila", "@A@", "PAGE", "Na"), "model": ("my own model", "unknown"), "file": ("TEXT.txt",),
            "reading": ("name", "idem", "no", "XXX", "1761"), "could_also_be": ("", "none"), "resource": ("tree.ged", "general", "remote:site"), "result": ("Done.", "Nothing on disk"),
            "outcome": ("nothing", "in_progress"), "coverage": ("checkpoint",), "next": ("none", "continue"),
        }.items():
            for text in texts:
                with self.subTest(option, text=text):
                    self.assertEqual(sx.problem_with(option, text), "")

    def test_the_message_shows_a_filled_in_example(self) -> None:
        self.assertIn(f"For example: --evidence {hio.quoted('act=Baptism of 3 May 1700, CNT14/3/7, f. 24v, image 12')}", sx.problem_with("evidence", "act=CITATION 1"))
        self.assertIn("For example: --years 1700-1710", sx.problem_with("years", "FIRST-LAST"))
        self.assertIn("Do not guess it", sx.problem_with("expected_sha256", "HASH"))
        self.assertIn("or leave --again out. For example:", sx.problem_with("again", "n/a", needed=False))
        with self.assertRaisesRegex(ValueError, "--owner still holds the sample text"):
            sx.refuse(question="Baptisms 1700-1710", owner="NAME")

    def test_the_word_CODE_is_no_name_of_a_book(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            vault = Path(folder)
            for code in ("CODE", "code"):
                for ask in (lambda: acts.new_list(vault, code), lambda: bc.answer(vault, code, values=["years=1681-1717"]), lambda: hp.answer(vault, code, "m0012", [], 1.0)):
                    with self.assertRaisesRegex(ValueError, f"\"{code}\" is no name for a"):
                        ask()
            self.assertEqual(list(vault.iterdir()), [])
            self.assertIn("Made ", acts.new_list(vault, "CNT14/3/7"))

    def test_every_sample_text_that_a_program_or_a_document_prints_is_known(self) -> None:
        found = {(name.replace("_", "-"), text) for name, fact in gate.FACTS.items() if not fact.flag for text in [fact.example]}
        found |= {(name.replace("_", "-"), text) for (_, name), sample in gate._EXAMPLES.items() if name != "titles_out" for text in ([sample] if isinstance(sample, str) else sample)}
        for path in [*(ROOT / "tools").glob("*.py"), *(ROOT / "archivist_harness").glob("*.py")]:
            found |= set(re.findall(rf"--([a-z][a-z0-9-]+)[ =]\\?[\"']?({IN_CAPITALS})\b", path.read_text(encoding="utf-8")))
        for _, command, _ in PRINTED:
            words = pc.words(command)
            found |= {(option[2:], text) for option, text in zip(words, words[1:]) if option.startswith("--") and re.fullmatch(IN_CAPITALS, text)}
        self.assertGreater(len(found), 25)
        for option, text in sorted(found):
            with self.subTest(option=option, text=text):
                self.assertTrue(sx.problem_with(option.replace("-", "_"), text), f"--{option} {text} is printed, but not known as sample text")


if __name__ == "__main__":
    unittest.main()
