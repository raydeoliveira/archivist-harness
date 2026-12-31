"""Tests for the ledger of readings. All passages and readings are invented."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import init_vault as iv  # noqa: E402
import paleographic_freeze as pf  # noqa: E402
import printed_commands as pc  # noqa: E402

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
        for sha, compared in ((PAGE, False), (CROP, True)):
            reason = pf.check_preflight(self.vault, span_id="A-NEW-NAME", image_sha256=sha, model_id=GPT, other_than=("P1",))["reason"]
            self.assertEqual("nothing was compared" not in reason, compared)

    def test_one_family_reads_a_picture_once(self) -> None:
        self.read(GEMINI, "1761")
        self.assertFalse(self.may_read("Gemini 3.5 Pro"))
        with self.assertRaisesRegex(PermissionError, "already recorded"):
            self.read("Gemini 3.5 Pro", "1751")

    def test_a_number_for_confidence_is_optional_and_the_second_candidate_is_kept(self) -> None:
        attempt = self.read(GEMINI, "1761", could_also_be="1751")["frontier_attempts"][0]
        self.assertIsNone(attempt["confidence_score"])
        self.assertEqual(attempt["could_also_be"], "1751")

    def test_the_sample_text_of_a_printed_command_is_no_reading(self) -> None:
        for option, value in (("reading", "TEXT"), ("span", "NAME-OF-THE-PASSAGE"), ("could_also_be", "TEXT"), ("model", "MODEL")):
            with self.subTest(option), self.assertRaisesRegex(ValueError, "still holds the sample text"):
                self.read(**{"model": GEMINI, "reading": "1761", option: value})
        self.read(GEMINI, "1761", could_also_be="none")
        with self.assertRaisesRegex(ValueError, "--for-family"):
            pf.generate_blind_packet(self.vault, span_id="P1", for_family="FAMILY")
        self.read(CLAUDE, "1751")
        with self.assertRaisesRegex(ValueError, "--source-ref still holds"):
            pf.settle_by_anchor(self.vault, span_id="P1", anchor_class="Class_H", reading="1761", source_ref="THE OTHER RECORD")
        code, text = self.run_tool(
            "unfreeze", "--span-id", "P1", "--gate", "better_capture", "--new-image-sha256", PAGE, "--word-px-before", "40", "--word-px-now", "90", "--justification", "WHERE IT COMES FROM")
        self.assertEqual(code, 2)
        self.assertIn("NOT DONE: --justification still holds the sample text", text)

    def test_a_year_outside_the_book_is_refused(self) -> None:
        (self.vault / "books.json").write_text(json.dumps({"CNT14/3/7": {"years": "1683-1715"}, "CNT14/3/8": {"years": "1716-1760"}}), encoding="utf-8")

        def read(reading: str, **more) -> dict:
            return pf.record_attempt(self.vault, **{
                "span_id": "P1", "source_id": "S1", "image_sha256": CROP, "model_id": GEMINI, "reading": reading, "technique": "3x crop",
                "confidence_level": "high", "confidence_rationale": "clear ink", **more})["span"]

        roads = {"source_id": "PT/AUC/PAR/CNT14/003/0007"}, {"image_id": "CNT14-3-7_m0012"}, {"master_path": "primaries/CNT14_3_7/m0012.jpg"}, {"span_id": "CNT14-3-7-m0012-act-3"}
        for kept, road in enumerate(roads):
            with self.subTest(road):
                with self.assertRaisesRegex(ValueError, r"This book covers 1683 to 1715 \(books.json:1\). You read 1671, so"):
                    read("1671", **road)
                self.assertEqual(len(pf.load_ledger(self.vault)["spans"]), kept)
                read("1690", **{"span_id": f"fits {kept}", **road})
        read("mil e seiscentos e oitenta e quatro", source_id="CNT14/3/7", span_id="fits")
        read("1734", source_id="CNT14/3/8", span_id="another book")
        read("1671", span_id="no card")
        for why in ("WHY THIS YEAR STANDS THERE", "none"):
            with self.assertRaisesRegex(ValueError, "--outside-the-book"):
                read("1671", source_id="CNT14/3/7", outside_the_book=why)
        kept = read("1671", source_id="CNT14/3/7", outside_the_book="The act names the older wedding of the parents")["frontier_attempts"][0]
        self.assertEqual((kept["outside_the_book"]["years"], kept["weighed_in_adjudication"]), ([1671], True))
        with self.assertRaisesRegex(ValueError, "You read 1660"):  # the passage knows its book, the caller did not name it
            read("1660", model_id=CLAUDE)

    def test_strong_and_weak_readers(self) -> None:
        strong = ("claude-fable-5-2", "Claude Opus 5.6", "claude-opus-4-1-20250805", "Gemini 4 Neon", "gemini-3-pro-20260101", "Gemini 5 Argon", "GPT-5", "GPT-8", "o3")
        weak = ("claude-sonnet-5-6", "claude-haiku-5-5", "Gemini 3.8 Flash", "gpt-5.2-mini", "gpt-4o", "gpt-oss-20b", "o4-mini", "Kraken", "my own model", "")
        for model, expected in [(m, True) for m in strong] + [(m, False) for m in weak]:
            with self.subTest(model):
                self.assertEqual(pf.classify_model(model)[1] == pf.STRONG_TIER, expected)


class KnewTheAnswerTests(LedgerCase):
    def record(self, model: str, reading: str, **more) -> dict:
        return pf.record_attempt(self.vault, **{
            "span_id": "P1", "source_id": "CNT14/3/7", "image_id": "m0012", "image_sha256": CROP, "model_id": model, "reading": reading, "technique": "3x crop",
            "confidence_level": "high", "confidence_rationale": "clear ink", **more})

    def test_who_knew_the_answer_is_no_second_reader(self) -> None:
        self.record(GEMINI, "1761", knew_the_answer="no")
        result = self.record(CLAUDE, "1761", knew_the_answer="yes")
        self.assertEqual((result["span"]["status"], len(result["span"]["frontier_attempts"]), len(result["span"]["informed_readings"])), (pf.OPEN, 1, 1))
        self.assertIn("who knew the answer confirms nothing", result["note"])
        command = result["note"][result["note"].index("archivist paleo"):]
        self.assertEqual(pc.problem_with(command), "")
        self.assertTrue(self.may_read(CLAUDE))  # another run of the same family may still read it blind
        self.assertEqual(self.record(CLAUDE, "1761", knew_the_answer="no")["span"]["status"], "agreed_not_settled")

    def test_a_first_reading_by_somebody_who_knew_gives_no_default(self) -> None:
        span = self.record(GEMINI, "1761", knew_the_answer="yes")["span"]
        self.assertEqual((span["status"], span["authoritative_assessment"], span["candidate_readings"]), (pf.OPEN, {}, []))

    def test_an_old_command_still_counts_and_is_told_what_is_missing(self) -> None:
        result = self.record(GEMINI, "1761")
        self.assertIn("Add --knew-the-answer yes or no next time", result["note"])
        self.assertTrue(result["span"]["frontier_attempts"][0]["weighed_in_adjudication"])
        self.assertNotIn("note", self.record(CLAUDE, "1761", knew_the_answer="no"))

    def test_only_yes_and_no_are_answers(self) -> None:
        for answer in ("YES-OR-NO", "maybe", "a little"):
            with self.subTest(answer), self.assertRaisesRegex(ValueError, "takes yes or no. Write yes when"):
                self.record(GEMINI, "1761", knew_the_answer=answer)
        argv = ("record-attempt", "--span-id", "P1", "--source-id", "CNT14/3/7", "--image-sha256", CROP, "--model-id", GEMINI, "--reading", "1761",
                "--technique", "3x crop", "--confidence-level", "high", "--confidence-rationale", "clear ink", "--knew-the-answer")
        self.assertEqual(self.run_tool(*argv, "YES-OR-NO")[0], 2)
        self.assertEqual(self.run_tool(*argv, "No")[0], 0)

    def test_the_name_of_a_passage_does_not_tell_the_reading(self) -> None:
        for name, reading, more in (
            ("silva-m0012-act-3", "S[i]lva", {}), ("SYLVA-act-3", "Manoel da Silva", {}), ("act-3-1761", "4 May 1761", {}), ("act-3-1761", "mil e setecentos e sessenta e hum", {}),
            ("act-3-Perez", "Pires", {"could_also_be": "Peres"}), ("rosa-of-act-3", "Rosa, filha de Tomé Papoila", {}),
        ):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "a word of the reading, so the next reader would know the answer") as refused:
                self.record(GEMINI, reading, span_id=name, field_scope="act 3, line 2, surname 'Silva'", **more)
            better = str(refused.exception).split("--span-id ")[1]
            self.assertEqual(better, "CNT14-3-7-image-12-act-3-line-2")
        self.assertEqual(pf.load_ledger(self.vault)["spans"], [])
        self.record(GEMINI, "S[i]lva", span_id=better)
        for name, reading, more in (
            ("vila-nova-act-3", "baptised in Vila Nova", {"source_id": "Vila Nova, baptisms 1700-1710"}), ("father-of-the-child-act-4", "father unknown", {}), ("CNT14-3-7-1700-m0013", "1761", {}),
        ):
            with self.subTest(name):
                self.record(GEMINI, reading, span_id=name, **more)

    def test_an_old_passage_with_a_telling_name_needs_a_plain_answer(self) -> None:
        self.record(GEMINI, "Silva", span_id="P1", knew_the_answer="no")
        ledger = pf.load_ledger(self.vault)
        ledger["spans"][0]["span_id"] = "silva-act-3"
        pf.save_ledger(self.vault, ledger)
        for reading in ("Silva", "Sousa"):
            with self.subTest(reading), self.assertRaisesRegex(ValueError, "holds \"silva\", a word of a reading. Whoever saw the name knew the answer"):
                self.record(CLAUDE, reading, span_id="silva-act-3")
        self.assertEqual(self.record(CLAUDE, "Silva", span_id="silva-act-3", knew_the_answer="yes")["span"]["status"], pf.OPEN)
        self.assertEqual(self.record(CLAUDE, "Silva", span_id="silva-act-3", knew_the_answer="no")["span"]["status"], "agreed_not_settled")
        self.assertIn("a second reader who saw it was not blind", pf.audit_drift(self.vault)["issues"][0]["issue"])

    def test_the_model_that_answered_counts_and_not_the_one_that_was_asked(self) -> None:
        self.record(GEMINI, "1761", knew_the_answer="no")
        weak = self.record(CLAUDE, "1761", knew_the_answer="no", answered_by="claude-haiku-5-5")
        self.assertIn(f"You asked {CLAUDE}, but claude-haiku-5-5 answered.", weak["note"])
        self.assertEqual((weak["span"]["status"], weak["span"]["sub_frontier_notes"][0]["asked_for"]), (pf.OPEN, CLAUDE))
        self.assertEqual(self.record(CLAUDE, "1761", knew_the_answer="no", answered_by="unknown")["span"]["status"], pf.OPEN)
        with self.assertRaisesRegex(PermissionError, "already recorded"):
            self.record(CLAUDE, "1761", knew_the_answer="no", answered_by="Gemini 3.5 Pro")
        done = self.record(GPT, "1761", knew_the_answer="no", answered_by=GPT)
        self.assertNotIn("note", done)
        self.assertEqual(done["span"]["status"], "agreed_not_settled")


class BlindPacketTests(LedgerCase):
    def test_what_is_sent_gives_nothing_away(self) -> None:
        self.read(GEMINI, "1761")
        packet = pf.generate_blind_packet(self.vault, span_id="P1", for_family=CLAUDE_FAMILY)
        sent = packet["neutral_prompt"] + packet["send_as"]
        for secret in ("Rosa", "Papoila", "1761", "1751", "May", "aptism", "P1", "CNT14", "m0012", "jpg", CROP[:12], "Gemini"):
            self.assertNotIn(secret, sent)
        self.assertIn("act 3 line 2", sent)
        self.assertIn("Send only neutral_prompt", packet["keep_to_yourself"])
        self.assertEqual(pc.problem_with(packet["record_with"]), "")
        self.assertIn("--answered-by MODEL --knew-the-answer YES-OR-NO", packet["record_with"])

    def test_no_packet_for_a_closed_passage_or_a_family_that_has_read_it(self) -> None:
        self.read(GEMINI, "1761")
        for the_same in (GEMINI_FAMILY, "gemini", "Google", GEMINI, "Gemini 3.5 Flash"):
            with self.subTest(the_same), self.assertRaisesRegex(PermissionError, f"Family {GEMINI_FAMILY} already ran"):
                pf.generate_blind_packet(self.vault, span_id="P1", for_family=the_same)
        for another in ("claude", "Anthropic", "openai", "deepseek", "Rui"):
            self.assertIn("neutral_prompt", pf.generate_blind_packet(self.vault, span_id="P1", for_family=another))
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
