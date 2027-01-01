#!/usr/bin/env python3
"""Runs the picture program on tests/picture/sample.html and checks the image that it writes.

Usage: picture_paints.py PICTURE_BINARY, such as bazel-bin/crates/picture/picture.

The colors below were worked out by hand from the sample's style sheet, not taken from the program. The script also
checks that the style sheet in the program's source is crates/style/ua.css, letter for letter.
"""
import pathlib, subprocess, sys

root = pathlib.Path(__file__).resolve().parent.parent
source = (root / "crates/picture/src/main.rt").read_text()
literal = source.split('const UA: &[u8] = b"', 1)[1].split('";\n', 1)[0]
if literal.replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\") != (root / "crates/style/ua.css").read_text():
    sys.exit("the style sheet in crates/picture/src/main.rt isn't crates/style/ua.css")

done = subprocess.run([sys.argv[1]], input=(root / "tests/picture/sample.html").read_bytes(), capture_output=True)
head = b"P6\n800 600\n255\n"
if done.returncode or not done.stdout.startswith(head) or len(done.stdout) != len(head) + 800 * 600 * 3:
    sys.exit(f"exit {done.returncode}, and {len(done.stdout)} bytes that start {done.stdout[:20]!r}")
pixels = done.stdout[len(head):]
PAPER, PURPLE, WHITE, BLUE, WARM, VEILED, SLATE = (
    (244, 239, 230), (102, 51, 153), (255, 255, 255), (70, 130, 180), (224, 122, 95), (168, 92, 71), (47, 79, 79))
# The body is 800 by 580 with 20 of padding. The header is at 20,20 and 760 by 80. `main` is at 20,120, and 70% of 760
# wide with 16 of padding, so 564 over all. Its cards are 532 wide at 36,136 and 36,242 and 36,348; the second is half
# as wide and holds the veil, a quarter black, at 76,242 and 226 by 60. The footer is 300 by 40, centered, at 250,474.
WANT = {
    (0, 0): PAPER, (19, 19): PAPER, (20, 20): PURPLE, (779, 99): PURPLE, (780, 99): PAPER, (400, 100): PAPER,
    (20, 120): WHITE, (583, 300): WHITE, (584, 300): PAPER, (36, 136): BLUE, (567, 225): BLUE, (400, 226): WHITE,
    (36, 242): WARM, (75, 260): WARM, (76, 242): VEILED, (301, 301): VEILED, (302, 301): WHITE, (200, 302): WARM,
    (300, 331): WARM, (36, 348): BLUE, (567, 437): BLUE, (300, 453): WHITE, (300, 454): PAPER, (249, 474): PAPER,
    (250, 474): SLATE, (549, 513): SLATE, (550, 513): PAPER, (400, 579): PAPER, (400, 580): WHITE, (799, 599): WHITE,
}
wrong = 0
for (x, y), color in WANT.items():
    found = tuple(pixels[(y * 800 + x) * 3 : (y * 800 + x) * 3 + 3])
    if any(abs(a - b) > 1 for a, b in zip(found, color)):
        wrong += 1
        print(f"the pixel at {x},{y} is {found}, not {color}")
sys.exit(f"{wrong} pixels are wrong") if wrong else print(f"the picture of the sample is as expected at {len(WANT)} pixels")
