"""Generated pages and selector lists, for the tests that compare the specs with other libraries.

The selectors have no `[a!=b]`, which Soup Sieve takes and the standard doesn't have, and no `ns|a`, which the
standard refuses when the namespace isn't declared and Soup Sieve only finds nothing for.
"""
import random

NAMES = ["div", "div", "span", "b", "em"]
ATTRIBUTES = {
    "id": ["x", "y"],
    "class": ["x", "y", "x y", "xy x", "", " x", "y  x", "X"],
    "lang": ["en", "en-US", "e", "-", "", "en"],
    "title": ["abc", "ab", "bc", "a b", "", "cab"],
}
SIMPLE = ["div", "span", "b", "*", "DIV", "em", ".x", ".y", ".xy", ".X", "#x", "#y", "#z", "[lang]", "[title]", "[lang|=en]",
          "[lang|='']", "[lang=en]", "[LANG=en]", "[lang='']", "[class~=x]", "[class~='x y']", "[class~='']", "[class='x y']",
          "[title^=a]", "[title^='']", "[title$=b]", "[title$=bc]", "[title*=b]", "[title*='a b']", "[title*='']",
          "[ title = \"abc\" ]", "[title~=a]", "[id=x]", ":root", ":first-child", ":FIRST-CHILD", ":hover", ":visited"]
WRONG = [":bogus", "::before", "[", "[lang=]", "..x", "#", "a(", ">", "[lang=en", ""]
BETWEEN = [" ", " ", " > ", ">", " + ", "+", " ~ ", "~", "  ", " >  "]


def page(depth=0):
    attributes = "".join(f' {name}="{random.choice(values)}"' for name, values in ATTRIBUTES.items() if random.random() < 0.6)
    inner = "".join(random.choice(["t", page(depth + 1), page(depth + 1)]) for _ in range(random.randint(1 if depth < 2 else 0, 4 if depth < 3 else 0)))
    name = random.choice(NAMES)
    return f"<{name}{attributes}>{inner}</{name}>"


def compound():
    parts = [random.choice(SIMPLE) for _ in range(random.choice([1, 1, 1, 2]))]
    # A type or `*` can only come first.
    parts.sort(key=lambda part: not (part[0].isalpha() or part == "*"))
    if len(parts) == 2 and (parts[1][0].isalpha() or parts[1] == "*"):
        parts.pop()
    if random.random() < 0.04:
        parts.append(random.choice(WRONG))
    return "".join(parts)


def selector():
    text = compound()
    for _ in range(random.choice([0, 1, 1, 1, 2, 3])):
        text += random.choice(BETWEEN) + compound()
    return text


def selector_list():
    text = ", ".join(selector() for _ in range(random.choice([1, 1, 1, 2, 3])))
    return random.choice(["", "", " "]) + text + random.choice(["", "", " ", ",", " >"] if random.random() < 0.1 else [""])
