#!/usr/bin/env python3
"""Checks specs/ of implied, between specs/ of tokenizer and of tree, against html5lib's parser, on whole documents.

Usage: document_against_html5lib.py RATTLE_REPOSITORY ANTT_BINARY [COUNT [chromium]], with html5lib installed.
With `chromium` as the last word, the trees are held to Chromium's parser instead, which needs Node's playwright.

Each input is a document that may leave out any of its DOCTYPE, `<html>`, `<head>`, `</head>` and `<body>`, with
stray ones of these tags, their end tags and late DOCTYPEs thrown in anywhere. The tree must be html5lib's: one html
element that holds one head and one body, with everything in the element that the standard puts it in.

The inputs leave out what the specs say they don't cover: for `implied`, a second `<html>` or `<body>` that has
attributes, `<noscript>`, `<template>` and `<frameset>`, an element of the head that comes after `</head>`, and a
comment after `</body>`; for `tree`, as in tree_against_html5lib.py.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
import html5lib

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 400
other = "Chromium" if sys.argv[4:] == ["chromium"] else "html5lib"
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1837)
body = ["<p>", "</p>", "<div>", "</div>", "<li>", "</li>", "<ul>", "</ul>", "<span>", "</span>", "<x-y a=1>", "</x-y>", "<br>",
        "<img src=a>", "text", " ", "\n", "&amp;", "<!--c-->", "<section>", "</section>", "<P CLASS=a>", "<address>",
        "<title>a<b></title>", "<style>p{}</style>", "<link rel=a>", "<meta charset=utf-8>", "<textarea>", "</textarea>",
        "<pre>", "</pre>", "<pre>\n", "<pre>\n\na", "<textarea>\n", "<listing>\n", "</listing>", "<pre a=b>\n", "\n", "<pre><!--c-->\n", "<pre></span>\n"]
head = ["<title>a<b></title>", "<style>p{}</style>", "<link rel=a>", "<meta charset=utf-8>", "<base href=a>", " ", "\n",
        "<!--h-->", "<script>1<2</script>", "<noframes><p></noframes>", "<LINK>", "<title></title>", "</title>", "</style>"]
stray = ["<html>", "</html>", "<head>", "</head>", "<body>", "</body>", "<!DOCTYPE html>", "</div>", "</p>", "</span>", " ",
         "<!--s-->", "<HEAD>", "</BODY>", "<body", "</head", "<!doctype x>", "\n", "</br>", "<title>"]
RAW = r"<(title|style|script|noframes|textarea)\b[^>]*>.*?</\1>"


def uncovered(text):
    """Whether a document has what the specs say they don't cover."""
    if other == "html5lib" and re.search(r"<(pre|listing)\b[^>]*>(</[^>]*>?|<!--.*?-->)+\n", text, re.S):
        # html5lib drops a line break after a pre's start tag even when an end tag or a comment is in between. The
        # standard drops it only when it is the very next token, as Chromium does.
        return True
    in_body = after_head = after_body = first = False
    for token in re.finditer(RAW + r"|<!--.*?-->|<![^>]*>|<[^>]*>|<[^>]*$|[^<]+", text, re.S | re.I):
        token = token[0]
        name = (re.match(r"</?([a-z0-9-]+)", token, re.I) or ["", ""])[1].lower()
        start, end = token.startswith("<") and name and token[1] != "/", token.startswith("</")
        if token.startswith("<!--"):
            if after_body:
                return True
            continue
        if token.startswith("<!") or not token.strip() or not token.endswith(">") and token.startswith("<"):
            continue
        if start and name in ("html", "body") and token.lower() != f"<{name}>" and (first if name == "html" else in_body):
            return True
        first = True
        headish = name in ("title", "style", "script", "noframes", "link", "meta", "base")
        if start and headish and after_head and not in_body:
            return True
        if end and name == "head" and not in_body:
            after_head = True
        if end and name in ("body", "html"):
            after_body = True
        elif not (start and name == "html"):
            after_body = False
        if not token.startswith("<") or start and not headish and name not in ("html", "head") or end and name in ("body", "html", "br"):
            in_body = True
        if start and name == "textarea" and not in_body:
            in_body = True
    return False


