#!/usr/bin/env python3
"""Checks the borders and background colors that specs/ of style and shorthand give, after the specs they build on,
against Chromium.

Usage: borders_against_chromium.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with Node and its `playwright` package,
which brings Chromium.

Each case is a tree of `div` elements and a style sheet that sets borders in every way the specs read: the twelve
properties such as `border-top-width`, the shorthands `border-width`, `border-style` and `border-color` with one to
four values, and `border`, `border-top`, `border-right`, `border-bottom` and `border-left` with a width, a style and a
color in any order. Some colors are `rgb()` and `hsl()` with spaces inside, which are one value. Many values are
wrong on purpose, and a declaration with one must be ignored whole. The sheets also set `color`, which a border has
when it has no color of its own, and `font-size`, for widths in em.

Some elements have a `style` attribute with such declarations, which win over the sheet's of the same importance.
A few attributes hold a `}` or a `{`, which must spoil only the declaration that they are in.

For every element and each of its four sides, the spec's used border width, which is a whole number of pixels, its
border style, and its border color must be what Chromium computes, and so must its `background-color`, which the
sheets set with `currentcolor` and `inherit` too, and through `background` with one color.
"""
import json, pathlib, random, re, subprocess, sys, tempfile

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 200
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1906)
SIDES = ["top", "right", "bottom", "left"]
STYLES = ["none", "hidden", "dotted", "dashed", "solid", "double", "groove", "ridge", "inset", "outset"]


def tree(counter, depth=0):
    counter[0] += 1
    attributes = {"data-n": str(counter[0])}
    if random.random() < 0.6:
        attributes["class"] = random.choice(["x", "y", "z", "x y"])
    if random.random() < 0.3:
        attributes["style"] = inline()
    children = [tree(counter, depth + 1) for _ in range(random.randint(1 if depth < 1 else 0, 2 if depth < 2 else 0))]
    return ("div", attributes, children)


def width():
    return random.choice(["thin", "medium", "thick", "1px", "4px", "10px", "0.5em", "2.5px", "0", "0.4px", "1rem", "3pt", "THICK"])


def style():
    return random.choice(["solid", "solid", "solid", "dotted", "dashed", "double", "groove", "ridge", "inset", "outset", "none", "hidden", "Solid"])


def color():
    return random.choice(["red", "blue", "#0f0", "#00ff0080", "#1234", "transparent", "currentcolor", "rebeccapurple", "GREEN", "#abcdef",
                          "CurrentColor", "rgb(1 2 3)", "rgb(10, 20, 30)", "rgba(0,0,0,0.5)", "RGB( 255 , 0 , 0 )", "hsl(120 50% 30% / 0.5)",
                          "hsl(210, 25%, 75%)", "rgb(50% 0% 100% / 25%)"])


def wide():
    return random.choice(["inherit", "initial", "unset", "revert"])


def wrong():
    return random.choice(["bogus", "10%", "-1px", "auto", "1", "#12", "solid-ish", "1px2"])


def one(kind):
    if random.random() < 0.08:
        return wrong()
    return {"width": width, "style": style, "color": color}[kind]()


def declaration():
    pick = random.random()
    if pick < 0.12:
        return f"color: {random.choice(['red', 'blue', '#080', 'inherit', 'currentcolor', '#11223380', 'bogus'])}"
    if pick < 0.22:
        if random.random() < 0.3:
            # A `background` with a length is a valid one that places an image, which the spec doesn't read yet.
            return f"background: {random.choice([color, color, color, wide])() if random.random() < 0.8 else random.choice(['bogus', '#12', '1px2'])}"
        return f"background-color: {random.choice([color, color, color, wide, wrong])()}"
    if pick < 0.26:
        return f"font-size: {random.choice(['10px', '20px', '2em', '32px'])}"
    if pick < 0.42:
        kind = random.choice(["width", "style", "color"])
        return f"border-{random.choice(SIDES)}-{kind}: {wide() if random.random() < 0.15 else one(kind)}"
    if pick < 0.64:
        kind = random.choice(["width", "style", "color"])
        values = [one(kind) for _ in range(random.choice([1, 1, 2, 3, 4, 4, 5]))]
        if random.random() < 0.1:
            values[random.randrange(len(values))] = wide()
        return f"border-{kind}: {' '.join(values)}"
    name = random.choice(["border", "border", "border"] + [f"border-{side}" for side in SIDES])
    if random.random() < 0.08:
        return f"{name}: {wide()}"
    kinds = random.sample(["width", "style", "color"], random.randint(1, 3))
    values = [one(kind) for kind in kinds]
    odd = random.random()
    if odd < 0.06:
        values.append(one(random.choice(kinds)))
    elif odd < 0.1:
        values.insert(random.randrange(len(values) + 1), wide())
    elif odd < 0.13:
        values = []
    return f"{name}: {' '.join(values)}"


