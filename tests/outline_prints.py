#!/usr/bin/env python3
"""Runs the outline program on tests/outline/sample.html and compares what it prints with sample.txt.

Usage: outline_prints.py OUTLINE_BINARY, such as bazel-bin/crates/outline/outline.
"""
import pathlib, subprocess, sys

folder = pathlib.Path(__file__).resolve().parent / "outline"
done = subprocess.run([sys.argv[1]], input=(folder / "sample.html").read_bytes(), capture_output=True)
if done.returncode or done.stdout != (folder / "sample.txt").read_bytes():
    sys.exit(f"exit {done.returncode}, and it printed:\n{done.stdout.decode(errors='replace')}")
print("the outline of the sample is as expected")
