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
    ("tokenizer", "if c == 60 && (tag != 9 && closes(tag, rest)) {", "if c == 60 && closes(tag, rest) {", "plaintext can end"),
    ("tokenizer", "if c == 38 && tag <= 2 {", "if c == 38 {", "a reference is read inside style and script"),
    ("tokenizer", "if code >= 0xD800 && code <= 0xDFFF {", "if code >= 0xD800 && code < 0xDFFF {",
     "a numeric reference can give a surrogate"),
    ("tokenizer", "return (State::DoctypeOpen, tag, 0, 0, 7);", "return (State::DoctypeOpen, tag, 0, 0, 6);",
     "the `e` of doctype is read as the name"),
    ("tokenizer", "    if last == 59 {\n        return false;\n    }\n", "", "`&amp;=` in an attribute is no reference"),
    ("tokenizer", "found = (n, first, x, last, head(rest));", "found = (n, first, first, last, head(rest));",
     "a reference to two characters repeats its first"),
    ("tokenizer", "5, 65, 69, 108, 105, 103, 0, 198, 0, 6,", "5, 65, 69, 108, 105, 103, 0, 199, 0, 6,",
     "`&AElig` is the wrong letter", "src/entities.rt"),
    ("tree", "    if rule == 4 {\n        return k != 4;\n    }", "    if rule == 4 {\n        return false;\n    }",
     "an option closes one that isn't the innermost element"),
    ("tree", "k == 1 || k == 2 || k == 3 || k == 6 || k == 7 || k == 8", "k == 1 || k == 2 || k == 3 || k == 7 || k == 8",
     "a table stays inside a paragraph"),
    ("tree", "        if mode == 2 {\n            out.push(Event::EndTag);\n        }\n", "", "a void element is never closed"),
    ("tree", "    stack.truncate(kept);\n", "", "closed elements stay open"),
    ("tree", '    if spells(b"br", name) {\n        return true;\n    }\n', "", "br takes children"),
    ("tree", "            best = none;", "            best = i;", "a wall is taken for the element to close"),
    ("css", "a == 92 && b != 10", "a == 92", "a backslash before a newline is an escape"),
    ("css", "if d < 16 && count < 6 {", "if d < 16 {", "an escape takes more than six digits"),
    ("css", "if url == 3 && (solid(rest) != 34 && solid(rest) != 39) {", "if url == 3 {", "`url(\"x\")` is read as a bare URL"),
    ("css", "        return skipping(0, 3);", "        return skipping(0, 2);", "`<!--` leaves a dash behind"),
    ("css", "    if c == 37 {", "    if c == 36 {", "`$` ends a percentage"),
    ("css", "        after = c == 13;", "        after = false;", "CR LF gives two newlines"),
    ("sheet", "    if flat(stack.as_slice()) && c == 4 {\n        stack.push(11);", "    if c == 4 {\n        stack.push(11);",
     "a `{` inside brackets starts a rule's block"),
    ("sheet", "            if mode == 4 || trails(rest) {", "            if mode == 4 {", "whitespace before `;` stays in the value"),
    ("sheet", "        if is_bang(p) && important(rest) {", "        if is_bang(p) {", "any `!` makes a declaration important"),
    ("sheet", "    if c == 11 && declares(rest) {", "    if c == 11 {", "a name with no colon starts a declaration"),
    ("sheet", "        stack.truncate(n - 1);", "        stack.truncate(n);", "a closed bracket stays open"),
    ("dom", "        return (0, (parent, last));", "        return (last, (parent, last));",
     "a first child takes its parent's sibling as its own"),
    ("dom", "        return (parent, (parent, 0));", "        return (last, (parent, 0));", "an element that closed is forgotten"),
    ("selector", "    if k == 7 && letter(p) == 62 {\n        out.push(Part::Child);", "    if k == 7 && letter(p) == 62 {\n        out.push(Part::Descendant);",
     "`>` reaches every descendant"),
    ("selector", "if mode != 1 && mode != 99 {", "if mode > 1 && mode != 99 {", "a list can end in a comma"),
    ("selector", "return b == 4294967295 || is_space(b);", "return is_space(b);", "the last class of an element is missed"),
    ("selector", "    if comb == 3 {\n        return at(prev, link.0);", "    if comb == 3 {\n        return at(prev, link.1);",
     "`>` looks at the sibling"),
    ("selector", "seen.push(close);", "seen.push(false);", "only a parent counts as an ancestor"),
    ("selector", "return prefix(2, 4294967294, word, values);", "return within(2, 4294967294, word, values);", "`^=` finds the word anywhere"),
    ("selector", "head(beyond(marks, id - 1))", "head(beyond(marks, id))", "the element after the parent is asked"),
    ("selector", "            comb = 0;\n", "", "a selector after a comma keeps the one before it"),
    ("selector", "if sort(p) == 11 && pseudo(rest) == 0 {", "if sort(p) == 11 && pseudo(rest) == 3 {", "an unknown pseudo-class is let through"),
    ("cascade", "        return b.1 <= w;", "        return b.1 < w;", "of two rules that weigh the same, the first wins"),
    ("cascade", "    if b.0 < imp {\n        return true;", "    if b.0 < imp {\n        return b.1 <= w;", "`!important` loses to a heavier rule"),
    ("cascade", "        if s == 8 {\n            a = bump(a);", "        if s == 8 {\n            b = bump(b);", "an id weighs what a class does"),
    ("cascade", "        fresh = selector::sort(p) == 1;", "        fresh = false;", "only a rule's first selector counts"),
    ("cascade", "        if class(n) == 10 {\n            return 1;", "        if class(n) == 10 {\n            return 0;", "`!important` says nothing"),
    ("cascade", "    if depth != 0 {\n        return 0;\n    }\n", "", "the rules inside an at-rule are read as if they were outside"),
    ("cascade", "out.push(if head(other) && x < w { w } else { x });", "out.push(if head(other) { w } else { x });",
     "a lighter selector that matches replaces a heavier one"),
    ("style", "        return value(rest) != 0;", "        return true;", "a `display` that says nothing known hides the ones before it"),
    ("style", "    if a == 30 {\n        return parent;", "    if a == 30 {\n        return 3;", "`inherit` gives `inline`"),
    ("style", "    if a == 31 || a == 32 {", "    if a == 31 {", "`unset` gives the user agent's display"),
    ("style", "    head(since(out, id - 1))", "    head(since(out, id))", "`inherit` takes the display of the element after the parent"),
    ("style", "            return kind(n) == 10 || kind(n) == 11;", "            return true;", "`block block` is read as `block`"),
    ("style", "        if kind(n) == 11 {\n            dropping = false;", "        if kind(n) == 10 {\n            dropping = false;",
     "what follows a dropped declaration is dropped too"),
    ("values", "        return cap(wide * 256 / 3000);", "        return cap(wide * 64 / 1000);", "a point is a pixel"),
    ("values", "        if c.2 == 0 && closes(rest) {", "        if closes(rest) {", "a number without a unit is a length"),
    ("values", "                if places < 3 {\n                    places = places + 1;", "                if places < 2 {\n                    places = places + 1;",
     "every decimal after the second counts as a thousandth"),
    ("values", "        if u == 0 {\n            return (0, false, 0);\n        }\n", "", "an unknown unit is read as a Q"),
    ("values", "    if size == 0 {\n        return (k, false, size);\n    }\n", "", "zero can be negative"),
    ("values", "            return kind(n) == 21 || kind(n) == 22;", "            return true;", "`1px 2px` is read as `1px`"),
    ("style", "    if l.1 {\n        return g == 2;", "    if l.1 {\n        return g != 3;", "a width can be negative"),
    ("style", "    if l.0 == 1 {\n        return g != 3;", "    if l.0 == 1 {\n        return true;", "a padding can be `auto`"),
    ("style", "    if which <= 2 { (1, false, 0) } else { (2, false, 0) }", "    if which <= 1 { (1, false, 0) } else { (2, false, 0) }",
     "a height starts at zero"),
    ("style", "    first_length(lengths_from(out, id - 1))", "    first_length(lengths_from(out, id))", "`inherit` takes the length of the element after the parent"),
    ("style", "    if l.0 == 30 {\n        return parent;", "    if l.0 == 30 {\n        return initial(which);", "`inherit` gives the initial length"),
    ("style", "    if which == 4 {\n        return b\"margin-right\";", "    if which == 4 {\n        return b\"margin-left\";", "the right margin is the left one"),
    ("style", "        out.push((t, first_length(rights), first_length(bottoms), first_length(lefts)));",
     "        out.push((t, first_length(rights), first_length(bottoms), first_length(rights)));", "the left padding is the right one"),
    ("style", "    if l.0 == 31 || l.0 == 32 {\n        return initial(which);", "    if l.0 >= 31 {\n        return initial(which);",
     "`revert` forgets the user agent's length"),
    ("style", "    if u.0 >= 1 && u.0 <= 3 { u } else { initial(which) }", "    initial(which)", "the user agent's margins are ignored"),
    ("style", "    plain(which, u)\n}", "    plain(which, parent)\n}", "an element with no declaration takes its parent's length"),
    ("style", "    let theirs = ready(ua);", "    let theirs = keep(ua);", "the user agent's shorthands aren't read"),
    ("layout", "            return free(b, cw) / 2;", "            return free(b, cw);", "a centered block is pushed to the right"),
    ("layout", "        return cap(l.2 as u64 * cw as u64 / 6400);", "        return cap(l.2 as u64 * cw as u64 / 640);", "a percentage is ten times too much"),
    ("layout", "    if f.6 == 1 {\n        return plus(plus(f.5, f.7), f.8);\n    }\n    if keeps(f) {", "    if keeps(f) {", "a given height is ignored"),
    ("layout", "        return (bottom(f, pen), pen.1, pen.2, pen.3, f.9);", "        return (bottom(f, pen), pen.1, pen.2, pen.3, 0);",
     "a bottom margin takes no room"),
    ("layout", "    if p.0 == 3 || b.0 == 1 {\n        return ((3,", "    if b.0 == 1 {\n        return ((3,", "a block inside a hidden element is shown"),
    ("layout", "        plus(plus(width, part(b.4.3, p.3)), part(b.4.1, p.3)),", "        plus(width, part(b.4.3, p.3)),", "the right padding is left out of the width"),
    ("layout", "    ((sort, id, p.2, p.3, plus(inl(p), 1), 0, 0, 0, 0, 0, 0, 0), pen)", "    ((sort, id, 0, p.3, plus(inl(p), 1), 0, 0, 0, 0, 0, 0, 0), pen)",
     "a block inside an inline element starts at the viewport's edge"),
    ("values", "        return (1, narrow(v * 256 + 255));", "        return (1, narrow(v * 256));", "`#rrggbb` is transparent"),
    ("values", "        return (v / 256) * 17 * 16777216 + ((v / 16) % 16) * 17 * 65536 + (v % 16) * 17 * 256 + 255;",
     "        return (v / 256) * 16 * 16777216 + ((v / 16) % 16) * 16 * 65536 + (v % 16) * 16 * 256 + 255;", "`#fff` is not quite white"),
    ("values", "        if h == 16 {\n            ok = false;\n        }\n", "", "`#ggg` is a color"),
    ("values", "    if d.0 && ended(12, after_chars(rest)) {", "    if d.0 {", "`#fff red` is read as `#fff`"),
    ("values", "    if c >= 65 && c <= 70 {\n        return c - 55;", "    if c >= 65 && c <= 70 {\n        return c - 65;", "`A` is the digit zero"),
    ("style", "    if c.0 == 30 {\n        return parent;\n    }\n    0", "    if c.0 == 30 {\n        return parent;\n    }\n    parent",
     "every background is inherited"),
    ("style", "        return values::color(past(rest)).0 != 0;", "        return true;", "a background that isn't a color hides the one before it"),
    ("paint", "    (s * alpha + d * (255 - alpha) + 127) / 255", "    (s * alpha + d * (255 - alpha)) / 255", "a blend rounds down"),
    ("paint", "    let cx = px as u64 * 64 + 32;", "    let cx = px as u64 * 64;", "a pixel is tested at its left edge"),
    ("paint", "    if c % 256 == 0 {\n        return false;\n    }\n", "", "a transparent background is put on the list"),
    ("paint", "            color = over(f.4, color);", "            color = over(color, f.4);", "what is under is put over"),
    ("paint", "        out.push(low((c / 256) % 256));\n        out.push(low(c % 256));", "        out.push(low(c % 256));\n        out.push(low((c / 256) % 256));",
     "green and blue change places"),
    ("paint", "        if r.0 == id {\n            return r;", "        if r.0 >= id {\n            return r;", "a block takes a later block's rectangle"),
    ("shorthand", "    if n >= 2 { next(a) } else { a }", "    if n >= 3 { next(a) } else { a }", "two values give all four sides the first"),
    ("shorthand", "    if n == 4 { next(next(next(a))) } else { second(n, a) }", "    if n == 4 { next(next(next(a))) } else { a }",
     "with three values the left side takes the top's"),
    ("shorthand", "    if l.0 >= 30 {\n        return !many;\n    }", "    if l.0 >= 30 {\n        return true;\n    }", "`inherit` is taken beside another value"),
    ("shorthand", "    if n == 5 {\n        return;\n    }\n", "", "a fifth value is ignored"),
    ("shorthand", "    if heavy {\n        out.push(Node::Important);\n    }\n", "", "`!important` is lost"),
    ("shorthand", "    if l.1 {\n        return g == 2;\n    }", "    if l.1 {\n        return true;\n    }", "a negative padding is taken"),
    ("shorthand", "        if values::color(piece(a).as_slice()).0 != 0 {\n            one(b\"background-color\", a, weighty(value), out);\n        }",
     "        one(b\"background-color\", a, weighty(value), out);", "a background that isn't a color is written out"),
    ("shorthand", "        if kind(n) == 11 {\n            skipping = false;\n        }\n", "", "what follows a shorthand is left out"),
    ("style", "    keep(shorthand::expand(author).as_slice())", "    keep(author)", "shorthands aren't written out"),
    ("layout", "        return pen.1 as u64 + one(pen.2) + w as u64 > cells(width) as u64;", "        return pen.1 as u64 + w as u64 > cells(width) as u64;",
     "the space before a word isn't counted when a line is full"),
    ("layout", "        return (((pen.0, pen.1, pen.1 > 0, false, pen.4), (0, 0, 0, 0, 0)), false);", "        return (((pen.0, pen.1, true, false, pen.4), (0, 0, 0, 0, 0)), false);",
     "a space is set at the start of a line"),
    ("layout", "    let w = if pen.3 { 0 } else { bump(reach(rest, boxes, inl(p))) };", "    let w = if pen.3 { 0 } else { 1 };", "a word breaks in the middle"),
    ("layout", "            if depth == 0 {\n                return n;\n            }\n            depth -= 1;", "            if depth == 0 {\n                return n;\n            }",
     "a word ends at the end tag of an element with no box"),
    ("layout", "    let y = if pen.1 > 0 { plus(pen.0, LINE) } else { pen.0 };", "    let y = plus(pen.0, LINE);", "a block with no text gets a line"),
    ("layout", "    if a < b { b } else { a }", "    plus(a, b)", "margins add up where they should collapse"),
    ("layout", "        return (block(id, b, p, pen.0, 4), (pen.0, pen.1, pen.2, pen.3, margin));", "        return (block(id, b, p, plus(pen.0, margin), 1), (plus(pen.0, margin), pen.1, pen.2, pen.3, 0));",
     "a child's top margin stays inside its parent"),
    ("layout", "    (pen.0, pen.1, pen.2, pen.3, most(pen.4, f.9))\n}", "    (pen.0, pen.1, pen.2, pen.3, f.9)\n}", "a last child's bottom margin is lost"),
    ("layout", "        if f.6 == 1 && f.7 > 0 {\n            return false;\n        }\n", "", "a block with a height lets its margins collapse through it"),
    ("layout", "    f.0 == 6 || f.8 > 0", "    f.8 > 0", "a flow-root's children's margins leave it"),
    ("layout", "        relay(stack, view, c.1.0, c.1.1);\n", "", "a parent doesn't learn its top from its first child"),
    ("layout", "        relay(stack, view, w.1, plus(pen.0, pen.4));\n", "", "a block doesn't learn its top from its text"),
    ("layout", "    (plus(pen.0, pen.4), pen.1, pen.2, pen.3, 0)\n}", "    (pen.0, pen.1, pen.2, pen.3, 0)\n}", "text starts above the margin before it"),
    ("layout", "    if blocky(p) { flush(pen) } else { pen }", "    pen", "a block's last line has no height"),
    ("layout", "    if p.0 == 3 {\n        return ((pen, (0, 0, 0, 0, 0)), false);\n    }\n", "", "text inside `display: none` is set"),
    ("layout", "    ((sort, id, p.2, p.3, plus(inl(p), 1), 0, 0, 0, 0, 0, 0, 0), pen)\n}", "    ((sort, id, p.2, p.3, 1, 0, 0, 0, 0, 0, 0, 0), pen)\n}",
     "nested elements with no box count as one"),
    ("glyphs", "    halve(bits, 34 - (gy * 5 + gx)) % 2 == 1", "    halve(bits, 34 - (gy * 5 + 4 - gx)) % 2 == 1", "every shape is mirrored"),
    ("glyphs", "        return 15621226033;", "        return 15621226032;", "a character loses a dot"),
    ("glyphs", "    if gx >= 5 || gy >= 7 {\n        return false;\n    }\n", "    if gx >= 5 {\n        return false;\n    }\n", "a shape goes on below its seven rows"),
    ("paint", "    let top = m.1 as u64 + 3;", "    let top = m.1 as u64;", "a character sits at the top of its cell"),
    ("paint", "    is_text(e) && r.0 == 0 && r.3 > 0", "    is_text(e) && r.0 == 0", "a character that wasn't set is drawn at the corner"),
    ("paint", "        if m.1 <= py && (py as u64) < m.1 as u64 + 20 {", "        if m.1 <= py && (py as u64) < m.1 as u64 + 10 {", "a character's lower half isn't drawn"),
    ("paint", "            color = over(m.3, color);", "            color = over(color, m.3);", "the picture is put over the text"),
    ("paint", "        tints = rest_of(tints);\n", "", "every character has the first event's color"),
    ("style", "    if c.0 == 31 {\n        return 255;\n    }\n    parent", "    parent", "`color: initial` takes the parent's color"),
    ("style", "        return hue(stated(author, first_best(ours).2), parent);\n    }\n    parent", "        return hue(stated(author, first_best(ours).2), parent);\n    }\n    255",
     "text is black whatever its element's color"),
    ("style", "    if names(b\"background-color\", rest) || names(b\"color\", rest) {", "    if names(b\"background-color\", rest) {",
     "a `color` that isn't a color hides the one before it"),
    ("paint", "        places = later(places);\n        left = rest;", "        left = rest;", "every character gets the first cell"),
]


def passes(crate):
    done = subprocess.run([bazel, "run", f"//crates/{crate}:{crate}.dev"], cwd=root, capture_output=True, text=True)
    text = done.stdout + done.stderr
    if "passes its trial" in text:
        return True
    if "goal" not in text and "the two types first differ" not in text:
        sys.exit(f"{crate}: refused, but not for an open goal\n{text[-2000:]}")
    return False


for crate in sorted({bug[0] for bug in BUGS}):
    if not passes(crate):
        sys.exit(f"{crate} is refused without a bug")
missed = 0
for crate, right, wrong, what, *where in BUGS:
    path = root / "crates" / crate / (where[0] if where else "src/lib.rt")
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
