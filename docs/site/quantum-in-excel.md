# Quantum in Excel

<div class="hero">
<p class="lead">Use quantum computing from a spreadsheet, without learning how quantum computers work inside. Put
your data in cells, type one formula, and QNative builds the quantum program, runs it and writes the answer back
into the sheet.</p>
<p class="cta"><a class="btn" href="#install-it">Install it</a>
<a class="btn alt" href="#your-first-quantum-answer">Your first quantum answer</a>
<span class="ver">Excel on the web, Mac and Windows · free · Quantag IT Solutions GmbH</span></p>
</div>

Quantum computers are expected to help with a few kinds of problems: **choosing the best combination** out of very
many (which projects, which assets, which route), **simulating molecules and materials**, and **producing true
randomness**. QNative turns each of them into an Excel function. You describe the problem with your own numbers;
the add-in does the quantum part. Everything runs on your own computer, and nothing is sent anywhere.

![A portfolio chosen with QAOA in Excel: the data on the left, the chosen assets on the right](../images/excel-qaoa-portfolio.png)

## Install it

1. Download [manifest.xml](https://quantag.github.io/cpu-qpu/excel-web/manifest.xml) (right-click, **Save link
   as**).
2. Open a workbook in Excel on the web ([office.com](https://www.office.com)), then **Home > Add-ins > More
   Add-ins > My Add-ins > Upload My Add-in**, and choose the file. (In some versions the menu says **Advanced...**.)
3. A **QNative** button appears on the **Home** tab.

On a Mac, copy `manifest.xml` into `~/Library/Containers/com.microsoft.Excel/Data/Documents/wef` and restart Excel.
QNative has been submitted to Microsoft Marketplace; once it is listed there, it installs with one click from
Excel's **Add-ins** button.

**If your Excel uses semicolons** between the arguments of a formula (German, French, Ukrainian and many other
settings), type `;` where this page has `,`: `=QRAND(2; 3)`.

## Try it in one minute

Select **QNative** on the **Home** tab, then **Add a demo sheet**. A new sheet appears with five small examples,
each one formula. While a formula runs, its cell shows `#BUSY!` for a moment.

## Your first quantum answer

You have four projects and can do exactly two. Which two bring the most value?

Type the data into an empty sheet:

| | A | B |
| --- | --- | --- |
| 1 | **Project** | **Value** |
| 2 | Website | 5 |
| 3 | App | 4 |
| 4 | Training | 3 |
| 5 | Shop | 6 |

Next to it, the question goes into a **cost table** of three columns. Each row says "if we choose these, it costs
this much". The quantum algorithm looks for the choice with the lowest total cost:

| | D | E | F |
| --- | --- | --- | --- |
| 1 | **Choice** | **and** | **Cost** |
| 2 | 0 | 0 | `=-B2-30` |
| 3 | 1 | 1 | `=-B3-30` |
| 4 | 2 | 2 | `=-B4-30` |
| 5 | 3 | 3 | `=-B5-30` |
| 6 | 0 | 1 | 20 |
| 7 | 0 | 2 | 20 |
| 8 | 0 | 3 | 20 |
| 9 | 1 | 2 | 20 |
| 10 | 1 | 3 | 20 |
| 11 | 2 | 3 | 20 |

The projects are numbered from 0, in the order of the data: Website is 0, App 1, Training 2, Shop 3. Rows 2 to 5
are the projects on their own: choosing one earns its value, so its cost is minus the value. Rows 6 to 11 are the
pairs. The numbers -30 and 20 are the rule "exactly two": with them, any choice of one or three projects costs more
than any choice of two. You do not need to work such numbers out yourself; the recipes below give them.

Now, in H2:

```
=QAOA(D2:F11)
```

QNative answers in four cells: **`1001`**, the total cost **`-51`**, and two numbers about how sure the quantum
algorithm was. `1001` is the choice, one digit per project, **read from the right**: Website (the last digit) is
1, App 0, Training 0, Shop (the first digit) 1. The answer is **Website and Shop**, with a value of 11.

To read it without counting digits, put this into C2 and fill it down to C5:

```
=IF(MID($H$2, 6-ROW(), 1)="1", "yes", "")
```

**Change the question, and the answer follows.** Suppose Website and Shop need the same team, so they cannot be done
together. Make that pair expensive: change F8 (the row `0  3`) from 20 to 30. QNative answers **`1010`**: **App
and Shop**, the best pair without the conflict. Change a value in column B, and the choice changes again.

## From a question to a cost table

A cost table is a list of rows "choice, choice, cost". Every wish becomes a few rows, and the rows of several wishes
go into one table:

| your wish | its rows (choice i, choice j, cost) |
| --- | --- |
| choosing i costs c | `i  i  c` |
| choosing i earns g | `i  i  -g` |
| choosing i and j together costs c more | `i  j  c` |
| never i and j together | `i  j  P` |
| if i, then j too | `i  i  P` and `i  j  -P` |
| exactly k of a group | for each i of the group `i  i  P(1-2k)`, and for each pair of the group `i  j  2P` |

**P** is a penalty: the cost of breaking a rule. Take it larger than anything a broken rule could earn (in the
example, P = 10: with k = 2, the rows are -value - 30 and 20).

The **use-case workbook** (below) has a **Recipes** sheet with more wishes, and six sheets where the cost table is
built from the data by ordinary formulas, so you only change the data.

## Ready-made workbooks

Download, then open in Excel with the add-in installed (in Excel on the web, upload to OneDrive first). In each
sheet the yellow cells are yours to change; everything else follows.

**[QNative-usecases.xlsx](https://github.com/quantag/cpu-qpu/raw/main/examples/excel/QNative-usecases.xlsx)**,
business questions:

| sheet | the question |
| --- | --- |
| Portfolio | which three of eight assets to hold, from two years of monthly returns |
| Route | the shortest round from a depot through four stops |
| Loading | ten consignments on two vans, the loads as equal as possible |
| Depots | which depot sites to open, so that every area is served, at the lowest cost |
| Timetable | ten courses on two days, so that few people have two courses on one day |
| Power | which power units to run to meet the demand at the lowest cost |

Each sheet also checks QNative's answer against every possible choice, so you can see that it found the best one.

**[QNative-demo.xlsx](https://github.com/quantag/cpu-qpu/raw/main/bindings/excel/QNative-demo.xlsx)**, science:

| sheet | what you see |
| --- | --- |
| Random | random numbers from the quantum computer |
| Molecule | the energy of the hydrogen molecule, and its lowest value: -1.137, as chemistry textbooks give it |
| Dynamics | how four tiny magnets turn after a magnetic field is switched on, as a chart |
| Portfolio | three of six assets chosen for return and risk |

![The energy of the hydrogen molecule in Excel: QNative finds the lowest point of the curve](../images/excel-h2-energy.png)

![Four tiny magnets after a field is switched on: their average direction against time](../images/excel-qevolve-spins.png)

## Quantum random numbers

```
=QRAND(2, 3)
```

fills two rows of three random numbers between 0 and 1.

A classic use of random numbers is to estimate π. Put `=QRAND(1000, 2)` into A1: it fills A1:B1000 with 1000 random
points in a square. Then, in D1:

```
=4*SUMPRODUCT(--(A1:A1000^2+B1:B1000^2<=1))/1000
```

counts the points that fall inside a quarter circle, and gives about **3.14**.

On your computer the numbers are simulated. With the Windows add-in and an IBM Quantum account,
`=QRAND(2, 3, "ibm")` takes them from a real quantum computer.

## On a real quantum computer

Everything on this page runs on your own computer, which imitates a small quantum computer exactly. The Windows
add-in `qnative.xll` can also send the same formulas to IBM's quantum computers: add `"ibm"` as the backend
argument, for example `=QAOA(D2:F11, , , "ibm")`. How to connect an IBM Quantum account is in
[Excel add-in](runtimes/excel.md#quick-start-ibm-quantum-from-excel).

**What to expect.** The examples here are small enough that an ordinary computer can also try every choice, and
the workbooks do exactly that to check the answers. The point is to see how a real question becomes something a
quantum computer can solve, with the same formulas you would use when quantum computers grow.

## When something goes wrong

| the cell shows | what to do |
| --- | --- |
| `#NAME?` | Excel does not know the function. Check that the QNative button is on the Home tab, then reload the workbook. |
| `#BUSY!` | The calculation is still running; the larger workbook sheets take a few seconds. |
| `#QNATIVE!` and a reason | The cells could not be used, and the text says why, for example a cost table with an empty column. |
| `#SPILL!` | The answer needs more cells than are free. Clear the cells to the right and below. |

Every function, with all its options, is described in [QNative functions](functions/overview.md). For help, write to
[sergii.salata@quantag-it.com](mailto:sergii.salata@quantag-it.com) or open an issue on
[GitHub](https://github.com/quantag/cpu-qpu/issues).
