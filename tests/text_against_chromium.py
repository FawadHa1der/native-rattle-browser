#!/usr/bin/env python3
"""Checks how specs/ of layout sets text in lines, against Chromium's layout with a font made to measure.

Usage: text_against_chromium.py RATTLE_REPOSITORY ANTT_BINARY [COUNT], with fonttools, Node and its `playwright`
package, which brings Chromium.

This is text_against_weasyprint.py with Chromium on the other side: the same font, given to the page as a data URL,
and the same kind of cases, with two things more that WeasyPrint does in its own way. Font sizes may be keywords, and
a block may be empty, so that its margins collapse with each other before the text that follows. The sizes are
multiples of 4px, because at other sizes Chromium puts baselines on whole pixels and rounds the font's measures. Every character that is set must be where Chromium puts it, and every block must have Chromium's box.
"""
import pathlib

exec(compile((pathlib.Path(__file__).resolve().parent / "text_against_weasyprint.py").read_text(), "text_against_weasyprint.py", "exec"))
