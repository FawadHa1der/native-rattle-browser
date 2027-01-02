#!/usr/bin/env python3
"""Checks the boxes that specs/ of layout gives the elements in lines, against Chromium's.

Usage: inline_against_chromium.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with fonttools, Node and its `playwright`
package, which brings Chromium.

The pages are those of text_against_chromium.py, which checks where their characters are, and then the pages of
tests/inline_boxes.txt, which were measured in Chromium to find where it puts these boxes. On each page, every
`span` and `b` that is set in lines must have the boxes that Chromium's `getClientRects` gives it: one on each line
that it is on, from its first edge or content on that line to its last, and as high as its font with its padding and
borders.

Chromium gives an element without a background or a border the boxes of its pieces of text, so the pages give every
such element a background. Boxes that are next to each other on a line are compared as one, a box with no width is
left out on both sides, and a box that starts above the page is compared from the page's top, which is where the
spec keeps it. An element with a block inside it is left out: the spec gives it no boxes yet.
"""
import ast, base64, json, os, pathlib, re, subprocess, sys, tempfile

here = pathlib.Path(__file__).resolve().parent
crates = here.parent / "crates"
src = (here / "text_against_weasyprint.py").read_text()
rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
# The generator and its helpers are text_against_weasyprint.py's, run as text_against_chromium.py runs them.
argv, sys.argv = sys.argv, ["text_against_chromium.py", str(rattle), str(antt)] + sys.argv[3:]
made = {"__name__": "__main__", "__file__": str(here / "text_against_weasyprint.py")}
exec(compile(src[:src.index('output = ""\nwith tempfile.TemporaryDirectory() as folder:')], "text_against_weasyprint.py", "exec"), made)
sys.argv = argv
font, html, flatten, inputs = made["font"], made["html"], made["flatten"], made["inputs"]
VIEW = made["VIEW"]
if os.environ.get("INLINE_CASES"):
    # To look into one page: a file with a Python list of (element, sheet) pairs, all of which are printed.
    inputs = ast.literal_eval(pathlib.Path(os.environ["INLINE_CASES"]).read_text())
else:
    lines = [line for line in (here / "inline_boxes.txt").read_text().splitlines() if not line.startswith("#")]
    sheets, pages = ast.literal_eval("\n".join(lines))
    inputs = inputs + [(node, sheets[which]) for node, which in pages]
verbose = os.environ.get("INLINE_CASES")


def holds_block(node, inside, out):
    """The numbers of the `span` and `b` elements that have a `div` inside them."""
    if isinstance(node, str):
        return
    name, attributes, children = node
    if name == "div":
        out.update(inside)
    for child in children:
        holds_block(child, inside + [int(attributes.get("data-n", 0))] if name in ("span", "b") else inside, out)


output, maps = "", []
with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder, "src"); source.mkdir()
    face = pathlib.Path(folder, "measure.ttf"); font(face)
    mounts = {"std": str(rattle / "antt/lib"), "native": str(rattle / "antt/lib/native")}
    pathlib.Path(folder, "antt-project.json").write_text(json.dumps({"name": "Spec", "mounts": mounts, "native-extensions": ["nat"]}))
    a = src.index("    def types(crate, enums, imports=\"\"):"); b = src.index("    number = lambda text")
    exec("\n".join(l[4:] for l in src[a:b].splitlines()))
    number = lambda text: "(" + "".join(f"{ord(c)} ∷ " for c in text) + "[])"
    for first in range(0, len(inputs), 10):
        terms = []
        for node, css in inputs[first:first + 10]:
            listed, ids = [], {}
            flatten(node, listed, ids)
            maps.append(ids)
            terms.append(f"(7 ∷ case ({' ∷ '.join(listed)} ∷ []) {number(css)})")
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ
from std.List use List, [], ◌∷◌
from Spec.Types use Event, StartTag, EndTag, Name, Attribute, Letter, Value, TagDone, Text
from Spec.Nodes use Node
from Spec.Dom use links
from Spec.Css use tokenize as pieces
from Spec.Sheet use parse
from Spec.Style use boxes, fonts, leads, whites
from Spec.Layout use inline_boxes, Frag

agent : List Node
agent = parse (pieces {number("div{display:block}")})

