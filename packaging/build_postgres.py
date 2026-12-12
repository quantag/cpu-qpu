#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The ready-made packages of QNative for PostgreSQL (bindings/postgres), one for each major version of PostgreSQL
and each system, since a library built for one major version is not loaded by another.

    python packaging/build_postgres.py [--out DIR] [--version V] [--test] [--docker] PG...

A PG is a major version (16: /usr/lib/postgresql/16/bin/pg_config, or C:\\Program Files\\PostgreSQL\\16) or the path
of a pg_config. For each, in DIR:

    qnative-postgres-pg16-linux-x86_64.tar.gz     qnative.so, qnative.control, qnative--*.sql, install.sh, examples/
    qnative-postgres-pg16-linux-aarch64.tar.gz    the same, built on ARM64
    qnative-postgres-pg16-windows-x64.zip         lib\\qnative.dll, share\\extension\\..., install.cmd

The names have no release version, so that .../releases/latest/download/<name> is always the latest; the version is
in each package's README.txt.

--test    unpacks each package, installs it with its own installer (install.sh, install.cmd) into that PostgreSQL,
          and runs tests/test_postgres.py against what is installed (QNATIVE_PG_INSTALLED=1): every function on a
          real server. Needs the right to write into PostgreSQL's directories (root or sudo; an administrator).
--docker  (Linux) also installs each package in the official image postgres:<major> and calls the functions there.

Needs CMake, a C compiler, and for each PostgreSQL its server headers (Linux: postgresql-server-dev-NN; Windows:
the installer's PostgreSQL, or its zip of binaries, which have them)."""
import argparse, hashlib, os, platform, re, shutil, subprocess, sys, tarfile, tempfile, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "bindings", "postgres")
SCRIPTS = sorted(f for f in os.listdir(SRC) if f.startswith("qnative--") and f.endswith(".sql"))
PARTS = os.path.join(ROOT, "packaging", "postgres")
WIN = os.name == "nt"
IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
SUDO = [] if IS_ROOT or WIN else ["sudo", "-n"]


