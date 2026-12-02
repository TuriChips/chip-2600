# synth/: block-level synthesis (Leo)

Flow: `synth/run.sh` (called by `make synth`). Yosys 0.33 → sky130_fd_sc_hd `tt_025C_1v80`, ABC at a 100 ns clock (a stand-in: the spec has no electrical timing), then OpenSTA with ideal wires and clock, no placement. Same flow and cell library as chip-z80. Local run needs the layout tools: `source .toolchain/scripts/eda-env.sh; synth/run.sh`. Without the liberty or OpenROAD (CI today) it prints SKIP and leaves the committed report alone.

Run on chip-2600 main 706abcd, toolchain v0.10.2. Full output: `synth/report.txt`; per block `synth/logs/<block>.{yosys.log,stat.txt,sta.log}`.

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
| tia (top) | n/a | n/a | n/a | n/a | n/a | FAILED to elaborate: `logs/tia.yosys.log`, chip-2600#151 |

Notes:
- All blocks pass `check -assert` (no multiple drivers, no undriven signals) and have 0 latches. Nothing to file for Ada or Zura.
- m6532 flops: 1024 are the 128-byte RAM (as flops, no macro), so area is dominated by RAM. RAM-versus-logic area is not separated.
- tia_hdec, tia_objdec, tia_rd and tia_prio are purely combinational: the path is input to output, against a virtual clock.
- Block paths are not chip speed: they are gates only and exclude wires and the surrounding logic. No speed is claimed.
- Yosys "warnings" in the report are the liberty reader skipping scan-flop cells and an ABC multi-output note; none concern the RTL.
- tia_htime, tia_objpos and tia_audio are synthesised with their sub-blocks flattened in (tia_hdec/poly6/objdec; tia_audio_ch x2), so their numbers include them.
- **tia top: no row yet.** `tia.v` does not elaborate on main (the object blocks changed ports in #126, the top was not rewired): chip-2600#151, owner Zura. `run.sh` records it as FAILED rather than dropping it. The a2600 board row (m6502 + tia + m6532, labelled a board, not a chip) waits on `rtl/top.v` (chip-2600#147). Open-source layout is not attempted until `tia` builds.
- Blocks tia_regs, tia_pgfx, tia_mbgfx, tia_objpos and tia_htime changed against the previous table because their RTL changed (#125, #126, #105); rows regenerated.
- m6502 (6507 core): worst path 10.36 ns is a path to `d_out[6]` through the ALU and data mux, gates only. Against the spec's clocks (model clock 2 x 3.58 MHz = 139.7 ns, CPU cycle 3 colour clocks = 839 ns, spec §2/§4) it has about 13x margin before wires; the 100 ns stand-in is tighter than the spec. This is not a closure claim: no placement, no wire load.
