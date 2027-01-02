#!/usr/bin/env python3
"""Checks specs/ of tree, after specs/ of tokenizer, against html5lib's parser, which others wrote from the standard.

Usage: tree_against_html5lib.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with html5lib installed.

The inputs are pieces of a body, which html5lib parses as a fragment. They leave out what the spec says it doesn't
cover: tables, forms, formatting elements such as b and i that are closed out of order, and html, head and body. They also
leave out main, which html5lib 1.1 doesn't yet count as a special element, as the standard now does.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
import html5lib

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 400
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1837)
pieces = ["<p>", "</p>", "<div>", "</div>", "<li>", "</li>", "<ul>", "</ul>", "<ol>", "</ol>", "<dl>", "<dd>", "<dt>", "</dl>",
          "<span>", "</span>", "<my-el>", "</my-el>", "<x-y a=1>", "</x-y>", "<br>", "<img src=a>", "<hr>", "text", " ", "&amp;",
          "<!--c-->", "<section>", "</section>", "<blockquote>", "</blockquote>", "<P CLASS=a>",
          "<br/>", "<span/>", "<address>", "</address>", "<title>a<b></title>", "<style>p{}</style>", "<textarea>", "</textarea>",
          "<object>", "</object>", "</dd>", "</dt>", "<span", "</div",
          # A line break right after these start tags is dropped, and only there.
          "<pre>", "</pre>", "<listing>", "</listing>", "\n", "\n", "\n\n", "<pre>\n", "<pre>\n\na", "<textarea>\n", "<pre a=b>\n",
          "<prex>\n", "<listing>\n", "<pre/>\n"]


def expected(text):
    """html5lib's tree for a fragment, as nested lists: text joined, the first of a repeated attribute kept."""
    def walk(node):
        out = []
        for child in node.childNodes:
            if child.nodeType == child.TEXT_NODE:
                if out and isinstance(out[-1], str):
                    out[-1] += child.data
                else:
                    out.append(child.data)
            elif child.nodeType == child.COMMENT_NODE:
                out.append(("comment", child.data))
            elif child.nodeType == child.ELEMENT_NODE:
                out.append([child.tagName, dict(child.attributes.items()), walk(child)])
        return out
    return walk(html5lib.parseFragment(text, treebuilder="dom"))


def tree_of(events):
    """Builds the tree that a list of events stands for. An `EndTag` closes the innermost open element."""
    root = []
    open_, tag, comment = [root], None, None
    for name, value in events:
        if name == "Text":
            if open_[-1] and isinstance(open_[-1][-1], str):
                open_[-1][-1] += chr(value)
            else:
                open_[-1].append(chr(value))
        elif name == "StartTag":
            tag = ["", [], []]
        elif name == "Name":
            tag[0] += chr(value)
        elif name == "Attribute":
            tag[1].append(["", ""])
        elif name == "Letter":
            tag[1][-1][0] += chr(value)
        elif name == "Value":
            tag[1][-1][1] += chr(value)
        elif name == "TagDone":
            tag[1] = dict(reversed([tuple(pair) for pair in tag[1]]))
            open_[-1].append(tag)
            open_.append(tag[2])
        elif name == "EndTag":
            open_.pop()
        elif name == "Comment":
            comment = ""
        elif name == "Remark":
            comment += chr(value)
        elif name == "CommentDone":
            open_[-1].append(("comment", comment))
    if len(open_) != 1:
        raise ValueError("the events leave an element open")
    return root


# html5lib drops a line break that comes after a pre's start tag even when an end tag or a comment is in between.
# The standard drops it only when it is the very next token, as Chromium does and the spec: see
# document_against_html5lib.py, whose Chromium mode has such inputs.
LATE = re.compile(r"<(pre|listing)\b[^>]*>(</[^>]*>?|<!--.*?-->)+\n", re.S)
inputs = []
while len(inputs) < count:
    text = "".join(random.choice(pieces) for _ in range(random.randint(1, 8)))
    if not LATE.search(text):
        inputs.append(text)
output = ""
with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder, "src")
    source.mkdir()
    mounts = {"std": str(rattle / "antt/lib"), "native": str(rattle / "antt/lib/native")}
    pathlib.Path(folder, "antt-project.json").write_text(
        json.dumps({"name": "Spec", "mounts": mounts, "native-extensions": ["nat"]}))
    # The compiler generates these types from src/lib.rt, so this reads them there.
    code = (crates / "tokenizer/src/lib.rt").read_text()
    types = ["from Prim.Native.Nat use ℕ"]
    for name in ("State", "Event"):
        body = re.search(r"pub enum %s \{(.*?)\n\}" % name, code, re.S)[1]
        types.append(f"pub data {name} : Type 0 where")
        types += [f"  {it} : {'ℕ → ' if args else ''}{name}" for it, args in re.findall(r"(\w+)(\(u32\))?,", body)]
    (source / "Types.antt").write_text("\n".join(types) + "\n")

    def copy(crate, file, module):
        text = (crates / crate / "specs" / file).read_text()
        for line in ("pub mod Lemmas\n", "pub mod Entities\n"):
            text = text.replace(line, "")
        for old, new in (("Rattle.ascii.specs", "Spec.Ascii"), ("Rattle.tokenizer.specs.Entities", "Spec.Entities"),
                         ("Rattle.tokenizer.types", "Spec.Types")):
            text = text.replace(old, new)
        (source / f"{module}.antt").write_text(text)

    copy("ascii", "Lib.antt", "Ascii")
    copy("tokenizer", "Entities.antt", "Entities")
    copy("tokenizer", "Lib.antt", "Tokenizer")
    copy("tree", "Lib.antt", "Tree")
    modules = ("Types", "Ascii", "Entities", "Tokenizer", "Tree", "Cases")
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in modules))
    for first in range(0, count, 40):
        # The `SelfClose` in front keeps an empty tree from printing as a bare `[]`.
        terms = ", ".join("(SelfClose ∷ build (unbroken (tokenize (" + "".join(f"{ord(c)} ∷ " for c in text) + "[]))))"
                          for text in inputs[first:first + 40])
        (source / "Cases.antt").write_text(
            "from std.List use List, [], ◌∷◌\nfrom Spec.Types use Event, SelfClose\nfrom Spec.Tokenizer use tokenize\n"
            f"from Spec.Tree use build, unbroken\n\npub cases : List (List Event)\ncases = [ {terms} ]\n")
        done = subprocess.run([antt, "nf", "--whole", "--step-limit", "4000000000", source / "Cases.antt", "cases"],
                              capture_output=True, text=True)
        if done.returncode:
            sys.exit(done.stdout[-3000:] + done.stderr[-3000:])
        output += done.stdout

lists, depth, at = [], 0, None
# The normal form is a list of lists, `(a ∷ b ∷ []) ∷ .. ∷ []`.
for number, char in enumerate(output):
    if char == "(":
        depth += 1
        at = number if depth == 1 else at
    elif char == ")":
        depth -= 1
        if depth == 0:
            lists.append(output[at + 1 : number])
wrong = 0
for text, events in zip(inputs, lists, strict=True):
    found = tree_of([(name, int(value or 0)) for name, value in re.findall(r"([A-Z]\w*)(?: (\d+))?", events)][1:])
    if found != expected(text):
        wrong += 1
        print(f"{text!r}\n  spec     {found}\n  html5lib {expected(text)}")
sys.exit(f"{wrong} of {count} inputs differ") if wrong else print(f"{count} inputs give html5lib's tree")
