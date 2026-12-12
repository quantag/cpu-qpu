# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""What every sheet of the algorithm workbooks shares: the layout of a lesson, circuits as rows of cells, and calls
of the add-in that tests/test_excel_algorithms.py can run and check.

A lesson sheet reads from left to right. Columns A to H: the title, what the algorithm is for, the idea in plain
words, the inputs (yellow), the results with their meaning, things to try and things to notice. Columns J to O: the
circuit, one gate or one block of gates in a row, with what each does; it is the range the add-in's formula takes.

Every formula a sheet writes comes with the value it has for the sample inputs (Sheet.f): the test runs the add-in
with those values, and LibreOffice, where it is installed, checks that the formulas give them."""
import math
import os
import sys
import textwrap

from openpyxl.chart import BarChart, LineChart, Reference, ScatterChart, Series
from openpyxl.chart.legend import Legend
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter, range_boundaries
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.formula import ArrayFormula
from openpyxl.worksheet.properties import PageSetupProperties

FONT = "Arial"
TITLE = Font(name=FONT, size=15, bold=True, color="1F3864")
SUB = Font(name=FONT, size=11, italic=True, color="1F3864")
H2 = Font(name=FONT, size=11, bold=True, color="1F3864")
TEXT = Font(name=FONT, size=10)
BOLD = Font(name=FONT, size=10, bold=True)
NOTE = Font(name=FONT, size=9, italic=True, color="595959")
MONO = Font(name="Consolas", size=9)
INPUT = Font(name=FONT, size=10, color="0000FF", bold=True)
INPUT_FILL = PatternFill("solid", start_color="FFF2CC")
HEAD_FILL = PatternFill("solid", start_color="D9E1F2")
RESULT_FILL = PatternFill("solid", start_color="E2EFDA")
BLOCK_FILL = PatternFill("solid", start_color="F2F2F2")
TRY_FILL = PatternFill("solid", start_color="FCE4D6")
THIN = Side(style="thin", color="BFBFBF")
BACKENDS = '"exact,simulator,ibm,qdmi"'

LEFT, RIGHT = "A", "J"                            # the lesson and the circuit
CIRCUIT_COLS = ("K", "L", "M", "N")                # gate, three operands; J: what the block does
TOL = 1e-9


class Formula:
    """A formula with the value it has for the sample inputs"""

    def __init__(self, text, value):
        self.text, self.value = text, value

    def __repr__(self):
        return f"Formula({self.text!r}, {self.value!r})"


class R(str):
    """A cell or a range as an argument of the add-in: '$J$5:$M$20'"""


def F(text, value):
    return Formula(text if text.startswith("=") else "=" + text, value)


def num(v):
    """A number for a cell: an int when it is one"""
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return int(v)
    return v


class Book:
    """A workbook of lessons: its sheets, the values of their cells for the sample inputs, the add-in calls"""

    def __init__(self, wb, title):
        self.wb, self.title = wb, title
        self.values = {}                          # (sheet, cell) -> value for the sample inputs
        self.formulas = {}                        # (sheet, cell) -> the formula, for those that are formulas
        self.calls = []                           # dict(sheet, ref, fn, args, check, what)
        self.sheets = []
        self.results = {}                         # (sheet, first cell of a call) -> its result, while testing

    def value(self, key):
        """A cell's value for the sample inputs; a value that depends on the add-in's results is a function of
        them (book.results), called here."""
        v = self.values.get(key)
        return v(self.results) if callable(v) else v

    def result(self, sheet, ref):
        return self.results.get((sheet, ref.replace("$", "").split(":")[0]))


class Sheet:
    def __init__(self, book, name, title, purpose, widths_=None):
        self.book, self.name = book, name
        self.ws = book.wb.create_sheet(name)
        book.sheets.append(self)
        self.ws.sheet_view.showGridLines = False
        w = dict(A=32, B=14, C=14, D=14, E=14, F=14, G=14, H=14, I=3, J=64, K=10, L=7, M=7, N=12)
        w.update(widths_ or {})
        for c, v in w.items():
            self.ws.column_dimensions[c].width = v
        self.put("A1", title, TITLE)
        self.put("A2", purpose, SUB)
        self.row = 4                              # the next free row of the lesson (columns A to H)

    # ---------------------------------------------------------------- cells
    def put(self, ref, value, font=TEXT, fill=None, fmt=None, align=None):
        c = self.ws[ref]
        if value is not None and (self.name, ref) in self.book.values:
            raise ValueError(f"{self.name}!{ref} is written twice: {self.book.values[self.name, ref]!r}, {value!r}")
        if isinstance(value, Formula):
            c.value = value.text
            self.book.formulas[self.name, ref] = value.text
            self.book.values[self.name, ref] = value.value
        else:
            c.value = value
            if isinstance(value, str) and value.startswith("="):
                c.data_type = "s"                 # text that starts with '=' is text, not a formula
            if value is not None:
                self.book.values[self.name, ref] = value
        c.font = font
        if fill:
            c.fill = fill
        if fmt:
            c.number_format = fmt
        if align:
            c.alignment = Alignment(horizontal=align)
        return c

    def inp(self, ref, value, fmt=None, choices=None):
        c = self.put(ref, value, INPUT, INPUT_FILL, fmt)
        c.border = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
        if choices:
            dv = DataValidation(type="list", formula1='"' + ",".join(str(x) for x in choices) + '"', allow_blank=False)
            self.ws.add_data_validation(dv)
            dv.add(ref)
        return c

    def value(self, ref):
        return self.book.values.get((self.name, ref.replace("$", "")))

    # ---------------------------------------------------------------- the lesson, top to bottom
    def heading(self, text):
        self.row += 1 if self.row > 4 else 0
        self.put(f"A{self.row}", text, H2)
        self.row += 1

    def para(self, text, font=TEXT, width=118, fill=None):
        """Text over columns A to H, in lines that fit"""
        for line in textwrap.wrap(text, width) or [""]:
            c = self.put(f"A{self.row}", line, font)
            if fill:
                for col in "ABCDEFGH":
                    self.ws[f"{col}{self.row}"].fill = fill
            self.row += 1

    def bullets(self, items, font=TEXT, width=112, fill=None):
        for item in items:
            lines = textwrap.wrap(item, width)
            for i, line in enumerate(lines):
                c = self.put(f"A{self.row}", ("•  " if i == 0 else "    ") + line, font)
                if fill:
                    for col in "ABCDEFGH":
                        self.ws[f"{col}{self.row}"].fill = fill
                self.row += 1

    def tries(self, items):
        """Things to try: (what to do, what happens)"""
        self.heading("Try this")
        for k, (do, see) in enumerate(items, 1):
            self.bullets([f"{k}. {do}"], BOLD, fill=TRY_FILL)
            self.bullets([see], TEXT, fill=TRY_FILL)

    def field(self, label, value, note="", fmt=None, choices=None, inputs=True):
        """A labelled input (yellow) or result (green) on the next row: its cell"""
        r = self.row
        self.put(f"A{r}", label, BOLD)
        ref = f"B{r}"
        if inputs:
            self.inp(ref, value, fmt, choices)
        else:
            self.put(ref, value, BOLD, RESULT_FILL, fmt)
        if note:
            self.put(f"C{r}", note, NOTE)
        self.row += 1
        return ref

    def settings(self, shots=1000, backend="exact"):
        """Backend and shots: their cells"""
        b = self.field("Backend", backend, "exact or simulator: on this computer. ibm or qdmi: a quantum computer, "
                       "if config.json is set up", choices=("exact", "simulator", "ibm", "qdmi"))
        s = self.field("Shots", shots, "how many times the circuit runs and is measured", "0")
        return b, s

    def table(self, col, row, heads, rows, fmts=None, fill_first=None):
        """A table with a heading row; rows of values or Formulas. Gives the cells of the first data row."""
        c0 = col if isinstance(col, int) else ord(col) - 64
        for k, h in enumerate(heads):
            ref = f"{get_column_letter(c0 + k)}{row}"
            self.put(ref, h, BOLD, HEAD_FILL)
        for r, vals in enumerate(rows, row + 1):
            for k, v in enumerate(vals):
                if v is None:
                    continue
                ref = f"{get_column_letter(c0 + k)}{r}"
                fmt = fmts[k] if fmts else None
                if callable(v):
                    v(ref)
                else:
                    self.put(ref, v, TEXT, None, fmt)
        return row + 1

    # ---------------------------------------------------------------- the circuit, columns J to N
    def circuit(self, blocks, top=4, title="The circuit"):
        """blocks: [(what the block does, [(gate, a, b, c), ...])]; a gate cell may hold several statements.
        Gives the range of the gates (J:M) and its last row."""
        self.put(f"J{top - 1}", title, H2)
        for k, h in enumerate(("What it does", "Gate", "Qubit", "Qubit", "Qubit / angle")):
            self.put(f"{'JKLMN'[k]}{top}", h, BOLD, HEAD_FILL)
        r = top + 1
        for what, gates in blocks:
            first = r
            for g in gates:
                g = tuple(g) + (None,) * (4 - len(g))
                for k, v in enumerate(g[:4]):
                    if v is None:
                        continue
                    self.put(f"{CIRCUIT_COLS[k]}{r}", v, MONO if k == 0 else TEXT)
                r += 1
            self.put(f"J{first}", what, NOTE)
            for rr in range(first, r):
                for col in "JKLMN":
                    self.ws[f"{col}{rr}"].border = Border(top=THIN if rr == first else None)
        return f"$K${top + 1}:$N${r - 1}", r - 1

    # ---------------------------------------------------------------- the add-in
    def call(self, ref, fn, args, check, what="", fmt=None):
        """An array formula of the add-in in ref, with args: cell ranges ('$A$1:$B$2'), text or numbers.
        check(result) asserts and gives a line for the test's report."""
        def lit(a):
            if a is None:
                return ""
            if isinstance(a, R):
                return str(a)
            if isinstance(a, str):
                return '"' + a + '"'
            return repr(num(a))
        text = f"={fn}(" + ",".join(lit(a) for a in args) + ")"
        while text.endswith(",)"):
            text = text[:-2] + ")"
        top = ref.split(":")[0]
        self.ws[top] = ArrayFormula(ref if ":" in ref else f"{ref}:{ref}", text)
        self.ws[top].font = BOLD
        if fmt:
            c0, r0, c1, r1 = range_boundaries(ref if ":" in ref else f"{ref}:{ref}")
            for r in range(r0, r1 + 1):
                for c in range(c0, c1 + 1):
                    self.ws.cell(row=r, column=c).number_format = fmt
        self.book.calls.append(dict(sheet=self.name, ref=ref, fn=fn, args=args, check=check, what=what))

    # ---------------------------------------------------------------- charts and the page
    def bars(self, anchor, cats, vals, title, x, y, width=17, height=7.5, series=None, name=None):
        """A column chart: cats and vals are (col, row0, row1); series: more (col, row0, row1, title)"""
        ch = BarChart()
        ch.type = "col"
        ch.style = 10
        ch.add_data(Reference(self.ws, min_col=vals[0], min_row=vals[1], max_row=vals[2]), titles_from_data=False)
        for s in series or ():
            ch.add_data(Reference(self.ws, min_col=s[0], min_row=s[1], max_row=s[2]), titles_from_data=False)
        ch.set_categories(Reference(self.ws, min_col=cats[0], min_row=cats[1], max_row=cats[2]))
        finish(ch, title, x, y, width, height)
        if series:
            names = [name or "Measured"] + [s[3] for s in series]
            for s, n in zip(ch.series, names):
                from openpyxl.chart.series import SeriesLabel
                s.tx = SeriesLabel(v=n)
            ch.legend = Legend()
            ch.legend.position = "b"
            ch.legend.overlay = False
        else:
            ch.legend = None
        self.ws.add_chart(ch, anchor)
        return ch

    def page(self):
        last = max(self.row, self.ws.max_row)
        self.ws.print_area = f"A1:N{last}"
        self.ws.page_setup.orientation = "landscape"
        self.ws.page_setup.paperSize = self.ws.PAPERSIZE_A4
        self.ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        self.ws.page_setup.fitToWidth = 1
        self.ws.page_setup.fitToHeight = 0


