/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * The debugging predicate (bench/qarm_oracles, WP1): one marked input. Circuit correctness only; no result of the
 * study rests on it. The includer defines KEY. */
int is_key(int x) { return x == KEY; }
