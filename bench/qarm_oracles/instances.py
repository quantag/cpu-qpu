# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The benchmark family (WP1): bounded subset sum, as a feasibility check.

An instance is n weights W[0..n-1], a target T and a cap K. A candidate x (n bits, bit i = item i taken) is
feasible when the weights it takes sum to exactly T and it takes at most K items. The search contract: find any
feasible x, or report that none was found.

For each width n in WIDTHS, three instances from a fixed seed: none feasible, exactly one, several. The weights
are drawn first; then T is chosen among the targets with the wanted number of solutions, from the middle half
of the reachable sums where there is one (not a trivially small or large target). The solution counts
come from two independent references, which must agree: enumeration of all 2^n candidates, and a dynamic
program over (sum, items taken). They are ground truth for the benchmark, not information any search path gets.

    python3 bench/qarm_oracles/instances.py            writes instances.json and instances_heldout.json (WP5: a
                                                        second seed, kept for evaluating optimizations)
"""
import itertools
import json
import os
import random

WIDTHS = [4, 6, 8, 10, 12]
SEED = 20261130
HELDOUT_SEED = 20261203        # WP5: instances no optimization was developed on (instances_heldout.json);
                               # the first seed after 20261200 with every kind of instance at every width
KINDS = ("none", "one", "several")


def max_weight(n):
    """Weights below 2^(n/2 + 2): wide enough that the sums stay sparse, so a middle target can have no solution
    or exactly one (with weights below 32, every middle sum of 10 or 12 items is reachable many ways)."""
    return (1 << (n // 2 + 2)) - 1


def feasible(W, T, K, x):
    taken = [i for i in range(len(W)) if x >> i & 1]
    return sum(W[i] for i in taken) == T and len(taken) <= K


def count_by_enumeration(W, T, K):
    return sum(feasible(W, T, K, x) for x in range(1 << len(W)))


def count_by_dp(W, T, K):
    """ways[s][c]: subsets of the items seen so far with sum s and c items."""
    S = sum(W)
    ways = [[0] * (len(W) + 1) for _ in range(S + 1)]
    ways[0][0] = 1
    for w in W:
        for s in range(S, w - 1, -1):
            for c in range(len(W), 0, -1):
                ways[s][c] += ways[s - w][c - 1]
    return sum(ways[T][c] for c in range(K + 1)) if 0 <= T <= S else 0


def solutions(W, T, K):
    return [x for x in range(1 << len(W)) if feasible(W, T, K, x)]


def make(n, rng):
    W = [rng.randint(1, max_weight(n)) for _ in range(n)]
    K = n // 2
    S = sum(sorted(W)[-K:])                       # the largest sum K items can reach
    counts = {T: count_by_dp(W, T, K) for T in range(1, S + 1)}
    out = []
    for kind in KINDS:
        if kind == "none":
            pool = [T for T, c in counts.items() if c == 0 and T >= min(W)]
        elif kind == "one":
            pool = [T for T, c in counts.items() if c == 1]
        else:
            several = sorted({c for c in counts.values() if c >= 2})
            want = several[len(several) // 2] if several else None
            pool = [T for T, c in counts.items() if c == want]
        middle = [T for T in pool if S // 4 <= T <= 3 * S // 4]   # not a trivially small or large target
        pool = middle or pool
        if not pool:
            raise SystemExit(f"width {n}: no target with {kind} solutions; change the seed")
        T = rng.choice(sorted(pool))
        sols = solutions(W, T, K)
        assert len(sols) == count_by_enumeration(W, T, K) == count_by_dp(W, T, K)
        out.append({"name": f"bss{n}_{kind}", "width": n, "kind": kind, "W": W, "T": T, "K": K,
                    "solutions": len(sols), "first_solution": sols[0] if sols else None})
    return out


def generate(seed=SEED):
    insts = []
    for n in WIDTHS:
        insts += make(n, random.Random(seed + n))
    if seed != SEED:
        for i in insts:
            i["name"] = i["name"].replace("bss", "held")
    return {"family": "bounded subset sum", "seed": seed, "max_weight": {n: max_weight(n) for n in WIDTHS}, "widths": WIDTHS,
            "contract": "find any x with sum of W[i] over set bits == T and popcount(x) <= K; or report none found",
            "instances": insts}


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    for seed, name in ((SEED, "instances.json"), (HELDOUT_SEED, "instances_heldout.json")):
        d = generate(seed)
        json.dump(d, open(os.path.join(here, name), "w"), indent=1)
        for i in d["instances"]:
            print(f"{i['name']:16} W={i['W']} T={i['T']} K={i['K']}: {i['solutions']} solutions")
