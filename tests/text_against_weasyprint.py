#!/usr/bin/env python3
"""Checks how specs/ of layout sets text in lines, against WeasyPrint's layout with a font made to measure.

Usage: text_against_weasyprint.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with weasyprint and fonttools installed.

The spec sets every character three quarters of its font size wide, in a cell five quarters high whose baseline is
one font size below its top. So the script makes a font with those measures, and WeasyPrint, whose line breaking is
Pango's, lays the page out with it and a line height of 1.25. Each case is a tree of `div`, `span` and `b` elements
with words of letters and digits between spaces, tabs and line breaks, and a style sheet of widths, paddings and
margins for the blocks and font sizes for every element, so that lines mix sizes on one baseline. The sizes aren't
keywords: WeasyPrint's table for them isn't the browsers', which layout_against_chromium.py checks. Every character that
is set must be at the same place in both, to a tenth of a pixel and 0.03px for each element, and every block must
have the same box.

The cases stay inside what the spec says it covers: nothing but letters and digits in a word, as Pango also breaks
lines after a hyphen and the like, no element with `display: none` in the middle of a word,
no styles but `font-size` on `span` and `b`, and no `span` or `b` without a word in it: WeasyPrint gives an empty one a line of
its own, which CSS 2.1, section 9.4.2, says has no height.

The trees have `br` elements too, after text, between words, at the start of a block and two in a row.

The sheets also set `text-align` to `left`, `right`, `center`, `start` and `end`, to the keywords that every
property takes and to values that it doesn't take, on blocks and on their ancestors, from which it is inherited.

Run against Chromium, the sheets set `line-height` too: see text_against_chromium.py.

Run as text_against_chromium.py, the other side is Chromium with the same font: see that file.
"""
import ast, base64, json, os, pathlib, random, re, subprocess, sys, tempfile
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 200
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
# text_against_chromium.py runs this file with Chromium's layout on the other side.
chromium = pathlib.Path(sys.argv[0]).name == "text_against_chromium.py"
if not chromium:
    import weasyprint
    from weasyprint.text.fonts import FontConfiguration
random.seed(1893 if chromium else 1889)
VIEW = 800
LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def font(path):
    """A font with a box for each letter and digit, each 768 of 1024 units wide, as a space is.

    With 1024 units to the em, three quarters of a font size is exact in binary, and Chromium adds no rounding of its own."""
    pen = TTGlyphPen(None)
    for point in ((100, 0), (100, 700), (650, 700), (650, 0)):
        (pen.moveTo if point == (100, 0) else pen.lineTo)(point)
    pen.closePath()
    box, empty = pen.glyph(), TTGlyphPen(None).glyph()
    names = [".notdef", "space"] + [f"c{ord(c)}" for c in LETTERS]
    builder = FontBuilder(1024, isTTF=True)
    builder.setupGlyphOrder(names)
    builder.setupCharacterMap({32: "space", **{ord(c): f"c{ord(c)}" for c in LETTERS}})
    builder.setupGlyf({name: empty if name == "space" else box for name in names})
    builder.setupHorizontalMetrics({name: (768, 0 if name == "space" else 100) for name in names})
    builder.setupHorizontalHeader(ascent=1024, descent=-256)
    builder.setupNameTable({"familyName": "Measure", "styleName": "Regular"})
    builder.setupOS2(sTypoAscender=1024, sTypoDescender=-256, usWinAscent=1024, usWinDescent=256)
    builder.setupPost()
    builder.save(path)


def words():
    gap = lambda: random.choice([" ", " ", " ", "  ", "\n", "\t ", " \n  "])
    text = gap().join("".join(random.choice(LETTERS) for _ in range(random.choice([1, 2, 3, 3, 4, 5, 6, 8, 12, 30])))
                      for _ in range(random.randint(1, 8)))
    return random.choice(["", "", gap()]) + text + random.choice(["", "", gap()])


def tree(counter, depth=0, inline=False):
    """An element as (name, attributes, children), where a child is an element or a string of text."""
    counter[0] += 1
    name = random.choice(["span", "b"]) if inline else "div"
    attributes = {"data-n": str(counter[0])}
    if not inline and random.random() < 0.5:
        attributes["class"] = random.choice(["x", "y", "z", "x y"])
    children = []
    for _ in range(random.randint(0 if depth else 1, 4 if depth < 3 else 2)):
        kind = random.random()
        if random.random() < 0.12:
            # A line break, and sometimes two, which leave an empty line.
            children += [("br", {"data-n": "0"}, [])] * random.choice([1, 1, 1, 2])
        if kind < 0.5:
            children.append(words())
        elif kind < 0.75 and depth < 4:
            children.append(tree(counter, depth + 1, True))
            if children[:-1] and isinstance(children[-2], str) and children[-2].strip() and random.random() < 0.4:
                # A word right before an element that starts with a space: the element starts on the word's line
                # even when its own first word goes to the next.
                children[-2] = children[-2].rstrip()
                children[-1][2].insert(0, " ")
        elif kind < 0.93 and depth < 3 and not inline:
            children.append(tree(counter, depth + 1))
        elif chromium and random.random() < 0.5:
            # Something that gives nothing, inside a word or next to one, which it doesn't split.
            children.append((random.choice(["div", "span"]), {"class": "hid", "data-n": "0"},
                             random.choice([[], ["hidden words"], [("span", {"data-n": "0"}, ["more"]), " hidden"]])))
        elif not inline:
            # Something that gives nothing, with spaces around it so that it isn't inside a word.
            children += [" ", ("div", {"class": "hid", "data-n": "0"}, ["hidden words"]), "\n"]
    if chromium and inline and random.random() < 0.15:
        # An element with no text of its own, or with none at all: its line still reaches as far as it asks.
        pass
    elif inline or (not chromium and not children):
        # WeasyPrint doesn't let the margins of an empty block collapse with each other before text, so with it no
        # block is empty.
        children.insert(random.randint(0, len(children)), words())
    return (name, attributes, children)


