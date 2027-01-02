#!/usr/bin/env python3
"""Checks the picture program's page background against Chromium's.

Usage: canvas_against_chromium.py PICTURE_BINARY [COUNT], with Node's playwright.

Each page gives its html and body elements a background, or none, in colors that may be partly or fully transparent,
inherited or `currentcolor`, and may hide either with `display: none`. The tags are written out or left out. The
pixels compared are in the body, in a block inside it, in the body's margin, and far outside every box, where only
the canvas shows. Where a color that is partly transparent is painted, a channel may be one apart, since the two
don't round alike.
"""
import json, pathlib, random, subprocess, sys, tempfile

binary = pathlib.Path(sys.argv[1]).resolve()
count = int(sys.argv[2]) if len(sys.argv) > 2 else 200
random.seed(2711)
COLORS = ["red", "blue", "#0f0", "transparent", "rgba(255, 0, 0, 0)", "rgba(0, 0, 255, 0.5)", "#00ff0080", "inherit",
          "currentcolor", "hsl(210 25% 75%)", "rgb(10 20 30)", "#12345678", "white", "black"]
POINTS = [[60, 60], [100, 100], [5, 5], [790, 590], [400, 300]]


def rule(selector, always=""):
    parts = [always]
    if random.random() < 0.65:
        parts.append(f"background-color: {random.choice(COLORS)}" if random.random() < 0.7 else f"background: {random.choice(COLORS)}")
    if random.random() < 0.12:
        parts.append("display: none")
    if random.random() < 0.3:
        parts.append(f"color: {random.choice(['green', 'purple', '#abc'])}")
    random.shuffle(parts)
    return selector + " { " + "; ".join(part for part in parts if part) + " }"


def page():
    rules = [rule("html"), rule("body", "margin: 40px; height: 200px"), rule("div", "margin: 40px; height: 50px; width: 100px")]
    random.shuffle(rules)
    style = "<style>" + " ".join(rules) + "</style>"
    return (random.choice(["<!DOCTYPE html>", "<!DOCTYPE html><html>", "<!DOCTYPE html><html><head>"]) + style
            + random.choice(["", "<body>", "</head><body>"]) + "<div></div>" + random.choice(["", "</body></html>"]))


pages = [page() for _ in range(count)]
with tempfile.TemporaryDirectory() as folder:
    path = pathlib.Path(folder, "pages.json")
    path.write_text(json.dumps({"pages": pages, "points": POINTS}))
    done = subprocess.run(["node", pathlib.Path(__file__).resolve().parent / "chromium_pixels.js", path], capture_output=True, text=True)
if done.returncode:
    sys.exit(done.stderr[-3000:])
wrong = exact = 0
for html, theirs in zip(pages, json.loads(done.stdout), strict=True):
    data = subprocess.run([binary], input=html.encode(), capture_output=True, check=True).stdout
    start = len(b"P6\n800 600\n255\n")
    ours = [list(data[start + (y * 800 + x) * 3 : start + (y * 800 + x) * 3 + 3]) for x, y in POINTS]
    if any(abs(a - b) > 1 for mine, their in zip(ours, theirs) for a, b in zip(mine, their)):
        wrong += 1
        print(f"{html}\n  ours     {ours}\n  Chromium {theirs}")
    exact += ours == theirs
sys.exit(f"{wrong} of {count} pages differ") if wrong else print(f"{count} pages have Chromium's backgrounds at {len(POINTS)} points each; {exact} of them to the last bit")
