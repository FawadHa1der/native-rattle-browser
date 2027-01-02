#!/usr/bin/env python3
"""Checks `color` in specs/ of values against Chromium.

Usage: color_against_chromium.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with Node and its `playwright` package, which
brings Chromium.

Each case is a value for `color`: mostly `rgb()`, `rgba()`, `hsl()` and `hsla()` in every form the spec reads, with
commas or without, numbers and percentages, an alpha or none, and many that are wrong on purpose; and some `#` colors
and names. The spec's color must be the one Chromium computes, to the byte, and a value that Chromium doesn't take
must be no color.

For `hsl()` the spec works the color out exactly and Chromium with floating-point numbers, so where the exact answer
is a half Chromium may give the whole number below. There the spec's red, green and blue must be within one of
Chromium's, and they must be exactly what this script works out with fractions from CSS Color Level 4, section 7.1.

Chromium keeps an alpha as a byte and writes it with two or three decimals, so the byte is found as the one that
is written that way. The values stay inside what the spec says it covers: no exponents, no `none`, no `calc()` and
no angles in rad. No saturation or lightness is above 100%: the spec brings those down to 100%, and Chromium
does so for some ways of writing the function and not for others.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
from fractions import Fraction

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 400
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1907)
GLOBAL = {"inherit": 30, "initial": 31, "unset": 32, "revert": 33, "revert-layer": 34}


def plain():
    return random.choice(["0", "10", "20", "128", "255", "127.5", "0.5", "0.49", "254.5", "-5", "300", "+10", ".5", "12.345", "99.999",
                          "1000000"])


def percent():
    return random.choice(["0%", "50%", "100%", "33.3%", "99.8%", "0.5%", "120%", "-10%", "0.2%", "49.9%", "12.5%"])


def alpha():
    return random.choice(["0", "1", "0.5", "0.3", "0.7", ".25", "0.1", "0.999", "0.004", "0.123", "2", "-1", "50%", "12.5%", "150%",
                          "0.35", "0.45", "99.9%"])


def function():
    name = random.choice(["rgb", "rgb", "rgba", "rgba", "RGB", "Rgba", "rgbx", "rg"])
    legacy = random.random() < 0.5
    alike = random.random() < (0.9 if legacy else 0.5)
    kind = random.choice([plain, percent])
    parts = [(kind if alike else random.choice([plain, percent]))() for _ in range(random.choice([3, 3, 3, 3, 2, 4]))]
    space = lambda: random.choice(["", " ", " ", "  "])
    comma = lambda: space() + "," + space()
    between = comma if legacy else lambda: random.choice([" ", " ", "  "])
    text = between().join(parts)
    if random.random() < 0.5:
        text += random.choice([comma, comma] if legacy else [lambda: space() + "/" + space()] * 2 + [comma, lambda: " "])() + alpha()
    odd = random.random()
    if odd < 0.04:
        text = text.replace(",", " ", 1) if "," in text else text.replace(" ", ",", 1)
    elif odd < 0.07:
        text += random.choice([",", " /", " x", " 1px", "%"])
    elif odd < 0.09:
        text = text.replace(parts[0], random.choice(["1px", "red", "x", "#fff", "1e1px"]), 1)
    return f"{name}({space()}{text}{space()})" + random.choice(["", "", "", "", " ", " x", "0"])


def hues():
    """A hue as text, and in degrees."""
    text = random.choice(["0", "120", "240", "14", "42", "140", "359.5", "360", "480", "-240", "-0.5", "33.333", "+90", "7200", "7"]
                         + [str(random.randint(0, 359))] * 10)
    unit, each = random.choice([("", 1), ("", 1), ("", 1), ("deg", 1), ("DEG", 1), ("turn", 360), ("grad", Fraction(9, 10)), ("%", None),
                                ("px", None)])
    if unit == "turn":
        text = random.choice(["0.5", "0.25", "-0.75", "1.5", "0.123", "2"])
    return text + unit, None if each is None else Fraction(text) * each


def levels():
    """A saturation or a lightness as text, in percent, and whether it is written as a percentage."""
    text = random.choice(["0", "50", "100", "30", "70", "10", "33.3", "66.6", "25", "75", "80", "36", "44", "-10", "0.5", "99.9"]
                         + [str(random.randint(0, 100))] * 10)
    return (text + "%", Fraction(text), True) if random.random() < 0.75 else (text, Fraction(text), False)


def exact(hue, saturation, lightness):
    """Red, green and blue from 0 to 255, as section 7.1 of CSS Color Level 4 has them, rounded with a half upward."""
    hue, s, l = hue % 360, min(max(saturation, 0), 100) / 100, min(max(lightness, 0), 100) / 100
    a = s * min(l, 1 - l)
    out = []
    for n in (0, 8, 4):
        k = (n + hue / 30) % 12
        out.append(int((l - a * max(-1, min(k - 3, 9 - k, 1))) * 255 + Fraction(1, 2)))
    return out


def hsl():
    """A value and the red, green and blue that it has if it is valid."""
    name = random.choice(["hsl", "hsl", "hsla", "HSL", "Hsla", "hsv", "hs"])
    legacy = random.random() < 0.5
    (hue, degrees), (first, saturation, _), (second, lightness, _) = hues(), levels(), levels()
    space = lambda: random.choice(["", " ", " ", "  "])
    comma = lambda: space() + "," + space()
    between = comma if legacy else lambda: random.choice([" ", " ", "  "])
    short = random.random() < 0.1
    text = between().join([hue, first] if short else [hue, first, second])
    # With only two values an alpha would stand where the lightness does, so there is none.
    if not short and random.random() < 0.5:
        text += random.choice([comma, comma] if legacy else [lambda: space() + "/" + space()] * 2 + [comma, lambda: " "])() + alpha()
    odd = random.random()
    if odd < 0.04:
        text = text.replace(",", " ", 1) if "," in text else text.replace(" ", ",", 1)
    elif odd < 0.07:
        text += random.choice([",", " /", " x", " 1px", "%"])
    return (f"{name}({space()}{text}{space()})" + random.choice(["", "", "", "", " ", " x", "0"]),
            None if degrees is None else exact(degrees, saturation, lightness))


def value():
    """A value, and for `hsl()` what this script works out for its red, green and blue."""
    pick = random.random()
    if pick < 0.4:
        return function(), None
    if pick < 0.85:
        return hsl()
    return other(), None


def other():
    pick = random.uniform(0.85, 1)
    if pick < 0.85:
        return function()
    if pick < 0.93:
        return "#" + "".join(random.choice("0123456789abcdefABCDEF") for _ in range(random.choice([3, 4, 6, 8, 5])))
    return random.choice(["red", "Teal", "rebeccapurple", "transparent", "currentcolor", "inherit", "unset", "bogus", "rgb", "rgba", "12px"])


def written(byte):
    """An alpha's byte as CSS writes it: with two decimals when those give the byte back, and else with three."""
    two = int(byte * 100 / 255 + 0.5) / 100
    return two if int(two * 255 + 0.5) == byte else int(byte * 1000 / 255 + 0.5) / 1000


