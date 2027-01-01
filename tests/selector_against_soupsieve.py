#!/usr/bin/env python3
"""Checks specs/ of selector, after the specs it builds on, against Soup Sieve, which others wrote from the same standard.

Usage: selector_against_soupsieve.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with beautifulsoup4 installed.

Each case is a page and a selector list. The page goes through the specs of the HTML tokenizer, the tree builder and
the links, the selector through the specs of the CSS tokenizer and the selector reader, and `matches` marks the
elements. Soup Sieve must pick the same elements, and none where it says that the selector is wrong.

The pages have one element at the top, which is what `:root` is to both, and elements that close in order, because
Beautiful Soup's own parser doesn't follow HTML's rules for the rest.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
import bs4, soupsieve
from pages import page, selector_list

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 300
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1880)


def expected(html, text):
    soup = bs4.BeautifulSoup(html, "html.parser")
    elements = soup.find_all(True)
    try:
        chosen = {id(element) for element in soupsieve.select(text, soup)}
    except Exception:
        chosen = set()
    return [id(element) in chosen for element in elements]


inputs = [(page(), selector_list()) for _ in range(count)]
output = ""
with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder, "src")
    source.mkdir()
    mounts = {"std": str(rattle / "antt/lib"), "native": str(rattle / "antt/lib/native")}
    pathlib.Path(folder, "antt-project.json").write_text(
        json.dumps({"name": "Spec", "mounts": mounts, "native-extensions": ["nat"]}))

    def types(crate, enums):
        # The compiler generates these types from src/lib.rt, so this reads them there.
        lines = ["from Prim.Native.Nat use ℕ"]
        for enum in enums:
            body = re.search(r"pub enum %s \{(.*?)\n\}" % enum, (crates / crate / "src/lib.rt").read_text(), re.S)[1]
            lines.append(f"pub data {enum} : Type 0 where")
            lines += [f"  {it} : {'ℕ → ' if args else ''}{enum}" for it, args in re.findall(r"(\w+)(\(u32\))?,", body)]
        return "\n".join(lines) + "\n"

    (source / "Types.antt").write_text(types("tokenizer", ["State", "Event"]))
    (source / "Pieces.antt").write_text(types("css", ["Piece"]))
    (source / "Parts.antt").write_text(types("selector", ["Part"]))
    for crate, file, module in (("ascii", "Lib", "Ascii"), ("tokenizer", "Entities", "Entities"), ("tokenizer", "Lib", "Tokenizer"),
                                ("tree", "Lib", "Tree"), ("dom", "Lib", "Dom"), ("css", "Lib", "Css"), ("selector", "Lib", "Selector")):
        spec = (crates / crate / "specs" / f"{file}.antt").read_text()
        for line in ("pub mod Lemmas\n", "pub mod Entities\n"):
            spec = spec.replace(line, "")
        for old, new in (("Rattle.ascii.specs", "Spec.Ascii"), ("Rattle.tokenizer.specs.Entities", "Spec.Entities"),
                         ("Rattle.tokenizer.types", "Spec.Types"), ("Rattle.css.types", "Spec.Pieces"),
                         ("Rattle.selector.types", "Spec.Parts")):
            spec = spec.replace(old, new)
        (source / f"{module}.antt").write_text(spec)
    modules = ("Types", "Pieces", "Parts", "Ascii", "Entities", "Tokenizer", "Tree", "Dom", "Css", "Selector", "Cases")
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in modules))
    number = lambda text: "(" + "".join(f"{ord(c)} ∷ " for c in text) + "[])"
    for first in range(0, count, 50):
        # The `true` in front keeps an empty result from printing as a bare `[]`.
        terms = ", ".join(f"(true ∷ case {number(html)} {number(text)})" for html, text in inputs[first:first + 50])
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ
from std.Bool use Bool, cond, true
from std.List use List, [], ◌∷◌
from Spec.Types use Event
from Spec.Tokenizer use tokenize
from Spec.Tree use build
from Spec.Dom use links
from Spec.Css use tokenize as pieces
from Spec.Selector use compile, is_start, matches

-- The marks of the events that start an element.
picks : List Event → List Bool → List Bool
picks [] marks = []
picks (e ∷ rest) [] = []
picks (e ∷ rest) (mark ∷ marks) = cond (is_start e) (mark ∷ picks rest marks) (picks rest marks)

marked : List Event → List ℕ → List Bool
marked tree text = picks tree (matches tree (links tree) (compile (pieces text)))

case : List ℕ → List ℕ → List Bool
case html text = marked (build (tokenize html)) text

pub cases : List (List Bool)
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
wrong, matched, refused = 0, 0, 0
for (html, text), printed in zip(inputs, lists, strict=True):
    found = [word == "true" for word in re.findall(r"true|false", printed)][1:]
    want = expected(html, text)
    matched += sum(want)
    try:
        soupsieve.compile(text)
    except Exception:
        refused += 1
    if found != want:
        wrong += 1
        print(f"{html}\n  {text!r}\n  spec       {found}\n  Soup Sieve {want}")
sys.exit(f"{wrong} of {count} cases differ") if wrong else print(
    f"{count} cases give Soup Sieve's elements: {matched} matches, and {refused} selectors that it refuses")
