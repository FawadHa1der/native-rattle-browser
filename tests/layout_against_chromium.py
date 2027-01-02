#!/usr/bin/env python3
"""Checks specs/ of layout and the font sizes of style, after the specs they build on, against Chromium.

Usage: layout_against_chromium.py RATTLE_REPOSITORY ANTT_BINARY [COUNT [html]], with Node and its `playwright` package,
which brings Chromium.

Each case is a tree of `div` and `span` elements and a style sheet. The spec's `layout` gives each block's border
box in a viewport 800px wide. Chromium lays out the same page in a window 800px wide, and its blocks must be in the
same places with the same sizes. Both keep lengths in 64ths of a pixel, but round a percentage in their own ways,
and these add up down the page: the boxes must agree to 0.03px for each element of the page, and to a tenth of a
pixel at least.

Each element's computed `font-size` must be Chromium's too, to 0.001px for each element of the page: Chromium
keeps a font size as a floating-point number and the spec in 64000ths of a pixel. The sheets set font sizes in every way
the spec reads, and lengths in em and rem go by them. The spec is given each page inside an `html` element, whose
font size rem goes by; that element's own box isn't compared, because the spec lays it out as any block.

Every third page is all about fonts: elements one inside the other, each with a `font-family` and a `font-size`.
A family that is `monospace` alone has smaller text, and the families are written in ways that are and aren't valid.

Borders have widths and styles, and a border with no style has no width. The sheets also set `box-sizing`,
`min-width`, `max-width`, `min-height` and `max-height`. Heights are in percent too, which count where the parent's
height is given, and for the `html` element, whose parent is the window, 600px high.

The cases have top and bottom margins, which collapse: between blocks, into a parent, and through empty blocks and
empty elements with no box. They stay inside what the spec says it covers: no text, no negative margins,
and no display but `block`, `inline`, `flow-root` and `none`. One thing is left out on purpose:
an empty block whose margins collapse with its parent's top margin. CSS 2.1 puts its top at its parent's, and the
spec puts it where it would be with a bottom border, so its own rectangle, which has no height, isn't compared.

With `html` after the count, the pages are a `body` with HTML's elements in it, such as `p`, `blockquote` and `ul`,
the spec is given crates/style/ua.css for the user agent, and Chromium uses its own style sheet: this compares the
margins and paddings that HTML's elements start with. A `p` and a `dd` have no children there, because an HTML
parser closes them when certain elements start, and the pages are given to the spec as trees. No rule there gives
a `span` a margin or a padding while it is inline: an inline element with those makes a line even when it is empty,
and the spec has no inline boxes yet.
"""
import json, pathlib, random, re, subprocess, sys, tempfile

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 200
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
real = len(sys.argv) > 4 and sys.argv[4] == "html"
random.seed(1892 if real else 1891)
VIEW = 800
INSIDE = ["div", "div", "p", "p", "blockquote", "figure", "ul", "ul", "ol", "dl", "dd", "menu", "dir", "section", "h1", "h2", "h3", "h4",
          "h5", "h6", "pre", "pre", "listing"]
# Elements whose family the default style sheet makes `monospace`, which has smaller text.
MONO = ["code", "tt", "kbd", "samp"]
FAMILIES = ["monospace", "monospace", "monospace", "MonoSpace", "serif", "serif", "monospace, serif", "monospace, monospace", "'monospace'",
            "a b", "inherit", "initial", "unset", "revert", "12px", "a, inherit", "default", "a default", "foo, monospace", "monospace,",
            '"x y", monospace', "a(b)", "a 1", "'a' b", "a  b , c", "inherit a", " monospace ", "bogus", "a, 'b' c", "a 'b'", "a(b), c",
            ",x", "serif, default", "default, serif", "initial x", "x, unset", "'inherit'", '"default"', "x, 'y z' ,w", "default",
            "a, inherit", "monospace,", "revert-layer x", "UNSET", "Initial"]
# Names that mix words and strings, which aren't valid, and the like.
ODD = ["a 'b'", "a 'b'", "'a' b", "x, a 'b'", "a 'b', x", "'a' 'b'", "a, , b", "a,, b", "a b 'c'", "x 'y z'", "a ,'b' , c d", "'a', b c"]
SIZES = ["xx-small", "x-small", "small", "medium", "large", "x-large", "xx-large", "xxx-large"]


