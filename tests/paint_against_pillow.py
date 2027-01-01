#!/usr/bin/env python3
"""Checks specs/ of paint against Pillow, an imaging library that others wrote.

Usage: paint_against_pillow.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with pillow installed.

Each case is a few rectangles with an id, and for each event a background color and the widths and colors of four
borders. The spec's `list` and `raster` give an image 14 pixels by 12. On the other side the same blocks, in the
order of their ids, are drawn one over another with Pillow's `alpha_composite`, each on the pixels whose centers it
covers: a block's background, then its top, right, bottom and left borders, where the top and bottom borders run
the block's whole width and the other two lie between them. Pillow rounds a blend in its own way, so a channel may
differ by one for each layer that is drawn.

Half of the cases also have a few characters, and the spec's `marks` and `draw` give the image. The other side puts
each character's dots, from the drawings in tools/glyphs.py, over the image in the character's color as squares a
sixth of the cell's width each way, for cells of several sizes.
"""
import json, math, pathlib, random, re, subprocess, sys, tempfile
from fractions import Fraction
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
from glyphs import BOX, FONT

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 200
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1887)
WIDTH, HEIGHT = 14, 12


def case():
    events = random.randint(1, 8)
    backgrounds = [random.choice([0, 0, 255, random.getrandbits(32), random.getrandbits(32) | 255, random.getrandbits(24) << 8])
                   for _ in range(events)]
    ids = random.sample(range(1, events + 1), random.randint(0, events))
    random.shuffle(ids)
    rects = [(0, 0, 0, 0, 0)] * random.randint(0, 2)
    for number in ids:
        rects.insert(random.randint(0, len(rects)), (number, random.randint(0, 700), random.randint(0, 500), random.randint(0, 800),
                                                     random.randint(0, 600)))
    # Characters: a cell's corner in 64ths of a pixel, with the character. They are text events after the others.
    # The last number is the cell's width in 64ths of a pixel, which is three quarters of the font size.
    texts = [(random.randint(0, 400), random.randint(0, 300), random.choice([65, 103, 33, 32, 126, 8364, 120, 77]),
              random.choice([255, 255, random.getrandbits(32), random.getrandbits(32) | 255]),
              random.choice([768, 768, 384, 1536, 960, 637, 2304, 100, 5]))
             for _ in range(random.choice([0, 0, 1, 2]))]
    # The widths and colors of each event's borders: top, right, bottom, left. Some events at the end may have none.
    tint = lambda: random.choice([0, 255, 255, random.getrandbits(32), random.getrandbits(32) | 255, random.getrandbits(24) << 8])
    borders = [(tuple(random.choice([0, 0, 64, 64, 128, 40, 200, 700]) for _ in range(4)), tuple(tint() for _ in range(4)))
               for _ in range(random.choice([0, events, events, events, random.randint(0, events)]))]
    return rects, backgrounds, texts, borders


def expected(rects, backgrounds, texts, borders):
    image = Image.new("RGBA", (WIDTH, HEIGHT), (255, 255, 255, 255))
    drawn = 0
    by_id = {}
    for rect in rects:
        by_id.setdefault(rect[0], rect)
    for number, color in enumerate(backgrounds, 1):
        if number not in by_id:
            continue
        _, x, y, w, h = by_id[number]
        (top, right, bottom, left), tints = borders[number - 1] if number <= len(borders) else ((0, 0, 0, 0), (0, 0, 0, 0))
        between = max(0, h - top - bottom)
        # The background, then the four borders: (x, y, width, height, color).
        layers = [(x, y, w, h, color), (x, y, w, top, tints[0]), (x + max(0, w - right), y + top, right, between, tints[1]),
                  (x, y + max(0, h - bottom), w, bottom, tints[2]), (x, y + top, left, between, tints[3])]
        for lx, ly, lw, lh, tint in layers:
            if tint % 256 == 0 or lw == 0 or lh == 0:
                continue
            layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            for px in range(WIDTH):
                for py in range(HEIGHT):
                    if lx <= px * 64 + 32 < lx + lw and ly <= py * 64 + 32 < ly + lh:
                        layer.putpixel((px, py), (tint >> 24, tint >> 16 & 255, tint >> 8 & 255, tint & 255))
            image = Image.alpha_composite(image, layer)
            drawn += 1
    blocks = drawn
    for x, y, code, color, wide in texts:
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        rows = (0,) * 7 if code == 32 else FONT.get(chr(code), BOX)
        for gy, row in enumerate(rows):
            for gx in range(5):
                if row >> (4 - gx) & 1:
                    # A dot is a sixth of the cell's width each way, from half a dot right and a dot and a half down of
                    # the pixel where the cell starts. It colors the pixels whose top left corners are in it.
                    dot = Fraction(wide, 6)
                    left, top = x // 64 * 64 + wide // 12 + gx * dot, y // 64 * 64 + wide // 4 + gy * dot
                    for px in range(math.ceil(left / 64), math.ceil((left + dot) / 64)):
                        for py in range(math.ceil(top / 64), math.ceil((top + dot) / 64)):
                            if px < WIDTH and py < HEIGHT:
                                layer.putpixel((px, py), (color >> 24, color >> 16 & 255, color >> 8 & 255, color & 255))
        image = Image.alpha_composite(image, layer)
        drawn += 1
    return list(image.convert("RGB").tobytes()), drawn, blocks