def finish(chart, title, x, y, width=17, height=7.5):
    chart.title = title
    chart.x_axis.title = x
    chart.y_axis.title = y
    chart.width, chart.height = width, height
    chart.roundedCorners = False
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    for t in (chart.title, chart.x_axis.title, chart.y_axis.title):
        if t is not None and hasattr(t, "overlay"):
            t.overlay = False


# ---------------------------------------------------------------- gates the language does not have, from those it has
def cp(theta, c, t):
    """controlled phase: diag(1, 1, 1, e^{i theta}), from rz and cx (up to a global phase). theta: a number, or a
    (formula, value) of an angle; gives rows (gate, a, b, angle)"""
    h, mh = half(theta, 1), half(theta, -1)
    return [("rz", c, h), ("cx", c, t), ("rz", t, mh), ("cx", c, t), ("rz", t, h)]


def cry(alpha, c, t):
    """controlled RY(alpha)"""
    return [("ry", t, half(alpha, 1)), ("cx", c, t), ("ry", t, half(alpha, -1)), ("cx", c, t)]


def crz(alpha, c, t):
    """controlled RZ(alpha)"""
    return [("rz", t, half(alpha, 1)), ("cx", c, t), ("rz", t, half(alpha, -1)), ("cx", c, t)]


def half(theta, sign):
    if isinstance(theta, Formula):
        body = theta.text[1:]
        return Formula(f"={'-' if sign < 0 else ''}({body})/2", sign * theta.value / 2)
    return num(sign * theta / 2)


