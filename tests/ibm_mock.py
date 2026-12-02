# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""A local stand-in for IBM Quantum's REST API, for testing libqarm without an account (tests/test_libqarm.py).

It serves the calls libqarm makes, with IBM's paths, headers and JSON:
    POST /identity/token                      IBM Cloud IAM: an API key for a bearer token
    POST /v3/resources/search                 Global Search: the CRN of an instance by name
    GET  /api/v1/backends/<dev>/configuration a fake device's real configuration (qiskit-ibm-runtime's files)
    GET  /api/v1/backends/<dev>/properties
    POST /api/v1/jobs                         a Sampler job: OpenQASM 3 pubs, checked to be ISA circuits
    GET  /api/v1/jobs/<id>                    Queued, Running, then Completed: the client has to poll
    GET  /api/v1/jobs/<id>/results            data.c.samples, as hex strings
Dynamic circuits (mid-circuit measure, reset, if on classical bits) are accepted and run as such.
    POST /api/v1/sessions, GET and PATCH /api/v1/sessions/<id>, DELETE /api/v1/sessions/<id>/close
    GET  /api/v1/jobs                         the job list (QRMI asks for a session's pending jobs)
The circuits run on Aer: ideal, or with the fake device's noise model (noise=True)."""
import json
import re
import os
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY, TOKEN = "test-api-key", "test-bearer-token"
CRN = "crn:v1:bluemix:public:quantum-computing:eu-de:a/0123456789:instance-1::"
ISA = {"rz", "sx", "x", "cz", "measure", "barrier", "reset", "if_else",   # dynamic circuits: reset, if (QDCIRC)
       "store"}                                                           # c[d] = c[a] ^ c[b] (QDCIRC's PARITY)


def fake_backend(device):
    import qiskit_ibm_runtime.fake_provider as fp
    name = device.replace("ibm_", "")
    cls = getattr(fp, "Fake" + name.capitalize(), None)
    if cls is None:
        return None
    return cls()


def load_libqarm_qasm(text):
    """libqarm's ISA OpenQASM 3 (qarm_ibm.c) as a Qiskit circuit, classical assignments (PARITY) included: statements
    ending in ';', inside `if (c[k] == true|false) { ... }` blocks."""
    from contextlib import ExitStack
    from qiskit import QuantumCircuit
    from qiskit.circuit.classical import expr
    nbits = int(re.search(r"bit\[(\d+)\] c;", text)[1])
    nq = max([int(q) + 1 for q in re.findall(r"\$(\d+)", text)] or [1])
    qc = QuantumCircuit(nq, nbits)
    body = text.split(f"bit[{nbits}] c;", 1)[1]
    tokens = re.findall(r"if \(c\[\d+\] == (?:true|false)\) \{|\}|[^;{}]+;", body)
    stacks = [ExitStack()]
    for tok in tokens:
        tok = tok.strip()
        if m := re.fullmatch(r"if \(c\[(\d+)\] == (true|false)\) \{", tok):
            stacks.append(ExitStack())
            stacks[-1].enter_context(qc.if_test((qc.clbits[int(m[1])], m[2] == "true")))
        elif tok == "}":
            stacks.pop().close()
        elif m := re.fullmatch(r"c\[(\d+)\] = measure \$(\d+);", tok):
            qc.measure(int(m[2]), int(m[1]))
        elif m := re.fullmatch(r"c\[(\d+)\] = (c\[\d+\](?: \^ c\[\d+\])*);", tok):
            srcs = [qc.clbits[int(x)] for x in re.findall(r"c\[(\d+)\]", m[2])]
            e = srcs[0]
            for x in srcs[1:]:
                e = expr.bit_xor(e, x)
            qc.store(qc.clbits[int(m[1])], e)
        elif m := re.fullmatch(r"rz\(([^)]+)\) \$(\d+);", tok):
            qc.rz(float(m[1]), int(m[2]))
        elif m := re.fullmatch(r"(sx|x|reset) \$(\d+);", tok):
            getattr(qc, m[1])(int(m[2]))
        elif m := re.fullmatch(r"cz \$(\d+), \$(\d+);", tok):
            qc.cz(int(m[1]), int(m[2]))
        else:
            raise ValueError(f"not libqarm's OpenQASM 3: {tok}")
    if len(stacks) != 1:
        raise ValueError("unbalanced braces")
    return qc


class Mock:
    def __init__(self, noise=False, sessions=True, polls=2):
        self.noise, self.sessions, self.polls = noise, sessions, polls
        self.session_list = {}
        self.jobs, self.log = {}, []
        from qiskit import qasm3                          # imported first on the main thread: qiskit's first import
        from qiskit_aer import AerSimulator               # in a server thread crashes
        qasm3.loads('OPENQASM 3.0;\ninclude "stdgates.inc";\nbit[1] c;\nx $0;\nc[0] = measure $0;\n')
        AerSimulator()
        threading.stack_size(64 * 1024 * 1024)
        handler = self._handler()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self.server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def options(self, device="ibm_fez", instance="one"):
        return {"ibm_token": KEY, "instance": instance, "device": device, "url": self.url + "/api/v1",
                "iam_url": self.url, "search_url": self.url, "poll_seconds": 0.05}

    def close(self):
        self.server.shutdown()

    # ------------------------------------------------------------------
    def check_job(self, device, pubs):
        """The pubs as circuits, after checking that each is an ISA circuit for the device."""
        from qiskit import qasm3
        dev = fake_backend(device)
        edges = {tuple(e) for e in dev.configuration().coupling_map}
        out = []
        for pub in pubs:
            qasm, params, shots = (list(pub) + [None, None])[:3]
            if params is not None:
                raise ValueError("libqarm binds the parameters itself")
            # Qiskit's OpenQASM 3 importer has no classical assignment: libqarm's own output, read by hand
            qc = load_libqarm_qasm(qasm) if re.search(r"c\[\d+\] = c\[", qasm) else qasm3.loads(qasm)

            def check(circ, phys):                    # phys: the circuit's qubits as device qubits (if blocks too)
                for inst in circ.data:
                    name = inst.operation.name
                    if name not in ISA:
                        raise ValueError(f"not an ISA circuit: the gate {name}")
                    qs = [phys[circ.find_bit(q).index] for q in inst.qubits]
                    if name == "cz" and tuple(qs) not in edges:
                        raise ValueError(f"not an ISA circuit: cz on {qs[0]}, {qs[1]}, which are not connected")
                    if name == "if_else":
                        for block in inst.operation.blocks:
                            if block is not None:
                                check(block, qs)
            check(qc, list(range(qc.num_qubits)))
            out.append((qc, int(shots)))
        return dev, out

    def run_job(self, dev, circuits):
        """Each circuit on its own qubits only, ideal or with the device's calibrated errors on them."""
        from qiskit import QuantumCircuit
        from qiskit_aer import AerSimulator
        from qiskit_aer.noise import NoiseModel, ReadoutError, depolarizing_error
        props = dev.properties() if self.noise else None
        results = []
        for qc, shots in circuits:
            from qiskit.converters import circuit_to_dag, dag_to_circuit
            used = sorted({qc.find_bit(q).index for inst in qc.data for q in inst.qubits})
            idx = {p: i for i, p in enumerate(used)}
            dag = circuit_to_dag(qc)                  # the idle qubits dropped; if blocks keep their own wires
            dag.remove_qubits(*[q for q in dag.qubits if qc.find_bit(q).index not in idx])
            small = dag_to_circuit(dag)
            sim = AerSimulator()
            if props is not None:
                nm = NoiseModel(basis_gates=["cz", "rz", "sx", "x"])
                for p, i in idx.items():
                    for g in ("sx", "x"):
                        nm.add_quantum_error(depolarizing_error(min(props.gate_error(g, p), 0.5), 1), g, [i])
                    p01, p10 = props.qubit_property(p, "prob_meas1_prep0")[0], props.qubit_property(p, "prob_meas0_prep1")[0]
                    nm.add_readout_error(ReadoutError([[1 - p01, p01], [p10, 1 - p10]]), [i])
                for inst in qc.data:
                    if inst.operation.name == "cz":
                        a, b = (qc.find_bit(q).index for q in inst.qubits)
                        e = min(props.gate_error("cz", [a, b]), 0.5)
                        nm.add_quantum_error(depolarizing_error(e, 2), "cz", [idx[a], idx[b]])
                sim = AerSimulator(noise_model=nm)
            mem = sim.run(small, shots=shots, memory=True, seed_simulator=11).result().get_memory()
            results.append({"data": {"c": {"samples": [hex(int(m.replace(" ", ""), 2)) for m in mem],
                                           "num_bits": qc.num_clbits}}, "metadata": {"shots": shots}})
        return results

    def _handler(self):
        mock = self

        def job_json(jid, j, status):                      # a job as IBM's API returns it (the fields QRMI requires)
            st = {"status": status}
            if status == "Failed":
                st["reason"] = j["error"]
            return {"id": jid, "backend": j["backend"], "state": st, "status": status, "program": {"id": "sampler"},
                    "created": j["created"], "cost": 0, "session_id": j["session"]}

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, code, obj=None, ctype="application/json"):
                body = json.dumps(obj).encode() if obj is not None else b""
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def body(self):
                n = int(self.headers.get("Content-Length") or 0)
                return self.rfile.read(n).decode() if n else ""

            def api_auth(self):
                # IBM-API-Version is optional on IBM's API (libqarm sends it; QRMI's client does not)
                ok = self.headers.get("Authorization") == f"Bearer {TOKEN}" and self.headers.get("Service-CRN") == CRN
                if not ok:
                    self.reply(401, {"errors": [{"message": "bad credentials or headers"}]})
                return ok

            def handle_any(self, method):
                path, data = self.path.split("?")[0], self.body()
                mock.log.append((method, path, data))
                if method == "POST" and path == "/identity/token":
                    if f"apikey={KEY}" not in data or "grant-type%3Aapikey" not in data:
                        return self.reply(400, {"errorMessage": "Provided API key could not be found."})
                    return self.reply(200, {"access_token": TOKEN, "refresh_token": "not_supported", "token_type": "Bearer",
                                            "expires_in": 3600, "expiration": int(time.time()) + 3600,
                                            "scope": "ibm openid"})     # as IBM Cloud IAM answers
                if method == "POST" and path == "/v3/resources/search":
                    if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                        return self.reply(401, {"message": "unauthorized"})
                    return self.reply(200, {"items": [{"name": "other", "crn": "crn:v1:x"}, {"name": "one", "crn": CRN}]})
                if not path.startswith("/api/v1/"):
                    return self.reply(404, {"errors": [{"message": "no such path"}]})
                if not self.api_auth():
                    return
                parts = path[len("/api/v1/"):].split("/")
                if parts[0] == "backends" and len(parts) == 3 and method == "GET":
                    dev = fake_backend(parts[1])
                    if dev is None:
                        return self.reply(404, {"errors": [{"message": f"backend {parts[1]} not found"}]})
                    d = os.path.dirname(__import__(type(dev).__module__, fromlist=["x"]).__file__)
                    kind = "conf" if parts[2] == "configuration" else "props"
                    f = [x for x in os.listdir(d) if x.startswith(kind + "_") and x.endswith(".json")][0]
                    return self.reply(200, json.load(open(os.path.join(d, f))))
                if parts == ["jobs"] and method == "POST":
                    job = json.loads(data)
                    assert job["program_id"] == "sampler" and job["params"]["version"] == 2
                    try:
                        dev, circuits = mock.check_job(job["backend"], job["params"]["pubs"])
                    except Exception as e:
                        return self.reply(400, {"errors": [{"message": str(e)}]})
                    jid = "mock-" + uuid.uuid4().hex[:12]
                    entry = {"polls": 0, "results": None, "error": None, "session": job.get("session_id"),
                             "backend": job["backend"], "created": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())}
                    mock.jobs[jid] = entry

                    def work():                                # the job runs after the POST has returned
                        try:
                            entry["results"] = mock.run_job(dev, circuits)
                        except Exception as e:
                            entry["error"] = str(e)
                    threading.Thread(target=work, daemon=True).start()
                    return self.reply(200, {"id": jid, "backend": job["backend"]})
                if parts[0] == "jobs" and len(parts) >= 2 and parts[1] in mock.jobs and method == "GET":
                    j = mock.jobs[parts[1]]
                    if len(parts) == 3 and parts[2] == "results":
                        # IBM's API sends the results as text/plain (a JSON document as a string)
                        return self.reply(200, {"results": j["results"], "metadata": {}}, "text/plain")
                    j["polls"] += 1
                    if j["error"]:
                        return self.reply(200, job_json(parts[1], j, "Failed"))
                    status = "Queued" if j["polls"] <= mock.polls // 2 else "Running" if j["polls"] <= mock.polls \
                        or j["results"] is None else "Completed"
                    return self.reply(200, job_json(parts[1], j, status))
                if parts == ["jobs"] and method == "GET":         # the list: QRMI asks for a session's pending jobs
                    q = dict(x.split("=", 1) for x in (self.path.split("?") + [""])[1].split("&") if "=" in x)
                    jobs = [job_json(k, j, "Completed" if j["results"] is not None else "Running")
                            for k, j in mock.jobs.items() if q.get("session_id") in (None, j["session"])]
                    if q.get("pending") == "true":
                        jobs = [x for x in jobs if x["status"] in ("Queued", "Running")]
                    return self.reply(200, {"jobs": jobs, "count": len(jobs), "offset": 0, "limit": 200})
                if parts == ["sessions"] and method == "POST":
                    if not mock.sessions:
                        return self.reply(403, {"errors": [{"message": "sessions are not available on the Open Plan"}]})
                    req = json.loads(data)
                    sid = "session-" + uuid.uuid4().hex[:8]
                    mock.session_list[sid] = {"id": sid, "backend_name": req.get("backend") or req.get("backend_name"),
                                              "mode": req.get("mode", "dedicated"), "state": "open",
                                              "accepting_jobs": True}
                    return self.reply(200, mock.session_list[sid])
                if parts[0] == "sessions" and len(parts) == 2 and method == "GET" and parts[1] in mock.session_list:
                    return self.reply(200, mock.session_list[parts[1]])
                if parts[0] == "sessions" and method == "PATCH":
                    if parts[1] in mock.session_list:
                        mock.session_list[parts[1]]["accepting_jobs"] = False
                    return self.reply(204)
                if parts[0] == "sessions" and len(parts) == 3 and parts[2] == "close" and method == "DELETE":
                    if parts[1] in mock.session_list:
                        mock.session_list[parts[1]]["state"] = "closed"
                    return self.reply(204)
                return self.reply(404, {"errors": [{"message": f"{method} {path}: not in the mock"}]})

            def do_GET(self):
                self.handle_any("GET")

            def do_POST(self):
                self.handle_any("POST")

            def do_PATCH(self):
                self.handle_any("PATCH")

            def do_DELETE(self):
                self.handle_any("DELETE")
        return H
