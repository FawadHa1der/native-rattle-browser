#!/usr/bin/env python3
"""Plants one bug at a time in the code and checks that Rattle refuses each.

Usage: planted_bugs.py [BAZEL]. A proof that still passed would mean that a contract says too little.
It edits the source files and puts each back, so commit first.
"""
import pathlib, subprocess, sys

bazel = sys.argv[1] if len(sys.argv) > 1 else "bazel"
root = pathlib.Path(__file__).resolve().parent.parent
BUGS = [
    ("ascii", "c >= b'A' && c <= b'Z'", "c >= b'A' && c < b'Z'", "Z is no capital"),
    ("ascii", "is_upper(c) || is_lower(c)", "is_upper(c)", "only capitals are letters"),
    ("utf8", "return (13, 2, 0x80, 0x9F);", "return (13, 2, 0x80, 0xBF);", "surrogates are accepted"),
    ("utf8", "b <= 0xC1 || b >= 0xF5", "b < 0xC0 || b >= 0xF5", "overlong pairs are accepted"),
    ("utf8", "text.push(REPLACEMENT);\n        return lead(b, text);", "text.push(REPLACEMENT);\n        return (0, 0, 0x80, 0xBF);",
     "the byte after a broken character is lost, so it could hide a `<`"),
    ("utf8", "if state.1 != 0 {", "if state.1 > 1 {", "a character cut off at the end is dropped"),
    ("markup", "} else if c == b'\"' {", "} else if c == b'\\'' {", "a quote can end an attribute"),
    ("origin", " && *p == *q", "", "ports are ignored"),
    ("origin", "=> *x == *y,", "=> true,", "every opaque origin is the same"),
    ("input", "after = c == 13;", "after = false;", "CR LF counts twice"),
    ("tokenizer", "Event::Name(lower(c))", "Event::Name(c)", "tag names keep capitals"),
    ("tokenizer", "State::DoubleQuoted => return double_quoted(c, events)", "State::DoubleQuoted => return unquoted(c, events)",
     "`>` ends a quoted value"),
    ("tokenizer", "State::CommentLessBangDashes => return comment_end(c, events)",
     "State::CommentLessBangDashes => return comment(c, events)", "`<!-- <!-->` stays open"),
]


def passes(crate):
    done = subprocess.run([bazel, "run", f"//crates/{crate}:{crate}.dev"], cwd=root, capture_output=True, text=True)
    text = done.stdout + done.stderr
    if "passes its trial" in text:
        return True
    if "goal" not in text:
        sys.exit(f"{crate}: refused, but not for an open goal\n{text[-2000:]}")
    return False


for crate in sorted({bug[0] for bug in BUGS}):
    if not passes(crate):
        sys.exit(f"{crate} is refused without a bug")
missed = 0
for crate, right, wrong, what in BUGS:
    path = root / "crates" / crate / "src/lib.rt"
    source = path.read_text()
    if source.count(right) != 1:
        sys.exit(f"{crate}: {right!r} is there {source.count(right)} times")
    try:
        path.write_text(source.replace(right, wrong))
        accepted = passes(crate)
    finally:
        path.write_text(source)
    missed += accepted
    print(f"{'MISSED ' if accepted else 'refused'}  {crate}: {what}", flush=True)
sys.exit(f"{missed} bugs were accepted" if missed else 0)
