# release-check (chip-2600#466)

`heavy make release-check` runs the whole release evidence set on the checked-out commit, one item after another (never in parallel),
and writes `logs/release/<short-sha>/`. It does not stop at the first failure; exit status is 1 if any item failed.

    heavy make release-check                       # all items
    heavy make release-check ARGS="--only sst"     # rerun one item (repeat --only for several)
    heavy make release-check ARGS="--layout"       # opt-in: also runs synth/run.sh (Leo's flow, not edited here)

| item | command | pass |
|---|---|---|
| mvt | `scripts/run_mvt.sh --all` | 54/54 self-tests, 27/27 screenshots |
| tia_random | `run_tia.py --seeds 50 --ticks 40000` | exit 0 |
| system_random | `run_a2600.py --seeds 200 --ticks 60000` | exit 0 |
| inflight_res, res_landing, midline_res, tia_model | default `tests/random/a2600` runners (`midline_res --arm all`) | exit 0 |
| mvt_model | `tests/random/run_mvt_model.py` over every screenshot ROM with a reference PNG | all match |
| sst | `make sst` | exit 0 |

Each `<item>.log` starts with the commit sha (and says DIRTY if tracked files differ). `summary.txt` has one line per item: PASS/FAIL, the
total line (`summarize()` in release-check.sh: "N of 50 seeds differ" for tia_random, the parts with differences for inflight_res, the `sst-rtl:` total for sst, else the log's last line), start and end time (UTC), and a note if the tree is dirty. `--only` rebuilds the summary from the
per-item `.res` files, so earlier items of the same sha stay listed. The MVT ROMs are fetched by `scripts/run_mvt.sh` (`build/mvt`, not committed).
Run it once on the release candidate; do not start it while another `heavy` job holds the lock (it waits).