def inline():
    """The value of a `style` attribute."""
    parts = [declaration() + random.choice(["", "", "", " !important"]) for _ in range(random.randint(0, 3))]
    odd = random.random()
    if odd < 0.08:
        parts.insert(random.randrange(len(parts) + 1), random.choice(["}", "color: red }", "{ color: red }", "} color: blue", "border: 2px solid !important }",
                                                                       "div { color: red }", "@media x { } color: blue", "color: (}) red", "color"]))
    return random.choice(["; ", ";", " ; "]).join(parts) + random.choice(["", "", ";", " "])


def sheet():
    out = ""
    for _ in range(random.randint(1, 6)):
        selector = random.choice(["div", "div div", "div > div", ".x", ".y", ".z", "div.x", ".x .y", "div:first-child", "div + div", ".x, .z",
                                  "[class]"])
        declarations = [declaration() + random.choice(["", "", "", " !important"]) for _ in range(random.randint(1, 3))]
        out += f"{selector} {{ {'; '.join(declarations)} }}\n"
    return out


def html(node):
    name, attributes, children = node
    return f"<{name}{''.join(f' {key}={value!r}' for key, value in attributes.items())}>{''.join(map(html, children))}</{name}>".replace("'", '"')


def flatten(node, out, ids):
    """The tree's events, and for each element's id, which is its start's index and one, its `data-n`."""
    name, attributes, children = node
    if "data-n" in attributes:
        ids[len(out) + 1] = int(attributes["data-n"])
    out += ["StartTag"] + [f"Name {ord(c)}" for c in name]
    for key, value in attributes.items():
        out += ["Attribute"] + [f"Letter {ord(c)}" for c in key] + [f"Value {ord(c)}" for c in value]
    out.append("TagDone")
    for child in children:
        flatten(child, out, ids)
    out.append("EndTag")


def rgba(text):
    """A color as Chromium writes it, as red, green, blue and alpha in one number."""
    parts = [float(part) for part in re.findall(r"[\d.]+", text)]
    alpha = round(parts[3] * 255) if len(parts) > 3 else 255
    return (int(parts[0]) << 24) + (int(parts[1]) << 16) + (int(parts[2]) << 8) + alpha


def expected(cases):
    """Chromium's borders for each case, by `data-n`: thirteen numbers as the spec gives them."""
    pages = [f"<!DOCTYPE html><html><head><style>html, body {{ margin: 0; padding: 0 }}\n{css}</style></head>"
             f"<body>{html(node)}</body></html>" for node, css in cases]
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder, "cases.json")
        path.write_text(json.dumps(pages))
        done = subprocess.run(["node", pathlib.Path(__file__).resolve().parent / "chromium_borders.js", path], capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stderr[-3000:])
    return [{int(key): tuple([round(float(w[:-2]) * 64) for w in widths] + [STYLES.index(s) + 1 for s in styles] + [rgba(c) for c in colors]
                        + [rgba(ground)])
             for key, (widths, styles, colors, ground) in found.items()} for found in json.loads(done.stdout)]