def expected_all(values):
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder, "values.json")
        path.write_text(json.dumps(values))
        done = subprocess.run(["node", pathlib.Path(__file__).resolve().parent / "chromium_colors.js", path], capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stderr[-3000:])
    out = []
    for text, found in zip(values, json.loads(done.stdout), strict=True):
        if text.strip().lower() in GLOBAL:
            out.append((GLOBAL[text.strip().lower()], 0))
        elif found is None:
            out.append((0, 0))
        elif found == "currentcolor":
            out.append((2, 0))
        else:
            parts = [float(part) for part in re.findall(r"[\d.]+", found)]
            if not found.startswith("rgb") or len(parts) not in (3, 4):
                sys.exit(f"{text!r} is {found!r} in Chromium")
            bytes_ = [byte for byte in range(256) if abs(written(byte) - parts[3]) < 1e-9] if len(parts) == 4 else [255]
            if len(bytes_) != 1:
                sys.exit(f"the alpha of {found!r} is the bytes {bytes_}")
            out.append((1, ((int(parts[0]) * 256 + int(parts[1])) * 256 + int(parts[2])) * 256 + bytes_[0]))
    return out


cases = [value() for _ in range(count)]
inputs = [text for text, _ in cases]
output = ""
with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder, "src")
    source.mkdir()
    mounts = {"std": str(rattle / "antt/lib"), "native": str(rattle / "antt/lib/native")}
    pathlib.Path(folder, "antt-project.json").write_text(
        json.dumps({"name": "Spec", "mounts": mounts, "native-extensions": ["nat"]}))

    def types(crate, enum, imports=""):
        # The compiler generates these types from src/lib.rt, so this reads them there.
        body = re.search(r"pub enum %s \{(.*?)\n\}" % enum, (crates / crate / "src/lib.rt").read_text(), re.S)[1]
        lines = ["from Prim.Native.Nat use ℕ", imports, f"pub data {enum} : Type 0 where"]
        lines += [f"  {it} : {({'(u32)': 'ℕ', '(Piece)': 'Piece'}[args] + ' → ') if args else ''}{enum}"
                  for it, args in re.findall(r"(\w+)(\(\w+\))?,", body)]
        return "\n".join(lines) + "\n"

    (source / "Pieces.antt").write_text(types("css", "Piece"))
    (source / "Nodes.antt").write_text(types("sheet", "Node", "from Spec.Pieces use Piece"))
    for crate, module in (("ascii", "Ascii"), ("css", "Css"), ("sheet", "Sheet"), ("values", "Values")):
        spec = (crates / crate / "specs/Lib.antt").read_text().replace("pub mod Lemmas\n", "")
        for old, new in (("Rattle.ascii.specs", "Spec.Ascii"), ("Rattle.css.types", "Spec.Pieces"), ("Rattle.sheet.types", "Spec.Nodes")):
            spec = spec.replace(old, new)
        (source / f"{module}.antt").write_text(spec)
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in ("Pieces", "Nodes", "Ascii", "Css", "Sheet", "Values", "Cases")))
    number = lambda text: "(" + "".join(f"{ord(c)} ∷ " for c in text) + "[])"
    for first in range(0, count, 100):
        terms = ", ".join(f"case {number('a{b:' + text + '}')}" for text in inputs[first:first + 100])
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ
from native.List use drop
from std.List use List, [], ◌∷◌
from Spec.Css use tokenize
from Spec.Sheet use parse
from Spec.Values use color

