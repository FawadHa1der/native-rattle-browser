#!/usr/bin/env python3
"""Checks `sizes` in specs/ of style, after the specs it builds on, against a reference put together from libraries.

Usage: sizes_against_python.py RATTLE_REPOSITORY ANTT_BINARY UNITS_PY [COUNT], with beautifulsoup4, cssselect and tinycss2
installed. UNITS_PY is weasyprint/css/units.py from WeasyPrint's wheel, as for length_against_weasyprint.py.

Each case is a page, a style sheet for the user agent, one for the author, and one of `width`, `height`, the four margins and the four paddings. The spec
gives the property's computed value for each element. On the other side tinycss2 reads the rules and the numbers,
WeasyPrint's table gives the units, Soup Sieve matches the selectors, cssselect weighs them, and a few lines here
drop the values a property doesn't take, give each side its value of a `margin` or a `padding`, pick the winner in
each sheet and settle `inherit` and the like: with no declaration of the author's, and with `revert`, the user
agent's length stands. The user agent's sheets here have lengths and `auto` only, as a real one does. No sheet
sets a font size, so an em is 16px: layout_against_chromium.py covers the rest.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
import bs4, cssselect, soupsieve, tinycss2
from pages import page

rattle, antt, units = (pathlib.Path(arg).resolve() for arg in sys.argv[1:4])
count = int(sys.argv[4]) if len(sys.argv) > 4 else 300
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1884)
PROPERTIES = ["width", "height", "margin-top", "margin-right", "margin-bottom", "margin-left", "padding-top", "padding-right",
              "padding-bottom", "padding-left"]
# The table is a dictionary of numbers, so it is read without loading the rest of WeasyPrint.
PIXELS = eval(re.search(r"LENGTHS_TO_PIXELS = (\{.*?\})", units.read_text(), re.S)[1], {})
PIXELS = {unit.lower(): size for unit, size in PIXELS.items()} | {"em": 16, "rem": 16}
GLOBAL = ["inherit", "initial", "unset", "revert", "revert-layer"]


def agent(name):
    out = ""
    for _ in range(random.randint(0, 3)):
        selector = random.choice(["div", "span", "b", "em", "*", "div b", "div > span", "div, span", "[lang]"])
        value = random.choice(["auto", "0", "8px", "1em", "40px", "1em 0", "0 40px", "2%", "bogus", "-3px", "1px 2px 3px 4px"])
        other = random.choice([name] * 4 + ["margin", "padding", "width"])
        out += f"{selector} {{ {other}: {value} }}\n"
    return out


def sheet(name):
    out = ""
    for _ in range(random.randint(1, 5)):
        selector = random.choice(["div", "span", "b", "em", "*", ".x", ".y", "#x", "#y", "div b", "div > span", ".x .y", "* *", "[lang]",
                                  "div, span", "div.x", ":first-child", "[title] + *"])
        declarations = []
        for _ in range(random.randint(1, 2)):
            value = random.choice(["auto", "inherit", "initial", "unset", "revert", "bogus", "0", "-0", "3", "1px", "-1px", "2.5em",
                                   "-2.5em", "50%", "-50%", "10pt", "1in", "-1cm", "4vw", "1px 2px", "1px 2px 3%", "0 auto", "4px 3px 2px 1px", "1px inherit", "", ".5px", "100PX", "INHERIT",
                                   f"{random.randint(0, 999)}px", f"-{random.randint(1, 99)}.{random.randint(0, 99)}pt"])
            other = random.choice([name] * 6 + PROPERTIES + ["margin", "margin", "padding", "padding", name.upper()])
            declarations.append(f"{other}:{random.choice(['', ' '])}{value}{random.choice(['', '', ' ', ' !important'])}")
        out += f"{selector} {{ {'; '.join(declarations)} }}\n"
    return out


def read(tokens, name):
    """A value as (kind, negative, size in 64ths), or None when the property doesn't take it."""
    tokens = [token for token in tokens if token.type != "whitespace"]
    if len(tokens) != 1:
        return None
    token = tokens[0]
    if token.type == "ident":
        word = token.lower_value
        if word == "auto":
            return None if name.startswith("padding") else (1, False, 0)
        return (word, False, 0) if word in GLOBAL else None
    if token.type == "number":
        return (2, False, 0) if token.value == 0 else None
    if token.type == "percentage":
        kind, size = 3, abs(token.value) * 64
    elif token.type == "dimension" and token.lower_unit in PIXELS:
        kind, size = 2, abs(token.value) * PIXELS[token.lower_unit] * 64
    else:
        return None
    negative = token.representation.startswith("-") and int(size) != 0
    if negative and not name.startswith("margin"):
        return None
    return (kind, negative, size)


