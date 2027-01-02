#!/usr/bin/env python3
"""Checks specs/ of sheet, after specs/ of css, against tinycss2's parser, which others wrote from the same standard.

Usage: sheet_against_tinycss2.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with tinycss2 installed.

Every at-rule's block is parsed as rules on both sides, as the spec does. tinycss2 gives blocks, not `)`, `]` and `}`,
so those are left out of the pieces that are compared, and so is whitespace at the ends of a selector or a value.
The inputs have no `<!--` and no at-rule that a rule's block would hold, which the spec says it treats apart.

Each input with no `@` is also read as the value of a `style` attribute: the spec's `declare` must give the
declarations of tinycss2's `parse_declaration_list`, and nothing else, whatever `{` and `}` the value holds. There
a `}` that closes nothing stays in the spec's value as a delimiter, and tinycss2 marks it as an error, so it is left
out of what is compared.

One thing is left out on purpose. The standard now drops a declaration whose value has a `{}` block beside anything
else, and tinycss2 does; the spec keeps it, as the standard of 2019 did, and no property that the engine reads takes
such a value. So the spec's declarations with a `{}` block beside other pieces aren't compared.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
import tinycss2

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 400
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1879)
pieces = ["a", "b", ".c", "#d", " ", " ", "{", "{", "}", "}", ":", ":", ";", ";", "color", "red", "1px", "!important", "! important",
          "!IMPORTANT ", "!", "important", "(", ")", "[", "]", "@media", "@import", "x", ",", "url(a)", "f(", "/**/", "\n", ">", "*",
          '"s"', "a:b", "a : b ;", "{c:d}", "-", "10%"]
LITERAL = {"Colon": ":", "Semi": ";", "Comma": ",", "Cdo": "<!--", "Cdc": "-->", "OpenSquare": "[", "OpenParen": "(", "OpenCurly": "{"}


def strip(tokens):
    while tokens and tokens[0] == ("space",):
        tokens = tokens[1:]
    while tokens and tokens[-1] == ("space",):
        tokens = tokens[:-1]
    return tokens


def flatten(nodes):
    out = []

    def walk(nodes):
        for node in nodes:
            kind = node.type
            if kind == "whitespace":
                out.append(("space",))
            elif kind == "literal":
                out.extend(("literal", c) for c in (node.value if node.value[1:] in ("=", "|") else [node.value]))
            elif kind in ("ident", "at-keyword", "string", "url"):
                out.append((kind, node.value))
            elif kind == "hash":
                out.append(("hash", node.value, node.is_identifier))
            elif kind in ("number", "percentage"):
                out.append((kind, node.representation))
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
            elif kind != "comment":
                raise ValueError(kind)

    walk(nodes)
    return out


def blocked(value):
    """Whether a value's pieces hold a `{}` block that isn't at the top, or isn't all of the value."""
    value = [piece for piece in value if piece[0] != "Space"]
    depth, first, last = [], None, None
    for index, (name, _) in enumerate(value):
        if name in ("OpenCurly", "OpenParen", "OpenSquare", "FunctionEnd"):
            if name == "OpenCurly" and not depth and first is None:
                first = index
            depth.append({"OpenCurly": "CloseCurly", "OpenSquare": "CloseSquare"}.get(name, "CloseParen"))
        elif depth and name == depth[-1]:
            depth.pop()
            if not depth and last is None and first is not None:
                last = index
    return first is not None and (first != 0 or last not in (None, len(value) - 1))


def expected_rules(rules):
    out = []
    for rule in rules:
        if rule.type == "qualified-rule":
            declarations = [(d.name, strip(flatten(d.value)), d.important)
                            for d in tinycss2.parse_declaration_list(rule.content, skip_comments=True, skip_whitespace=True)
                            if d.type == "declaration"]
            out.append(("rule", strip(flatten(rule.prelude)), declarations))
        elif rule.type == "at-rule":
            inner = None if rule.content is None else expected_rules(
                tinycss2.parse_rule_list(rule.content, skip_comments=True, skip_whitespace=True))
            out.append(("at", rule.at_keyword, strip(flatten(rule.prelude)), inner))
    return out