-- A color as two numbers. The value starts after the selector's three pieces, `Rule`, `Block`, `Decl` and a letter.
case : List ℕ → List ℕ
case text = (color (drop 7 (parse (tokenize text)))).0 ∷ (color (drop 7 (parse (tokenize text)))).1 ∷ []

pub cases : List (List ℕ)
cases = [ {terms} ]
""")
        done = subprocess.run([antt, "nf", "--whole", "--step-limit", "4000000000", source / "Cases.antt", "cases"],
                              capture_output=True, text=True)
        if done.returncode:
            sys.exit(done.stdout[-3000:] + done.stderr[-3000:])
        output += done.stdout

found = [int(word) for word in re.findall(r"\d+", output)]
if len(found) != 2 * count:
    sys.exit(f"{len(found)} numbers were printed for {count} cases")
wrong, colors, turned, apart = 0, 0, 0, 0
wanted = expected_all(inputs)
for index, (text, worked) in enumerate(cases):
    got, want = tuple(found[2 * index : 2 * index + 2]), wanted[index]
    colors += want[0] == 1
    alike = got == want
    if worked is not None and want[0] == 1 and got[0] == 1:
        # An `hsl()`: within one of Chromium's in red, green and blue, with its alpha, and exactly what was worked out.
        split = lambda rgba: [rgba >> 24, rgba >> 16 & 255, rgba >> 8 & 255, rgba & 255]
        turned += 1
        apart += got != want
        alike = (split(got[1])[:3] == worked and split(got[1])[3] == split(want[1])[3]
                 and all(abs(a - b) <= 1 for a, b in zip(split(got[1]), split(want[1]))))
    if not alike:
        wrong += 1
        print(f"{text!r}\n  spec      {got}\n  Chromium  {want}\n  worked out {worked}")
sys.exit(f"{wrong} of {count} values differ") if wrong else print(
    f"{count} values are read as Chromium reads them: {colors} of them colors, {turned} from `hsl()`, "
    f"of which {apart} are one apart from Chromium's in a channel")
