#!/usr/bin/env python3
"""Unit & integration regression tests for archivist-harness."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import gedcom_history as gh  # noqa: E402
import harness_io as hio  # noqa: E402
import init_vault as iv  # noqa: E402
import paleo_crop as pc  # noqa: E402
import paleographic_freeze as pf  # noqa: E402
import research_tasks as rt  # noqa: E402
import steward as st  # noqa: E402
import vault_index as vi  # noqa: E402


class HarnessTestSuite(unittest.TestCase):
    def test_multithreaded_file_lock_no_lost_updates(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "counter.json"
            hio.write_json_atomic(target, {"n": 0})

            def worker():
                for _ in range(10):
                    with hio.file_lock(target, timeout=5.0):
                        cur = hio.read_json(target)["n"]
                        hio.write_json_atomic(target, {"n": cur + 1})

            threads = [threading.Thread(target=worker) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(hio.read_json(target)["n"], 40)

    def test_archive_trap_detection(self):
        hits = hio.detect_archive_traps("Inspect parish code MMV07 next")
        self.assertTrue(any(h["correction"] == "MMV05" for h in hits))

    def test_paleographic_freeze_anti_dilution_blind_and_gates(self):
        with tempfile.TemporaryDirectory() as td:
            v = Path(td) / "vault"
            iv.initialize_vault(v, demo=False)
            sha1 = "1" * 64
            sha2 = "2" * 64

            # Sub-frontier model must fail --strict-preflight
            res_flash = pf.check_preflight(v, span_id="SP1", image_sha256=sha1, model_id="Gemini 3.8 Flash", strict_preflight=True)
            self.assertFalse(res_flash["eligible"])
            self.assertEqual(res_flash["tier"], "tier_2_sub_frontier")

            # Record first Tier-1 attempt (Gemini 4 Neon)
            pf.record_attempt(
                v, span_id="SP1", source_id="S1", image_sha256=sha1, model_id="Gemini 4 Neon",
                reading="Silva", technique="3x CLAHE crop + same-scribe exemplars",
                confidence_level="medium", confidence_score=0.65, confidence_rationale="Faded tail stroke",
                field_scope="Entry 3 surname 'Silva/Sousa' [Silva|Sousa] pass 1",
            )
            # Same family blocked on second attempt
            dup = pf.check_preflight(v, span_id="SP1", image_sha256=sha1, model_id="Gemini 3.1 Pro", strict_preflight=True)
            self.assertFalse(dup["eligible"])

            # Blind packet sanitizes bracketed guesses and quotes
            pkt = pf.generate_blind_packet(v, span_id="SP1", for_family="anthropic-claude-frontier")
            self.assertTrue(pkt["field_scope_sanitized"])
            self.assertNotIn("Sousa", pkt["blind_scope"])

            # Second independent Tier-1 family disagrees -> auto-freeze
            out2 = pf.record_attempt(
                v, span_id="SP1", source_id="S1", image_sha256=sha1, model_id="Claude Opus 5.5",
                reading="Sousa", technique="3x CLAHE crop + allograph check",
                confidence_level="medium", confidence_score=0.61, confidence_rationale="No nasal tilde",
            )
            self.assertEqual(out2["span"]["status"], "frozen")

            # Same-SHA unfreeze attempt fails; distinct-SHA better_capture succeeds
            with self.assertRaises(ValueError):
                pf.unfreeze_span(v, span_id="SP1", gate="better_capture", justification="Retry same image", new_image_sha256=sha1)
            unf = pf.unfreeze_span(
                v, span_id="SP1", gate="better_capture", justification="Higher-DPI archival rescan", new_image_sha256=sha2, word_px_before=40, word_px_now=140,
            )
            self.assertEqual(unf["status"], "needs_second_frontier")

    def test_gedcom_reverse_patch_and_firewall(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            before = d / "before.ged"
            after = d / "after.ged"
            patch = d / "after.ged.patch.gz"
            b_txt = "0 @I1@ INDI\n1 NAME Joao /Silva/\n1 BIRT\n2 DATE 1750\n0 TRLR\n"
            a_txt = "0 @I1@ INDI\n1 NAME Joao /Silva/\n1 BIRT\n2 DATE 1752\n0 @I2@ INDI\n1 NAME Missing /Link/\n1 FAMC @F99@\n0 TRLR\n"
            before.write_text(b_txt, encoding="utf-8")
            after.write_text(a_txt, encoding="utf-8")

            # Broken FAMC pointer rejected by audit
            rep = gh.audit_gedcom(after)
            self.assertFalse(rep["clean"])
            self.assertTrue(any("@F99@" in e for e in rep["broken_pointers"]))

            # Valid edit produces bit-exact patch
            good_after = d / "good_after.ged"
            good_after.write_text("0 @I1@ INDI\n1 NAME Joao /Silva/\n1 BIRT\n2 DATE 1752\n0 TRLR\n", encoding="utf-8")
            sb = gh.stage_b_preflight(before_path=before, after_path=good_after, patch_out=patch)
            self.assertTrue(sb["pass"])
            restored = gh.reconstruct_before(good_after, patch)
            self.assertEqual(restored.decode("utf-8"), b_txt)

            # Public privacy check blocks modern birth date and email
            pub = d / "pub.ged"
            pub.write_text("0 @I1@ INDI\n1 NAME Living /Person/\n1 BIRT\n2 DATE 1992\n1 NOTE user@example.com\n0 TRLR\n", encoding="utf-8")
            pub_rep = gh.audit_gedcom(pub, public_check=True)
            self.assertFalse(pub_rep["clean"])
            self.assertGreaterEqual(len(pub_rep["privacy_hits"]), 2)

    def test_task_leases_and_expired_reconcile(self):
        with tempfile.TemporaryDirectory() as td:
            v = Path(td) / "vault"
            iv.initialize_vault(v, demo=False)
            c1 = rt.claim_task(v, owner="scout-1", question="Check River Parish", resources=["canonical"], hours=1.0)
            with self.assertRaises(PermissionError):
                rt.claim_task(v, owner="scout-2", question="Edit tree", resources=["canonical"], hours=1.0)
            # Live lease cannot be reconciled expired
            with self.assertRaises(PermissionError):
                rt.reconcile_expired(v, task_id=c1["task"]["task_id"], reconciler="steward", result="stale")
            rt.release_task(v, task_id=c1["task"]["task_id"], token=c1["token"], outcome="changed", result="One birth date in the tree was corrected.")
            self.assertEqual(rt.get_status(v)["active"], [])

    def test_storage_bloat_audit_and_demo_eval(self):
        with tempfile.TemporaryDirectory() as td:
            v = Path(td) / "vault"
            iv.initialize_vault(v, demo=True)
            self.assertTrue(pc.audit_storage(v)["clean"])
            (v / "old.ged.before").write_text("bloat", encoding="utf-8")
            self.assertFalse(pc.audit_storage(v)["clean"])

        eval_res = st.run_eval()
        self.assertEqual(eval_res["composite_score"], 100.0)
        self.assertIn("nothing about your research", eval_res["meaning"])
        with mock.patch.object(st.gh, "audit_gedcom_bytes", return_value={"clean": True, "structure_ok": True}):
            self.assertEqual(st.run_eval()["pillars"]["gedcom_firewall"], 0.0)


if __name__ == "__main__":
    unittest.main()
