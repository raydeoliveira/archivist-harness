"""Tests for the ledger of readings. All passages and readings are invented."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import init_vault as iv  # noqa: E402
import paleographic_freeze as pf  # noqa: E402

CROP, PAGE = "c" * 64, "d" * 64
GEMINI, CLAUDE, GPT = "Gemini 4 Neon", "Claude Fable 5.2", "GPT-5.5"
GEMINI_FAMILY, CLAUDE_FAMILY = "google-gemini-frontier", "anthropic-claude-frontier"
SCOPE = "Baptism of Rosa Papoila, 4 May 1761, act 3, line 2, earlier read as 1751 by another agent"


class LedgerCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.vault = Path(folder.name) / "vault"
        iv.initialize_vault(self.vault)

    def read(self, model: str, reading: str, *, span: str = "P1", sha: str = CROP, level: str = "high", **more) -> dict:
        return pf.record_attempt(
            self.vault, span_id=span, source_id="CNT14/3", image_id="m0012", image_sha256=sha, model_id=model, reading=reading,
            technique="3x crop", confidence_level=level, confidence_rationale="clear ink", field_scope=SCOPE,
            master_path="primaries/CNT14_3_m0012.jpg", **more,
        )["span"]

    def may_read(self, model: str, *, span: str = "P1", sha: str = CROP, **more) -> bool:
        return pf.check_preflight(self.vault, span_id=span, image_sha256=sha, model_id=model, **more)["eligible"]

    def run_tool(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = pf.main([*argv, "--vault", str(self.vault)])
        return code, out.getvalue()


class ReadingTests(LedgerCase):
    def test_two_readers_who_agree_do_not_settle_a_passage(self) -> None:
        for level in ("high", "medium"):
            with self.subTest(level):
                span = level
                self.read(GEMINI, "1761", span=span, level=level)
                result = self.read(CLAUDE, "1761", span=span, level=level)
                self.assertEqual(result["status"], "agreed_not_settled")
                self.assertIn("another record", result["freeze_reason"])
                self.assertFalse(self.may_read(GPT, span=span))

    def test_no_reading_is_preferred_while_two_differ(self) -> None:
        first = self.read(CLAUDE, "1751", level="medium")
        self.assertEqual(first["authoritative_assessment"]["default_reading"], "1751")
        second = self.read(GEMINI, "1761", level="high")
        self.assertEqual(second["status"], "frozen")
        self.assertEqual(second["authoritative_assessment"], {"default_reading": "", "disputed": True, "candidates": ["1751", "1761"]})

    def test_a_closed_picture_stays_closed_under_a_new_name(self) -> None:
        self.read(GEMINI, "1761")
        self.read(CLAUDE, "1751")
        verdict = pf.check_preflight(self.vault, span_id="A-NEW-NAME", image_sha256=CROP.upper(), model_id=GPT)
        self.assertFalse(verdict["eligible"])
        self.assertEqual(verdict["closed_on_this_picture"], ["P1"])
        self.assertTrue(self.may_read(GPT, span="ANOTHER-PASSAGE", other_than=("P1",)))
        self.assertTrue(self.may_read(GPT, span="A-NEW-NAME", sha=PAGE))

    def test_one_family_reads_a_picture_once(self) -> None:
        self.read(GEMINI, "1761")
        self.assertFalse(self.may_read("Gemini 3.5 Pro"))
        with self.assertRaisesRegex(PermissionError, "already recorded"):
            self.read("Gemini 3.5 Pro", "1751")

    def test_a_number_for_confidence_is_optional_and_the_second_candidate_is_kept(self) -> None:
        attempt = self.read(GEMINI, "1761", could_also_be="1751")["frontier_attempts"][0]
        self.assertIsNone(attempt["confidence_score"])
        self.assertEqual(attempt["could_also_be"], "1751")

    def test_strong_and_weak_readers(self) -> None:
        strong = ("claude-fable-5-2", "Claude Opus 5.6", "claude-opus-4-1-20250805", "Gemini 4 Neon", "gemini-3-pro-20260101", "Gemini 5 Argon", "GPT-5", "GPT-8", "o3")
        weak = ("claude-sonnet-5-6", "claude-haiku-5-5", "Gemini 3.8 Flash", "gpt-5.2-mini", "gpt-4o", "gpt-oss-20b", "o4-mini", "Kraken", "my own model", "")
        for model, expected in [(m, True) for m in strong] + [(m, False) for m in weak]:
            with self.subTest(model):
                self.assertEqual(pf.classify_model(model)[1] == pf.STRONG_TIER, expected)


class BlindPacketTests(LedgerCase):
    def test_what_is_sent_gives_nothing_away(self) -> None:
        self.read(GEMINI, "1761")
        packet = pf.generate_blind_packet(self.vault, span_id="P1", for_family=CLAUDE_FAMILY)
        sent = packet["neutral_prompt"] + packet["send_as"]
        for secret in ("Rosa", "Papoila", "1761", "1751", "May", "aptism", "P1", "CNT14", "m0012", "jpg", CROP[:12], "Gemini"):
            self.assertNotIn(secret, sent)
        self.assertIn("act 3 line 2", sent)
        self.assertIn("Send only neutral_prompt", packet["keep_to_yourself"])

    def test_no_packet_for_a_closed_passage_or_a_family_that_has_read_it(self) -> None:
        self.read(GEMINI, "1761")
        with self.assertRaisesRegex(PermissionError, "already ran"):
            pf.generate_blind_packet(self.vault, span_id="P1", for_family=GEMINI_FAMILY)
        self.read(CLAUDE, "1751")
        with self.assertRaisesRegex(PermissionError, "already frozen"):
            pf.generate_blind_packet(self.vault, span_id="P1", for_family="openai-gpt-frontier")


class SettleTests(LedgerCase):
    def setUp(self) -> None:
        super().setUp()
        self.read(GEMINI, "1761")
        self.read(CLAUDE, "1751")

    def settle(self, source: str, anchor: str = "Class_H") -> dict:
        return pf.settle_by_anchor(self.vault, span_id="P1", anchor_class=anchor, reading="1761", source_ref=source)

    def test_another_reader_is_no_proof(self) -> None:
        for source in (
            "second model reading of the same image", "Claude and Gemini agree", "third independent reader, high confidence",
            "consensus of two frontier models", "converged readings", f"picture {CROP}", "letter count and shape by the same hand", "",
        ):
            with self.subTest(source), self.assertRaises(ValueError):
                self.settle(source)

    def test_another_record_settles_and_the_reading_becomes_the_default(self) -> None:
        span = self.settle("Baptisms 1760-1765, f. 24r: act 2 is of 1 May 1761 and act 4 of 9 May 1761", "Class_F")
        self.assertEqual(span["status"], "settled_by_anchor")
        self.assertEqual(span["authoritative_assessment"]["default_reading"], "1761")
        self.assertFalse(self.may_read(GPT))
        self.settle("Marriages 1785, f. 3: aged 24", "Class_K")
        self.assertEqual(len(pf.load_ledger(self.vault)["spans"][0]["earlier_resolutions"]), 1)

    def test_old_settlements_that_rest_on_a_reader_are_reported(self) -> None:
        ledger = pf.load_ledger(self.vault)
        ledger["spans"][0] |= {"status": "settled_by_anchor", "anchor_resolution": {"source_ref": "second frontier reading, high confidence"}}
        ledger["spans"].append({"span_id": "OLD", "source_id": "X", "image_sha256": PAGE, "status": "settled_by_consensus"})
        pf.save_ledger(self.vault, ledger)
        self.assertEqual([i["span_id"] for i in pf.audit_drift(self.vault)["issues"]], ["P1"])
        self.assertFalse(self.may_read(GPT, span="OLD", sha=PAGE))


class UnfreezeTests(LedgerCase):
    def setUp(self) -> None:
        super().setUp()
        self.read(GEMINI, "1761")
        self.read(CLAUDE, "1751")

    def unfreeze(self, gate: str, **more) -> dict:
        return pf.unfreeze_span(self.vault, span_id="P1", gate=gate, justification="new scan ordered from the archive", **more)

    def test_a_better_picture_shows_the_word_wider(self) -> None:
        for before, now in ((0, 0), (0, 140), (140, 140), (140, 40)):
            with self.subTest(now=now), self.assertRaisesRegex(ValueError, "wider in pixels"):
                self.unfreeze("better_capture", new_image_sha256=PAGE, word_px_before=before, word_px_now=now)
        with self.assertRaisesRegex(ValueError, "same image"):
            self.unfreeze("better_capture", new_image_sha256=CROP, word_px_before=40, word_px_now=140)
        span = self.unfreeze("better_capture", new_image_sha256=PAGE, word_px_before=40, word_px_now=140)
        self.assertEqual((span["status"], span["image_sha256"]), (pf.OPEN, PAGE))
        self.assertTrue(self.may_read(GEMINI, sha=PAGE))
        self.assertFalse(self.may_read(GEMINI))

    def test_a_stronger_reader_opens_it_but_the_same_model_stays_out(self) -> None:
        span = self.unfreeze("frontier_advance")
        self.assertEqual(span["unfreeze_history"][0]["earlier_status"], "frozen")
        self.assertTrue(self.may_read("Gemini 5 Argon"))
        self.assertFalse(self.may_read(GEMINI))

    def test_another_record_settles_and_does_not_open(self) -> None:
        with self.assertRaisesRegex(ValueError, "Use settle"):
            self.unfreeze("external_evidence")


class CommandLineTests(LedgerCase):
    def test_a_wrong_vault_is_an_error_for_every_command(self) -> None:
        self.vault = self.vault / "nowhere"
        for argv in (
            ("check", "--span-id", "X", "--image-sha256", CROP, "--model", GEMINI), ("summary",), ("audit-drift",), ("list",),
            ("blind-packet", "--span-id", "X", "--for-family", CLAUDE_FAMILY),
        ):
            with self.subTest(argv[0]):
                code, text = self.run_tool(*argv)
                self.assertEqual(code, 2)
                self.assertIn("NOT DONE: There is no vault folder", text)

    def test_a_damaged_ledger_is_an_error_and_not_an_open_passage(self) -> None:
        for damaged in ("[]", "{}", '{"spans": [{}]}', '{"spans": [{"span_id": "P1", "frontier_attempts": [3]}]}'):
            pf.ledger_path(self.vault).write_text(damaged, encoding="utf-8")
            code, text = self.run_tool("check", "--span-id", "X", "--image-sha256", CROP, "--model", GEMINI)
            self.assertEqual(code, 2)
            self.assertRegex(text, r"^NOT DONE: .*[Rr]epair or restore")

    def test_a_weak_model_is_refused_without_any_option(self) -> None:
        argv = ("check", "--span-id", "X", "--image-sha256", CROP, "--model", "claude-haiku-5-5")
        self.assertEqual(self.run_tool(*argv)[0], 2)
        self.assertEqual(self.run_tool(*argv, "--no-strict-preflight")[0], 0)

    def test_a_refusal_is_one_sentence(self) -> None:
        self.read(GEMINI, "1761")
        code, text = self.run_tool("settle", "--span-id", "P1", "--anchor-class", "Class_H", "--reading", "1761", "--source-ref", "Claude agrees")
        self.assertEqual(code, 2)
        self.assertTrue(text.startswith("NOT DONE: "))
        self.assertEqual(len(text.splitlines()), 1)
        code, text = self.run_tool("list", "--status", pf.OPEN)
        self.assertEqual((code, json.loads(text)[0]["span_id"]), (0, "P1"))


if __name__ == "__main__":
    unittest.main()
