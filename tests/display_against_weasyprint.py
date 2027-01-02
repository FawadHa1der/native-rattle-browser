#!/usr/bin/env python3
"""Checks specs/ of style, with crates/style/ua.css, against the default style sheet that WeasyPrint ships.

Usage: display_against_weasyprint.py RATTLE_REPOSITORY ANTT_BINARY HTML5_UA_CSS [COUNT], with beautifulsoup4, cssselect
and tinycss2 installed. HTML5_UA_CSS is weasyprint/css/html5_ua.css from WeasyPrint's wheel, which
`pip download --no-deps weasyprint` fetches and `unzip` opens.

Each case is a tree and an author's style sheet. The spec's `display` gives each element's display from our
user-agent sheet and the author's. On the other side, tinycss2 reads WeasyPrint's sheet and the author's, Soup Sieve
matches the selectors, cssselect weighs them, and a few lines here pick the winners and settle `inherit` and the like.

The trees are made here and not parsed, so that any element can be inside any other. They have none of `command`,
`source`, `track`, `frame`, `frameset` and `keygen`, which WeasyPrint's sheet styles and today's HTML standard doesn't,
nor `search`, where it is the other way round. `hidden` is only put on elements that aren't parts of a table, and
there is no `input`, `menu` or `option`, for which WeasyPrint has rules that go by other attributes, and no `template`,
inside which Soup Sieve doesn't look.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
import bs4, cssselect, soupsieve, tinycss2

rattle, antt, theirs = (pathlib.Path(arg).resolve() for arg in sys.argv[1:4])
count = int(sys.argv[4]) if len(sys.argv) > 4 else 300
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1882)
KEYWORDS = ["none", "block", "inline", "inline-block", "list-item", "flex", "inline-flex", "grid", "inline-grid", "table",
            "inline-table", "table-row", "table-cell", "table-row-group", "table-header-group", "table-footer-group",
            "table-column", "table-column-group", "table-caption", "flow-root", "contents"]
GLOBAL = ["inherit", "initial", "unset", "revert", "revert-layer"]
TABLE = ["table", "caption", "colgroup", "col", "thead", "tbody", "tfoot", "tr", "td", "th"]
OTHERS = ["area", "base", "basefont", "datalist", "head", "link", "meta", "noembed", "noframes", "param", "rp", "script", "style",
          "title", "address", "article", "aside", "blockquote", "body", "center", "dd", "details", "dir", "div", "dl",
          "dt", "fieldset", "figure", "figcaption", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hgroup", "hr",
          "html", "legend", "listing", "main", "nav", "ol", "p", "plaintext", "pre", "section", "summary", "ul", "xmp", "button",
          "select", "textarea", "li", "span", "b", "a", "em", "foo", "dialog", "img"]


def tree(depth=0):
    name = random.choice(TABLE + OTHERS + ["div", "span", "p", "b"] * 8)
    attributes = {}
    if name not in TABLE and random.random() < 0.1:
        attributes["hidden"] = ""
    if random.random() < 0.3:
        attributes["class"] = random.choice(["x", "y", "x y"])
    if random.random() < 0.2:
        attributes["id"] = random.choice(["x", "y"])
    children = [random.choice(["t", None]) or tree(depth + 1) for _ in range(random.randint(1 if depth < 2 else 0, 3 if depth < 3 else 0))]
    return (name, attributes, children)


def sheet():
    out = ""
    for _ in range(random.randint(0, 5)):
        selector = random.choice(["div", "span", "p", "b", "*", ".x", ".y", "#x", "div b", "p > span", ".x .y", "* *", "table", "li",
                                  "[hidden]", "div, span", "div.x", "b:first-child"])
        declarations = []
        for _ in range(random.randint(1, 2)):
            value = random.choice(KEYWORDS * 2 + GLOBAL * 4 + ["bogus", "12px", "block block", "BLOCK", "Inline-Flex", "", "none none"])
            declarations.append(f"display:{random.choice(['', ' '])}{value}{random.choice(['', '', ' ', ' !important'])}")
        out += f"{selector} {{ {'; '.join(declarations)} }}\n"
    return out


def events(node):
    if isinstance(node, str):
        return [f"Text {ord(c)}" for c in node]
    name, attributes, children = node
    out = ["StartTag"] + [f"Name {ord(c)}" for c in name]
    for key, value in attributes.items():
        out += ["Attribute"] + [f"Letter {ord(c)}" for c in key] + [f"Value {ord(c)}" for c in value]
    out.append("TagDone")
    for child in children:
        out += events(child)
    return out + ["EndTag"]


def soup_of(node):
    soup = bs4.BeautifulSoup("", "html.parser")

    def build(node, parent):
        if isinstance(node, str):
            parent.append(bs4.NavigableString(node))
            return
        name, attributes, children = node
        tag = soup.new_tag(name)
        for key, value in attributes.items():
            tag[key] = value.split() if key == "class" else value
        parent.append(tag)
        for child in children:
            build(child, tag)

    build(node, soup)
    return soup


def cascade(soup, css, valid):
    """For each element's id(), the `display` value that wins in a style sheet."""
    best = {}
    for rule in tinycss2.parse_stylesheet(css, skip_comments=True, skip_whitespace=True):
        if rule.type != "qualified-rule":
            continue
        weights = {}
        for text in tinycss2.serialize(rule.prelude).split(","):
            try:
                matched, specificity = soupsieve.select(text, soup), cssselect.parse(text)[0].specificity()
            except Exception:
                continue
            for element in matched:
                weights[id(element)] = max(weights.get(id(element), (0, 0, 0)), specificity)
        for declaration in tinycss2.parse_declaration_list(rule.content, skip_comments=True, skip_whitespace=True):
            if declaration.type == "declaration" and declaration.lower_name == "display":
                value = tinycss2.serialize(declaration.value).strip().lower()
                if value in valid:
                    for key, weight in weights.items():
                        if key not in best or (declaration.important, weight) >= best[key][0]:
                            best[key] = ((declaration.important, weight), value)
    return {key: value for key, (_, value) in best.items()}


