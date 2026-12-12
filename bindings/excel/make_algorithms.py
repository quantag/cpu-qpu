#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Writes the workbooks of quantum algorithms into examples/excel/algorithms: learning material for the Excel
add-in (qnative.xll), a lesson sheet for each algorithm.

    python3 bindings/excel/make_algorithms.py [NAME ...]      (NAME: fundamental, ...; all when none is given)

tests/test_excel_algorithms.py checks them. Needs openpyxl."""
import importlib
import os
import sys

from openpyxl import Workbook

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from algorithms.common import Book  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "..", "examples", "excel", "algorithms"))
NAMES = ("fundamental", "optimization", "ml", "numerics", "chemistry", "finance")


def build(name):
    """(the Book, with its workbook) of algorithms.<name>"""
    mod = importlib.import_module("algorithms." + name)
    wb = Workbook()
    wb.remove(wb.active)
    book = Book(wb, mod.TITLE)
    mod.build(book)
    wb.calculation.fullCalcOnLoad = True
    return book, mod.FILE


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for name in sys.argv[1:] or NAMES:
        book, file = build(name)
        path = os.path.join(OUT, file)
        book.wb.save(path)
        print(path)