inputs = [(tree([0]), sheet()) for _ in range(count)]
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
    for crate, module in (("ascii", "Ascii"), ("dom", "Dom"), ("css", "Css"), ("sheet", "Sheet"), ("selector", "Selector"),
                          ("cascade", "Cascade"), ("values", "Values"), ("shorthand", "Shorthand"), ("style", "Style")):
        spec = (crates / crate / "specs/Lib.antt").read_text().replace("pub mod Lemmas\n", "")
        for old, new in (("Rattle.ascii.specs", "Spec.Ascii"), ("Rattle.tokenizer.types", "Spec.Types"), ("Rattle.css.types", "Spec.Pieces"),
                         ("Rattle.selector.types", "Spec.Parts"), ("Rattle.sheet.types", "Spec.Nodes"),
                         ("Rattle.selector.specs", "Spec.Selector"), ("Rattle.css.specs", "Spec.Css"), ("Rattle.sheet.specs", "Spec.Sheet"), ("Rattle.cascade.specs", "Spec.Cascade"),
                         ("Rattle.values.specs", "Spec.Values"), ("Rattle.shorthand.specs", "Spec.Shorthand")):
            spec = spec.replace(old, new)
        (source / f"{module}.antt").write_text(spec)
    modules = ("Types", "Pieces", "Parts", "Nodes", "Ascii", "Dom", "Css", "Sheet", "Selector", "Cascade", "Values", "Shorthand", "Style",
               "Cases")
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in modules))
    number = lambda text: "(" + "".join(f"{ord(c)} ∷ " for c in text) + "[])"
    maps = []
    for first in range(0, count, 10):
        terms = []
        for node, css in inputs[first:first + 10]:
            listed, ids = [], {}
            flatten(("html", {}, [("body", {}, [node])]), listed, ids)
            maps.append(ids)
            # The 7 in front keeps an empty result from printing as a bare `[]`.
            terms.append(f"(7 ∷ styled ({' ∷ '.join(listed)} ∷ []) (parse (pieces {number(css)})))")
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ, ◌+◌
from native.Bool use eqb
from std.Bool use Bool, cond
from std.List use List, [], ◌∷◌, ◌++◌
from Spec.Types use Event, StartTag, EndTag, Name, Attribute, Letter, Value, TagDone
from Spec.Nodes use Node
from Spec.Dom use links
from Spec.Css use tokenize as pieces
from Spec.Sheet use parse
from Spec.Style use fonts, rims, lines, colors, hues, backgrounds, Dye
from Spec.Cascade use inline
from Spec.Values use Length

agent : List Node
agent = parse (pieces {number("div{display:block}")})

widths : List Length → List ℕ
widths [] = []
widths (l ∷ rest) = l.2 ∷ widths rest

tints : List Dye → List ℕ
tints [] = []
tints (d ∷ rest) = d.1 ∷ tints rest

side : List Event → List Node → ℕ → List ℕ
side tree author s =
  widths (rims tree (links tree) agent author (fonts tree (links tree) agent author) s)
    ++ lines tree (links tree) agent author s
    ++ tints (hues tree (links tree) author (colors tree (links tree) author) s)

-- For each side, every event's border width, then every event's style, then every event's color; and then every
-- event's background color.
case : List Event → List Node → List ℕ
case tree author =
  side tree author 1 ++ side tree author 2 ++ side tree author 3 ++ side tree author 4
    ++ backgrounds tree (links tree) author (colors tree (links tree) author)

-- The author's style is the sheet and then the tree's `style` attributes.
styled : List Event → List Node → List ℕ
styled tree sheet = case tree (sheet ++ inline tree)

pub cases : List (List ℕ)
cases = [ {", ".join(terms)} ]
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
wrong, elements = 0, 0
for (node, css), ids, printed, want in zip(inputs, maps, lists, expected(inputs), strict=True):
    numbers = [int(word) for word in re.findall(r"\d+", printed)][1:]
    events = len(numbers) // 13
    assert events * 13 == len(numbers)
    # numbers[(side * 3 + what) * events + event], with `what` 0 for a width, 1 for a style and 2 for a color.
    found = {n: tuple([numbers[(side * 3 + what) * events + id - 1] for what in range(3) for side in range(4)] + [numbers[12 * events + id - 1]])
             for id, n in ids.items()}
    elements += len(want)
    if found != want:
        wrong += 1
        print(f"{html(node)}\n{css}" + "".join(f"  {n}: spec {found.get(n)}\n     Chromium {want[n]}\n" for n in sorted(want) if found.get(n) != want[n]))
sys.exit(f"{wrong} of {count} cases differ") if wrong else print(
    f"{count} cases give Chromium's borders and backgrounds: {elements} elements, each with four widths, styles and colors and a background")
