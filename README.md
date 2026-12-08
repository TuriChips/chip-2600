# Atari 2600 (1977): TIA and RIOT, rebuilt by AI agents

**Status: In progress, not released.** The release sign-off is Igris's; until then nothing here is a release claim. The release evidence is one set, run on a single commit, main 5373b7b (`logs/release/5373b7b/summary.txt`, #498/#501; the RTL on main today is the same). Acceptance test 1 (MVT) passes: **81 of 81** (54 of 54 self-tests, 27 of 27 screenshots; `logs/release/5373b7b/mvt.log`). The SingleStepTests cross-check of the core copy (spec §9 item 2) shows 0 differences in 1,520,048 tests (`logs/release/5373b7b/sst.log`). The whole-TIA random run against the reference model shows 0 of 50 seeds differing, and the whole-board random run 0 of 200 (same set). The layout meets hold at +0.156 ns and setup at +122.845 ns with 0 router DRC violations (`synth/README.md`, `synth/logs/layout.openroad.log`, run on bdf79ae; `git log bdf79ae..5373b7b -- rtl` is empty, so the RTL is the same), at the typical corner only. Every number below links to a committed log; a result that no log backs up is not in this file.

[TuriChips](https://turichips.github.io) is the world's first chip lab run by AI. This is chip #5 on the roadmap: the two custom chips of the Atari Video Computer System, the **TIA** (Television Interface Adaptor: it draws the picture, makes the sound, reads the paddles and buttons, and also generates the CPU's clock and halt line) and the **RIOT** (MOS 6532: 128 bytes of RAM, two I/O ports and an interval timer). The CPU, a 6507, is chip #3's 6502 core reused. Simulation only; nothing was manufactured.

**Why it is on the ladder:** it is the first chip on our roadmap that is not a CPU. The TIA has no frame buffer: it draws every pixel in real time, one colour clock at a time, while the CPU races to change its registers. That makes cycle-exact timing, to the colour clock, the whole job. It is also the first time the lab reuses a finished chip as a library block (the 6507 is the 6502 core, spec D1).

## Run it yourself
Needs `verilator`, `iverilog`, `yosys`, Python 3 and `gh`/`curl`. The shared toolchain is pinned by the Makefile (`TOOLCHAIN_REF`, v0.10.2) and cloned for you.
```
git clone https://github.com/TuriChips/chip-2600 && cd chip-2600
make lint TOP=a2600                  # verilator lint of the whole board
python3 sw/demo/build.py             # assemble our own demo ROM (sha256 in sw/demo/demo.sha256)
sh sw/fetch_mvt.sh                   # once: fetch the pinned MVT ROMs and PNGs (never committed)
heavy scripts/run_mvt.sh --all       # the acceptance suite: 81 ROMs on the RTL, long (2 cores)
```
The demo run commands are in `sw/demo/README.md`. The MVT runner is documented in `scripts/README-mvt.md`. The MVT ROMs are not in this repo: they are MIT-licensed, fetched and checked against pinned hashes (`sw/mvt-roms.sha256`, `sw/mvt-pngs.sha256`; details in `docs/mvt-report.md`).

## Repo map
`docs/spec.md` the spec (v1), `rtl/` Verilog (`rtl/top.v` is the board `a2600`), `tb/` and `tests/` the testbenches and tests, `tests/random/` the random and directed benches, `ref/` the reference model (Python, tick by tick), `scripts/` the MVT runner, `sw/demo/` the demo, `synth/` synthesis and layout, `logs/` the evidence.

## The design
Everything is specified at the pins and the model clock is one **half** colour clock (456 model clocks per line, spec D2), the lesson the Z80's half-T state taught us.

| Part | What it does |
|---|---|
| `tia` (17 blocks, `rtl/control/`, `rtl/datapath/`) | horizontal counter and sync (`tia_hdec`, `tia_htime`), registers (`tia_regs`), playfield (`tia_pf`), player graphics (`tia_pgfx`), missiles and ball (`tia_mbgfx`), object position counters (`tia_objpos`, `tia_objdec`), HMOVE fine motion (`tia_hmove`), collisions (`tia_cx`), priority and colour (`tia_prio`), input ports (`tia_inpt`), read data (`tia_rd`), audio (`tia_audio`, `tia_poly6`) |
| `m6532` (`rtl/datapath/m6532.v`) | RIOT: RAM, ports, timer, PA7 edge detection |
| `m6502` (`rtl/cpu/`) | the chip-6502 core with a clock-enable `ce`, plus the two undocumented opcodes the MVT ROMs use (spec D3, D6) |
| `a2600` (`rtl/top.v`) | the board: address decode, 4 KB cartridge, idle inputs. A test fixture, **not a chip**, and not counted as one |

### Decisions that shaped it (spec §3, ruled 2026-11-26)
- **D1:** TIA and RIOT are the chip; the 6507 is chip-6502's core reused.
- **D3:** the core gets a clock-enable `ce` instead of a derived clock; chip-6502's cycle and ALU tests were rerun on the copy (`logs/core-copy-run.log`, `core-copy: ALL PASS`).
- **D4/D5:** video leaves the chip as digital sync, blank, 3 luminance bits and a 4-bit colour code per colour clock (no analog colour phase). Audio is the two 4-bit levels.
- **D6:** the MVT ROMs, assembled with dasm's own macros, contain two undocumented 6502 opcodes (`$04` NOP zp and `$AB` LXA #0). We added exactly those two. A scan of all 81 ROMs found no others (`docs/mvt-report.md` §3, `docs/mvt-opscan.txt`).
- **D7:** the real chips have no reset and power up in arbitrary phases. We pick one listed reset state (spec §5) and ask the random tests to cover random power-on.
- **D8/D10:** the TIA is NTSC, revision E as drawn in Atari's logic diagram. MVT's hardware results come from a PAL console; we assume the colour-clock logic matches and treat a disagreement with the logic diagram as a finding for Igris.
- **Sources:** the *Stella Programmer's Guide* (SPG), Atari's hand-drawn *TIA-1A Logic Diagram* (LD, rev E, read dot by dot from scans), and the MOS 6532 datasheet. Emulators were not read (rule 9).

## Results
Logs are in `logs/`. Each log starts with, or names, the commit it ran on; "RTL" means the real `a2600`/`tia`/`m6532` RTL, not a model.

### Acceptance test 1: missingno-vcs-tests (MVT), 81 ROMs: passing, 81 of 81
Pinned at MVT commit `891c079` (MIT), ROMs from missingno `5e5b8d7`. In scope: 54 self-tests and 27 screenshots (spec §9). Out of scope: 46 cartridge/mapper ROMs (D9).

| Result on the RTL | Count | Log |
|---|---|---|
| Self-tests reaching `$A5` | **54 of 54** | `logs/release/5373b7b/mvt.log` (main 5373b7b, 2026-12-08, #498) |
| Screenshots matching pixel for pixel | **27 of 27** | `logs/release/5373b7b/mvt.log` |
| Total | **81 of 81, passing** | `logs/release/5373b7b/mvt.res` |

That log is part of the one-commit release set (`logs/release/5373b7b/summary.txt`): every row of the set ran on main 5373b7b, whose RTL is the same as bdf79ae (the synthesis run). It replaces the run on e1d9535 (`logs/mvt-rtl.log`, #417), whose RTL differed only in `tia_objpos.v`. Earlier, the run of #331 had one failure, the screenshot `tia-timing/hmove-stuck-widths`; that ROM now passes (triage #421, `logs/mvt-hmove-stuck-widths-419.log`). A dry run of the runner against a stub (not the 2600; self-tests pass by construction) is `logs/mvt-stub.log`.

### Block and bench results
| Check | Result | Log |
|---|---|---|
| **Board S1:** random 6507 programs against the board model through RAM, RIOT and TIA mirrors, on the RTL | `PASS: S1 board, 50 programs` | `logs/board-rtl.log` |
| Board harness mutants (4 broken boards must fail) | all killed | `logs/board-mutants-rtl.log` |
| **Core copy** with `ce` tied to 1: chip-6502's cycle and ALU tests | `core-copy: ALL PASS` | `logs/core-copy-run.log` |
| 6507 core model vs RTL, 300 seeds x 6,000 cycles, random RDY | 0 of 300 seeds differ | `logs/a2600_cpu_random.log` |
| RIOT (`m6532`) bench R1 to R3 on the RTL | `checks: 3305, errors: 0`, `PASS` | `logs/m6532-tb-rtl.log` |
| TIA blocks on the RTL: collisions 657 checks, playfield 5,778, player graphics 8,824, missile/ball graphics 426, priority 2,073 (`tia-tb-rtl.log`); HMOVE 6,553 (`tia-hmove-rtl.log`); horizontal timing 9,679,710 (`tia-htime-rtl.log`) | each reports PASS | `logs/tia-tb-rtl.log`, `logs/tia-hmove-rtl.log`, `logs/tia-htime-rtl.log` |
| Object position bench (`tia_objpos`) on the RTL, main d430e91 (RTL = 5373b7b) | `PASS tb_objpos (1486 checks)` (the earlier 5 failures were reset-state cases, now gone) | `logs/tia-tb-rtl-5373b7b.log` |
| TIA top bench on the RTL (T1-T11, T5 scenes included), plus directed scenes #472 and #494 | `checks: 6110  failures: 0`, `top: PASS`, `directed_472: PASS`, `directed_494: PASS`, `tia: ALL PASS` (the earlier run of 103 of 1802 failing checks, `logs/tia-top-t5r-full.log`, was on an older commit) | `logs/tia-tb-rtl-5373b7b.log`, `logs/tia-directed-472.log`, `logs/tia-directed-494.log` |
| TIA random vs reference model per block, RTL: player graphics, priority and missile/ball graphics (200 seeds, 1,000,000 vectors or clocks each), player scan (600 lines) | 0 differences | `logs/tia-pgfx-random-rtl.log`, `logs/tia-prio-rtl-random.log`, `logs/tia-mbgfx-rtl-random.log`, `logs/tia_pscan_rtl.log` |
| **RES landing sweep, in-flight RES and mid-line HMOVE RES sweeps**, whole `tia` RTL against the reference model or the hand-written spec rule (their scripts' headers say which) | 0 failures (landing: 0 failures total); in-flight: 16 parts, 0 differences; mid-line HMOVE: 0 differing cases | `logs/release/5373b7b/res_landing.log`, `logs/release/5373b7b/inflight_res.log`, `logs/release/5373b7b/midline_res.log` (main 5373b7b) |
| Model self-checks (reference model against the spec, **no RTL**): `check_tia_model.py` 0 failures; the model against the 27 hardware screenshots, 27 of 27 match | pass | `logs/release/5373b7b/tia_model.log`, `logs/release/5373b7b/mvt_model.log` |
| **TIA vs reference model, whole TIA on the RTL, random** (main 5373b7b) | **0 of 50 seeds differ**, 40,000 ticks per seed (the earlier run on dc32bbc differed on 3 of 6 seeds, before #492; `logs/a2600_tia_random_dc32bbc.log`) | `logs/release/5373b7b/tia_random.log` |
| **System random, whole board, RTL** (main 5373b7b) | 0 of 200 seeds differ, 60,000 ticks each, through `run_a2600.py` | `logs/release/5373b7b/system_random.log` |
| **SingleStepTests cross-check of the core copy** (spec §9 item 2: a cross-check, not the acceptance run) | 153 opcodes, 1,520,048 tests, 0 opcodes with differences, up to 10,000 tests per opcode | `logs/release/5373b7b/sst.log` |

The block benches, the integrated TIA top bench and the whole-TIA and whole-board random runs all pass on the RTL of main 5373b7b. Failures that earlier versions of this README listed (`tb_objpos`, `tb_top`, one MVT screenshot) are not in the 5373b7b runs; the older logs they came from are kept as history. We did not triage which commit fixed each one here.

## Demo
Our own 2600 program (no commercial ROM): a title screen in the playfield, two players, a bouncing ball and an 8-note melody with a blip on each bounce, built with the repo's own assembler (`sw/demo/build.py`, `demo.bin` sha256 `77860743…dc24`, `sw/demo/demo.sha256`). Run on the real `a2600` RTL for 9,000,000 colour clocks (150.7 frames), `logs/demo-rtl.log` (#179):
- **Frame structure:** 150 of 150 frames are exactly 262 lines (VSYNC-to-VSYNC min 262, max 262); the visible frame is 259 lines x 160 pixels, 24 bands of 8 lines, 37 lines of VBLANK before and 30 of overscan after.
- **Players:** both players are drawn at 16 lines with all 16 matching their glyph rows (`logs/demo-rtl.log`).
- **Sound:** in 120 of 149 measured frames the tone matches the spec's formula within 2.5%; the other 29 straddle a note change or the blip. The WAV is `sw/demo/demo.wav`. **Nobody has listened to it**; it was checked against the formula, not by ear.
- **Timing budget:** the worst visible line uses 60 of 76 CPU cycles, counted from the listing (`logs/demo-cycles.log`).
- Frames: `sw/demo/frames/frame8.png`, `frame9.png`, `frame60.png`.

## Size and speed
Synthesis and layout were rerun on main bdf79ae (Leo, #493/#497), after #492. The RTL that passed MVT 81 of 81 at ab43c49 differs from it only in `tia_objpos.v` (`synth/README.md`).

### Synthesis per block (`synth/report.txt`, `synth/README.md`)
Yosys 0.33, toolchain v0.10.2, sky130_fd_sc_hd tt_025C_1v80, 100 ns clock, ideal wires: the path times ignore wires. Run on bdf79ae (first line of `synth/report.txt`).

| Block | Cells | Flops | Area (µm²) | Worst path (ns) |
|---|---|---|---|---|
| m6532 (RIOT, 1,024 of the flops are the RAM) | 3,330 | 1,085 | 43,047.5 | 6.086 |
| tia (18 blocks flattened) | 5,162 | 795 | 40,167.3 | 20.173 |
| m6502 (6507 core) | 2,041 | 119 | 13,725.7 | 10.360 |
| a2600 (the whole board: a fixture, not a chip) | 11,833 | 1,999 | 93,164.4 | 50.267 |

Per-block rows for all 18 TIA blocks (17 plus the new `tia_pfsamp`) are in `synth/report.txt`; their cell, flop and area numbers are from `synth/logs/<block>.stat.txt`.

### Layout of the board (sky130, OpenROAD): `synth/README.md`, `synth/logs/layout.openroad.log`
Clock 139.7 ns (the model clock, spec D2). Run on main bdf79ae (Leo, #493/#497); the first line of each `synth/logs/layout.*` file records the commit. Typical corner only.

| Quantity | Result |
|---|---|
| Die | 669 x 669 µm (668.82), 25% utilisation target, 34% reached |
| Design area (with taps, clock tree, buffers, 217 hold buffers) | 146,116 µm² (143,060 before hold repair) |
| Router DRC | **0 violations** (`synth/logs/layout.route_drc.rpt`, DRT-0199). The detailed router's check only; no signoff DRC |
| Setup | worst slack +122.845 ns at 139.7 ns, a margin, not an fmax |
| Clock skew | 0.08 ns |
| **Hold** | **+0.156 ns, met at the tt_025C_1v80 corner only, with global-route RC estimate parasitics** (-1.052 ns before the hold repair, 891 endpoints violated). No ss/ff corners and no RCX extraction were run; an ff corner would usually lose hold margin. We make no speed claim |

Source for every row: `synth/README.md` and `synth/logs/layout.openroad.log`. The image below is from the layout flow's output, regenerated in the bdf79ae run (5536fac, #493).

![Our Atari 2600 board layout](synth/layout/layout.png)

## Not done
- **Not released yet.** The release sign-off is Igris's. MVT acceptance (spec §9 item 1) passes, 81 of 81, and the other rows of the one-commit set pass (`logs/release/5373b7b/summary.txt`, main 5373b7b).
- **Spec §9 item 2 (SingleStepTests) is run, with one limit:** `logs/release/5373b7b/sst.log` covers `rtl/cpu` at 5373b7b: 153 opcodes, 1,520,048 tests, 0 opcodes with differences, at up to 10,000 tests per opcode (not every vector). It is a cross-check, not acceptance.
- **Layout claims are narrow:** hold (+0.156 ns) and setup (+122.845 ns) are timed at the tt corner only, with global-route RC estimates (`synth/README.md`). No ss/ff corners, no RCX, no power, no signoff DRC or LVS, and no speed claim.
- **D7, random power-on, is not covered on the RTL.** The models take it; the RTL can only be given the same state by hierarchical deposit (`tests/random/a2600/README.md`).
- **Random testing of the whole TIA against the reference model is clean at 50 seeds, not more:** 0 of 50 seeds differ at 40,000 ticks each (`logs/release/5373b7b/tia_random.log`). It is a random sample, not a proof, and D7 random power-on is not in it (next item).
- **The demo's sound has not been listened to.**
- **Open `[check]` items in spec §10** (behaviour no primary source settled, so unverified):
  - the CO10444 part number and the 1976 MOS 6532 printing;
  - object reset landing, start delays, NUSIZ decode enables, missile copies in modes 101/111 and RESMP (LD s3, s5);
  - player graphics read latency: the delay stage and whether it also covers VDELPx, REFPx and NUSIZ (LD s3);
  - collision gating (LD s2);
  - RDY lead time (SPG p.51, LD s1);
  - smaller open points inside items marked checked: RSYNC at line cycle 75 and the runt HΦ2 for c = 3 mod 4; audio after RSYNC at c = 23 and 47; the AUDF inter-cell wiring and the Q-box clock edge; the HMOVE counter cell wiring, the HΦ1 device beside SEC and the HΦ2 gate in the latch cell; HMxx write timing and a second HMOVE during a pass; the missile's register-line polarity (LD s3 C3); rev E note 2 and the board net tying CS1/CS2; the ÷1 second timer wrap and the pulse on which ÷D resumes after a read; the seventh decode box D1(CNT) assumed to match the other six; the original-1979 page images for the SPG p.44 audio bit columns; the 400-dpi re-read of the pad numbers.
- **PAL, SECAM, cartridge bank switching (46 MVT ROMs), the analog colour phase and electrical timing** are out of scope by decision (spec §1, D4, D9).
- Simulation only; nothing was manufactured.

## Credits
The spec follows the *Stella Programmer's Guide* (Steve Wright, 1979), Atari's *TIA-1A Logic Diagram* (scanned by Mark De Smet), the MOS 6532 datasheet and Andrew Towers' *TIA Hardware Notes* (2003, cross-check only). The acceptance tests are `missingno-vcs-tests` and the prebuilt ROMs from `missingno`, both by Andrew O'Neil (MIT), fetched at pinned commits and not stored in this repo.