def length():
    return random.choice(["30px", "60px", "100px", "150px", "200px", "333px", "500px", "10%", "25%", "50%", "80%", "7em", "auto"])


def sheet(aligned, spaced, edged=False):
    out = ".hid { display: none }\n"
    if random.random() < 0.08:
        out += "br { display: none }\n"
    for _ in range(random.randint(0, 4)):
        selector = random.choice(["div", "div div", ".x", ".y", ".z", "div > div", "div.x", "div + div"])
        name = random.choice(["width", "width", "padding-left", "padding", "margin-left", "margin", "margin", "margin-top", "margin-bottom",
                              "height"])
        above = random.choice(["0", "6px", "10px", "25px", "1em", "4%"])
        value = {"margin": random.choice([f"0 {length()}", above, f"{above} 0 10px"]), "margin-top": above, "margin-bottom": above, "height": random.choice(["10px", "50px", "auto"]),
                 "padding": random.choice(["5px", "3px 20px", "0 10% 8px"]), "padding-left": random.choice(["5px", "40px", "10%"])
                 }.get(name, length())
        out += f"{selector} {{ {name}: {value} }}\n"
    for _ in range(random.randint(0, 3)):
        selector = random.choice(["div", "span", "b", "b", "span span", ".x", ".y", "div div", "span b", "div > span"])
        # Chromium puts a baseline on a whole pixel and rounds a font's ascent and advances in its own way, so with it
        # the sizes are multiples of 4px, where lines and characters are whole pixels and nothing is rounded. Its
        # other sizes are checked in layout_against_chromium.py.
        sizes = (["8px", "12px", "20px", "24px", "32px", "16px", "x-large", "xx-large", "medium", "28px", "40px"]
                 if chromium else ["8px", "12px", "20px", "24px", "32px", "150%", "75%", "0.5em", "2em", "1.2em", "13px", "16px"])
        out += f"{selector} {{ font-size: {random.choice(sizes)} }}\n"
    for _ in range(random.randint(1, 3) if edged else 0):
        # Margins, borders and paddings at the left and right of elements with no box, which take room on their
        # lines. Not a negative margin, which the spec takes as none.
        selector = random.choice(["span", "span", "b", "b", "span span", "span b", "div > span", "b span", "div > b", "b b"])
        size = random.choice(["2px", "5px", "10px", "24px", "40px", "70px", "5%", "20%", "1em", "0.5em", "0"])
        name = random.choice(["padding-left", "padding-right", "margin-left", "margin-right", "padding", "margin", "border-left", "border-right",
                              "border", "border-left-width"])
        line = random.choice(["4px solid", "1px dotted", "thick double", "none", "6px none", "solid", "10px solid red"])
        value = {"padding": random.choice([size, f"3px {size}", f"0 {size} 2px 0", f"1px 0 0 {size}"]),
                 "margin": random.choice([size, f"0 {size}", "0 auto", f"auto {size}"]),
                 "border-left": line, "border-right": line, "border": line, "border-left-width": "8px"}.get(name, size)
        out += f"{selector} {{ {name}: {value} }}\n"
    for _ in range(random.randint(0, 3) if aligned else 0):
        # Not `justify`, which the spec sets as `left`. WeasyPrint drops a declaration with `unset`, so only Chromium
        # is given that.
        selector = random.choice(["div", "div", ".x", ".y", ".z", "div div", "div > div", "span", "div + div", "div.x", "div:first-child"])
        value = random.choice(["right", "right", "center", "center", "left", "start", "end", "inherit", "initial", "unset", "bogus", "RIGHT",
                               "center !important"])
        out += f"{selector} {{ text-align: {value if chromium else value.replace('unset', 'inherit')} }}\n"
    for _ in range(random.randint(0, 3) if chromium else 0):
        # Line heights are for Chromium only: it sets the space above a line's text in whole pixels, and WeasyPrint
        # doesn't. The numbers are ones that a floating-point number holds exactly, or whose lines are nowhere near a
        # whole pixel at these font sizes, since Chromium multiplies in floating point. No length is in rem: the spec is
        # given the page's first `div` as its root, and Chromium's root is the `html` element.
        selector = random.choice(["div", "div", ".x", ".y", ".z", "div div", "div > div", "span", "span", "b", "span b", "div > span", "div + div"])
        value = random.choice(["normal", "1", "1.5", "1.5", "2", "2", "0.5", "1.25", "0.75", "3", "1.33", "1.19", "1.07", "1.21", "1.41", "0.93",
                               "20px", "30px", "30px", "17px", "10px", "23.5px", "50px", "150%", "110%", "80%", "200%", "1.5em", "1.07em", "3em",
                               "12pt", "inherit", "initial", "unset", "bogus", "-1", "-5px", "auto", "none", "0", "1.5 !important", "NORMAL",
                               "40px !important"])
        out += f"{selector} {{ line-height: {value} }}\n"
    for _ in range(random.randint(1, 3) if spaced else 0):
        selector = random.choice(["div", "div", "span", "span", "b", "b", ".x", ".y", "div div", "span b", "div > span", "div + div", "span span"])
        value = random.choice(["nowrap", "nowrap", "pre", "pre", "pre-wrap", "pre-wrap", "pre-line", "pre-line", "normal", "normal", "inherit",
                               "inherit", "initial", "unset", "unset", "bogus", "pre !important", "PRE-WRAP", "nowrap !important"])
        out += f"{selector} {{ white-space: {value} }}\n"
    if spaced and random.random() < 0.4:
        # One value for blocks and another inside them, so that a line has text of both, in a block narrow enough
        # for its lines to wrap.
        kinds = ["normal", "nowrap", "pre", "pre-wrap", "pre-line"]
        out += f"div {{ white-space: {random.choice(kinds)} }}\n"
        out += f"span {{ white-space: {random.choice(kinds)} }}\n"
        out += f"b {{ white-space: {random.choice(kinds + ['inherit', 'inherit', 'unset'])} }}\n"
        if random.random() < 0.7:
            out += f"div {{ width: {random.choice([40, 60, 80, 100, 130, 160])}px }}\n"
        if random.random() < 0.3:
            # A value that isn't one, which leaves the rule before it standing.
            out += f"{random.choice(['div', 'span', 'b'])} {{ white-space: {random.choice(['bogus', 'pre wrap', '1', 'no-wrap'])} }}\n"
    if chromium and random.random() < 0.4:
        # A line height, and another that takes its place, goes back to it or is no line height at all.
        selector = random.choice(["div", "span", "div div", ".x", "b"])
        out += f"{selector} {{ line-height: {random.choice(['2', '30px', '150%', '1.5em', '0.75', '2.5em'])} }}\n"
        out += (f"{random.choice([selector, selector, selector + ' span', selector + ' b', 'div div', 'span'])} "
                f"{{ line-height: {random.choice(['bogus', '-1', '-5px', 'auto', 'initial', 'initial', 'inherit', 'unset', '1.5em', '2em', 'normal', '0.5em'])} }}\n")
    if aligned and random.random() < 0.3:
        # An alignment for every block, and inner blocks that take their parent's or go back to the start.
        out += f"div {{ text-align: {random.choice(['right', 'center', 'end'])} }}\n"
        out += (f"{random.choice(['div div', 'div > div', 'div div div', '.x', '.y'])} "
                f"{{ text-align: {random.choice(['inherit', 'initial', 'unset' if chromium else 'inherit', 'initial', 'left'])} }}\n")
    return out


