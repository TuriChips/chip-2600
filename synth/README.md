# synth/: block-level synthesis (Leo)

Flow: `synth/run.sh` (called by `make synth`). Yosys 0.33 → sky130_fd_sc_hd `tt_025C_1v80`, ABC at a 100 ns clock (a stand-in: the spec has no electrical timing), then OpenSTA with ideal wires and clock, no placement. Same flow and cell library as chip-z80. Local run needs the layout tools: `source .toolchain/scripts/eda-env.sh; synth/run.sh`. Without the liberty or OpenROAD (CI today) it prints SKIP and leaves the committed report alone.

Run on chip-2600 main 2a67130, toolchain v0.10.2. Full output: `synth/report.txt`; per block `synth/logs/<block>.{yosys.log,stat.txt,sta.log}`.

| Block | Cells | Flops | Latches | Area (µm²) | Worst path (ns, any start to any end) | Source |
|-------|------:|------:|--------:|-----------:|------:|--------|
| m6532 | 3330 | 1085 | 0 | 43047.5 | 6.086 | `logs/m6532.stat.txt`, `logs/m6532.sta.log` |
| tia_regs | 575 | 156 | 0 | 6319.8 | 1.977 | `logs/tia_regs.*` |
| tia_hdec | 15 | 0 | 0 | 86.3 | 0.277 | `logs/tia_hdec.*` |
| tia_poly6 | 19 | 6 | 0 | 209.0 | 0.663 | `logs/tia_poly6.*` |
| tia_objdec | 11 | 0 | 0 | 56.3 | 0.260 | `logs/tia_objdec.*` |
| tia_cx | 46 | 15 | 0 | 566.8 | 0.732 | `logs/tia_cx.*` |
| tia_inpt | 13 | 2 | 0 | 108.9 | 0.542 | `logs/tia_inpt.*` |
| tia_rd | 27 | 0 | 0 | 182.7 | 0.782 | `logs/tia_rd.*` |
| tia_pf | 43 | 5 | 0 | 404.1 | 1.835 | `logs/tia_pf.*` |
| tia_pgfx | 242 | 14 | 0 | 1751.7 | 3.492 | `logs/tia_pgfx.*` |
| tia_mbgfx | 46 | 5 | 0 | 346.6 | 1.420 | `logs/tia_mbgfx.*` |
| tia_prio | 53 | 0 | 0 | 316.6 | 1.813 | `logs/tia_prio.*` |
| tia_objpos | 213 | 26 | 0 | 1655.3 | 3.447 | `logs/tia_objpos.*` |
| tia_htime | 161 | 35 | 0 | 1321.3 | 1.838 | `logs/tia_htime.*` |
| tia_hmove | 122 | 26 | 0 | 1152.4 | 1.087 | `logs/tia_hmove.*` |
| tia_audio | 249 | 47 | 0 | 2054.5 | 1.459 | `logs/tia_audio.*` |
| m6502 (6507 core, `ce` copy) | 2041 | 119 | 0 | 13725.7 | 10.360 | `logs/m6502.*` |
| tia (top: 17 blocks flattened) | 3028 | 472 | 0 | 23994.3 | 9.509 | `logs/tia.*` |
| **a2600 (the board: m6502 + tia + m6532 + glue; cartridge and TV are ports. A board, not a chip)** | 9735 | 1676 | 0 | 77383.0 | 54.817 | `logs/a2600.*` |

