"""Tests for the search in a vault. All names are invented."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import init_vault as iv  # noqa: E402
import vault_index as vi  # noqa: E402
from test_preflight import short_read_of  # noqa: E402
from test_tree_check import gedcom, person  # noqa: E402


class SearchCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.vault = Path(folder.name) / "vault"
        iv.initialize_vault(self.vault)

    def write(self, name: str, content: str | bytes) -> Path:
        path = self.vault / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def files(self, query: str) -> list[str]:
        return [hit["relpath"] for hit in vi.search_vault(self.vault, query)["results"]]


class NothingFoundTests(SearchCase):
    """An empty answer must mean that the search looked everywhere."""

    def test_a_broken_index_is_an_error_and_can_be_built_again(self) -> None:
        self.write("a.md", "Rosa Papoila")
        vi.db_path_for(self.vault).write_bytes(b"this is not a database" * 50)
        with self.assertRaisesRegex(ValueError, "index is broken"):
            vi.search_vault(self.vault, "Rosa")
        self.assertFalse(vi.verify_index(self.vault)["ok"])
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = vi.main(["search", "Rosa", "--vault", str(self.vault)])
        self.assertEqual(code, 2)
        self.assertIn("Nothing was searched", out.getvalue())
        vi.build_index(self.vault)
        self.assertEqual(self.files("Rosa"), ["a.md"])

    def test_a_table_that_is_gone_is_an_error(self) -> None:
        conn = sqlite3.connect(vi.db_path_for(self.vault))
        conn.execute("DROP TABLE search")
        conn.commit()
        conn.close()
        with self.assertRaisesRegex(ValueError, "index is broken"):
            vi.search_vault(self.vault, "Rosa")

    def test_a_tree_is_always_searched_and_other_large_files_are_named(self) -> None:
        with mock.patch.object(vi, "MAX_TEXT_BYTES", 2000):
            self.write("big.ged", gedcom(*(person(f"I{n}", f"Anselmo /Ventoinha{n}/", "M") for n in range(200))))
            self.write("big.md", "Rosa Papoila\n" * 300)
            self.assertEqual(self.files("Ventoinha199"), ["big.ged"])
            answer = vi.search_vault(self.vault, "Rosa")
        self.assertEqual(answer["count"], 0)
        self.assertEqual(len(answer["not_searched"]), 1)
        self.assertIn("big.md: larger than", answer["not_searched"][0])

    def test_a_file_that_the_cloud_does_not_deliver_is_named_and_read_later(self) -> None:
        path = self.write("a.md", "Rosa Papoila, daughter of the miller")
        with short_read_of(path), mock.patch("time.sleep"):
            self.assertIn("a.md: could not be read", vi.search_vault(self.vault, "miller")["not_searched"][0])
        self.assertEqual(self.files("miller"), ["a.md"])

    def test_an_empty_answer_says_what_it_does_not_prove(self) -> None:
        answer = vi.search_vault(self.vault, "Nobody Atall")
        self.assertEqual(answer["count"], 0)
        self.assertIn("not proof", answer["note"])

    def test_a_query_without_words_and_a_wrong_vault_are_errors(self) -> None:
        with self.assertRaisesRegex(ValueError, "no word"):
            vi.search_vault(self.vault, " - ? ")
        for call in (vi.build_index, vi.verify_index, lambda vault: vi.search_vault(vault, "Rosa")):
            with self.assertRaisesRegex(FileNotFoundError, "no vault folder"):
                call(self.vault / "nowhere")


class FreshnessTests(SearchCase):
    def test_the_index_follows_new_changed_and_deleted_files(self) -> None:
        note = self.write("a.md", "Rosa Papoila")
        self.assertEqual(self.files("Rosa"), ["a.md"])
        note.write_text("Joana Papoila, not the other one", encoding="utf-8")
        self.write("b.md", "Rosa Moleira")
        self.assertEqual(self.files("Rosa"), ["b.md"])
        self.assertEqual(self.files("Joana"), ["a.md"])
        note.unlink()
        self.assertEqual(vi.verify_index(self.vault)["stale_files"], ["a.md"])
        self.assertEqual(self.files("Joana"), [])

    def test_an_index_that_cannot_be_written_is_a_clear_refusal(self) -> None:
        (self.vault / "research_index.sqlite").unlink()
        full = mock.patch("vault_index._add_file", side_effect=sqlite3.OperationalError("database or disk is full"))
        for call in (vi.build_index, iv.initialize_vault, lambda vault: vi.search_vault(vault, "Rosa")):
            with full, self.assertRaisesRegex(OSError, "could not be written into .*vault .database or disk is full.. Is the disk full"):
                call(self.vault)
        self.assertEqual([path.name for path in self.vault.glob("*research_index*")], [])
        self.assertEqual(self.files("Negative"), ["Negative_Searches.md"])

    def test_the_unfinished_index_of_a_killed_program_is_deleted(self) -> None:
        ended = subprocess.Popen([sys.executable, "-c", ""])
        ended.wait()
        for call in (lambda: vi.build_index(self.vault), lambda: vi.search_vault(self.vault, "Rosa")):
            left = [self.vault / f".research_index.sqlite.{pid}.tmp{more}" for pid in (ended.pid, os.getppid()) for more in ("", "-journal")]
            for file in left:
                file.write_bytes(b"unfinished")
            call()
            self.assertEqual([file.exists() for file in left], [False, False, True, True])  # the second program still runs

    def test_an_index_of_an_older_version_is_built_again(self) -> None:
        self.write("a.md", "Rosa Papoila")
        vi.db_path_for(self.vault).unlink()
        conn = sqlite3.connect(vi.db_path_for(self.vault))
        conn.execute("CREATE TABLE meta (relpath TEXT PRIMARY KEY, sha256 TEXT, bytes INTEGER, role TEXT)")
        conn.commit()
        conn.close()
        self.assertEqual(self.files("Rosa"), ["a.md"])


class AnswerTests(SearchCase):
    def test_every_script_can_be_searched(self) -> None:
        self.write("a.md", "Иван Соколов\n王大明之子孫王小明\nשלום\nΜαρία\nJoão da Conceição")
        for query in ("Соколов", "大明", "王大明之子孫", "王", "שלום", "Μαρια", "joao conceicao"):
            with self.subTest(query):
                self.assertEqual(self.files(query), ["a.md"])

    def test_the_answer_shows_the_line_that_fits(self) -> None:
        self.write("a.md", "\n".join([*(f"line {n}" for n in range(1, 30)), "Rosa Papoila, 4 May 1761"]))
        hit = vi.search_vault(self.vault, "Papoila")["results"][0]
        self.assertEqual(hit["line"], 30)
        self.assertIn("4 May 1761", hit["excerpt"])

    def test_a_person_in_a_tree_is_found_as_one_record(self) -> None:
        people = [person(f"I{n}", f"Anselmo /Ventoinha{n}/", "M", f"BIRT {1700 + n}") for n in range(40)]
        self.write("t.ged", gedcom(*people))
        hit = vi.search_vault(self.vault, "Ventoinha7 1707")["results"][0]
        self.assertEqual((hit["relpath"], hit["start_line"]), ("t.ged", 3 + 7 * 5))
        self.assertNotIn("note", vi.search_vault(self.vault, "Ventoinha7 1707"))
        self.assertIn("No entry holds all the words", vi.search_vault(self.vault, "Ventoinha7 1720")["note"])

    def test_a_name_cut_by_a_conc_line_is_found(self) -> None:
        self.write("t.ged", b"0 HEAD\n1 CHAR UTF-8\n0 @I1@ INDI\n1 NOTE Rosa Concei\xc3\n2 CONC \xa7\xc3\xa3o\n0 TRLR\n")
        self.assertEqual(self.files("Conceição"), ["t.ged"])

    def test_other_places_in_the_same_file_are_listed(self) -> None:
        self.write("a.md", "\n".join("Rosa Papoila" if n in (1, 200, 400) else "-" for n in range(1, 500)))
        hit = vi.search_vault(self.vault, "Papoila")["results"][0]
        self.assertGreaterEqual(hit["places_in_file"], 3)
        self.assertEqual(json.dumps(hit["other_lines"]), json.dumps(sorted(hit["other_lines"])))


if __name__ == "__main__":
    unittest.main()
