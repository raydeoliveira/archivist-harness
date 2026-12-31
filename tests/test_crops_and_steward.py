"""Tests for crops of page pictures, for the audit of a vault and for its first files."""
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import harness_io as hio  # noqa: E402
import init_vault as iv  # noqa: E402
import paleo_crop as pc  # noqa: E402
import research_tasks as rt  # noqa: E402
import steward as st  # noqa: E402

HAS_PILLOW = importlib.util.find_spec("PIL") is not None
needs_pillow = unittest.skipUnless(HAS_PILLOW, "Pillow is not installed")


class VaultCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.vault = Path(folder.name) / "vault"
        iv.initialize_vault(self.vault)
        patch = mock.patch.object(pc, "EPHEMERAL_DIR", Path(folder.name) / "crops")
        patch.start()
        self.addCleanup(patch.stop)

    def run_tool(self, tool, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = tool.main([*argv, "--vault", str(self.vault)])
        return code, out.getvalue()


class CropTests(VaultCase):
    def page(self, name: str = "page.png") -> str:
        """A grainy page of which the right half lies in shadow. Ink stands in the first 4 of every 16 columns."""
        from PIL import Image

        grain = random.Random(1)
        dots = bytes(
            (200 if x < 320 else 70) - (25 if x % 16 < 4 else 0) + round(grain.gauss(0, 6)) for _ in range(320) for x in range(640)
        )
        Image.frombytes("L", (640, 320), dots).save(self.vault / "primaries" / name)
        return f"primaries/{name}"

    def crop(self, bbox: str = "0,0,1,1", **more) -> dict:
        return pc.make_crop_spec(self.vault, master_rel=self.page(), bbox_raw=bbox, **more)["ephemeral"]

    def test_the_name_of_a_crop_holds_its_place_on_the_page(self) -> None:
        spec = {"master_sha256": "a" * 64, "enhance": "none", "scale": 3.0}
        names = {pc._crop_name(spec | {"bbox": box}) for box in ([0, 0, 1, 0.5], [0, 0.5, 1, 1], [10, 20, 300, 400])}
        self.assertEqual(len(names), 3)

    @needs_pillow
    def test_two_crops_of_one_page_do_not_overwrite_each_other(self) -> None:
        first, second = self.crop("0,0,0.5,1"), self.crop("0.5,0,1,1")
        self.assertNotEqual(first["path"], second["path"])
        self.assertTrue(Path(first["path"]).exists() and Path(second["path"]).exists())

    @needs_pillow
    def test_the_plain_crop_is_the_default_and_clahe_lifts_a_dark_half(self) -> None:
        from PIL import Image

        def contrast(drawn: dict) -> float:
            """Between ink and paper in the dark half."""
            columns = Image.open(drawn["path"]).convert("L").resize((640, 1), Image.Resampling.BOX).tobytes()
            ink, paper = [columns[x] for x in range(320, 640) if x % 16 < 4], [columns[x] for x in range(320, 640) if x % 16 >= 4]
            return sum(paper) / len(paper) - sum(ink) / len(ink)

        plain, stretched, local = (self.crop(scale=1.0, **more) for more in ({}, {"enhance": "autocontrast"}, {"enhance": "clahe"}))
        self.assertAlmostEqual(contrast(plain), 25, delta=2)
        self.assertGreater(contrast(local), 1.5 * contrast(stretched))
        self.assertGreater(contrast(stretched), 1.2 * contrast(plain))
        self.assertEqual(local["pixels"], [640, 320])

    @needs_pillow
    def test_a_recipe_draws_the_same_crop_and_only_from_its_own_scan(self) -> None:
        spec = pc.make_crop_spec(self.vault, master_rel=self.page(), bbox_raw="0,0,0.5,0.5", spec_out="crops/one.json")
        first = Path(spec["ephemeral"]["path"]).read_bytes()
        self.assertEqual(Path(pc.materialize(self.vault, "crops/one.json")["path"]).read_bytes(), first)
        (self.vault / "primaries" / "page.png").write_bytes(b"another picture")
        with self.assertRaisesRegex(RuntimeError, "not the scan of this recipe"):
            pc.materialize(self.vault, "crops/one.json")

    @needs_pillow
    def test_a_box_outside_the_picture_is_refused(self) -> None:
        for box in ("0,0,700,100", "0.5,0.5,0.1,0.9", "1,2,3", "-1,0,1,1"):
            with self.subTest(box), self.assertRaises(ValueError):
                self.crop(box)

    def test_missing_files_are_named(self) -> None:
        for argv in (("crop", "--master", "primaries/none.jpg", "--bbox", "0,0,1,1"), ("materialize", "--spec", "crops/none.json")):
            with self.subTest(argv[0]):
                code, text = self.run_tool(pc, *argv)
                self.assertEqual(code, 2)
                self.assertIn("NOT DONE", text)


class StewardTests(VaultCase):
    def test_the_exit_code_says_whether_problems_were_found(self) -> None:
        self.assertEqual(self.run_tool(st, "audit")[0], 0)
        (self.vault / "old.ged.before").write_text("x" * 50, encoding="utf-8")
        self.assertEqual(self.run_tool(pc, "audit-storage")[0], 1)
        self.assertEqual(self.run_tool(st, "audit")[0], 1)
        self.assertEqual(self.run_tool(st, "audit", "--fail-on-issues")[0], 2)

    def test_a_planned_run_without_a_result_is_a_problem_and_comes_first(self) -> None:
        rt.expect_run(self.vault, what="Second reading of images 1-22", by="2099-01-03")
        before = st.run_audit(self.vault)
        data = rt.load_tasks(self.vault)
        data["tasks"][0]["until_utc"] = "2026-01-03T23:59:59Z"
        hio.write_json_atomic(self.vault / "tasks.json", data)
        code, text = self.run_tool(st, "audit")
        self.assertEqual((code, list(json.loads(text))[:3]), (1, ["vault", "issues_total", "overdue"]))
        self.assertEqual((before["overdue"], json.loads(text)["issues_total"]), ([], before["issues_total"] + 1))
        self.run_tool(st, "dream")
        report = (self.vault / "Daily_Steward_Dream_Report.md").read_text(encoding="utf-8")
        self.assertIn("planned run without a result, due 2026-01-03T23:59:59Z: Second reading of images 1-22", report)

    def test_a_wrong_vault_is_an_error(self) -> None:
        self.vault = self.vault / "nowhere"
        for command in ("audit", "dream"):
            self.assertEqual(self.run_tool(st, command)[0], 2)

    def test_a_finding_is_entered_when_its_first_lines_say_so(self) -> None:
        notes = {
            "a.md": "# Mill\n\nStatus: entered 2026-01-04", "b.md": "# Mill\n\n**Status:** open", "c.md": "# Mill\n\nNothing about it",
            "integrated_d.md": "old way", "e.md": "- Status: **Entered**",
        }
        for name, text in notes.items():
            (self.vault / "stage_a" / name).write_text(text, encoding="utf-8")
        self.assertEqual(st.run_audit(self.vault)["unintegrated_stage_a"], ["stage_a/b.md", "stage_a/c.md"])

    def test_the_report_can_be_written_every_day(self) -> None:
        for _ in range(2):
            code, text = self.run_tool(st, "dream")
            self.assertEqual(code, 0)
        self.assertIn("Status: entered", Path(json.loads(text)["report_path"]).read_text(encoding="utf-8"))


class FirstFilesTests(VaultCase):
    def test_the_list_of_empty_searches_asks_for_the_limits_of_a_search(self) -> None:
        text = (self.vault / "Negative_Searches.md").read_text(encoding="utf-8")
        for piece in ("covers only these pictures", "first and last picture", "at what size", "What it does not rule out"):
            self.assertIn(piece, text)
        self.assertNotIn("Exhausted", text)

    def test_present_files_are_never_overwritten(self) -> None:
        log = self.vault / "Negative_Searches.md"
        log.write_text("my own log", encoding="utf-8")
        iv.initialize_vault(self.vault, demo=True)
        self.assertEqual(log.read_text(encoding="utf-8"), "my own log")


if __name__ == "__main__":
    unittest.main()
