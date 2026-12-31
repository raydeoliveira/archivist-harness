"""Run all tests in temporary folders whose names look like register codes, years, pages or films.

    python3 -B tests/awkward_names.py [NUMBER]

Every NUMBER gives other names. Now and then the usual random names look like a code too, and then a test fails for no visible reason.
"""
from __future__ import annotations

import os
from pathlib import Path
import random
import re
import sys
import tempfile
from typing import Iterator
import unittest

TESTS = Path(__file__).resolve().parent
SHAPES = (  # 9 is any digit, x any letter, Y a year
    "9_x9xxxx", "99_99_9x", "_Y_xx", "YY", "_m0099_x", "f_99r_xx", "_9999999", "xx9_9_99", "crop_xxx", "_page_99",
    "cnt14_9x", "9_9_9_xx", "img_99xx", "act9_99_", "b_9999_x", "99999999", "_private", "living_9", "_s9_Y",
)


def names(seed: int) -> Iterator[str]:
    """Names without end, none of them twice."""
    pick, seen = random.Random(seed), set()
    fill = {"9": lambda: pick.choice("0123456789"), "x": lambda: pick.choice("abcdefghijklmnopqrstuvwxyz"), "Y": lambda: str(pick.randint(1550, 1999))}
    while True:
        name = re.sub("[9xY]", lambda found: fill[found[0]](), pick.choice(SHAPES))
        while name in seen:
            name += fill["x"]() + fill["9"]()
        seen.add(name)
        yield name


def main() -> int:
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    tempfile._name_sequence = names(seed)
    os.chdir(TESTS)
    sys.path.insert(0, str(TESTS))
    result = unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.discover(str(TESTS)))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