listed : List Frag → List ℕ
listed [] = []
listed (r ∷ rest) = r.0 ∷ r.1 ∷ r.2 ∷ r.3 ∷ r.4 ∷ r.5 ∷ listed rest

case : List Event → List ℕ → List ℕ
case tree css =
  listed (inline_boxes ({VIEW * 64}, 38400) tree (boxes tree (links tree) agent (parse (pieces css))) (fonts tree (links tree) agent (parse (pieces css)))
    (leads tree (links tree) agent (parse (pieces css)) (fonts tree (links tree) agent (parse (pieces css))))
    (whites tree (links tree) agent (parse (pieces css))))

pub cases : List (List ℕ)
cases = [ {", ".join(terms)} ]
""")
        done = subprocess.run([antt, "nf", "--whole", "--step-limit", "4000000000", source / "Cases.antt", "cases"], capture_output=True, text=True)
        if done.returncode:
            chk = subprocess.run([antt, 'check', source / 'Layout.antt'], capture_output=True, text=True)
            sys.exit(done.stdout[-1000:] + done.stderr[-1000:] + chk.stdout[-3000:] + chk.stderr[-3000:])
        output += done.stdout
    data = base64.b64encode(face.read_bytes()).decode()
    pages = [f"<!DOCTYPE html><html><head><style>@font-face {{ font-family: Measure; src: url(data:font/ttf;base64,{data}) }}\n"
             f"html, body {{ margin: 0; padding: 0; font: 16px/1.25 Measure }}\nspan, b {{ background-color: #ddd }}\n{css}</style></head><body>{html(node)}</body></html>" for node, css in inputs]
    path = pathlib.Path(folder, "cases.json"); path.write_text(json.dumps(pages))
    done = subprocess.run(["node", here / "chromium_inline.js", path], capture_output=True, text=True)
    if done.returncode: sys.exit(done.stderr[-3000:])
    wants = json.loads(done.stdout)
lists, depth, at = [], 0, None
for position, char in enumerate(output):
    if char == "(":
        depth += 1; at = position if depth == 1 else at
    elif char == ")":
        depth -= 1
        if depth == 0: lists.append(output[at + 1 : position])
wrong = boxes = split = elements = 0
def clip(r):
    x, y, w, h = r
    top = max(y, 0)
    return (x, top, w, y + h - top)
for (node, css), ids, printed, want in zip(inputs, maps, lists, wants, strict=True):
    numbers = [int(word) for word in re.findall(r"\d+", printed)][1:]
    found = {}
    for i in range(0, len(numbers), 6):
        f = numbers[i:i + 6]
        if f[3]: found.setdefault(ids[f[0]], []).append(tuple(v / 64 for v in f[1:5]))
    def merged(rs):
        out = []
        for r in rs:
            if out and out[-1][1] == r[1] and out[-1][3] == r[3] and abs(out[-1][0] + out[-1][2] - r[0]) < 0.01:
                out[-1] = (out[-1][0], r[1], out[-1][2] + r[2], r[3])
            else:
                out.append(tuple(r))
        return out
    wanted = {int(k): [clip(r) for r in merged(v) if r[2]] for k, v in want.items()}
    wanted = {k: v for k, v in wanted.items() if v}
    skipped = set()
    holds_block(node, [], skipped)
    found = {k: v for k, v in found.items() if k not in skipped}
    wanted = {k: v for k, v in wanted.items() if k not in skipped}
    boxes += sum(len(v) for v in found.values()); split += sum(len(v) > 1 for v in found.values()); elements += len(found)
    alike = found.keys() == wanted.keys() and all(len(found[k]) == len(wanted[k]) and all(abs(a - b) <= 0.1 for fa, fb in zip(found[k], wanted[k]) for a, b in zip(fa, fb)) for k in found)
    wrong += not alike
    if verbose or not alike:
        print(html(node))
        for k in sorted(set(found) | set(wanted)):
            print("   ", k, "spec", found.get(k), "\n      ", "chro", wanted.get(k), "" if found.get(k) == wanted.get(k) else "   <<<<")
if wrong:
    sys.exit(f"{wrong} of {len(inputs)} pages differ")
print(f"{len(inputs)} pages give Chromium's boxes for the elements in lines: {boxes} boxes of {elements} elements, {split} of them on more than one line")
