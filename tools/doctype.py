#!/usr/bin/env python3
"""Writes the DOCTYPE states of the tokenizer, as code and as its spec, from one table.

Each state is a list of rules `(test, events, next)`: the first rule whose test holds emits the
events and names the next state. A test is "ws" for whitespace, a code point, or None for any
other character. The states are those of the HTML Standard, sections 13.2.5.53 to 13.2.5.68; a
"reconsume in the bogus DOCTYPE state" is written as its result, since that state ignores every
character but `>`, which the rule before has taken.

    tools/doctype.py spec|code
"""
import sys

DONE = ["DoctypeDone"]
FAIL = ["Quirks", "DoctypeDone"]


def quotes(event, double, single):
    return [(34, [event], double), (39, [event], single)]


def literal(event, quote, after, same):
    return [(quote, [], after), (0, [f"{event} 65533"], same), (62, FAIL, "Data"), (None, [f"{event} c"], same)]


STATES = [
    ("before_doctype_name", "BeforeDoctypeName", [
        ("ws", [], "BeforeDoctypeName"), (62, FAIL, "Data"), (0, ["DocName 65533"], "DoctypeName"),
        (None, ["DocName (lower c)"], "DoctypeName")]),
    ("doctype_open", "DoctypeOpen", [("ws", [], "BeforeDoctypeName"), (None, None, "before_doctype_name")]),
    ("doctype_name", "DoctypeName", [
        ("ws", [], "AfterDoctypeName"), (62, DONE, "Data"), (0, ["DocName 65533"], "DoctypeName"),
        (None, ["DocName (lower c)"], "DoctypeName")]),
    ("after_doctype_name", "AfterDoctypeName", [
        ("ws", [], "AfterDoctypeName"), (62, DONE, "Data"), (None, ["Quirks"], "BogusDoctype")]),
    ("after_public_keyword", "AfterPublicKeyword", [("ws", [], "BeforePublicId")]
        + quotes("PublicId", "PublicDouble", "PublicSingle") + [(62, FAIL, "Data"), (None, ["Quirks"], "BogusDoctype")]),
    ("before_public_id", "BeforePublicId", [("ws", [], "BeforePublicId")]
        + quotes("PublicId", "PublicDouble", "PublicSingle") + [(62, FAIL, "Data"), (None, ["Quirks"], "BogusDoctype")]),
    ("public_double", "PublicDouble", literal("PublicLetter", 34, "AfterPublicId", "PublicDouble")),
    ("public_single", "PublicSingle", literal("PublicLetter", 39, "AfterPublicId", "PublicSingle")),
    ("after_public_id", "AfterPublicId", [("ws", [], "BetweenIds"), (62, DONE, "Data")]
        + quotes("SystemId", "SystemDouble", "SystemSingle") + [(None, ["Quirks"], "BogusDoctype")]),
    ("between_ids", "BetweenIds", [("ws", [], "BetweenIds"), (62, DONE, "Data")]
        + quotes("SystemId", "SystemDouble", "SystemSingle") + [(None, ["Quirks"], "BogusDoctype")]),
    ("after_system_keyword", "AfterSystemKeyword", [("ws", [], "BeforeSystemId")]
        + quotes("SystemId", "SystemDouble", "SystemSingle") + [(62, FAIL, "Data"), (None, ["Quirks"], "BogusDoctype")]),
    ("before_system_id", "BeforeSystemId", [("ws", [], "BeforeSystemId")]
        + quotes("SystemId", "SystemDouble", "SystemSingle") + [(62, FAIL, "Data"), (None, ["Quirks"], "BogusDoctype")]),
    ("system_double", "SystemDouble", literal("SystemLetter", 34, "AfterSystemId", "SystemDouble")),
    ("system_single", "SystemSingle", literal("SystemLetter", 39, "AfterSystemId", "SystemSingle")),
    ("after_system_id", "AfterSystemId", [("ws", [], "AfterSystemId"), (62, DONE, "Data"), (None, [], "BogusDoctype")]),
    ("bogus_doctype", "BogusDoctype", [(62, DONE, "Data"), (None, [], "BogusDoctype")]),
]


def spec_events(events):
    return "[]" if not events else "(" + " ∷ ".join(events) + " ∷ [])"


def spec():
    out = []
    for name, _, rules in STATES:
        out += [f"abbrev pub {name} : ℕ → Step", f"{name} c ="]
        depth = 0
        for test, events, target in rules:
            result = f"({target} c)" if events is None else f"({target}, {spec_events(events)})"
            pad = "  " * (depth + 1)
            if test is None:
                out.append(pad + result + ")" * (depth - 1))
            else:
                check = "is_whitespace c" if test == "ws" else f"eqb c {test}"
                out.append(f"{pad}cond ({check}) {result}")
                out[-1] = out[-1][:len(pad)] + ("(" if depth else "") + out[-1][len(pad):]
                depth += 1
        out.append("")
    return "\n".join(out)


def code_event(event):
    name, _, value = event.partition(" ")
    if not value:
        return f"Event::{name}"
    value = {"65533": "REPLACEMENT", "(lower c)": "lower(c)"}.get(value, value)
    return f"Event::{name}({value})"


def code():
    out = []
    for name, _, rules in STATES:
        out += [f"fn {name}(c: u32, events: &mut Vec<Event>) -> State",
                f"    ensures state {{ result ≡ (specs.{name} c).0 }}",
                f"    ensures events {{ events.new ≡ events.old ++ (specs.{name} c).1 }}", "{"]
        for test, events, target in rules:
            body = [f"events.push({code_event(e)});" for e in events or []]
            last = f"{target}(c, events)" if events is None else f"State::{target}"
            if test is None:
                out += ["    " + line for line in body] + ["    " + last]
            else:
                check = "is_whitespace(c)" if test == "ws" else f"c == {test}"
                out += [f"    if {check} {{"] + ["        " + line for line in body] + [f"        return {last};", "    }"]
        out += ["}", ""]
    return "\n".join(out)


def cases():
    step = "\n".join(f"step {state} = {name}" for name, state, _ in STATES)
    finish = "\n".join(f"finish {state} = ({'DoctypeDone' if state == 'BogusDoctype' else 'Quirks ∷ DoctypeDone'} ∷ [])"
                       for _, state, _ in STATES)
    arms = "\n".join(f"        State::{state} => return {name}(c, events)," for name, state, _ in STATES)
    names = ", ".join(state for _, state, _ in STATES)
    return "\n\n".join([step, finish, arms, names])


print({"spec": spec, "code": code, "cases": cases}[sys.argv[1]]())
