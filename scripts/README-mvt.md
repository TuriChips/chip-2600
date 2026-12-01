# MVT runner (spec §9 item 1, §2.3)

`scripts/run_mvt.sh` runs the 81 in-scope MVT ROMs (54 self-tests, 27 screenshots) on the `a2600` system top under Verilator. Nothing from MVT is committed (rule 9): `sw/fetch_mvt.sh` puts it in `build/mvt/` (git-ignored), checked against the pinned hashes.

## Run

```
sw/fetch_mvt.sh                      # once: ROMs + reference PNGs into build/mvt/ (hash-checked)
scripts/run_mvt.sh harness/sanity    # one ROM: <sub>/<test>, from build/mvt/roms/<sub>/<test>_ntsc.a26
scripts/run_mvt.sh --all             # all 81, one at a time, through `heavy`; ends with
                                     #   "MVT RTL: N/54 self-tests, M/27 screenshots"
scripts/run_mvt.sh --check           # dry run against the stub: PNG round trip + one self-test + one screenshot
scripts/run_mvt.sh --stub --all      # whole flow against the stub (pass/fail numbers are meaningless)
BUDGET_FRAMES=1200 scripts/run_mvt.sh --all   # change the self-test budget
```

Exit status is 0 only if every ROM passed (`--all`: exactly 54 and 27). A ROM is a screenshot test iff its reference PNG exists in `build/mvt/refs/`. Our frame for each screenshot is written to `logs/mvt/<sub>/<test>.png`.

## What it does
- **Cartridge and inputs:** the harness (`tests/mvt/mvt_main.cpp`) is the cartridge port model: `cart_d = rom[cart_a]`, 4 KB image. Idle inputs per §8.1 (`swcha_in` = `$FF`, `inpt` = 1, `swchb_in` = `$0B`), 16 clocks of `rst`, then run.
- **Self-test:** watches `a`, `d`, `rw` for a write to RAM `$80` (any mirror: A12 = 0, A7 = 1, A9 = 0, low 7 bits = 0). `$A5` = PASS, `$5A` = FAIL; a write counts when it is stable for 2 model clocks. After the verdict it runs 3 more lines so `$81`–`$83` land, and a fail prints `code=`, `observed=`, `expected=` (MVT `include/result.h`). **Budget: 600 frames of 262 lines** (constant `DEFAULT_BUDGET_FRAMES`, printed in every result line, about 36 M colour clocks; the 5 M-instruction cap in missingno is far above that). No verdict in budget prints `VERDICT NONE` and counts as a fail. 600 is unmeasured: tune it from the first real run.
- **Screenshot:** capture 160-pixel lines of 7-bit codes `{col, lum}` (0 where `blk`), pixel *x* = colour clock 68 + *x*. A line is a VSYNC line if `syn` is asserted for more than half of it; a frame is the run of non-VSYNC lines between two VSYNC blocks. **Frame rule:** step 8 frames, keep the last (`FRAME_NUMBER = 8`), each step allowed 400 lines: missingno `crates/systems/vcs/tests/accuracy/common/mod.rs:116-122` and `:34`, at the pinned commit (`docs/mvt-report.md` §4). Compared pixel-exact with `ref_codes()` of the reference PNG (`sw/mvt_ref.py`); **height is compared too** (missingno compares only the overlap): a short frame is a FAIL here and reported as `HEIGHT n vs reference m`. Settle with Beru/Igris whether that stays.

## Assumptions to confirm against the real `a2600` (marked `[check]` in the sources)
1. One model `clk` per half colour clock (§D2), so the harness samples video every 2nd `clk`.
2. `syn` polarity (§6.2 `[check: LD s1 C8]`): `SYN_ACTIVE_HIGH` in `mvt_main.cpp`. HSYNC onset locks the line phase to colour clock 20.
3. Bus taps `a`/`d`/`rw` are outputs, sampled each model clock; there is no Φ2 strobe port, hence the 2-clock stability rule.
4. `{col, lum}` is the table index of `palette.rs` (`mvt-report.md` §4).
5. `midline-resp`'s reference is 260 lines, not 259 (`mvt-report.md` §4): it is compared at its own height.

## The stub
`tests/mvt/a2600_stub.sv` is **not the 2600**: no CPU, no TIA. It has the §2.3 ports, writes `$81`–`$83` then `$A5` to `$80`, and draws a made-up 262-line frame. It exists so the runner can be built and dry-run before `a2600` lands; every stub result line says `STUB`. Its log is `logs/mvt-stub.log`: self-tests PASS, screenshots FAIL (it draws no MVT picture), which is the expected outcome. Without `--stub` the runner needs the real RTL (`rtl/files.f` for `TOP=a2600`) and refuses to run until it exists.

Known limit (first real run): the self-test verdict is any 2-clock-stable write of data to the $80 mirror, so a stack push of $A5/$5A to a mirror could false-pass. Check the first real failures by hand.
