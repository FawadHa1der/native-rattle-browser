# native-rattle-browser

The foundations of a web browser engine in [Rattle](https://github.com/anthropics/rattle), written from the web
standards, with proofs that the code does what a written spec says. It is not a browser yet: it reads a page with its style sheets,
lays out its blocks and its text, and paints background colors and the text into a picture. It has one font, and runs no scripts.

| Crate | WebKit counterpart | What it does |
|---|---|---|
| `crates/ascii` | WTF `ASCIICType` | ASCII classes, lowercasing, case-insensitive comparison |
| `crates/input` | WebCore input stream preprocessor | Newline normalization before HTML tokenizing |
| `crates/utf8` | PAL text codecs | The WHATWG UTF-8 decoder, with U+FFFD for errors |
| `crates/tokenizer` | WebCore `HTMLTokenizer` | HTML tags, attributes, comments, DOCTYPE, all 2,231 named and the numeric character references, and the text of title, textarea, style, script and the like. Not yet: `<!--` inside a script, and SVG or MathML content |
| `crates/implied` | WebCore `HTMLTreeBuilder`, its modes before the body | The `<html>`, `<head>`, `</head>` and `<body>` that a page leaves out, written in where the standard puts them; stray and second ones dropped; `</br>` as a br. Not yet: a second tag's attributes, `<noscript>` and `<template>` in the head, head elements after `</head>`, `<frameset>`, quirks mode |
| `crates/tree` | WebCore `HTMLTreeBuilder` | The document's tree, in document order: void elements, the end tags that p, li, dd, dt and option leave out, an end tag's search for its element, and `unbroken`, which drops the line break that is the very next thing after `<pre>`, `<listing>` or `<textarea>`. Not yet: tables, forms, and the adoption agency for `<b><i></b>` |
| `crates/css` | WebCore `CSSTokenizer` | The CSS tokenizer and its input preprocessing: identifiers, functions, URLs, strings, numbers, escapes and comments |
| `crates/sheet` | WebCore `CSSParser` | A style sheet's rules, at-rules and declarations, with `!important`, and the declarations of a `style` attribute. Not yet: declarations inside `@font-face` and `@page`, at-rules inside a rule, and the newer rule that drops a declaration with a `{}` block beside other things in its value |
| `crates/dom` | WebCore `ContainerNode` links | Each element's parent and the element before it |
| `crates/selector` | WebCore `CSSSelectorParser`, `SelectorChecker` | Reading a selector list, and marking the elements that it matches: types, `*`, ids, classes, the seven attribute tests, the four combinators, `:root` and `:first-child`. Not yet: the other pseudo-classes, pseudo-elements, namespaces |
| `crates/cascade` | WebCore `StyleResolver`, `ElementRuleCollector` | Which declaration of a property wins for each element: `!important`, then specificity, then order. A page's `style` attributes are gathered and win over its sheet's rules of the same importance. Not yet: rules inside `@media` and other at-rules |
| `crates/shorthand` | WebCore `CSSPropertyParser` shorthands | `margin`, `padding`, a `background` that is one color, and the borders' shorthands, `border`, `border-top` and the like, `border-width`, `border-style` and `border-color`, written out as the properties they stand for. Not yet: every other shorthand |
| `crates/style` | WebCore `StyleBuilder`, `html.css` | Each element's computed `display`, from `ua.css` for HTML's elements and the author's sheet, its `width`, `height`, margins and paddings, its `box-sizing`, `min-width`, `max-width`, `min-height` and `max-height`, the widths, styles and colors of its borders, its `background-color`, its `color`, and its `text-align`, `line-height` and `white-space`, which are inherited, with `inherit`, `initial`, `unset`, `revert` and `currentcolor`. Declarations that aren't valid are dropped before the cascade. Its `font-size`, from lengths, percentages, em, rem and the keywords, which lengths in em and rem go by. Its `font-family`, as far as font sizes need it: a family that is `monospace` alone has smaller text, 13px where other text has 16px, as `pre`, `code`, `kbd`, `samp` and `tt` do, and the size changes where the family does, unless a length such as 20px fixed it. A `line-height` is `normal`, a number, a length or a percentage; a number is inherited as the number and goes by each element's own font size. The sizes, margins and paddings that `ua.css` gives `body`, `p`, `blockquote`, `figure`, `pre`, the lists and the headings stand where the author says nothing. Not yet: which font a family names, form controls, every other property |
| `crates/layout` | WebCore `RenderBlockFlow`, line layout | Where each block is and how big: widths that fill or are given, `auto` margins, percentages, heights from the children. `box-sizing: border-box`, and widths and heights held between their `min-` and `max-` limits, with the margins as Chromium has them. A height in percent goes by the parent's given height, and by the window's at the top, so `html, body { height: 100% }` works. Borders take their room beside the paddings. Top and bottom margins collapse: between blocks, into a parent, and through empty blocks; not around a `flow-root`. Text in lines: spaces collapse, a line breaks at a space, and a `br` ends its line or leaves an empty one. `white-space` changes that: `nowrap` and `pre` don't wrap, `pre`, `pre-wrap` and `pre-line` keep line breaks, and `pre` and `pre-wrap` keep spaces, which hang past the end of a `pre-wrap` line that wraps. They keep tabs too: a tab goes to the next stop, the stops are eight spaces of the block's font apart, and a stop less than half a space away is passed over, as Chromium has it. Where the values meet on one line, a line breaks where Chromium breaks it: at a space that wraps, and after the end of an element that wraps when a space comes next. An element that gives nothing doesn't split a word. Each character is set at its font size, three quarters of it wide, the characters of a line sit on one baseline, and each element's `line-height` says how far its part of a line reaches above and below the baseline, with the space above cut to a whole pixel as Chromium has it; a line is as high as its parts reach, and an element with nothing in it still counts on the line it is on. `text-align` moves each line to the right or the middle of its block by the room that is left. The left margin, border and padding of an element with no box of its own take their room before its first content and the right ones after its last, and a percentage is of the block's width; they belong to the word they touch when a line wraps, an element with nothing in it stays on the line that it follows, and an element with only such an edge in a block still gives that block a line. `inline_boxes` gives each such element its boxes, one on every line that it is on: from its first edge or content on that line to its last, as high as its font, with its paddings and borders above and below, and with the margins of the elements inside it; an element with a block inside it has its boxes before the block and after it. Not yet: `text-align: justify`, which is set as `left`, negative margins, the exact top of an empty block whose margins collapse with its parent's, fonts, so every character is 12px by 20px, `inline-block`, `vertical-align`, floats, positioning, tables, flex, grid |
| `crates/glyphs` | none: WebKit uses the system's fonts | One font, five dots by seven, for the characters from `!` to `~`, drawn in `tools/glyphs.py` |
| `crates/canvas` | WebCore `LocalFrameView` base background, `StyleResolver` propagation to the viewport | The background behind the whole page: the root's, or else the body's, which then isn't painted a second time. Not yet: background images, and a page that scrolls |
| `crates/paint` | WebCore `GraphicsContext`, display lists | A display list of the blocks' background colors and borders, then those of the elements in the lines, box by box, with the left border on an element's first box only and the right border on its last, and the characters at their sizes, and its pixels, with alpha. Every border is painted solid, and a corner belongs to the top or bottom border. Not yet: dotted, dashed and the other border styles, corners joined along their diagonal, everything else that is painted, clipping, smooth edges |
| `crates/values` | WebCore `CSSPropertyParser`, `CSSPrimitiveValue` | A declaration's value as a length or a percentage, in 64ths of a pixel as WebKit's `LayoutUnit` is, as a number with no unit, or as a color: `#` with 3, 4, 6 or 8 digits, the named colors, and `rgb()`, `rgba()`, `hsl()` and `hsla()` with commas or spaces, percentages, alpha, and hues in deg, turn and grad. Not yet: exponents, units that go by a font or the viewport, `calc()`, `none` and hues in rad, `hwb()` and the newer color functions |
| `crates/outline` | none: a test program | Reads HTML on its input and prints the tree. Proved not to crash; what it prints is tested |
| `crates/picture` | none: a test program | Reads HTML on its input, with the style sheets in its `style` elements, and writes a picture of the page, 800 pixels by 600, as a PPM. Proved not to crash; what it writes is tested |
| `crates/markup` | WebCore markup accumulator | Escaping text for HTML |
| `crates/origin` | WebCore `SecurityOrigin` | The same-origin check |

Each function's `ensures` says that it equals a definition in the crate's `specs/`, but for `outline` and `picture`. Theorems about those definitions are
in `lemmas/`, and hold for every input:

- `utf8`: decoding emits only Unicode scalar values, and decoding encoded text gives the same text back.
- `input`: no CR is left, and text without one is unchanged.
- `markup`: escaped text holds no `<`, `>` or `"`.
- `tokenizer`: text that went through `markup::escape` comes out of the tokenizer as that same text, character for
  character, with no tag, comment or DOCTYPE. So escaped text can't inject markup, and loses nothing.
- `implied`, `canvas`, `css`, `sheet`, `dom`, `selector`, `cascade`, `style`, `values`, `shorthand`, `layout`, `glyphs`, `paint`: no theorem yet.
- `tree`: no theorem yet. That its output is a tree, with every element closed, is checked on test inputs only.
- `origin`: "same origin" is reflexive, symmetric and transitive.

## Building

Check out Rattle beside this repository, at commit `3237c14`, and
[build its compiler](https://github.com/anthropics/rattle/blob/main/rattle/README.md#building-from-source), which takes
hours. Then, with Bazel 9.3.1:

```sh
bazel build //...   # proves every crate
bazel test //...
```

To check that the contracts say enough, `python3 tests/planted_bugs.py` plants 752 bugs, such as accepting surrogates or
ignoring ports, and fails unless Rattle refuses each.

Specs can be wrong too, so two scripts compare them with code that others wrote. Both need only `antt`:

```sh
python3 tests/spec_against_python.py ../rattle ../rattle/rattle/build/cargo/release/antt
python3 tests/tokenizer_against_html5lib.py ../rattle ../rattle/rattle/build/cargo/release/antt   # needs html5lib
python3 tests/tree_against_html5lib.py ../rattle ../rattle/rattle/build/cargo/release/antt        # needs html5lib
python3 tests/document_against_html5lib.py ../rattle ../rattle/rattle/build/cargo/release/antt 400           # needs html5lib
python3 tests/document_against_html5lib.py ../rattle ../rattle/rattle/build/cargo/release/antt 400 chromium  # needs Node's playwright
python3 tests/css_against_tinycss2.py ../rattle ../rattle/rattle/build/cargo/release/antt         # needs tinycss2
python3 tests/sheet_against_tinycss2.py ../rattle ../rattle/rattle/build/cargo/release/antt       # needs tinycss2
python3 tests/selector_against_soupsieve.py ../rattle ../rattle/rattle/build/cargo/release/antt   # needs beautifulsoup4
python3 tests/cascade_against_python.py ../rattle ../rattle/rattle/build/cargo/release/antt      # needs cssselect too
python3 tests/display_against_weasyprint.py ../rattle ../rattle/rattle/build/cargo/release/antt html5_ua.css   # see the file
python3 tests/length_against_weasyprint.py ../rattle ../rattle/rattle/build/cargo/release/antt units.py        # see the file
python3 tests/sizes_against_python.py ../rattle ../rattle/rattle/build/cargo/release/antt units.py               # see the file
python3 tests/layout_against_weasyprint.py ../rattle ../rattle/rattle/build/cargo/release/antt                       # needs weasyprint
python3 tests/layout_against_chromium.py ../rattle ../rattle/rattle/build/cargo/release/antt                         # needs Node's playwright
python3 tests/layout_against_chromium.py ../rattle ../rattle/rattle/build/cargo/release/antt 300 html                # HTML's elements
python3 tests/borders_against_chromium.py ../rattle ../rattle/rattle/build/cargo/release/antt                        # needs Node's playwright
python3 tests/color_against_chromium.py ../rattle ../rattle/rattle/build/cargo/release/antt                          # needs Node's playwright
python3 tests/color_against_tinycss2.py ../rattle ../rattle/rattle/build/cargo/release/antt                          # needs tinycss2
python3 tests/shorthand_against_weasyprint.py ../rattle ../rattle/rattle/build/cargo/release/antt                   # needs weasyprint
python3 tests/colors_against_weasyprint.py ../rattle ../rattle/rattle/build/cargo/release/antt                       # needs weasyprint
python3 tests/text_against_weasyprint.py ../rattle ../rattle/rattle/build/cargo/release/antt                         # needs weasyprint, fonttools
python3 tests/text_against_chromium.py ../rattle ../rattle/rattle/build/cargo/release/antt                           # needs fonttools, Node's playwright
python3 tests/inline_against_chromium.py ../rattle ../rattle/rattle/build/cargo/release/antt                         # needs fonttools, Node's playwright
python3 tests/paint_against_pillow.py ../rattle ../rattle/rattle/build/cargo/release/antt                            # needs pillow
```

To see a page's tree:

```sh
bazel build //crates/outline
bazel-bin/crates/outline/outline < tests/outline/sample.html
python3 tests/outline_prints.py bazel-bin/crates/outline/outline   # compares that with tests/outline/sample.txt

bazel build //crates/picture
bazel-bin/crates/picture/picture < tests/picture/sample.html > sample.ppm   # tests/picture/sample.png is this picture
python3 tests/picture_paints.py bazel-bin/crates/picture/picture   # checks 58 of its pixels, 53 of tests/picture/borders.html and 47 of inline.html
python3 tests/canvas_against_chromium.py bazel-bin/crates/picture/picture   # its backgrounds against Chromium's; needs Node's playwright
```

Eight places are known where the spec gives lines that Chromium sets otherwise, seven of them where `white-space` is
mixed, and the pages that
`tests/text_against_chromium.py` makes leave them out:

- After text that can't wrap and is too long for its line, an element whose first space lets a line break starts on the
  next line in Chromium and on the same line in the spec. Only the heights of the two lines can differ.
- After a space that doesn't wrap, which line a bigger element starts on, when a space that wraps comes inside it.
- After a space that is kept, Chromium drops a space that collapses if a line break that collapses follows it. The spec
  keeps that space.
- Where an element that gives nothing splits kept spaces at the end of a line that is too long, Chromium leaves them
  out when it centers the line or moves it right. The spec counts them.
- Chromium lets no line break after the end of an element that wraps when that element's parent is `pre-wrap` and more
  tags come before the space. The spec does.
- At a line break that is kept in `pre-wrap`, where kept spaces and tabs before it run past the line's width and are
  of more than one kind or in more than one element, Chromium sometimes counts none of them when it centers the line
  or moves it right. The spec counts them up to the line's width.
- After text that just fills its line and two end tags, a start tag with a left edge that has a whole empty element
  and another start tag inside it before the space: Chromium moves all of them to the next line, and the spec keeps
  them.
- In `pre-wrap`, where an element with a left edge and only a space that collapses inside it follows a kept space at
  a line's end, Chromium counts the kept space when it centers the line or moves it right. The spec lets it hang.

Beside the pages that it makes, `tests/text_against_chromium.py` sets the 372 pages of `tests/text_edges.txt`, which
were measured in Chromium to find how it treats the edges of inline elements.

`tests/inline_against_chromium.py` compares the boxes of the elements in lines on the same pages, and on the 292 pages
of `tests/inline_boxes.txt`, 138 of which have a block inside an inline element. Chromium lists one more box around
such a block and paints nothing for it, so the test leaves that one out. Three places are known where Chromium does
otherwise:

- On the line right before a block inside an inline element, and on the line right after it, Chromium counts the
  font size and `line-height` of that element even when nothing of it is set on the line. The spec doesn't, so such
  a line can be lower in Chromium when the element's font is bigger or smaller than its block's.
- A start tag with a left border, padding or margin right before a block inside it, after text that leaves no room
  for that edge: Chromium puts the edge on a line of its own, and the spec leaves it at the end of the text's line.
- A space that collapses right before kept spaces that hang, at the very end of a line: whether Chromium keeps its
  room in the boxes depends on whether a tag stands between it and the word before, and on which edges come before
  it. The spec keeps the room when the space still fits, when no line may break at it and when the text before is
  already past the line's end, and drops it otherwise, which is right on every page that the test makes.

Two things are slow, and neither is wrong: each `&` reads the whole table of names, and each tag reads every open
element, so a page nested 100,000 deep takes minutes.

Two parts of the tokenizer are written by scripts, so that the code and its spec come from one table:
`tools/entities.py` writes the named character references, from html5lib's copy of the standard's list, and
`tools/doctype.py` prints the DOCTYPE states, and `tools/elements.py` the tree builder's table of element names.

What a proof here rests on is in Rattle's
[threat model](https://github.com/anthropics/rattle/blob/main/rattle/docs/THREAT_MODEL.md). Rattle is a research preview
with known holes, and its authors say not to use it in production.
