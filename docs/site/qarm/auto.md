# QArmAuto: quantum speedups for loops you already wrote

QArmAuto is an LLVM pass plugin. It finds four kinds of loop in ordinary C and gives them to the quantum
coprocessor:

| Loop | Instruction | Algorithm |
| --- | --- | --- |
| a search | `QSEARCH` | Grover's search |
| a minimum | `QMIN` | Dürr–Høyer |
| a count | `QCOUNT` | quantum counting |
| a sum or average | `QAMPEST` | amplitude estimation |

The source needs no quantum calls and no `qarm.h`. The only change is one mark on the function.

## Searches and minimums: `QARM_AUTO`

```c
#include "qarm_auto.h"

QARM_AUTO int find_code(void)
{
    for (int code = 0; code < 256; code++)
        if (consistent(code)) return code;          /* a search: QSEARCH */
    return -1;
}

QARM_AUTO int best_split(int *diff)
{
    int best = 1 << 30, mask = 0;
    for (int m = 0; m < 256; m++) {
        int d = imbalance(m);
        if (d < best) { best = d; mask = m; }       /* a minimum: QMIN */
    }
    *diff = best;
    return mask;
}
```

```
$ qarm-cc --auto --remarks examples/qarm/auto.c -o auto
auto.c:47:5: remark: a search over consistent(x), x < 256: QSEARCH (any solution; ...)
auto.c:62:5: remark: a minimum over imbalance(x), x < 256: QMIN (a minimizer with high probability; ...)
$ ./auto                      # a plain CPU: the program as written
$ qarm-run ./auto             # QISA runtime: [qarm: QSEARCH consistent ...], [qarm: QMIN imbalance ...]
```

## Counts and sums: `QARM_ESTIMATE`

Counts and sums come back as estimates, so they have their own mark (`examples/qarm/estimate.c`):

```c
QARM_ESTIMATE long codes_left(void)
{
    long n = 0;
    for (int code = 0; code < 256; code++)
        if (fits(code)) n++;                        /* a count: QCOUNT */
    return n;
}

QARM_ESTIMATE double mean_imbalance(void)          /* imbalance() returns an unsigned char */
{
    double s = 0;
    for (int m = 0; m < 256; m++) s += imbalance(m); /* a sum: QAMPEST */
    return s / 256;
}
```

```
$ qarm-cc --auto examples/qarm/estimate.c -o estimate
$ ./estimate                  # a plain CPU: exact
codes that fit RRGG -> black 1 white 1: 56 (bound 0.00)
$ qarm-run ./estimate         # QISA runtime: [qarm: QCOUNT fits ...]
codes that fit RRGG -> black 1 white 1: 57 (bound 5.38)
```

`qarm_auto_error()` (in `qarm_auto.h`) returns the error bound of the last count or sum, and 0 when the loop ran
exactly.

## What the mark allows

A plain loop promises more than the quantum instruction gives, so the rewrite is opt-in:

| Loop | As written | After the rewrite, with a coprocessor |
| --- | --- | --- |
| search | the **smallest** x with p(x), or none | **a** solution, or none. "None" still means none: the loop then searches in full |
| minimum | the least cost, at the **first** minimizer (`<`) or the last (`<=`) | the least cost **with high probability** (at least 1/2 per run), at **some** minimizer; the returned argument's cost is checked |
| count | the exact number of x with cond(x) | an **estimate** M̃, \|M̃ − M\| ≤ `qarm_auto_error()` with probability ≥ 8/π² |
| sum | the exact sum of v(x) | an **estimate**, within `qarm_auto_error()` with probability ≥ 8/π²; an integer sum is rounded, so allow half a unit more |

| Switch | Accepts |
| --- | --- |
| `QARM_AUTO` on a function | searches and minimums in it; counts and sums are only reported, as candidates |
| `QARM_ESTIMATE` on a function | all four kinds |
| `qarm-cc --auto-all` (`-mllvm -qarm-auto=all`) | searches and minimums in every eligible loop of the file |
| `qarm-cc --auto-estimate` (`-mllvm -qarm-auto=all-estimate`) | all four kinds in every eligible loop |

**Without a coprocessor**, or when the coprocessor declines, each loop runs exactly as it was compiled without the
pass. `tests/test_qarm_auto.py` checks that the output is then byte for byte the same.

## How the rewrite works

The pass runs early in the `-O1` pipeline, before inlining (inlining and constant folding would otherwise hide the
loops). It changes the loop's **start values** only:

