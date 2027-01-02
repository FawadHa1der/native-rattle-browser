#!/usr/bin/env python3
"""Checks specs/ of values against tinycss2's numbers and WeasyPrint's table of units.

Usage: length_against_weasyprint.py RATTLE_REPOSITORY ANTT_BINARY UNITS_PY [COUNT], with tinycss2 installed. UNITS_PY is
weasyprint/css/units.py from WeasyPrint's wheel, which `pip download --no-deps weasyprint` fetches and `unzip` opens.

Each case is a declaration's value. The spec's `length`, after the specs of the CSS tokenizer and parser, gives its
kind, sign and size in 64ths. On the other side tinycss2 reads the number and the unit, and the table says how many
pixels a unit is. The sizes may differ by one 64th, because the table's numbers are floating point.

The numbers have at most three decimal places and no exponent, and the units are the ones the spec says it covers,
with a few that it doesn't, which must give no length.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
import tinycss2

rattle, antt, units = (pathlib.Path(arg).resolve() for arg in sys.argv[1:4])
count = int(sys.argv[4]) if len(sys.argv) > 4 else 300
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1883)
# The table is a dictionary of numbers, so it is read without loading the rest of WeasyPrint.
PIXELS = eval(re.search(r"LENGTHS_TO_PIXELS = (\{.*?\})", units.read_text(), re.S)[1], {})
PIXELS = {unit.lower(): size for unit, size in PIXELS.items()}
GLOBAL = {"inherit": 30, "initial": 31, "unset": 32, "revert": 33, "revert-layer": 34}


def value():
    kind = random.random()
    if kind < 0.1:
        return random.choice(["auto", "AUTO", "inherit", "Initial", "unset", "revert", "revert-layer", "none", "autos", "auto auto"])
    number = random.choice(["", "", "-", "+"]) + random.choice([
        str(random.randint(0, 2000)), f"{random.randint(0, 300)}.{random.randint(0, 999):03}", f".{random.randint(0, 99)}",
        f"{random.randint(0, 40)}.{random.randint(0, 9)}", "0", "0.0", str(random.randint(0, 3 * 10 ** random.randint(3, 9)))])
    unit = random.choice(["px", "px", "px", "PX", "em", "rem", "pt", "pc", "in", "cm", "mm", "q", "Q", "%", "%", "", "ex", "vw", "pxx", "p"])
    return number + unit + random.choice(["", "", " ", " 2px", "px"])


def expected(text):
    tokens = [token for token in tinycss2.parse_component_value_list(text) if token.type != "whitespace"]
    if len(tokens) != 1:
        return (0, False, 0)
    token = tokens[0]
    if token.type == "ident":
        word = token.lower_value
        return (1 if word == "auto" else GLOBAL.get(word, 0), False, 0)
    negative = token.type in ("number", "dimension", "percentage") and token.representation.startswith("-")
    if token.type == "percentage":
        size = min(abs(token.value), 1000000) * 64
        return (3, negative and int(size) != 0, size)
    if token.type == "number":
        return (2, False, 0) if token.value == 0 else (0, False, 0)
    if token.type == "dimension" and token.lower_unit in ("em", "rem"):
        # A font size settles these later: they stay as thousandths of the unit.
        size = min(abs(token.value), 1000000) * 1000
        return (4 if token.lower_unit == "em" else 5, negative and int(size) != 0, size)
    if token.type == "dimension" and token.lower_unit in PIXELS:
        size = min(abs(token.value), 1000000) * PIXELS[token.lower_unit] * 64
        return (2, negative and int(size) != 0, size)
    return (0, False, 0)


inputs = [value() for _ in range(count)]
output = ""
with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder, "src")
    source.mkdir()
    mounts = {"std": str(rattle / "antt/lib"), "native": str(rattle / "antt/lib/native")}
    pathlib.Path(folder, "antt-project.json").write_text(
        json.dumps({"name": "Spec", "mounts": mounts, "native-extensions": ["nat"]}))

    def types(crate, enum, imports=""):
        # The compiler generates these types from src/lib.rt, so this reads them there.
        body = re.search(r"pub enum %s \{(.*?)\n\}" % enum, (crates / crate / "src/lib.rt").read_text(), re.S)[1]
        lines = ["from Prim.Native.Nat use ℕ", imports, f"pub data {enum} : Type 0 where"]
        lines += [f"  {it} : {({'(u32)': 'ℕ', '(Piece)': 'Piece'}[args] + ' → ') if args else ''}{enum}"
                  for it, args in re.findall(r"(\w+)(\(\w+\))?,", body)]
        return "\n".join(lines) + "\n"

    (source / "Pieces.antt").write_text(types("css", "Piece"))
    (source / "Nodes.antt").write_text(types("sheet", "Node", "from Spec.Pieces use Piece"))
    for crate, module in (("ascii", "Ascii"), ("css", "Css"), ("sheet", "Sheet"), ("values", "Values")):
        spec = (crates / crate / "specs/Lib.antt").read_text().replace("pub mod Lemmas\n", "")
        for old, new in (("Rattle.ascii.specs", "Spec.Ascii"), ("Rattle.css.types", "Spec.Pieces"), ("Rattle.sheet.types", "Spec.Nodes")):
            spec = spec.replace(old, new)
        (source / f"{module}.antt").write_text(spec)
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in ("Pieces", "Nodes", "Ascii", "Css", "Sheet", "Values", "Cases")))
    number = lambda text: "(" + "".join(f"{ord(c)} ∷ " for c in text) + "[])"
    for first in range(0, count, 100):
        terms = ", ".join(f"case {number('a{b:' + text + '}')}" for text in inputs[first:first + 100])
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ
from native.List use drop
from std.Bool use Bool, cond
from std.List use List, [], ◌∷◌
from Spec.Css use tokenize
from Spec.Sheet use parse
from Spec.Values use length

-- A length as three numbers. The value starts after the selector's three pieces, `Rule`, `Block`, `Decl` and a letter.
case : List ℕ → List ℕ
case text = (length (drop 7 (parse (tokenize text)))).0 ∷ cond (length (drop 7 (parse (tokenize text)))).1 1 0
  ∷ (length (drop 7 (parse (tokenize text)))).2 ∷ []

pub cases : List (List ℕ)
cases = [ {terms} ]
""")
        done = subprocess.run([antt, "nf", "--whole", "--step-limit", "4000000000", source / "Cases.antt", "cases"],
                              capture_output=True, text=True)
        if done.returncode:
            sys.exit(done.stdout[-3000:] + done.stderr[-3000:])
        output += done.stdout

found = [int(word) for word in re.findall(r"\d+", output)]
if len(found) != 3 * count:
    sys.exit(f"{len(found)} numbers were printed for {count} cases")
wrong, lengths = 0, 0
for number, text in enumerate(inputs):
    kind, negative, size = found[3 * number : 3 * number + 3]
    want = expected(text)
    lengths += want[0] in (2, 3, 4, 5)
    if kind != want[0] or abs(size - min(want[2], 4000000000)) > 1 or (size > 1 and bool(negative) != want[1]):
        wrong += 1
        print(f"{text!r}\n  spec    {(kind, bool(negative), size)}\n  python  {want}")
sys.exit(f"{wrong} of {count} values differ") if wrong else print(f"{count} values are read alike: {lengths} of them lengths or percentages")
