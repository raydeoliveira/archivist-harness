import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import harness_io as hio  # noqa: E402


class VerifiedReadTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "register notes.md"
        self.path.write_bytes(b"baptism of 1712")

    def test_a_short_read_is_retried_until_it_is_whole(self) -> None:
        reads = mock.patch.object(hio, "_read_once", side_effect=[b"", b"bapt", b"baptism of 1712"])
        with reads as fake:
            self.assertEqual(hio.read_verified(self.path, wait=0), b"baptism of 1712")
        self.assertEqual(fake.call_count, 3)

    def test_a_read_that_stays_short_raises_and_says_the_file_is_not_empty(self) -> None:
        with mock.patch.object(hio, "_read_once", return_value=b""):
            with self.assertRaises(hio.ShortReadError) as caught:
                hio.read_verified(self.path, attempts=3, wait=0)
        self.assertIn("0 of 15 bytes", str(caught.exception))
        self.assertIn("NOT empty", str(caught.exception))

    def test_a_truly_empty_file_is_returned_as_empty(self) -> None:
        self.path.write_bytes(b"")
        self.assertEqual(hio.read_verified(self.path, wait=0), b"")

    def test_a_hash_is_never_taken_from_a_short_read(self) -> None:
        with mock.patch.object(hio, "_hash_once", return_value=("e3b0c442", 0)), mock.patch.object(hio, "READ_WAIT_SECONDS", 0):
            with self.assertRaises(hio.ShortReadError):
                hio.sha256_file(self.path)

    def test_an_empty_state_file_is_an_error_and_not_a_fresh_start(self) -> None:
        self.path.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "holds no data"):
            hio.read_json(self.path, {})
        self.assertEqual(hio.read_json(self.path.with_name("absent.json"), {"a": 1}), {"a": 1})


class HiddenPartTests(unittest.TestCase):
    def test_comments_scripts_and_styles_go_and_everything_else_stays(self) -> None:
        for page, left, left_in_a_text in (
            ("ab<!-- x -->cd", "ab·cd", "ab·cd"), ("<!-- a --><!-- b -->c", "··c", "··c"), ("a<!-- b", "a<!-- b", "a<!-- b"),
            ("a<style>b</STYLE >c", "a·c", "a<style>b</STYLE >c"), ("a<!-- <script> -->b<script>c</script>d", "a·b·d", "a·b<script>c</script>d"),
            ("<script>'<!--'</script>a-->b", "·a-->b", "<script>'·b"), ("<script>a<!-- b -->c", "<script>a·c", "<script>a·c"), ("<script>a</style>b</script>c", "·c", "<script>a</style>b</script>c"),
            ("<!-- a <!-- b --> c --> d", "· c --> d", "· c --> d"), ("<scripture>a</scripture>", "<scripture>a</scripture>", "<scripture>a</scripture>"),
        ):
            with self.subTest(page):
                self.assertEqual([hio.without_hidden_parts(page, lambda part: "·", scripts=scripts) for scripts in (True, False)], [left, left_in_a_text])


class AtomicWriteTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "tasks.json"
        self.path.write_bytes(b"x" * 1000)

    def test_empty_blank_and_much_smaller_payloads_are_refused(self) -> None:
        for payload in (b"", b"{}\n", b"[]", b"null\n", b"y" * 499):
            with self.subTest(payload=payload[:10]), self.assertRaisesRegex(hio.UnsafeWriteError, "Refused to replace 1,000"):
                hio.write_bytes_atomic(self.path, payload)
        with self.assertRaises(hio.UnsafeWriteError):
            hio.write_json_atomic(self.path, {})
        self.assertEqual(self.path.read_bytes(), b"x" * 1000)
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ["tasks.json"])

    def test_a_loss_is_possible_only_when_it_is_asked_for(self) -> None:
        hio.write_bytes_atomic(self.path, b"y" * 500)
        hio.write_bytes_atomic(self.path, b"", allow_shrink=True)
        self.assertEqual(self.path.read_bytes(), b"")
        hio.write_json_atomic(self.path, {})
        self.assertEqual(hio.read_json(self.path), {})

    def test_a_stale_expected_hash_is_refused(self) -> None:
        read_hash = hio.sha256_file(self.path)
        self.path.write_bytes(b"z" * 1000)
        with self.assertRaisesRegex(hio.UnsafeWriteError, "changed since you read it"):
            hio.write_bytes_atomic(self.path, b"w" * 1000, expected_sha256=read_hash)
        hio.write_bytes_atomic(self.path, b"w" * 1000, expected_sha256=hio.sha256_file(self.path).upper())
        self.assertEqual(self.path.read_bytes(), b"w" * 1000)

    @unittest.skipIf(os.name == "nt", "POSIX file modes")
    def test_a_shared_file_keeps_its_permissions(self) -> None:
        self.path.chmod(0o664)
        hio.write_bytes_atomic(self.path, b"y" * 1000)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o664)

    def test_the_vault_default_is_the_same_for_the_cli_and_the_mcp_server(self) -> None:
        with mock.patch.dict(os.environ, {"ARCHIVIST_VAULT": "/tmp/family vault"}):
            self.assertEqual(hio.extract_vault_arg(["list"]), ("/tmp/family vault", ["list"]))
            self.assertEqual(hio.extract_vault_arg(["--vault=here", "list"]), ("here", ["list"]))


if __name__ == "__main__":
    unittest.main()
