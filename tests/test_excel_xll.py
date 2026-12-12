# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""QNative for Excel (bindings/excel): the add-in qnative.xll, run by a stand-in for Excel.

Excel itself is not here (nor on CI's machines), so bindings/excel/mock_excel.c does Excel's part of the C API:
it exports MdCallBack12, loads the add-in, lets xlAutoOpen register the functions, calls them with values as Excel
passes them, and returns results through xlAutoFree12. On Windows this is the real qnative.xll.

  1. The add-in registers its seven worksheet functions with help for every argument, frees Excel's memory, makes no
     call Excel lacks, and names itself for the Add-ins dialog. On Windows: the file exports the xlAuto functions
     and the seven, and imports only DLLs that are part of Windows (no C or OpenMP runtime to install).
  2. QNATIVE, QRAND: the versions of the headers; the backend of the environment is not used (a cell asks for
     one); config.json beside the add-in is found; numbers in [0, 1), in the shape asked for.
  3. QCOUNTS: a Bell pair as text, a GHZ state as a range with a heading, outcomes asked for (a number cell that
     lost its leading zero, a bad one, an empty one), angles such as pi/2, the simulator backend.
  4. QENERGY, QVQE: H2's energies at given angles; the minimum -1.137306 Ha by L-BFGS on exact and near it by SPSA
     on the simulator; a 4-parameter ansatz from a flat start; no job to a QPU without the iterations.
  5. QEVOLVE: <Z(t)> = cos 2t under X, from |0> and |1>, in the shape of the times.
  5a. QAOA: the largest cut of a graph as QUBO rows, as text and as Z terms; a cost of one bit (every shot gives its
     best x); the true minimum (found here by trying every x) of a cost of 12 bits and of a portfolio of 4 of 8
     assets; on the simulator with angles trained here, and trained by the simulator's own measurements.
  6. What cannot run says why, as text: an unknown gate, a gate's operands, a refused circuit, shots, a backend
     that is not one, ibm without its settings, mismatched tables.
  6a. Built for a release (-DQNATIVE_RELEASE=v9.8.7, as packaging/build_windows.py builds it): QNATIVE and the
     Add-ins dialog name the release; on Windows the file's version resource is 9.8.7.
  7. The demo workbook (bindings/excel/QNative-demo.xlsx; make_demo.py writes the same formulas): every formula of
     the add-in's functions, with the workbook's own cells as its arguments, gives a result of the shape of the
     cells it fills, and the numbers the sheets promise.
Run: python3 -m tests.test_excel_xll   (cmake and a C compiler; openpyxl for 7)"""
import math, os, random, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXCEL = os.path.join(ROOT, "bindings", "excel")
WIN = os.name == "nt"
FUNCTIONS = ["QNATIVE", "QRAND", "QCOUNTS", "QENERGY", "QVQE", "QEVOLVE", "QAOA"]
H2 = [["Pauli", "coefficient"], ["II", -1.052373245772859], ["IZ", 0.39793742484318045], ["ZI", -0.39793742484318045],
      ["ZZ", -0.01128010425623538], ["XX", 0.18093119978423156], ["II", 0.7199689944489797]]
H2_ANSATZ = "ry 0 p0; x 1; cx 0 1"
EXACT = -1.137306


def find(d, name):
    for base, _, files in os.walk(d):
        if name in files:
            return os.path.join(base, name)
    return None


def cell(v):
    if v is None:
        return ""
    if isinstance(v, str):
        assert '"' not in v and "|" not in v, v
        return f'"{v}"'
    return repr(float(v)) if isinstance(v, float) else str(int(v))


def arg(v):
    """A value as mock_excel reads an argument: left out, a number, "text", or a range [a, b; c, d]."""
    if isinstance(v, list):
        rows = v if v and isinstance(v[0], list) else [v]
        return "[" + "; ".join(", ".join(cell(c) for c in row) for row in rows) + "]"
    return cell(v)


def split(text, sep):
    """text at the separators that are outside quotes"""
    out, cur, quoted = [], "", False
    for ch in text:
        if ch == '"':
            quoted = not quoted
        if ch == sep and not quoted:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return out + [cur]


def value(text):
    """What mock_excel printed: a number, a string, an error, or a range as a list of rows."""
    text = text.strip()
    if text.startswith("["):
        return [[value(c) for c in split(row, ",")] for row in split(text[1:-1], ";")]
    if text.startswith('"'):
        return text[1:-1]
    try:
        return float(text)
    except ValueError:
        return text                               # an error (#ERR15, #NUM!), nil, or the stand-in's own remark


class Excel:
    """The stand-in for Excel with the add-in loaded: call(name, arguments...) for each line, then run()."""

    def __init__(self, mock, xll, env=None):
        self.mock, self.xll, self.env, self.lines = mock, xll, env or {}, []

    def call(self, name, *args):
        self.lines.append(" | ".join([name] + [arg(a) for a in args]))
        return len(self.lines) - 1

    def run(self):
        p = subprocess.run([self.mock, self.xll], input="\n".join(self.lines) + "\n", capture_output=True, text=True,
                           env=dict(os.environ, **self.env), timeout=900)
        assert p.returncode == 0, (p.returncode, p.stdout[-2000:], p.stderr[-2000:])
        self.out = p.stdout
        results = [value(l.split(" = ", 1)[1]) for l in p.stdout.splitlines()
                   if l.split(" = ")[0] in FUNCTIONS + ["NOPE"]]
        assert len(results) == len(self.lines), (len(results), len(self.lines), p.stdout[-3000:])
        self.lines = []
        return results


def failed(v, *words):
    return isinstance(v, str) and v.startswith("#QNATIVE! ") and all(w in v for w in words)


def workbook_calls(path):
    """[(sheet, cell, the rows x columns it fills, function, arguments)] for the workbook's formulas that are one
    call of an add-in function; ranges are read from the workbook's cells."""
    import openpyxl
    from openpyxl.utils import range_boundaries
    wb = openpyxl.load_workbook(path)
    calls, names = [], set()
    for ws in wb:
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                text, ref = (v.text, v.ref) if hasattr(v, "ref") else (v, c.coordinate)
                if not isinstance(text, str) or not text.startswith("="):
                    continue
                names |= set(re.findall(r"\b(Q[A-Z]+)\(", text))
                m = re.fullmatch(r"=(Q[A-Z]+)\((.*)\)", text)
                if not m or "(" in m.group(2):
                    continue                      # a function inside another formula: its name is checked
                args = []
                for a in split(m.group(2), ","):
                    a = a.strip()
                    if not a:
                        args.append(None)
                    elif a.startswith('"'):
                        args.append(a[1:-1])
                    elif re.fullmatch(r"-?[0-9.]+", a):
                        args.append(float(a) if "." in a else int(a))
                    else:
                        assert re.fullmatch(r"\$?[A-Z]+\$?[0-9]+(:\$?[A-Z]+\$?[0-9]+)?", a), (ws.title, c.coordinate, a)
                        c0, r0, c1, r1 = range_boundaries(a.replace("$", ""))
                        grid = [[ws.cell(row=r, column=k).value for k in range(c0, c1 + 1)] for r in range(r0, r1 + 1)]
                        assert not any(isinstance(x, str) and x.startswith("=") for g in grid for x in g), (ws.title, a)
                        args.append(grid if len(grid) * len(grid[0]) > 1 else grid[0][0])
                c0, r0, c1, r1 = range_boundaries(ref)
                calls.append((ws.title, c.coordinate, (r1 - r0 + 1, c1 - c0 + 1), m.group(1), args))
    return calls, names


def main():
    if not shutil.which("cmake"):
        print("skipped: no cmake")
        return
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=WIN) as d:
        d = os.path.realpath(d)
        b = os.path.join(d, "build")
        subprocess.run(["cmake", "-S", EXCEL, "-B", b, "-DCMAKE_BUILD_TYPE=Release"], check=True, capture_output=True)
        p = subprocess.run(["cmake", "--build", b, "--config", "Release"], capture_output=True, text=True)
        assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
        xll, mock = find(b, "qnative.xll"), find(b, "mock_excel.exe" if WIN else "mock_excel")
        assert xll and mock, os.listdir(b)
        # QARM_BACKEND in the environment must not reach a cell: only its backend argument chooses
        x = Excel(mock, xll, {"QARM_BACKEND": "simulator", "QARM_SEED": "7", "QARM_CONFIG": ""})

        # 1. registration
        x.call("QNATIVE")
        info = x.run()[0]
        reg = re.findall(r"^registered (\w+) (Q+) \((.*)\)(.*)$", x.out, re.M)
        assert [r[0] for r in reg] == FUNCTIONS and not any(r[3] for r in reg), x.out
        assert all(len(r[1]) - 1 == len(r[2].split(",")) for r in reg), reg
        assert "xlAutoOpen = 1" in x.out and "xlAutoClose = 1" in x.out, x.out
        assert "xlFree of the module name: 1; calls Excel does not know: 0" in x.out, x.out
        assert 'xlAddInManagerInfo12 = "QNative: quantum functions (Quantag)"' in x.out, x.out
        what = ""
        if WIN:
            import lief
            pe = lief.parse(xll)
            exports = sorted(f.name for f in pe.exported_functions)
            assert exports == sorted(FUNCTIONS + ["xlAutoOpen", "xlAutoClose", "xlAutoFree12", "xlAddInManagerInfo12"]), exports
            imports = sorted(i.name.lower() for i in pe.imports)
            system = {"kernel32.dll", "user32.dll", "winhttp.dll", "msvcrt.dll"}
            assert set(imports) <= system, imports           # no vcruntime, ucrtbase, api-ms-win-crt, libomp
            assert pe.header.machine == lief.PE.Header.MACHINE_TYPES.AMD64, pe.header.machine
            what = f"; the 64-bit qnative.xll exports those and the four xlAuto functions, and needs only {', '.join(imports)}"
        print(f"1) the add-in registers {', '.join(FUNCTIONS)}, each argument with its help; Excel's memory freed{what}")

        # 2. QNATIVE, QRAND
        hdr = open(os.path.join(ROOT, "include", "qarm_isa.h")).read()
        isa = ".".join(re.search(rf"#define QARM_ISA_VERSION_{k} (\d+)", hdr).group(1) for k in ("MAJOR", "MINOR"))
        rt = open(os.path.join(ROOT, "include", "qarm_rt.h")).read()
        ver = ".".join(re.search(rf"#define QARM_LIB_VERSION_{k} (\d+)", rt).group(1) for k in ("MAJOR", "MINOR", "PATCH"))
        assert f"(libqarm {ver}, QISA {isa}); backend exact: exact results on this computer; config: none" in info, info
        x.call("QNATIVE", "simulator")
        x.call("QRAND")
        x.call("QRAND", 3, 4)
        x.call("QRAND", 2, 2, "simulator")
        x.call("QRAND", 0)
        sim, one, grid, grid2, bad = x.run()
        assert "backend simulator: measurements sampled on this computer" in sim, sim
        flat = [v for row in grid for v in row]
        assert 0 <= one < 1 and len(grid) == 3 and len(grid[0]) == 4 and len(set(flat)) == 12 and all(0 <= v < 1 for v in flat), grid
        assert len(grid2) == 2 and len(grid2[0]) == 2 and failed(bad, "QRAND"), (grid2, bad)
        home = os.path.join(d, "with config")            # a space in the path, and config.json beside the add-in
        os.makedirs(home)
        xll2 = shutil.copy(xll, os.path.join(home, "qnative.xll"))
        open(os.path.join(home, "config.json"), "w").write('{"backend": "simulator", "shots": 64}\n')
        y = Excel(mock, xll2, {"QARM_CONFIG": ""})
        y.call("QNATIVE")
        y.call("QCOUNTS", "h 0", 50)
        info2, counts = y.run()
        assert "backend exact:" in info2 and info2.endswith("config.json"), info2      # found; its backend not used
        assert sum(r[1] for r in counts) == 50, counts
        print(f"2) QNATIVE: libqarm {ver}, QISA {isa}; the environment's backend and config.json's are not used, "
              "config.json beside the add-in is found; QRAND: numbers in [0, 1), 1, 3 x 4 and 2 x 2")

        # 3. QCOUNTS
        ghz = [["gate", "qubit", "qubit"], ["h", 0, None], ["cx", 0, 1], ["cx", 1, 2], [None, None, None]]
        x.call("QCOUNTS", "h 0; cx 0 1", 2000)
        x.call("QCOUNTS", ghz, 1000, None, [["000"], ["111"], [11], ["abc"], [None]])
        x.call("QCOUNTS", ghz, 1000, None, [["000", "001", "010", "011"], ["100", "101", "110", "111"]])
        x.call("QCOUNTS", [["ry", 0, "pi/2"], ["CNOT", "q0", "q1"]], 400, "simulator")
        x.call("QCOUNTS", [["rx", 1, None, math.pi], ["x", 0, None, None]], 10)
        x.call("QCOUNTS", "x 0", 5, None, "1")
        bell, picked, table, sim, ones, single = x.run()
        assert [r[0] for r in bell] == ["00", "11"] and bell[0][1] + bell[1][1] == 2000 and abs(bell[0][1] - 1000) < 150, bell
        col = [r[0] for r in picked]
        assert col[0] + col[1] == 1000 and col[2] == 0 and col[3] == "#ERR15" and col[4] == "", picked
        assert len(table) == 2 and len(table[0]) == 4 and table[0][0] + table[1][3] == 1000 and sum(table[0][1:] + table[1][:3]) == 0, table
        assert [r[0] for r in sim] == ["00", "11"] and sim[0][1] + sim[1][1] == 400, sim
        assert ones == [["11", 10.0]] and single == 5, (ones, single)
        print(f"3) QCOUNTS: a Bell pair as text {int(bell[0][1])}/{int(bell[1][1])}; GHZ from a range with a heading, "
              "counts for the outcomes asked for in their shape (11 read as 011, a bad one #VALUE!, an empty one "
              "empty); angles pi/2 and a number; the simulator")

        # 4. QENERGY, QVQE
        ising = [["ZZ", 1], ["XI", 0.5], ["IX", 0.5]]
        x.call("QENERGY", H2, H2_ANSATZ, [[0], [-2.918398], [math.pi]])
        x.call("QENERGY", H2, [["gate", "qubit", "qubit or parameter"], ["ry", 0, "p0"], ["x", 1, None], ["cx", 0, 1]], -2.918398)
        x.call("QENERGY", [["ZZ", 1]], "x 0")
        x.call("QENERGY", [["ZZ", 1]], "ry 0 p0; ry 1 p1", [[0, 0], [math.pi, 0]])
        x.call("QENERGY", H2, H2_ANSATZ, [[-2.918398, -2.918398]], 4000, "simulator")
        x.call("QVQE", H2, H2_ANSATZ)
        x.call("QVQE", ising, "ry 0 p0; ry 1 p1; cx 0 1; ry 0 p2; ry 1 p3")
        x.call("QVQE", H2, H2_ANSATZ, None, "simulator")
        x.call("QVQE", H2, H2_ANSATZ, 1.5, "exact", 2)
        x.call("QVQE", H2, H2_ANSATZ, None, "ibm")
        curve, one, none, two, noisy, vqe, flat, spsa, short, refused = x.run()
        assert abs(curve[0][0] - 0.474750702619) < 1e-9 and abs(curve[1][0] - EXACT) < 1e-6 and len(curve) == 3, curve
        assert abs(one - curve[1][0]) < 1e-12 and none == -1 and two == [[1.0], [-1.0]], (one, none, two)
        assert all(abs(v - EXACT) < 0.08 for v in noisy[0]) and noisy[0][0] != noisy[0][1], noisy
        assert abs(vqe[0][0] - EXACT) < 1e-6 and abs(vqe[0][1] + 2.918) < 1e-3 and len(vqe[0]) == 2, vqe
        assert abs(flat[0][0] + math.sqrt(2)) < 1e-6 and len(flat[0]) == 5, flat          # -sqrt(1 + 4 * 0.5^2)
        assert abs(spsa[0][0] - EXACT) < 0.08, spsa
        assert EXACT - 1e-9 < short[0][0] < 0.48, short
        assert failed(refused, "ibm", "iterations"), refused
        print(f"4) QENERGY: H2 at three angles (E(0) = {curve[0][0]:.6f}, the minimum {curve[1][0]:.6f} Ha); QVQE: "
              f"{vqe[0][0]:.6f} Ha at theta = {vqe[0][1]:.4f} on exact, {spsa[0][0]:.3f} on the simulator (SPSA); "
              f"4 parameters from a flat start: {flat[0][0]:.6f}; on ibm no job without the iterations")

        # 5. QEVOLVE
        ts = [[0, 0.25, 0.5], [0.75, 1, 1.25]]
        x.call("QEVOLVE", [["X", 1]], "Z", ts)
        x.call("QEVOLVE", [["X", 1]], "Z", 0.5, 1)
        x.call("QEVOLVE", [["ZZI", -1], ["IZZ", -1], ["XII", -0.7], ["IXI", -0.7], ["IIX", -0.7]],
               [["ZII", 0.5], ["IIZ", 0.5]], [[0], [1], [2]], "000", 1e-4)
        z, down, chain = x.run()
        assert all(abs(z[r][c] - math.cos(2 * ts[r][c])) < 1e-9 for r in range(2) for c in range(3)), z
        assert abs(down + math.cos(1.0)) < 1e-9 and abs(chain[0][0] - 1) < 1e-9 and len(chain) == 3 and abs(chain[1][0]) < 1, (down, chain)
        print("5) QEVOLVE: <Z(t)> = cos 2t under X in the shape of the times; from |1> its negative; a chain of 3 spins")

        # 5a. QAOA
        def qubo_min(rows, n):
            return min((sum(w * (b >> i & 1) * (b >> j & 1) for i, j, w in rows), b) for b in range(1 << n))
        cut = [[0, 1, 2], [1, 2, 2], [2, 3, 2], [3, 0, 2], [0, 2, 2], [0, 0, -3], [1, 1, -2], [2, 2, -3], [3, 3, -2]]
        rnd = random.Random(11)
        big = [[i, j, round(rnd.uniform(-1, 1), 3)] for i in range(12) for j in range(i, 12) if rnd.random() < 0.7]
        mu = [rnd.uniform(0.02, 0.15) for _ in range(8)]
        f = [[rnd.gauss(0, 0.1) for _ in range(3)] for _ in range(8)]
        cov = [[sum(a * b for a, b in zip(f[i], f[j])) + (0.01 if i == j else 0) for j in range(8)] for i in range(8)]
        folio = [[i, i, 0.5 * cov[i][i] - mu[i] - 7.0] for i in range(8)] + \
                [[i, j, cov[i][j] + 2.0] for i in range(8) for j in range(i + 1, 8)]       # 4 of 8: (sum x - 4)^2
        x.call("QAOA", [["i", "j", "w"]] + cut)
        x.call("QAOA", "0 1 2; 1 2 2; 2 3 2; 3 0 2; 0 2 2; x0 -3; x1 -2; x2 -3; x3 -2", 2, 500)
        x.call("QAOA", [["ZZII", 0.5], ["IZZI", 0.5], ["IIZZ", 0.5], ["ZIIZ", 0.5], ["IZIZ", 0.5]])
        x.call("QAOA", "0 -1")
        x.call("QAOA", big)
        x.call("QAOA", folio)
        x.call("QAOA", cut, None, 400, "simulator")
        x.call("QAOA", cut, 2, 400, "simulator", 40)
        x.call("QAOA", cut, None, None, "ibm")
        rows4, text4, ising, one, big_r, folio_r, sim, spsa, no_ibm = x.run()
        for r, shots in ((rows4, 1000), (text4, 500)):
            assert r[0][0] in ("0101", "1010") and r[0][1] == -4 and r[0][2] > 0.2 and r[0][3] < -3.5 and len(r[0]) == 4, r
        assert ising[0][0] in ("0101", "1010") and abs(ising[0][1] + 1.5) < 1e-12, ising      # cut 4 of 5: (5 - 2 * 4) / 2
        assert one[0][:3] == ["1", -1.0, 1.0] and abs(one[0][3] + 1) < 1e-12, one
        for r, rows, n in ((big_r, big, 12), (folio_r, folio, 8)):
            best, at = qubo_min(rows, n)
            assert abs(r[0][1] - best) < 1e-9 and int(r[0][0], 2) == at, (r, best, format(at, "b"))
        assert bin(int(folio_r[0][0], 2)).count("1") == 4, folio_r
        assert sim[0][0] in ("0101", "1010") and sim[0][1] == -4 and spsa[0][1] <= -3, (sim, spsa)
        assert failed(no_ibm, "ibm"), no_ibm
        print(f"5a) QAOA: the largest cut of a graph of 4 vertices (4 of 5 edges, in {rows4[0][2]:.0%} of the shots) from rows, "
              f"text and Z terms; one bit: every shot; the true minimum of a cost of 12 bits ({big_r[0][1]:.3f}, in "
              f"{big_r[0][2]:.1%}) and of 4 of 8 assets; on the simulator, trained here and by its own measurements")

        # 6. refusals, as text
        cases = ((("QCOUNTS", "hh 0"), ("unknown gate", "hh")), (("QCOUNTS", "cx 0"), ("cx takes 2 qubits",)),
                 (("QCOUNTS", "ry 0 abc"), ("not an angle",)), (("QCOUNTS", "cx 0 0"), ("QCIRC refused",)),
                 (("QCOUNTS", "h 0", 0), ("shots",)), (("QCOUNTS", "h 0", 10, "aer"), ("backend", "aer")),
                 (("QCOUNTS", "h 0", 10, "ibm"), ("ibm",)), (("QCOUNTS", None), ("circuit",)),
                 (("QENERGY", [["ZZ", 1], ["X", 1]], "x 0"), ("2 and 1 qubits",)),
                 (("QENERGY", [["ZZ", 1, "more"]], "x 0"), ("Pauli string and a coefficient",)),
                 (("QENERGY", [["ZZ", 1]], "ry 0 p0; ry 1 p1", [[0, 0, 0]]), ("3 columns", "2 parameters")),
                 (("QENERGY", [["ZZ", 1]], "ry 5 p0", 0), ("ansatz, operation 1",)),
                 (("QENERGY", [["ZZ", 1]], "ry 0 p0"), ("parameters",)),
                 (("QEVOLVE", [["X", 1]], "ZZ", 1), ("2 qubits", "1")), (("QEVOLVE", [["X", 1]], "Z", 1, "12"), ("initial",)),
                 (("QEVOLVE", [["X", 1]], "Z"), ("times",)),
                 (("QAOA", "0 1 1", 0), ("layers",)), (("QAOA", "0 1 1", 3, 0), ("shots",)),
                 (("QAOA", "XZ 1"), ("only I and Z",)), (("QAOA", "II 3"), ("the same for every x",)),
                 (("QAOA", "0 21 1"), ("22 variables", "up to 20")), (("QAOA", "0 25 1", 1, 10, "simulator", 5), ("26 variables", "24")),
                 (("QAOA", "ZZ 1; ZZZ 1"), ("2 and 3 characters",)), (("QAOA", "pauli coefficient"), ("no terms",)),
                 (("QAOA", None), ("cost",)), (("QAOA", "0 1 1 1"), ("row 1",)),
                 (("QAOA", "0 1 1; ZZ 0.5x"), ("row 2",)), (("QAOA", "ZZ 1e200"), ("beyond 1e100",)))
        for call, _ in cases:
            x.call(*call)
        x.call("NOPE", 1)
        got = x.run()
        for (call, words), v in zip(cases, got):
            assert failed(v, *words), (call, v)
        assert got[-1] == "not registered", got[-1]
        print(f"6) {len(cases)} calls that cannot run say why as text (#QNATIVE! ...): gates, operands, shots, backends, "
              "ibm without its settings, mismatched tables")

        # 6a. built for a release: a build of its own with -DQNATIVE_RELEASE, as packaging/build_windows.py builds it
        b2 = os.path.join(d, "release")
        p = subprocess.run(["cmake", "-S", EXCEL, "-B", b2, "-DCMAKE_BUILD_TYPE=Release", "-DQNATIVE_RELEASE=v9.8.7"],
                           capture_output=True, text=True)
        assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
        p = subprocess.run(["cmake", "--build", b2, "--config", "Release", "--target", "qnative_xll"], capture_output=True, text=True)
        assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
        xll2 = find(b2, "qnative.xll")
        r = Excel(mock, xll2, {"QARM_CONFIG": ""})
        r.call("QNATIVE")
        released = r.run()[0]
        assert released == info.replace(" (libqarm ", ", release 9.8.7 (libqarm ", 1), (released, info)
        assert 'xlAddInManagerInfo12 = "QNative 9.8.7: quantum functions (Quantag)"' in r.out, r.out
        what = ""
        if WIN:
            import lief
            v = lief.parse(xll2).resources_manager.version[0]
            fixed = v.file_info
            assert (fixed.file_version_ms, fixed.file_version_ls) == (9 << 16 | 8, 7 << 16), fixed
            strings = {e.key: e.value for t in v.string_file_info.children for e in t.entries}
            assert strings["FileVersion"] == strings["ProductVersion"] == "9.8.7" and strings["ProductName"] == "QNative", strings
            what = "; the file's version (Properties, Details) is 9.8.7"
        print(f"6a) built for release v9.8.7: QNATIVE says \"{released.split(' (')[0]}\", the Add-ins dialog \"QNative "
              f"9.8.7: quantum functions (Quantag)\"{what}")

        # 7. the demo workbook
        book = os.path.join(EXCEL, "QNative-demo.xlsx")
        try:
            import openpyxl  # noqa: F401
        except ImportError:
            print("7) skipped: openpyxl is not installed (pip install openpyxl)")
            print("PASS")
            return
        calls, names = workbook_calls(book)
        assert names == set(FUNCTIONS) and len(calls) >= 7, (names, len(calls))
        sys.path.insert(0, EXCEL)
        import make_demo
        fresh = os.path.join(d, "fresh.xlsx")
        make_demo.build().save(fresh)
        assert workbook_calls(fresh)[0] == calls, "bindings/excel/QNative-demo.xlsx is out of date: run make_demo.py"
        for _, _, _, fn, args in calls:
            x.call(fn, *args)
        got = dict()
        for (sheet, where, shape, fn, _), v in zip(calls, x.run()):
            assert not (isinstance(v, str) and v.startswith("#")) or fn == "QNATIVE", (sheet, where, v)
            rows = v if isinstance(v, list) else [[v]]
            assert (len(rows), len(rows[0])) == shape, (sheet, where, shape, (len(rows), len(rows[0])))
            got[sheet, where] = rows
        ghz = [r[0] for r in got["Circuit", "F7"]]
        assert ghz[0] + ghz[7] == 1000 and sum(ghz[1:7]) == 0 and [r[0] for r in got["Circuit", "A19"]] == ["000", "111"], ghz
        curve = [r[0] for r in got["Molecule", "I6"]]
        vqe = got["Molecule", "B14"][0]
        assert abs(vqe[0] - make_demo.H2_EXACT) < 1e-6 and vqe[0] <= min(curve) + 1e-9 < -1.13, (vqe, min(curve))
        m = [r[0] for r in got["Dynamics", "H7"]]
        assert abs(m[0] - 1) < 1e-9 and min(m) < 0.5 and all(abs(v) <= 1 + 1e-9 for v in m), m
        pf = got["Portfolio", "E6"][0]
        rows = make_demo.portfolio_rows()
        best, at = min((sum(w * (b >> i & 1) * (b >> j & 1) for i, j, w in rows), b) for b in range(1 << len(make_demo.ASSETS)))
        assert abs(pf[1] - best) < 1e-9 and int(pf[0], 2) == at and pf[0].count("1") == make_demo.PICK, (pf, best)
        chosen = ", ".join(make_demo.ASSETS[i][0] for i in range(len(make_demo.ASSETS)) if at >> i & 1)
        print(f"7) the demo workbook: its {len(calls)} formulas of add-in functions, with the workbook's cells as "
              f"arguments, fill their cells exactly: GHZ {int(ghz[0])}/{int(ghz[7])}, H2's curve of {len(curve)} points and "
              f"its minimum {vqe[0]:.6f} Ha by QVQE, {len(m)} times of the spin chain, the best portfolio of {make_demo.PICK} "
              f"assets by QAOA ({chosen}); the file is what make_demo.py writes")
    print("PASS")


if __name__ == "__main__":
    main()