def cswap(c, a, b):
    return [("cx", b, a), ("ccx", c, a, b), ("cx", b, a)]


def text(rows):
    """Rows of gates as one statement text: 'h 0; cx 0 1'"""
    return "; ".join(" ".join(str(x) for x in r if x is not None) for r in rows)


# ---------------------------------------------------------------- a state-vector model of the circuit language
def simulate(rows, n):
    """The probabilities of the 2^n outcomes of rows of gates (gate, a, b, c), as libqarm computes them: for
    checking the formulas' circuits and for the sheets' theory columns."""
    psi = [0j] * (1 << n)
    psi[0] = 1
    return [abs(a) ** 2 for a in simulate_state(psi, rows, n)]


def simulate_state(psi, rows, n):
    """psi after rows of gates"""
    import cmath
    psi = list(psi)
    s2 = 1 / math.sqrt(2)

    def one(q, m):
        for i in range(1 << n):
            if not i >> q & 1:
                j = i | 1 << q
                a, b = psi[i], psi[j]
                psi[i], psi[j] = m[0] * a + m[1] * b, m[2] * a + m[3] * b

    def angle(v):
        if isinstance(v, str):
            return float(eval(v.replace("pi", "math.pi"), {"math": math}))
        return float(v)

    for row in rows:
        for stmt in expand(row):
            g, ops = stmt[0].lower(), stmt[1:]
            if g == "h":
                one(int(ops[0]), (s2, s2, s2, -s2))
            elif g == "x":
                one(int(ops[0]), (0, 1, 1, 0))
            elif g == "y":
                one(int(ops[0]), (0, -1j, 1j, 0))
            elif g == "z":
                one(int(ops[0]), (1, 0, 0, -1))
            elif g == "s":
                one(int(ops[0]), (1, 0, 0, 1j))
            elif g == "sdg":
                one(int(ops[0]), (1, 0, 0, -1j))
            elif g == "t":
                one(int(ops[0]), (1, 0, 0, cmath.exp(1j * math.pi / 4)))
            elif g == "tdg":
                one(int(ops[0]), (1, 0, 0, cmath.exp(-1j * math.pi / 4)))
            elif g in ("rx", "ry", "rz"):
                a = angle(ops[1]) / 2
                c, s = math.cos(a), math.sin(a)
                m = {"rx": (c, -1j * s, -1j * s, c), "ry": (c, -s, s, c),
                     "rz": (cmath.exp(-1j * a), 0, 0, cmath.exp(1j * a))}[g]
                one(int(ops[0]), m)
            elif g in ("cx", "cnot", "cz", "swap", "ccx", "toffoli"):
                q = [int(x) for x in ops]
                for i in range(1 << n):
                    if g in ("cx", "cnot") and i >> q[0] & 1 and not i >> q[1] & 1:
                        j = i | 1 << q[1]
                        psi[i], psi[j] = psi[j], psi[i]
                    elif g == "cz" and i >> q[0] & 1 and i >> q[1] & 1:
                        psi[i] = -psi[i]
                    elif g == "swap" and i >> q[0] & 1 and not i >> q[1] & 1:
                        j = (i & ~(1 << q[0])) | 1 << q[1]
                        psi[i], psi[j] = psi[j], psi[i]
                    elif g in ("ccx", "toffoli") and i >> q[0] & 1 and i >> q[1] & 1 and not i >> q[2] & 1:
                        j = i | 1 << q[2]
                        psi[i], psi[j] = psi[j], psi[i]
            else:
                raise ValueError(g)
    return psi