inputs = [case() for _ in range(count)]
output = ""
with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder, "src")
    source.mkdir()
    mounts = {"std": str(rattle / "antt/lib"), "native": str(rattle / "antt/lib/native")}
    pathlib.Path(folder, "antt-project.json").write_text(
        json.dumps({"name": "Spec", "mounts": mounts, "native-extensions": ["nat"]}))
    spec = (crates / "paint/specs/Lib.antt").read_text().replace("pub mod Lemmas\n", "")
    for old, new in (("Rattle.layout.specs", "Spec.Layout"), ("Rattle.tokenizer.types", "Spec.Types"), ("Rattle.glyphs.specs", "Spec.Glyphs")):
        spec = spec.replace(old, new)
    (source / "Layout.antt").write_text("from Prim.Native.Nat use ℕ\nabbrev pub Rect : Type 0\nRect = ℕ × ℕ × ℕ × ℕ × ℕ\n")
    (source / "Paint.antt").write_text(spec)
    (source / "Glyphs.antt").write_text((crates / "glyphs/specs/Lib.antt").read_text().replace("pub mod Lemmas\n", ""))
    (source / "Types.antt").write_text("from Prim.Native.Nat use ℕ\npub data Event : Type 0 where\n  Other : Event\n  Text : ℕ → Event\n")
    (source / "Lib.antt").write_text("pub mod Types\npub mod Layout\npub mod Glyphs\npub mod Paint\npub mod Cases\n")
    def term(rects, backgrounds, texts, borders):
        # With text, the tree is one other event for each rectangle and then the characters, each with its cell.
        events = " ∷ ".join(["Other"] * len(rects) + [f"Text {code}" for _, _, code, _, _ in texts] + ["[]"])
        cells = " ∷ ".join([str(rect) for rect in rects] + [f"(0, {x}, {y}, {wide}, {wide * 5 // 3})" for x, y, _, _, wide in texts] + ["[]"])
        blocks = " ∷ ".join([str(rect) for rect in rects] + ["[]"])
        colors = " ∷ ".join(map(str, backgrounds)) + " ∷ []"
        widths = " ∷ ".join([str(one[0]) for one in borders] + ["[]"])
        tints = " ∷ ".join([str(one[1]) for one in borders] + ["[]"])
        if texts:
            inks = " ∷ ".join(["0"] * len(rects) + [str(color) for _, _, _, color, _ in texts] + ["[]"])
            return f"(7 ∷ draw {WIDTH} {HEIGHT} (list ({cells}) ({colors}) ({widths}) ({tints})) (marks ({events}) ({cells}) ({inks})))"
        return f"(7 ∷ raster {WIDTH} {HEIGHT} (list ({blocks}) ({colors}) ({widths}) ({tints})))"

    for first in range(0, count, 20):
        terms = ", ".join(term(*one) for one in inputs[first:first + 20])
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ
from std.List use List, [], ◌∷◌
from Spec.Types use Other, Text
from Spec.Paint use draw, list, marks, raster

pub cases : List (List ℕ)
cases = [ {terms} ]
""")
        done = subprocess.run([antt, "nf", "--whole", "--step-limit", "4000000000", source / "Cases.antt", "cases"],
                              capture_output=True, text=True)
        if done.returncode:
            why = subprocess.run([antt, "check", source / "Cases.antt"], capture_output=True, text=True)
            sys.exit(done.stdout[-3000:] + done.stderr[-3000:] + why.stdout[-3000:] + why.stderr[-3000:])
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
wrong, painted, written = 0, 0, 0
for (rects, backgrounds, texts, borders), printed in zip(inputs, lists, strict=True):
    found = [int(word) for word in re.findall(r"\d+", printed)][1:]
    want, drawn, blocks = expected(rects, backgrounds, texts, borders)
    painted += blocks
    written += len(texts)
    if len(found) != len(want) or any(abs(a - b) > drawn for a, b in zip(found, want)):
        wrong += 1
        print(f"{rects} {backgrounds} {texts} {borders}\n  spec    {found}\n  Pillow  {want}")
sys.exit(f"{wrong} of {count} cases differ") if wrong else print(
    f"{count} images agree with Pillow's: {painted} backgrounds and borders painted and {written} characters")
