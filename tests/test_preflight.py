"""Tests for the gate `archivist before`. All families, registers and shelf codes are invented."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import harness_io as hio  # noqa: E402
import init_vault as iv  # noqa: E402
import paleographic_freeze as pf  # noqa: E402
import preflight as gate  # noqa: E402
import printed_commands as pc  # noqa: E402
import research_tasks as rt  # noqa: E402
from test_tree_check import family, gedcom, person  # noqa: E402


def png(width: int, height: int, mark: str = "") -> bytes:
    """The start of a PNG picture; enough for a hash and a size."""
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", width, height) + b"\x08\x00\x00\x00\x00" + mark.encode()


def whole(*records: str) -> bytes:
    """A GEDCOM file in which every family link stands on both sides."""
    back: dict[str, list[str]] = {}
    for record in records:
        if record.split()[2] == "FAM":
            for line in record.splitlines():
                _, tag, value = (line.split(" ", 2) + ["", ""])[:3]
                if tag in ("HUSB", "WIFE", "CHIL"):
                    back.setdefault(value, []).append(f"1 {'FAMC' if tag == 'CHIL' else 'FAMS'} {record.split()[1]}")
    return gedcom(*("\n".join([record, *back.get(record.split()[1], [])]) for record in records))


def short_read_of(path: Path):
    """The cloud folder delivers only the first bytes of this one file."""
    real = hio._read_once
    return mock.patch.object(hio, "_read_once", lambda p: real(p)[:5] if Path(p) == path else real(p))


class GateCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.vault = self.dir / "vault"
        iv.initialize_vault(self.vault, demo=False)

    def before(self, step: str, expected: str, **facts) -> dict:
        result = gate.run(step, self.vault, facts)
        self.assertEqual(result["answer"], expected, json.dumps(result["reasons"], ensure_ascii=False, indent=1))
        self.assertEqual(result["exit_code"], {"GO": 0, "STOP": 2, "ASK": 3}[expected])
        for command in result["next"]:
            if command.startswith("archivist "):
                self.assertEqual(pc.problem_with(command), "", command)
        return result

    def says(self, result: dict, *pieces: str) -> None:
        text = "\n".join([r["text"] for r in result["reasons"]] + result["next"])
        for piece in pieces:
            self.assertIn(piece, text)

    def file(self, name: str, content: bytes | str) -> Path:
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path


class CommonTests(GateCase):
    def test_a_missing_fact_is_never_guessed(self) -> None:
        for step in gate.STEPS:
            result = self.before(step, "STOP")
            self.says(result, "Do not guess", f"archivist before {step}")
            needed = [name for name, fact in gate.FACTS.items() if step in fact.needed]
            self.says(result, *("--" + name.replace("_", "-") for name in needed))
            self.assertTrue(result["rules"])

    def test_a_wrong_vault_is_an_error_and_not_an_empty_answer(self) -> None:
        for step, facts in {
            "search": {"register": "CNT14/3", "years": "1700", "person": ["Rosa Papoila"]},
            "read": {"sha256": "a" * 64, "page": "m0012"},
            "write": {"file": "tree.ged", "new": True, "task": "T-1", "owner": "ana"},
        }.items():
            result = gate.run(step, self.dir / "nowhere", facts)
            self.assertEqual(result["answer"], "STOP")
            self.says(result, "There is no vault folder")

    def test_a_check_that_fails_is_a_stop(self) -> None:
        (self.vault / "tasks.json").write_text("", encoding="utf-8")
        result = self.before("search", "STOP", register="CNT14/3", years="1700-1710", person=["Rosa Papoila"])
        self.says(result, "could not be finished", "holds no data")
        with mock.patch.dict(gate.STEPS, {"search": (lambda gate: 1 / 0, "")}):
            self.says(self.before("search", "STOP", register="CNT14/3", years="1700", person=["Rosa Papoila"]), "could not be finished")

    def test_a_damaged_list_is_a_stop(self) -> None:
        for name, step, facts in (
            ("Paleographic_Freeze_Ledger.json", "read", {"sha256": "a" * 64, "page": "m0012"}),
            ("tasks.json", "search", {"register": "CNT14/3", "years": "1700-1710", "person": ["Rosa Papoila"]}),
        ):
            key, ident = ("spans", "span_id") if step == "read" else ("tasks", "task_id")
            for damaged in ([], {}, {key: {"a": 1}}, {key: [5]}, {key: [{}]}, {key: [{ident: "X", "frontier_attempts": 3, "status": "active"}]}):
                with self.subTest(step, damaged=damaged):
                    (self.vault / name).write_text(json.dumps(damaged), encoding="utf-8")
                    self.says(self.before(step, "STOP", **facts), "could not be finished", name, "epair or restore")

    def test_facts_of_another_step_are_refused(self) -> None:
        with self.assertRaises(ValueError):
            gate.run("publish", self.vault, {"register": "X"})
        with self.assertRaises(ValueError):
            gate.run("dance", self.vault, {})

    def test_command_line_answers_and_exit_codes(self) -> None:
        def call(*argv: str) -> tuple[int, str]:
            out = io.StringIO()
            with redirect_stdout(out):
                code = gate.main(["--vault", str(self.vault), *argv])
            return code, out.getvalue()

        code, text = call("search", "--register", "CNT14/3", "--years", "1700-1710", "--person", "Rosa Papoila")
        self.assertEqual((code, text.splitlines()[0]), (0, "GO: before search"))
        code, text = call("--json", "search", "--register", "CNT14/3")
        self.assertEqual((code, json.loads(text)["answer"]), (2, "STOP"))
        for step in gate.STEPS:
            with self.assertRaises(SystemExit) as end, redirect_stdout(io.StringIO()):
                gate.main([step, "--help"])
            self.assertEqual(end.exception.code, 0)
        with self.assertRaises(SystemExit) as end, redirect_stderr(io.StringIO()):
            gate.main([])
        self.assertEqual(end.exception.code, 2)


class SearchTests(GateCase):
    def search(self, expected: str, **facts) -> dict:
        return self.before("search", expected, **{"register": "CNT14/003/0007", "years": "1700-1710", "person": ["Rosa Papoila"], **facts})

    def log(self, row: str) -> None:
        path = self.vault / "Negative_Searches.md"
        path.write_text(path.read_text(encoding="utf-8") + row + "\n", encoding="utf-8")

    def test_a_new_register_gets_a_go_a_lease_and_a_row_for_the_log(self) -> None:
        result = self.search("GO")
        self.says(result, "archivist task claim", "register:CNT14/003/0007", "| CNT14/003/0007 | 1700-1710, pictures FIRST-LAST", "not proof")

    def test_an_earlier_empty_search_stops_until_something_is_different(self) -> None:
        self.log("| 2026-11-02 | CNT14/3/7 | 1695-1705, images 1-88 | small pictures | not found, for Papoila | the rest |")
        self.says(self.search("STOP"), "Negative_Searches.md", "--again")
        self.search("STOP", again="again")
        self.says(self.search("GO", again="now at full size, images 1-140"), "Searched before")

    def test_the_log_may_be_a_json_file(self) -> None:
        (self.vault / "negatives.json").write_text(json.dumps({"items": [{"book": "CNT14/3/7", "years": "1700-1712"}]}), encoding="utf-8")
        self.says(self.search("STOP"), "negatives.json")

    def test_other_years_or_another_book_do_not_stop(self) -> None:
        self.log("| 2026-11-02 | CNT14/3/7 | 1800-1805, images 1-88 | full size | not found | - |")
        self.log("| 2026-11-02 | CNT14/3/70 | 1700-1705 | full size | not found | - |")
        result = self.search("GO")
        self.says(result, "for other years")
        self.assertNotIn("CNT14/3/70", json.dumps(result))

    def test_a_register_without_a_code_is_found_by_its_words(self) -> None:
        self.log("| 2026-11-02 | Vila Nova, óbitos | 1700-1712 | page by page | not found | - |")
        self.search("STOP", register="Vila Nova obitos")
        self.search("GO", register="Vila Nova casamentos")

    def test_tasks_of_others_and_finished_tasks(self) -> None:
        lease = rt.claim_task(self.vault, owner="ana", question="Read CNT14/3/7, 1700-1710", resources=["register:CNT14/3/7"])
        self.says(self.search("STOP", again="now at full size, images 1-140"), "Somebody works on this register now")
        self.search("GO", owner="ana")
        rt.release_task(self.vault, task_id=lease["task"]["task_id"], token=lease["token"], result="nobody called Papoila on images 1-60")
        self.says(self.search("STOP"), "A finished task covers this register", "images 1-60")
        self.search("GO", again="images 61-140, which nobody read")

    def test_notes_and_saved_pictures_are_named(self) -> None:
        self.file("vault/stage_a/village.md", "# Vila Nova\n\n- CNT14/3/7 image 12 names Rosa Papoila.\n")
        self.file("vault/primaries/CNT14_003_0007/m0012.jpg", png(10, 10))
        self.says(self.search("GO"), "stage_a/village.md:3", "already saved: 1")

    def test_a_wrong_shelf_code_stops_only_for_its_own_place(self) -> None:
        self.says(self.search("STOP", register="Liceia MMV07/001/0002"), "MMV05")
        self.says(self.search("GO", register="MMV07/001/0002"), "MMV05")

    def test_years_and_log_are_needed(self) -> None:
        self.search("STOP", years="long ago")
        (self.vault / "Negative_Searches.md").unlink()
        self.says(self.search("STOP"), "archivist init")


class ReadTests(GateCase):
    CROP, PAGE = "c" * 64, "b" * 64

    def setUp(self) -> None:
        super().setUp()
        for model, reading in (("Gemini 4 Neon", "Pires"), ("Claude Opus 5.5", "Peres")):
            self.record("closed-0077", self.CROP, model, reading, image_id="CNT14_3_7_m0077", field_scope="entry 3, surname of the groom")

    def record(self, span: str, sha: str, model: str, reading: str, **more) -> None:
        pf.record_attempt(
            self.vault, **{"span_id": span, "source_id": "CNT14/3/7", "image_sha256": sha, "model_id": model, "reading": reading, "technique": "3x crop",
                           "confidence_level": "medium", "confidence_score": 0.6, "confidence_rationale": "pale ink", **more})

    def test_a_closed_passage_is_found_by_hash_and_by_page_name(self) -> None:
        self.says(self.before("read", "STOP", sha256=self.CROP.upper(), page="anything 5"), "closed-0077", "the same picture")
        for page in ("m0077", "00077", "image 77"):
            result = self.before("read", "STOP", sha256=self.PAGE, page=page)
            self.says(result, "closed-0077", "another picture of a page with this name", "archivist paleo settle")
            self.assertNotIn("Peres", json.dumps(result))
        self.before("read", "GO", sha256=self.PAGE, page="m0078")

    def test_another_passage_or_another_book_may_be_read(self) -> None:
        self.before("read", "GO", sha256=self.PAGE, page="m0077", other_than=["closed-0077"])
        self.before("read", "STOP", sha256=self.PAGE, page="m0077", other_than=["closed-0077", "typo"])
        self.before("read", "GO", sha256=self.PAGE, page="m0077", register="CNT14/3/8")
        self.before("read", "STOP", sha256=self.PAGE, page="m0077", register="CNT14/003/0007")

    def test_an_open_passage_allows_one_reading_by_another_family(self) -> None:
        self.record("open-0090", self.CROP[:-1] + "9", "Gemini 4 Neon", "1761", image_id="m0090")
        facts = {"sha256": self.PAGE, "page": "m0090"}
        self.says(self.before("read", "STOP", **facts), "--model MODEL")
        self.says(self.before("read", "STOP", model="Gemini 4 Pro", **facts), "no new evidence", "better_capture")
        result = self.before("read", "GO", model="claude-fable-5-2", **facts)
        self.says(result, "Do not look at the earlier reading", f"--image-sha256 {self.PAGE}")
        self.assertNotIn("1761", json.dumps(result))

    def test_the_picture_must_be_a_picture(self) -> None:
        page = self.file("m0012.jpg", "<html>Service unavailable</html>")
        self.says(self.before("read", "STOP", image=str(page), page="m0012"), "is not a picture")
        page.write_bytes(png(3000, 2000))
        sha = hio.sha256_bytes(page.read_bytes())
        self.assertEqual(self.before("read", "GO", image=str(page), page="m0012")["facts"]["image_sha256"], sha)
        self.says(self.before("read", "STOP", image=str(page), page="m0012", sha256=self.CROP), "another hash")
        self.says(self.before("read", "STOP", page="m0012", sha256=hio.sha256_bytes(b"")), "empty file")
        self.before("read", "STOP", page="m0012", sha256="abc")
        self.before("read", "STOP", page="the page", sha256=sha)

    def test_a_small_picture_cannot_show_that_a_name_is_missing(self) -> None:
        page = self.file("m0012.png", png(600, 400))
        self.says(self.before("read", "GO", image=str(page), page="m0012"), "too small to search a page")

    def test_a_short_read_stops(self) -> None:
        page = self.file("m0012.png", png(3000, 2000))
        with short_read_of(page), mock.patch("time.sleep"):
            self.says(self.before("read", "STOP", image=str(page), page="m0012"), "NOT empty")

    def test_notes_about_the_page_and_a_weak_model(self) -> None:
        self.file("vault/stage_a/village.md", "- CNT14/3/7, m0012: Rosa, daughter of Tomé.\n")
        result = self.before("read", "GO", sha256=self.PAGE, page="m0012", register="CNT14/3/7", model="Gemini 3.8 Flash")
        self.says(result, "stage_a/village.md:1", "first pass, not confirmed")
        self.assertNotIn("Tomé", json.dumps(result, ensure_ascii=False))

    def test_a_vault_without_a_ledger_stops(self) -> None:
        (self.vault / "Paleographic_Freeze_Ledger.json").unlink()
        self.before("read", "STOP", sha256=self.PAGE, page="m0012")


class LinkTests(GateCase):
    ACT = "act=Baptism, CNT14/3/7, f. 24v, image 12"
    HAMLET = "hamlet=Moinho Velho in the act and in the tax roll of 1701"
    PARENTS = "parents=both named in the act, CNT14/3/7, f. 24v"
    WHO = "One other Rosa Papoila, born 1690, parents named in another act"

    def link(self, expected: str, *evidence: str, **facts) -> dict:
        return self.before("link", expected, **{
            "person": ["Rosa Papoila", "Tomé Papoila"], "relation": "child-of", "namesakes": self.WHO, "evidence": list(evidence), **facts})

    def test_name_and_date_or_a_tree_never_join_two_people(self) -> None:
        self.says(self.link("STOP", "name=same", "date=same year"), "equal name, date or place")
        self.says(self.link("STOP", "tree=somebody's tree"), "one witness")
        self.says(self.link("STOP", "act=Online family tree of J. S., 2019, no. 12345"), "counts as a tree")
        self.says(self.link("STOP", "act=Claude read it on image 12 in 2026"), "not a source")
        self.says(self.link("STOP", "act=the baptism"), "does not say where")
        self.says(self.link("STOP", "guess=because 12 of them fit well"), "Unknown kind")
        self.says(self.link("STOP", "godparents=the same two in 1701 and 1703"), "served many families")

    def test_an_act_with_one_more_fact_is_enough_and_weaker_evidence_needs_a_person(self) -> None:
        self.says(self.link("GO", self.ACT, self.HAMLET), "proposal")
        self.link("ASK", "index=Index of baptisms 1700-1710")
        self.link("ASK", "dna=shared segment, 40 cM")
        self.link("ASK", "parents=both named in the will of 1722, book 4, f. 8", "village=same farm in the tax roll of 1721")
        self.link("ASK", self.ACT, self.HAMLET, against="the mother has another surname")
        self.link("GO", self.ACT, self.HAMLET, against="none")

    def test_an_act_joins_names_and_one_more_fact_joins_people(self) -> None:
        self.says(self.link("STOP", self.ACT), "Which facts show that they are these two people?")
        self.link("STOP", self.ACT, "date=same year", "godparents=the same two in 1701 and 1703")
        for fact in ("village=Moinho Velho, tax roll of 1701", "by-name=o Melro, burial of 1750, f. 3", "spouse=named in the burial of 1750, f. 3"):
            with self.subTest(fact=fact):
                self.link("GO", self.ACT, fact)

    def test_one_person_needs_two_kinds_of_facts(self) -> None:
        self.link("ASK", "spouse=named in the burial of 1750, f. 3", relation="same-as")
        self.link("ASK", "spouse=named in the burial of 1750, f. 3", "godparents=the same two in 1701 and 1703", relation="same-as")
        self.link("GO", "spouse=named in the burial of 1750, f. 3", "parents=named in the wedding of 1720, f. 9", relation="same-as")

    def test_two_people_a_relation_and_namesakes(self) -> None:
        self.link("STOP", self.ACT, person=["Rosa Papoila"])
        self.link("STOP", self.ACT, person=["Rosa Papoila", "Rosa Papoila"])
        self.link("STOP", self.ACT, relation="cousin")
        self.says(self.link("STOP", self.ACT, namesakes="none"), "--namesakes is too short")

    def tree(self, *records: str) -> str:
        return str(self.file("tree.ged", gedcom(*records)))

    def test_the_tree_shows_namesakes_dates_and_present_links(self) -> None:
        tree = self.tree(
            person("C", "Rosa /Papoila/", "F", "BIRT 3 MAY 1700"), person("D", "Rosa /Papoila/", "F", "BIRT 9 JUN 1705"),
            person("F", "Tomé /Papoila/", "M", "BIRT 1670"), person("Y", "Ivo /Papoila/", "M", "BIRT 1698"),
            person("G", "Rui /Cotovia/", "M", "BIRT 1672"), person("S", "Inês /Cotovia/", "F", "BIRT 1701"),
            family("F1", "G", "", "S"),
        )
        proof, two = (self.ACT, self.HAMLET), {"gedcom": tree}
        self.says(self.link("STOP", *proof, person=["@C@", "@F@"], **two), "Same name as @C@ Rosa Papoila", "@D@")
        self.link("GO", *proof, person=["@C@", "@F@"], namesakes="@D@ is a sister, baptised 1705", **two)
        self.says(self.link("STOP", *proof, person=["@C@", "@Y@"], namesakes="@D@ is a sister, baptised 1705", **two), "With this link")
        self.says(self.link("ASK", *proof, person=["@S@", "@F@"], **two), "already has a father", "@G@")
        self.says(self.link("STOP", *proof, person=["@S@", "@G@"], **two), "already linked as a parent")
        self.says(self.link("STOP", *proof, person=["@C@", "@X9@"], **two), "Not in this tree")
        self.says(self.link("STOP", self.ACT, "parents=named in the wedding of 1720, f. 9", person=["@S@", "@G@"], relation="same-as", **two), "cannot be one person")

    def test_a_dead_child_and_a_later_one_of_the_same_name(self) -> None:
        tree = self.tree(
            person("H", "Tomé /Papoila/", "M", "BIRT 1700"), person("W", "Zita /Melro/", "F", "BIRT 1702"), person("L", "Rosa /Papoila/", "F", "BIRT 3 MAY 1726", "DEAT 9 MAY 1727"),
            person("C", "Rosa /Papoila/", "F", "BIRT 8 AUG 1728"), family("F1", "H", "W", "L", wedding="4 MAY 1725"),
        )
        who, proof = "@L@ is the elder sister, died 1727, burials f. 30", ("parents=named in the wedding of 1750, f. 9", "spouse=named in the burial of 1780, f. 3")
        self.says(self.link("STOP", *proof, person=["@C@", "@L@"], relation="same-as", gedcom=tree), "cannot be one person")
        self.link("GO", self.ACT, self.PARENTS, person=["@C@", "@H@"], gedcom=tree, namesakes=who)

    def test_a_parent_who_married_twice_needs_the_name_of_the_other_parent(self) -> None:
        tree = self.tree(
            person("C", "Rosa /Papoila/", "F", "BIRT 3 MAY 1730"), person("H", "Tomé /Papoila/", "M", "BIRT 1700"),
            person("W", "Zita /Melro/", "F", "BIRT 1702", "DEAT 1735"), person("V", "Inês /Cotovia/", "F", "BIRT 1712"),
            family("F1", "H", "W", wedding="4 MAY 1725"), family("F2", "H", "V", wedding="8 JAN 1737"),
        )
        child = {"person": ["@C@", "@H@"], "gedcom": tree}
        self.says(self.link("STOP", self.ACT, self.HAMLET, **child), "married more than once", "@W@ Zita Melro (@F1@, 4 MAY 1725)", "@V@ Inês Cotovia (@F2@, 8 JAN 1737)")
        self.says(self.link("GO", self.ACT, self.PARENTS, **child), "and to no other")
        self.link("GO", self.ACT, self.HAMLET, person=["@C@", "@W@"], gedcom=tree)

    def test_the_child_may_be_in_the_tree_already(self) -> None:
        tree = self.tree(
            person("C", "Rosa /Papoila/", "F", "BIRT 3 MAY 1730"), person("H", "Tomé /Papoila/", "M", "BIRT 1700"),
            person("K", "Rosa Lagarto /Papoila/", "F", "BAPM 9 MAY 1730"), person("L", "Rosa /Papoila/", "F", "BIRT 1721", "DEAT 1722"), family("F1", "H", "", "K", "L"),
        )
        self.says(self.link("ASK", self.ACT, self.PARENTS, person=["@C@", "@H@"], gedcom=tree, namesakes="@L@ died in 1722, burials f. 30"), "a child of this name already: @K@", "Is it the same person?")

    def test_a_second_marriage_needs_the_end_of_the_first(self) -> None:
        def couple(*first_wife: str) -> str:
            return self.tree(
                person("H", "Tomé /Papoila/", "M", "BIRT 1700"), person("W", "Zita /Melro/", "F", "BIRT 1702", *first_wife),
                person("V", "Inês /Cotovia/", "F", "BIRT 1712"), family("F1", "H", "W", wedding="4 MAY 1725"),
            )
        new = {"person": ["@H@", "@V@"], "relation": "spouse-of"}
        self.says(self.link("ASK", self.ACT, self.PARENTS, gedcom=couple(), **new), "nothing shows how that marriage ended")
        self.says(self.link("GO", self.ACT, self.PARENTS, gedcom=couple("DEAT 1735"), **new), "must be later than that death")
        self.says(self.link("STOP", self.ACT, self.PARENTS, gedcom=couple(), person=["@W@", "@H@"], relation="spouse-of"), "already linked as a couple")

    def test_a_child_that_died_cannot_marry(self) -> None:
        tree = self.tree(person("C", "Rosa /Papoila/", "F", "BIRT 3 MAY 1730", "DEAT 9 JUN 1733"), person("H", "Rui /Cotovia/", "M", "BIRT 1725"))
        self.says(self.link("STOP", self.ACT, self.PARENTS, person=["@C@", "@H@"], relation="spouse-of", gedcom=tree), "died before the age of 12")

    def test_living_people_stay_unnamed(self) -> None:
        tree = self.tree(person("C", "Graça /Cotovia/", "F", "BIRT 3 MAY 1990"), person("F", "Hélder /Cotovia/", "M", "BIRT 1960"))
        result = self.link("GO", self.ACT, self.HAMLET, person=["@C@", "@F@"], gedcom=tree)
        for secret in ("Graça", "Hélder", "1990"):
            self.assertNotIn(secret, json.dumps(result, ensure_ascii=False))


class WriteTests(GateCase):
    TREE = whole(
        person("A", "Tomé /Papoila/", "M", "BIRT 1670", "DEAT 1740"), person("B", "Rosa /Papoila/", "F", "BIRT 3 MAY 1700"),
        *(person(f"N{n}", f"Ivo{n} /Melro/", "M", f"BIRT {1700 + n}") for n in range(20)), family("F", "A", "", "B"),
    )

    def setUp(self) -> None:
        super().setUp()
        self.path = self.file("vault/tree.ged", self.TREE)
        self.lease = rt.claim_task(self.vault, owner="ana", question="Correct one birth", resources=["tree.ged"])["task"]["task_id"]

    def write(self, expected: str, **facts) -> dict:
        new = str(self.file("changed.ged", self.TREE.replace(b"3 MAY 1700", b"4 MAY 1700")))
        given = {"file": str(self.path), "expected_sha256": hio.sha256_bytes(self.TREE), "task": self.lease, "owner": "ana", "candidate": new, **facts}
        return self.before("write", expected, **given)

    def test_the_lease_must_be_yours_valid_and_for_this_file(self) -> None:
        self.write("GO")
        self.says(self.write("STOP", task="T-0"), "There is no lease", "archivist task claim")
        self.says(self.write("STOP", owner="rui"), "belongs to ana")
        self.write("STOP", owner="", token="wrong")
        self.says(self.write("STOP", file=str(self.file("vault/other.md", "x")), expected_sha256=hio.sha256_bytes(b"x")), "The lease covers tree.ged")
        data = hio.read_json(self.vault / "tasks.json")
        data["tasks"][0]["expires_utc"] = hio.utc_stamp(datetime.now(timezone.utc) - timedelta(minutes=1))
        hio.write_json_atomic(self.vault / "tasks.json", data)
        self.says(self.write("STOP"), "no longer valid")

    def test_a_second_lease_on_the_same_file_stops(self) -> None:
        rt.claim_task(self.vault, owner="rui", question="Another change", resources=["canonical"])
        self.says(self.write("STOP"), "rui also holds a lease")

    def test_the_file_must_be_the_version_that_was_read(self) -> None:
        self.says(self.write("STOP", expected_sha256="0" * 64), "changed since you read it")
        self.says(self.write("STOP", expected_sha256=hio.sha256_bytes(b"")), "empty file", "Your read failed")
        with short_read_of(self.path), mock.patch("time.sleep"):
            self.says(self.write("STOP"), "NOT empty")
        self.says(self.write("STOP", expected_sha256="", new=True), "exists already")
        self.write("GO", expected_sha256="", new=True, candidate="", file=str(self.vault / "stage_a" / "tree.ged"))

    def test_a_tree_is_never_edited_in_place(self) -> None:
        self.says(self.write("STOP", candidate=""), "do not edit it in place", "--candidate FILE")
        notes = self.file("vault/stage_a/notes.md", "# Notes\n")
        lease = rt.claim_task(self.vault, owner="ana", question="Add a line", resources=["notes.md"])["task"]["task_id"]
        self.write("GO", candidate="", file=str(notes), expected_sha256=hio.sha256_file(notes), task=lease)

    def test_the_new_version_is_compared_before_it_replaces_the_old_one(self) -> None:
        def candidate(expected: str, content: bytes, *pieces: str) -> None:
            self.says(self.write(expected, candidate=str(self.file("new.ged", content))), *pieces)

        text = self.TREE.decode()
        candidate("GO", text.replace("3 MAY 1700", "4 MAY 1700").encode(), "gedcom create-patch", "compare its hash")
        candidate("STOP", b"", "comes from a failed read")
        candidate("STOP", self.TREE[:300], "comes from a failed read")
        candidate("STOP", self.TREE[: len(self.TREE) * 3 // 4], "people missing", "cut off")
        candidate("STOP", self.TREE, "nothing to write")
        candidate("STOP", text.replace("3 MAY 1700", "3 MAY 1650").encode(), "New probable error")
        candidate("STOP", text.replace("1 CHIL @B@", "1 CHIL @B9@").encode(), "New fault")
        gone = person("N7", "Ivo7 /Melro/", "M", "BIRT 1707")
        candidate("ASK", text.replace(gone + "\n", "").encode(), "1 of 22 people missing", "@N7@")

    def test_a_json_file_must_stay_valid(self) -> None:
        path = self.file("vault/list.json", '{"a": 1}')
        lease = rt.claim_task(self.vault, owner="ana", question="Edit the list", resources=["list.json"])["task"]["task_id"]
        facts = {"file": str(path), "expected_sha256": hio.sha256_file(path), "task": lease}
        self.write("STOP", candidate=str(self.file("new.json", '{"a": 1,')), **facts)
        self.write("GO", candidate=str(self.file("new.json", '{"a": 2}')), **facts)


class PublishTests(GateCase):
    PEOPLE = (person("A", "Tomé /Papoila/", "M", "BIRT 1670", "DEAT 1740"), person("B", "Rosa /Papoila/", "F", "BIRT 3 MAY 1700", "+1 SOUR @S@"))
    SOURCE = "0 @S@ SOUR\n1 TITL Baptisms of Vila Nova, 1690-1710"

    def publish(self, expected: str, content: bytes | str, name: str = "public.ged", **facts) -> dict:
        return self.before("publish", expected, file=str(self.file(name, content)), to="example.org", **facts)

    def test_the_best_answer_is_ask(self) -> None:
        result = self.publish("ASK", whole(*self.PEOPLE, family("F", "A", "", "B"), self.SOURCE))
        self.says(result, "Publishing needs a person", "example.org", "Baptisms of Vila Nova", "--titles-out")
        self.publish("ASK", "Three books of Vila Nova were read.", "note.md")
        self.publish("ASK", png(9, 9) + b"\xff\xfe", "page.png")

    def test_living_people_stop_the_release(self) -> None:
        for lines in (
            ("BIRT 5 MAY 1950",), ("BAPM 1990",), ("BIRT 1920",), (), ("BIRT 1950", "+1 DEAT Y"), ("BIRT 1950", "DEAT AFT 1990"), ("BIRT 1950", "DEAT unknown"),
        ):
            result = self.publish("STOP", gedcom(*self.PEOPLE, person("L", "Graça /Cotovia/", "F", *lines)))
            self.says(result, "1 person may be living: @L@", "archivist tree-check")
            self.assertNotIn("Graça", json.dumps(result, ensure_ascii=False))
        self.publish("ASK", gedcom(*self.PEOPLE, person("L", "Graça /Cotovia/", "F", "BIRT 1930", "DEAT 1950")))

    def test_internal_text_stops_the_release(self) -> None:
        for note, kind in (
            ("see /Users/ana/tree/notes.md", "local path"), ("write to ana@example.com", "e-mail address"), ("tel. +351 912 345 678", "phone number"),
            ("as in S00000", "internal list number"), ("task T-20000101T000000Z-ab12", "task or change number"), ("same as @I000001@", "record number"),
        ):
            result = self.publish("STOP", gedcom(*self.PEOPLE, person("P", "Ivo /Melro/", "M", "BIRT 1700", f"+1 NOTE {note.replace('@I', '@@I')}")))
            self.says(result, kind)
            self.says(self.publish("STOP", note, "note.md"), kind)

    def test_what_the_owner_marked_as_private_stays_private(self) -> None:
        for line, kind in (("1 RESN privacy", "marked as private"), ("1 _PRIV Y", "marked as private"), ("1 IDNO 000 111", "identity number"), ("1 NOTE shares 45 cM", "DNA data")):
            result = self.publish("STOP", gedcom(*self.PEOPLE, person("P", "Ivo /Melro/", "M", "BIRT 1700", "+" + line)))
            self.says(result, kind, "@P@")
            self.assertNotIn("000 111", json.dumps(result))

    def test_a_recent_birth_in_a_title_or_a_note_needs_a_person(self) -> None:
        tree = gedcom(*self.PEOPLE, self.SOURCE, "0 @T@ SOUR\n1 TITL Letter from Zulmira Cotovia (born 1984) to the archive")
        self.says(self.publish("ASK", tree), "1 birth less than 110 years ago: @T@ TITL (1984)")
        for text, asked in (("Rui Melro, b. 3 MAY 1950, a grandson", True), ("nascida em Vila Nova em 1961", True), ("born 1850, seen again in 1990", False), ("born 1750", False)):
            shown = json.dumps(self.publish("ASK", text, "note.md")["reasons"])
            self.assertEqual("years ago" in shown, asked, text)
            self.assertNotIn("Melro", shown)

    def test_the_author_of_a_tree_may_be_a_living_person(self) -> None:
        self.says(self.publish("ASK", gedcom(*self.PEOPLE, "0 @U@ SUBM\n1 NAME Zulmira Cotovia")), "names its author: Zulmira Cotovia")
        result = self.publish("STOP", gedcom(*self.PEOPLE, "0 @U@ SUBM\n1 NAME Zulmira Cotovia\n1 ADDR Rua do Moinho 3"))
        self.says(result, "postal address of the author", "@U@ ADDR")
        self.assertNotIn("Rua do Moinho", json.dumps(result))

    def test_a_name_cut_out_of_a_sentence_stops_the_release(self) -> None:
        self.says(self.publish("STOP", "Wife of and daughter of across seven records.", "note.md"), "A name was cut out")

    def test_private_names_are_found_but_not_repeated(self) -> None:
        (self.vault / "living_shield_patterns.json").write_text(json.dumps({"forbidden_patterns": ["Zulmira"]}), encoding="utf-8")
        result = self.publish("STOP", "A visit to Zulmira in Vila Nova.", "note.md")
        self.says(result, "private pattern", "rule 1")
        self.assertNotIn("Zulmira", json.dumps(result))

    def test_a_damaged_tree_stops_and_probable_errors_need_a_person(self) -> None:
        intact = gedcom(*self.PEOPLE)
        self.says(self.publish("STOP", intact.replace(b"0 TRLR\n", b"")), "cut off")
        self.publish("STOP", b"")
        self.says(self.publish("ASK", whole(*self.PEOPLE, person("C", "Ivo /Papoila/", "M", "BIRT 1674"), family("F", "A", "", "C"))), "has 1 probable error.")

    def test_titles_go_to_a_new_file_for_the_person(self) -> None:
        tree, target = gedcom(*self.PEOPLE, self.SOURCE), self.dir / "titles.txt"
        self.publish("ASK", tree, titles_out=str(target))
        self.assertEqual(target.read_text(encoding="utf-8"), "Baptisms of Vila Nova, 1690-1710\n")
        self.says(self.publish("STOP", tree, titles_out=str(target)), "exists already")

    def test_a_folder_is_refused(self) -> None:
        self.before("publish", "STOP", file=str(self.vault), to="example.org")


if __name__ == "__main__":
    unittest.main()