def expand(row):
    """A row of cells (gate, a, b, c), where the gate cell may hold several statements, as statements"""
    vals = [v.value if isinstance(v, Formula) else v for v in row]
    vals = [v for v in vals if v not in (None, "")]
    if not vals:
        return []
    if isinstance(vals[0], str) and (";" in vals[0] or " " in vals[0].strip()):
        out = []
        for st in vals[0].split(";"):
            st = st.split()
            if st:
                out.append(st)
        return out
    return [vals]


def A(ref):
    """An absolute reference: B12 -> $B$12"""
    col = "".join(ch for ch in ref if ch.isalpha())
    return f"${col}${ref[len(col):]}"


def bits(v, n):
    return format(v, f"0{n}b")


# ---------------------------------------------------------------- the first sheets of a workbook
GATES = (
    ("h q", "Hadamard: 0 becomes (0 + 1)/sqrt(2), 1 becomes (0 - 1)/sqrt(2). Makes and undoes superpositions."),
    ("x q", "NOT: swaps 0 and 1."),
    ("z q", "Flips the sign of 1. s and t are a quarter and an eighth of a turn; sdg and tdg undo them."),
    ("rx / ry / rz q angle", "Rotations by an angle in radians (pi/2, 0.7, or a cell with a number). ry turns 0 "
     "towards 1: after ry by 2 asin(sqrt(p)) the qubit is 1 with probability p."),
    ("cx c t", "Controlled NOT: flips t when c is 1. With h, it makes entanglement."),
    ("cz a b", "Flips the sign when both are 1."),
    ("ccx a b t", "Toffoli: flips t when a and b are both 1. Any classical logic can be built from it."),
    ("swap a b", "Exchanges two qubits."))

