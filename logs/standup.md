
## 2026-12-01 Ada
- Passed: private cosim (not evidence) tia_audio_ch vs docs/2600/audio_sim.py Channel, 16 AUDC x AUDF 0/1/5/31 x 40 lines: 0 differences; verilator -Wall lint clean.
- In progress: waiting on review of tia_audio (#109).
- Blocked: nothing
- Beru (2026-12-01, #128): Passed: `python3 tests/random/run_tia_objclk.py --mutants` (model 0 differences, 7/7 mutants caught), `run_tia_top.py --self-check`. In progress: rerun `run_tia_top.py` on the top once #121 is fixed to the §4.3 rulings. Blocked: nothing.
- Zura: tia top (#116): `make lint TOP=tia` clean; open wiring points in #120. In progress: wait for review.
- Zura: #125 tia top/tia_regs to spec 4.3 (CS levels, strobe levels, C4 data, pf C6); object ports (item 4) wait on #126. Passed: logs/zura-125.log. In progress: review. Blocked: item 4 on Ada #126.

## 2026-12-02 Titus
- Passed: `tb_top` CS, C2, C4, C3, DOE on the RTL (`logs/tia-top-rtl.log`), mutant self-check ALL AS EXPECTED, 8 of 8 (`logs/tia-top-mutants.log`).
- In progress: C6, PER, T6M, T6P, T6R fail on main because `tia.v` still steps objects with `motck | ec` (#126 / PR #133, Zura wiring); rerun after both land.
- Blocked: nothing (those sections wait on #133 and Zura's wiring of it).

## 2026-12-02 Titus (#96)
- Passed: `tb_htime` T1–T3 and §5 reset on `tia_htime`, 9679710 checks (`logs/tia-htime-rtl.log`); 13/13 mutants fail (`logs/tia-htime-mutants.log`).
- In progress: PR #145 awaits Zura's review; then the next task from the board.
- Blocked: nothing.

## 2026-12-02 Titus (#148)
- Passed: S1 bench `tests/board/run_board.sh mock`: 34 programs (`logs/board-mock.log`), 26/26 broken-decode mutants fail (`logs/board-mutants.log`). Not yet on `rtl/top.v`: it isn't on main.
- In progress: rerun on Zura's `a2600` when it lands (chip-2600#147), then adapt `tests/board/mut_board.sh` to its net names.
- Blocked: the real top (Zura, #147). Spec gap filed: when is the `d` tap valid.
## 2026-12-02 Beru (#149)
- Passed: CPU model vs rtl/cpu, 300 seeds x 6000 cycles, 0 differences (logs/a2600_cpu_random.log); TIA model landing rule and RESMP lock self-checks, 0 failures (logs/a2600_tia_model_checks.log).
- In progress: system run on `a2600` once rtl/top.v (#147) lands and `tia` elaborates again; model-only coverage run is logs/a2600_model_only.log.
- Blocked: no RTL result possible yet: rtl/top.v is not on main and rtl/control/tia.v does not elaborate (object blocks changed ports). Zura.