def expected(node, css):
    soup = soup_of(node)
    agent = cascade(soup, theirs.read_text(), KEYWORDS)
    author = cascade(soup, css, KEYWORDS + GLOBAL)
    out = []
    for element in soup.find_all(True):
        value = author.get(id(element), "revert")
        if value == "inherit":
            parent = element.parent
            value = parent.computed if isinstance(parent, bs4.Tag) and parent.name != "[document]" else "inline"
        elif value in ("initial", "unset"):
            value = "inline"
        elif value in ("revert", "revert-layer"):
            value = agent.get(id(element), "inline")
        element.computed = value
        out.append(KEYWORDS.index(value) + 1)
    return out


inputs = [(tree(), sheet()) for _ in range(count)]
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
    modules = ("Types", "Pieces", "Parts", "Nodes", "Ascii", "Dom", "Css", "Sheet", "Selector", "Cascade", "Values", "Shorthand", "Style", "Cases")
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in modules))
    number = lambda text: "(" + "".join(f"{ord(c)} ∷ " for c in text) + "[])"
    ours = (crates / "style/ua.css").read_text()
    for first in range(0, count, 25):
        # The 7 in front keeps an empty result from printing as a bare `[]`.
        terms = ", ".join(f"(7 ∷ case ({' ∷ '.join(events(node))} ∷ []) {number(css)})" for node, css in inputs[first:first + 25])
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ
from std.Bool use Bool, cond
from std.List use List, [], ◌∷◌
from Spec.Types use Event, StartTag, EndTag, Name, Attribute, Letter, Value, TagDone, Text
from Spec.Nodes use Node
from Spec.Dom use links
from Spec.Css use tokenize as pieces
from Spec.Sheet use parse
from Spec.Style use display, is_start

agent : List Node
agent = parse (pieces {number(ours)})

-- The displays of the events that start an element.
picks : List Event → List ℕ → List ℕ
picks [] shown = []
picks (e ∷ rest) [] = []
picks (e ∷ rest) (d ∷ shown) = cond (is_start e) (d ∷ picks rest shown) (picks rest shown)

case : List Event → List ℕ → List ℕ
case tree css = picks tree (display tree (links tree) agent (parse (pieces css)))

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
for (node, css), printed in zip(inputs, lists, strict=True):
    found = [int(word) for word in re.findall(r"\d+", printed)][1:]
    want = expected(node, css)
    elements += len(want)
    styled += sum(1 for value in want if value != 3)
    if found != want:
        wrong += 1
        print(f"{node}\n  {css!r}\n  spec    {found}\n  python  {want}")
sys.exit(f"{wrong} of {count} cases differ") if wrong else print(
    f"{count} cases give the same displays: {elements} elements, {styled} of them not inline")
