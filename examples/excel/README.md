# Excel: use cases for QAOA

`QNative-usecases.xlsx` answers six business questions with the `QAOA` function of the Excel add-in
([bindings/excel](../../bindings/excel/README.md)):

| sheet | the question | bits |
| --- | --- | --- |
| Portfolio | finance: which three of eight assets to hold, from two years of monthly returns | 8 |
| Route | logistics: the shortest round from a depot through four stops | 16 |
| Loading | logistics: ten consignments on two vans, the loads as equal as they can be | 10 |
| Depots | supply chain: which depot sites to open, so that every customer area has one, at the lowest cost | 8 |
| Timetable | planning: ten courses on two days, so that few people have two courses on one day | 10 |
| Power | energy: which units to run to meet the demand at the lowest cost | 10 |
| Recipes | how wishes become rows of a cost table, for a problem of your own | |

Each sheet has its data in yellow cells, the cost table (bit i, bit j, cost w) that ordinary formulas compute from
the data, the `QAOA` formula on that table, the decision its bits mean, and every choice with its cost to check
`QAOA` against. The data are samples, invented for the workbook.

To use it: load `qnative.xll` in 64-bit Excel on Windows
([how](https://quantag.github.io/cpu-qpu/runtimes/excel.html)), open the workbook and press Ctrl+Alt+F9. Without
the add-in the cells of `QAOA` show `#NAME?`.

The sheets show how a question becomes a cost that a quantum computer can work on. Problems of this size are
solved faster, and with certainty, by trying every choice, as the sheets themselves do for the check.

`bindings/excel/make_usecases.py` writes the workbook, and `tests/test_excel_usecases.py` checks it.
