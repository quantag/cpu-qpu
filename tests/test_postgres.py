# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""QNative for PostgreSQL (bindings/postgres): the extension "qnative" on a real PostgreSQL server.

The test builds the extension for the PostgreSQL it finds, starts a server of its own in a temporary directory
(a new cluster; a Unix socket and no network on Linux, localhost on Windows), and calls the functions with psql as
a client would. On Windows the extension is built with Visual Studio against the installer's PostgreSQL.

  1. The extension: CREATE EXTENSION qnative (QNATIVE_PG_INSTALLED=1: of a package that its installer has put
     into this PostgreSQL, see packaging/build_postgres.py; nothing is built. Else, when the test may install the files: as root, or with
     QNATIVE_PG_INSTALL=1, with sudo on Linux and as an administrator on Windows; QNATIVE_PG_INSTALL=0: never), else the extension's SQL script against the built library. The functions are
     the core's (bindings/core), with its names and its arguments in its order, each with a comment. A database
     that has version 1.0 (no QAOA) gets it with ALTER EXTENSION qnative UPDATE, and has then what a new one has.
  2. QNATIVE, QRAND: the versions of the headers; the backend of the server's environment is not used; one number,
     n numbers as rows, names in upper case as in Excel.
  3. QCOUNTS: a Bell pair; outcomes asked for (one that never comes has the count 0); statements on lines; angles
     such as pi/2; the simulator; an argument by name.
  4. QENERGY, QVQE: H2's energies, the Hamiltonian from a table, an energy for each row of a query; the minimum
     -1.137306 Ha by L-BFGS on exact and near it by SPSA on the simulator; a 4-parameter ansatz from a flat start.
  5. QEVOLVE: <Z(t)> = cos 2t under X, from |0> and |1>; a chain of 3 spins.
  5a. QAOA: a graph's largest cut from text; the cost from the rows of a query (the aggregate qaoa(i, j, w)), a
     problem for each group; the portfolio of the Excel demo workbook from two tables, joined back to the assets'
     names: its true best choice; on the simulator, with angles trained here and by its own measurements.
  6. What cannot run is an SQL error with the core's reason: the cases of the Excel test, and SQL's own.
  7. Settings: qnative.backend is a session's default; a quantum computer is refused until a superuser adds it to
     qnative.backends (for a session, or for the server with ALTER SYSTEM), which another role cannot do (before
     or after the library is loaded); qnative.config is a superuser's, and its file's backend is not used.
  8. The same call in Excel (the add-in under its stand-in, tests/test_excel_xll.py) and in SQL gives the same
     numbers: both are adapters of one core. QAOA's shots too.
  9. (qiskit, qiskit-aer, qiskit-ibm-runtime) The backend ibm from SQL, against tests/ibm_mock.py, a local stand-in
     for IBM's REST API: the server process sends the job over HTTP and reads the measurements back. QAOA is
     one job (its angles are found on the server).
