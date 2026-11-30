# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The benchmarks' clock and CUDA-Q's import, quietly (bench/README.md)."""
import time
import warnings

warnings.filterwarnings("ignore")
now = time.perf_counter
