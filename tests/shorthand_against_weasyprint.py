#!/usr/bin/env python3
"""Checks specs/ of shorthand against WeasyPrint's expanders of `margin` and `padding`, which others wrote.

Usage: shorthand_against_weasyprint.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with weasyprint and tinycss2 installed.

Each case is a rule with a few declarations, some of them shorthands. WeasyPrint says whether a `margin` or a `padding`
is valid and which of its values each side takes. From that the script writes the rule out by hand, with the four sides
in the shorthand's place or nothing, and the spec's `expand` has to give the very nodes that the spec of the CSS parser
gives for the rule written out.

Two things aren't WeasyPrint's. It takes `margin: 1px inherit`, which CSS Cascade Level 4 doesn't, as `inherit` and the
like stand only alone, so a case with one of them beside another value is expected to be left out. And `background`
here is only a single color, so tinycss2's reader of colors says whether it becomes `background-color`. Values that
the `values` crate doesn't read yet, such as `calc()`, `rgb()`, viewport units and numbers with an exponent, aren't generated.
"""
import json, logging, pathlib, random, re, subprocess, sys, tempfile
import tinycss2, tinycss2.color4
from weasyprint.css.validation import preprocess_declarations

logging.getLogger("weasyprint").setLevel(logging.CRITICAL)
rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 300
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1888)
GLOBAL = ["inherit", "initial", "unset", "revert", "revert-layer"]
SIDES = ["top", "right", "bottom", "left"]


def weasy(text):
    return list(preprocess_declarations("http://x/", tinycss2.parse_blocks_contents(text)))


def lengths():
    """Up to five values whose numbers all differ, so that a side's value says which one it took."""
    numbers = random.sample(["0", "1", "2", "3.5", "12", "40", ".25", "100", "75", "-4", "-0.5", "+6"], 5)
    out = []
    for number in numbers:
        kind = random.random()
        if kind < 0.6:
            out.append(number + random.choice(["px", "px", "em", "rem", "pt", "pc", "in", "cm", "mm", "q", "PX", "%", "%"]))
        elif kind < 0.72:
            out.append("auto")
        elif kind < 0.8:
            out.append(number)
        elif kind < 0.9:
            out.append(random.choice(GLOBAL))
        else:
            out.append(random.choice(["foo", "#fff", "1px/2", "red", "\"a\"", "12zz"]))
    return out


def declaration():
    """A declaration as written, and the declarations that it is expected to become."""
    kind = random.random()
    important = random.choice(["", "", "", "!important", " !important", " ! IMPORTANT"])
    bang = "!important" if important else ""
    if kind < 0.65:
        name = random.choice(["margin", "padding", "MARGIN", "Padding"])
        values = lengths()[: random.choice([1, 1, 2, 2, 3, 4, 4, 5, 0])]
        text = name + ":" + random.choice(["", " "]) + random.choice([" ", "  ", "\n"]).join(values) + important
        low = name.lower()
        if len(values) > 1 and any(value in GLOBAL for value in values):
            return text, []
        if len(values) == 1 and values[0] in GLOBAL:
            return text, [f"{low}-{side}:{values[0]}{bang}" for side in SIDES]
        found = weasy(f"{low}: {' '.join(values)}")
        if not found:
            return text, []
        alone = [weasy(f"{low}-top: {value}") for value in values]
        out = []
        for side, (_, value, _) in zip(SIDES, found, strict=True):
            index = next(i for i, one in enumerate(alone) if one and one[0][1] == value)
            out.append(f"{low}-{side}:{values[index]}{bang}")
        return text, out
    if kind < 0.85:
        values = [random.choice(["red", "#abc", "#12345678", "transparent", "currentcolor", "RebeccaPurple", "none", "#ab", "12px",
                                 "inherit", "reds"]) for _ in range(random.choice([1, 1, 1, 2, 0]))]
        text = "background:" + " ".join(values) + important
        if len(values) != 1:
            return text, []
        token = tinycss2.parse_one_component_value(values[0])
        if values[0] in GLOBAL or tinycss2.color4.parse_color(token) is not None:
            return text, [f"background-color:{values[0]}{bang}"]
        return text, []
    text = random.choice(["color:red", "margin-top: 1px", "padding-left:bad", "margins: 1px", "display:block!important",
                          "margin-inline: 1px 2px", "background-color: blue", "x"])
    return text, [text]