def expected(text):
    return expected_rules(tinycss2.parse_stylesheet(text, skip_comments=True, skip_whitespace=True))


def tokens_of(events):
    out, text, digits = [], "", ""
    for name, value in events:
        if name in ("Name", "At", "Str", "UrlStart", "UnitStart"):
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
        elif name == "UrlEnd":
            out.append(("url", text))
        elif name == "BadUrlEnd":
            out.append(("bad-url",))
        elif name == "AtEnd":
            out.append(("at-keyword", text))
        elif name == "HashEnd":
            out.append(("hash", text, is_id))
        elif name == "StrEnd":
            out.append(("string", text))
        elif name == "BadStrEnd":
            out.append(("bad-string",))
        elif name in ("NumberEnd", "PercentEnd"):
            out.append(("number" if name == "NumberEnd" else "percentage", digits))
        elif name == "DimensionEnd":
            out.append(("dimension", digits, text))
        elif name == "Delim":
            out.append(("literal", chr(value)))
        elif name == "Space":
            out.append(("space",))
        elif name in LITERAL:
            out.append(("literal", LITERAL[name]))
    return out


def rules_of(nodes, at=0, nested=False):
    """Reads rules from the list of nodes, from `at` on. Gives them and where it stopped."""
    out = []
    while at < len(nodes):
        kind = nodes[at][0]
        if kind == "AtDone" and nested:
            return out, at + 1
        held = []
        at += 1
        while nodes[at][0] == "Tok":
            held.append(nodes[at][1])
            at += 1
        if kind == "Rule":
            if nodes[at][0] == "Dropped":
                at += 1
                continue
            assert nodes[at][0] == "Block", nodes[at]
            at += 1
            declarations = []
            while nodes[at][0] != "RuleEnd":
                assert nodes[at][0] == "Decl", nodes[at]
                at += 1
                name, value, important = "", [], False
                while nodes[at][0] != "DeclEnd":
                    if nodes[at][0] == "Letter":
                        name += chr(nodes[at][1])
                    elif nodes[at][0] == "Tok":
                        value.append(nodes[at][1])
                    else:
                        assert nodes[at][0] == "Important", nodes[at]
                        important = True
                    at += 1
                at += 1
                # A `}` that closes nothing is a delimiter in an attribute, and an error that tinycss2 leaves out.
                if not blocked(value):
                    declarations.append((name, strip([token for token in tokens_of(value) if token != ("literal", "}")]), important))
            at += 1
            out.append(("rule", strip(tokens_of(held)), declarations))
        else:
            assert kind == "AtRule", kind
            tokens = tokens_of(held)
            inner = None
            if nodes[at][0] == "AtBlock":
                inner, at = rules_of(nodes, at + 1, True)
            else:
                assert nodes[at][0] == "AtDone", nodes[at]
                at += 1
            out.append(("at", tokens[0][1], strip(tokens[1:]), inner))
    assert not nested
    return out, at


def nodes_of(text):
    """The printed nodes as pairs, with the piece of a `Tok` as its value."""
    # The checker prints a name in full where two modules have one that is alike.
    text = re.sub(r"Spec\.\w+\.", "", text)
    items = [(name, int(value or 0)) for name, value in re.findall(r"([A-Z]\w*)(?: (\d+))?", text)][1:]
    out = []
    for item in items:
        if out and out[-1] == ("Tok", None):
            out[-1] = ("Tok", item)
        else:
            out.append(("Tok", None) if item[0] == "Tok" else item)
    return out


# A few inputs by hand, for blocks in values and for a `}` that closes nothing, and then random ones.
inputs = ["x{a:b{c:d};e:f}", "x{a:b{c:d}}", "x{a:{c:d};e:f}", "x{a:b{c:d}y;e:f}", "a:b{c:d};e:f", "a:b}c;e:f", "a:b!important};e:f",
          "a:b!important}", "a:b;}c:d;e:f", "}a:b", "a:(});c:d", "a:b} div{c:d}", "a:{c:d} ;e:f", "a:({});e:f"][:count]
