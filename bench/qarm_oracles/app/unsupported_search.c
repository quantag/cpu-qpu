/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * Predicates qoracle does not translate, through QSEARCH (bench/qarm_oracles): the runtime must decline each one
 * (W0 = 0) with a reason, and the program's classical path must answer. */
#include <stdio.h>
#include "qarm.h"
#include "../predicates/unsupported.c"

int main(void)
{
    int (*f[])(int) = {marks, calls, floats};
    const char *name[] = {"marks", "calls", "floats"};
    for (int i = 0; i < 3; i++) {
        int x = -1, r = qarm_search(f[i], 4, &x);
        printf("%s %s %d\n", name[i], r ? "found" : "none", x);
    }
    return 0;
}