def font_page():
    """A page that is all about fonts: elements one inside the other, each with its own family and font size."""
    count = random.randint(2, 5)
    node = None
    for index in range(count, 0, -1):
        name = random.choice(["div", "div", "pre", "listing", "blockquote", "code", "kbd", "h1"]) if real else "div"
        if name == "h1" and node and node[0] == "h1":
            # An HTML parser closes a heading when another starts right inside it.
            name = "div"
        node = (name, {"data-n": str(index + (1 if real else 0)), "class": f"f{index}"}, [node] if node else [])
    if real:
        node = ("body", {"data-n": "1", "class": "f0"}, [node])
    out = ""
    for index in ["html"] + [f".f{index}" for index in range(0 if real else 1, count + 1)]:
        declarations = []
        if random.random() < (0.3 if index == "html" else 0.7):
            declarations.append(f"font-family: {random.choice(['monospace', 'monospace', 'monospace', 'serif', 'serif', 'inherit', 'initial'])}")
            if random.random() < 0.5:
                # One that may not be valid, after one that is: a declaration that isn't valid leaves the earlier one.
                declarations.append(f"font-family: {random.choice(FAMILIES + ODD)}")
        if random.random() < (0.3 if index == "html" else 0.7):
            declarations.append("font-size: " + random.choice(SIZES + SIZES + ["larger", "smaller", "2em", "0.5em", "150%", "12px", "20px", "1.5rem",
                                                                               "inherit", "initial", "initial", "unset", "revert", "1em"]))
        random.shuffle(declarations) if random.random() < 0.2 else None
        if declarations:
            out += f"{index} {{ {'; '.join(declarations)} }}\n"
    return node, out


def tree(counter, depth=0, parent=""):
    counter[0] += 1
    name = "span" if depth and random.random() < 0.15 else "div"
    if real and name == "span" and random.random() < 0.5:
        name = random.choice(MONO)
    if real and name == "div":
        # An HTML parser closes a heading when another starts right inside it.
        name = random.choice([name for name in INSIDE if not (name[0] == "h" and parent[:1] == "h")]) if depth else "body"
    attributes = {"data-n": str(counter[0])}
    if name != "span" and name not in MONO and (depth or not real):
        if random.random() < 0.5:
            attributes["class"] = random.choice(["x", "y", "z", "x y", "hid"])
        if random.random() < 0.3:
            attributes["id"] = random.choice(["a", "b", "c"])
    most = 0 if name in ("p", "dd") else 3 if depth < 3 else 0
    children = [tree(counter, depth + 1, name) for _ in range(random.randint(1 if depth < 1 else 0, most))]
    return (name, attributes, children)


def length(auto, percent=True):
    kinds = ["px", "px", "px", "em", "pt", "rem"] + (["%", "%"] if percent else []) + (["auto", "auto"] if auto else [])
    kind = random.choice(kinds)
    if kind == "auto":
        return "auto"
    if kind == "%":
        return f"{random.choice([5, 10, 25, 33.3, 50, 75, 100, 120])}%"
    if kind in ("em", "rem"):
        return f"{random.choice([0.5, 1, 2, 10])}{kind}"
    if kind == "pt":
        return f"{random.choice([3, 7.5, 12, 90])}pt"
    return f"{random.choice([0, 1, 2.5, 8, 20, 64, 100, 300, 700, 900])}px"


def above():
    """A top or bottom margin: not `auto`, which is zero there, and not negative."""
    return random.choice(["0", "5px", "10px", "10px", "20px", "33px", "1em", "5%", "12pt"])