Run: python3 -m tests.test_postgres   (Linux, Windows; cmake, a C compiler, PostgreSQL with its server headers)"""
import glob, math, os, re, shutil, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PG = os.path.join(ROOT, "bindings", "postgres")
FUNCTIONS = ["QNATIVE", "QRAND", "QCOUNTS", "QENERGY", "QVQE", "QEVOLVE", "QAOA"]
VERSION = "1.1"                                   # the extension's, and the core's QN_VERSION
H2 = [("II", -1.052373245772859), ("IZ", 0.39793742484318045), ("ZI", -0.39793742484318045),
      ("ZZ", -0.01128010425623538), ("XX", 0.18093119978423156), ("II", 0.7199689944489797)]
H2_TEXT = "; ".join(f"{p} {c!r}" for p, c in H2)
H2_ANSATZ = "ry 0 p0; x 1; cx 0 1"
EXACT = -1.137306
WIN = os.name == "nt"
EXE = ".exe" if WIN else ""
IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0


def out(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else ""


def postgres():
    """pg_config of a PostgreSQL that has its server programs and its headers here, or None."""
    def newest(pattern):
        def version(path):
            m = re.search(r"[\\/](\d+(?:\.\d+)?)[\\/]bin[\\/]", path)
            return float(m.group(1)) if m else 0.0
        return sorted(glob.glob(pattern), key=version, reverse=True)
    found = [os.environ.get("QNATIVE_PG_CONFIG")]
    if os.environ.get("PGBIN"):                   # GitHub's Windows machines name their PostgreSQL so
        found.append(os.path.join(os.environ["PGBIN"], "pg_config" + EXE))
    found += newest("/usr/lib/postgresql/*/bin/pg_config") + newest(r"C:\Program Files\PostgreSQL\*\bin\pg_config.exe")
    found += [shutil.which("pg_config")]
    for c in found:
        if not c or not os.path.exists(c):
            continue
        b, inc = out([c, "--bindir"]), out([c, "--includedir-server"])
        if all(os.path.exists(os.path.join(b, x + EXE)) for x in ("initdb", "pg_ctl", "psql")) and \
           os.path.exists(os.path.join(inc, "postgres.h")):
            return c
    return None


class Server:
    """A PostgreSQL server of the test's own: a new cluster in d, the superuser "postgres"; clients reach it through
    a Unix socket in d, on Windows through localhost."""

    def __init__(self, bindir, d, env):
        # Windows: below its dynamic ports (49152 and up), where ranges are reserved at each start (Hyper-V) and a
        # bind is then refused: "could not bind IPv4 address 127.0.0.1: Permission denied"
        self.bin, self.d, self.port = bindir, d, (24000 if WIN else 54000) + os.getpid() % 1000
        self.host = "localhost" if WIN else d
        self.as_user = {}
        if IS_ROOT:                               # a server does not run as root: as postgres, or as nobody
            import pwd
            names = [u.pw_name for u in pwd.getpwall()]
            user = "postgres" if "postgres" in names else "nobody"
            u = pwd.getpwnam(user)
            os.chown(d, u.pw_uid, u.pw_gid)
            self.as_user = {"user": user, "group": u.pw_gid, "extra_groups": []}
        self.env = dict(os.environ, **env)
        self.data = os.path.join(d, "data")
        p = subprocess.run([os.path.join(bindir, "initdb" + EXE), "-D", self.data, "-A", "trust", "-U", "postgres", "-E", "UTF8",
                            "--locale=C", "--no-sync"], capture_output=True, text=True, env=self.env, cwd=d, **self.as_user)
        assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
        where = "-c listen_addresses=localhost" if WIN else f"-c listen_addresses='' -c unix_socket_directories='{d}'"
        opts = f"{where} -c fsync=off -p {self.port}"
        # not through pipes: on Windows the server inherits them, and the wait for pg_ctl's output would never end
        p = subprocess.run([os.path.join(bindir, "pg_ctl" + EXE), "-D", self.data, "-o", opts, "-l", os.path.join(d, "log"), "-w",
                            "start"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           env=self.env, cwd=d, timeout=300, **self.as_user)
        assert p.returncode == 0, self.log()

    def log(self):
        try:
            return open(os.path.join(self.d, "log"), errors="replace").read()[-3000:]
        except OSError:
            return ""

    def stop(self):
        subprocess.run([os.path.join(self.bin, "pg_ctl" + EXE), "-D", self.data, "-m", "fast", "-w", "stop"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.env,
                       cwd=self.d, timeout=300, **self.as_user)

    def psql(self, text, role="postgres"):
        return subprocess.run([os.path.join(self.bin, "psql" + EXE), "-X", "-q", "-A", "-t", "-F", "\t", "-v", "ON_ERROR_STOP=1",
                               "-h", self.host, "-p", str(self.port), "-U", role, "-d", "postgres", "-f", "-"],
                              input=text, capture_output=True, text=True, timeout=900,
                              env=dict(os.environ, PGCLIENTENCODING="UTF8"))

    def sql(self, text, role="postgres"):
        """The rows of the statements' results (one connection: a session), as lists of strings."""
        p = self.psql(text, role)
        assert p.returncode == 0, (text, p.stdout[-1500:], p.stderr[-1500:])
        return [line.split("\t") for line in p.stdout.splitlines() if line != ""]

    def one(self, text, role="postgres"):
        rows = self.sql(text, role)
        assert len(rows) == 1 and len(rows[0]) == 1, (text, rows)
        return rows[0][0]

    def error(self, text, role="postgres"):
        """The message of the statement that fails."""
        p = self.psql(text, role)
        assert p.returncode != 0, (text, p.stdout[-1500:])
        m = re.search(r"ERROR:\s+(.*)", p.stderr)
        assert m, p.stderr
        return m.group(1)


def q(s):
    return "'" + s.replace("'", "''") + "'"


def arr(values):
    return "ARRAY[" + ", ".join(repr(float(v)) for v in values) + "]::float8[]"


