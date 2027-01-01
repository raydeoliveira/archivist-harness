"""The name of somebody who may be living, in the many forms in which it stands in a note, a web page or a file name. Everybody here is invented."""
from __future__ import annotations

from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import gedcom_model as gm  # noqa: E402
import living_names as ln  # noqa: E402

HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
DEAD = ("Rosa /Papoila/", "Gil /Melro/", "Rui /Cotovia/", "Teresa /Pisco/")
SURE, PERHAPS, NOTHING = "sure", "perhaps", ""


def names(living: str, *dead: str, extra: str = "", families: str = "") -> ln.LivingNames:
    """One living person @L@ with a name, and the dead @D0@, @D1@ ..."""
    people = f"0 @L@ INDI\n1 NAME {living}\n{extra}" + "".join(f"0 @D{n}@ INDI\n1 NAME {name}\n" for n, name in enumerate(dead))
    return ln.LivingNames(gm.parse_tree((HEAD + people + families + "0 TRLR\n").encode()), {"@L@"}, 1916, 2026)


def grade(search: ln.LivingNames, text: str) -> str:
    hits = search.hits(text)
    return SURE if any(hit.sure for hit in hits) else PERHAPS if hits else NOTHING


class FormsOfANameTests(unittest.TestCase):
    LIA = names("Lia Maria /Ventoinha/", *DEAD)

    def alike(self, expected: str, *texts: str) -> None:
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(grade(self.LIA, text), expected)

    def test_notes(self) -> None:
        self.alike(
            SURE, "The photo belongs to Lia Ventoinha.", "The photo belongs to Lia Maria Ventoinha.", "The photo belongs to LIA VENTOINHA.", "Lia M. Ventoinha", "Lia-Maria Ventoinha",
            "Lia de Ventoinha", "Dra. Lia Ventoinha", "Lia Ventoinha's photo", "Lia Ventoinha\u2019s photo", "Lia Ventoinhas Foto", "Lia Teresa Ventoinha", "Lía Ventoinha", "Lia  Ventoinha",
            "\"Lia\" Ventoinha", "Lia \"Lili\" Ventoinha", "(Lia) Ventoinha", "Lia (1977) Ventoinha", "Lia (called \"the Tall\") Ventoinha", "Lia1 Ventoinha2", "Lia\u00a0Ventoinha",
            "Lia\u200b Ventoinha", "Lia Ven\u00adtoinha", "Lia\nVentoinha", "Lia Ven-\ntoinha has it", "**Lia** Ventoinha", "Lia /Ventoinha/",
        )

    def test_her_surname_first(self) -> None:
        self.alike(SURE, "Ventoinha, Lia", "VENTOINHA Lia Maria", "VENTOINHA, Lia Maria", "Author: Ventoinha, Lia")
        self.alike(PERHAPS, "Ventoinha Lia", "with Ventoinha, Lia and others", "Ventoinha\nLia, 1977", "Ventoinha, Lia Cotovia")
        self.alike(NOTHING, "Rui Ventoinha, Lia Cotovia", "Witnesses: Rui Ventoinha, Lia")

    def test_a_maiden_name(self) -> None:
        self.alike(SURE, "Lia Ventoinha Cotovia", "Lia (Ventoinha) Cotovia", "Lia Cotovia, nee Ventoinha, has it", "Lia Cotovia (née Ventoinha)", "Lia Cotovia (born Ventoinha)", "Lia Cotovia, nascida Ventoinha")

    def test_several_people_with_one_surname(self) -> None:
        self.alike(SURE, "Lia and Gil Ventoinha have it.", "Gil e Lia Ventoinha", "Lia & Gil Ventoinha", "Lia, Gil and Rui Ventoinha")
        self.alike(PERHAPS, "Lia, Gil, Rui Ventoinha", "Lia and her brother Gil Ventoinha", "Lia e a irmã Teresa Ventoinha", "Lia, Ventoinha")
        self.alike(NOTHING, "Lia and Gil Cotovia, Rui Ventoinha")

    def test_addresses_and_file_names(self) -> None:
        self.alike(
            SURE, "lia.ventoinha@example.org", "lia@ventoinha.pt", "https://example.org/people/lia-ventoinha", "www.liaventoinha.com", "@liaventoinha77", "LiaVentoinha.jpg", "lia_ventoinha_1999.jpg",
            "ventoinha_lia_1999.jpg", "ventoinha-lia.html", "Lia Ventoinha.jpg",
        )

    def test_tables_and_data(self) -> None:
        self.alike(
            SURE, "Lia\tVentoinha", "Ventoinha,Lia", "Ventoinha;Lia;1977", "Porto,Ventoinha,Lia,1977", "| Lia | Ventoinha |", '{"first":"Lia","last":"Ventoinha"}', '{"Lia Ventoinha": 1977}',
            '{"note":"Told by Lia\\nVentoinha"}', '{first:"Lia",last:"Ventoinha"}', "<td>Lia</td><td>Ventoinha</td>",
        )
        self.alike(PERHAPS, "Rui,Ventoinha,Lia,Cotovia")
        self.alike(NOTHING, "Rui,Ventoinha\nLia,Cotovia", '[{"first":"Rui","last":"Ventoinha"},{"first":"Lia","last":"Cotovia"}]', "<tr><td>Rui</td><td>Ventoinha</td></tr><tr><td>Lia</td><td>Cotovia</td></tr>")

    def test_web_pages(self) -> None:
        for page in (
            "<p><b>Lia</b> Ventoinha</p>", "<p>L<b>ia</b> Ventoinha</p>", "<p>Lia <span class=\"cap\">V</span>entoinha</p>", "<p>Lia&nbsp;Ventoinha</p>", "<p>L&#105;a Ventoinha</p>", "<p>Lia<br>Ventoinha</p>",
            "<!-- Lia Ventoinha -->", "<img src=\"x.jpg\" alt=\"Lia Ventoinha\">", "<a title='Lia Ventoinha' href='#'>x</a>", "<a href=\"/p/lia-ventoinha.html\">x</a>", "<a href=\"?q=Lia%20Ventoinha\">x</a>",
            "<a href=\"?q=Lia+Ventoinha\">x</a>", "<meta name=\"author\" content=\"Lia Ventoinha\">", "<script>var p={\"first\":\"Lia\",\"last\":\"Ventoinha\"}</script>", "<script>var p=\"L\\u0069a Ventoinha\"</script>",
            "<p>Lia Ven<wbr>toinha</p>", "<p>Lia\n   Ventoinha</p>", "<b>Lia</b><i>Ventoinha</i>",
        ):
            with self.subTest(page=page):
                self.assertEqual([(hit.person, hit.sure, hit.line) for hit in self.LIA.hits(f"<html>\n<body>\n{page}\n</body>\n</html>")], [("@L@", True, 3)])
        self.alike(PERHAPS, "<h2>Ventoinha</h2><p>Lia, 1977</p>", "<ul><li>Lia</li><li>Ventoinha</li></ul>")

    def test_what_nobody_finds(self) -> None:
        """docs/PUBLISHING_AND_CORRECTING_TREES.md tells the readers so."""
        self.alike(NOTHING, "My aunt Lia has the photo.", "L. Ventoinha", "Lia V. has it.", "Lili Ventoinha", "Lia Cotovia", "Lia Ventonha", "The Ventoinha family", "I asked Lia. Ventoinha is her name.")