def sheet():
    out = ".hid { display: none }\n" if random.random() < 0.7 else ""
    if random.random() < 0.3:
        out += f"html {{ font-size: {random.choice(['10px', '20px', '150%', 'larger', '2rem', 'x-small', '1.5em'])} }}\n"
    if real and random.random() < 0.3:
        # Only the font of these: a margin or a padding would make a line.
        sizes = ["12px", "2em", "150%", "larger", "smaller", "x-large", "small", "medium", "xx-small", "xxx-large", "large", "x-small",
                 "xx-large", "inherit", "initial", "unset", "revert", "1.5rem"]
        for _ in range(random.randint(1, 2)):
            out += (f"{random.choice(['code, tt', 'kbd, samp', 'code', 'pre code', 'kbd', 'pre', 'listing', 'body'])} "
                    f"{{ {random.choice([f'font-size: {random.choice(sizes)}', f'font-family: {random.choice(FAMILIES)}'])} }}\n")
    if random.random() < 0.15:
        out += f"{random.choice(['html', 'html', 'body', 'div', '.x', 'span'])} {{ font-family: {random.choice(FAMILIES)} }}\n"
    if random.random() < 0.3:
        out += f"html {{ {random.choice(['height', 'height', 'min-height', 'max-height'])}: {random.choice(['100%', '100%', '50%', '300px', '10%'])} }}\n"
    if random.random() < 0.2:
        out += f"html, body {{ height: {random.choice(['100%', '100%', '50%'])} }}\n"
    if random.random() < 0.2:
        out += f"body {{ {random.choice(['height', 'min-height'])}: {random.choice(['100%', '50%', '200px'])} }}\n"
    if random.random() < 0.4:
        # A height that is given, and heights in percent that may go by it.
        out += f"{random.choice(['div', 'div div', '.x', '.y', 'div > div', '[class]'])} {{ height: {random.choice(['100px', '240px', '50%', '10em'])} }}\n"
        for _ in range(random.randint(1, 2)):
            out += (f"{random.choice(['div div', 'div > div', '.x', '.y', '.z', 'div div div', 'div:first-child', 'span'])} "
                    f"{{ {random.choice(['height', 'height', 'min-height', 'max-height'])}: {random.choice(['50%', '100%', '25%', '120%', '33.3%'])} }}\n")
    if random.random() < 0.3:
        out += "span { display: block; " + random.choice(["", f"width: {length(True)}; ", f"padding-left: {length(False)}; "]) + "}\n"
    for _ in range(random.randint(0, 6)):
        selector = random.choice(["div", "div div", "div > div", ".x", ".y", ".z", "#a", "#b", "#c", "div.x", ".x .y", "div:first-child",
                                  "div + div", ".x, .z", "div div div", "[class]"]
                                 + (["p", "ul", "body", "blockquote", "dd", "ul ul", "body > [class]", "p + p", "ol, dl", "h1", "h2, h3", "h5", "pre", "pre", "pre > [class]", "listing, xmp"] if real else []))
        declarations = []
        for _ in range(random.randint(1, 3)):
            name = random.choice(["font-size", "font-size", "font-size", "font-family", "font-family", "border-top-width", "border-left-width", "border-bottom-width",
                                  "border-right-width", "border-top-style", "border-top-style", "border-bottom-style", "border-bottom-style",
                                  "border-left-style", "border-right-style", "width", "width", "height", "margin-left", "margin-right", "margin-top", "margin-top", "margin-bottom",
                                  "margin-bottom", "padding-top", "padding-right",
                                  "padding-bottom", "padding-left", "display", "margin", "padding", "padding",
                                  "box-sizing", "box-sizing", "min-width", "max-width", "max-width", "min-height", "min-height", "max-height"])
            if name.endswith("-style"):
                value = random.choice(["solid", "solid", "dotted", "double", "none", "hidden", "inherit", "bogus", "initial", "SOLID", "revert"])
            elif name == "box-sizing":
                value = random.choice(["border-box", "border-box", "border-box", "content-box", "inherit", "bogus", "initial", "BORDER-BOX"])
            elif name == "min-width":
                value = random.choice([length(True), length(True), "none", "-5px"])
            elif name == "max-width":
                value = random.choice([length(False), length(False), length(False), "none", "auto", "-5px", "inherit"])
            elif name == "min-height":
                value = random.choice([length(True), length(True), "none", "50px", "inherit"])
            elif name == "max-height":
                value = random.choice([length(False), length(False), "none", "auto", "0", "30px"])
            elif name.startswith("border"):
                value = random.choice(["thin", "medium", "thick", "1px", "4px", "10px", "0.5em", "2.5px", "0", "inherit", "10%", "auto", "-1px",
                                       "1rem", "initial"])
            elif name == "font-family":
                value = random.choice(FAMILIES)
            elif name == "font-size":
                value = random.choice(["12px", "20px", "2em", "0.5em", "1.2em", "150%", "80%", "larger", "smaller", "x-large", "small", "medium",
                                       "xx-small", "xxx-large", "inherit", "initial", "unset", "revert", "1.5rem", "2rem", "24pt", "bogus",
                                       "-2px", "auto", "LARGER", "7.5px"])
            elif name == "margin":
                value = random.choice([f"0 {length(True)}", f"{above()} {length(True)} {above()}", f"{above()} {length(True)} 0 {length(True)}",
                                       above(), "0 bogus"])
            elif name in ("margin-top", "margin-bottom"):
                value = above()
            elif name == "padding":
                value = " ".join(length(False) for _ in range(random.randint(1, 4)))
            elif name == "display":
                value = random.choice(["block", "block", "flow-root", "bogus"])
            elif name == "height":
                value = length(True)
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
    if "data-n" in attributes:
        ids[len(out) + 1] = int(attributes["data-n"])
    out += ["StartTag"] + [f"Name {ord(c)}" for c in name]
    for key, value in attributes.items():
        out += ["Attribute"] + [f"Letter {ord(c)}" for c in key] + [f"Value {ord(c)}" for c in value]
    out.append("TagDone")
    for child in children:
        flatten(child, out, ids)
    out.append("EndTag")


