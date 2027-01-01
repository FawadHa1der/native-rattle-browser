#!/usr/bin/env python3
"""Checks specs/ of paint against Pillow, an imaging library that others wrote.

Usage: paint_against_pillow.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with pillow installed.

Each case is a few rectangles with an id, and a background color for each event. The spec's `list` and `raster` give
an image 12 pixels by 8. On the other side the same blocks, in the order of their ids, are drawn one over another
with Pillow's `alpha_composite`, each on the pixels whose centers it covers. Pillow rounds a blend in its own way, so
a channel may differ by one for each block that is drawn.
"""
import json, pathlib, random, re, subprocess, sys, tempfile
from PIL import Image

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 200
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(1887)
WIDTH, HEIGHT = 12, 8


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
    return rects, backgrounds


def expected(rects, backgrounds):
    image = Image.new("RGBA", (WIDTH, HEIGHT), (255, 255, 255, 255))
    drawn = 0
    by_id = {}
    for rect in rects:
        by_id.setdefault(rect[0], rect)
    for number, color in enumerate(backgrounds, 1):
        if number not in by_id or color % 256 == 0:
            continue
        _, x, y, w, h = by_id[number]
        layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        for px in range(WIDTH):
            for py in range(HEIGHT):
                if x <= px * 64 + 32 < x + w and y <= py * 64 + 32 < y + h:
                    layer.putpixel((px, py), (color >> 24, color >> 16 & 255, color >> 8 & 255, color & 255))
        image = Image.alpha_composite(image, layer)
        drawn += 1
    return list(image.convert("RGB").tobytes()), drawn


inputs = [case() for _ in range(count)]
output = ""
with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder, "src")
    source.mkdir()
    mounts = {"std": str(rattle / "antt/lib"), "native": str(rattle / "antt/lib/native")}
    pathlib.Path(folder, "antt-project.json").write_text(
        json.dumps({"name": "Spec", "mounts": mounts, "native-extensions": ["nat"]}))
    spec = (crates / "paint/specs/Lib.antt").read_text().replace("pub mod Lemmas\n", "")
    spec = spec.replace("from Rattle.layout.specs use Rect", "abbrev pub Rect : Type 0\nRect = ℕ × ℕ × ℕ × ℕ × ℕ")
    (source / "Paint.antt").write_text(spec)
    (source / "Lib.antt").write_text("pub mod Paint\npub mod Cases\n")
    for first in range(0, count, 20):
        terms = ", ".join(
            f"(7 ∷ raster {WIDTH} {HEIGHT} (list ({' ∷ '.join(str(rect) for rect in rects)} ∷ []) ({' ∷ '.join(map(str, backgrounds))} ∷ [])))"
            if rects else f"(7 ∷ raster {WIDTH} {HEIGHT} (list [] ({' ∷ '.join(map(str, backgrounds))} ∷ [])))"
            for rects, backgrounds in inputs[first:first + 20])
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ
from std.List use List, [], ◌∷◌
from Spec.Paint use list, raster

pub cases : List (List ℕ)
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
wrong, painted = 0, 0
for (rects, backgrounds), printed in zip(inputs, lists, strict=True):
    found = [int(word) for word in re.findall(r"\d+", printed)][1:]
    want, drawn = expected(rects, backgrounds)
    painted += drawn
    if len(found) != len(want) or any(abs(a - b) > drawn for a, b in zip(found, want)):
        wrong += 1
        print(f"{rects} {backgrounds}\n  spec    {found}\n  Pillow  {want}")
sys.exit(f"{wrong} of {count} cases differ") if wrong else print(f"{count} images agree with Pillow's: {painted} blocks painted")