def main():
    if not (sys.platform.startswith("linux") or WIN):
        print("skipped: the PostgreSQL extension is tested on Linux and on Windows")
        return
    if not shutil.which("cmake"):
        print("skipped: no cmake")
        return
    pg_config = postgres()
    if not pg_config:
        print("skipped: no PostgreSQL with its server programs and headers (Debian, Ubuntu: postgresql, "
              "postgresql-server-dev-NN; Windows: the installer's PostgreSQL)")
        return
    version, bindir = out([pg_config, "--version"]), out([pg_config, "--bindir"])
    asked = os.environ.get("QNATIVE_PG_INSTALL")
    prebuilt = os.environ.get("QNATIVE_PG_INSTALLED") == "1"     # a package's installer has put the extension there
    install = prebuilt or asked == "1" or (IS_ROOT and asked != "0")
    sudo = [] if IS_ROOT or WIN else ["sudo", "-n"]
    d = tempfile.mkdtemp(prefix="qn", dir=os.environ.get("RUNNER_TEMP"))
    srv, installed = None, []
    try:
        os.chmod(d, 0o755)                        # the server's user reads the library built here
        if WIN:                                   # an administrator's server runs with fewer rights: as one of Users
            subprocess.run(["icacls", d, "/grant", "*S-1-5-32-545:(OI)(CI)F", "/Q"], capture_output=True)
        b = os.path.join(d, "build")
        lib, compiler = None, ""
        if not prebuilt:
            p = subprocess.run(["cmake", "-S", PG, "-B", b, "-DCMAKE_BUILD_TYPE=Release", f"-DPG_CONFIG={pg_config}"],
                               capture_output=True, text=True)
            assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
            p = subprocess.run(["cmake", "--build", b, "--config", "Release"], capture_output=True, text=True)
            assert p.returncode == 0, p.stdout[-6000:] + p.stderr[-3000:]
            cache = open(os.path.join(b, "CMakeCache.txt"), errors="replace").read()
            compiler = ", " + (re.search(r"CMAKE_GENERATOR:INTERNAL=(.*)", cache) or [None, "?"])[1].strip()
            for base, _, files in os.walk(b):
                if "qnative.dll" in files or "qnative.so" in files:
                    lib = os.path.join(base, "qnative.dll" if WIN else "qnative.so").replace("\\", "/")
            assert lib, os.listdir(b)
        home = os.path.join(d, "pg")
        os.mkdir(home)
        # QARM_BACKEND in the server's environment must not reach a call: only its argument, or qnative.backend
        srv = Server(bindir, home, {"QARM_BACKEND": "simulator", "QARM_SEED": "7", "QARM_CONFIG": "",
                                    "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"})

        # 1. the extension
        scripts = sorted(f for f in os.listdir(PG) if re.fullmatch(r"qnative--[\d.]+(--[\d.]+)?\.sql", f))
        assert scripts == ["qnative--1.0--1.1.sql", "qnative--1.0.sql"], scripts
        assert f"default_version = '{VERSION}'" in open(os.path.join(PG, "qnative.control")).read()
        objects = ("SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_depend d ON d.objid = p.oid AND d.deptype = 'e' "
                   "JOIN pg_extension e ON e.oid = d.refobjid WHERE e.extname = 'qnative' ORDER BY 1;")
        if prebuilt or install:
            if not prebuilt:
                p = subprocess.run(sudo + ["cmake", "--install", b, "--config", "Release"], capture_output=True, text=True)
                assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
                installed = [f.strip() for f in re.findall(r"-- (?:Installing|Up-to-date): (.+)", p.stdout)]
                assert len(installed) == 2 + len(scripts), p.stdout
            # a database that has 1.0: no QAOA until ALTER EXTENSION ... UPDATE, then what a new database has
            srv.sql("CREATE EXTENSION qnative VERSION '1.0';")
            old = [r[0] for r in srv.sql(objects)]
            assert srv.one("SELECT extversion FROM pg_extension WHERE extname = 'qnative';") == "1.0" and not [f for f in old if "qaoa" in f], old
            assert "qaoa" in srv.error("SELECT * FROM qaoa('0 -1');")
            srv.sql("ALTER EXTENSION qnative UPDATE;")
            updated = [r[0] for r in srv.sql(objects)]
            assert srv.one("SELECT extversion FROM pg_extension WHERE extname = 'qnative';") == VERSION
            assert srv.sql("SELECT bits, cost FROM qaoa('0 -1');") == [["1", "-1"]]
            srv.sql("DROP EXTENSION qnative;")
            assert srv.sql("SELECT 1 FROM pg_proc WHERE proname LIKE 'qaoa%' UNION ALL SELECT 1 FROM pg_type WHERE typname = 'qaoa_result';") == []
            srv.sql("CREATE EXTENSION qnative;")
            assert srv.one("SELECT extversion FROM pg_extension WHERE extname = 'qnative';") == VERSION
            assert [r[0] for r in srv.sql(objects)] == updated and len(updated) > len(old), (old, updated)
            how = ("CREATE EXTENSION qnative, from " + ("the files a package's installer put into this PostgreSQL" if prebuilt else
                   "the installed library, control file and scripts") + f"; version 1.0 updated to {VERSION} has the same {len(updated)} functions")
        else:
            for name in ("qnative--1.0.sql", "qnative--1.0--1.1.sql"):
                script = open(os.path.join(PG, name)).read()
                srv.sql(re.sub(r"^\\echo .*$", "", script, flags=re.M).replace("MODULE_PATHNAME", lib))
            how = "the extension's scripts against the built library (not installed: QNATIVE_PG_INSTALL=1 for CREATE EXTENSION)"
        core = open(os.path.join(ROOT, "bindings", "core", "qnative_core.c")).read()
        table = dict((n, [a.strip("[]") for a in args.split(",")])
                     for n, args in re.findall(r'\{"(Q[A-Z]+)", \d, "([^"]*)"', core))
        assert list(table) == FUNCTIONS, table
        rows = srv.sql("SELECT proname, pronargs, array_to_string(proargnames, ','), obj_description(oid, 'pg_proc') IS NOT NULL "
                       "FROM pg_proc WHERE proname IN (%s) AND prokind = 'f' ORDER BY proname, pronargs;" % ", ".join(q(f.lower()) for f in FUNCTIONS))
        agg = srv.sql("SELECT pg_get_function_identity_arguments(oid), obj_description(oid, 'pg_proc') IS NOT NULL FROM pg_proc "
                      "WHERE proname = 'qaoa' AND prokind = 'a';")
        assert agg == [["i integer, j integer, w double precision", "t"]], agg
        assert sorted(set(r[0] for r in rows)) == sorted(f.lower() for f in FUNCTIONS) and all(r[3] == "t" for r in rows), rows
        for name, nargs, names, _ in rows:
            sql_args = names.split(",")[:int(nargs)]
            if name == "qrand":                   # rows and columns are a sheet's: one number, or n as rows
                assert sql_args in (["backend"], ["n", "backend"]), sql_args
            else:
                assert sql_args == table[name.upper()], (name, sql_args, table[name.upper()])
        print(f"1) {version}{' (Windows' + compiler + ')' if WIN else ''}: {how}; the functions are the core's {', '.join(FUNCTIONS)}, with its arguments in its "
              "order (QRAND: one number, or n as rows; QAOA also as an aggregate over rows), each with a comment")

        # 2. QNATIVE, QRAND
        hdr = open(os.path.join(ROOT, "include", "qarm_isa.h")).read()
        isa = ".".join(re.search(rf"#define QARM_ISA_VERSION_{k} (\d+)", hdr).group(1) for k in ("MAJOR", "MINOR"))
        rt = open(os.path.join(ROOT, "include", "qarm_rt.h")).read()
        ver = ".".join(re.search(rf"#define QARM_LIB_VERSION_{k} (\d+)", rt).group(1) for k in ("MAJOR", "MINOR", "PATCH"))
        info = srv.one("SELECT qnative();")
        assert info == f"QNative for PostgreSQL {VERSION} (libqarm {ver}, QISA {isa}); backend exact: exact results on this computer; config: none", info
        assert "backend simulator: measurements sampled on this computer" in srv.one("SELECT QNATIVE('simulator');")
        one = float(srv.one("SELECT QRAND();"))
        many = [float(r[0]) for r in srv.sql("SELECT * FROM qrand(12);")]
        sim = [float(r[0]) for r in srv.sql("SELECT * FROM qrand(4, 'simulator');")]
        per_row = [float(r[0]) for r in srv.sql("SELECT qrand() FROM generate_series(1, 5);")]
        assert 0 <= one < 1 and len(set(many)) == 12 and all(0 <= v < 1 for v in many + sim + per_row), (one, many)
        assert len(sim) == 4 and len(set(per_row)) == 5, (sim, per_row)
        assert "QRAND" in srv.error("SELECT * FROM qrand(0);")
        print(f"2) QNATIVE: libqarm {ver}, QISA {isa}; the environment's backend is not used; QRAND: one number, "
              "12 as rows, one for each row of a query; QNATIVE and QRAND in upper case as in Excel")

        # 3. QCOUNTS
        bell = srv.sql("SELECT * FROM qcounts('h 0; cx 0 1', 2000);")
        ghz = srv.sql("SELECT * FROM QCOUNTS('h 0; cx 0 1; cx 1 2', outcomes => ARRAY['000', '111', '11', NULL, '']);")
        lines = srv.sql("SELECT outcome, count FROM qcounts(E'gate qubit qubit\\nh 0\\ncx 0 1\\ncx 1 2') ORDER BY outcome;")
        sim = srv.sql("SELECT * FROM qcounts('ry 0 pi/2; CNOT q0 q1', 400, 'simulator');")
        ones = srv.sql(f"SELECT * FROM qcounts('rx 1 {math.pi!r}; x 0', 10);")
        named = srv.sql("SELECT sum(count) FROM qcounts('h 0', backend => 'simulator', shots => 64);")
        counts = dict((o, int(c)) for o, c in bell)
        assert sorted(counts) == ["00", "11"] and sum(counts.values()) == 2000 and abs(counts["00"] - 1000) < 150, bell
        g = dict((o, int(c)) for o, c in ghz)
        assert list(g) == ["000", "111", "11"] and g["000"] + g["111"] == 1000 and g["11"] == 0, ghz
        assert [r[0] for r in lines] == ["000", "111"] and sum(int(r[1]) for r in lines) == 1000, lines
        assert sorted(r[0] for r in sim) == ["00", "11"] and sum(int(r[1]) for r in sim) == 400, sim
        assert ones == [["11", "10"]] and named == [["64"]], (ones, named)
        print(f"3) QCOUNTS: a Bell pair {counts['00']}/{counts['11']}; GHZ's outcomes asked for (011 never comes: 0; a "
              "NULL and an empty one give no row); statements on lines with a heading; pi/2; the simulator; "
              "arguments by name")

        # 4. QENERGY, QVQE
        srv.sql("CREATE TABLE h2 (pauli text, coeff float8); INSERT INTO h2 VALUES %s;" %
                ", ".join(f"({q(p)}, {c!r})" for p, c in H2))
        from_table = "(SELECT string_agg(pauli || ' ' || coeff, '; ') FROM h2)"
        curve = [float(srv.one(f"SELECT qenergy({q(H2_TEXT)}, {q(H2_ANSATZ)}, {arr([t])});")) for t in (0, -2.918398, math.pi)]
        tab = float(srv.one(f"SELECT qenergy({from_table}, {q(H2_ANSATZ)}, {arr([-2.918398])});"))
        none = float(srv.one("SELECT qenergy('ZZ 1', 'x 0');"))
        two = [float(r[0]) for r in srv.sql("SELECT qenergy('ZZ 1', 'ry 0 p0; ry 1 p1', ARRAY[a, 0]) FROM unnest(ARRAY[0, pi()]) AS a;")]
        scan = srv.sql(f"SELECT theta, qenergy({from_table}, {q(H2_ANSATZ)}, ARRAY[theta]) FROM generate_series(-3.2, -2.6, 0.1) AS theta;")
        noisy = [float(r[0]) for r in srv.sql(f"SELECT qenergy({q(H2_TEXT)}, {q(H2_ANSATZ)}, {arr([-2.918398])}, 4000, 'simulator') "
                                              "FROM generate_series(1, 2);")]      # measured: each call anew
        assert abs(curve[0] - 0.474750702619) < 1e-9 and abs(curve[1] - EXACT) < 1e-6 and abs(tab - curve[1]) < 1e-12, (curve, tab)
        assert none == -1 and two == [1.0, -1.0] and len(scan) == 7 and min(float(r[1]) for r in scan) > EXACT - 1e-9, (none, two, scan)
        assert all(abs(v - EXACT) < 0.08 for v in noisy) and noisy[0] != noisy[1], noisy
        vqe = srv.sql(f"SELECT energy, parameters[1], array_length(parameters, 1) FROM qvqe({from_table}, {q(H2_ANSATZ)});")[0]
        flat = srv.sql("SELECT energy, array_length(parameters, 1) FROM qvqe('ZZ 1; XI 0.5; IX 0.5', 'ry 0 p0; ry 1 p1; cx 0 1; ry 0 p2; ry 1 p3');")[0]
        spsa = float(srv.one(f"SELECT (qvqe({q(H2_TEXT)}, {q(H2_ANSATZ)}, NULL, 'simulator')).energy;"))
        short = float(srv.one(f"SELECT energy FROM qvqe({q(H2_TEXT)}, {q(H2_ANSATZ)}, ARRAY[1.5], 'exact', 2);"))
        assert abs(float(vqe[0]) - EXACT) < 1e-6 and abs(float(vqe[1]) + 2.918) < 1e-3 and vqe[2] == "1", vqe
        assert abs(float(flat[0]) + math.sqrt(2)) < 1e-6 and flat[1] == "4", flat
        assert abs(spsa - EXACT) < 0.08 and EXACT - 1e-9 < short < 0.48, (spsa, short)
        print(f"4) QENERGY: H2 at three angles (E(0) = {curve[0]:.6f}, the minimum {curve[1]:.6f} Ha), its Hamiltonian "
              f"from a table, an energy for each of {len(scan)} rows; QVQE: {float(vqe[0]):.6f} Ha at theta = "
              f"{float(vqe[1]):.4f} on exact, {spsa:.3f} on the simulator (SPSA); 4 parameters from a flat start: "
              f"{float(flat[0]):.6f}")

        # 5. QEVOLVE
        ts = [0, 0.25, 0.5, 0.75, 1, 1.25]
        z = srv.sql(f"SELECT t, value FROM qevolve('X 1', 'Z', {arr(ts)});")
        down = float(srv.one("SELECT value FROM qevolve('X 1', 'Z', ARRAY[0.5], '1');"))
        chain = srv.sql("SELECT value FROM qevolve('ZZI -1; IZZ -1; XII -0.7; IXI -0.7; IIX -0.7', 'ZII 0.5; IIZ 0.5', "
                        "ARRAY[0, 1, 2], '000', 1e-4);")
        assert [float(r[0]) for r in z] == ts and all(abs(float(r[1]) - math.cos(2 * t)) < 1e-9 for r, t in zip(z, ts)), z
        assert abs(down + math.cos(1.0)) < 1e-9 and abs(float(chain[0][0]) - 1) < 1e-9 and len(chain) == 3 and abs(float(chain[1][0])) < 1, (down, chain)
        print("5) QEVOLVE: a row (t, value) for each time, <Z(t)> = cos 2t under X; from |1> its negative; a chain of 3 spins")

        # 5a. QAOA
        sys.path.insert(0, os.path.join(ROOT, "bindings", "excel"))
        import make_demo
        CUT = "0 1 2; 1 2 2; 2 3 2; 3 0 2; 0 2 2;  0 -3; 1 -2; 2 -3; 3 -2"      # the largest cut of 4 vertices, 5 edges
        cut = srv.sql(f"SELECT * FROM qaoa({q(CUT)});")[0]
        assert cut[0] in ("0101", "1010") and float(cut[1]) == -4 and float(cut[2]) > 0.2 and float(cut[3]) < -3.5, cut
        assert cut[4] == ("{0,2}" if cut[0] == "0101" else "{1,3}"), cut
        named = srv.sql("SELECT bits, cost FROM qaoa(cost => 'ZZII 0.5; IZZI 0.5; IIZZ 0.5; ZIIZ 0.5; IZIZ 0.5', shots => 500, layers => 2);")[0]
        assert named[0] in ("0101", "1010") and abs(float(named[1]) + 1.5) < 1e-12, named
        # the cost from rows: two problems in one table, one answer for each group; no rows: NULL
        folio = make_demo.portfolio_rows()
        n = len(make_demo.ASSETS)
        best, at = min((sum(w * (b >> i & 1) * (b >> j & 1) for i, j, w in folio), b) for b in range(1 << n))
        edges = [(0, 1), (1, 2), (2, 3), (3, 0), (0, 2)]
        values = ["('cut', %d, %d, 2)" % e for e in edges] + ["('cut', %d, %d, -1)" % (v, v) for e in edges for v in e] + \
                 ["('portfolio', %d, %d, %r)" % r for r in folio]
        make = "CREATE TEMP TABLE costs (problem text, i int, j int, w float8); INSERT INTO costs VALUES " + ", ".join(values) + "; "
        groups = srv.sql(make + "SELECT problem, (qaoa(i, j, w)).* FROM costs GROUP BY problem ORDER BY problem;")
        none = srv.sql(make + "SELECT (qaoa(i, j, w)).bits IS NULL, count(*) FROM costs WHERE problem = 'none';")
        assert [g[0] for g in groups] == ["cut", "portfolio"] and none == [["t", "0"]], (groups, none)
        assert groups[0][1] in ("0101", "1010") and float(groups[0][2]) == -4, groups[0]     # a vertex's -1 for each of its edges
        pf = groups[1]
        ones = [int(v) for v in pf[5].strip("{}").split(",")]
        assert int(pf[1], 2) == at and abs(float(pf[2]) - best) < 1e-9 and ones == [i for i in range(n) if at >> i & 1], (pf, best)
        # the portfolio as a database has it: assets and covariances in tables, the answer joined back to the names
        cov = [(i, j, make_demo.CORRELATION[i][j] * make_demo.ASSETS[i][2] * make_demo.ASSETS[j][2]) for i in range(n) for j in range(i, n)]
        tables = ("CREATE TEMP TABLE assets (id int, name text, ret float8); INSERT INTO assets VALUES "
                  + ", ".join("(%d, %s, %r)" % (i, q(a[0]), a[1]) for i, a in enumerate(make_demo.ASSETS))
                  + "; CREATE TEMP TABLE covariance (i int, j int, c float8); INSERT INTO covariance VALUES "
                  + ", ".join("(%d, %d, %r)" % c for c in cov) + "; ")
        risk, penalty, pick = make_demo.RISK, make_demo.PENALTY, make_demo.PICK
        names = srv.sql(tables + f"""
            WITH cost AS (
                SELECT a.id AS i, a.id AS j, {risk} * c.c - a.ret + {penalty} * (1 - 2 * {pick}) AS w
                FROM assets a JOIN covariance c ON c.i = a.id AND c.j = a.id
                UNION ALL
                SELECT c.i, c.j, 2 * {risk} * c.c + 2 * {penalty} FROM covariance c WHERE c.i < c.j),
            best AS (SELECT qaoa(i, j, w) AS r FROM cost)
            SELECT a.name, (best.r).cost FROM best JOIN assets a ON a.id = ANY((best.r).ones) ORDER BY a.id;""")
        chosen = [make_demo.ASSETS[i][0] for i in range(n) if at >> i & 1]
        assert [r[0] for r in names] == chosen and all(abs(float(r[1]) - best) < 1e-6 for r in names), (names, chosen, best)
        sim = srv.sql(f"SELECT bits, cost FROM qaoa({q(CUT)}, shots => 400, backend => 'simulator');")[0]
        spsa = srv.sql(f"SELECT bits, cost, mean FROM qaoa({q(CUT)}, 2, 400, 'simulator', 40);")[0]
        session = srv.sql(make + "SET qnative.backend = 'simulator'; SELECT (qaoa(i, j, w)).cost FROM costs WHERE problem = 'cut';")[0]
        assert sim[0] in ("0101", "1010") and float(sim[1]) == -4 and float(spsa[1]) <= -3 and float(session[0]) == -4, (sim, spsa, session)
        print(f"5a) QAOA: the largest cut of a graph (4 of 5 edges, in {float(cut[2]):.0%} of the shots, the vertices {cut[4]}); "
              f"from the rows of a query, a problem for each group, no rows: NULL; the portfolio from tables of assets and "
              f"covariances: {', '.join(chosen)}, the best there is; on the simulator, trained here and by its own measurements")

        # 6. refusals, as SQL errors
        cases = (("SELECT * FROM qcounts('hh 0')", ("unknown gate", "hh")), ("SELECT * FROM qcounts('cx 0')", ("cx takes 2 qubits",)),
                 ("SELECT * FROM qcounts('ry 0 abc')", ("not an angle",)), ("SELECT * FROM qcounts('cx 0 0')", ("QCIRC refused",)),
                 ("SELECT * FROM qcounts('h 0', 0)", ("shots",)), ("SELECT * FROM qcounts('h 0', 10, 'aer')", ("backend", "aer")),
                 ("SELECT * FROM qcounts('h 0', 10, 'ibm')", ("ibm", "qnative.backends")), ("SELECT * FROM qcounts(NULL)", ("circuit",)),
                 ("SELECT qenergy('ZZ 1; X 1', 'x 0')", ("2 and 1 qubits",)),
                 ("SELECT qenergy('ZZ 1 more', 'x 0')", ("Pauli string and a coefficient",)),
                 ("SELECT qenergy('ZZ 1', 'ry 0 p0; ry 1 p1', ARRAY[0, 0, 0])", ("3 columns", "2 parameters")),
                 ("SELECT qenergy('ZZ 1', 'ry 5 p0', ARRAY[0])", ("ansatz, operation 1",)),
                 ("SELECT qenergy('ZZ 1', 'ry 0 p0')", ("parameters",)),
                 ("SELECT * FROM qevolve('X 1', 'ZZ', ARRAY[1])", ("2 qubits", "1")),
                 ("SELECT * FROM qevolve('X 1', 'Z', ARRAY[1], '12')", ("initial",)),
                 ("SELECT * FROM qevolve('X 1', 'Z', NULL)", ("times",)),
                 ("SELECT * FROM qaoa('0 1 1', 0)", ("layers",)), ("SELECT * FROM qaoa('0 1 1', 3, 0)", ("shots",)),
                 ("SELECT * FROM qaoa('XZ 1')", ("only I and Z",)), ("SELECT * FROM qaoa('II 3')", ("the same for every x",)),
                 ("SELECT * FROM qaoa('0 21 1')", ("22 variables", "up to 20")), ("SELECT * FROM qaoa(NULL)", ("cost",)),
                 ("SELECT * FROM qaoa('0 25 1', 1, 10, 'simulator', 5)", ("26 variables", "24")),
                 ("SELECT * FROM qaoa('0 1 1', backend => 'ibm')", ("ibm", "qnative.backends")),
                 # SQL's own
                 ("SELECT qenergy('ZZ 1', 'ry 0 p0', ARRAY[0, 1])", ("2 energies", "one energy")),
                 ("SELECT qenergy('ZZ 1', 'ry 0 p0', ARRAY[NULL]::float8[])", ("not a number",)),
                 ("SELECT * FROM qcounts('h 0', outcomes => ARRAY['0', 'abc'])", ("abc", "not an outcome")),
                 ("SELECT qenergy('ZZ 1', 'x 0', ARRAY[[[1.0]]])", ("one or two dimensions",)),
                 ("SELECT * FROM qvqe('ZZ 1', 'ry 0 p0', ARRAY[1, 2])", ("start", "1 number")),
                 ("SELECT qaoa(i, j, w) FROM (VALUES (0, -1, 1.0)) t(i, j, w)", ("cost, row 1",)),
                 ("SELECT qaoa(i, j, w) FROM (VALUES (0, 1, 'NaN'::float8)) t(i, j, w)", ("cost",)),
                 ("SELECT qaoa(i, j, w) FROM (VALUES (0, 64, 1.0)) t(i, j, w)", ("above 63",)))
        for text, words in cases:
            msg = srv.error(text + ";")
            assert all(w in msg for w in words), (text, msg)
        assert srv.one("SELECT 1;") == "1"         # the server is as it was
        print(f"6) {len(cases)} calls that cannot run are SQL errors with the reason: the Excel test's (gates, operands, "
              "shots, backends, mismatched tables) and SQL's own (two sets of parameters, a NULL, a bad outcome)")

        # 7. settings
        srv.sql("CREATE ROLE alice LOGIN;")
        assert 0 <= float(srv.one("SELECT qrand();", "alice")) < 1
        assert "backend simulator" in srv.sql("SET qnative.backend = 'simulator'; SELECT qnative();", "alice")[-1][0]
        assert "backend exact" in srv.sql("SET qnative.backend = 'simulator'; SELECT qnative('exact');", "alice")[-1][0]
        ibm = "SELECT * FROM qcounts('h 0', 10, 'ibm');"
        early = srv.error("SET qnative.backends = 'exact,simulator,ibm'; " + ibm, "alice")       # before the library is loaded
        late = srv.error("SELECT qnative(); SET qnative.backends = 'exact,simulator,ibm'; " + ibm, "alice")
        assert ("not enabled" in early or "permission denied" in early) and "permission denied" in late, (early, late)
        assert "permission denied" in srv.error("SELECT qnative(); SET qnative.config = '/tmp/x.json';", "alice")
        assert "not enabled" in srv.error("SET qnative.backend = 'ibm'; SELECT qrand();", "alice")
        assert "exact" in srv.error("SET qnative.backends = 'simulator'; SELECT qrand();")           # a superuser's list
        reached = srv.error("SET qnative.backends = 'exact,simulator,ibm'; " + ibm)                   # a superuser: libqarm's answer
        assert "ibm" in reached and "not enabled" not in reached, reached
        refused = srv.error(f"SET qnative.backends = 'exact,ibm'; SELECT * FROM qvqe({q(H2_TEXT)}, {q(H2_ANSATZ)}, NULL, 'ibm');")
        assert "iterations" in refused, refused
        load = "LOAD 'qnative';" if install else f"LOAD {q(lib)};"     # ALTER SYSTEM knows the setting once the library is loaded
        srv.sql(load + " ALTER SYSTEM SET qnative.backends = 'exact,simulator,ibm'; SELECT pg_reload_conf();")
        for _ in range(50):                       # the server's processes read the file again
            if srv.sql("SELECT qnative(); SHOW qnative.backends;", "alice")[-1][0].endswith("ibm"):
                break
            time.sleep(0.1)
        whole = srv.error(ibm, "alice")
        assert "ibm" in whole and "not enabled" not in whole, whole
        srv.sql(load + " ALTER SYSTEM RESET qnative.backends; SELECT pg_reload_conf();")
        conf = os.path.join(home, "config.json")
        open(conf, "w").write('{"backend": "simulator", "shots": 64}\n')
        os.chmod(conf, 0o644)
        rows = srv.sql(f"SET qnative.config = {q(conf)}; SELECT qnative(); SELECT sum(count) FROM qcounts('h 0', 50); "
                       "RESET qnative.config; SELECT qnative();")
        assert "backend exact:" in rows[0][0] and rows[0][0].endswith(conf) and rows[1] == ["50"] and rows[2][0].endswith("config: none"), rows
        print("7) qnative.backend is a session's default; ibm is refused until a superuser adds it to qnative.backends "
              "(another role cannot, before or after the library is loaded) or to the whole server's with ALTER SYSTEM, then libqarm answers (no settings: "
              f"\"{reached[:60]}...\"); QVQE on ibm wants the iterations; qnative.config is a superuser's, its file's "
              "backend is not used")

        # 8. the same numbers as Excel
        from tests import test_excel_xll as X
        eb = os.path.join(d, "excel")
        subprocess.run(["cmake", "-S", X.EXCEL, "-B", eb, "-DCMAKE_BUILD_TYPE=Release"], check=True, capture_output=True)
        p = subprocess.run(["cmake", "--build", eb, "--config", "Release"], capture_output=True, text=True)
        assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
        x = X.Excel(X.find(eb, "mock_excel" + EXE), X.find(eb, "qnative.xll"), {"QARM_SEED": "7", "QARM_CONFIG": ""})
        grid = [[p_, c] for p_, c in H2]
        thetas = [-3.0, -2.918398, 0.0, 1.0, 2.5]
        chain_h = [["ZZI", -1], ["IZZ", -1], ["XII", -0.7], ["IXI", -0.7], ["IIX", -0.7]]
        x.call("QENERGY", grid, H2_ANSATZ, [[t] for t in thetas])
        x.call("QVQE", grid, H2_ANSATZ)
        x.call("QEVOLVE", chain_h, [["ZII", 0.5], ["IIZ", 0.5]], [[t] for t in ts], "000", 1e-4)
        x.call("QCOUNTS", "h 0; cx 0 1; cx 1 2", 1000, None, [["000"], ["111"], ["010"]])
        e_x, vqe_x, ev_x, c_x = x.run()
        x.call("QAOA", [list(r) for r in folio], 2, 2000)       # a process of its own, as each call from psql is
        (qa_x,) = x.run()
        qa_s = srv.sql(make + "SELECT (r).bits, (r).cost, (r).share, (r).mean FROM (SELECT qaoa(string_agg(i || ' ' || j || ' ' || w, ';'), 2, 2000) "
                       "AS r FROM costs WHERE problem = 'portfolio') s;")[0]
        assert qa_x[0][0] == qa_s[0] and abs(qa_x[0][1] - float(qa_s[1])) < 1e-12 and abs(qa_x[0][3] - float(qa_s[3])) < 1e-9, (qa_x, qa_s)
        assert qa_x[0][2] == float(qa_s[2]), (qa_x, qa_s)                                     # the same seed: the same shots
        e_s = [float(srv.one(f"SELECT qenergy({q(H2_TEXT)}, {q(H2_ANSATZ)}, {arr([t])});")) for t in thetas]
        vqe_s = srv.sql(f"SELECT energy, parameters[1] FROM qvqe({q(H2_TEXT)}, {q(H2_ANSATZ)});")[0]
        ev_s = srv.sql("SELECT value FROM qevolve('ZZI -1; IZZ -1; XII -0.7; IXI -0.7; IIX -0.7', 'ZII 0.5; IIZ 0.5', "
                       f"{arr(ts)}, '000', 1e-4);")
        c_s = srv.sql("SELECT count FROM qcounts('h 0; cx 0 1; cx 1 2', 1000, NULL, ARRAY['000', '111', '010']);")
        de = max(abs(a[0] - b_) for a, b_ in zip(e_x, e_s))
        dv = max(abs(vqe_x[0][0] - float(vqe_s[0])), abs(vqe_x[0][1] - float(vqe_s[1])))
        dt = max(abs(a[0] - float(b_[0])) for a, b_ in zip(ev_x, ev_s))
        assert de < 1e-12 and dv < 1e-9 and dt < 1e-12, (de, dv, dt)
        cx_, cs_ = [int(r[0]) for r in c_x], [int(r[0]) for r in c_s]
        assert cx_[0] + cx_[1] == 1000 and cx_[2] == 0 and cx_ == cs_, (cx_, cs_)          # the same seed: the same shots
        print(f"8) the same call in Excel and in SQL: {len(thetas)} energies of H2 differ by at most {de:.1e}, QVQE's "
              f"energy and angle by {dv:.1e}, {len(ts)} values of the spin chain by {dt:.1e}; with the same seed GHZ is "
              f"counted {cx_[0]}/{cx_[1]} in both, and QAOA's portfolio comes in {qa_x[0][2]:.1%} of the shots in both")

        # 9. a job from SQL to (a stand-in for) IBM Quantum
        try:
            import qiskit, qiskit_aer, qiskit_ibm_runtime  # noqa: F401
        except ImportError:
            print("9) skipped: qiskit, qiskit-aer and qiskit-ibm-runtime are not installed (the stand-in for IBM's API needs them)")
            print("PASS")
            return
        import json
        from tests.ibm_mock import Mock
        mock = Mock(noise=False)
        try:
            json.dump({"shots": 1000, "ibm": mock.options()}, open(conf, "w"))
            on = f"SET qnative.backends = 'exact,simulator,ibm'; SET qnative.config = {q(conf)}; "
            info = srv.sql(on + "SELECT qnative('ibm');")[0][0]
            bell = srv.sql(on + "SELECT outcome, count FROM qcounts('h 0; cx 0 1', 500, 'ibm') ORDER BY outcome;")
            jobs = [b_ for meth, path, b_ in mock.log if meth == "POST" and path == "/api/v1/jobs"]
            assert "backend ibm: " in info and "ibm_fez" in info and "quantum hardware" in info, info
            assert [r[0] for r in bell] == ["00", "11"] and sum(int(r[1]) for r in bell) == 500 and len(jobs) == 1, (bell, len(jobs))
            e = float(srv.one(on + f"SELECT qenergy({q(H2_TEXT)}, {q(H2_ANSATZ)}, {arr([-2.918398])}, 20000, 'ibm');"))
            assert abs(e - EXACT) < 0.03, e
            before = len([1 for meth, path, _ in mock.log if meth == "POST" and path == "/api/v1/jobs"])
            qa = srv.sql(on + f"SELECT bits, cost, share FROM qaoa({q(CUT)}, 2, 500, 'ibm');")[0]
            qa_jobs = len([1 for meth, path, _ in mock.log if meth == "POST" and path == "/api/v1/jobs"]) - before
            assert qa[0] in ("0101", "1010") and float(qa[1]) == -4 and float(qa[2]) > 0.15 and qa_jobs == 1, (qa, qa_jobs)
        finally:
            mock.close()
        print(f"9) on ibm (a stand-in for IBM's REST API, which checks each circuit is one the device runs): {info.split('backend ')[1].split(';')[0]}; "
              f"a Bell pair sent from SQL as one job, {bell[0][1]}/{bell[1][1]}; H2's energy measured: {e:.4f} Ha; QAOA's trained "
              f"circuit as one job: the largest cut in {float(qa[2]):.0%} of its shots")
    finally:
        if srv:
            srv.stop()
        for f in installed if not sudo else []:
            try:
                os.remove(f)
            except OSError:
                pass
        if installed and sudo:
            subprocess.run(sudo + ["rm", "-f"] + installed, capture_output=True)
        shutil.rmtree(d, ignore_errors=True)
    print("PASS")


if __name__ == "__main__":
    main()