def side(tokens, name):
    """What a `margin` or a `padding` gives one side, or None when the shorthand isn't valid: CSS Box Level 3."""
    if "-" not in name:
        return None
    parts = [token for token in tokens if token.type != "whitespace"]
    values = [read([part], name) for part in parts]
    if not 1 <= len(parts) <= 4 or None in values or (len(parts) > 1 and any(value[0] in GLOBAL for value in values)):
        return None
    which = {"top": [0, 0, 0, 0], "right": [0, 1, 1, 1], "bottom": [0, 0, 2, 2], "left": [0, 1, 1, 3]}[name.split("-")[1]]
    return values[which[len(parts) - 1]]


def winners(soup, css, name):
    """The value of the declaration that wins for each element of a page, by the element's `id()`."""
    best = {}
    for rule in tinycss2.parse_stylesheet(css, skip_comments=True, skip_whitespace=True):
        weights = {}
        for text in tinycss2.serialize(rule.prelude).split(","):
            for element in soupsieve.select(text, soup):
                weights[id(element)] = max(weights.get(id(element), (0, 0, 0)), cssselect.parse(text)[0].specificity())
        for declaration in tinycss2.parse_declaration_list(rule.content, skip_comments=True, skip_whitespace=True):
            if declaration.type == "declaration" and declaration.lower_name in (name, name.split("-")[0]):
                value = read(declaration.value, name) if declaration.lower_name == name else side(declaration.value, name)
                if value is not None:
                    for key, weight in weights.items():
                        if key not in best or (declaration.important, weight) >= best[key][0]:
                            best[key] = ((declaration.important, weight), value)
    return {key: value for key, (_, value) in best.items()}


def expected(html, ua, css, name):
    soup = bs4.BeautifulSoup(html, "html.parser")
    ours, theirs = winners(soup, css, name), winners(soup, ua, name)
    initial = (1, False, 0) if name in ("width", "height") else (2, False, 0)
    out = []
    for element in soup.find_all(True):
        value = ours.get(id(element), ("revert", False, 0))
        if value[0] == "inherit":
            value = element.parent.computed if isinstance(element.parent, bs4.Tag) and element.parent.name != "[document]" else initial
        elif value[0] in ("revert", "revert-layer"):
            value = theirs.get(id(element), initial)
        elif value[0] in GLOBAL:
            value = initial
        element.computed = value
        out.append(value)
    return out


inputs = []
for _ in range(count):
    name = random.choice(PROPERTIES)
    inputs.append((page(), agent(name), sheet(name), name))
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
        terms = ", ".join(f"(7 ∷ case {number(html)} {number(ua)} {number(css)} {PROPERTIES.index(name) + 1})" for html, ua, css, name in inputs[first:first + 25])
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ
from std.Bool use Bool, cond
from std.List use List, [], ◌∷◌
from Spec.Types use Event
from Spec.Tokenizer use tokenize
from Spec.Tree use build
from Spec.Dom use links
from Spec.Css use tokenize as pieces
from Spec.Sheet use parse
from Spec.Values use Length
from Spec.Style use fonts, is_start, sizes

-- Three numbers for each event that starts an element.
picks : List Event → List Length → List ℕ
picks [] found = []
picks (e ∷ rest) [] = []
picks (e ∷ rest) (l ∷ found) = cond (is_start e) (l.0 ∷ cond l.1 1 0 ∷ l.2 ∷ picks rest found) (picks rest found)

sizing : List Event → List ℕ → List ℕ → ℕ → List ℕ
sizing tree ua css which =
  picks tree (sizes tree (links tree) (parse (pieces ua)) (parse (pieces css)) (fonts tree (links tree) (parse (pieces ua)) (parse (pieces css))) which)

case : List ℕ → List ℕ → List ℕ → ℕ → List ℕ
case html ua css which = sizing (build (tokenize html)) ua css which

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
wrong, elements, styled = 0, 0, 0
for (html, ua, css, name), printed in zip(inputs, lists, strict=True):
    numbers = [int(word) for word in re.findall(r"\d+", printed)][1:]
    found = [(numbers[i], bool(numbers[i + 1]), numbers[i + 2]) for i in range(0, len(numbers), 3)]
    want = expected(html, ua, css, name)
    elements += len(want)
    styled += sum(1 for value in want if value[2])
    alike = len(found) == len(want) and all(
        f[0] == w[0] and abs(f[2] - w[2]) <= 1 and (f[2] <= 1 or f[1] == w[1]) for f, w in zip(found, want))
    if not alike:
        wrong += 1
        print(f"{html}\n  user agent {ua!r}\n  {name}: {css!r}\n  spec    {found}\n  python  {want}")
sys.exit(f"{wrong} of {count} cases differ") if wrong else print(
    f"{count} cases give the same lengths: {elements} elements, {styled} of them with a size that isn't zero")
