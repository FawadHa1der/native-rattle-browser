#!/usr/bin/env python3
"""Checks specs/ of utf8 and markup against Python's own decoder and html.escape.

Usage: spec_against_python.py RATTLE_REPOSITORY ANTT_BINARY [COUNT]

A spec could itself be wrong, and then a proof about it means little. This asks AnTT to check, by computing,
that each spec gives what Python gives on inputs that lean towards broken UTF-8.
"""
import html, json, pathlib, random, subprocess, sys, tempfile

rattle, antt = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
count = int(sys.argv[3]) if len(sys.argv) > 3 else 400
crates = pathlib.Path(__file__).resolve().parent.parent / "crates"
random.seed(8111)
edges = [0, 0x41, 0x7F, 0x80, 0x8F, 0x90, 0x9F, 0xA0, 0xBF, 0xC0, 0xC1, 0xC2, 0xDF, 0xE0, 0xE1, 0xEC, 0xED, 0xEE, 0xEF,
         0xF0, 0xF1, 0xF3, 0xF4, 0xF5, 0xFF]


def sample():
    kind = random.random()
    if kind < 0.7:
        return bytes(random.choice(edges) for _ in range(random.randint(0, 7)))
    text = "".join(chr(random.choice([0x24, 0x7FF, 0x800, 0xD7FF, 0xE000, 0xFFFF, 0x10000, 0x10FFFF])) for _ in range(3))
    data = text.encode()
    return data[: random.randint(0, len(data))] if kind < 0.85 else data


def listed(values):
    return "(" + "".join(f"{v} ∷ " for v in values) + "[])"


lines = ["from Prim.Native.Nat use ℕ", "from std.List use List, [], ◌∷◌", "from std.Path use refl, ◌≡◌",
         "from Spec.Utf8 use decode", "from Spec.Markup use escape", ""]
for i in range(count):
    data = sample()
    lines += [f"utf8-{i} : decode {listed(data)} ≡ {listed(map(ord, data.decode('utf-8', 'replace')))}", f"utf8-{i} = refl"]
    text = "".join(random.choice("<>&\"'a;") for _ in range(random.randint(0, 6)))
    escaped = html.escape(text, quote=False).replace('"', "&quot;")
    lines += [f"markup-{i} : escape {listed(text.encode())} ≡ {listed(escaped.encode())}", f"markup-{i} = refl"]

with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder, "src")
    source.mkdir()
    mounts = {"std": str(rattle / "antt/lib"), "native": str(rattle / "antt/lib/native")}
    pathlib.Path(folder, "antt-project.json").write_text(
        json.dumps({"name": "Spec", "mounts": mounts, "native-extensions": ["nat"]}))
    for crate, module in (("utf8", "Utf8"), ("markup", "Markup")):
        (source / f"{module}.antt").write_text((crates / crate / "specs/Lib.antt").read_text().replace("pub mod Lemmas\n", ""))
    (source / "Cases.antt").write_text("\n".join(lines) + "\n")
    (source / "Lib.antt").write_text("pub mod Utf8\npub mod Markup\npub mod Cases\n")
    done = subprocess.run([antt, "check", source], capture_output=True, text=True)
if done.returncode:
    sys.exit(done.stdout[-3000:] + done.stderr[-3000:])
print(f"{count} UTF-8 cases and {count} escaping cases agree with Python")
