#!/usr/bin/env python3
"""Checks specs/ of tokenizer against html5lib's tokenizer, which others wrote from the same standard.

Usage: tokenizer_against_html5lib.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with html5lib installed.

The inputs lean towards broken tags and comments. They leave out what the spec says it doesn't cover: `&`, DOCTYPE
and CDATA. NUL is left out as well, since html5lib treats it apart from the standard in some states.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
from html5lib._tokenizer import HTMLTokenizer
from html5lib.constants import tokenTypes

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 400
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1325)
pieces = ["<", "</", ">", "/", "/>", "=", '"', "'", " ", "\n", "a", "B", "é", "!", "<!", "<!-", "<!--", "--", "-->", "--!>", "-", "?",
          "<b", "<i x=y>", "</b>", "<!-->", "<!--->", "<p q='1' r>"]


def expected(text):
    """The tokens that html5lib gives, as this project's tokens: text joined, repeated attributes kept."""
    kinds, tokens = {number: name for name, number in tokenTypes.items()}, []
    for token in HTMLTokenizer(text):
        kind = kinds[token["type"]]
        if kind in ("Characters", "SpaceCharacters"):
            if tokens and tokens[-1][0] == "text":
                tokens[-1] = ("text", tokens[-1][1] + token["data"])
            else:
                tokens.append(("text", token["data"]))
        elif kind == "Comment":
            tokens.append(("comment", token["data"]))
        elif kind in ("StartTag", "EndTag", "EmptyTag"):
            pairs = token["data"].items() if hasattr(token["data"], "items") else token["data"]
            tokens.append(("end" if kind == "EndTag" else "start", token["name"], dict(pairs)))
    return tokens


def tokens_of(events):
    """Builds tokens from events. The first of a repeated attribute wins, and an unfinished tag is dropped."""
    tokens, tag, comment = [], None, None
    for name, value in events:
        if name == "Text":
            if tokens and tokens[-1][0] == "text":
                tokens[-1] = ("text", tokens[-1][1] + chr(value))
            else:
                tokens.append(("text", chr(value)))
        elif name in ("StartTag", "EndTag"):
            tag = ["start" if name == "StartTag" else "end", "", []]
        elif name == "Name":
            tag[1] += chr(value)
        elif name == "Attribute":
            tag[2].append(["", ""])
        elif name == "Letter":
            tag[2][-1][0] += chr(value)
        elif name == "Value":
            tag[2][-1][1] += chr(value)
        elif name == "TagDone":
            tokens.append((tag[0], tag[1], dict(reversed([tuple(pair) for pair in tag[2]]))))
        elif name == "Comment":
            comment = ""
        elif name == "Remark":
            comment += chr(value)
        elif name == "CommentDone":
            tokens.append(("comment", comment))
    return tokens


inputs = ["".join(random.choice(pieces) for _ in range(random.randint(1, 9))) for _ in range(count)]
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
    (source / "Ascii.antt").write_text((crates / "ascii/specs/Lib.antt").read_text().replace("pub mod Lemmas\n", ""))
    spec = (crates / "tokenizer/specs/Lib.antt").read_text().replace("pub mod Lemmas\n", "")
    (source / "Tokenizer.antt").write_text(
        spec.replace("Rattle.ascii.specs", "Spec.Ascii").replace("Rattle.tokenizer.types", "Spec.Types"))
    terms = ", ".join("tokenize (" + "".join(f"{ord(c)} ∷ " for c in text) + "[])" for text in inputs)
    (source / "Cases.antt").write_text(
        "from std.List use List, [], ◌∷◌\nfrom Spec.Types use Event\nfrom Spec.Tokenizer use tokenize\n\n"
        f"pub cases : List (List Event)\ncases = [ {terms} ]\n")
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in ("Types", "Ascii", "Tokenizer", "Cases")))
    done = subprocess.run([antt, "nf", "--whole", source / "Cases.antt", "cases"], capture_output=True, text=True)
if done.returncode:
    sys.exit(done.stdout[-3000:] + done.stderr[-3000:])

lists, depth, at = [], 0, None
# The normal form is a list of lists, `(a ∷ b ∷ []) ∷ .. ∷ []`.
for number, char in enumerate(done.stdout):
    if char == "(":
        depth += 1
        at = number if depth == 1 else at
    elif char == ")":
        depth -= 1
        if depth == 0:
            lists.append(done.stdout[at + 1 : number])
wrong = 0
for text, events in zip(inputs, lists, strict=True):
    found = tokens_of([(name, int(value or 0)) for name, value in re.findall(r"([A-Z]\w*)(?: (\d+))?", events)])
    if found != expected(text):
        wrong += 1
        print(f"{text!r}\n  spec     {found}\n  html5lib {expected(text)}")
sys.exit(f"{wrong} of {count} inputs differ") if wrong else print(f"{count} inputs give html5lib's tokens")