class NamesOfTheTreeTests(unittest.TestCase):
    def test_each_name_that_the_tree_has(self) -> None:
        for name, extra, text, expected in (
            ("Lia /Ventoinha/", "", "Lia Maria Ventoinha", SURE), ("Lia Maria Teresa /Ventoinha/", "", "Lia Teresa Ventoinha", SURE), ("Lia /Ventoinha Melro/", "", "Lia Cotovia Melro", SURE),
            ("Lia Ventoinha", "", "Lia Ventoinha", SURE), ("Lia Maria /Ventoinha/", "", "Maria Ventoinha", PERHAPS), ("Lia Graça /Ventoinha/", "", "Lia Graça, Porto", PERHAPS),
            ("Lia /Ventoinha/", "2 _MARNM Cotovia\n", "Lia Cotovia", SURE), ("Lia /Ventoinha/", "2 _MARNM Lia /Cotovia/\n", "Lia Cotovia", SURE), ("Lia /Ventoinha/", "2 _MARNM Lia Cotovia\n", "Lia Cotovia", SURE),
            ("Lia /Ventoinha/", "1 NAME Lia /Cotovia/\n2 TYPE married\n", "Lia Cotovia", SURE), ("Lia /Ventoinha/", "2 NICK Lili\n", "Lili Ventoinha", SURE), ("Lia \"Lili\" /Ventoinha/", "", "Lili Ventoinha", SURE),
            ("Lia /Cotovia/ (Ventoinha)", "", "Lia Ventoinha", SURE), ("Lia /Cotovia/ (born Ventoinha)", "", "Lia Ventoinha", SURE), ("Lia /Cotovia/ (da Fonte)", "", "Lia da Fonte", SURE),
            ("Lia /Cotovia/ (moved to Ventoinha)", "", "Lia of Ventoinha", NOTHING), ("Gil /Ventoinha Jn./", "", "Gil in Porto", NOTHING), ("风车 /莫/", "", "照片属于莫风车。", SURE), ("Fengche /Mo/ 莫风车", "", "照片属于莫风车。", SURE), ("Feng Che /Mo/", "", "Photo of MO Fengche", SURE),
            ("Feng Che /Mo/", "", "Photo of Mo Feng Che", PERHAPS), ("Unknown /Ventoinha/", "", "Unknown Ventoinha", NOTHING), ("/Ventoinha/", "", "The Ventoinha mill", NOTHING),
        ):
            with self.subTest(name=name, extra=extra, text=text):
                self.assertEqual(grade(names(name, *DEAD, extra=extra), text), expected)

    def test_the_surname_of_the_husband_is_a_hint(self) -> None:
        home = names("Lia /Ventoinha/", *DEAD, families="0 @F@ FAM\n1 HUSB @D2@\n1 WIFE @L@\n")
        self.assertEqual([grade(home, text) for text in ("Lia Cotovia", "Lia Papoila", "Rui Cotovia")], [PERHAPS, NOTHING, NOTHING])

    def test_old_texts_stay_quiet(self) -> None:
        for name, text, expected in (
            ("Ana Maria /Ventoinha/", "The godmother in 1750 was Ana Maria, a widow.", NOTHING), ("António José /Ventoinha/", "Witnesses in 1750: António José, farmer.", NOTHING),
            ("Maria José /Ventoinha/", "Jesus, Maria, José", NOTHING), ("Maria da Conceição /Ventoinha/", "Chapel of Maria da Conceição.", NOTHING), ("Ana Maria /Ventoinha/", "Ana, daughter of Maria Ventoinha, 1712.", NOTHING),
            ("João /Vila/", "S. João da Vila", NOTHING), ("Lia /Ventoinha/", "The parish of Santa Lia Ventoinha", NOTHING), ("José Maria /Ventoinha/", "Children in 1712: José e Maria.", NOTHING),
            ("May /Day/", "Baptized on May day 1712.", NOTHING), ("Rui /Vila Nova/", "Baptized at Vila Nova", NOTHING), ("Vicente de São José", "The registers of São Simão and São José", NOTHING),
            ("Ana /Ventoinha/", "Ana Ventoinha was buried in 1712.", PERHAPS), ("Ana /Ventoinha/", "Buried on 5.3.1712: Ana Ventoinha.", PERHAPS), ("Maria /da Conceição/", "Chapel of Maria da Conceição.", PERHAPS),
            ("Ana /Ventoinha/", "Aos sinco dias do mes de Março de mil e sette centos e doze annos\nbaptizei a Joze f.o de Ana Ventoinha", PERHAPS),
            ("Ana /Ventoinha/", "Buried in 1712.\nTold by Ana Ventoinha", SURE), ("Ana /Ventoinha/", "Ana Ventoinha, buried in 1712, photographed in 2019", SURE), ("Ana /Ventoinha/", "She was buried in 1712. Told by Ana Ventoinha.", SURE),
        ):
            with self.subTest(name=name, text=text):
                self.assertEqual(grade(names(name, *DEAD), text), expected)

    def test_somebody_dead_has_the_name_too(self) -> None:
        for dead, text, expected, hidden in (
            ("Ana Lia /Ventoinha/", "Told by Ana Lia Ventoinha.", NOTHING, 0), ("Ana Lia /Ventoinha/", "Told by Lia Ventoinha.", SURE, 0), ("Ana Lia /Ventoinha/", "Told by Lia Graça Ventoinha.", SURE, 0),
            ("Ana Lia /Ventoinha/", "Photo of Ana Lia Ventoinha in 2019.", NOTHING, 0), ("Lia /Ventoinha/", "the daughter of Lia Ventoinha e de Graça Pisco", NOTHING, 1),
            ("Lia /Ventoinha Melro/", "Told by Lia Ventoinha.", NOTHING, 1), ("Lia /Ventoinha Melro/", "Told by Lia Graça Ventoinha.", SURE, 1), ("Lia /Ventoinha/", "Photo of Lia Ventoinha in 2019.", PERHAPS, 1),
        ):
            with self.subTest(dead=dead, text=text):
                home = names("Lia Graça /Ventoinha/", dead, *DEAD)
                self.assertEqual((grade(home, text), home.shared_with_the_dead), (expected, hidden))

    def test_who_has_the_name_of_somebody_living(self) -> None:
        home = names("Lia Maria /Ventoinha/", "Maria Teresa /Ventoinha/", *DEAD)
        self.assertEqual([home.same_name(name) for name in ("Lia /Ventoinha/", "Lia Maria /Ventoinha/", "Maria /Ventoinha/", "Lia /Cotovia/")], [["@L@"], ["@L@"], [], []])


