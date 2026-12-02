# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""libqarm's qrmi backend: Q-ARM programs on a quantum resource behind QRMI, the Quantum Resource Management
Interface (https://github.com/qiskit-community/qrmi) that HPC centres use to schedule QPUs with Slurm.

QRMI's own C library does the talking: QRMI_LIBRARY names a built libqrmi.so, or the test builds it with cargo from
QRMI_SRC (or a clone at QRMI_COMMIT). Its IBM resource runs against tests/ibm_mock.py, a local stand-in for IBM's
REST API (IAM, backends, sessions, Sampler jobs on Aer). libqarm is built without libcurl (-DQARM_NO_CURL) and
without QRMI: it loads libqrmi.so when a program asks for the device.

  1. ghz.c: GHZ on 5 qubits and Toffoli's truth table on ibm_fez through QRMI; QCAPS says qrmi; every job in the
     QRMI session libqarm acquired, released at the end.
  2. The resource from a Slurm job's environment: QRMI_JOB_QPU_RESOURCES, QRMI_JOB_QPU_TYPES and QRMI's
     <resource>_QRMI_IBM_QCS_* settings, no "options" at all; with QRMI_JOB_ACQUISITION_TOKEN (the job's session)
     libqarm runs in it and leaves it open.
  3. Dynamic circuits: feedforward.c and ghz_dynamic.c (PARITY) every shot right.
  4. U then U^-1 on 7 qubits routed on ibm_fez's heavy hex: every shot its input.
  5. h2_vqe.c on ibm_fez's calibrated errors: within 20 mHa, each QEXPECTN batch one QRMI task.
  6. Errors: no library, a library that is not QRMI, no resource, a Pasqal resource, a wrong API key: QCIRC refused
     (W0 = 2) with the reason.
  7. (Linux, with QARM_QEMU) the AArch64 binary of ghz.c under qemu-aarch64 with libqarm-qemu.so, through QRMI.
Run: python3 -m tests.test_qrmi"""
import json, os, re, shutil, subprocess, sys, tempfile, urllib.request

from tests.test_libqarm import (ROOT, INC, LIB, GHZ, H2, FEEDFORWARD, GHZ_DYNAMIC, ROUTE, EXACT, compiler, sh,
                                feedforward_ok, ghz_dynamic_ok, numbers)

QRMI_COMMIT = "3c65a4dc81f5cbf1a06a5130b4c34d10b757039a"   # QRMI 0.28.1, as in README-qrmi.md
QRMI_REPO = "https://github.com/qiskit-community/qrmi.git"
SO = ".dylib" if sys.platform == "darwin" else ".so"


def library(d):
    """QRMI's C library: QRMI_LIBRARY, or built with cargo from QRMI_SRC or a clone at QRMI_COMMIT."""
    if os.environ.get("QRMI_LIBRARY"):
        return os.environ["QRMI_LIBRARY"], None
    if not shutil.which("cargo"):
        return None, "no QRMI_LIBRARY and no cargo to build QRMI"
    src = os.environ.get("QRMI_SRC")
    if not src:
        src = os.path.join(d, "qrmi")
        git = ["git", "-C", src]
        try:
            os.makedirs(src)
            for cmd in (git + ["init", "-q"], git + ["fetch", "-q", "--depth", "1", QRMI_REPO, QRMI_COMMIT],
                        git + ["checkout", "-q", "FETCH_HEAD"]):
                subprocess.run(cmd, check=True, capture_output=True, timeout=600)
        except (subprocess.SubprocessError, OSError) as e:
            return None, f"cannot fetch QRMI ({e})"
    env = dict(os.environ)
    env.setdefault("RUSTUP_TOOLCHAIN", "stable")      # QRMI pins 1.91; any newer stable builds it
    p = subprocess.run(["cargo", "build", "--release", "--lib"], cwd=src, env=env, capture_output=True, text=True)
    if p.returncode:
        return None, "QRMI does not build here: " + p.stderr[-400:]
    return os.path.join(src, "target", "release", "libqrmi" + SO), None


def main():
    if os.name == "nt":
        print("skipped: the test builds with a Unix toolchain (libqarm's qrmi backend itself builds on Windows)")
        return
    cc = compiler()
    if not cc:
        print("skipped: no C compiler")
        return
    try:
        import qiskit, qiskit_aer, qiskit_ibm_runtime  # noqa: F401   (the mock runs circuits on Aer)
    except ImportError as e:
        print(f"skipped: {e.name} is not installed (tests/ibm_mock.py needs it)")
        return
    import warnings
    warnings.filterwarnings("ignore")
    sys.path.insert(0, ROOT)
    from tests.ibm_mock import Mock, KEY, CRN

    with tempfile.TemporaryDirectory() as d:
        lib, why = library(d)
        if not lib:
            print("skipped: " + why)
            return
        ldl = [] if sys.platform == "darwin" else ["-ldl"]

        def build(name, src):
            if src.startswith("#") or "\n" in src:
                path = os.path.join(d, name + ".c")
                open(path, "w").write(src)
                src = path
            exe = os.path.join(d, name)
            sh(cc + ["-O2", "-DQARM_RUNTIME", "-DQARM_NO_CURL", "-iquote", INC, src] + LIB + ["-o", exe, "-lm"] + ldl)
            return exe

        def settings(mock, key=KEY):
            return {"QRMI_IBM_QCS_ENDPOINT": mock.url + "/api/v1", "QRMI_IBM_QCS_IAM_ENDPOINT": mock.url,
                    "QRMI_IBM_QCS_IAM_APIKEY": key, "QRMI_IBM_QCS_SERVICE_CRN": CRN}

        def config(mock, name="qarm.json", shots=2000, **opts):
            o = {"library": lib, "resource": "ibm_fez", "type": "ibm-quantum-compute-service",
                 "settings": settings(mock), "poll_seconds": 0.05}
            o.update(opts)
            o = {k: v for k, v in o.items() if v is not None}
            doc = {"backend": "qrmi", "options": o}
            if shots:
                doc["shots"] = shots
            json.dump(doc, open(os.path.join(d, name), "w"))
            return name

        def run(exe, cfg="qarm.json", check=True, **env):
            e = dict(os.environ, QARM_CONFIG=cfg, **env)
            for k in ("QRMI_JOB_QPU_RESOURCES", "QRMI_JOB_QPU_TYPES", "SLURM_JOB_QPU_RESOURCES", "SLURM_JOB_QPU_TYPES",
                      "QRMI_JOB_ACQUISITION_TOKEN"):
                if k not in env:
                    e.pop(k, None)
            p = subprocess.run([exe], capture_output=True, text=True, cwd=d, env=e)
            if check and p.returncode:
                raise AssertionError(f"{exe}: exit {p.returncode}\n{p.stdout}\n{p.stderr}")
            return p

        def jobs(mock, since=0):
            return [json.loads(b) for meth, path, b in mock.log[since:] if meth == "POST" and path == "/api/v1/jobs"]

        mock = Mock(noise=False)
        config(mock)
        ghz = build("ghz", GHZ)
        p = run(ghz)
        g = re.search(r"00000 (\d+), 11111 (\d+), other (\d+)", p.stdout)
        assert g and int(g[3]) < 100 and abs(int(g[1]) - 1000) < 150, p.stdout
        assert "11->1 100%" in p.stdout and "00->0 100%" in p.stdout and "libqarm: qrmi ibm_fez" in p.stdout, p.stdout
        assert "quantum hardware" in p.stdout, p.stdout
        js = jobs(mock)
        sessions = {j.get("session_id") for j in js}
        closed = [path for meth, path, b in mock.log if meth in ("PATCH", "DELETE") and "/sessions/" in path]
        assert js and len(sessions) == 1 and None not in sessions and len(closed) == 1, (sessions, closed)
        assert all(j["program_id"] == "sampler" and j["backend"] == "ibm_fez" for j in js), js[0]
        print(f"1) ghz.c through QRMI's C library on ibm_fez (mock): GHZ {g[1]}/{g[2]}/{g[3]}, Toffoli's table, QCAPS "
              f"says qrmi; {len(js)} Sampler tasks in the one session libqarm acquired, closed at the end")

        # a Slurm job's QPU: the resource, its type and its settings from the environment
        n0 = len(mock.log)
        env = {"QRMI_JOB_QPU_RESOURCES": "ibm_fez", "QRMI_JOB_QPU_TYPES": "ibm-quantum-compute-service"}
        env.update({"ibm_fez_" + k: v for k, v in settings(mock).items()})
        json.dump({"backend": "qrmi", "shots": 2000, "options": {"library": lib, "poll_seconds": 0.05}},
                  open(os.path.join(d, "job.json"), "w"))
        p = run(ghz, "job.json", **env)
        assert "libqarm: qrmi (the job's QPU)" in p.stdout and re.search(r"11111 \d+, other \d\d?\b", p.stdout), p.stdout
        # the job's session (QRMI's Slurm plugin acquires it): libqarm runs in it and leaves it open
        req = urllib.request.Request(mock.url + "/api/v1/sessions", method="POST",
                                     data=json.dumps({"backend": "ibm_fez", "mode": "dedicated"}).encode(),
                                     headers={"Authorization": "Bearer test-bearer-token",
                                              "Content-Type": "application/json", "Service-CRN": CRN})
        held = json.load(urllib.request.urlopen(req))["id"]
        n1 = len(mock.log)
        p = run(ghz, "job.json", QRMI_JOB_ACQUISITION_TOKEN=held, **env)
        js = jobs(mock, n1)
        closed = [path for meth, path, b in mock.log[n1:] if meth in ("PATCH", "DELETE")]
        assert js and {j.get("session_id") for j in js} == {held} and not closed, (js[:1], closed)
        assert len(jobs(mock, n0)) > len(js)
        print(f"2) a Slurm job's QPU: QRMI_JOB_QPU_RESOURCES and ibm_fez_QRMI_IBM_QCS_* from the environment, no "
              f"options; with QRMI_JOB_ACQUISITION_TOKEN all {len(js)} tasks ran in the job's session, left open")

        ff, gd = build("ff", FEEDFORWARD), build("gdyn", GHZ_DYNAMIC)
        t, raw, fixed = feedforward_ok(run(ff).stdout)
        ghz_dynamic_ok(run(gd).stdout)
        print(f"3) dynamic circuits through QRMI: feedforward.c teleports in {t} shots, the repetition code "
              f"{raw:.3f} -> {fixed:.3f}; ghz_dynamic.c (PARITY) all 0 or all 1 in every shot")

        route = build("route", ROUTE)
        r, ok, logical = (int(v) for v in run(route).stdout.split())
        assert r == 1 and ok == 400, (r, ok)
        print(f"4) U then U^-1 on 7 qubits ({logical} two-qubit gates between any two) on ibm_fez's heavy hex: all "
              "400 shots read the input")
        mock.close()

        mock = Mock(noise=True)
        config(mock, shots=4000)
        h2 = build("h2", H2)
        n0 = len(mock.log)
        p = run(h2)
        e = numbers(p.stdout.splitlines()[-1])[1]
        js = jobs(mock, n0)
        assert abs(e - EXACT) < 0.02 and "readout correction" in p.stderr and js, (e, p.stdout, p.stderr)
        assert all(len(j["params"]["pubs"]) > 2 for j in js), [len(j["params"]["pubs"]) for j in js]
        print(f"5) h2_vqe.c on ibm_fez's calibrated errors: E = {e:.4f} Ha ({(e - EXACT) * 1000:+.1f} mHa from "
              f"exact), {len(js)} QRMI tasks, each a QEXPECTN batch with its readout calibration")

        cases = (("no library", {"library": os.path.join(d, "missing" + SO)}, "cannot load QRMI's library"),
                 ("not QRMI", {"library": "libm.so.6" if sys.platform == "linux" else "libm.dylib"},
                  "not QRMI's C library"),
                 ("no resource", {"resource": None}, "no \"resource\""),
                 ("a Pasqal resource", {"type": "pasqal-cloud"}, "libqarm runs QRMI's IBM resources"),
                 ("a wrong API key", {"settings": settings(mock, "wrong-key")}, "authentication failed"))
        for label, opts, want in cases:
            p = run(ghz, config(mock, "bad.json", **opts), check=False)
            assert "GHZ refused" in p.stdout and want in p.stderr and "QCIRC refused" in p.stderr, (label, p.stdout, p.stderr)
        print("6) errors: no library, a library that is not QRMI, no resource, a Pasqal resource, a wrong API key: "
              "QCIRC refused (W0 = 2) with the reason")

        q = os.environ.get("QARM_QEMU")
        if sys.platform == "linux" and q:
            from tests.test_qarm_qemu import find_qemu
            from tests.test_qarm_exec import toolchain
            qemu, inc, why = find_qemu()
            tc = toolchain()
            if not why and tc:
                b = os.path.join(d, "plugin")
                sh(["cmake", "-S", os.path.join(ROOT, "runtime", "qemu"), "-B", b, f"-DQEMU_PLUGIN_INCLUDE={inc}"])
                sh(["cmake", "--build", b])
                arm = os.path.join(d, "ghz-arm64")
                sh(tc[0] + ["-O1", "-iquote", INC, GHZ, "-o", arm, "-lm"])
                sysroot = [] if os.uname().machine in ("aarch64", "arm64") else ["-L", "/usr/aarch64-linux-gnu"]
                config(mock)
                p = subprocess.run([qemu] + sysroot + ["-plugin", os.path.join(b, "libqarm-qemu.so"), arm],
                                   capture_output=True, text=True, cwd=d, env=dict(os.environ, QARM_CONFIG="qarm.json"))
                g = re.search(r"00000 (\d+), 11111 (\d+), other (\d+)", p.stdout)
                assert p.returncode == 0 and g and "qrmi" in p.stdout, (p.stdout, p.stderr)
                print(f"7) the AArch64 binary of ghz.c under qemu-aarch64 with libqarm-qemu.so, through QRMI: "
                      f"GHZ {g[1]}/{g[2]}/{g[3]}")
        mock.close()
    print("PASS")


if __name__ == "__main__":
    main()