GLOSSARY = (
    ("Qubit", "The quantum bit. Measured, it gives 0 or 1; before that it can be in a superposition of both."),
    ("Superposition", "A state that is a weighted sum of several outcomes at once, such as (|0> + |1>)/sqrt(2)."),
    ("Amplitude", "The weight of an outcome in a superposition: a complex number. The outcome's probability is "
     "the square of its size."),
    ("Phase", "The angle of an amplitude. Invisible to a single measurement, but it decides how amplitudes add "
     "up (interfere) after more gates."),
    ("Interference", "Amplitudes adding up (constructive) or cancelling (destructive). Quantum algorithms arrange "
     "for wrong answers to cancel."),
    ("Entanglement", "Qubits whose outcomes are linked: a Bell pair always gives 00 or 11, never 01 or 10."),
    ("Measurement", "Reading the qubits: gives one outcome at random, with the probabilities of the state. "
     "QCOUNTS measures every qubit after the last gate."),
    ("Shot", "One run of the circuit and its measurement. Shots = how many runs; the counts add up to the shots."),
    ("Outcome", "The bits of one measurement, written with qubit 0 last: '110' means qubit 2 = 1, qubit 1 = 1, "
     "qubit 0 = 0."),
    ("Oracle", "A circuit that computes a function f, used as a black box. Algorithms are compared by how many "
     "times they use it."),
    ("Phase kickback", "A controlled gate whose target is an eigenvector puts the eigenvalue's phase on the "
     "control. Deutsch-Jozsa, phase estimation and Shor use it."),
    ("Ancilla / helper", "An extra qubit used during the computation and returned to 0."),
    ("Unitary", "A reversible operation on qubits; every gate is one. A circuit is their product."),
    ("Eigenvalue, eigenvector", "U |u> = e^(2 pi i phi) |u>: applying U to |u> only changes its phase."),
    ("Backend", "Where the circuit runs: exact (exact probabilities, sampled), simulator (a state vector), ibm or "
     "qdmi (a quantum computer, set up in config.json)."),
    ("Speed-up", "How much fewer steps a quantum algorithm needs: quadratic (Grover: sqrt(N) instead of N) or "
     "exponential (Shor, Simon)."))