def html(node):
    if isinstance(node, str):
        return node
    name, attributes, children = node
    if name == "br":
        return "<br>"
    return f"<{name}{''.join(f' {key}={value!r}' for key, value in attributes.items())}>{''.join(map(html, children))}</{name}>".replace("'", '"')


def flatten(node, out, ids):
    """The tree's events, and for each element's id, which is its start's index and one, its `data-n`."""
    if isinstance(node, str):
        out += [f"Text {ord(c)}" for c in node]
        return
    name, attributes, children = node
    ids[len(out) + 1] = int(attributes["data-n"])
    out += ["StartTag"] + [f"Name {ord(c)}" for c in name]
    for key, value in attributes.items():
        out += ["Attribute"] + [f"Letter {ord(c)}" for c in key] + [f"Value {ord(c)}" for c in value]
    out.append("TagDone")
    for child in children:
        flatten(child, out, ids)
    out.append("EndTag")


def browsed(cases, face):
    """Chromium's boxes of the blocks by `data-n`, and the place of each character that isn't a space, for each case."""
    data = base64.b64encode(face.read_bytes()).decode()
    pages = [f"<!DOCTYPE html><html><head><style>@font-face {{ font-family: Measure; src: url(data:font/ttf;base64,{data}) }}\n"
             f"html, body {{ margin: 0; padding: 0; font: 16px/1.25 Measure }}\n{css}</style></head><body>{html(node)}</body></html>"
             for node, css in cases]
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder, "cases.json")
        path.write_text(json.dumps(pages))
        done = subprocess.run(["node", pathlib.Path(__file__).resolve().parent / "chromium_text.js", path], capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stderr[-3000:])
    return [({int(key): tuple(box) for key, box in found["boxes"].items() if int(key)}, [tuple(place) for place in found["places"]])
            for found in json.loads(done.stdout)]


