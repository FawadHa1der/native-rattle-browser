#!/usr/bin/env python3
"""Runs the picture program on tests/picture/sample.html, borders.html and inline.html and checks the images that it writes.

Usage: picture_paints.py PICTURE_BINARY, such as bazel-bin/crates/picture/picture.

The colors below were worked out by hand from the pages' style sheets, not taken from the program. The script also
checks that the style sheet in the program's source is crates/style/ua.css, letter for letter.
"""
import pathlib, subprocess, sys

root = pathlib.Path(__file__).resolve().parent.parent
source = (root / "crates/picture/src/main.rt").read_text()
literal = source.split('const UA: &[u8] = b"', 1)[1].split('";\n', 1)[0]
if literal.replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\") != (root / "crates/style/ua.css").read_text():
    sys.exit("the style sheet in crates/picture/src/main.rt isn't crates/style/ua.css")



def picture(name):
    """The pixels of a page's picture: red, green and blue for each, row by row."""
    done = subprocess.run([sys.argv[1]], input=(root / "tests/picture" / name).read_bytes(), capture_output=True)
    head = b"P6\n800 600\n255\n"
    if done.returncode or not done.stdout.startswith(head) or len(done.stdout) != len(head) + 800 * 600 * 3:
        sys.exit(f"exit {done.returncode}, and {len(done.stdout)} bytes that start {done.stdout[:20]!r}")
    return done.stdout[len(head):]


PAPER, PURPLE, WHITE, BLUE, WARM, VEILED, SLATE, BLACK, GOLD = (
    (244, 239, 230), (102, 51, 153), (255, 255, 255), (70, 130, 180), (224, 122, 95), (168, 92, 71), (47, 79, 79), (0, 0, 0), (255, 215, 0))
