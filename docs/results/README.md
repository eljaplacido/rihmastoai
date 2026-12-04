# Results

One report per revision: what was run on it and what it showed, gathered from the real outputs by
`python tools/results_report.py`. Each report has a Markdown page and a self-contained HTML twin, named
`<date>-<short sha>`. Whatever was not run for a report says *not run*: it is never counted as passed,
and never as 0. A browser test module whose tests all skipped (no Chrome on the machine, say) drove no
browser, so the Browser tests row says *not run* unless a module passed or failed.

Latest: not run yet. No report has been built for a revision in this repository so far.

## Make one

1. Run the suite and keep its output: `python tools/ci_run.py --shards 2 > run/suite.txt`.
2. Run the quality gate: `python tools/quality.py --gate > run/gate.txt`.
3. Run the browser tests verbosely, with screenshots of the tour:
   `RIHMA_UI_SHOTS=docs/screenshots/<short sha> python -m unittest -v tests.test_ui_tour_shots ... > run/browser.txt 2>&1`.
4. Build the report, which also runs the contract check and the trace:
   `python tools/results_report.py build --run run --run-contract`.

It writes the report here and points the *Latest* line above at it. The screenshots come from a
`rihmasto demo` home, so they show no real project, person or machine.
