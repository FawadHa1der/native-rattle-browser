#!/usr/bin/env python3
"""Checks specs/ of layout, after the specs of style and what it builds on, against WeasyPrint's layout.

Usage: layout_against_weasyprint.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with weasyprint installed.

Each case is a tree of `div` and `span` elements and a style sheet. The spec's `layout` gives each block's border
box in a viewport 800px wide. WeasyPrint, a layout engine that others wrote, lays out the same page on a page 800px
wide with no margin, and its block boxes must be in the same places with the same sizes. The spec keeps a percentage
in 64ths of a percent and a length in 64ths of a pixel, so each box may be off by a little, and these add up down
the page: the boxes must agree to 0.03px for each element of the page, and to a tenth of a pixel at least.

The cases stay inside what the spec says it covers: no text, no vertical margins, which WeasyPrint collapses, no
negative margins, no percentage heights, and no display but `block`, `inline`, `flow-root` and `none`: a `list-item` has a marker, which is text.
Lengths are only put on elements that are blocks. Some are written with the shorthands `margin` and `padding`.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
import weasyprint
from weasyprint.layout import LayoutContext  # noqa: F401, a check that the layout engine loads

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 200
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1885)
VIEW = 800


def tree(counter, depth=0):
    counter[0] += 1
    name = "span" if depth and random.random() < 0.15 else "div"
    attributes = {"data-n": str(counter[0])}
    if name == "div":
        if random.random() < 0.5:
            attributes["class"] = random.choice(["x", "y", "z", "x y", "hid"])
        if random.random() < 0.3:
            attributes["id"] = random.choice(["a", "b", "c"])
    children = [tree(counter, depth + 1) for _ in range(random.randint(1 if depth < 1 else 0, 3 if depth < 3 else 0))]
    return (name, attributes, children)


def length(auto, percent=True):
    kinds = ["px", "px", "px", "em", "pt"] + (["%", "%"] if percent else []) + (["auto", "auto"] if auto else [])
    kind = random.choice(kinds)
    if kind == "auto":
        return "auto"
    if kind == "%":
        return f"{random.choice([5, 10, 25, 33.3, 50, 75, 100, 120])}%"
    if kind == "em":
        return f"{random.choice([0.5, 1, 2, 10])}em"
    if kind == "pt":
        return f"{random.choice([3, 7.5, 12, 90])}pt"
    return f"{random.choice([0, 1, 2.5, 8, 20, 64, 100, 300, 700, 900])}px"


def sheet():
    out = ".hid { display: none }\n" if random.random() < 0.7 else ""
    if random.random() < 0.3:
        out += "span { display: block; " + random.choice(["", f"width: {length(True)}; ", f"padding-left: {length(False)}; "]) + "}\n"
    for _ in range(random.randint(0, 6)):
        selector = random.choice(["div", "div div", "div > div", ".x", ".y", ".z", "#a", "#b", "#c", "div.x", ".x .y", "div:first-child",
                                  "div + div", ".x, .z", "div div div", "[class]"])
        declarations = []
        for _ in range(random.randint(1, 3)):
            name = random.choice(["width", "width", "height", "margin-left", "margin-right", "padding-top", "padding-right",
                                  "padding-bottom", "padding-left", "display", "margin", "padding", "padding"])
            if name == "margin":
                # Only the sides: top and bottom stay zero, as WeasyPrint collapses vertical margins.
                value = random.choice([f"0 {length(True)}", f"0 {length(True)} 0", f"0 {length(True)} 0 {length(True)}", "0", "0 bogus"])
            elif name == "padding":
                value = " ".join(length(False) for _ in range(random.randint(1, 4)))
            elif name == "display":
                value = random.choice(["block", "block", "flow-root", "bogus"])
            elif name == "height":
                value = length(True, percent=False)
            else:
                value = length(not name.startswith("padding"))
            declarations.append(f"{name}: {value}{random.choice(['', '', ' !important'])}")
        out += f"{selector} {{ {'; '.join(declarations)} }}\n"
    return out


def html(node):
    name, attributes, children = node
    return f"<{name}{''.join(f' {key}={value!r}' for key, value in attributes.items())}>{''.join(map(html, children))}</{name}>".replace("'", '"')


def flatten(node, out, ids):
    """The tree's events, and for each element's id, which is its start's index and one, its `data-n`."""
    name, attributes, children = node
    ids[len(out) + 1] = int(attributes["data-n"])
    out += ["StartTag"] + [f"Name {ord(c)}" for c in name]
    for key, value in attributes.items():
        out += ["Attribute"] + [f"Letter {ord(c)}" for c in key] + [f"Value {ord(c)}" for c in value]
    out.append("TagDone")
    for child in children:
        flatten(child, out, ids)
    out.append("EndTag")


