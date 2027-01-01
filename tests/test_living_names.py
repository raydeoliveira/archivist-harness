"""The name of somebody who may be living, in the many forms in which it stands in a note, a web page or a file name. Everybody here is invented."""
from __future__ import annotations

from pathlib import Path
import re
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import doubts  # noqa: E402
import gedcom_model as gm  # noqa: E402
import given_up  # noqa: E402
import living_names as ln  # noqa: E402
import named_relatives as nr  # noqa: E402
import public_copy  # noqa: E402
import tree_rules as tr  # noqa: E402

HEAD = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
DEAD = ("Rosa /Papoila/", "Gil /Melro/", "Rui /Cotovia/", "Teresa /Pisco/")
SURE, PERHAPS, HARDLY, NOTHING = "sure", "perhaps", "hardly", ""


def names(living: str, *dead: str, extra: str = "", families: str = "") -> ln.LivingNames:
    """One living person @L@ with a name, and the dead @D0@, @D1@ ..."""
    people = f"0 @L@ INDI\n1 NAME {living}\n{extra}" + "".join(f"0 @D{n}@ INDI\n1 NAME {name}\n" for n, name in enumerate(dead))
    return ln.LivingNames(gm.parse_tree((HEAD + people + families + "0 TRLR\n").encode()), {"@L@"}, 1916, 2026)