def out(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()


def pg_config_of(pg):
    """pg_config for a major version or a path."""
    if not pg.isdigit():
        return pg
    for c in (f"/usr/lib/postgresql/{pg}/bin/pg_config", f"/usr/pgsql-{pg}/bin/pg_config",
              rf"C:\Program Files\PostgreSQL\{pg}\bin\pg_config.exe"):
        if os.path.exists(c):
            return c
    sys.exit(f"PostgreSQL {pg}: no pg_config (give its path)")


def fill(name, values, crlf=False):
    text = open(os.path.join(PARTS, name), encoding="utf-8").read().replace("\r\n", "\n")
    for k, v in values.items():
        text = text.replace(f"__{k}__", v)
    assert "__" not in re.sub(r"__pycache__", "", text), re.findall(r"__\w+__", text)
    return text.replace("\n", "\r\n") if crlf else text


def build(pg_config, version, outdir, work):
    """One package: its path and the PostgreSQL's major version."""
    major = re.search(r"(\d+)", out([pg_config, "--version"])).group(1)
    b = os.path.join(work, f"build{major}")
    for cmd in (["cmake", "-S", SRC, "-B", b, "-DCMAKE_BUILD_TYPE=Release", f"-DPG_CONFIG={pg_config}"],
                ["cmake", "--build", b, "--config", "Release"]):
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode:
            errors = [l for l in (p.stdout + p.stderr).splitlines() if re.search(r"error|Error|undefined|unresolved", l)]
            sys.exit(f"PostgreSQL {major}: {' '.join(cmd[:3])} failed:\n" + "\n".join(errors[:40] or (p.stdout + p.stderr).splitlines()[-40:]))
    lib = None
    for base, _, files in os.walk(b):
        if ("qnative.dll" if WIN else "qnative.so") in files:
            lib = os.path.join(base, "qnative.dll" if WIN else "qnative.so")
    assert lib, f"no library in {b}"
    arch = {"AMD64": "x64", "x86_64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}.get(platform.machine(), platform.machine())
    system = f"windows-{arch}" if WIN else f"linux-{arch}"
    name = f"qnative-postgres-pg{major}-{system}"
    stage = os.path.join(work, name)
    shutil.rmtree(stage, ignore_errors=True)
    values = {"MAJOR": major, "VERSION": version, "ARCH": arch, "SYSTEM": "Windows, 64-bit" if WIN else f"Linux {arch}"}
    if WIN:
        os.makedirs(os.path.join(stage, "lib"))
        os.makedirs(os.path.join(stage, "share", "extension"))
        shutil.copy(lib, os.path.join(stage, "lib", "qnative.dll"))
        for f in ["qnative.control"] + SCRIPTS:
            shutil.copy(os.path.join(SRC, f), os.path.join(stage, "share", "extension", f))
        open(os.path.join(stage, "install.cmd"), "w", encoding="ascii", newline="").write(fill("install.cmd", values, crlf=True))
        values["INSTALL"] = (f"Right-click install.cmd and choose \"Run as administrator\". It copies the files into\n"
                             f"C:\\Program Files\\PostgreSQL\\{major} (another folder: install.cmd \"folder\" in a command prompt).\n"
                             f"Or copy the folders lib and share into PostgreSQL's folder yourself.")
        values["FILES"] = ("lib\\qnative.dll                        the extension's library, libqarm inside\n"
                           "share\\extension\\qnative.control       the extension's description for PostgreSQL\n"
                           "share\\extension\\qnative--*.sql        its SQL functions, a script for each version\n"
                           "install.cmd                            copies them into PostgreSQL's folder")
    else:
        os.makedirs(stage)
        shutil.copy(lib, os.path.join(stage, "qnative.so"))
        subprocess.run(["strip", "--strip-unneeded", os.path.join(stage, "qnative.so")], check=False)
        for f in ["qnative.control"] + SCRIPTS:
            shutil.copy(os.path.join(SRC, f), os.path.join(stage, f))
        sh = os.path.join(stage, "install.sh")
        open(sh, "w", encoding="utf-8", newline="\n").write(fill("install.sh", values))
        os.chmod(sh, 0o755)
        values["INSTALL"] = ("    sudo ./install.sh\n\nIt copies the files into the directories of this system's PostgreSQL "
                             f"{major}\n(another one: sudo PG_CONFIG=/path/to/pg_config ./install.sh). Built on Ubuntu 22.04: for\n"
                             "Ubuntu 22.04 or later, Debian 12 or later, and the official Docker image; it needs libcurl\n"
                             "(apt install libcurl4). On other systems, build it: see the page below.")
        values["FILES"] = ("qnative.so          the extension's library, libqarm inside\n"
                           "qnative.control     the extension's description for PostgreSQL\n"
                           "qnative--*.sql      its SQL functions, a script for each version\n"
                           "install.sh          copies them into PostgreSQL's directories (--remove takes them away)")
    ex = os.path.join(ROOT, "examples", "postgres")           # the SQL examples: algorithms, optimization, ...
    os.makedirs(os.path.join(stage, "examples"))
    for f in sorted(os.listdir(ex)):
        if f.endswith(".sql") or f == "README.md":
            shutil.copy(os.path.join(ex, f), os.path.join(stage, "examples", f))
    values["FILES"] += ("\nexamples\\*.sql                         SQL to learn from: first steps, the textbook algorithms,\n"
                        "                                       optimization, chemistry, finance, machine learning"
                        if WIN else
                        "\nexamples/*.sql      SQL to learn from: first steps, the textbook algorithms, optimization,\n"
                        "                    chemistry, finance, machine learning (psql -f examples/01_first_steps.sql)")
    readme = fill("README.txt", values, crlf=WIN)
    open(os.path.join(stage, "README.txt"), "w", encoding="utf-8", newline="").write(readme)
    shutil.copy(os.path.join(ROOT, "LICENSE"), os.path.join(stage, "LICENSE.txt" if WIN else "LICENSE"))
    os.makedirs(outdir, exist_ok=True)
    if WIN:
        path = os.path.join(outdir, name + ".zip")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for base, _, files in os.walk(stage):
                for f in sorted(files):
                    full = os.path.join(base, f)
                    z.write(full, os.path.join(name, os.path.relpath(full, stage)).replace("\\", "/"))
    else:
        path = os.path.join(outdir, name + ".tar.gz")
        with tarfile.open(path, "w:gz") as t:
            t.add(stage, arcname=name, filter=lambda i: (setattr(i, "uid", 0), setattr(i, "gid", 0), setattr(i, "uname", "root"),
                                                           setattr(i, "gname", "root"), i)[-1])
    return path, major


def test(path, pg_config, major, work):
    """The package as a user gets it: unpacked, installed by its installer, then the whole test on a real server."""
    d = os.path.join(work, f"unpacked{major}")
    shutil.rmtree(d, ignore_errors=True)
    if WIN:
        zipfile.ZipFile(path).extractall(d)
        top = os.path.join(d, os.listdir(d)[0])
        pg_home = os.path.dirname(os.path.dirname(pg_config))
        installer = ["cmd", "/c", os.path.join(top, "install.cmd"), pg_home]
        remove = [os.path.join(pg_home, "lib", "qnative.dll")] + \
                 [os.path.join(pg_home, "share", "extension", f) for f in ["qnative.control"] + SCRIPTS]
    else:
        with tarfile.open(path) as t:
            t.extractall(d)
        top = os.path.join(d, os.listdir(d)[0])
        installer = SUDO + ["env", f"PG_CONFIG={pg_config}", os.path.join(top, "install.sh")]
        remove = None
    env = dict(os.environ, QNATIVE_NO_PAUSE="1")
    p = subprocess.run(installer, capture_output=True, text=True, env=env)
    assert p.returncode == 0 and "is installed" in p.stdout, (p.stdout, p.stderr)
    try:
        p = subprocess.run([sys.executable, "-m", "tests.test_postgres"], cwd=ROOT, capture_output=True, text=True,
                           env=dict(env, QNATIVE_PG_CONFIG=pg_config, QNATIVE_PG_INSTALLED="1"))
        lines = p.stdout.strip().splitlines()
        assert p.returncode == 0 and lines and lines[-1] == "PASS", p.stdout[-3000:] + p.stderr[-3000:]
        first = [l for l in lines if l.startswith("1) ")][0]
        assert "from the files a package's installer" in first, first
        return [l for l in lines if re.match(r"\d+a?\) ", l)]
    finally:
        if WIN:
            for f in remove:
                if os.path.exists(f):
                    os.remove(f)
        else:
            subprocess.run(SUDO + ["env", f"PG_CONFIG={pg_config}", os.path.join(top, "install.sh"), "--remove"], capture_output=True)


H2 = ("II -1.052373245772859; IZ 0.39793742484318045; ZI -0.39793742484318045; ZZ -0.01128010425623538; "
      "XX 0.18093119978423156; II 0.7199689944489797")


def docker(path, major):
    """The package in the official image postgres:<major>, as someone who runs PostgreSQL in Docker installs it."""
    name = f"qnative-pg{major}"
    sh = lambda *cmd, **kw: subprocess.run(list(cmd), capture_output=True, text=True, **kw)
    sh("docker", "rm", "-f", name)
    p = sh("docker", "run", "-d", "--name", name, "-e", "POSTGRES_PASSWORD=test", f"postgres:{major}")
    assert p.returncode == 0, p.stderr
    try:
        assert sh("docker", "cp", path, f"{name}:/tmp/q.tar.gz").returncode == 0
        p = sh("docker", "exec", name, "sh", "-c", "apt-get update -q >/dev/null 2>&1 && apt-get install -y -q libcurl4 >/dev/null 2>&1; "
               "cd /tmp && tar xzf q.tar.gz && ./qnative-postgres-*/install.sh")
        assert p.returncode == 0 and "is installed" in p.stdout, (p.stdout, p.stderr)
        sql = ["-c", "CREATE EXTENSION qnative", "-c", "SELECT qnative()", "-c", "SELECT sum(count) FROM qcounts('h 0; cx 0 1', 1000)",
               "-c", f"SELECT round(energy::numeric, 6) FROM qvqe('{H2}', 'ry 0 p0; x 1; cx 0 1')"]
        for _ in range(60):                       # the image starts its server twice: once to set it up
            p = sh("docker", "exec", name, "psql", "-U", "postgres", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", *sql)
            if p.returncode == 0 or "already exists" in p.stderr:
                break
            subprocess.run(["sleep", "1"])
        lines = p.stdout.strip().splitlines()
        assert p.returncode == 0 and "QNative for PostgreSQL" in lines[0] and lines[1:] == ["1000", "-1.137306"], (p.stdout, p.stderr)
        return out(["docker", "exec", name, "psql", "-U", "postgres", "-X", "-A", "-t", "-c", "SHOW server_version"])
    finally:
        sh("docker", "rm", "-f", name)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default="dist")
    ap.add_argument("--version", default="dev")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--docker", action="store_true")
    ap.add_argument("pg", nargs="+")
    a = ap.parse_args()
    outdir = os.path.abspath(a.out)
    work = tempfile.mkdtemp(prefix="qnpkg", dir=os.environ.get("RUNNER_TEMP"))
    try:
        for pg in a.pg:
            pg_config = pg_config_of(pg)
            path, major = build(pg_config, a.version, outdir, work)
            digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
            names = zipfile.ZipFile(path).namelist() if WIN else tarfile.open(path).getnames()
            print(f"{os.path.basename(path)}: {os.path.getsize(path) // 1024} KB, {len([n for n in names if not n.endswith('/')])} entries, "
                  f"for {out([pg_config, '--version'])}; sha256 {digest}", flush=True)
            if a.test:
                for line in test(path, pg_config, major, work):
                    print("   " + line[:150] + ("..." if len(line) > 150 else ""), flush=True)
                print(f"   PASS: installed by its own installer, every function on PostgreSQL {major}", flush=True)
            if a.docker and not WIN:
                print(f"   PASS in the image postgres:{major} (PostgreSQL {docker(path, major)}): install.sh, CREATE EXTENSION, "
                      "a circuit, VQE", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
