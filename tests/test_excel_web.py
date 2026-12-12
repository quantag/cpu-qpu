# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""QNative for Excel on the web (bindings/excel-web): the Office add-in with the QNative functions as custom
functions, running libqarm.wasm.

  1. functions.json is what make_functions_json.py makes from bindings/core's table (names, arguments, help).
  2. manifest.xml: well formed, custom functions in the namespace QNATIVE with a shared runtime, qnative.xll as the
     equivalent add-in, and every file it names is in docs/html/excel-web, where the documentation site serves it.
  3. node bindings/excel-web/test.mjs: the adapter on libqarm.wasm (Excel's values in, the XLL add-in's cells out).
  4. In Chrome (Playwright), with a stand-in for Office.js: taskpane.html loads, registers the seven functions, runs
     them in the Web Worker (and on the page when there is no worker), shows QNATIVE(), inserts a formula and adds
     the demo sheet. Skipped without Playwright and Chrome.

    python3 -m tests.test_excel_web"""
import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XW = os.path.join(ROOT, "bindings", "excel-web")
SITE = os.path.join(ROOT, "docs", "html")
BASE = "https://quantag.github.io/cpu-qpu/"

OFFICE_STANDIN = r"""
window.__assoc = {}; window.__writes = [];
window.CustomFunctions = {
  associate(name, f) { window.__assoc[name] = f; },
  ErrorCode: { invalidValue: "#VALUE!", invalidNumber: "#NUM!" },
  Error: class extends Error { constructor(code, message) { super(message || code); this.code = code; } } };
function range(addr) {
  const r = { format: { font: {}, columnWidth: 0 } };
  return new Proxy(r, { set(t, k, v) { window.__writes.push([addr, k, v]); t[k] = v; return true; } });
}
window.Excel = { run(fn) {
  const sheet = { getRange: range, activate() {} };
  const ctx = { sync: () => Promise.resolve(), workbook: { getActiveCell: () => range("ACTIVE"),
    worksheets: { items: [{ name: "QNative demo" }], load() {}, add(n) { window.__writes.push(["sheet", "name", n]); return sheet; } } } };
  return Promise.resolve(fn(ctx)); } };
window.Office = { HostType: { Excel: "Excel" },
  onReady(cb) { setTimeout(() => cb && cb({ host: "Excel" }), 0); return Promise.resolve({ host: "Excel" }); } };