def expected(node, css, face):
    """WeasyPrint's boxes of the blocks by `data-n`, and the place of each character that isn't a space, in order."""
    fonts = FontConfiguration()
    page = weasyprint.HTML(string=f"<html><body>{html(node)}</body></html>").render(font_config=fonts, stylesheets=[weasyprint.CSS(
        font_config=fonts,
        string=f"@font-face {{ font-family: Measure; src: url(file://{face}) }}\n@page {{ size: {VIEW}px 1000000px; margin: 0 }}\n"
               f"html, body {{ margin: 0; padding: 0; font: 16px/1.25 Measure }}\n" + css)]).pages[0]
    blocks, places = {}, []

    def walk(box, top):
        kind = type(box).__name__
        element = getattr(box, "element", None)
        if kind == "BlockBox" and element is not None and element.get("data-n") and int(element.get("data-n")) not in blocks:
            blocks[int(element.get("data-n"))] = (box.border_box_x(), box.border_box_y(), box.border_width(), box.border_height())
        if kind == "TextBox":
            wide = 0.75 * box.style["font_size"]
            places.extend((char, box.position_x + wide * index, box.position_y) for index, char in enumerate(box.text) if char != " ")
        for child in getattr(box, "children", []):
            walk(child, top)

    walk(page._page_box, 0)
    blocks.pop(0, None)
    return blocks, places


# WeasyPrint counts a space before a `br` in its line's width, which browsers don't, so with it a page with a `br`
# has no `text-align`.
def untabbed(node):
    """The element with more spaces that some values keep, and with tabs, which go to tab stops where they are kept."""
    if isinstance(node, str):
        if random.random() < 0.12:
            # Nothing but spaces.
            return random.choice([" ", " ", "  ", "\n", " \n", "\n ", "   ", "\t", "\t", " \t", "\t\t", "\t "])
        return "".join("\t" if c == " " and random.random() < 0.2 else c for c in node)
    return (node[0], node[1], [untabbed(child) for child in node[2]])


def calm(node, ends):
    """The element with no line break in the spaces that start a text, where the text before ends with a space.

    After a space that is kept, Chromium drops a space that collapses when a line break that collapses follows it,
    and the spec keeps it: see the README. `ends` holds whether the text so far ends with a space.
    """
    children = []
    for child in node[2]:
        if isinstance(child, str):
            lead = len(child) - len(child.lstrip())
            if ends[0] and "\n" in child[:lead]:
                child = child[:lead].replace("\n", " ") + child[lead:]
            if child:
                ends[0] = child[-1].isspace()
            children.append(child)
        else:
            children.append(calm(child, ends))
    return (node[0], node[1], children)


def unsplit(node):
    """The element with no space right after an element that gives nothing, where a space comes right before it.

    Where such an element splits kept spaces at the end of a line that is too long, Chromium doesn't count them
    when it centers the line, and the spec does: see the README.
    """
    children = []
    for child in node[2]:
        child = child if isinstance(child, str) else unsplit(child)
        if (isinstance(child, str) and len(children) > 1 and not isinstance(children[-1], str)
                and "hid" in children[-1][1].get("class", "") and isinstance(children[-2], str) and children[-2][-1:].isspace()):
            child = child.lstrip()
        if child != "":
            children.append(child)
    return (node[0], node[1], children)


def unled(node):
    """The element with no space at the start of an element that has no box.

    Where text that can't wrap is too long for its line, and an element whose first space lets a line break comes
    next, Chromium starts the element on the next line, and the spec on this one: see the README.
    """
    children = [child if isinstance(child, str) else unled(child) for child in node[2]]
    if node[0] != "div":
        while children and isinstance(children[0], str) and not children[0].strip():
            children.pop(0)
        if children and isinstance(children[0], str):
            children[0] = children[0].lstrip()
    return (node[0], node[1], children)


def mixed(node):
    """Whether spaces that may be kept come in more than one run with no character between: a tab beside a space, or
    spaces with a tag between them.

    Where such runs end a line that a break ends, in an element with `pre-wrap`, and are too long for the line,
    Chromium lets all of them hang, and the spec counts them up to the line's width, which shows where the line is
    set right or in the middle: see the README.
    """
    pieces = []

    def walk(node):
        for child in node[2]:
            if isinstance(child, str):
                pieces.append(child)
            else:
                pieces.append("<")
                walk(child)
                pieces.append("<")
    walk(node)
    return bool(re.search(r"\t[< \n]*[ \n]|[ \n][< \n]*\t|[ \t\n]<+[< ]*[ \t\n]", "".join(pieces)))


