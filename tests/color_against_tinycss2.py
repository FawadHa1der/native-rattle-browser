#!/usr/bin/env python3
"""Checks `color` in specs/ of values against tinycss2's reader of colors, which others wrote from the same standard.

Usage: color_against_tinycss2.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with tinycss2 installed.

Each case is a declaration's value: `#` with digits, a name, or something that is neither. The named colors in
crates/values come from the webcolors package and CSS Color Level 4, and tinycss2 has its own table.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
import tinycss2, tinycss2.color4

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 300
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1886)
NAMES = sorted(tinycss2.color4._COLOR_KEYWORDS) if hasattr(tinycss2.color4, "_COLOR_KEYWORDS") else []
if len(NAMES) < 140:
    sys.exit("tinycss2's table of named colors wasn't found")
GLOBAL = {"inherit": 30, "initial": 31, "unset": 32, "revert": 33, "revert-layer": 34}


def value():
    kind = random.random()
    if kind < 0.45:
        text = "#" + "".join(random.choice("0123456789abcdefABCDEF" + ("gz" if random.random() < 0.05 else ""))
                             for _ in range(random.choice([3, 3, 4, 6, 6, 6, 8, 8, 1, 2, 5, 7, 9])))
    elif kind < 0.9:
        text = random.choice(NAMES)
        text = random.choice([text, text, text.upper(), text.capitalize(), text + "s", text[:-1]])
    else:
        text = random.choice(["transparent", "currentcolor", "CurrentColor", "inherit", "initial", "unset", "revert", "revert-layer",
                              "auto", "none", "12px", "#", ""])
    return text + random.choice(["", "", "", " ", " red", "0"])


def expected(text):
    word = text.strip().lower()
    if word in GLOBAL:
        return (GLOBAL[word], 0)
    tokens = [token for token in tinycss2.parse_component_value_list(text) if token.type != "whitespace"]
    if len(tokens) != 1 or tokens[0].type not in ("ident", "hash"):
        return (0, 0)
    color = tinycss2.color4.parse_color(tokens[0])
    if color is None:
        return (0, 0)
    if color == "currentcolor":
        return (2, 0)
    red, green, blue = (round(part * 255) for part in color.to("srgb").coordinates)
    return (1, ((red * 256 + green) * 256 + blue) * 256 + round(color.alpha * 255))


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
from std.List use List, [], ◌∷◌
from Spec.Css use tokenize
from Spec.Sheet use parse
from Spec.Values use color

-- A color as two numbers. The value starts after the selector's three pieces, `Rule`, `Block`, `Decl` and a letter.
case : List ℕ → List ℕ
case text = (color (drop 7 (parse (tokenize text)))).0 ∷ (color (drop 7 (parse (tokenize text)))).1 ∷ []

pub cases : List (List ℕ)
cases = [ {terms} ]
""")
        done = subprocess.run([antt, "nf", "--whole", "--step-limit", "4000000000", source / "Cases.antt", "cases"],
                              capture_output=True, text=True)
        if done.returncode:
            sys.exit(done.stdout[-3000:] + done.stderr[-3000:])
        output += done.stdout

found = [int(word) for word in re.findall(r"\d+", output)]
if len(found) != 2 * count:
    sys.exit(f"{len(found)} numbers were printed for {count} cases")
wrong, colors = 0, 0
for index, text in enumerate(inputs):
    got, want = tuple(found[2 * index : 2 * index + 2]), expected(text)
    colors += want[0] == 1
    if got != want:
        wrong += 1
        print(f"{text!r}\n  spec      {got}\n  tinycss2  {want}")
sys.exit(f"{wrong} of {count} values differ") if wrong else print(f"{count} values are read alike: {colors} of them colors")
