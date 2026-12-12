# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Writes functions.json, the custom-function metadata of QNative for Excel on the web, from the table of the QNative
functions in bindings/core/qnative_core.c (qn_functions: name, arguments, help), so the web add-in has the same
names, arguments, order and help as the XLL add-in, the PostgreSQL extension and JavaScript.

    python3 bindings/excel-web/make_functions_json.py           # writes bindings/excel-web/functions.json
    python3 bindings/excel-web/make_functions_json.py --check   # fails when the committed file is out of date

Every argument is of type "any", so the core sees the same values the XLL add-in passes it and answers with the
same messages. An argument that can be a range (a circuit, a Hamiltonian, the parameters, ...) is a matrix; the
others (shots, the backend, ...) are one value."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CORE = os.path.join(ROOT, "bindings", "core", "qnative_core.c")
OUT = os.path.join(HERE, "functions.json")
HELP = "https://quantag.github.io/cpu-qpu/runtimes/excel.html"

# the arguments that take a range (or an array) in Excel; the rest are one value
GRIDS = {"circuit", "outcomes", "hamiltonian", "ansatz", "parameters", "start", "observable", "times", "cost"}


def c_table(path=CORE):
    """[(name, nargs, args, help, [argument help])] from the C initializer of qn_functions."""
    src = open(path, encoding="utf-8").read()
    m = re.search(r"const qn_function qn_functions\[\]\s*=\s*\{(.*?)\};", src, re.S)
    if not m:
        sys.exit("qn_functions not found in " + path)
    tokens = []                                  # '{', '}', ',', a string, an int
    for t in re.finditer(r'"((?:[^"\\]|\\.)*)"|(\{)|(\})|(\d+)|(,)', m.group(1)):
        if t.group(1) is not None:
            tokens.append(("s", bytes(t.group(1), "utf-8").decode("unicode_escape")))
        elif t.group(2):
            tokens.append("{")
        elif t.group(3):
            tokens.append("}")
        elif t.group(4):
            tokens.append(("i", int(t.group(4))))
        else:
            tokens.append(",")
    # join adjacent string literals ("a" "b" is one string in C)
    joined = []
    for t in tokens:
        if isinstance(t, tuple) and t[0] == "s" and joined and isinstance(joined[-1], tuple) and joined[-1][0] == "s":
            joined[-1] = ("s", joined[-1][1] + t[1])
        else:
            joined.append(t)
    joined = [t for t in joined if t != ","]
    out, i = [], 0
    while i < len(joined):
        if joined[i] != "{":
            i += 1
            continue
        name, nargs, args, help_ = (v for _, v in joined[i + 1:i + 5])
        assert joined[i + 5] == "{", f"{name}: the argument help is not a list"
        j, arg_help = i + 6, []
        while joined[j] != "}":
            arg_help.append(joined[j][1])
            j += 1
        assert joined[j + 1] == "}", name
        assert len(arg_help) == nargs == len(args.split(",")), f"{name}: {nargs} arguments, {args!r}, {len(arg_help)} helps"
        out.append((name, nargs, args, help_, arg_help))
        i = j + 2
    return out


def metadata():
    functions = []
    for name, _, args, help_, arg_help in c_table():
        params = []
        for a, h in zip(args.split(","), arg_help):
            optional = a.startswith("[")
            pname = a.strip("[]")
            p = {"name": pname, "description": h, "type": "any",
                 "dimensionality": "matrix" if pname in GRIDS else "scalar"}
            if optional:
                p["optional"] = True
            params.append(p)
        functions.append({"id": name, "name": name, "description": help_,
                          "helpUrl": f"{HELP}#the-functions",
                          "result": {"type": "any", "dimensionality": "matrix"},
                          "parameters": params})
    return {"$schema": "https://developer.microsoft.com/json-schemas/office-js/custom-functions.schema.json",
            "functions": functions}


def text():
    return json.dumps(metadata(), indent=2, ensure_ascii=True) + "\n"


def main():
    t = text()
    if "--check" in sys.argv:
        old = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if old != t:
            sys.exit("bindings/excel-web/functions.json is out of date: run python3 bindings/excel-web/make_functions_json.py")
        print("functions.json matches bindings/core")
        return
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(t)
    print(f"{os.path.relpath(OUT, ROOT)}: {len(metadata()['functions'])} functions")


if __name__ == "__main__":
    main()