def grade(search: ln.LivingNames, text: str) -> str:
    hits = search.hits(text)
    return (SURE, PERHAPS, HARDLY)[min(2, *(hit.doubts for hit in hits))] if hits else NOTHING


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
            "Lia\u200b Ventoinha", "Lia Ven\u00adtoinha", "Lia\nVentoinha", "Lia Ven-\ntoinha has it", "**Lia** Ventoinha", "Lia /Ventoinha/", "That's Lia Ventoinha.", "Here\u2019s Lia Ventoinha with her cat",
            "Rosa's Lia Ventoinha", "Lia\u00b9 Ventoinha\u00b2", "\\textbf{Lia} Ventoinha", "\U0001d40b\U0001d422\U0001d41a Ventoinha",
        )
        self.alike(PERHAPS, "S. Lia Ventoinha", "Santa Lia Ventoinha", "'St. Lia Ventoinha'", "lia ventoinha told me")  # a parish, or two ordinary words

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

    def test_the_surname_stands_once_above_a_list(self) -> None:
        self.alike(
            PERHAPS, "Família Ventoinha: Lia, Gil", "Children of Rui Ventoinha: Gil, Lia", "The Ventoinhas: Gil, Lia and Rui", "The Ventoinha children: Gil and Lia", "Ventoinha: Lia", "Ventoinha family\nGil\nLia", "<h2>Ventoinha</h2><ul><li>Gil</li><li>Lia</li></ul>",
        )
        self.alike(NOTHING, "Família Ventoinha: Rui Cotovia, Lia Pisco", "The Ventoinha mill. Lia, Gil", "Ventoinha: the mill. Lia")

    def test_addresses_and_file_names(self) -> None:
        self.alike(
            SURE, "Lia\u2011Ventoinha", "lia_2_ventoinha.jpg", "lia:ventoinha", "lia=ventoinha", "?first=Lia&last=Ventoinha", "?last=Ventoinha&amp;first=Lia", "lia.ventoinha@example.org", "lia@ventoinha.pt", "https://example.org/people/lia-ventoinha", "www.liaventoinha.com", "@liaventoinha77", "LiaVentoinha.jpg", "lia_ventoinha_1999.jpg",
            "ventoinha_lia_1999.jpg", "ventoinha-lia.html", "Lia Ventoinha.jpg",
        )

    def test_tables_and_data(self) -> None:
        self.alike(
            SURE, "Lia\tVentoinha", "Ventoinha,Lia", "Ventoinha;Lia;1977", "Porto,Ventoinha,Lia,1977", "| Lia | Ventoinha |", '{"first":"Lia","last":"Ventoinha"}', '{"Lia Ventoinha": 1977}',
            '{"note":"Told by Lia\\nVentoinha"}', '{first:"Lia",last:"Ventoinha"}', "<td>Lia</td><td>Ventoinha</td>", '{"id": 7, "first": "Lia", "born": 1975, "last": "Ventoinha"}', '<person first="Lia" last="Ventoinha"/>',
        )
        self.alike(
            PERHAPS, "Rui,Ventoinha,Lia,Cotovia", "| Lia | F | Ventoinha |", "Lia,F,Ventoinha", "Ventoinha,F,Lia", "Ventoinha\tF\tPorto\tLia", "<tr><td>Lia</td><td>F</td><td>Ventoinha</td></tr>", '{"first": "Lia", "sex": "F", "last": "Ventoinha"}',
            '{"type":"http://gedcomx.org/Given","value":"Lia"},{"type":"http://gedcomx.org/Surname","value":"Ventoinha"}',
        )
        self.alike(NOTHING, "Lia,F,1977,Porto,farmer,Ventoinha", "Lia,Porto\nRui,Ventoinha", '<person first="Rui" last="Ventoinha"/><person first="Lia" last="Cotovia"/>', "Rui,Ventoinha\nLia,Cotovia", '[{"first":"Rui","last":"Ventoinha"},{"first":"Lia","last":"Cotovia"}]', "<tr><td>Rui</td><td>Ventoinha</td></tr><tr><td>Lia</td><td>Cotovia</td></tr>")

    def test_the_fields_of_a_form(self) -> None:
        self.alike(
            SURE, "First name: Lia\nSurname: Ventoinha", "Surname: Ventoinha, first name: Lia", "**First name:** Lia\n**Last name:** Ventoinha", "Nome: Lia\nApelido: Ventoinha", "first: Lia\nlast: Ventoinha", "first=Lia\nlast=Ventoinha",
            "<dl><dt>First name</dt><dd>Lia</dd><dt>Surname</dt><dd>Ventoinha</dd></dl>",
        )
        self.alike(PERHAPS, "| First name | Lia |\n| Surname | Ventoinha |")
        self.alike(NOTHING, "First name: Rui\nSurname: Ventoinha\nBorn: 1712\n\nFirst name: Lia\nSurname: Cotovia")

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

    def test_a_list_of_first_names_below_the_surname(self) -> None:
        self.alike(
            PERHAPS, "Família Ventoinha:\nLia, 1977", "Família Ventoinha:\n\nLia, 1977", "Família Ventoinha\nGil, Lia", "A família Ventoinha\n\nLia", "The Ventoinha family\nLia", "Ventoinha family:\n\n- Gil\n- Lia",
            "Ventoinha family\n1. Gil\n2. Lia", "Ventoinha children:\n  1) Lia\n  2) Gil", "## Ventoinha\n\n* Gil\n* Lia", "The families.\nVentoinha\nGil\nLia", "Ventoinha\nGil\nLia", "<h2>Família Ventoinha</h2><ul><li>Gil</li><li>Lia</li></ul>",
            "<p>Família Ventoinha:</p><ul><li>Lia</li></ul>", "- Lia\n- Ventoinha",
        )
        self.alike(
            NOTHING, "She married into the Ventoinha family\nLia came later", "Family: Lia, Gil. The mill was in Ventoinha", "The mill of Ventoinha\nLia came later", "Ventoinha family. Lia came later", "Ventoinha:\n\n\nLia", "Ventoinha family:\n- Zita, 1950\n- Lia",
            "Rui Ventoinha\nLia", "Near Ventoinha Gil and Lia were seen.", "| Rui Ventoinha | Lia |",
        )

    def test_first_names_and_the_surname_in_two_cells(self) -> None:
        self.alike(SURE, "| Lia | Ventoinha |", "Ventoinha,Lia", "Ventoinha | Lia, Gil", "\\name{Lia}{Ventoinha}")
        self.alike(
            PERHAPS, "| Ventoinha | Gil, Lia |", "Ventoinha,\"Gil, Lia\"", "| Ventoinha | Gil e Lia |", "| Lia, Gil | Ventoinha |", "| Lia and Gil | Ventoinha |", "| Lia | F | Porto | Ventoinha |", "| Ventoinha | F | Porto | Lia |", "| Lia | Rua da Fonte | Ventoinha |", "Ventoinha,Gil,Lia",
            "| Ventoinha family | Lia |", "| The Ventoinha family | Gil, Lia |",
        )
        self.alike(
            NOTHING, "| Lia | F | Porto | Miller | Ventoinha |", "| Ventoinha | F | Porto | Miller | Lia |", "| Lia | on the left page | Ventoinha |", "| Lia Tordo | Ventoinha |", "| Lia e a mãe | Ventoinha |", "| Lia, Gil | Tordo | Ventoinha |",
        )

    def test_what_is_hidden_in_a_page_ends_where_it_ends(self) -> None:
        self.alike(SURE, "<p>Lia <!-- a\nremark --> Ventoinha</p>", "<p>Lia<script>let a = '<b>';</script> Ventoinha</p>", "<p>x <!-- not closed</p><p>Lia <b>Ventoinha</b></p>", "<script>let a; <p>Lia <b>Ventoinha</b></p>")
        began = time.monotonic()
        for part in ("<!-- ", "<script>", "<style>"):  # 40,000 of them once took half a minute, because each one looked for its end through the whole page
            self.alike(SURE, part * 60_000 + "Lia <b>Ventoinha</b>")
        self.assertLess(time.monotonic() - began, 20)

    def test_what_nobody_finds(self) -> None:
        """docs/PUBLISHING_AND_CORRECTING_TREES.md tells the readers so."""
        self.alike(
            NOTHING, "My aunt Lia has the photo.", "L. Ventoinha", "Lia V. has it.", "Lili Ventoinha", "Lia Cotovia", "Lia Ventonha", "The Ventoinha family", "I asked Lia. Ventoinha is her name.", "L i a  V e n t o i n h a",
            "Lia lives in Porto with three cats. Everybody knows the Ventoinhas.",
        )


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
            ("莫风", "", "莫风", SURE), ("莫风", "", "照片属于莫风。", PERHAPS), ("/Mo/ Fengche", "", "Photo of Mo Fengche", PERHAPS), ("/Mo/ Fengche", "", "Photo of Fengche Mo", SURE), ("/Ventoinha/ Lia", "", "Lia Ventoinha", SURE),
            ("\"Lia Ventoinha\"", "", "Lia Ventoinha", SURE), ("(Lia Ventoinha)", "", "Lia Ventoinha", SURE), ("Lia (Ventoinha)", "", "Lia Ventoinha", SURE), ("Unknown Lia /Ventoinha/", "", "Lia Ventoinha", SURE),
            ("Lia Ventoinha o Velho", "", "Lia Ventoinha", SURE), ("Lia Ventoinha Filho", "", "Lia Ventoinha", SURE), ("Gil Velho", "", "Gil Velho told me", SURE), ("Lia \"Lili Graça\" /Ventoinha/", "", "Graça Ventoinha", NOTHING),
            ("Son /Ventoinha/", "", "Son Ventoinha", PERHAPS), ("Son /Ventoinha/", "2 NICK Son\n", "Son Ventoinha", SURE), ("Lia Graça /Ventoinha/", "2 _MARNM Lia Graça Cotovia\n", "Lia Graça, Porto", PERHAPS),
            ("莫风", "", "照片属于王小明。", NOTHING), ("莫风车", "", "莫风车, 1712", PERHAPS), ("莫风车", "", "莫风车, 2019", SURE),
        ):
            with self.subTest(name=name, extra=extra, text=text):
                self.assertEqual(grade(names(name, *DEAD, extra=extra), text), expected)

    def test_each_line_that_holds_a_name(self) -> None:
        for line, text, expected in (
            ("2 ROMN Fengche /Mo/", "Fengche Mo", SURE), ("2 FONE Mo Feng Che", "Mo Feng Che", SURE), ("2 TRAN Fengche /Mo/", "Fengche Mo", SURE), ("2 _AKAN Lili", "Lili Ventoinha", SURE), ("2 _AKA Lili Papoila", "Lili Papoila", SURE),
            ("2 _MARN Cotovia", "Lia Cotovia", SURE), ("2 _FORMERNAME Lia /Cotovia/", "Lia Cotovia", SURE), ("2 SURN Cotovia", "Lia Cotovia", SURE), ("2 GIVN Lili", "Lili Ventoinha", SURE), ("1 ALIA Lili", "Lili Ventoinha", SURE),
            ("1 ALIA Lili /Papoila/", "Lili Papoila", SURE), ("1 _MARNM Cotovia", "Lia Cotovia", SURE), ("1 NICK Lili", "Lili Ventoinha", SURE), ("2 GIVN Lia Graça", "Lia Graça, Porto", PERHAPS), ("2 GIVN Lia Graça", "Graça Lia", NOTHING),
            ("2 SURN Cotovia", "Cotovia Ventoinha", NOTHING), ("1 _AKA Cotovia", "Lia Cotovia", SURE), ("2 _AKA Lili Papoila", "Photo of Papoila Lili", PERHAPS), ("2 _AKA Lili", "Lia Lili", SURE), ("2 NICK Lili", "Lia Lili", NOTHING),
            ("2 NPFX Papoila", "Lia Papoila", NOTHING), ("2 NSFX Papoila", "Lia Papoila", NOTHING), ("2 TYPE Papoila", "Lia Papoila", NOTHING), ("2 NOTE Papoila", "Lia Papoila", NOTHING), ("2 SOUR Papoila", "Lia Papoila", NOTHING),
        ):
            with self.subTest(line=line, text=text):
                self.assertEqual(grade(names("Lia /Ventoinha/", *DEAD, extra=f"{line}\n"), text), expected)
        self.assertEqual(grade(names("莫风车", *DEAD, extra="1 ALIA @D0@\n"), "Rosa Papoila"), NOTHING)  # the record of somebody else

    def test_names_that_are_other_words_too(self) -> None:
        """Gil /Velho/ is no old Gil, and Mai /Le/ has a surname. Once nothing was left of such a name, and nobody said so."""
        for name in ("Gil /Velho/", "Ana /Novo/", "Ana /Moço/", "Rui /Filho/", "Rui /Junior/", "Nuno /Padre/", "Nuno /Capitão/", "Anita /Das/", "Mai /Le/", "Linh /Do/", "Ines /Van/", "Kim /La/", "Kam /O/", "Dom /Ventoinha/", "Gil /Ventoinha Velho/"):
            bare = name.replace("/", "")
            for text in (f"{bare} told me this.", f"Photo: {bare}", bare.upper()):
                with self.subTest(text=text):
                    self.assertEqual(grade(names(name, *DEAD), text), SURE)
        for name, text, expected in (("Son /Ventoinha/", "Son Ventoinha", PERHAPS), ("Filho /Ventoinha/", "Filho Ventoinha", PERHAPS), ("Gil /Velho/", "Gil o Velho, buried in 1712", HARDLY), ("Gil /Velho/", "Gil, o velho", NOTHING)):
            with self.subTest(text=text):
                self.assertEqual(grade(names(name, *DEAD), text), expected)

    def test_who_cannot_be_looked_for(self) -> None:
        for name, missing in (("Living /Ventoinha/", True), ("L. /Ventoinha/", True), ("Lia", True), ("Lia /?/", True), ("/Ventoinha/", True), ("", True), ("Lia Ventoinha", False), ("莫风", False), ("Kam /O/", False)):
            with self.subTest(name=name):
                self.assertEqual(names(name, *DEAD).without_a_name, ["@L@"] if missing else [])
        self.assertEqual(names("Lia", *DEAD, extra="2 SURN Ventoinha\n").without_a_name, [])
        nobody = ln.LivingNames(gm.parse_tree(f"{HEAD}0 @L@ INDI\n1 SEX F\n0 @D@ INDI\n1 SEX M\n0 TRLR\n".encode()), {"@L@"}, 1916, 2026)
        self.assertEqual((nobody.without_a_name, nobody.hits("Lia Ventoinha"), nobody.people(""), nobody.same_name("Lia")), (["@L@"], [], [], []))

    def test_a_number_that_two_people_have(self) -> None:
        """Programs read only the first one, and so did this search. The second one may be living as well."""
        raw = f"{HEAD}0 @L@ INDI\n1 NAME Gil /Cotovia/\n1 BIRT\n2 DATE 1705\n1 DEAT\n2 DATE 1769\n0 @L@ INDI\n1 NAME Lia /Ventoinha/\n{{}}0 TRLR\n"
        for facts, expected in (("1 BIRT\n2 DATE 3 MAY 1975\n", SURE), ("", SURE), ("1 BIRT\n2 DATE 1805\n", NOTHING), ("1 DEAT\n2 DATE 1990\n", NOTHING)):
            with self.subTest(facts=facts):
                home = tr.Facts(gm.parse_tree(raw.format(facts).encode()), gm.day_number(2026, 1, 1)).living_names
                self.assertEqual((grade(home, "Told by Lia Ventoinha."), grade(home, "Gil Cotovia")), (expected, NOTHING))

    def test_the_surname_of_the_husband_is_a_hint(self) -> None:
        home = names("Lia /Ventoinha/", *DEAD, families="0 @F@ FAM\n1 HUSB @D2@\n1 WIFE @L@\n")
        self.assertEqual([grade(home, text) for text in ("Lia Cotovia", "Lia Papoila", "Rui Cotovia", "Lia Cotovia remembers the house of 1850.")], [PERHAPS, NOTHING, NOTHING, HARDLY])
        two_surnames = names("Lia /Ventoinha/", "Rui /Cotovia Pisco/", families="0 @F@ FAM\n1 HUSB @D0@\n1 WIFE @L@\n")
        self.assertEqual([grade(two_surnames, text) for text in ("Lia Pisco", "Lia Cotovia")], [PERHAPS, NOTHING], "a wife takes his last surname")
        cousin = names("Lia /Cotovia/", *DEAD, families="0 @F@ FAM\n1 HUSB @D2@\n1 WIFE @L@\n")
        self.assertEqual(grade(cousin, "Lia Cotovia"), SURE, "her own surname counts more than that of her husband")

    def test_old_texts_stay_quiet(self) -> None:
        for name, text, expected in (
            ("Ana Maria /Ventoinha/", "The godmother in 1750 was Ana Maria, a widow.", HARDLY), ("António José /Ventoinha/", "Witnesses in 1750: António José, farmer.", HARDLY),
            ("Maria José /Ventoinha/", "Jesus, Maria, José", NOTHING), ("Maria da Conceição /Ventoinha/", "Chapel of Maria da Conceição.", NOTHING), ("Ana Maria /Ventoinha/", "Ana, daughter of Maria Ventoinha, 1712.", HARDLY),
            ("João /Vila/", "S. João da Vila", PERHAPS), ("João /Vila/", "The parish of S. João da Vila in 1712", HARDLY), ("José Maria /Ventoinha/", "Children in 1712: José e Maria.", NOTHING),
            ("May /Day/", "Baptized on May day 1712.", HARDLY), ("Rui /Vila Nova/", "Baptized at Vila Nova", NOTHING), ("Vicente de São José", "The registers of São Simão and São José", NOTHING),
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
        self.assertEqual([grade(names("Lia Graça /Ventoinha/", dead), "Lia Graça, Porto") for dead in ("Lia /Papoila/", "Lia Graça /Papoila/", "Lia Maria Graça /Papoila/")], [PERHAPS, NOTHING, NOTHING])

    def test_who_has_the_name_of_somebody_living(self) -> None:
        home = names("Lia Maria /Ventoinha/", "Maria Teresa /Ventoinha/", *DEAD)
        self.assertEqual([home.same_name(name) for name in ("Lia /Ventoinha/", "Lia Maria /Ventoinha/", "Maria /Ventoinha/", "Lia /Cotovia/")], [["@L@"], ["@L@"], [], []])


class AnswerTests(unittest.TestCase):
    def test_lines_are_the_lines_of_the_file(self) -> None:
        text = "First line\r\nLia Ven-\r\ntoinha\r\n\r\nphoto: lia ventoinha\r\n<p>\r\nLia\r\nVentoinha</p> and Lia Ventoinha\r\n"
        self.assertEqual([(hit.line, hit.sure) for hit in names("Lia /Ventoinha/").hits(text)], [(2, True), (5, False), (7, True), (8, True)])
        for page, lines in (("<a\nhref=x>Lia Ventoinha</a>", [2]), ("<i>Lia</i> Ventoinha\nLia Ventoinha\n<b>Lia</b> Ventoinha", [1, 2, 3])):  # each view of a page finds some of them
            self.assertEqual([hit.line for hit in names("Lia /Ventoinha/").hits(page)], lines)

    def test_no_cut_shows_half_a_name(self) -> None:
        """An answer shows only a part of a long note. Where the cut goes through "Lia Ventoinha", nothing in the part looks like her name."""
        home = names("Lia /Ventoinha/", *DEAD)
        cuts = {
            "a line with a label": lambda text: nr.statements(f"Pai: Gil Melro, {text}")[0].quote,
            "a doubt": lambda text: doubts.doubt_in(f"Perhaps this is another man. {text}"),
            "a doubt far behind": lambda text: doubts.doubt_in(f"{text} and perhaps this is another man."),
            "a date given up": lambda text: given_up.against(f"Born on 3 May 1700, not 4 May 1700, {text}", "BIRT", gm.parse_date("4 MAY 1700"), []),
            "a date given up far behind": lambda text: given_up.against(f"{text} was born on 3 May 1700, not 4 May 1700", "BIRT", gm.parse_date("4 MAY 1700"), []),
            "a sentence of a copy": lambda text: public_copy._sentence(f"The son of Gil {text}", re.search("son of", f"The son of Gil {text}")),
        }
        for kind, cut in cuts.items():
            shown = 0
            for length in range(0, 290, 3):
                for text in (("so and " * 50)[:length] + " Lia Ventoinha was here", "Lia Ventoinha " + ("so and " * 50)[:length]):
                    piece = cut(text)
                    self.assertTrue(piece, kind)
                    if re.search(r"\bLi?a?\b|\bV|oinha", piece):
                        shown += 1
                        self.assertEqual([*home.people(piece.whole)], ["@L@"], (kind, length, piece))
            self.assertGreater(shown, 20, kind)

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
