"""Before a link goes into a tree, it is made on trial. Does a link that cannot be true ever get a GO, and a true one a STOP?

The families are invented, as in test_impossible_families.py. A link of a true family is taken out and asked for again. Then two people who have nothing
to do with each other are linked. The second calculation from there says whether birthdays exist that fit everything.
"""
from copy import copy, deepcopy
from datetime import date
from pathlib import Path
import random
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import preflight as pf  # noqa: E402
import tree_check as tc  # noqa: E402
from test_impossible_families import TODAY, Village  # noqa: E402
from test_tree_check import family, gedcom, person  # noqa: E402

TREES = 700
ONCE = ({"BIRT", "BAPM"}, {"DEAT", "BURI"})  # two records that both have such a date need no trial


class Today(date):
    @classmethod
    def today(cls) -> date:
        return TODAY


def answer(village: Village, one: str, other: str, relation: str) -> pf.Gate:
    """What `archivist before link --gedcom TREE` says. Everybody has another name, only two records of one person have the same."""
    records = []
    for who, sex in village.sex.items():
        name = one if relation == "same-as" and who == other else who
        records.append(person(who, f"N{name} /Melro{name}/", sex, *(f"{fact.tag} {fact.text}" for fact in village.facts[who])))
    records += [family(f"F{n}", man, woman, *children, wedding=wedding.text if wedding else "") for n, (man, woman, children, wedding) in enumerate(village.homes)]
    gate = pf.Gate("link", Path("."), {"gedcom": "tree.ged", "namesakes": "none"})
    with patch.object(pf.hio, "read_verified", return_value=gedcom(*records)), patch.object(pf, "date", Today):
        pf._link_in_tree(gate, [f"@{one}@", f"@{other}@"], relation, {"parents"})
    return gate


def linked(village: Village, one: str, other: str, relation: str) -> Village:
    village = deepcopy(village)
    if relation == "same-as":
        village.facts[one] = village.facts[one] + village.facts.pop(other)
        village.homes = [[one if who == other else who for who in home[:2]] + [[one if who == other else who for who in home[2]], home[3]] for home in village.homes]
        del village.sex[other]
    elif relation == "child-of":
        partner = f"P{len(village.sex)}"  # the other parent, of whom nothing is known
        village.sex[partner], village.facts[partner] = "F" if village.sex[other] == "M" else "M", []
        village.homes.append([*((other, partner) if village.sex[other] == "M" else (partner, other)), [one], None])
    else:
        village.homes.append([*((one, other) if village.sex[one] == "M" else (other, one)), [], None])
    return village


class TrialTests(unittest.TestCase):
    def test_a_true_link_gets_no_stop(self) -> None:
        tried = 0
        for seed in range(TREES):
            village, dice = Village(seed), random.Random(seed)
            homes = [home for home in village.homes if home[2]]
            if not homes or any(finding.level == "error" for finding in tc.run_tests(village.facts_of_the_tree(), pf._LINK_TESTS)):
                continue  # the invented families do not keep two births of one mother apart, for example
            man, woman, children, _ = home = dice.choice(homes)
            child = dice.choice(children)
            alone = copy(village)
            alone.homes = [[*one[:2], [who for who in one[2] if who != child or one is not home], one[3]] for one in village.homes]
            links = [(alone, child, man, "child-of"), (alone, child, woman, "child-of")]
            if any(child in one[:2] for one in village.homes):  # one record as a child, and another one as a husband or wife
                twice, second = deepcopy(village), "Z"
                twice.sex[second] = twice.sex[child]
                twice.facts[second] = [fact for fact in twice.facts[child] if fact.tag not in ONCE[0]]
                twice.facts[child] = [fact for fact in twice.facts[child] if fact.tag in ONCE[0]]
                twice.homes = [[*(second if who == child else who for who in one[:2]), *one[2:]] for one in twice.homes]
                links.append((twice, child, second, "same-as"))
            for tree, one, other, relation in links:
                gate = answer(tree, one, other, relation)
                self.assertNotEqual(gate.answer, pf.STOP, (seed, one, other, relation, gate.reasons))
                tried += 1
        self.assertGreater(tried, TREES)

    def test_a_link_that_cannot_be_true_gets_no_go(self) -> None:
        impossible = 0
        for seed in range(TREES):
            village, dice = Village(seed), random.Random(seed)
            for relation in ("child-of", "spouse-of", "same-as") if len(village.sex) > 1 else ():
                one, other = dice.sample(list(village.sex), 2)
                if (village.sex[one] == village.sex[other]) != (relation == "same-as") and relation != "child-of":
                    continue
                if relation == "same-as" and any(kind & {fact.tag for fact in village.facts[one]} and kind & {fact.tag for fact in village.facts[other]} for kind in ONCE):
                    continue
                if not linked(village, one, other, relation).can_be_true():
                    gate = answer(village, one, other, relation)
                    self.assertNotEqual(gate.answer, pf.GO, (seed, one, other, relation, gate.reasons))
                    impossible += 1
        self.assertGreater(impossible, TREES / 3)


if __name__ == "__main__":
    unittest.main()