class AnswerTests(unittest.TestCase):
    def test_lines_are_the_lines_of_the_file(self) -> None:
        text = "First line\r\nLia Ven-\r\ntoinha\r\n\r\nphoto: lia ventoinha\r\n<p>\r\nLia\r\nVentoinha</p> and Lia Ventoinha\r\n"
        self.assertEqual([(hit.line, hit.sure) for hit in names("Lia /Ventoinha/").hits(text)], [(2, True), (5, False), (7, True), (8, True)])

    def test_accepted_words_cover_the_whole_name(self) -> None:
        home = names("Lia /Ventoinha/", *DEAD)
        for pattern, text, expected in (
            (r"lia\.ventoinha\.example", "See lia.ventoinha.example for more.", []), (r"lia\.ventoinha\.example", "See lia.ventoinha.example, a page by Lia Ventoinha.", [1]),
            (r"Ventoinha", "Lia Ventoinha", [1]), (r"mill of Lia Ventoinha", "The mill of Lia Ventoinha", []), (r"mill of Lia Ventoinha", "The mill of\nGil. Lia Ventoinha", [2]),
        ):
            with self.subTest(pattern=pattern, text=text):
                self.assertEqual([hit.line for hit in home.hits(text, [re.compile(pattern, re.IGNORECASE)])], expected)


if __name__ == "__main__":
    unittest.main()
