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
PAPER, PURPLE, WHITE, BLUE, WARM, VEILED, SLATE, BLACK, GOLD = (
    (244, 239, 230), (102, 51, 153), (255, 255, 255), (70, 130, 180), (224, 122, 95), (168, 92, 71), (47, 79, 79), (0, 0, 0), (255, 215, 0))
# The body is 800 by 580 with 20 of padding. The header is at 20,20 and 760 by 80. `main` is at 20,120, and 70% of 760
# wide with 16 of padding, so 564 over all. Its cards are 532 wide at 36,136 and 36,242 and 36,348; the second is half
# as wide and holds the veil, a quarter black, at 76,242 and 226 by 60. `main` has no bottom padding, so its last card's
# margin of 16 leaves it and collapses with the footer's 20: `main` ends at 438, and the footer, 300 by 40 and centered,
# is at 250,458.
WANT = {
    (0, 0): PAPER, (19, 19): PAPER, (20, 20): PURPLE, (779, 99): PURPLE, (780, 99): PAPER, (400, 100): PAPER,
    (20, 120): WHITE, (583, 300): WHITE, (584, 300): PAPER, (36, 136): BLUE, (567, 225): BLUE, (400, 226): WHITE,
    (36, 242): WARM, (75, 260): WARM, (76, 242): VEILED, (301, 301): VEILED, (302, 301): WHITE, (200, 302): WARM,
    (300, 331): WARM, (36, 348): BLUE, (567, 437): BLUE, (583, 437): WHITE, (583, 438): PAPER, (300, 457): PAPER, (249, 458): PAPER,
    (250, 458): SLATE, (549, 497): SLATE, (550, 497): PAPER, (400, 498): PAPER, (400, 579): PAPER, (400, 580): WHITE, (799, 599): WHITE,
    # The header's text starts at 20,20 in cells 12 wide: the dots of a shape are 2 by 2 from 1 right and 3 down. `H` has
    # a dot at each end of its top row and a bar in its fourth. The footer's `x` has nothing in its first two rows.
    # The header's text is white, and `Rattle`, in a `b`, is gold: its `R` is the twelfth character, at 152,20.
    (21, 23): WHITE, (22, 24): WHITE, (23, 23): PURPLE, (28, 24): PURPLE, (29, 23): WHITE, (30, 24): WHITE, (25, 29): WHITE,
    (25, 31): PURPLE, (20, 23): PURPLE, (21, 22): PURPLE, (21, 36): WHITE, (21, 37): PURPLE,
    (153, 23): GOLD, (159, 23): GOLD, (161, 23): PURPLE, (161, 25): GOLD,
    (251, 461): SLATE, (251, 465): BLACK, (259, 465): BLACK, (255, 465): SLATE, (255, 469): BLACK,
    # The first card's text is 532 wide, so 44 characters to a line. The first line starts with `A` and ends with
    # `painted`, which just fits, and the second starts with `by`: the third row of `b` is a dot, a gap and two dots.
    (37, 163): BLACK, (39, 163): BLUE, (41, 163): BLACK, (37, 139): BLUE, (41, 139): BLACK,
}
wrong = 0
for (x, y), color in WANT.items():
    found = tuple(pixels[(y * 800 + x) * 3 : (y * 800 + x) * 3 + 3])
    if any(abs(a - b) > 1 for a, b in zip(found, color)):
        wrong += 1
        print(f"the pixel at {x},{y} is {found}, not {color}")
sys.exit(f"{wrong} pixels are wrong") if wrong else print(f"the picture of the sample is as expected at {len(WANT)} pixels")
