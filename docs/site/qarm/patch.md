# Patching built binaries: `tools/qarm_patch.py`

A program does not need to be written for Q-ARM. Many programs already contain a brute-force search: a loop that
tries every candidate until a predicate accepts one, or keeps the cheapest. `tools/qarm_patch.py` rewrites such a
binary after it was built. It handles:

- ELF for AArch64 and x86-64 (Linux);
- Mach-O for AArch64 (macOS): it adds a `__QARM` segment and re-signs the output ad hoc (`codesign -s -`).

## Example

```
$ aarch64-linux-gnu-gcc -O1 examples/qarm/legacy_search.c -o legacy_search        # no qarm.h in it
$ python3 tools/qarm_patch.py legacy_search --search find_key=valid_key:12 \
                                            --min cheapest_route=route_cost:12 -o legacy_search.qarm
qarm_patch: find_key (0x17c4): QSEARCH on valid_key (0x1798), 12 bits; the instruction at 0x17c4
            (stp x29, x30, [sp, #-0x20]!) moved to the trampoline at 0x22000
qarm_patch: cheapest_route (0x1818): QMIN on route_cost (0x1800), 12 bits; ...
$ qemu-aarch64 -plugin libqarm-qemu.so legacy_search.qarm
[qarm-qemu: QSEARCH valid_key, 12 bits: oracle of 92 qubits and 345 gates from the machine code;
 Grover (BBHT) found x = 90 with 161 oracle calls in 23 rounds (simulated: ...)]
[qarm-qemu: QMIN route_cost, 12 bits: compute oracle of 193 qubits and 758 gates (32 result bits)
 from the machine code; Durr-Hoyer found x = 1381, value 0, with 626 oracle calls in 8 Grover searches (simulated)]
key: 90 (valid)
cheapest route: 1381 (cost 0)
```

With the release tools, `qarm-run legacy_search.qarm` does the same as the `qemu-aarch64` line.

## Options

| Option | Meaning |
| --- | --- |
| `--search FUNC=PRED:BITS` | states that `FUNC` returns some x < 2^BITS with `PRED(x) = 1` |
| `--min FUNC=COST:BITS` | states that `FUNC` returns an x with the least `COST(x)` |
| `--scan` | looks for such loops in the machine code and prints the options that would patch them |
| `--auto` | patches what `--scan` finds |
| `-o FILE` | the output binary |

The statement in `--search` and `--min` is the user's; the tool cannot prove it. In particular, a patched search
may return any key that matches, not only the first one.

## What the patch does

It adds an executable segment with one trampoline per function. `FUNC`'s first instruction becomes a branch to the
trampoline, which:

1. saves the arguments;
2. emits the `QSEARCH` or `QMIN` packet on `PRED`;
3. checks the runtime's answer by calling `PRED`, the program's own code;
4. returns the answer.

When the packet is not executed (a plain CPU), is declined, finds nothing, or the check fails, the trampoline
restores the arguments, runs the moved instruction and branches back into `FUNC`'s own loop. **The patched binary
behaves as before on every CPU.**

The patch is careful about the prologue:

- A `BTI` or `PACIASP` landing pad stays in place. With `PACIASP` the trampoline authenticates the return address
  before it returns.
- Every branch is direct, so BTI-guarded pages need no new landing pads.
- A PC-relative first instruction is refused.
- On x86-64, after `ENDBR64` the first instructions become a `JMP` to the trampoline and are moved there
  (`tools/qarm_patch_x86.py` holds the x86-64 part).

## Scanning

```
$ python3 tools/qarm_patch.py legacy_search --scan
cheapest_route: QMIN on route_cost, 12 bits (a counter to 4096 passed to route_cost, its result compared
                with the best so far): --min cheapest_route=route_cost:12
find_key: QSEARCH on valid_key, 12 bits (a counter to 4096 passed to valid_key, the loop left when it
          returns nonzero (cbnz)): --search find_key=valid_key:12
```

The scan looks for a counter from 0 to 2^BITS that is passed to a leaf function, whose result either leaves the loop
(a search) or is compared with the best so far (a minimum). It is a heuristic: what the function promises is still
for the user to confirm.

## Running patched binaries

- `qarm-run` and the QEMU plugin run them on AArch64 and x86-64.
- `qarm_exec.py` finds packets in every executable segment, so it runs patched AArch64 binaries too.
- Natively, every packet is skipped and the original loops run.