def document():
    parts = [random.choice(["<!DOCTYPE html>", "<!DOCTYPE html>", "", "<!--a-->", " ", "\n<!DOCTYPE html>\n"]),
             random.choice(["<html>", "<html lang=en>", "", "", " "]),
             random.choice(["<head>", "<head>", "", "", "\n"])]
    parts += [random.choice(head) for _ in range(random.randint(0, 3))]
    parts += [random.choice(["</head>", "", "", "\n"]), random.choice(["<body>", "<body class=b>", "", "", " ", "<!--b-->"])]
    parts += [random.choice(body) for _ in range(random.randint(0, 6))]
    parts += [random.choice(["</body></html>", "</body>", "", "", "</html>", "</body>\n</html>\n"])]
    for _ in range(random.choice([0, 0, 1, 1, 2, 3])):
        parts.insert(random.randint(0, len(parts)), random.choice(stray))
    return "".join(parts)


def expected(text):
    """html5lib's tree for a document, as nested lists: text joined, the first of a repeated attribute kept."""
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
            elif child.nodeType == child.DOCUMENT_TYPE_NODE:
                out.append(("doctype", child.name))
            elif child.nodeType == child.ELEMENT_NODE:
                out.append([child.tagName, dict(child.attributes.items()), walk(child)])
        return out
    return walk(html5lib.parse(text, treebuilder="dom", namespaceHTMLElements=False))


def chromium(texts):
    """Chromium's trees for documents, in the form that `expected` gives."""
    def tidy(nodes):
        return [node if isinstance(node, str) else (*node.items(),)[0] if isinstance(node, dict) else [node[0], node[1], tidy(node[2])]
                for node in nodes]
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder, "documents.json")
        path.write_text(json.dumps(texts))
        done = subprocess.run(["node", pathlib.Path(__file__).resolve().parent / "chromium_tree.js", path], capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stderr[-3000:])
    return [tidy(tree) for tree in json.loads(done.stdout)]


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
        elif name == "Doctype":
            doctype = ""
        elif name == "DocName":
            doctype += chr(value)
        elif name == "DoctypeDone":
            open_[-1].append(("doctype", doctype))
    if len(open_) != 1:
        raise ValueError("the events leave an element open")
    return root


inputs = []
while len(inputs) < count:
    text = document()
    if not uncovered(text):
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
    copy("implied", "Lib.antt", "Implied")
    copy("tree", "Lib.antt", "Tree")
    modules = ("Types", "Ascii", "Entities", "Tokenizer", "Implied", "Tree", "Cases")
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in modules))
    for first in range(0, count, 40):
        # The `SelfClose` in front keeps an empty tree from printing as a bare `[]`.
        terms = ", ".join("(SelfClose ∷ build (fill (unbroken (tokenize (" + "".join(f"{ord(c)} ∷ " for c in text) + "[])))))"
                          for text in inputs[first:first + 40])
        (source / "Cases.antt").write_text(
            "from std.List use List, [], ◌∷◌\nfrom Spec.Types use Event, SelfClose\nfrom Spec.Tokenizer use tokenize\n"
            f"from Spec.Implied use fill\nfrom Spec.Tree use build, unbroken\n\npub cases : List (List Event)\ncases = [ {terms} ]\n")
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
theirs = chromium(inputs) if other == "Chromium" else [expected(text) for text in inputs]
for (text, events), their in zip(zip(inputs, lists, strict=True), theirs, strict=True):
    found = tree_of([(name, int(value or 0)) for name, value in re.findall(r"([A-Z]\w*)(?: (\d+))?", events)][1:])
    if found != their:
        wrong += 1
        print(f"{text!r}\n  spec     {found}\n  {other:8} {their}")
sys.exit(f"{wrong} of {count} inputs differ") if wrong else print(f"{count} documents give {other}'s tree")
