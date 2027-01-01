#!/usr/bin/env python3
"""Checks specs/ of css against tinycss2's tokenizer, which others wrote from the same standard.

Usage: css_against_tinycss2.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with tinycss2 installed.

tinycss2 gives blocks, not `)`, `]` and `}`, so those three are left out of the comparison on both sides. Two things
that tinycss2 does apart from the standard are left out of the inputs: an escaped surrogate, which it keeps, and a
backslash before a newline in a URL, which it takes as a character.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
import tinycss2

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 400
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1861)
pieces = ["a", "B", "-", "--", "_x", "é", "1", "23", ".", ".5", "+", "+1", "-2", "e", "E", "e3", "e+4", "e-", "%", "px", " ", "\n", "\t",
          '"', "'", '"s"', "'t'", "\\", "\\41", "\\41 ", "\\000041b", "\\0", "\\110000", "\\x", "\\\n", "#", "#f00", "#-",
          "@", "@media", "@-", "(", ")", "[", "]", "{", "}", ":", ";", ",", "/", "/*", "*/", "/* c */", "*", "<!--", "-->", "<", ">",
          "url(", "url( ", "URL(", "url(a)", "url( b )", "url(c d)", "url('q')", 'url( "q")', "url(\\)", "ur\\l(", "f(", "~", "|", "$", "^",
          "=", "!", "1.", "1.5e3px", "0x", "\x7f", "\x01", "😀"]
LITERAL = {"Colon": ":", "Semi": ";", "Comma": ",", "Cdo": "<!--", "Cdc": "-->", "OpenSquare": "[", "OpenParen": "(", "OpenCurly": "{"}


def expected(text):
    """tinycss2's tokens, with blocks taken apart."""
    out = []

    def walk(nodes):
        for node in nodes:
            kind = node.type
            if kind == "whitespace":
                out.append(("space",))
            elif kind == "literal":
                # tinycss2 still has the tokens `^=`, `||` and the like, which the standard took out.
                out.extend(("literal", c) for c in (node.value if node.value[1:] in ("=", "|") else [node.value]))
            elif kind == "ident":
                out.append(("ident", node.value))
            elif kind == "at-keyword":
                out.append(("at", node.value))
            elif kind == "hash":
                out.append(("hash", node.value, node.is_identifier))
            elif kind == "string":
                out.append(("string", node.value))
            elif kind == "url":
                out.append(("url", node.value))
            elif kind == "number":
                out.append(("number", node.representation))
            elif kind == "percentage":
                out.append(("percentage", node.representation))
            elif kind == "dimension":
                out.append(("dimension", node.representation, node.unit))
            elif kind == "function":
                out.append(("function", node.name))
                walk(node.arguments)
            elif kind in ("() block", "[] block", "{} block"):
                out.append(("literal", kind[0]))
                walk(node.content)
            elif kind == "error":
                if node.kind in ("bad-string", "bad-url"):
                    out.append((node.kind,))
            else:
                raise ValueError(kind)

    walk(tinycss2.parse_component_value_list(text, skip_comments=True))
    return out


def tokens_of(events):
    out, text, digits = [], "", ""
    for name, value in events:
        if name in ("Name", "At", "Str"):
            text = ""
        elif name in ("Hash", "HashId"):
            text, is_id = "", name == "HashId"
        elif name == "Num":
            digits = ""
        elif name == "Char":
            text += chr(value)
        elif name == "Digit":
            digits += chr(value)
        elif name == "IdentEnd":
            out.append(("ident", text))
        elif name == "FunctionEnd":
            out.append(("function", text))
        elif name == "UrlStart":
            text = ""
        elif name == "UrlEnd":
            out.append(("url", text))
        elif name == "BadUrlEnd":
            out.append(("bad-url",))
        elif name == "AtEnd":
            out.append(("at", text))
        elif name == "HashEnd":
            out.append(("hash", text, is_id))
        elif name == "StrEnd":
            out.append(("string", text))
        elif name == "BadStrEnd":
            out.append(("bad-string",))
        elif name == "NumberEnd":
            out.append(("number", digits))
        elif name == "PercentEnd":
            out.append(("percentage", digits))
        elif name == "UnitStart":
            text = ""
        elif name == "DimensionEnd":
            out.append(("dimension", digits, text))
        elif name == "Delim":
            out.append(("literal", chr(value)))
        elif name == "Space":
            out.append(("space",))
        elif name in LITERAL:
            out.append(("literal", LITERAL[name]))
    return out


inputs = []
while len(inputs) < count:
    text = "".join(random.choice(pieces) for _ in range(random.randint(1, 7)))
    if not re.search(r"(?i)ur\\?l\([^)\"']*\\\n", text):
        inputs.append(text)
output = ""
with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder, "src")
    source.mkdir()
    mounts = {"std": str(rattle / "antt/lib"), "native": str(rattle / "antt/lib/native")}
    pathlib.Path(folder, "antt-project.json").write_text(
        json.dumps({"name": "Spec", "mounts": mounts, "native-extensions": ["nat"]}))
    # The compiler generates this type from src/lib.rt, so this reads it there.
    code = (crates / "css/src/lib.rt").read_text()
    body = re.search(r"pub enum Piece \{(.*?)\n\}", code, re.S)[1]
    types = ["from Prim.Native.Nat use ℕ", "pub data Piece : Type 0 where"]
    types += [f"  {it} : {'ℕ → ' if args else ''}Piece" for it, args in re.findall(r"(\w+)(\(u32\))?,", body)]
    (source / "Types.antt").write_text("\n".join(types) + "\n")
    (source / "Ascii.antt").write_text((crates / "ascii/specs/Lib.antt").read_text().replace("pub mod Lemmas\n", ""))
    spec = (crates / "css/specs/Lib.antt").read_text().replace("pub mod Lemmas\n", "")
    (source / "Css.antt").write_text(spec.replace("Rattle.ascii.specs", "Spec.Ascii").replace("Rattle.css.types", "Spec.Types"))
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in ("Types", "Ascii", "Css", "Cases")))
    for first in range(0, count, 100):
        # The `Space` in front keeps an empty result from printing as a bare `[]`.
        terms = ", ".join("(Space ∷ tokenize (" + "".join(f"{ord(c)} ∷ " for c in text) + "[]))" for text in inputs[first:first + 100])
        (source / "Cases.antt").write_text(
            "from std.List use List, [], ◌∷◌\nfrom Spec.Types use Piece, Space\nfrom Spec.Css use tokenize\n\n"
            f"pub cases : List (List Piece)\ncases = [ {terms} ]\n")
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
    found = tokens_of([(name, int(value or 0)) for name, value in re.findall(r"([A-Z]\w*)(?: (\d+))?", events)][1:])
    if found != expected(text):
        wrong += 1
        print(f"{text!r}\n  spec     {found}\n  tinycss2 {expected(text)}")
sys.exit(f"{wrong} of {count} inputs differ") if wrong else print(f"{count} inputs give tinycss2's tokens")