"""


def check_functions_json():
    p = subprocess.run([sys.executable, os.path.join(XW, "make_functions_json.py"), "--check"], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    meta = json.load(open(os.path.join(XW, "functions.json")))
    print(f"1) functions.json matches bindings/core: {', '.join(f['id'] for f in meta['functions'])}")


def check_manifest():
    ns = {"o": "http://schemas.microsoft.com/office/appforoffice/1.1",
          "v": "http://schemas.microsoft.com/office/taskpaneappversionoverrides",
          "bt": "http://schemas.microsoft.com/office/officeappbasictypes/1.0"}
    root = ET.parse(os.path.join(XW, "manifest.xml")).getroot()
    assert re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", root.find("o:Id", ns).text)
    sets = {s.get("Name") for s in root.iter("{%s}Set" % ns["o"])}
    assert {"CustomFunctionsRuntime", "SharedRuntime"} <= sets, sets
    strings = {s.get("id"): s.get("DefaultValue") for s in root.iter("{%s}String" % ns["bt"])}
    assert strings["Functions.Namespace"] == "QNATIVE"
    vo = root.find("v:VersionOverrides", ns)
    assert list(vo)[-1].tag.endswith("EquivalentAddins"), "EquivalentAddins must close VersionOverrides"
    assert vo.find("v:EquivalentAddins/v:EquivalentAddin/v:FileName", ns).text == "qnative.xll"
    assert vo.find(".//v:Runtime", ns).get("lifetime") == "long"
    urls = set(re.findall(r'DefaultValue="(https://[^"]+)"', open(os.path.join(XW, "manifest.xml")).read()))
    files = sorted({u[len(BASE):] for u in urls if u.startswith(BASE + "excel-web/")})
    missing = [f for f in files if not os.path.exists(os.path.join(SITE, f))]
    assert not missing, f"not in docs/html (run python3 tools/build_docs_site.py): {missing}"
    for f in os.listdir(os.path.join(SITE, "excel-web")):
        src = os.path.join(XW, f) if os.path.exists(os.path.join(XW, f)) else os.path.join(ROOT, "bindings", "js", f)
        assert open(src, "rb").read() == open(os.path.join(SITE, "excel-web", f), "rb").read(), f"docs/html/excel-web/{f} is stale"
    print(f"2) manifest.xml: namespace QNATIVE, shared runtime, equivalent add-in qnative.xll; {len(files)} files in docs/html/excel-web")


def check_node():
    node = shutil.which("node")
    if not node:
        print("3) skipped: no node")
        return
    t = subprocess.run([node, os.path.join(XW, "test.mjs")], capture_output=True, text=True)
    assert t.returncode == 0 and t.stdout.rstrip().endswith("ok"), t.stdout + t.stderr
    print("3) node test.mjs: " + t.stdout.strip().splitlines()[0])


class Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".wasm": "application/wasm",
                      ".js": "text/javascript", ".mjs": "text/javascript"}

    def log_message(self, *a):
        pass


def check_browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("4) skipped: no playwright")
        return
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=SITE))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/excel-web/taskpane.html"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(**({"executable_path": chrome} if chrome else {}))
            for mode in ("worker", "page"):
                page = browser.new_page()
                errors, workers = [], []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("worker", lambda w: workers.append(w.url))
                page.route("**/office.js", lambda r: r.fulfill(body=OFFICE_STANDIN, content_type="text/javascript"))
                if mode == "page":
                    page.add_init_script("window.Worker = undefined;")
                page.goto(url)
                page.wait_for_function("document.getElementById('status').textContent.startsWith('QNative')", timeout=30000)
                status = page.text_content("#status")
                assert status.startswith("QNative for Excel (JavaScript) 1.1"), status
                names = page.evaluate("Object.keys(window.__assoc)")
                assert names == ["QNATIVE", "QRAND", "QCOUNTS", "QENERGY", "QVQE", "QEVOLVE", "QAOA"], names
                bell = page.evaluate("window.__assoc.QCOUNTS([['h 0; cx 0 1']], 1000)")
                assert [r[0] for r in bell] == ["00", "11"] and sum(r[1] for r in bell) == 1000, bell
                bad = page.evaluate("window.__assoc.QCOUNTS('frobnicate 0', null, null, null)")
                assert bad[0][0].startswith("#QNATIVE! "), bad
                cut = page.evaluate("window.__assoc.QAOA([[0,1,2],[1,2,2],[2,3,2],[0,3,2],[0,0,-2],[1,1,-2],[2,2,-2],[3,3,-2]])")
                assert cut[0][0] in ("0101", "1010") and cut[0][1] == -4, cut
                if mode == "worker":
                    assert any(w.endswith("/excel-web/worker.js") for w in workers), workers
                    page.click("#functions button >> nth=2")
                    page.wait_for_function("window.__writes.some(w => w[0] === 'ACTIVE')")
                    ins = page.evaluate("window.__writes.find(w => w[0] === 'ACTIVE')")
                    assert ins[2] == [['=QCOUNTS("h 0; cx 0 1", 1000)']], ins
                    page.click("#demo")
                    page.wait_for_function("document.getElementById('demoStatus').textContent.startsWith('Added')")
                    writes = page.evaluate("window.__writes")
                    assert ["sheet", "name", "QNative demo 2"] in writes, "a free name for the sheet"
                    formulas = [w[2][0][0] for w in writes if w[1] == "formulas"]
                    assert not any("QNATIVE." in f for f in formulas), "the XLL's names, with no prefix"
                    used = {m for f in formulas for m in re.findall(r"\b(Q[A-Z]+)\(", f)}
                    assert used == {"QNATIVE", "QCOUNTS", "QRAND", "QVQE", "QAOA", "QEVOLVE"}, used
                    vals = {w[0]: w[2] for w in writes if w[1] == "values"}
                    h2 = page.evaluate("([h, a]) => window.__assoc.QVQE(h, [[a]])", [vals["A13:B18"][1:], vals["D13:D14"][1][0]])
                    assert abs(h2[0][0] + vals["F16:F17"][1][0] + 1.1373) < 2e-3, h2
                else:
                    assert not workers, workers
                assert not errors, errors
                print(f"4) Chrome, {'Web Worker' if mode == 'worker' else 'no worker (on the page)'}: seven functions "
                      f"registered, Bell pair {bell}, QAOA {cut[0][0]}, a failure as #QNATIVE! text"
                      + ("; Insert, and the demo sheet (H2 %.4f Ha)" % (h2[0][0] + 0.72) if mode == "worker" else ""))
                page.close()
            browser.close()
    finally:
        server.shutdown()


def main():
    check_functions_json()
    check_manifest()
    check_node()
    check_browser()
    print("PASS")


if __name__ == "__main__":
    main()