def expected(node, css):
    page = weasyprint.HTML(string=f"<html><body>{html(node)}</body></html>").render(stylesheets=[weasyprint.CSS(
        string=f"@page {{ size: {VIEW}px 1000000px; margin: 0 }} html, body {{ margin: 0; padding: 0 }}\n" + css)]).pages[0]
    found = {}

    def walk(box):
        element = getattr(box, "element", None)
        # A block with blocks inside an inline element is cut into boxes that name the same element: its own comes first.
        if element is not None and element.get("data-n") and type(box).__name__ == "BlockBox" and int(element.get("data-n")) not in found:
            found[int(element.get("data-n"))] = (box.border_box_x(), box.border_box_y(), box.border_width(), box.border_height())
        for child in getattr(box, "children", []):
            walk(child)

    walk(page._page_box)
    return found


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
                          ("cascade", "Cascade"), ("values", "Values"), ("shorthand", "Shorthand"), ("style", "Style"),
                          ("layout", "Layout")):
        spec = (crates / crate / "specs/Lib.antt").read_text().replace("pub mod Lemmas\n", "")
        for old, new in (("Rattle.ascii.specs", "Spec.Ascii"), ("Rattle.tokenizer.types", "Spec.Types"), ("Rattle.css.types", "Spec.Pieces"),
                         ("Rattle.selector.types", "Spec.Parts"), ("Rattle.sheet.types", "Spec.Nodes"),
                         ("Rattle.selector.specs", "Spec.Selector"), ("Rattle.css.specs", "Spec.Css"), ("Rattle.sheet.specs", "Spec.Sheet"), ("Rattle.cascade.specs", "Spec.Cascade"),
                         ("Rattle.values.specs", "Spec.Values"), ("Rattle.shorthand.specs", "Spec.Shorthand"),
                         ("Rattle.style.specs", "Spec.Style")):
            spec = spec.replace(old, new)
        (source / f"{module}.antt").write_text(spec)
    modules = ("Types", "Pieces", "Parts", "Nodes", "Ascii", "Dom", "Css", "Sheet", "Selector", "Cascade", "Values", "Shorthand", "Style",
               "Layout", "Cases")
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in modules))
    number = lambda text: "(" + "".join(f"{ord(c)} ∷ " for c in text) + "[])"
    maps = []
    for first in range(0, count, 20):
        terms = []
        for node, css in inputs[first:first + 20]:
            listed, ids = [], {}
            flatten(node, listed, ids)
            maps.append(ids)
            # The 7 in front keeps an empty result from printing as a bare `[]`.
            terms.append(f"(7 ∷ case ({' ∷ '.join(listed)} ∷ []) {number(css)})")
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ
from native.Bool use eqb
from std.Bool use Bool, cond
from std.List use List, [], ◌∷◌
from Spec.Types use Event, StartTag, EndTag, Name, Attribute, Letter, Value, TagDone
from Spec.Nodes use Node
from Spec.Dom use links
from Spec.Css use tokenize as pieces
from Spec.Sheet use parse
from Spec.Style use boxes, fonts, leads, whites
from Spec.Layout use layout, Rect

agent : List Node
agent = parse (pieces {number("div{display:block}")})

-- Five numbers for each rectangle that has an id.
listed : List Rect → List ℕ
listed [] = []
listed (r ∷ rest) = cond (eqb r.0 0) (listed rest) (r.0 ∷ r.1 ∷ r.2 ∷ r.3 ∷ r.4 ∷ listed rest)

case : List Event → List ℕ → List ℕ
case tree css =
  listed (layout ({VIEW * 64}, 38400) tree (boxes tree (links tree) agent (parse (pieces css))) (fonts tree (links tree) agent (parse (pieces css)))
    (leads tree (links tree) agent (parse (pieces css)) (fonts tree (links tree) agent (parse (pieces css))))
    (whites tree (links tree) agent (parse (pieces css))))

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
wrong, blocks = 0, 0
for (node, css), ids, printed in zip(inputs, maps, lists, strict=True):
    numbers = [int(word) for word in re.findall(r"\d+", printed)][1:]
    found = {ids[numbers[i]]: tuple(value / 64 for value in numbers[i + 1 : i + 5]) for i in range(0, len(numbers), 5)}
    want = expected(node, css)
    blocks += len(want)
    slack = max(0.1, 0.03 * len(ids))
    alike = found.keys() == want.keys() and all(abs(a - b) <= slack for key in want for a, b in zip(found[key], want[key]))
    if not alike:
        wrong += 1
        print(f"{html(node)}\n{css}  spec       {dict(sorted(found.items()))}\n  WeasyPrint {dict(sorted(want.items()))}")
sys.exit(f"{wrong} of {count} cases differ") if wrong else print(f"{count} cases give WeasyPrint's boxes: {blocks} blocks")