inputs = []
for _ in range(count):
    node = tree([0])
    # Half of Chromium's pages set `white-space`, and have tabs, which go to tab stops where they are kept.
    spaced = chromium and random.random() < 0.5
    node = calm(unsplit(untabbed(node)), [False]) if spaced else node
    # Half of Chromium's pages give the elements with no box margins, borders and paddings at their sides.
    css = sheet(chromium or "<br>" not in html(node), spaced, chromium and random.random() < 0.5)
    if re.search("pre-wrap", css, re.I) and mixed(node):
        css = "".join(line + "\n" for line in css.splitlines() if "text-align" not in line)
    if re.search(r"white-space: (nowrap|pre)\b(?!-)", css, re.I):
        node = unled(node)
    inputs.append((node, css))


def path_page(pick):
    """A small page for the rules on tags between words: a word, some start and end tags, and a word after a space.

    The block holds five characters, so the second word fits only if a line may break between the two. The elements
    set `white-space`, some are bigger than the line, and some give nothing. No element has `pre-wrap`: see the README.
    """
    kinds = ["w", "n", "p", "l"]
    number = [1]
    first = pick.choice(["aaaa", "aaaa", "aa aa", "aaaa ", " aaaa", "aa ", "a "])

    def span():
        number[0] += 1
        # After a space, which line a bigger element starts on depends on more than the spec has: see the README.
        return ("span", {"data-n": str(number[0]), "class": pick.choice(kinds) + pick.choice(["", "", "" if first[-1] == " " else " big"])}, [])

    root = ("div", {"data-n": "1", "class": pick.choice(kinds)}, [])
    open_ = [root]
    for _ in range(pick.randint(0, 2)):
        open_[-1][2].append(span())
        open_.append(open_[-1][2][-1])
    open_[-1][2].append(first)
    for _ in range(pick.randint(0, 4)):
        step = pick.random()
        if step < 0.4 and len(open_) > 1:
            open_.pop()
        elif step < 0.8:
            open_[-1][2].append(span())
            open_.append(open_[-1][2][-1])
        else:
            open_[-1][2].append(("span", {"class": "hid", "data-n": "0"}, pick.choice([[], ["x"], [("span", {"data-n": "0"}, ["y"]), "z"]])))
    # The last three are words with a space inside: where that space doesn't wrap, they are measured as one.
    open_[-1][2].append(pick.choice([" bbbb", " bbbb", " bbbb", "bbbb", "  bbbb", " bb cc", "\nbbbb", "b c", "b  c", "bb c"]))
    if pick.random() < 0.3:
        root[2].append(pick.choice([" cc", "cc", " "]))
    return (root, "div { width: 60px; line-height: 20px }\n.hid { display: none }\n.big { font-size: 32px }\n"
                  ".w { white-space: normal }\n.n { white-space: nowrap }\n.p { white-space: pre }\n.l { white-space: pre-line }\n")


def reach_page(pick):
    """A small page for the line that a bigger element counts on: the element has nothing in it, or a space, a line
    break or a word, after a word and a space or at the start of its block."""
    number = [1]

    def big(inside):
        number[0] += 1
        return ("span", {"data-n": str(number[0]), "class": pick.choice(["big", "big", "huge", "big k"])}, inside)

    def inside(depth):
        kind = pick.randint(0, 7 if depth < 2 else 5)
        if kind > 5:
            return [big(inside(depth + 1))] + (["x"] if kind == 7 else [])
        return ([[], [" "], ["\n"], ["x"], [" x"], [("br", {"data-n": "0"}, [])]])[kind]

    children = [pick.choice(["aaa ", "aaa ", "aaa", "", " "]), big(inside(0)),
                pick.choice(["", "bbb", " bbb", " ", "bbbbb"])]
    if pick.random() < 0.3:
        children += [("br", {"data-n": "0"}, []), pick.choice(["c", ""])]
    root = ("div", {"data-n": "1", "class": pick.choice(["w", "w", "k", "l"])}, [child for child in children if child != ""])
    return (root, "div { width: 60px; line-height: 20px }\n.big { font-size: 32px }\n.huge { font-size: 40px }\n"
                  ".w { white-space: normal }\n.k { white-space: pre-wrap }\n.l { white-space: pre-line }\n")


