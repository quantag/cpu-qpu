// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// The QNative functions from Swift, through the module QNative of QNative.xcframework: a Bell pair's counts, and
// the lowest energy of a Hamiltonian of two qubits. tests/test_ios.py builds it against the package and runs it in
// the simulator; it prints its results and PASS, or what failed.
import Foundation
import QNative

/// One QNative function with text and number arguments: the result's values row by row, or the reason it failed.
func qnative(_ function: Int, _ arguments: [Any?]) -> (values: [Any], rows: Int, error: String?) {
    var texts: [UnsafeMutablePointer<CChar>?] = []
    var cells = [qn_cell](repeating: qn_cell(), count: arguments.count)
    for (i, a) in arguments.enumerated() {
        if let s = a as? String {
            let p = strdup(s)
            texts.append(p)
            cells[i] = qn_cell(kind: Int32(QN_TEXT), num: 0, text: UnsafePointer(p))
        } else if let v = a as? Double {
            cells[i] = qn_cell(kind: Int32(QN_NUM), num: v, text: nil)
        }
    }
    defer { texts.forEach { free($0) } }
    var result = qn_result()
    let ok: Int32 = cells.withUnsafeBufferPointer { c in
        var args = [qn_arg](repeating: qn_arg(), count: Int(QN_MAX_ARGS))
        for i in 0..<arguments.count where arguments[i] != nil {
            args[i] = qn_arg(c: c.baseAddress! + i, rows: 1, cols: 1, grid: 0)
        }
        return args.withUnsafeBufferPointer { a in
            let pointers: [UnsafePointer<qn_arg>?] = (0..<Int(QN_MAX_ARGS)).map { $0 < arguments.count && arguments[$0] != nil ? a.baseAddress! + $0 : nil }
            return qn_call(Int32(function), pointers, &result)
        }
    }
    defer { qn_free(&result) }
    if ok == 0 {
        let reason = withUnsafeBytes(of: &result.error) { String(cString: $0.bindMemory(to: CChar.self).baseAddress!) }
        return ([], 0, reason)
    }
    var values: [Any] = []
    for i in 0..<Int(result.rows * result.cols) {
        let cell = result.c[i]
        values.append(cell.kind == Int32(QN_TEXT) ? String(cString: cell.text) as Any : cell.num as Any)
    }
    return (values, Int(result.rows), nil)
}

qn_init("iOS", nil, nil)
var failed = false

let counts = qnative(QN_F_COUNTS, ["h 0; cx 0 1", 1000.0])
if counts.error == nil, counts.rows == 2, counts.values[0] as? String == "00", counts.values[2] as? String == "11",
   let a = counts.values[1] as? Double, let b = counts.values[3] as? Double, a + b == 1000 {
    print("ok   QCOUNTS from Swift: a Bell pair: 00 \(Int(a)), 11 \(Int(b))")
} else {
    print("FAIL QCOUNTS from Swift: \(counts.error ?? "\(counts.values)")")
    failed = true
}

let vqe = qnative(QN_F_VQE, ["ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1"])
if vqe.error == nil, let e = vqe.values.first as? Double, abs(e + 2.0.squareRoot()) < 1e-6 {
    print("ok   QVQE from Swift: \(String(format: "%.6f", e))")
} else {
    print("FAIL QVQE from Swift: \(vqe.error ?? "\(vqe.values)")")
    failed = true
}

let wrong = qnative(QN_F_COUNTS, ["hh 0"])
if let reason = wrong.error, reason.contains("unknown gate") {
    print("ok   a wrong circuit is refused, from Swift: \(reason)")
} else {
    print("FAIL a wrong circuit is not refused")
    failed = true
}

print(failed ? "FAILED" : "PASS")
exit(failed ? 1 : 0)