- **Search.** The counter starts at `QSEARCH`'s answer when it found one, and at 0 otherwise. The loop then runs as
  written: with an answer x, it tests p(x) and leaves at once through its own exit, so the code after it sees
  exactly what it would for a hit.
- **Minimum.** When `QMIN` answered, the counter starts at N, so no iteration runs, and the best value and its
  argument start at `QMIN`'s value and x. The loop's own rule on its first values still applies. When `QMIN` did not
  answer, the loop starts at 0.
- **Count and sum.** When the coprocessor answered, the counter starts at N and the count or sum at its first value
  plus the estimate. When it did not, the loop runs as written, and `qarm_auto_error()` is 0.

When N is not a power of two, the coprocessor gets a wrapper over 0 … 2^bits − 1 that is 0 or `INT_MAX` above N.
An answer at or above N is treated as no answer. For a count the wrapper is the condition as 0 or 1, and for a sum
the added value: the pass copies the casts, comparisons and arithmetic with constants that the loop applies to the
function's result. The wrapper calls the loop's function with `alwaysinline`, so the oracle builder gets one leaf
function.

## Which loops

| Condition | Why |
| --- | --- |
| `for (x = 0; x < N; x++)`: an `int` counter from 0, step 1, a constant N from 2 to 65536 | the instructions take 1 to 16 bits |
| search: the only value that changes is x; the loop leaves when p(x) is true | starting at a solution skips nothing that matters |
| minimum: the only values that change are x, the best cost and its argument, updated together when `cost(x) < best` (or `<=`), signed; as an if, a select or `smin` | `QMIN` minimizes a signed int |
| p and cost are pure functions of x: they may read memory, write none but their own locals, and call only pure functions defined in the file | the oracle is built from their machine code, and the loop may skip calls |
| count: only x and n change; `n++` when a condition on f(x) holds, or `n += b` for a bool b; n an integer of 32 bits or more | `QCOUNT` counts the x with f(x) = 1 |
| sum: only x and s change; `s += v`, v of at most 16 bits that the compiler can see (`unsigned char`, `unsigned short`, a mask such as `& 0xff`, a bool); s an integer of 32 bits or more, a `float` or a `double` | `QAMPEST` estimates the mean of values in 0 … 2^k − 1 |
| no other side effects in the loop, and no value computed in it used after it, except the results above | |

**Loops that call no function** work too:

```c
QARM_AUTO int where(const unsigned char *a, int key)
{
    for (int x = 0; x < 256; x++)
        if (a[x] == key) return x;                  /* a search over a function of arg1[x]: QSEARCH */
    return -1;
}
```

The pass moves the part of the body computed from x alone (constants, loads from global arrays or through a
pointer the loop does not change, loop-invariant values, combined by arithmetic, casts, comparisons and selects)
into a function of x, which the coprocessor gets. Loop-invariant values reach it through internal globals set just
before the loop. If the loop is not rewritten after all, it is restored as it was. Local arrays are not read this
way. `examples/qarm/tables.c` has all four kinds over arrays filled at run time.

A signed `char`, an `int` result with no mask, or a count that the loop also reads is left alone.

**Remarks.** In a marked function, every other loop gets a `-Rpass-missed=qarm-auto` remark with the first reason
it was left alone. Outside one, `-Rpass-analysis=qarm-auto` reports each loop that would qualify. `qarm-cc
--remarks` turns all of them on.

At run time the oracle builder still decides: if the function's machine code is not a leaf function without vector
code, it declines, and the loop runs as written.

## Building the pass

The plugin must match the clang that loads it. `qarm-cc --auto` handles this:

- **An installed build:** it uses `lib/qarm/QArmAuto-llvmN.so` when the installation has one.
- **Otherwise:** on first use it builds the plugin into `~/.cache/qarm` from `share/qarm/compiler`. That needs
  `llvm-N-dev` and cmake. `QARM_AUTO_PLUGIN` names a plugin to use instead, `QARM_CLANG` another clang.

The container image has clang 18 with the pass built. By hand:

```
cmake -S compiler -B build/auto -DLLVM_DIR=$(llvm-config --cmakedir) && cmake --build build/auto
clang -O1 -fpass-plugin=build/auto/QArmAuto.so prog.c compiler/qarm_auto.c -lm
```

`compiler/qarm_auto.c` is the small runtime side; `qarm-cc --auto` adds it.

GCC has no such plugin interface. With GCC, `QARM_AUTO` and `QARM_ESTIMATE` are empty, the loops run as written,
and `qarm_auto_error()` is 0.

For binaries that were already built, without the pass, see [Patching built binaries](patch.md).