def edge_page(pick):
    """A small page for the edges of elements with no box: words, spaces and line breaks in a block that holds ten
    characters, with elements that have a margin, a border or a padding at a side, some with nothing in them."""
    number = [1]
    texts = ["a", "aa", "aaaa", "aaaaaaaa", "aaaaaaaaa", "aaaaaaaaaa", "aaaaaaaaaaaa", " ", " ", "  ", "aa ", " aa", " a", "a ", "aaaa aaaaa",
             "aaaaaaaaa ", " aaaaaaaaaa"]

    def inside(depth):
        children = []
        for _ in range(pick.choice([0, 1, 1, 2, 2, 3]) if depth else pick.randint(2, 5)):
            kind = pick.random()
            if kind < 0.5:
                children.append(pick.choice(texts))
            elif kind < 0.88 and depth < 3:
                number[0] += 1
                classes = pick.sample(["pl", "pr", "ml", "mr", "bl", "br", "pp", "pl2", "pr2"], pick.choice([0, 1, 1, 1, 2]))
                classes += pick.choice([[], [], [], [], ["lh"], ["big"]])
                children.append(("span", {"data-n": str(number[0]), "class": " ".join(classes)}, inside(depth + 1)))
            elif kind < 0.95:
                children.append(("br", {"data-n": "0"}, []))
            else:
                children.append(("span", {"class": "hid", "data-n": "0"}, pick.choice([[], ["x"]])))
        return children

    root = ("div", {"data-n": "1", "class": pick.choice(["w", "w", "w", "w", "l", "k", "n", "p"]) + pick.choice(["", "", " r", " c"])},
            inside(0))
    return (root, "div { width: 120px; line-height: 20px }\n.hid { display: none }\n.big { font-size: 32px }\n.lh { line-height: 40px }\n"
                  ".w { white-space: normal }\n.n { white-space: nowrap }\n.p { white-space: pre }\n.l { white-space: pre-line }\n"
                  ".k { white-space: pre-wrap }\n.r { text-align: right }\n.c { text-align: center }\n"
                  ".pl { padding-left: 10px }\n.pr { padding-right: 10px }\n.ml { margin-left: 10px }\n.mr { margin-right: 10px }\n"
                  ".bl { border-left: 4px solid }\n.br { border-right: 4px solid }\n.pp { padding-left: 10% }\n"
                  ".pl2 { padding-left: 20px }\n.pr2 { padding-right: 20px }\n")


if chromium:
    # Every fourth page of Chromium's is a small one of the first kind, and every eighth one of the second.
    pick = random.Random(1897)
    inputs = [path_page(pick) if index % 4 == 3 else page for index, page in enumerate(inputs)]
    inputs = [reach_page(pick) if index % 8 == 1 else page for index, page in enumerate(inputs)]
    # Every fourth is one for the edges of elements with no box.
    pick = random.Random(1901)
    inputs = [edge_page(pick) if index % 4 == 2 else page for index, page in enumerate(inputs)]
def fixed_pages():
    """Pages that once showed a fault in the spec, or that a wrong spec got past the generated ones."""
    css = ("div { width: 60px; line-height: 20px }\n.hid { display: none }\n.big { font-size: 32px }\n"
           ".w { white-space: normal }\n.n { white-space: nowrap }\n.p { white-space: pre }\n.l { white-space: pre-line }\n"
           ".k { white-space: pre-wrap }\n.wide { width: 400px }\n.nar { width: 120px }\n.sm { font-size: 8px }\n"
           ".f12 { font-size: 12px }\n.r { text-align: right }\n")
    number = [1]

    def el(kind, inside):
        number[0] += 1
        return ("span", {"data-n": str(number[0]), "class": kind}, inside)

    hidden = ("span", {"class": "hid", "data-n": "0"}, [("span", {"data-n": "0"}, ["y"]), "z"])
    pages = [
        # Two spaces that don't wrap, inside what is measured as one word, count once.
        ("w", ["a ", el("n", ["b  c"])]),
        ("w", ["aa ", el("n", ["b c"])]),
        # An element inside one that gives nothing doesn't end it.
        ("w", ["c aaa", hidden, "bbb cc"]),
        ("w", ["c a", ("span", {"class": "hid", "data-n": "0"}, [("span", {"data-n": "0"}, ["y"]), "zzzz"]), "b cc"]),
        # A kept space takes the bigger element that waits onto its line.
        ("k", ["aaa ", el("big", [" bbbbb"]), " cc"]),
        ("k", [el("big", []), " xxxxxx"]),
        ("w", ["aaa ", el("big", []), "bbbbb cc"]),
        ("w", [el("big", []), "bbb"]),
        # A space that collapses away lets no line break.
        ("n", ["aaaa ", el("w", [el("l", [])]), " bbbb "]),
        # A word is measured only up to where a line may break after an element that wraps.
        ("w", ["c ", el("n", [el("w", ["aaa"]), " bbbb"])]),
        ("w", ["c ", el("p", [el("w", ["aaa"]), " bbbb"])]),
        # An element that starts after such a place goes to the next line with its text.
        ("w", [el("w", [el("l", ["aa aa"])]), el("w", [el("n big", [" bbbb"])]), " cc"]),
        ("n", [el("w", ["aaaa"]), " bbbb"]),
        ("n", [el("w", ["aaaa"]), el("n", [" bbbb"])]),
        ("w", [el("w", [el("w", ["aaaa"])]), el("n", [" bbbb"])]),
        # A tab that is kept goes to the next stop, eight spaces apart, and past a stop that it stands on.
        ("p wide", ["a\tb"]), ("p wide", ["abcdefgh\tb"]), ("p wide", ["a\t\tb"]), ("p wide", ["a \tb\nc\t d"]),
        # The stops go by the block's font, not by the font of the element that the tab is in.
        ("p wide", ["a", el("big", ["\tb"])]), ("p wide", [el("big", ["a"]), el("sm", ["\tb"])]), ("p wide sm", ["a\tb\tc"]),
        # A stop less than half a space away is passed over, and one that is just half a space away isn't.
        ("p wide", ["abcdefg", el("f12", ["h"]), "\tb"]), ("p wide", ["abcdefg", el("sm", ["h"]), "\tb"]),
        # Stops are counted from the line's start, before the line is set right.
        ("p wide r", ["a\tb"]), ("k nar r", ["abc\tb"]),
        # Where lines wrap, a tab hangs as a space does, and a line may break after it.
        ("k nar", ["abcdefgh\tb"]), ("k nar", ["abcdefg\tb"]), ("k nar", ["abc\tdef\tghi\tjkl"]), ("k nar", ["\t\t\tb"]),
        ("k nar", ["abcde\tfghijk"]),
        # What can't be broken is measured with its tabs from where it would start on this line.
        ("w nar", ["abcdefg ", el("p", ["h\tb"])]), ("w nar", ["abc ", el("p", ["d\tb"])]), ("w nar", ["abcde ", el("p", ["f\tghij"])]),
        ("w wide", ["a ", el("p", ["\tb"])]), ("w wide", ["a", el("p", ["\t"]), "b"]),
        ("w nar", ["abcd ", el("p", ["e\tfg"])]), ("w nar", ["ab ", el("p", ["c\tdefg"])]), ("w nar", ["abc ", el("p", ["\tdefgh"])]),
        ("w nar r", ["abc ", el("p", ["\tdefgh"])]), ("w nar r", ["ab ", el("p", ["c\tdefg"])]),
        # A tab that isn't kept is a space.
        ("w wide", ["a\tb"]), ("l wide", ["a\t\tb"]), ("n wide", ["a \t b"]),
    ]
    return [(("div", {"data-n": "1", "class": kind}, children), css) for kind, children in pages]


