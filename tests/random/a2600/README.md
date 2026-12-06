# tests/random/a2600: system-level random test (spec 8.2 "C8-equivalent", chip-2600#149)

Random 6507 programs run on `a2600` (rtl/top.v) and on the board model `ref/a2600.py`, compared **every model tick on every output port**
(`syn blk lum col aud0 aud1`) and on the CPU-bus taps (`a[12:0] d rw`, in the `cyc` tick of each cycle, spec 2.3 / #158).

| File | What |
|------|------|
| `ref/m6507.py` | 6507 cycle model: 151 documented opcodes + D6's `$04` and `$AB #0`, bus cycle per cycle, RDY halts reads only |
| `ref/tia.py` | the whole TIA as one tick-level model, composed from the existing ref/ blocks under spec 4.3 (C1–C6) |
| `ref/a2600.py` | the board: decode, cartridge, RIOT (`ref/m6532.py`), bus residue, idle inputs, Φ2 = the TIA's Φ0 |
| `gen.py` | random program generator (legal control flow, TIA/RIOT-biased accesses, a visible picture from the start) |
| `run_cpu.py` + `tb_cpu.sv` | CPU-level check: `rtl/cpu/m6502.v` vs `ref/m6507.py`, bus trace per cycle, random RDY |
| `check_tia_model.py` | self-checks of `ref/tia.py` against the spec contracts it is built to meet (landing rule, RESMP lock) |
| `check_pf_vblank.py` | #265, spec 6.4 PF cell sampled at tick 2n-3 (first new cell n >= 3c+5) and 6.2 VBLANK D1 gates blk from colour clock 3c+4 (model only, 12 cases) |
| `check_grp_latency.py` | #289, spec 6.5 "Player graphics read latency": mid-copy REFP0 / VDELP0 writes at c = 24 vs the spec pixel sets (model only; fails 0/2 on the old model) |
| `check_nusiz_live.py` | spec 6.5 "NUSIZ written during a player scan" worked examples + #212 shrink cases + RESMP lock after a shrink (model only) |
| `triage_299.py` | #299: directed reproducers, one per root cause of the run_tia residue on main (RES in HBLANK after RES, RES after RSYNC, WSYNC rdy tick, consecutive HMOVE) |
| `run_tia.py` + `tb_tia_cmp.sv` | TIA-level compare, rtl `tia` vs `ref/tia.py` per tick (same machinery, no CPU) |
| `run_res_landing.py` | RES landing sweep (#196): RESP0 (NUSIZ 0, 7), RESM0, RESBL at every c = 0..75 vs the §6.5 rule by hand, with no / 1 / 2 / 5 / 13-cycle / 76-cycle (one line) earlier RES. `--model-only` takes ~35 s per mode (~3.5 min for the default six); the RTL run is ~1.5 min per mode (`heavy`). The model passes 286/286 in every mode (a RES in HBLANK now restarts the blank-arm start itself, found by `--pre 13`, #196). `--vis` (#223): a visible RES at c1 on line L, then an HBLANK RES (c2 = 0..21) on L+1 → P 3 / M 2 on L+1 (spec 6.5, unconditional). Model 264/264; RTL on main 0/264 (draws nothing on L+1: RTL gap, chip-2600 issue for Ada), as `--pre 13` is 40 red on the RTL |
| `run_midline_res.py` | #435 (sweep of #219): RES at every c during a mid-line HMOVE, P0/M0 x NUSIZ 0..7, 2 lines, arms HMOVE c=20/30/45 (HM $70) and c=25 (HM $90), rtl vs ref; `--rep OBJ NZ HM HMC C LINES` single-case reproducer. Log `logs/midline_res_435.log` |
| `run_inflight_res.py` | #229 (from the #228 review): part A = RESP0 in the visible region with the post-`rst` blank-arm start in flight (NUSIZ 0/5/7, c = 20..30), part B = RESMP0 released while P0's scan wraps the line edge (c2 = -6..70), rtl vs ref per pixel. A passes 33/33 (the ref now takes the advance of the strobe's own clock and loses s+1, s+2, spec 6.5 "RES vs what is already in flight"). B is red on the RTL (142/154): lock point and line-edge blank arm, issue for Ada. Log `logs/a2600_inflight_res_229.log`. Part G (#354): RESMP release whose window opens in the lock's 2nd clock lands M0 at P0 + 3/5/9, one early (spec 6.5 "level gate"); model green 135/135, RTL red on the 3 window cases (+4/+6/+10), `logs/a2600_inflight_res_g_354.log` Part J (#398): in-flight due column 158..4 across a line-end RESMP lock (both families, release (4,0..2), NUSIZ0 0/5/7), 126 cases; model green, RTL log `logs/inflight_res_j_pre400.log` is pre-#400 (38 line differences). Part L (#403, now in the default parts; RTL fixed by #409): RESMP release at the line wrap, RESP0 at (1,72..75), release (3,18..33), 768 cases, model vs RTL 11 line differences on main ae84a53, `logs/inflight_res_l_pre_fix.log`; after #409: 0 differences, `logs/inflight_res_l.log` |
| `check_resmp_gate.py` | #387 (from the #384 review): spec 6.5 "RESMPx output gate": a RESMP0 write (lock 0 -> 1, release 1 -> 0) changes M0 from pixel s + 1 exactly as an ENAM0 write in the same cycle (216 cases: width 1/2/4/8 x HMM0 phase x c = 28..36). Model and rtl 216/0; fails 30/216 on the live-gate model. `logs/resmp_gate_387.log` |
| `run_rsync.py` | RSYNC bench (#208, from #199/#201): single + consecutive-pair RSYNC at every line cycle c = 0..75 × P0/M0/BL/PF alone, plus burst stress (1–5 RSYNCs, WSYNC/HMOVE/RESxx next cycle, read/write between, RSYNC-looking bus while Φ2 is low), rtl `tia` vs `ref/tia.py` per tick, every port. `--selfcheck` runs two mutants of `rtl/control` (main before #201; #201 before its `hblank_nx` follow-up) that must fail. `--norsync` is the control of the stress. `heavy`, ~12 min |
| `run_a2600.py` + `tb_a2600.sv` | the system compare |
| `bucket_332.py` | #332: per differing system seed, delta-debugs the captured TIA writes to a minimal set (rtl `tia` vs ref) |

## Status (2026-12-05, chip-2600#332): random vs RTL on main 8534432
* **System, `rtl/top.v`, 200 seeds x 60000 ticks** (`logs/a2600_system_random_rtl_332.log`): **21 of 200 seeds differ** (was 124 on c21a1a1, #299). 18 `lum`+`col`, 1 `col`, 1 `lum`, 1 `tap_d` (a collision bit). Not 0: the KPI is not met. Seeds 86 (#316) and 110 (#315): **0 differences**.
* **TIA level, `run_tia.py` 6 seeds x 40000** (`logs/a2600_tia_random_332.log`): 4-132 differences per seed (was 288-532), 0 on `rdy`; seed 2 4, 5 14, 6 32, 3 and 4 74, 1 132.
* **`triage_299.py`** (`logs/a2600_tia_triage_332.log`): 0 failing cases in A (RES after RES in HBLANK), B (RES after RSYNC), C (WSYNC rdy tick), D (consecutive HMOVE).
* **What is left, by cause** (`bucket_332.py`: board stimulus of each differing seed, delta-debugged to the minimal write set; `logs/a2600_bucket_332.log`):

| cause | seeds | n | issue |
|---|---|---|---|
| HMOVE with a width-2 missile (NUSIZ D5-D4 = 01) | 58, 98, 121, 157 | 4 | #272 (consistent with its description; not rerun with a fix, #272 waits for #271) |
| ENAMx / RESMPx / VDELBL write landing against a drawn pixel | 16, 35, 60, 82, 161, 192 | 6 | #340 |
| NUSIZ write while a missile is drawn (width or copies) | 19, 37, 44, 73, 77, 150, 162 | 7 | #341 |
| player NUSIZ in two consecutive cycles | 52 | 1 | #342 |
| RESMPx release in HBLANK | 145 | 1 | #343 |
| HMOVE then RSYNC three cycles later | 190 | 1 | #344 |
| RESP1 + RESBL at c73, P1/BL collision bit | 185 | 1 | #345 |

  #205 (RES at c = 74) and #219 (RES inside an HMOVE pass) match none of the 21 minimal cases. 19 of 21 seeds are missile-related; the spec is silent on the consumer side of the missile enable and size lines, so #340/#341 go to Igris for a ruling before either side is changed. The mapping is by the minimal write set, not by a fix: the cause of the 4 #272 seeds is unconfirmed until it lands.
* Run: `heavy python3 tests/random/a2600/run_a2600.py --seeds 200 --ticks 60000`, `python3 tests/random/a2600/bucket_332.py SEED...`. Note: `run_tia.py`, `triage_299.py` and `bucket_332.py` share `build/a2600/tb_tia_cmp.vvp`; do not run them at the same time (a rebuild under a running one crashes vvp).

## Status (2026-12-02)
* **CPU model vs RTL: done.** 300 seeds × 6000 cycles, random RDY, 0 differences (`logs/a2600_cpu_random.log`). All 153 opcodes (151 + D6's two) execute.
  Two bus facts were *measured on the RTL*, not taken from a datasheet, and are in `ref/m6507.py`: the reset sequence has **three** reads at the PC (a 6502
  has two) before the three stack reads and the vector, and RDY is **ignored from reset release until the first opcode fetch**.
* **TIA model self-checks: done** (`logs/a2600_tia_model_checks.log`): RESPx/RESMx/RESBL landing rule for every strobe cycle c = 8…72 (both arms, three objects, 0 failures)
  and the RESMP lock +4/+6/+10 (0 failures).
* **Random runs on the real RTL (2026-12-04, chip-2600#299): NOT 0 differences, and the causes are known.**
  * **System, `rtl/top.v`, 200 seeds x 60000 ticks** (`logs/a2600_system_random_rtl_299.log`, main df6a7cf): **124 of 200 seeds differ**. 84 on `lum`/`col` only, 14 `lum`/`col` + `tap_d`, 9 + `tap_a`, 5 `col` only, 5 `tap_d` only (all bits 7/6 of a CX read: collisions), 2 `lum` only; `tap_a`/`tap_rw` differences only after a CPU path diverged (a wrong collision bit changes a branch). Not `syn`, `aud0`, `cyc`. CPU model vs RTL (above) is still 0.
  * **TIA level, `run_tia.py` 6 seeds x 40000** (`logs/a2600_tia_random_299b.log`, main cb18a88, after #308 fixed): 288-532 differences per seed, 0 on `rdy` (was 19-25 per seed: the WSYNC strobe, chip-2600#308, fixed), `d_out` 8-38 (collision reads only, bits 7/6, 0 `d_oe`), `lum`/`col` 116-252.
  * **Causes** (delta-debugged cases and sweeps in `triage_299.py`, `logs/a2600_tia_triage_299.log`):
    1. RESPx/RESMx in HBLANK draws its own start on the RTL, none in the model (spec 6.5 "No start of its own, in HBLANK too"); also when HBLANK is reached by an RSYNC at c >= 22: **chip-2600#279** (Ada). All ~30 delta-debugged lum/col cases and every `d_out`/`tap_d`-only seed checked (6, 8, 62, 102, 185) contain a RES or are a collision bit of such objects. Cases with HMOVE next to a RES, RES at c = 74/75 and missile width may belong to #219/#205/#272; only separable once #279 lands (rerun `run_tia.py`).
    2. Two HMOVE writes in consecutive cycles, c = 1 mod 4: **chip-2600#315** (Igris: spec 6.6 "Second HMOVE during a pass [check]" leaves it open). Seed 110 (7656 lum diffs, blk) is this.
    3. Seed 86 `aud1` from tick 22651 after an AUDF1 rewrite: **chip-2600#316** (Beru), not reproduced at TIA level yet.
* **D7 (random power-on) is not covered on the RTL.** The models take it (`Board(poweron=True)`, `--poweron` is model-only); the RTL can only be given
  the same state by hierarchical deposit, which needs the names in Zura's top.

## Model choices the spec does not fix (each is one line to change; a ruling from Igris turns them into spec text)
1. **RDY/read sampling tick** (`ref/a2600.py` `_end_cycle`): ruled in spec 2.3 (#158): RDY is taken in tick 6c+5, read data and the taps in the `cyc` tick 6c+6.
2. **Reset hand-over** (`Board.RESET_TICKS`): `rst` high for 8 ticks, the CPU's reset sequence starts at the first Φ2 pulse after it falls. The TIA is in reset (no Φ0) while `rst` is high,
   so how the real top gives the core its `ce` pulses during reset is Zura's.
3. **PF index past 19** (`ref/tia.py`, A1): saturates at 19, as `rtl/datapath/tia_pf.v` documents. The spec is silent; only visible through PF collisions in HBLANK.
4. **Start delay of the object scanners** (`Tia.START_DELAY` p 6, m 5, b 5 advances after the counter leaves a decode state): calibrated so the §6.5 landing rule holds for every strobe cycle;
   spec 4.3 ruling 5 puts the delays in the blocks and names the landing rule as the contract.
5. **RESMP lock event** at player main-scan clock 2w − 2, applied for two clocks like a RESMx strobe: the only placement that meets +4/+6/+10 with a causal rule.
6. **Bus residue**: the CPU's write data counts as "driven"; a read of an unmapped bit returns the residue of the last cycle (spec 8.1 *Decision*, proposed).

## What the programs exercise (model-only run, `logs/a2600_model_only.log`)
Every TIA register including mirrors (`$0100`, `$0140`, `$0200`…), RESxx/HMOVE/HMCLR/WSYNC/RSYNC/CXCLR, RIOT RAM, I/O and timer with mirrors, cartridge reads, writes to the cartridge,
RDY-halted reads, JMP (ind) with the NMOS page-wrap bug, BRK/RTI, JSR/RTS, decimal mode. Control flow is mostly forward so that every instruction runs.

## Directed checks (#160): `run_directed.py`
`STA WSYNC; STA HMOVE` writes at c = 2 (§6.6); input pins falling on every edge of the cycle (INPT4 and SWCHA together), RTL read data vs the model for the
edges that start ticks 6c+1 … 6c+5 (the edge that starts the `cyc` tick is outside the spec and only printed). The bench takes `+PINS=file` (per-tick inpt, swcha).
**Status:** `rtl/top.v` on main has no `cyc` port and reads RDY unregistered (#158 changed the spec, not the RTL), so the bench does not compile on main.
Logs `logs/a2600_directed_scratch_rtl*.log` / `a2600_system_random_scratch_rtl.log` ran on a scratch copy of the top with `assign cyc = ce;` and
`reg rdy_q; always @(posedge clk) rdy_q <= rdy;` as the core's RDY (the unregistered variant fails the WSYNC check with c = 1: negative control). They are not a conformance claim for main.
The bench also deposits RIOT RAM/timer state (`dut.u_riot.*`) to the model's initial values: RIOT RAM and timer are unreset (spec 2.2), so without it reads give x.

## Objects after `rst`, every NUSIZ code (#169): `run_rst_nusiz.py`
Directed rst-then-enable (spec 5 "Objects after rst", #164/#166): P0, P1, M0, M1, BL each alone plus all five together, NUSIZ 0..7, plain register writes in line 0, no RES, no HMOVE.
Oracle is spec 5 written out in the script (main absent on line 0, copies at P 19/35/67 and M 18/34/66 on line 0, main P 3 / M, BL 2 / stretched P 4 from line 1), pixel x counted from the first visible tick (132 of the run). `--model-only` passes 48/48 (model = spec).
**RTL on main (with #170): 48/48 pass**, 252 lit line-0 pixels (non-vacuous). History: on the pre-#170 RTL it failed 48/48, always exactly one pixel early (P 2, M/BL 1, stretched P 3, copies 18/34/66 and 17/33/65), the #164 bug.
Log: `logs/a2600_rst_nusiz.log`. Run: `heavy python3 tests/random/a2600/run_rst_nusiz.py`. d_out is compared only where d_oe drives it (as #168).

## RSYNC bench (#208): `run_rsync.py`
Logs: `logs/a2600_rsync.log` (main), `logs/a2600_rsync_selfcheck.log` (mutants), `logs/a2600_rsync_control.log` (stress with every RSYNC a no-op).
Choices: `rdy` is compared except the tick where it falls at WSYNC (1 tick late in the RTL on the bare `tia`, the #187 timeline question, invisible on the board); the stress skips its set-up lines
(the after-rst / first-RES pixels differ from the model by a pixel with random NUSIZ, with or without RSYNC, found while building this: not RSYNC, not covered here);
with objects drawn, the stress's HMOVE/RESxx-next-cycle tails are replaced by a plain write, because they hit the open non-RSYNC residues (RES vs pixels in flight, #220) and the `--norsync` control of the same traffic fails too (they stay in the "bare" stress, where blk/syn are checked).
