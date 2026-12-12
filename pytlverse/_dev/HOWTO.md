# Maintaining the pytlverse guide

The guide at https://cpan.ai/pytlverse/ is plain HTML in the folder above this one. Everything here is the source.
Jekyll skips folders whose names start with `_`, so nothing in `_dev` is published, but it stays in the repository.

| path | content |
|---|---|
| `chapters/*.md` | the text of each page, in Markdown |
| `outputs/*.json` | the captured output of every code chunk marked `{run}` |
| `data/benchmarks.json` | the numbers behind the charts |
| `templates/page.html` | the page layout (top bar, chapter list, "On this page") |
| `report/report_source.html` | the technical report; the build copies it to `../report.html` |
| `bench/` | the ATE benchmark scripts for both tools (chapter 7 links here) |
| `build.py`, `run_chunks.py` | the two scripts below |

The styles and the browser code (theme switch, site menu, code tabs, charts) are in `../assets/`.

## Requirements

Python 3.11 or later (pytlverse needs 3.11) with `markdown`, `pygments` and `jinja2` for the build. Rerunning the code chunks also needs a
checkout of https://github.com/cgpan/pytlverse with its dependencies installed; the chunks import pytlverse from
the checkout's `src` folder and read `examples/data/synthetic_odtr_n10000.csv`.

## Rerun the code of a chapter

```
python run_chunks.py --repo PATH/TO/pytlverse              # every chapter
python run_chunks.py --repo PATH/TO/pytlverse otr ate      # some chapters
```

Each chapter runs in a fresh Python process, from the root of the checkout, with all of its chunks sharing one
namespace, as in a notebook. The script stores each chunk's printed output and run time in `outputs/<chapter>.json`.
The multi-stage chapter takes about three minutes, each of the others less than half a minute. Run nothing heavy alongside, since
the pages quote some of these times.

## Build the pages

```
python build.py
```

The build writes `../index.html`, the chapter pages and `../report.html`. It stops with an error when the code of a
`{run}` chunk no longer matches its stored output: rerun that chapter first. The top bar comes from the site's
`_data/navigation.yml`, so rebuild after adding a tab to the site.

## Markdown extensions

- A code block whose info string ends in `{run}` (` ```python {run}`) shows the stored output below the code.
- `:::: tabs` ... `::::` holds code blocks with `{tab="Python"}`, `{tab="R"}` and so on in their info strings. A
  reader's choice of tab applies to every tab group on the site.
- `::: note Title`, `::: tip`, `::: warning` and `::: objectives` ... `:::` make call-out boxes.
- `<div class="pt-chart" data-chart="otr"></div>` draws the chart `otr` from `data/benchmarks.json`.

## Check the pages locally

```
python -m http.server 8765 --directory PATH/TO/cgpan.github.io
```

Then open http://localhost:8765/pytlverse/. The guide's own links work there; the other tabs of the top bar need
the Jekyll build of the site.

## Benchmark scripts

From the root of a pytlverse checkout:

```
python PATH/TO/bench/benchmark_ate.py --n-jobs 26                   # parity profile, all 10,000 rows
python PATH/TO/bench/benchmark_ate.py --profile fast --n-jobs 26
Rscript PATH/TO/bench/benchmark_ate.R --workers=26
```

`--n` (Python) and `--n=` (R) take a subset of the rows for a quick test. The single-stage treatment-rule benchmark
of chapter 7 is in the pytlverse repository, under `benchmarks/`.