while len(inputs) < count:
    text = "".join(random.choice(pieces) for _ in range(random.randint(1, 10)))
    # An at-rule inside a rule's block: the spec skips it, and tinycss2 reads on.
    if not re.search(r"\{[^}]*@", text):
        inputs.append(text)
output = ""
with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder, "src")
    source.mkdir()
    mounts = {"std": str(rattle / "antt/lib"), "native": str(rattle / "antt/lib/native")}
    pathlib.Path(folder, "antt-project.json").write_text(
        json.dumps({"name": "Spec", "mounts": mounts, "native-extensions": ["nat"]}))

    def types(crate, enum, payloads, imports=""):
        # The compiler generates these types from src/lib.rt, so this reads them there.
        body = re.search(r"pub enum %s \{(.*?)\n\}" % enum, (crates / crate / "src/lib.rt").read_text(), re.S)[1]
        lines = ["from Prim.Native.Nat use ℕ", imports, f"pub data {enum} : Type 0 where"]
        lines += [f"  {it} : {payloads[args] + ' → ' if args else ''}{enum}" for it, args in re.findall(r"(\w+)(\(\w+\))?,", body)]
        return "\n".join(lines) + "\n"

    (source / "Pieces.antt").write_text(types("css", "Piece", {"(u32)": "ℕ"}))
    (source / "Nodes.antt").write_text(types("sheet", "Node", {"(u32)": "ℕ", "(Piece)": "Piece"}, "from Spec.Pieces use Piece"))
    (source / "Ascii.antt").write_text((crates / "ascii/specs/Lib.antt").read_text().replace("pub mod Lemmas\n", ""))
    for crate, module in (("css", "Css"), ("sheet", "Sheet")):
        spec = (crates / crate / "specs/Lib.antt").read_text().replace("pub mod Lemmas\n", "")
        for old, new in (("Rattle.ascii.specs", "Spec.Ascii"), ("Rattle.css.types", "Spec.Pieces"), ("Rattle.sheet.types", "Spec.Nodes")):
            spec = spec.replace(old, new)
        (source / f"{module}.antt").write_text(spec)
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in ("Pieces", "Nodes", "Ascii", "Css", "Sheet", "Cases")))
    for first in range(0, count, 100):
        # The `Dropped` in front keeps an empty result from printing as a bare `[]`.
        # The second term of each input reads it as an attribute, and is written as a rule with no selector.
        terms = ", ".join(f"(Dropped ∷ parse (tokenize ({number})))" + f", (Dropped ∷ Rule ∷ Block ∷ declare (tokenize ({number})))"
                          for number in ("".join(f"{ord(c)} ∷ " for c in text) + "[]" for text in inputs[first:first + 100]))
        (source / "Cases.antt").write_text(
            "from std.List use List, [], ◌∷◌\nfrom Spec.Nodes use Node, Dropped, Rule, Block\nfrom Spec.Css use tokenize\n"
            f"from Spec.Sheet use parse, declare\n\npub cases : List (List Node)\ncases = [ {terms} ]\n")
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
wrong, attributes, inside = 0, 0, 0
for text, printed, attribute in zip(inputs, lists[::2], lists[1::2], strict=True):
    found = rules_of(nodes_of(printed))[0]
    if found != expected(text):
        wrong += 1
        print(f"{text!r}\n  spec     {found}\n  tinycss2 {expected(text)}")
    if "@" not in text:
        found = rules_of(nodes_of(attribute))[0]
        want = [("rule", [], [(d.name, strip(flatten(d.value)), d.important)
                              for d in tinycss2.parse_declaration_list(text, skip_comments=True, skip_whitespace=True) if d.type == "declaration"])]
        attributes += 1
        inside += len(want[0][2])
        if found != want:
            wrong += 1
            print(f"as an attribute, {text!r}\n  spec     {found}\n  tinycss2 {want}")
rules = sum(len(expected(text)) for text in inputs)
declarations = sum(len(rule[2]) for text in inputs for rule in expected(text) if rule[0] == "rule")
sys.exit(f"{wrong} of {count} inputs differ") if wrong else print(
    f"{count} inputs give tinycss2's rules: {rules} rules at the top, with {declarations} declarations; "
    f"and {attributes} of them as attributes, with {inside} declarations")