# The body's background is the canvas's, so it covers the window. The body is 800 by 580 with 20 of padding. The header is at 20,20 and 760 by 80. `main` is at 20,120, and 70% of 760
# wide with 16 of padding, so 564 over all. Its cards are 532 wide at 36,136 and 36,242 and 36,348; the second is half
# as wide and holds the veil, a quarter black, at 76,242 and 226 by 60. `main` has no bottom padding, so its last card's
# margin of 16 leaves it and collapses with the footer's 20: `main` ends at 438, and the footer, 300 by 40 and centered,
# is at 250,458.
WANT = {
    (0, 0): PAPER, (19, 19): PAPER, (20, 20): PURPLE, (779, 99): PURPLE, (780, 99): PAPER, (400, 100): PAPER,
    (20, 120): WHITE, (583, 300): WHITE, (584, 300): PAPER, (36, 136): BLUE, (567, 225): BLUE, (400, 226): WHITE,
    (36, 242): WARM, (75, 260): WARM, (76, 242): VEILED, (301, 301): VEILED, (302, 301): WHITE, (200, 302): WARM,
    (300, 331): WARM, (36, 348): BLUE, (567, 437): BLUE, (583, 437): WHITE, (583, 438): PAPER, (300, 457): PAPER, (249, 458): PAPER,
    (250, 458): SLATE, (549, 497): SLATE, (550, 497): PAPER, (400, 498): PAPER, (400, 579): PAPER, (400, 580): PAPER, (799, 599): PAPER,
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
# borders.html: the body has 20 of padding, and its blocks are 760 wide at x 20. The card is at y 20: a border of 4 in
# the text's color, 12 of padding and a line of 20, so 52 high, and its text starts at 36,36. After its margin of 20
# the warning is at y 92: a border of 5, 16 on the left, and a line, so 30 high, with no background. The rule is at
# y 122: its top border has a width and no style, so there is none, and its bottom border of 2 is under 20 of height.
# The next block is at y 144, 228 wide and 46 high with borders of 2, 8, 14 and 20; its left border is half black.
# The last block has a `style` attribute, which wins over its class's rule: after a margin of 10 it is at y 200, 54
# wide and 14 high with a black border of 2 around teal.
INK, ORANGE, SAND, RED, GREEN, PURE_BLUE, SHADE, TEAL = (
    (38, 70, 83), (231, 111, 81), (233, 196, 106), (255, 0, 0), (0, 128, 0), (0, 0, 255), (122, 119, 115), (0, 128, 128))
BORDERS = {
    (19, 19): PAPER, (20, 20): INK, (23, 23): INK, (24, 24): WHITE, (400, 21): INK, (400, 67): WHITE, (400, 68): INK, (400, 71): INK,
    (400, 72): PAPER, (779, 40): INK, (775, 40): WHITE, (780, 40): PAPER, (21, 40): INK,
    (400, 91): PAPER, (400, 92): ORANGE, (400, 96): ORANGE, (700, 100): PAPER, (22, 100): SAND, (35, 100): SAND, (777, 100): ORANGE,
    (774, 100): PAPER, (400, 117): ORANGE, (400, 121): ORANGE, (22, 119): ORANGE,
    (400, 123): PAPER, (400, 141): PAPER, (400, 142): PURPLE, (400, 143): PURPLE, (779, 143): PURPLE,
    (100, 144): RED, (100, 145): RED, (100, 146): PAPER, (100, 160): PAPER, (244, 160): GREEN, (240, 160): GREEN, (239, 160): PAPER,
    (248, 160): PAPER, (100, 175): PAPER, (100, 176): PURE_BLUE, (100, 189): PURE_BLUE, (100, 190): PAPER, (30, 160): SHADE,
    (39, 160): SHADE, (40, 160): PAPER,
    (30, 199): PAPER, (21, 201): BLACK, (30, 205): TEAL, (71, 205): TEAL, (73, 205): BLACK, (74, 205): PAPER, (30, 213): BLACK,
    (30, 214): PAPER, (400, 205): PAPER,
}
# inline.html: the body has 20 of padding, and its blocks are 240 wide at x 20, with lines of 20 and characters of 12.
# The first line is at y 20: `two three` is 108 wide from 68, and the gold behind it is as high as the line. The next
# block is at y 60. Its `span` starts after `a box `, at 92, with a border of 2 and 6 of padding, and `that is split`
# ends at 256, where the line does: that box has no right border, and its top and bottom borders are outside the
# line, at 58 and 80. The rest of the `span` starts the next line with no left border: `over two lines` ends at 188,
# then 6 of padding and the right border. Its top border, at 78, is over the first box's bottom one, at 80. That
# block has three lines, so the last block is at y 140: its `i` has 12 of margin, so it starts at 80 and is 144 wide,
# with a border of 2 under the line, at 160.
INLINE = {
    (67, 21): PAPER, (68, 21): GOLD, (175, 39): GOLD, (176, 39): PAPER, (68, 40): PAPER, (100, 19): PAPER,
    (91, 70): PAPER, (92, 58): ORANGE, (93, 70): ORANGE, (94, 70): SAND, (255, 70): SAND, (256, 70): PAPER, (255, 58): ORANGE,
    (150, 57): PAPER, (255, 81): ORANGE, (200, 81): ORANGE, (200, 82): PAPER,
    (20, 78): ORANGE, (20, 90): SAND, (19, 90): PAPER, (193, 90): SAND, (194, 90): ORANGE, (195, 90): ORANGE, (196, 90): PAPER,
    (100, 101): ORANGE, (100, 102): PAPER,
    (79, 160): PAPER, (80, 160): TEAL, (223, 161): TEAL, (224, 160): PAPER, (100, 162): PAPER, (81, 141): PAPER,
    # The last block is at y 200, and its `span` has a block inside it. The part before the block starts after `aa `,
    # at 56, and ends with `bb` at 88, with no right border. Nothing is painted around the block, which is the line
    # at 220. The part after it is the line at 240: `cc`, 6 of padding and the right border, with no left border.
    (57, 210): ORANGE, (60, 210): SAND, (89, 210): PAPER, (57, 199): ORANGE, (57, 197): PAPER,
    (100, 230): PAPER, (57, 230): PAPER, (19, 250): PAPER, (20, 250): SAND, (45, 250): SAND, (50, 250): ORANGE, (52, 250): PAPER,
    (30, 261): ORANGE, (30, 262): PAPER, (30, 239): ORANGE,
}
wrong = 0
for name, want in (("sample.html", WANT), ("borders.html", BORDERS), ("inline.html", INLINE)):
    pixels = picture(name)
    for (x, y), color in want.items():
        found = tuple(pixels[(y * 800 + x) * 3 : (y * 800 + x) * 3 + 3])
        if any(abs(a - b) > 1 for a, b in zip(found, color)):
            wrong += 1
            print(f"{name}: the pixel at {x},{y} is {found}, not {color}")
sys.exit(f"{wrong} pixels are wrong") if wrong else print(
    f"the pictures are as expected at {len(WANT)} pixels of the sample, {len(BORDERS)} of the borders and {len(INLINE)} of the inline boxes")