Notes:
- All blocks pass `check -assert` (no multiple drivers, no undriven signals) and have 0 latches. Nothing to file for Ada or Zura.
- m6532 flops: 1024 are the 128-byte RAM (as flops, no macro), so area is dominated by RAM. RAM-versus-logic area is not separated.
- tia_hdec, tia_objdec, tia_rd and tia_prio are purely combinational: the path is input to output, against a virtual clock.
- Block paths are not chip speed: they are gates only and exclude wires and the surrounding logic. No speed is claimed.
- Yosys "warnings" in the report are the liberty reader skipping scan-flop cells and an ABC multi-output note; none concern the RTL.
- tia_htime, tia_objpos and tia_audio are synthesised with their sub-blocks flattened in (tia_hdec/poly6/objdec; tia_audio_ch x2), so their numbers include them.
- tia and a2600 rows: both pass `check -assert`, 0 latches. Run on main 2a67130 (after #151, #147). Worst a2600 path is flop to flop at 54.8 ns (gates only, ABC target 100 ns); cell names are lost after flatten, so the endpoint registers are not named.
- Blocks tia_regs, tia_pgfx, tia_mbgfx, tia_objpos and tia_htime changed against the previous table because their RTL changed (#125, #126, #105); rows regenerated.
- m6502 (6507 core): worst path 10.36 ns is a path to `d_out[6]` through the ALU and data mux, gates only. Against the spec's clocks (model clock 2 x 3.58 MHz = 139.7 ns, CPU cycle 3 colour clocks = 839 ns, spec §2/§4) it has about 13x margin before wires; the 100 ns stand-in is tighter than the spec. This is not a closure claim: no placement, no wire load.

## Layout of the a2600 board (OpenROAD, sky130, `synth/layout.sh`)

Flow as chip-z80 (Yosys map, OpenROAD floorplan, place, CTS, global and detail route, KLayout render), clock 139.7 ns = the spec's model clock (2 x 3.58 MHz, spec §4.1/D2). Run with `heavy synth/layout.sh`, about 25 min. Layout run on main c21a1a1 (RTL as of that commit; later RTL changes #279, #308, #319, #321 are not in this run, so the next layout run should be on current main). Logs: `logs/layout.openroad.log`, `logs/layout.yosys.log.gz` (gzipped), `logs/layout.route_drc.rpt`, `logs/layout.stat.txt`; picture `layout/layout.png` (DEF and GDS are regenerated, not committed, 25 MB). Three fixes were needed against the Z80 script: constants mapped to `conb` cells (`hilomap`), port-to-port aliases buffered (`insbuf`), and probe cells removed from the library (`filter_lib.py`: the old regex `probe_` missed `probec_p_8`, which the resizer used as a buffer and which made global route stop with "initial #node != #rpin").

| Quantity | Value | Source |
|----------|-------|--------|
| Die | 634 x 634 µm, core utilisation target 25 %, 34 % reached | `logs/layout.openroad.log` (== die/core, == design area) |
| Design area after layout (incl. tap cells, clock tree, buffers) | 130808 µm² (128860 before hold repair, +1948 µm² for 128 hold buffers; the earlier 119267 was a run on older RTL, without repair) | same |
| Detail route DRC violations | 0 | `logs/layout.route_drc.rpt`, DRT-0199 |
| Worst setup slack (propagated clock, post-route parasitics, 139.7 ns) | +123.650 ns (worst path: flop to output `d[7]`, 16.05 ns arrival) | `== worst setup slack` |
| Worst register-to-register path | 16.363 ns arrival, slack +124.488 ns (endpoint `_21464_/D`) | `== register-to-register worst path` |
| **Worst hold slack** | **+0.147 ns (MET at tt corner, global-route RC estimate)**; −0.949 ns before repair, +0.103 ns after repair (placement parasitics) | `== worst hold slack` |
| Clock skew | 0.06 ns | `== clock skew` |

**Result: setup and hold both close at the spec's clock (139.7 ns), 0 route DRC violations.** `flow.tcl` now runs `repair_timing -hold -slack_margin 0.1 -max_buffer_percent 100` after CTS (the pinned OpenROAD build, 2022, has no `-hold_margin`): 331 endpoints violated hold (worst −0.949 ns), 128 hold buffers were inserted (+1948 µm², +1.5 % area), and hold slack after route is +0.147 ns. Log: `logs/layout.openroad.log` (`== hold before repair`, `== hold after repair`, `== worst hold slack`). Speed: the worst path is 16.05 ns flop-to-output at this run, so the implied limit is about 62 MHz (period ≈ 16 ns). That is indicative only: it was not re-run at a tighter period, where the resizer and hold repair would change the numbers. The spec needs 7.16 MHz (139.7 ns), which closes with +123.650 ns of setup slack. The 16 ns layout path against 54.8 ns in the synthesis-only run is because the runs use different ABC targets (100 vs 139.7 ns) and the resizer upsizes cells.

**Not done (layout):** hold and setup are timed at the `tt_025C_1v80` corner only, with parasitics from `estimate_parasitics -global_routing`, not an extraction of the detail-routed wires. No ss/ff corners and no RCX were run; an ff corner would usually lose hold margin. Setup has 123 ns of margin, so this matters only for the hold claim.