def start_sheet(book, intro, lessons, path):
    """The first sheet: what the workbook is, how to read a lesson, the lessons and the order to read them"""
    ws = book.wb.create_sheet("Start", 0)
    ws.sheet_view.showGridLines = False
    for c, v in dict(A=26, B=62, C=10, D=40).items():
        ws.column_dimensions[c].width = v
    s = Sheet.__new__(Sheet)
    s.book, s.name, s.ws, s.row = book, "Start", ws, 4
    s.put("A1", book.title, TITLE)
    s.put("A2", "An Excel workbook to learn quantum algorithms by running them: QNative's Excel add-in (qnative.xll) "
                "computes every circuit", SUB)
    s.put("A4", "Add-in", BOLD)
    s.put("B4", Formula("=QNATIVE()", None))
    s.put("B5", "An error in the cell above (#NAME?) means that the add-in is not loaded yet.", NOTE)
    s.row = 7
    s.heading("About this workbook")
    for line in intro:
        s.para(line, width=130)
    s.heading("How to read a lesson sheet")
    r = s.row
    s.inp(f"A{r}", "an input")
    s.put(f"B{r}", "Yellow cells are inputs: change them and the circuit and the results follow.")
    s.put(f"A{r + 1}", "a result", BOLD, RESULT_FILL)
    s.put(f"B{r + 1}", "Green cells are results.")
    s.put(f"A{r + 2}", "Try this", BOLD, TRY_FILL)
    s.put(f"B{r + 2}", "Experiments to make, with what you should see.")
    s.row = r + 3
    s.bullets(["Left half: what the algorithm is for, the idea in plain words, the inputs, the results and what "
               "they mean, things to try and things to notice.",
               "Right half: the circuit, a block of gates in each row, with what each block does. Ordinary Excel "
               "formulas build it from the inputs; the add-in's formula (QCOUNTS, QENERGY, ...) runs it.",
               "Backend: exact and simulator run on this computer. ibm and qdmi send the circuit to a quantum "
               "computer if config.json is set up; the results then show the machine's noise.",
               "Excel recalculates when an input changes. Large circuits take a few seconds."], width=126)
    s.heading("The lessons")
    t = s.row
    for k, h in enumerate(("Sheet", "What it does", "Qubits", "Read first")):
        s.put(f"{'ABCD'[k]}{t}", h, BOLD, HEAD_FILL)
    for i, (name, what, qubits, first) in enumerate(lessons, t + 1):
        c = s.put(f"A{i}", name, BOLD)
        c.hyperlink = f"#'{name}'!A1"
        c.font = Font(name=FONT, size=10, bold=True, color="0563C1", underline="single")
        s.put(f"B{i}", what)
        s.put(f"C{i}", qubits, align="center")
        s.put(f"D{i}", first, NOTE)
    s.row = t + len(lessons) + 2
    s.heading("A path through them")
    s.bullets(path, width=126)
    s.heading("The gates the circuits use")
    g = s.row
    for i, (gate, what) in enumerate(GATES, g):
        s.put(f"A{i}", gate, MONO)
        s.put(f"B{i}", what)
    s.row = g + len(GATES) + 1
    s.para("Several gates in one cell are separated by semicolons: 'h 0; cx 0 1'. A circuit in cells has one gate "
           "or one such list in each row. The Glossary sheet explains the terms.", NOTE, width=130)
    s.para("Load the add-in: File > Options > Add-ins > Manage: Excel Add-ins > Go > Browse > qnative.xll, then "
           "Ctrl+Alt+F9. See quantag.github.io/cpu-qpu/runtimes/excel.html.", NOTE, width=130)
    ws.print_area = f"A1:D{s.row}"
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    return s


