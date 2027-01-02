#!/usr/bin/env python3
"""Prints the tree builder's table of element names, as code and as its spec.

A class says how an element takes part in the rules that close elements: see specs/Lib.antt of
the tree crate. The names are those of the HTML Standard, section 13.2.4.2, "special", sorted
into the classes that the rules tell apart, and its list of void elements.

    tools/elements.py spec|code
"""
import sys

CLASSES = {
    1: "p",
    2: "li",
    3: "dd dt",
    4: "option",
    5: "applet caption html td th marquee object template button",
    6: "table",
    7: "address div",
    8: "article aside blockquote center details dialog dir dl fieldset figcaption figure footer header hgroup main "
       "menu nav section summary h1 h2 h3 h4 h5 h6 pre listing form hr xmp plaintext search",
    9: "area base basefont bgsound body br col colgroup embed frame frameset head iframe img input keygen link meta "
       "noembed noframes noscript param script select source style tbody textarea tfoot thead title tr track wbr",
    10: "ol ul",
}
VOID = "area base basefont bgsound br col embed frame hr img input keygen link meta param source track wbr"


def word(name):
    return "(" + " ∷ ".join(str(ord(c)) for c in name) + " ∷ [])"


def spec():
    out = ["-- Written by tools/elements.py.", "abbrev pub class : List Event → ℕ", "class name ="]
    names = [(name, number) for number, names in CLASSES.items() for name in names.split()]
    for name, number in names:
        out.append(f"  cond (spells {word(name)} name) {number} (  -- {name}")
    out.append("  0" + ")" * len(names))
    out += ["", "abbrev pub void : List Event → Bool", "void name ="]
    for name in VOID.split():
        out.append(f"  cond (spells {word(name)} name) true (  -- {name}")
    out.append("  false" + ")" * len(VOID.split()))
    return "\n".join(out)


def code():
    out = ["// Written by tools/elements.py.", "fn class(name: &[Event]) -> u8",
           "    ensures { result ≡ specs.class name.now }", "{"]
    for number, names in CLASSES.items():
        for name in names.split():
            out += [f'    if spells(b"{name}", name) {{', f"        return {number};", "    }"]
    out += ["    0", "}", "", "fn void(name: &[Event]) -> bool", "    ensures { result ≡ specs.void name.now }", "{"]
    for name in VOID.split():
        out += [f'    if spells(b"{name}", name) {{', "        return true;", "    }"]
    out += ["    false", "}"]
    return "\n".join(out)


print({"spec": spec, "code": code}[sys.argv[1]]())