def expected(cases):
    """Chromium's boxes for each case, by `data-n`."""
    if real:
        pages = [f"<!DOCTYPE html><html><head><style>{css}</style></head>{html(node)}</html>" for node, css in cases]
    else:
        pages = [f"<!DOCTYPE html><html><head><style>html, body {{ margin: 0; padding: 0 }}\ndiv {{ display: block }}\n{css}</style></head>"
                 f"<body>{html(node)}</body></html>" for node, css in cases]
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder, "cases.json")
        path.write_text(json.dumps(pages))
        done = subprocess.run(["node", pathlib.Path(__file__).resolve().parent / "chromium_boxes.js", path], capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stderr[-3000:])
    return [({int(key): tuple(box) for key, box in found["boxes"].items()}, {int(key): size for key, size in found["fonts"].items()})
            for found in json.loads(done.stdout)]


inputs = [font_page() if index % 3 == 2 else (tree([0]), sheet()) for index in range(count)]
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
            # The spec is given the whole document, so that rem goes by the `html` element, as in Chromium.
            flatten(("html", {}, [node if real else ("body", {}, [node])]), listed, ids)
            maps.append(ids)
            # The 7 in front keeps an empty result from printing as a bare `[]`.
            terms.append(f"(7 ∷ case ({' ∷ '.join(listed)} ∷ []) {number(css)})")
            terms.append(f"(7 ∷ sizes ({' ∷ '.join(listed)} ∷ []) {number(css)})")
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ, ◌+◌
from native.Bool use eqb
from std.Bool use Bool, cond
from std.List use List, [], ◌∷◌
from Spec.Types use Event, StartTag, EndTag, Name, Attribute, Letter, Value, TagDone
from Spec.Nodes use Node
from Spec.Dom use links
from Spec.Css use tokenize as pieces
from Spec.Sheet use parse
from Spec.Style use boxes, fonts, leads, whites, is_start
from Spec.Layout use layout, Rect

agent : List Node
agent = parse (pieces {number((crates / "style/ua.css").read_text() if real else "div,html,body{display:block}")})

-- Five numbers for each rectangle that has an id.
listed : List Rect → List ℕ
listed [] = []
listed (r ∷ rest) = cond (eqb r.0 0) (listed rest) (r.0 ∷ r.1 ∷ r.2 ∷ r.3 ∷ r.4 ∷ listed rest)

case : List Event → List ℕ → List ℕ
case tree css =
  listed (layout ({VIEW * 64}, 38400) tree (boxes tree (links tree) agent (parse (pieces css))) (fonts tree (links tree) agent (parse (pieces css)))
    (leads tree (links tree) agent (parse (pieces css)) (fonts tree (links tree) agent (parse (pieces css))))
    (whites tree (links tree) agent (parse (pieces css))))

-- An id and a font size for each event that starts an element.
starts : ℕ → List Event → List ℕ → List ℕ
starts at [] found = []
starts at (e ∷ rest) [] = []
starts at (e ∷ rest) (f ∷ found) = cond (is_start e) (at ∷ f ∷ starts (at + 1) rest found) (starts (at + 1) rest found)

sizes : List Event → List ℕ → List ℕ
sizes tree css = starts 1 tree (fonts tree (links tree) agent (parse (pieces css)))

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
wrong, blocks, flat, faces = 0, 0, 0, 0
for (node, css), ids, printed, sizes, (want, fonts) in zip(inputs, maps, lists[::2], lists[1::2], expected(inputs), strict=True):
    sizes = [int(word) for word in re.findall(r"\d+", sizes)][1:]
    given = {ids[sizes[i]]: sizes[i + 1] / 64000 for i in range(0, len(sizes), 2) if sizes[i] in ids}
    faces += len(fonts)
    numbers = [int(word) for word in re.findall(r"\d+", printed)][1:]
    found = {ids[numbers[i]]: tuple(value / 64 for value in numbers[i + 1 : i + 5]) for i in range(0, len(numbers), 5) if numbers[i] in ids}
    blocks += len(want)
    slack = max(0.1, 0.03 * len(ids))
    # A block with no height may be one whose margins collapse through it: its width and x are compared, not its y.
    flat += sum(box[3] == 0 for box in want.values())
    alike = given.keys() == fonts.keys() and all(abs(given[key] - fonts[key]) <= 0.001 * len(ids) for key in fonts)
    alike = alike and found.keys() == want.keys() and all(
        abs(a - b) <= slack for key in want for index, (a, b) in enumerate(zip(found[key], want[key])) if index != 1 or want[key][3] != 0)
    if not alike:
        wrong += 1
        print(f"{html(node)}\n{css}  spec       {dict(sorted(found.items()))}\n  Chromium   {dict(sorted(want.items()))}\n"
              f"  spec's fonts     {dict(sorted(given.items()))}\n  Chromium's fonts {dict(sorted(fonts.items()))}")
sys.exit(f"{wrong} of {count} cases differ") if wrong else print(
    f"{count} cases give Chromium's boxes and font sizes: {blocks} blocks, {flat} of them with no height, and {faces} font sizes")