def measured_pages():
    """The pages of tests/text_edges.txt, which were measured in Chromium for the edges of inline elements."""
    lines = [line for line in pathlib.Path(__file__).with_name("text_edges.txt").read_text().splitlines() if not line.startswith("#")]
    sheets = ast.literal_eval(lines[0])
    return [(node, sheets[which]) for node, which in ast.literal_eval("\n".join(lines[1:]))]


if chromium:
    inputs[:len(fixed_pages())] = fixed_pages()
    inputs += measured_pages()
    count = len(inputs)
if os.environ.get("TEXT_CASES"):
    # To look into one page: a file with a Python list of (element, sheet) pairs, which are compared in place of
    # the generated ones, and all of which are printed.
    inputs = ast.literal_eval(pathlib.Path(os.environ["TEXT_CASES"]).read_text())
    count = len(inputs)
output = ""
with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder, "src")
    source.mkdir()
    face = pathlib.Path(folder, "measure.ttf")
    font(face)
    mounts = {"std": str(rattle / "antt/lib"), "native": str(rattle / "antt/lib/native")}
    pathlib.Path(folder, "antt-project.json").write_text(
        json.dumps({"name": "Spec", "mounts": mounts, "native-extensions": ["nat"]}))

    def types(crate, enums, imports=""):
        # The compiler generates these types from src/lib.rt, so this reads them there.
        lines = ["from Prim.Native.Nat use ℕ", imports]
        for enum in enums:
            body = re.search(r"pub enum %s \{(.*?)\n\}" % enum, (crates / crate / "src/lib.rt").read_text(), re.S)[1]
            lines.append(f"pub data {enum} : Type 0 where")
            lines += [f"  {it} : {({'(u32)': 'ℕ', '(Piece)': 'Piece'}[args] + ' → ') if args else ''}{enum}"
                      for it, args in re.findall(r"(\w+)(\(\w+\))?,", body)]
        return "\n".join(lines) + "\n"

    (source / "Types.antt").write_text(types("tokenizer", ["State", "Event"]))
    (source / "Pieces.antt").write_text(types("css", ["Piece"]))
    (source / "Parts.antt").write_text(types("selector", ["Part"]))
    (source / "Nodes.antt").write_text(types("sheet", ["Node"], "from Spec.Pieces use Piece"))
    for crate, module in (("ascii", "Ascii"), ("dom", "Dom"), ("css", "Css"), ("sheet", "Sheet"), ("selector", "Selector"),
                          ("cascade", "Cascade"), ("values", "Values"), ("shorthand", "Shorthand"), ("style", "Style"),
                          ("layout", "Layout")):
        spec = (crates / crate / "specs/Lib.antt").read_text().replace("pub mod Lemmas\n", "")
        for old, new in (("Rattle.ascii.specs", "Spec.Ascii"), ("Rattle.tokenizer.types", "Spec.Types"), ("Rattle.css.types", "Spec.Pieces"),
                         ("Rattle.selector.types", "Spec.Parts"), ("Rattle.sheet.types", "Spec.Nodes"),
                         ("Rattle.selector.specs", "Spec.Selector"), ("Rattle.css.specs", "Spec.Css"), ("Rattle.sheet.specs", "Spec.Sheet"), ("Rattle.cascade.specs", "Spec.Cascade"),
                         ("Rattle.values.specs", "Spec.Values"), ("Rattle.shorthand.specs", "Spec.Shorthand"),
                         ("Rattle.style.specs", "Spec.Style")):
            spec = spec.replace(old, new)
        (source / f"{module}.antt").write_text(spec)
    modules = ("Types", "Pieces", "Parts", "Nodes", "Ascii", "Dom", "Css", "Sheet", "Selector", "Cascade", "Values", "Shorthand", "Style",
               "Layout", "Cases")
    (source / "Lib.antt").write_text("".join(f"pub mod {m}\n" for m in modules))
    number = lambda text: "(" + "".join(f"{ord(c)} ∷ " for c in text) + "[])"
    maps, wants = [], []
    for first in range(0, count, 10):
        terms = []
        for node, css in inputs[first:first + 10]:
            listed, ids = [], {}
            flatten(node, listed, ids)
            maps.append((ids, listed))
            if not chromium:
                wants.append(expected(node, css, face))
            # The 7 in front keeps an empty result from printing as a bare `[]`.
            terms.append(f"(7 ∷ case ({' ∷ '.join(listed)} ∷ []) {number(css)})")
        (source / "Cases.antt").write_text(f"""from Prim.Native.Nat use ℕ
from std.List use List, [], ◌∷◌
from Spec.Types use Event, StartTag, EndTag, Name, Attribute, Letter, Value, TagDone, Text
from Spec.Nodes use Node
from Spec.Dom use links
from Spec.Css use tokenize as pieces
from Spec.Sheet use parse
from Spec.Style use boxes, fonts, leads, whites
from Spec.Layout use layout, Rect

agent : List Node
agent = parse (pieces {number("div{display:block}")})

-- Five numbers for each event.
listed : List Rect → List ℕ
listed [] = []
listed (r ∷ rest) = r.0 ∷ r.1 ∷ r.2 ∷ r.3 ∷ r.4 ∷ listed rest

case : List Event → List ℕ → List ℕ
case tree css =
  listed (layout ({VIEW * 64}, 38400) tree (boxes tree (links tree) agent (parse (pieces css))) (fonts tree (links tree) agent (parse (pieces css)))
    (leads tree (links tree) agent (parse (pieces css)) (fonts tree (links tree) agent (parse (pieces css))))
    (whites tree (links tree) agent (parse (pieces css))))

pub cases : List (List ℕ)
cases = [ {", ".join(terms)} ]
""")
        done = subprocess.run([antt, "nf", "--whole", "--step-limit", "4000000000", source / "Cases.antt", "cases"],
                              capture_output=True, text=True)
        if done.returncode:
            sys.exit(done.stdout[-3000:] + done.stderr[-3000:])
        output += done.stdout
    if chromium:
        wants = browsed(inputs, face)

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
wrong, set_, lines, other = 0, 0, set(), "Chromium" if chromium else "WeasyPrint"
for index, ((node, css), (ids, events), printed, (blocks, places)) in enumerate(zip(inputs, maps, lists, wants, strict=True)):
    numbers = [int(word) for word in re.findall(r"\d+", printed)][1:]
    rects = [numbers[i : i + 5] for i in range(0, len(numbers), 5)]
    found_blocks = {ids[r[0]]: tuple(value / 64 for value in r[1:]) for r in rects if r[0]}
    found_places = [(chr(int(event.split()[1])), r[1] / 64, r[2] / 64) for event, r in zip(events, rects, strict=True) if not r[0] and r[3]]
    slack = max(0.1, 0.03 * len(ids))
    alike = (found_blocks.keys() == blocks.keys() and len(found_places) == len(places)
             # The top of an empty block whose margins collapse through it isn't compared: see layout_against_chromium.py.
             and all(abs(a - b) <= slack for key in blocks for index, (a, b) in enumerate(zip(found_blocks[key], blocks[key]))
                     if index != 1 or blocks[key][3] != 0 or not chromium)
             # With a small line height, a character's cell starts above its line. The spec keeps it on the page.
             and all(a[0] == b[0] and abs(a[1] - b[1]) <= slack and abs(a[2] - max(b[2], 0)) <= slack for a, b in zip(found_places, places)))
    set_ += len(places)
    lines |= {(index, place[2]) for place in places}
    wrong += not alike
    if not alike or os.environ.get("TEXT_CASES"):
        print(f"{html(node)!r}\n{css}  spec       {found_places} {dict(sorted(found_blocks.items()))}\n"
              f"  {other:10} {places} {dict(sorted(blocks.items()))}")
sys.exit(f"{wrong} of {count} cases differ") if wrong else print(
    f"{count} cases give {other}'s places: {set_} characters on {len(lines)} lines")
