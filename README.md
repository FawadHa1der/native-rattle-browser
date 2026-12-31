# native-rattle-browser

The foundations of a web browser engine in [Rattle](https://github.com/anthropics/rattle), written from the web
standards, with proofs that the code does what a written spec says. It is not a browser yet: it opens no page.

| Crate | WebKit counterpart | What it does |
|---|---|---|
| `crates/ascii` | WTF `ASCIICType` | ASCII classes, lowercasing, case-insensitive comparison |
| `crates/input` | WebCore input stream preprocessor | Newline normalization before HTML tokenizing |
| `crates/utf8` | PAL text codecs | The WHATWG UTF-8 decoder, with U+FFFD for errors |
| `crates/tokenizer` | WebCore `HTMLTokenizer` | HTML tags, attributes, comments, DOCTYPE, all 2,231 named and the numeric character references, and the text of title, textarea, style, script and the like. Not yet: `<!--` inside a script, and SVG or MathML content |
| `crates/markup` | WebCore markup accumulator | Escaping text for HTML |
| `crates/origin` | WebCore `SecurityOrigin` | The same-origin check |

Each function's `ensures` says that it equals a definition in the crate's `specs/`. Theorems about those definitions are
in `lemmas/`, and hold for every input:

- `utf8`: decoding emits only Unicode scalar values, and decoding encoded text gives the same text back.
- `input`: no CR is left, and text without one is unchanged.
- `markup`: escaped text holds no `<`, `>` or `"`.
- `tokenizer`: text that went through `markup::escape` comes out of the tokenizer as that same text, character for
  character, with no tag, comment or DOCTYPE. So escaped text can't inject markup, and loses nothing.
- `origin`: "same origin" is reflexive, symmetric and transitive.

## Building

Check out Rattle beside this repository, at commit `3237c14`, and
[build its compiler](https://github.com/anthropics/rattle/blob/main/rattle/README.md#building-from-source), which takes
hours. Then, with Bazel 9.3.1:

```sh
bazel build //...   # proves every crate
bazel test //...
```

To check that the contracts say enough, `python3 tests/planted_bugs.py` plants 20 bugs, such as accepting surrogates or
ignoring ports, and fails unless Rattle refuses each.

Specs can be wrong too, so two scripts compare them with code that others wrote. Both need only `antt`:

```sh
python3 tests/spec_against_python.py ../rattle ../rattle/rattle/build/cargo/release/antt
python3 tests/tokenizer_against_html5lib.py ../rattle ../rattle/rattle/build/cargo/release/antt   # needs html5lib
```

Two parts of the tokenizer are written by scripts, so that the code and its spec come from one table:
`tools/entities.py` writes the named character references, from html5lib's copy of the standard's list, and
`tools/doctype.py` prints the DOCTYPE states.

What a proof here rests on is in Rattle's
[threat model](https://github.com/anthropics/rattle/blob/main/rattle/docs/THREAT_MODEL.md). Rattle is a research preview
with known holes, and its authors say not to use it in production.