def case():
    rules, written = "", ""
    for _ in range(random.randint(1, 2)):
        pairs = [declaration() for _ in range(random.randint(0, 4))]
        selector = random.choice(["a", "p.b", "#c > d"])
        end = random.choice(["", ";"])
        rules += selector + "{" + ";".join(text for text, _ in pairs) + end + "}"
        kept = [one for _, out in pairs for one in out]
        written += selector + "{" + ";".join(kept) + (end if kept else "") + "}"
    return rules, written


inputs = [case() for _ in range(count)]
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
    modules = (("ascii", "Ascii"), ("css", "Css"), ("sheet", "Sheet"), ("values", "Values"), ("shorthand", "Shorthand"))
    for crate, module in modules:
        spec = (crates / crate / "specs/Lib.antt").read_text().replace("pub mod Lemmas\n", "")
        for old, new in (("Rattle.ascii.specs", "Spec.Ascii"), ("Rattle.css.types", "Spec.Pieces"), ("Rattle.sheet.types", "Spec.Nodes"),
                         ("Rattle.values.specs", "Spec.Values")):
            spec = spec.replace(old, new)
        (source / f"{module}.antt").write_text(spec)
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in ["Pieces", "Nodes"] + [m for _, m in modules] + ["Cases"]))
    number = lambda text: "(" + "".join(f"{ord(c)} ∷ " for c in text) + "[])"

    def coder(crate, enum, name, base, inner=""):
        # A number for each node, and a different one for different nodes: code points are below 2,000,000.
        body = re.search(r"pub enum %s \{(.*?)\n\}" % enum, (crates / crate / "src/lib.rt").read_text(), re.S)[1]
        lines = [f"{name} : {enum} → ℕ"]
        for index, (it, args) in enumerate(re.findall(r"(\w+)(\(\w+\))?,", body)):
            if args == "(Piece)":
                lines.append(f"{name} ({it} p) = {inner} p")
            elif args:
                lines.append(f"{name} ({it} c) = {base + 2000000 * (index + 1)} + c")
            else:
                lines.append(f"{name} {it} = {base + index}")
        return "\n".join(lines) + "\n"

    pieces = re.findall(r"(\w+)(?:\(\w+\))?,", re.search(r"pub enum Piece \{(.*?)\n\}", (crates / "css/src/lib.rt").read_text(), re.S)[1])
    nodes = re.findall(r"(\w+)(?:\(\w+\))?,", re.search(r"pub enum Node \{(.*?)\n\}", (crates / "sheet/src/lib.rt").read_text(), re.S)[1])
    for first in range(0, count, 50):
        terms = ", ".join(f"case {number(rules)} {number(written)}" for rules, written in inputs[first:first + 50])
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ, ◌+◌
from std.List use List, [], ◌∷◌
from Spec.Pieces use {", ".join(pieces)}, Piece
from Spec.Nodes use {", ".join(nodes)}, Node
from Spec.Css use tokenize
from Spec.Sheet use parse
from Spec.Shorthand use expand

{coder("css", "Piece", "pcode", 100)}
{coder("sheet", "Node", "ncode", 200000000, "pcode")}
codes : List Node → List ℕ
codes [] = []
codes (n ∷ rest) = ncode n ∷ codes rest

-- The rule with its shorthands written out by the spec, and the rule written out by hand.
case : List ℕ → List ℕ → List (List ℕ)
case rules written = (7 ∷ codes (expand (parse (tokenize rules)))) ∷ (7 ∷ codes (parse (tokenize written))) ∷ []

pub cases : List (List (List ℕ))
cases = [ {terms} ]
""")
        done = subprocess.run([antt, "nf", "--whole", "--step-limit", "4000000000", source / "Cases.antt", "cases"],
                              capture_output=True, text=True)
        if done.returncode:
            sys.exit(done.stdout[-3000:] + done.stderr[-3000:])
        output += done.stdout

# The normal form is a list of pairs of lists, and each list of numbers starts with a 7.
found = [[int(word) for word in re.findall(r"\d+", part)] for part in re.split(r"(?<![\d])7 ∷", output)[1:]]
if len(found) != 2 * count:
    sys.exit(f"{len(found)} lists were printed for {count} cases")
wrong, shorthands = 0, 0
for index, (rules, written) in enumerate(inputs):
    shorthands += rules != written
    if found[2 * index] != found[2 * index + 1]:
        wrong += 1
        print(f"{rules!r}\n  is expected to become\n{written!r}")
sys.exit(f"{wrong} of {count} cases differ") if wrong else print(f"{count} rules are written out alike: {shorthands} of them changed")
