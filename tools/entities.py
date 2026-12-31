#!/usr/bin/env python3
"""Writes the table of named character references, for the code and for its spec.

The names come from html5lib's copy of the table in the HTML Standard, section 13.5. The table is
a flat list of numbers, one run per name: the name's length, its letters, a zero, and the one or
two characters that it stands for (the second is zero when there is one).

    tools/entities.py CRATE_DIR
"""
import sys
from html5lib.constants import entities

PART = 9000


def runs():
    for name, value in sorted(entities.items()):
        second = ord(value[1]) if len(value) > 1 else 0
        yield [len(name)] + [ord(c) for c in name] + [0, ord(value[0]), second]


def parts():
    part = []
    for run in runs():
        if len(part) + len(run) > PART:
            yield part
            part = []
        part += run
    yield part


def main(crate):
    spec = ["-- Written by tools/entities.py: the named character references of the HTML Standard.",
            "", "from Prim.Native.Nat use ℕ", "from std.List use List, [], ◌∷◌", ""]
    code = ["// Written by tools/entities.py: the named character references of the HTML Standard.", ""]
    for i, part in enumerate(parts()):
        spec += [f"abbrev pub part{i} : List ℕ", f"part{i} ="]
        spec += ["  " + "".join(f"{n} ∷ " for n in part[j:j + 24]) for j in range(0, len(part), 24)]
        spec += ["  []", ""]
        code += [f"pub const PART{i}: [u32; {len(part)}] = ["]
        code += ["    " + "".join(f"{n}, " for n in part[j:j + 24]).rstrip() for j in range(0, len(part), 24)]
        code += ["];", ""]
    open(f"{crate}/specs/Entities.antt", "w").write("\n".join(spec))
    open(f"{crate}/src/entities.rt", "w").write("\n".join(code))
    print(i + 1, "parts")


main(sys.argv[1])
