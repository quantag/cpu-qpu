# QNative for Excel on the web

The QNative worksheet functions for Excel on the web, Excel on Mac and Excel on Windows, as an Office add-in. The XLL
add-in (`bindings/excel`, `qnative.xll`) is native Windows code, which Excel on the web and on Mac cannot load; this
add-in runs the same functions in the browser, with libqarm compiled to WebAssembly (`bindings/js`).

```
=QCOUNTS("h 0; cx 0 1", 1000)          a Bell pair measured 1000 times: each outcome and its count
=QVQE(A14:B18, D14)                    the lowest energy of a Hamiltonian, and its parameters
=QAOA(A24:C31)                         the bits that make a cost small
=QNATIVE()                             what is loaded
```

The formulas are those of the XLL add-in: the same names, with no prefix, and the same arguments, defaults, results
and messages, because both are adapters of `bindings/core`. A workbook written for one works with the other. (An
add-in's custom functions usually get its namespace as a prefix, `QNATIVE.QCOUNTS`; because the manifest names
`qnative.xll` as the equivalent add-in, Excel gives them the XLL's names instead.)
They run on the **exact** and **simulator** backends, on the user's computer, in the browser: nothing is sent
anywhere. The `ibm` and `qdmi` backends need the native library, so a cell that asks for them says
`#QNATIVE! ... no ibm backend`.

## Install

Excel on the web: open a workbook, then **Home > Add-ins > More Add-ins** (or **Advanced...**) **> My Add-ins >
Upload My Add-in**, and choose `manifest.xml`, downloaded from
[quantag.github.io/cpu-qpu/excel-web/manifest.xml](https://quantag.github.io/cpu-qpu/excel-web/manifest.xml).
The Home tab then has a **QNative** button. Its task pane adds a demo sheet and lists the functions, each with an
example to insert.

An organization can deploy it to everyone from the Microsoft 365 admin center (**Settings > Integrated apps > Upload
custom apps**, with the same `manifest.xml`). On a Mac, Excel loads a manifest copied into
`~/Library/Containers/com.microsoft.Excel/Data/Documents/wef`.

## Files

| File | What it is |
| --- | --- |
| `manifest.xml` | the add-in for Excel: custom functions with the XLL's names, a shared runtime, the QNative button, and `qnative.xll` as the equivalent add-in on Windows |
| `taskpane.html` | the add-in's page: Excel keeps it loaded for the functions, and shows it as the task pane |
| `functions.js` | registers the functions (`CustomFunctions.associate`) and sends each call to the worker |
| `worker.js` | a Web Worker with libqarm.wasm, so a long `QVQE` or `QAOA` does not block the page |
| `adapter.js` | Excel's values to libqarm.js's, and the result back: what `qnative_xll.c` does for the XLL add-in |
| `functions.json` | the functions' metadata for Excel, made by `make_functions_json.py` from `bindings/core` |
| `icon-*.png` | the icons, drawn by `make_icons.py` |
| `test.mjs` | checks of the adapter in Node.js |
| `support.html`, `privacy.html`, `terms.html` | the support page, privacy policy and terms of use that the Marketplace listing links to |
| `marketplace.md` | what to enter in Partner Center: the listing texts and the notes for the reviewer |

The documentation site serves these files, with `libqarm.js`, `wasi.js` and `libqarm.wasm` from `bindings/js`, at
`https://quantag.github.io/cpu-qpu/excel-web/` (`tools/build_docs_site.py` copies them into `docs/html/excel-web`).
To serve them from another HTTPS site, copy that folder there and replace the address in `manifest.xml`.

## Windows: the XLL add-in and this one

`manifest.xml` names `qnative.xll` as its equivalent add-in. Where `qnative.xll` is installed, Excel on Windows uses
it (with the `ibm` and `qdmi` backends) and not this add-in. Microsoft documents that a workbook with the XLL's
functions, opened and saved where both add-ins are installed, keeps working on the web and on Mac with this add-in.

## Check

```bash
python3 bindings/excel-web/make_functions_json.py --check   # functions.json matches bindings/core
node bindings/excel-web/test.mjs                            # the adapter on libqarm.wasm
python3 -m tests.test_excel_web                             # also the manifest, and the task pane in Chrome
```
