#!/usr/bin/env python3
"""Checks specs/ of cascade, after the specs it builds on, against a cascade put together from three libraries.

Usage: cascade_against_python.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with beautifulsoup4, cssselect and tinycss2 installed.

Each case is a page and a style sheet whose `z-index` declarations each have a number of their own. `winners` gives
the declaration that wins for each element, and this prints its number. On the other side, tinycss2 reads the rules,
Soup Sieve says which elements a selector matches, cssselect gives the selector's specificity, and a few lines here
pick the winner: `!important` first, then specificity, then the last.

The rules inside an at-rule are left out on both sides, as the spec says it does.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
import bs4, cssselect, soupsieve, tinycss2
from pages import page, selector_list

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 300
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1881)


def sheet():
    number, out = 0, ""
    for _ in range(random.randint(1, 6)):
        declarations = []
        for _ in range(random.randint(0, 3)):
            number += 1
            declarations.append(random.choice([f"z-index:{number}", f"z-index: {number}", f"Z-Index : {number} !important",
                                               f"z-index:{number}!IMPORTANT", "color: red", f"z-indexes: {number}", f"z: {number}"]))
        rule = selector_list() + random.choice(["{", " { "]) + random.choice([";", "; ", " ;"]).join(declarations) + random.choice(["}", ";}"])
        out += random.choice([rule, rule, rule, rule, f"@media screen {{ {rule} }}", "@import url(a);"]) + random.choice(["", " ", "\n"])
    return out


def expected(html, css):
    soup = bs4.BeautifulSoup(html, "html.parser")
    elements = soup.find_all(True)
    best = {id(element): ((False, (0, 0, 0)), 0) for element in elements}
    for rule in tinycss2.parse_stylesheet(css, skip_comments=True, skip_whitespace=True):
        if rule.type != "qualified-rule":
            continue
        prelude = tinycss2.serialize(rule.prelude)
        try:
            soupsieve.compile(prelude)
            selectors = [(text, cssselect.parse(text)[0].specificity()) for text in prelude.split(",")]
        except Exception:
            continue
        weights = {}
        for text, specificity in selectors:
            for element in soupsieve.select(text, soup):
                weights[id(element)] = max(weights.get(id(element), (0, 0, 0)), specificity)
        for declaration in tinycss2.parse_declaration_list(rule.content, skip_comments=True, skip_whitespace=True):
            if declaration.type == "declaration" and declaration.lower_name == "z-index":
                value = int(tinycss2.serialize(declaration.value).strip())
                for key, weight in weights.items():
                    if (declaration.important, weight) >= best[key][0]:
                        best[key] = ((declaration.important, weight), value)
    return [best[id(element)][1] for element in elements]


inputs = [(page(), sheet()) for _ in range(count)]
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
                                ("selector", "Lib", "Selector"), ("cascade", "Lib", "Cascade")):
        spec = (crates / crate / "specs" / f"{file}.antt").read_text()
        for line in ("pub mod Lemmas\n", "pub mod Entities\n"):
            spec = spec.replace(line, "")
        for old, new in (("Rattle.ascii.specs", "Spec.Ascii"), ("Rattle.tokenizer.specs.Entities", "Spec.Entities"),
                         ("Rattle.tokenizer.types", "Spec.Types"), ("Rattle.css.types", "Spec.Pieces"),
                         ("Rattle.selector.types", "Spec.Parts"), ("Rattle.sheet.types", "Spec.Nodes"),
                         ("Rattle.selector.specs", "Spec.Selector"), ("Rattle.css.specs", "Spec.Css"), ("Rattle.sheet.specs", "Spec.Sheet")):
            spec = spec.replace(old, new)
        (source / f"{module}.antt").write_text(spec)
    modules = ("Types", "Pieces", "Parts", "Nodes", "Ascii", "Entities", "Tokenizer", "Tree", "Dom", "Css", "Sheet", "Selector",
               "Cascade", "Cases")
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in modules))
    number = lambda text: "(" + "".join(f"{ord(c)} ∷ " for c in text) + "[])"
    for first in range(0, count, 25):
        # The 7 in front keeps an empty result from printing as a bare `[]`.
        terms = ", ".join(f"(7 ∷ case {number(html)} {number(css)})" for html, css in inputs[first:first + 25])
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ, ◌*◌, ◌+◌, ◌-◌
from native.Bool use eqb
from native.List use drop
from std.Bool use Bool, cond
from std.List use List, [], ◌∷◌
from Spec.Types use Event
from Spec.Pieces use Digit
from Spec.Nodes use Node, Tok, DeclEnd
from Spec.Tokenizer use tokenize
from Spec.Tree use build
from Spec.Dom use links
from Spec.Css use tokenize as pieces
from Spec.Sheet use parse
from Spec.Selector use is_start
from Spec.Cascade use winners, Best

-- The number that a declaration's value spells.
digits : ℕ → List Node → ℕ
digits sum [] = sum
digits sum (Tok (Digit c) ∷ rest) = digits (sum * 10 + (c - 48)) rest
digits sum (DeclEnd ∷ rest) = sum
digits sum (_ ∷ rest) = digits sum rest

value : ℕ → List Node → ℕ
value place nodes = cond (eqb place 0) 0 (digits 0 (drop place nodes))

-- The values that win, for the events that start an element.
values : List Node → List Event → List Best → List ℕ
values nodes [] best = []
values nodes (e ∷ rest) [] = []
values nodes (e ∷ rest) (b ∷ best) = cond (is_start e) (value b.2 nodes ∷ values nodes rest best) (values nodes rest best)

won : List Event → List Node → List ℕ
won tree nodes = values nodes tree (winners tree (links tree) nodes {number("z-index")})

case : List ℕ → List ℕ → List ℕ
case html css = won (build (tokenize html)) (parse (pieces css))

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
wrong, styled, elements = 0, 0, 0
for (html, css), printed in zip(inputs, lists, strict=True):
    found = [int(word) for word in re.findall(r"\d+", printed)][1:]
    want = expected(html, css)
    styled += sum(1 for value in want if value)
    elements += len(want)
    if found != want:
        wrong += 1
        print(f"{html}\n  {css!r}\n  spec    {found}\n  python  {want}")
sys.exit(f"{wrong} of {count} cases differ") if wrong else print(
    f"{count} cases give the same winners: a declaration wins for {styled} of {elements} elements")