def glossary_sheet(book, extra=()):
    ws = book.wb.create_sheet("Glossary")
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 120
    s = Sheet.__new__(Sheet)
    s.book, s.name, s.ws, s.row = book, "Glossary", ws, 3
    s.put("A1", "Glossary", TITLE)
    for i, (term, what) in enumerate(tuple(GLOSSARY) + tuple(extra), 3):
        s.put(f"A{i}", term, BOLD)
        s.put(f"B{i}", what)
    return s


# ---------------------------------------------------------------- energies: a model of QENERGY on exact
def pauli_apply(psi, pstr):
    """P |psi> for a Pauli string (qubit 0 is the last letter)"""
    n = len(pstr)
    out = [0j] * len(psi)
    for i, a in enumerate(psi):
        if a == 0:
            continue
        j, ph = i, 1
        for q in range(n):
            ch = pstr[n - 1 - q]
            b = i >> q & 1
            if ch == "X":
                j ^= 1 << q
            elif ch == "Y":
                j ^= 1 << q
                ph *= 1j if b == 0 else -1j
            elif ch == "Z":
                ph *= -1 if b else 1
        out[j] += ph * a
    return out


def ansatz_state(rows, params, n):
    """The state an ansatz prepares (as QENERGY does): ry/rz q p [scale] rotate by p scale (RY(t) = exp(-i t Y/2));
    rot P p [scale] is exp(-i p scale P)."""
    import cmath
    psi = [0j] * (1 << n)
    psi[0] = 1
    for row in rows:
        for st in expand(row):
            g, ops = st[0].lower(), st[1:]
            def pv(tok, scale):
                tok = str(tok)
                k = int("".join(ch for ch in tok if ch.isdigit()))
                return params[k] * (float(scale) if scale not in (None, "") else 1.0)
            if g in ("x", "h", "cx", "cnot", "cz"):
                probs_only = simulate_state(psi, [(g,) + tuple(ops)], n)
                psi = probs_only
            elif g in ("ry", "rz"):
                t = pv(ops[1], ops[2] if len(ops) > 2 else None)
                psi = simulate_state(psi, [(g, ops[0], t)], n)
            elif g == "rot":
                t = pv(ops[1], ops[2] if len(ops) > 2 else None)
                pp = pauli_apply(psi, str(ops[0]))
                c, s_ = math.cos(t), math.sin(t)
                psi = [c * a - 1j * s_ * b for a, b in zip(psi, pp)]
            else:
                raise ValueError(g)
    return psi


def energy(ham, rows, params, n):
    psi = ansatz_state(rows, params, n)
    e = 0.0
    for pstr, coef in ham:
        pp = pauli_apply(psi, pstr)
        e += coef * sum((a.conjugate() * b).real for a, b in zip(psi, pp))
    return e
