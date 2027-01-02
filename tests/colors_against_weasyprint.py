#!/usr/bin/env python3
"""Checks `colors` in specs/ of style, after the specs it builds on, against WeasyPrint's computed styles.

Usage: colors_against_weasyprint.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with weasyprint installed.

Each case is a page and a style sheet with declarations of `color`. The specs tokenize and build the page, and
`colors` gives the color of each element. WeasyPrint, whose cascade and inheritance others wrote, computes `color`
for the same elements, and the two must agree in each of red, green, blue and alpha.

The values are the ones that the `values` crate reads: hex and named colors, `transparent`, `currentcolor` and
`inherit` and the like, with a few that aren't colors. `unset` and `revert` aren't among them, as WeasyPrint doesn't take them here.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
import weasyprint
from weasyprint.css import get_all_computed_styles
from pages import page

rattle, antt = (pathlib.Path(arg).resolve() for arg in sys.argv[1:3])
count = int(sys.argv[3]) if len(sys.argv) > 3 else 300
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1890)


def sheet():
    out = ""
    for _ in range(random.randint(1, 5)):
        selector = random.choice(["div", "span", "b", "em", "*", ".x", ".y", "#x", "#y", "div b", "div > span", ".x .y", "* *", "[lang]",
                                  "div, span", "div.x", ":first-child", "[title] + *"])
        declarations = []
        for _ in range(random.randint(1, 2)):
            value = random.choice(["red", "#123", "#abcdef", "#12345678", "#abcd", "transparent", "currentcolor", "inherit", "initial",
                                   "RebeccaPurple", "Blue", "bogus", "12px", "#12", "", "red blue", "INHERIT",
                                   f"#{random.getrandbits(24):06x}", f"#{random.getrandbits(32):08x}"])
            name = random.choice(["color"] * 6 + ["background-color", "COLOR", "colors"])
            declarations.append(f"{name}:{random.choice(['', ' '])}{value}{random.choice(['', '', ' ', ' !important'])}")
        out += f"{selector} {{ {'; '.join(declarations)} }}\n"
    return out


def expected(html, css):
    document = weasyprint.HTML(string=html)
    style_for = get_all_computed_styles(document, user_stylesheets=[weasyprint.CSS(string=css)])
    out = []
    for element in document.etree_element.iter():
        color = style_for(element)["color"]
        red, green, blue = (round(part * 255) for part in color.to("srgb").coordinates)
        out.append(((red * 256 + green) * 256 + blue) * 256 + round(color.alpha * 255))
    return out


inputs = []
for _ in range(count):
    # The page has its `html`, `head` and `body`, which WeasyPrint's parser would add and the tree builder here doesn't yet.
    inputs.append((f"<html><head></head><body>{page()}</body></html>", sheet()))
output = ""
with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder, "src")
    source.mkdir()
    mounts = {"std": str(rattle / "antt/lib"), "native": str(rattle / "antt/lib/native")}
    pathlib.Path(folder, "antt-project.json").write_text(
        json.dumps({"name": "Spec", "mounts": mounts, "native-extensions": ["nat"]}))

    def types(crate, enums, imports=""):
        # The compiler generates these types from src/lib.rt, so this reads them there.
        lines = ["from Prim.Native.Nat use ℕ", imports]
        for enum in enums:
            body = re.search(r"pub enum %s \{(.*?)\n\}" % enum, (crates / crate / "src/lib.rt").read_text(), re.S)[1]
            lines.append(f"pub data {enum} : Type 0 where")
            lines += [f"  {it} : {({'(u32)': 'ℕ', '(Piece)': 'Piece'}[args] + ' → ') if args else ''}{enum}"
                      for it, args in re.findall(r"(\w+)(\(\w+\))?,", body)]
        return "\n".join(lines) + "\n"

    (source / "Types.antt").write_text(types("tokenizer", ["State", "Event"]))
    (source / "Pieces.antt").write_text(types("css", ["Piece"]))
    (source / "Parts.antt").write_text(types("selector", ["Part"]))
    (source / "Nodes.antt").write_text(types("sheet", ["Node"], "from Spec.Pieces use Piece"))
    for crate, file, module in (("ascii", "Lib", "Ascii"), ("tokenizer", "Entities", "Entities"), ("tokenizer", "Lib", "Tokenizer"),
                                ("tree", "Lib", "Tree"), ("dom", "Lib", "Dom"), ("css", "Lib", "Css"), ("sheet", "Lib", "Sheet"),
                                ("selector", "Lib", "Selector"), ("cascade", "Lib", "Cascade"), ("values", "Lib", "Values"),
                                ("shorthand", "Lib", "Shorthand"), ("style", "Lib", "Style")):
        spec = (crates / crate / "specs" / f"{file}.antt").read_text()
        for line in ("pub mod Lemmas\n", "pub mod Entities\n"):
            spec = spec.replace(line, "")
        for old, new in (("Rattle.ascii.specs", "Spec.Ascii"), ("Rattle.tokenizer.specs.Entities", "Spec.Entities"),
                         ("Rattle.tokenizer.types", "Spec.Types"), ("Rattle.css.types", "Spec.Pieces"),
                         ("Rattle.selector.types", "Spec.Parts"), ("Rattle.sheet.types", "Spec.Nodes"),
                         ("Rattle.selector.specs", "Spec.Selector"), ("Rattle.css.specs", "Spec.Css"), ("Rattle.sheet.specs", "Spec.Sheet"), ("Rattle.cascade.specs", "Spec.Cascade"),
                         ("Rattle.values.specs", "Spec.Values"), ("Rattle.shorthand.specs", "Spec.Shorthand")):
            spec = spec.replace(old, new)
        (source / f"{module}.antt").write_text(spec)
    modules = ("Types", "Pieces", "Parts", "Nodes", "Ascii", "Entities", "Tokenizer", "Tree", "Dom", "Css", "Sheet", "Selector",
               "Cascade", "Values", "Shorthand", "Style", "Cases")
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in modules))
    number = lambda text: "(" + "".join(f"{ord(c)} ∷ " for c in text) + "[])"
    for first in range(0, count, 25):
        # The 7 in front keeps an empty result from printing as a bare `[]`.
        terms = ", ".join(f"(7 ∷ case {number(html)} {number(css)})" for html, css in inputs[first:first + 25])
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ
from std.Bool use Bool, cond
from std.List use List, [], ◌∷◌
from Spec.Types use Event
from Spec.Tokenizer use tokenize
from Spec.Tree use build
from Spec.Dom use links
from Spec.Css use tokenize as pieces
from Spec.Sheet use parse
from Spec.Style use is_start, colors

-- The color at each event that starts an element.
picks : List Event → List ℕ → List ℕ
picks [] found = []
picks (e ∷ rest) [] = []
picks (e ∷ rest) (c ∷ found) = cond (is_start e) (c ∷ picks rest found) (picks rest found)

case : List ℕ → List ℕ → List ℕ
case html css = picks (build (tokenize html)) (colors (build (tokenize html)) (links (build (tokenize html))) (parse (pieces css)))

pub cases : List (List ℕ)
cases = [ {terms} ]
""")
        done = subprocess.run([antt, "nf", "--whole", "--step-limit", "4000000000", source / "Cases.antt", "cases"],
                              capture_output=True, text=True)
        if done.returncode:
            sys.exit(done.stdout[-3000:] + done.stderr[-3000:])
        output += done.stdout

lists, depth, at = [], 0, None
# The normal form is a list of lists, `(a ∷ b ∷ []) ∷ .. ∷ []`.
for position, char in enumerate(output):
    if char == "(":
        depth += 1
        at = position if depth == 1 else at
    elif char == ")":
        depth -= 1
        if depth == 0:
            lists.append(output[at + 1 : position])
wrong, elements, colored = 0, 0, 0
for (html, css), printed in zip(inputs, lists, strict=True):
    found = [int(word) for word in re.findall(r"\d+", printed)][1:]
    want = expected(html, css)
    elements += len(want)
    colored += sum(value != 255 for value in want)
    if found != want:
        wrong += 1
        print(f"{html}\n{css}  spec        {found}\n  WeasyPrint  {want}")
sys.exit(f"{wrong} of {count} cases differ") if wrong else print(
    f"{count} cases give WeasyPrint's colors: {elements} elements, {colored} of them not black")
