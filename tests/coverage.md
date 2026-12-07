# Coverage: spec behaviour -> test (RIOT, `m6532`)

Spec: `docs/spec.md` draft v0.2, §2.2, §7, §8.2 R1–R3. Testbench: `tb/m6532/tb.sv` (run: `make test BLOCK=m6532`, or `.toolchain/scripts/run_tests.sh m6532`). Every expected value is taken from the spec. Run against Ada's RTL (`rtl/datapath/m6532.v`, #9, on main): `logs/m6532-tb-rtl.log`. `logs/m6532-tb-selfcheck.log` shows the testbench catching mutants of that RTL (see the end of this file).

Check names below are the prefixes of the `ok`/`FAIL` lines in the run log.

| Spec | Behaviour | Test (check name prefix) | Status |
|------|-----------|--------------------------|--------|
| §2.2, §7.1 | RAM: 128 bytes, 3 patterns, each byte reads back; `d_oe` = 1 on a read | `R1 ram[i] pattern` , `R1 ram[i] d_oe on read` | written |
| §7.1 | RAM: no aliasing between cells | `R1 ram alias` | written |
| §2.2 | Selected only when CS1 = 1 and CS2 = 0; unselected writes ignored; no drive when unselected or on a write | `R1 ram unselected writes ignored`, `R1 d_oe=0 …` | written |
| §7.1 | DDRA/DDRB read-back and `pa_ddr`/`pb_ddr` | `R1 DDRA read-back`, `R1 DDRB read-back`, `R1 pa_ddr pins`, `R1 pb_ddr pins` | written |
| §7.3 | ORA/ORB store all 8 bits whatever the direction; `pa_out`/`pb_out` follow | `R1 ORA stored while DDRA=0`, `R1 ORB stored while DDRB=0`, `R1 pa_out follows`, `R1 pb_out follows` | written |
| §7.3 | Port A read returns the **pin**, also on output bits | `R1 port A read returns pin (55), not OR (AA)…`, `R1 port A mixed` | written |
| §7.3 | Port B read returns **ORB** on output bits, pins on input bits | `R1 port B read: output bits from ORB…`, `R1 port B read, all outputs, pins forced…` | written |
| §7.1 | A4/A3 are don't-care for ORA/DDRA/ORB/DDRB (table has no A4/A3 entry for A2 = 0) | `R1 DDRB written via +08/+10/+18` and the ORB/DDRA rows | written, derived from the table |
| §2.2 | `res_n`: DDRA/DDRB/ORA/ORB zero; data bus floats; negative edge, PA7 interrupt disabled | `R1 reset: …`, `R1 res_n=0: d_oe floats` | written |
| §2.2 | `res_n` leaves RAM and timer alone (*Decision*) | `R1 reset leaves RAM`, `R1 reset leaves timer running` | written |
| §7.2 | Timer value at pulses 1, 2, D, D+1, D+2, mid, N·D−1, N·D, N·D+1 for D = 1, 8, 64, 1024 and N = 0, 1, 37, 255 (only points ≤ N·D+1 in the one run; a read at N·D+2 ends the free-run, so it is tested on its own) | `R2 N=… /… INTIM at pulse …` | written |
| §7.2 | Read on pulse N·D+1 returns `$FF` and leaves the flag set | `R2 … read on underflow pulse`, `R2 … flag still set after read at underflow pulse` | written |
| §7.2 | Read on pulse N·D+2 returns `$FE` and clears the flag | `R2 … read at N*D+2 returns FE`, `R2 … flag cleared by read at N*D+2` | written |
| §7.2 | Flag clear at pulse N·D, set at N·D+1 (flag-register read) | `R2 … flag clear at pulse N*D`, `R2 … flag set at pulse N*D+1` | written; the N·D+1 row reads the flag on the pulse it sets, derived from the "read leaves the flag set" evidence |
| §7.2 | N = 0: underflow at pulse 1 | `R2 N=0 …` rows | written |
| §7.2 | Flag cleared by a timer write; stays cleared after a read; timer-write A3 variants load N | `R2 flag cleared by a timer write`, `R2 flag cleared by INTIM read…`, `R2 flag stays cleared`, `R2 timer write via …` | written |
| §2.2 | `ce` = 0 holds the timer | `R2 ce=0 for 200 clocks…` | written |
| §7.2 flag reg | D5–D0 of the flag register read 0 | `R2 flag register D5-D0 read 0` | written |
| §7.2 [check] | ÷1 free-run to 200 pulses past underflow (settled) | `R2 /1 free-run, j past underflow` | written |
| §7.2 [check] | ÷1 at 255/256/257/300+ pulses past underflow | `REPORT /1 N=5 …` lines, nothing asserted | **report only**, to file on turichips#48 |
| §7.2 [check] | Pulse on which ÷D resumes after a post-underflow read (÷8: 20 pulses, ÷64: 70 pulses) | `REPORT resume /8`, `REPORT resume /64` lines | **report only**, to file on turichips#48 |
| §7.2 [check] | Does a timer read's A3 change the timer IRQ enable (read before the underflow, both directions) | `REPORT irq_n after underflow: write A3=…, INTIM read at A3=…` (3 lines) | **report only** |
| §2.2, §7.1 | `d_oe` = 1 on every selected read (ORA, DDRA, ORB, DDRB, INTIM, flags), 0 on every write | `R1 d_oe=1 on …`, `R2 d_oe=1 on …`, `R1/R2/R3 d_oe=0 on … write` | written |
| §7.1 | A4 = 0 writes are edge control only, never load the timer (A3, A1, A0, data varied) | `R2 edge-control write (…) does not load the timer` | written |
| §7.1 | INTIM read: A4, A3, A1 don't-care; same value, flag cleared, bus driven | `R2 INTIM read via XX value/d_oe/clears the timer flag` (8 addresses) | written |
| §7.1 | Flag register read: A4, A3, A1 don't-care; D7/D6 correct; clears PA7 flag only | `R2/R3 flag read via XX …`, `R3 flag read via XX cleared PA7 flag…` (8 addresses) | written |
| §7.4 | PA7 active edge sets the flag, enabled and disabled, both polarities | `R3 PA7 active edge sets the flag` (4 configurations) | written |
| §7.4 | PA7 inactive edge does not set the flag; second edge sets again; other pins moving do not | `R3 PA7 inactive edge…`, `R3 second active edge…`, `R3 other pins…` | written |
| §7.4 | PA7 edge counts when PA7 is an output (ORA write) | `R3 PA7 output: …` | written |
| §7.4 (ruled 2026-11-26) | A polarity change does not set the flag, either direction, either pin level, enabled or not | `R3 neg->pos change…`, `R3 pos->neg change…` | written |
| §7.2 flag reg | Flag-register read clears the PA7 flag only | `R3 flag register read clears the PA7 flag`, `R3 flag read cleared PA7 only…` | written |
| §7.2 | `irq_n`: timer source (enabled by A3 of the write, disabled, cleared by read and by write), PA7 source (enabled/disabled), both, each with the other masked or unexpired | `R3 timer irq…`, `R3 both…`, `R3 PA7 irq…`, `R3 PA7 edge, PA7 irq disabled…` | written |

## Not covered, on purpose
- Electrical timing (RIOT DS pp.3–5): out of scope (§1).
- The 1 clock inside a Φ2 cycle at which `irq_n` and the port outputs change: the testbench samples them after the cycle, with a margin of one or more pulses where the spec is silent.
- Pulse-exact `irq_n` at N·D+1: only sampled with margin.
- Timer read's A3 effect on the IRQ enable: observed only (§7.2 [check]).
- A5/A6 on the INTIM and flag reads: not in the table; Beru's random harness covers them.
- A5/A6 on the I/O registers: the §7.1 table has no column for them, so no mirror test.

## Testbench self-check
The testbench passes on Ada's RTL (`logs/m6532-tb-rtl.log`). Mutants of that RTL, run on the unchanged testbench, are in `logs/m6532-tb-selfcheck.log`. The earlier self-check used a scratch model that did not implement "a read after underflow ends the free-run" (Beru's review of #10); it is dropped.

## Core copy (`rtl/cpu`, spec D3, D6)
Run: `heavy tests/core/run_core.sh`. Log: `logs/core-copy-run.log` (ALL PASS).

| Spec | Behaviour | Test | Status |
|------|-----------|------|--------|
| D3 | Block-library rule: chip-6502's cycle-by-cycle suite (16 runs: every instruction/mode, RDY, interrupts, resets) passes on the copy with `ce` = 1 | `tests/core/run_cyc.sh` (`tb/cpu/tb_cyc6502.sv`, chip-6502 tb with `.ce(1'b1)`), generator and model copied from chip-6502 | done, PASS |
| D3 | chip-6502's ALU block vectors (991,232) pass with `ce` = 1 | `tb/cpu/tb_alu.sv` | done, PASS |
| D6 | `$04` NOP zp: 3 cycles, reads its zero-page address, A/X/Y/P unchanged | `tb/cpu/tb_d6.sv` ("A $04 …", "$04 takes 3 cycles", "$04 reads …") | done, PASS |
| D6 | `$AB #$00`: A = X = 0, N = 0, Z = 1, Y and other flags unchanged, 2 cycles | `tb/cpu/tb_d6.sv` ("A $AB #0 …") | done, PASS |
| D3 | `ce` = 0 holds every register and bus output, with `irq_n`/`nmi_n`/`so_n` tied to 1 (D1; interrupt latches not covered, an R-family reuse needs an interrupt-under-`ce` test); a copy with irregular `ce` gaps (0–7 idle clocks) shows exactly the `ce` = 1 copy's bus trace per `ce` pulse; 300-clock hold; final memory equal | `tb/cpu/tb_d6.sv` ("ce=0 hold", "B (ce gated) …") | done, PASS |
| D3/D6 | Cross-check (spec 9 item 2; not acceptance): SingleStepTests 65x02 per-cycle bus trace, final A/X/Y/S/PC and P (mask $CF), and no read of an unlisted address, on `rtl/cpu/` with `ce` = 1: the 151 documented opcodes plus `$04` (all vectors) and `$AB` (the 48 vectors with operand `$00`; other operands unspecified in D6). Every other undocumented opcode is skipped, not failed (out of scope, D3/D6) | `make sst` / `tests/core/run_sst.sh` (`tb/cpu/tb_sst.sv`, `tests/core/sst_gen.py`; vectors MIT, Thomas Harte et al, commit 2f6980a, sha256 in `tests/core/sst_sha256.txt`, fetched to build/, never committed). Log `logs/sst-rtl-8534432.log` (main 8534432): 153 opcodes, 1,520,048 tests, 0 differences | done, PASS. Harness seeded faults caught: ADC without carry-in (72/300 differ on `$69`), `$04` decoded as 2 cycles (10000/10000) |

Not run on the copy: chip-6502's X/Z system run (`c7`, needs `m6502_system`, not copied), the CPU-level decimal ADC/SBC runs (`FULL=1`), and `selftests`. Seeded faults in `tb_d6` (a timing block ignoring `ce`; `$AB` removed) are both caught.

## TIA blocks (`tb/tia/`, spec §4.1, §5, §6.1, §6.5, §6.6)
Run: `tests/tia/run_tia.sh` (Icarus). RTL log: `logs/tia-tb-rtl.log` (written when the RTL is merged; not yet run on it, `tia_poly6`/`tia_objdec` = #19, `tia_regs`/`tia_hdec` = #20). Self-check: `tests/tia/selfcheck/run.sh`, log `logs/tia-tb-selfcheck.log` (the benches pass on a scratch model written from the spec and fail all 13 mutants). The expected values come from the spec only. The spec leaves the packing of multi-field `tia_regs` ports to the RTL header, so those checks use bit count, all-ones on `$FF`, injectivity of walking-1 data and port-to-port copies. Exact packing is asserted only for 8-bit registers (= `d`), COLUPx (= `d[7:1]`), NUSIZx (`{d5,d4,d2,d1,d0}`) and 1-bit registers.

| Spec | Behaviour | Test | Status |
|------|-----------|------|--------|
| §4.1 | `rst` → 000000; 000000 → 100000 (Q1…Q6); the 63 states follow new Q1 = XNOR(Q5,Q6) and each is visited once, 111111 never; back at 000000 after 63 steps | `tb_poly` T1 ("state k follows XNOR rule", "visited once") | written |
| §4.1 | `step` = 0 holds (at 13 different counts); `rst` wins over `step`; forced 111111: both ERR decodes fire and no other, holds on `step`=0, a step follows the XNOR rule (new state 111111) | `tb_poly` T1 ("hold at count", "rst over step", "forced 111111") | written (forced-state checks need `dut.q` to be a forceable reg, else a REPORT line says they were skipped) |
| §4.1 | Decode counts from 000000: SHS 4, RHS 8, RCB 12, RHB 16, LRHB 18, CNT 36, END 56, each fires once; the literal Q1…Q6 states at those counts | `tb_poly` T1 ("… at count", "seq[n] = …") | written |
| §6.5 | Object decode counts: wrap 39, c3 3, c7 7, c15 15, ERR never in the 63 states | `tb_poly` T1 ("obj … at count") | written |
| §4.1, §6.5 | For all 64 inputs exactly the table's decodes fire: `tia_hdec` (8 outputs) and `tia_objdec` (5) | `tb_poly` T2 | written |
| §6.1 | Every address `$00`–`$3F` × data `$00`, `$FF`, 8 walking-1, 8 walking-0, from the reset state and from an all-`$FF` state: only the map's bits stored, the bit count and placement as above, no other port changes (except the vertical-delay copies) | `tb_regs` T3 ("T3 (… background) $aa data dd …") | written |
| §6.1 | `$2D`–`$3F` change nothing and raise no strobe; `wr` = 0 does nothing at any address | `tb_regs` T3 | written |
| §6.1 | Strobes WSYNC, RSYNC, RESP0/1, RESM0/1, RESBL, HMOVE, HMCLR, CXCLR: exactly that one strobe high for exactly one `clk` (counted over a 4-clk window, so a registered or a combinational pulse both pass), data ignored, no stored port changed (except HMCLR) | `tb_regs` T3 ("strobe n count") | written |
| §6.5 | Vertical delay: GRP0 write → GRP1 old = GRP1 new and does not touch GRP0 old or ENABL old; GRP1 write → GRP0 old = GRP0 new and ENABL old = ENABL new; an ENABL write changes no old copy; 3000 random writes against a model | `tb_regs` T4 | written |
| §6.6 | HMCLR clears HMP0, HMP1, HMM0, HMM1, HMBL and nothing else; an HM write after HMCLR loads, one HM write leaves the others | `tb_regs` T4 | written |
| §5 | After `rst`, every stored output and every strobe is 0 (from a fully loaded state, vertical-delay copies included), compared with `!==` so X fails | `tb_regs` T5 | written |
| §6.5 | Missile/ball width 1, 2, 4, 8 colour clocks (size 00-11) with step held and with step gaps (run counts steps) | `tb_mbgfx` T5 "run" | written |
| §6.5 | `en` = 0 keeps `gfx` 0 for the whole run; `en` toggled mid-run follows live, run count keeps going | `tb_mbgfx` T5 "en=0", "entog" | written |
| §6.5 | `start` restarts a run at every step position and width; `start` + `step` same clock (start wins, step not counted); width read live; `rst` idle | `tb_mbgfx` T5 "restart", "start+step", "live width", "rst" | written |

Not covered: the `$00`–`$2C` write-time phase (Φ2 fall alignment, §4.2 [check]); `rst` and `wr` in the same clk (spec silent); `tia_hdec`'s delay boxes and END's reset route (§4.1 [check]); NUSIZ gating of c3/c7/c15 (§6.5 [check]); the strobes' own timing relative to `wr` (registered or not): not in the spec.

## TIA collisions, inputs, read map, static playfield (`tb/tia/tb_cx.sv`, `tb/tia/tb_pf.sv`, spec §6.1, §6.4, §6.7, §6.8)
Run: `tests/tia/run_tia.sh` (Icarus; runs `cx` and `pf` after `poly` and `regs`). RTL log: `logs/tia-tb-rtl.log` (not yet run on the RTL: `tia_cx`/`tia_inpt`/`tia_rd` = #28, `tia_pf` = #27, not merged). Self-check: `tests/tia/selfcheck/run.sh`, log `logs/tia-tb-selfcheck.log`: both benches pass on scratch models written from the spec (`cx.v`, `pf.v`) and fail all 26 new mutants. Expected values come from the spec and the issues' port contracts. `tia_cx` packing as in #28 (pair order of the read map, CXM0P D7 = cx[14] … CXPPMM D6 = cx[0]).
**Port name:** #27 names the input `ref`, a SystemVerilog keyword (Icarus and Verilator reject it). `tb_pf` connects `.pf_ref(...)`; the RTL must use that name, or the bench changes with it.

| Spec | Behaviour | Test | Status |
|------|-----------|------|--------|
| §6.7 | Each of the 15 pairs, alone, sets its own bit and no other; a single object or none sets nothing; all six set all 15; the bit holds after the outputs drop | `tb_cx` T7 ("pair n …", "object n alone") | written |
| §6.7 | `en` = 0 sets nothing | `tb_cx` T7 ("en=0 sets nothing") | written |
| §6.7 | VBLANK D1 = 1 blocks every pair's set (also 2 clocks running) and does not clear set bits; set resumes when D1 = 0. No HBLANK input exists: a 228-clock run with D1 = 0 sets at any clock | `tb_cx` T7 ("blocked by VBLANK D1", "any colour clock") | written |
| §6.7 | CXCLR clears all 15 (with `en` 0 and 1), and wins over a set on the same clk (from clear and from set); sets work after it | `tb_cx` T7 ("CXCLR …") | written |
| §6.7 | 5000 random clocks of objects/`vblank`/`en`/`cxclr` against a model | `tb_cx` T7 ("random") | written |
| §6.8 | I0–I3 follow the pin, read 0 while VBLANK D7 = 1 (with D1 = 1 too), are not affected by D6 or D1, no leak to other inputs | `tb_cx` T8 ("I n …") | written |
| §6.8 | I4–I5: D6 = 0 transparent; D6 = 1 a 0 pulse latches 0 until D6 = 0, then reads the pin again; the latch is reset by D6 = 0 and latches again; D1 does not release it; I4 and I5 latch independently; D7 does not force I4–I5 | `tb_cx` T8 ("I4/I5 …") | written |
| §6.1 | Read map, every address `$0`–`$F`: D7 and D6 per line with a walking 1 over all 15 `cx` bits (only the mapped bit shows), `d_oe` = 11 on `$0`–`$5`, `$7`; `$8`–`$D` D7 = INPTn, `d_oe` = 10, walking 1 and 0 over the 6 inputs; `$E`/`$F` `d_oe` = 00; inputs never reach collision reads and vice versa | `tb_cx` read map ("RD $a …") | written |
| §6.4 | All 20 bits one at a time, left half and right half, `ref` 0 and 1, one bit per `step`; all ones, all zeros, 200 random patterns; right half with `ref` 1 is the left reversed, with `ref` 0 repeats it | `tb_pf` T4 | written |
| §6.4 | `step` = 0 holds the index; `start` restarts at bit 0 mid-scan; `rst` gives index 0 | `tb_pf` T4 ("hold", "restart", "rst") | written |
| §6.4 | A write shows from the next index (PF1 and PF2 changed mid-scan) | `tb_pf` T4 ("written … index") | written |

Not covered: CXBLPF D6 and its `d_oe[0]` (§6.1 [check: LD s2 C6]); the colour clock from which a mid-line PF write is visible, and the RHB/CNT-to-first-bit delay (§6.4 [check], turichips#48); the index after bit 19 without a `start`; `rst` in `tia_inpt` (latch state after reset: spec silent); `tia_rd` `d_out` where `d_oe` = 0; SCORE and PFP in `tia_cx`/`tia_inpt` terms (see the tia_prio section for the priority mux).

## TIA player graphics scanner (`tb/tia/tb_pgfx.sv`, spec §6.5 Players and Vertical delay, chip-2600#38)
Ported to the `cc`/`adv1`/`stA` update contract in #171 (one bench tick = a cc=1 update tick + the cc=0 reload tick; stretched modes need one more advance after the start). Same for `tb_mbgfx` (size/en changes reach `gfx` at the next reload tick). The scratch models in `tests/tia/selfcheck/` still carry the old ports and are not re-run by this change.
Run: `tests/tia/run_tia.sh` (runs `pgfx` once `rtl/datapath/tia_pgfx.v` exists; prints SKIPPED until then). Self-check: `tests/tia/selfcheck/run.sh`, log `logs/tia-tb-selfcheck.log`: the bench passes on the scratch model `pgfx.v` (with `regs.v`) and fails all 28 pgfx mutants. **Not yet run on the RTL**: `tia_pgfx` is #37, not merged. **Port names are assumed** (#37 gives behaviour only): `clk rst step start grp_new[7:0] grp_old[7:0] vdel refp nusiz[2:0] pgfx`, as in Beru's #43 harness. Convention: after the clk edge with `start` the output shows bit 0; a bit lasts 1/2/4 edges with `step`; the step after bit 7 gives 0.

| Spec | Behaviour | Test | Status |
|------|-----------|------|--------|
| §6.5 RESMP level gate (T5) | RESMP0 write window at n-3..n+4 around the bit-2 entry clock n (n = contract landing - 2), lock (0 to 1, HBLANK release) and release (1 to 0), NUSIZ0 000/101/111, 3 HMOVE phases; lock at d <= 1, none at d >= 2; release: no lock d <= 0, contract-1 at d = 1 [check], contract d >= 2; every d in -1..2 reached per NUSIZ code | `tb_top` T5L (`logs/tia-t5l-top.log`) | written; 6 fails at d = 1 until #353 (RTL) |
| §6.5 | All 8 NUSIZ D2-D0 codes: 101 = 2, 111 = 4, the other six = 1 clock per bit; each of the 8 bits alone, all ones, all zeros, both bit orders | `tb_pgfx` T5 "bit n", "all ones/zeros" | written |
| §6.5 | REFPx D3 = 0 scans D7 first, = 1 D0 first | `tb_pgfx` T5 (every scan, `refp` 0/1) | written |
| §6.5 | VDELPx D0 = 1 selects old, 0 new (walking-bit patterns that differ between new and old) | `tb_pgfx` T5 "vdel walking" | written |
| §6.5 | Output 0 outside a scan: after `rst`, with steps but no `start`, after bit 7 and on later steps, `rst` mid-scan | `tb_pgfx` T5 ("output 0 ...", "rst stops the scan") | written |
| §6.5 | `start` restarts mid-bit, mid-scan and from the last bit, at each width; start after the end draws again; `step` = 0 holds | `tb_pgfx` T5 "restart", "hold" | written |
| §6.5 Vertical delay | GRP0/GRP1 write order through `tia_regs`: GRP0 write copies P1 new to old, GRP1 write copies P0 new to old; VDELP0/VDELP1 in all four combinations; VDELBL does not affect players; a lone GRP0 write leaves P0 old | `tb_pgfx` T5 "e2e" | written |
| §6.5 | NUSIZ D2-D0 (not D5-D4) and REFP D3 (not other bits) reach the player through `tia_regs` | `tb_pgfx` T5 "e2e" | written |

Not covered: when a copy starts (position counter, [check] turichips#48), the stretched-mode +1 start delay, `start` and `step` on the same edge, mid-scan changes of GRP/VDEL/REFP/NUSIZ, copies (§6.5 NUSIZ decode, a later block), missiles, RESMP.

## TIA priority and colour (`tb/tia/tb_prio.sv`, spec §6.9, §6.4 SCORE/PFP, §6.2 blk, chip-2600#62)
Run: `tests/tia/run_tia.sh` (runs `prio` once `rtl/control/tia_prio.v` exists; prints SKIPPED until then). Self-check: `tests/tia/selfcheck/run.sh`, log `logs/tia-tb-selfcheck.log`: the bench passes on the scratch model `prio.v` (written from the §6.9 encoder) and fails all 21 prio mutants. Run on the RTL (`tia_prio`, #87): 2073 of 2073 checks pass, `logs/tia-tb-prio.log`. Port names from #61: `p0 m0 p1 m1 pf bl score pfp right blk colup0 colup1 colupf colubk lum col`. Expected colours come from the §6.9 priority lists, written as a separate if-chain in the bench. Two register sets (A, B) with distinct colour and luminance per register.

| Spec | Behaviour | Test | Status |
|------|-----------|------|--------|
| §6.9 | All 64 combinations of the six object bits with PFP = 0 and PFP = 1: P0/M0 > P1/M1 > PF/BL > BK, and with PFP PF/BL > P0/M0 > P1/M1 > BK (also with SCORE = 1 and `right` 0/1, including SCORE with BL and SCORE with PFP, settled by §6.9 / turichips#73) | `tb_prio` T9 "A/B objs=…" | written |
| §6.4, §6.9 | SCORE = 1, PFP = 0, PF = 1: PF takes COLUP0 left (`right` = 0), drawn above P1/M1; COLUP1 right, below P0/M0; BL does not take the SCORE colour (COLUPF unless outranked); SCORE with PFP and PF/BL set: COLUPF above everything (PFP overrides SCORE); SCORE = 1 with no PF/BL changes nothing | `tb_prio` T9 "A/B objs=… score=1" | written |
| §6.9 | Each object selects its own register (P0, M0 → COLUP0; P1, M1 → COLUP1; PF, BL → COLUPF; none → COLUBK) | `tb_prio` T9 "P0 alone" … "none" | written |
| §6.2 | `blk` = 1 gives `lum` = 0 and `col` = 0 for all 64 object combinations × PFP × SCORE × `right`, with BK all ones; releases combinationally | `tb_prio` T9 "blk …" | written |
| §6.9 | `lum` = D3–D1 and `col` = D7–D4 (distinct registers; every single bit of COLUBK) | `tb_prio` T9 "BK bit n", "A/B" | written |

Not asserted (open, §6.9 [check], turichips#48): SCORE = 1 with BL = 1, and SCORE = 1 with PFP = 1 when PF or BL is set. The bench prints one `REPORT open objs=… : shows <register>` line per such input (register set A, 160 lines) and asserts nothing on them. Not covered: the `right` derivation from CNT (caller's job), mid-line register writes.

## TIA object position counter (`tb/tia/tb_objpos.sv`, spec §4.1, §6.5, chip-2600#72)
Run: `tests/tia/run_tia.sh` (case `objpos`, log `logs/tia-tb-rtl.log`: PASS, 1472 checks on `rtl/datapath/tia_objpos.v`; bench ported to the `cc`/`motck`/`ec` update contract in #171: one step = 4 visible updates, new section G on advance counting (HBLANK 0/1, visible 1, pulse 2-then-0), RES loses the next update's advance; new section H: after rst the object clock is held like a RES in HBLANK (spec 5), HBLANK pulses ignored, first visible update no advance). Self-check: `tests/tia/selfcheck/run.sh`, log `logs/tia-tb-selfcheck.log`: passes on the scratch model `objpos.v`, fails all 24 objpos mutants. The §4.1 sequence is generated in the bench from the XNOR(Q5, Q6) rule; the decode states and the NUSIZ → copy table are written in the bench from §6.5 (offset 4·(count+1) colour clocks), not read from the RTL. ERR (111111) cannot be reached by stepping, so the bench deposits it into `dut.qr` (renaming `qr` breaks it, as for Beru's `tb_tia_objpos`).

| Spec | Behaviour | Test | Status |
|------|-----------|------|--------|
| §4.1 | Counter follows new Q1 = XNOR(Q5, Q6), Qk = old Q(k-1), over 3 periods, all 8 NUSIZ codes | `tb_objpos` A "seq …" | written |
| §6.5 | Period 40: from 000000, 40 steps return to 000000 (not earlier); wrap state 101101 (count 39) gives `start_main` for exactly that state | A, B "period 40" | written |
| §6.5 | `start_copy` for each NUSIZ code at every count 0..39 (so 3, 7, 15 and no other): 001 +16, 010 +32, 011 +16/+32, 100 +64, 110 +32/+64, 000/101/111 none; decode states 111000, 101111, 111001 by label | A, matrix-row checks | written |
| §6.5 | ERR 111111 → 000000 on the next `step`; no `start_main`/`start_copy` in ERR; `step` = 0 holds ERR; `res`, `rst` clear it | F "ERR …" | written |
| §6.5 | `step` = 0 holds the state in all 40 states | C "hold …" | written |
| §6.5 | `res` clears to 000000 that clock, from all 40 states, wins over `step`; counting resumes from 000000 | D "res …" | written |
| §6.5 | `rst` clears from all 40 states, with and without `step`/`res` | E "rst …" | written |

Not covered (spec §10 [check], turichips#48): +4/+5 landing delays, stretched-mode +1, "one count later" start, HMOVE, RESMP. The NUSIZ → copy-enable mapping is from SPG p.39/Towers until LD s3 is read; if that changes, `copy_at` in the bench changes with it. Known, not mine to fix here: the `pgfx` self-check lines in `logs/tia-tb-selfcheck.log` are empty (the scratch `pgfx.v` has port names `refl`/`gfx` that no longer match the bench), unchanged from main.

## TIA HMOVE (`tb/tia/tb_hmove.sv`, spec §6.6, §5, §8.2 T6, chip-2600#95)
Run: `tests/tia/run_tia.sh` (case `hmove`, `rtl/datapath/tia_hmove.v`, #94). Port names from Ada's header: `clk rst hphi1 hphi2 hmove_s hmp0 hmp1 hmm0 hmm1 hmbl` → `ec[4:0]` = {bl, m1, m0, p1, p0}, `cnt`, `sec`. Time is the CLK index from the §4.1 origin (HΦ2 in CLK 4m, HΦ1 in 4m + 2); `ec` is read at the end of each CLK. A strobe in write cycle c is `hmove_s` for the one CLK 3c + 3. An HMxx write at MVT cycle k (= c + 1) changes the `hm` inputs at CLK 3k. Expected values are written in the bench from §6.6 (HM ^ 8 pulses, first pulse at D + 8 with D the first HΦ1 CLK ≥ 3c + 3, spacing 4); the bench reads neither the RTL nor `ref/tia_hmove.py`. HMCLR is a module-level `hm` = 0 here (the register block is `tia_regs`'s job). Log: `logs/tia-tb-rtl.log`, `logs/tia-hmove-rtl.log`.

| Spec | Behaviour | Test | Status |
|------|-----------|------|--------|
| §6.6 Result | Every HM 0…15 on every object (each object a different HM), strobe in every write cycle c = 0…75: exactly HM ^ 8 pulses, first at the first HΦ1 sampling SEC + 4 CLK, then every 4 CLK, and nothing else in 5 lines | `tb_hmove` B "c=… HM=…" | written |
| §6.6 Result | Standard strobe (`STA WSYNC; STA HMOVE`, c = 2), HM 0…15: pulses at CLK 18, 22, …, 18 + 4(n − 1), the 15th at 74 | B2 | written |
| §6.6 Result | First pulse CLK 14 for c = 0 and 1 (SEC sampled at 10), 18 for c = 2 (14), 22 for c = 3 (18) | C | written |
| §6.6 MVT item | Rewrite HM $70 → $60 at k = 10…40, c = 2: k ≤ 19 and 20…23: 14 pulses; k = 24: jam (57 pulses per line, lines 2…4); k ≥ 25: 15 pulses; the other four objects unaffected | D | written |
| §6.6 MVT item | `hmove-stuck-latch`: $70 → $00 at k = 19 jams at 57 pulses per line | E | written |
| §6.6 MVT item | `hmove-stuck-release`: after the jam, a rewrite to nibble 8 ($80) frees the latch, any other nibble (0…7, 9…15) keeps it | F | written |
| §6.6, §4.2 | HMCLR (HM = 0): before the strobe gives 8 pulses; after the 15th pulse (k ≥ 26) changes nothing; during the pass at k = 5…15 gives 8 pulses, at k = 16…24 jams (57 per line), k ≥ 25 15 pulses | G | written |
| §5, §6.6 | After `rst` with no HMOVE: no pulse in 5 lines for HM 0…15 (NOR2 = 1, counter = 15); `rst` in a jam clears it | A, H | written |

Not covered: a second HMOVE during a pass (§6.6 [check]); the interplay of an extra pulse with MOTCK (§6.5); the real HMCLR/HMOVE decode (`tia_regs`); a strobe pulse longer than one CLK; HMxx writes at other write-cycle phases than CLK 3k. The jam value 57 per line is counted from CLK 228 on; the ripple counter's `cnt` is not asserted.

## TIA horizontal timing (`tb/tia/tb_htime.sv`, spec §4.1, §4.2, §4.3 C1/C3, §5, §6.2, §6.3, §6.6 comb, §8.2 T1–T3, chip-2600#96)

Ticks are model clocks (D2, 456 per line) from the line origin O = the tick SHB rises. Ports from Zura's header (`rtl/control/tia_htime.v`, PR #99/#107). Expected values from the spec only (the §4.1 table, the XNOR counter rule, §4.2 Φ2 at tick 6k, §4.3 strobe levels, §6.3, §6.6 c table). Run: `tests/tia/run_tia.sh` (section `htime`), log `logs/tia-htime-rtl.log`; mutants: `tests/tia/mut_htime.sh`, `logs/tia-htime-mutants.log`.

| Spec | Behaviour | Test (check-name prefix) | Status |
|------|-----------|--------------------------|--------|
| §4.1, §8.2 T1 | Every tick of 4 lines after the first origin: SHB high CLK 0–4, HBLANK on from 0 to CLK 68, HSYNC CLK 20–36, colour burst CLK 36–52, AΦ1 CLK 4–8 and 76–80, AΦ2 CLK 36–40 and 148–152, HΦ2 in CLK 4m, HΦ1 in CLK 4m+2, `clkhi`/`ccstep` = CLK, `q` = the XNOR-rule state of each 4 CLK | `T1 vmN line k rel n <signal>` | passes on RTL |
| §6.2, §8.2 T1 | `syn` = HSYNC OR VSYNC and `blk` = HBLANK OR VBLANK on every tick, VSYNC/VBLANK in 5 modes (patterned, VSYNC only, VBLANK only, both, none). The OR is the spec's [check] reading, asserted as the only one | `T1 vmN … syn`, `… blk` | passes on RTL |
| §6.6, §8.2 T1 | HMOVE comb: for a strobe at c = 0…75, HBLANK ends at CLK 76 (tick 152) in the same line for c ≤ 19, in the next line for c = 74, 75, at CLK 68 otherwise; the line after is plain | `T1 comb c=… line k` | passes on RTL |
| §4.1 [check] | CNTD phase (CLK 148–152 vs 146–150): **reported**, not asserted | `REPORT [check 4.1]` | reported |
| §4.2, §8.2 T2 | Φ0 = OSC ÷ 3: low in ticks 6k…6k+2 and high in 6k+3…6k+5 (Φ2 falls on the edge that starts colour clock 3k) in every line, from 4 ring phases × 2 CLK levels × 3 counter starts (0, 31, 50 steps) × 16 divider states (incl. the 6 reachable ones), asserted from the second origin (spec: the first END erases the start phase, `div3_sim.py` `phi2_table`) | `T2 start p… Phi2 (from the second origin)` | passes on RTL |
| §4.2 D3 | `ce` is high for exactly 1 of every 6 ticks (one per Φ2 cycle); its phase is reported | `T2 start … ce per 6 ticks`, `T1 … ce` | passes on RTL |
| §4.2 | At the **first** origin after a forced start Φ0 can fall one tick late (a 2-tick low): **reported** with its count, not asserted (the spec table is for the second origin) | `REPORT [4.2] first origin` | reported |
| §6.3, §4.3 C3, §8.2 T3 | WSYNC at c = 1…74: `rdy` high before the write, low at the end of the window, low until at least 12 ticks before the next SHB, high by the end of that SHB and until the next write; c = 0 (window ticks 6–8, SHB to 7): sets, a full line; c = 75 (window inside SHB): ignored, 2 lines | `T3 wsync c=…` | passes on RTL |
| §6.3 [check] | WSYNC first-low tick and release time relative to SHB (SPG p.51 "5 OSC before"): **reported**, not asserted | `REPORT [check 6.3]` | reported |
| §4.2, §6.2, §8.2 T3 | RSYNC at c = 0…74 (3-tick level in ticks 6c+6…6c+8): old line unchanged before the write, SHB rises at tick 6c+12 and not before (c = 0: SHB stays high, the ring is held so no HΦ2 comes), the new line and the next one match the spec line, Φ0 clean (falls at 6k from the old origin, which 6c+12 preserves) and one `ce` per cycle throughout. Not asserted on the new line: AΦ for the first 16 ticks and HSYNC/colour burst/`syn` before CLK 52 when c < 18 (the HS/CB latches keep the old line's state until the new RHS, §4.1 table; late old AΦ pulses, §4.2 "After an RSYNC") | `T3 rsync c=…` | passes on RTL |
| §4.2 [check] | RSYNC c = 75: SHB rise ticks and Φ0 half-periods **reported** (SHB at 228 or 231) | `REPORT [check 4.2]` | reported |
| §5, §8.2 | Reset state, at power-on and in mid-line with the WSYNC latch and the HMOVE blank latch set: `q` 0, SHB 0, blank on, HSYNC 0, burst 0, `rdy` 1, AΦ1/AΦ2/CNTD 0, ring at 00 (HΦ1 high, CLK 1), `ce` 0, HMOVE latch 0, `syn` = VSYNC, `blk` 1; then the first line after the reset has no comb and `rdy` stays high | `T5 …` | passes on RTL |
| §5 [check] | First-line length after `rst` (the first SHB rise): **reported** | `REPORT [check 5]` | reported |

Not covered: WSYNC/RSYNC/HMOVE combinations in the same line (Beru's random run, `tests/random/run_tia_htime.py`); RSYNC while WSYNC is held; the 6502's read-only halt (§6.3, `ce-rdy-random`); the HΦ1-sampling of strobes at c ≡ 2 mod 4 (C5, tb_top); start states with the divider in the 10 unreachable of the 16 are included but their first-origin phase is only reported.

## TIA audio (`tb/tia/tb_audio.sv`, spec §6.10, §8.2 T10, §5 audio reset, chip-2600#110)
Run: `heavy tests/tia/run_tia.sh` (runs `audio` on `rtl/datapath/tia_audio_ch.v`; `AUDIO_ONLY=BD` runs only those sections). About 5.5 minutes in Icarus. **Block under test: one channel, `tia_audio_ch`** (`tia_audio` has two). Ports `clk rst aphi1 aphi2 audf audc audv aud` (agreed by the RTL header); the AΦ levels come from the testbench. Expected values come from an event model in the bench written from the §6.10 equations (n1 ← …, Q-step enable, s6 ← NOT P), the "Timing" bullets and the "After an RSYNC" rule. Cross-checks: the model's per-CLK output equals `audio_sim.py`'s `Channel` for all 18 section-A runs I hashed (`logs/tia-tb-audio-hash-xcheck.log`, script `tests/tia/selfcheck/audio_hash_xcheck.py`), and the bench passes the scratch model `tests/tia/selfcheck/audio.v` and fails 10 mutants (`logs/tia-tb-audio-selfcheck.log`, "ALL AS EXPECTED") (`tests/tia/selfcheck/run_audio.sh`). **Run on Ada's RTL (`tia_audio_ch`, #109): PASS, 12016 scenario runs, 0 FAIL, `logs/tia-tb-audio-rtl.log` (the bench prints scenario runs and PASS, no check total; a pre-edge failure now counts in the FAIL "of N checks" total).** The first line after `rst` has no AΦ1 (SHB = 0, Beru #110), so the bench does not drive the CLK 4 pulse of line 0; with F = 0/1 the first match comes after the divider wraps (~17 lines), so run length has +20 lines.

| Spec | Behaviour | Test | Status |
|------|-----------|------|--------|
| §6.10, §8.2 | All 16 AUDC × AUDF 0/1/31, 2 SPG poly periods + 64 lead-in steps from `rst`, AUDC/AUDF/AUDV written in cycle 0; every CLK compared with the model | A "AUDC=… AUDF=…" | written |
| §6.10 closure | The output bit stream (one sample per noise-clock step) has exactly the SPG p.43 period: 1 (codes 0, 11, constant 1), 15, 465 (2, 3), 2 (4, 5), 31 (6, 7, 9, 10), 511, 6 (12, 13), 93 (14, 15) | A (period check) | written |
| §6.10 timing | The output changes only at CLK 40/152 of a line (plain lines, V constant), the Q chain not one CLK earlier or later | A (edge check + per-CLK compare at posedge+1 and pre-edge) | written |
| §6.10 | AUDF lowered below the running count (31→0, 31→3, 16→0, 16→3) and raised (3→31, 0→31): wraps through 31, matches at F; 3 write times, all 16 codes | B | written |
| §6.10 | AUDC written (all 16 × 16 old/new, AUDF 0 and 1) and AUDF written (6 old/new pairs × 16 codes; 31 → the divider's current value ±3) at c = 0, 1, 2, 12, 13, 22, 23, 24, 25, 26, 48, 49. c = 1, 25 are inside AΦ1, 12, 49 inside AΦ2 | C | written |
| §6.10 [check] | Write at c = 11 (CLK 36, the AΦ2 rise) | not asserted | **skipped** |
| §6.10, D5 | AUDV written in every write cycle for 12 lines (random value), `aud` follows at once, 16 codes × AUDF 0/1 | D | written |
| §6.10 After an RSYNC | RSYNC in write cycle c = 0…75 (except 23, 47), 16 codes × AUDF 0/1/31, 3 or 4 warm-up lines (14–16 for AUDF 31); lost AΦ2, doubled AΦ1 (also a stretched one, driven as two pulses), new line's AΦ1 at origin + 4 | E | written |
| §6.10 [check] | RSYNC at c = 23, 47 (the Φ2 fall coincides with the LRHB/CNT decode edge) | not asserted | **skipped** |
| §5 | `rst` in the middle of a run returns the audio nodes to the reset state (the §5 Decision; the held TΦ1 samples are what registers = 0 give) | F | written |

Not covered: the real top's waveform for a stretched AΦ1 (c = 0, 24) is driven as two pulses; the §6.10 [check] on the Q-box clock edge; the AUDF inter-cell wiring (behaviour is pinned by SPG p.42 and the A runs). The modes 6, 7, 14, 15 have two cycles in hardware; the model's one follows from §5 and the first AUDC write (here cycle 0, before the first AΦ1).

## TIA top level and visible-region pulses (`tb/tia/tb_top.sv`, spec §4.3 C1–C6, §6.5 object clock, §8.2 T11 and T6 additions, chip-2600#127)
Run: `tests/tia/run_tia.sh` (runs `top`, about 35 s, whole `tia`, Icarus). Log: `logs/tia-top-rtl.log`. Self-check: `tests/tia/selfcheck/top_mutants.sh`, log `logs/tia-top-mutants.log` (the CS/C2/C4/C3/DOE sections pass on the RTL and fail all 8 mutants of `tia.v`; the C6, PER and T6 sections are not mutant-checked, see below). Only spec 2.1 ports are used; the bench reads no RTL state. **Origin:** measured from `blk` (spec §4.1: first visible pixel at CLK 68 = tick 136) after `rst`; scenes start at the second origin. Inputs "in tick t" are what the DUT samples at the edge starting tick t. Expected values come from the spec: first-pulse CLK = first HΦ1 at or after 3c+3, plus 8 (§6.6 Result), pixel *x* = colour clock 68 + *x*, 1-px missile landing at 3c − 61 and player at 3c − 60 (§6.5 landing rule, blank arm not reached for c ≥ 22), output rule out(x) = state(x_e + 1) at the pulse's pixel x_e = n − 68, state(x) elsewhere (§6.5 object clock).

| Spec | Behaviour | Test | Status |
|------|-----------|------|--------|
| §2.1, §4.3 ruling 1 | All 16 `cs` values: a COLUBK write takes effect and a read drives `d_oe` = 11 only for CS0 = 0, CS1 = 1, CS2 = 0, CS3 = 0; `d_oe` = 0 in every other tick | `CS` | passes on RTL |
| C1, D3 | `phi0` = (t mod 6) ≥ 3 in every CS scene | `C1` | passes on RTL |
| C2 | Bus junk while Φ2 = 0 (selected, R/W = 0, COLUBK address, other data) changes nothing; the write uses the tick 6c+5 values | `C2` | passes on RTL |
| C4 | COLUBK old in tick 6c+5, new from tick 6c+6 and held, for every c = 22…74 | `C4` | passes on RTL |
| C3, §6.3 | WSYNC at c = 0 (parks a full line), 1, 74 (set, released at SHB), 75 (window inside SHB, ignored); the line ends 456 ticks after the c = 0 window | `C3: …rdy` | passes on RTL |
| C3, §4.2, §6.2 | RSYNC at c = 40: `blk` on at tick 6c+12, off 136 ticks later, new line 456 ticks long | `C3: RSYNC` | passes on RTL |
| C3, §6.6 | HMOVE at c = 0, 1, 3, 19, 20, 21, 30, 50, 73, 74, 75: blank ends at CLK 76 (tick 152) on line 0 for c ≤ 19, on line 1 for c = 74, 75, at CLK 68 otherwise, 3 lines each | `C3: HMOVE comb` | passes on RTL |
| C3, §6.7 | CXCLR at c = 61, 62, 70 (line 1): CXPPMM D7 set (read with `d_oe`) before, clear one and two cycles after | `C3: CXPPMM` | passes on RTL |
| §4.3 ruling 8, §6.1 | `d_oe` = Φ2 · R/W · select · read-map mask (addresses 0–7: D7 and D6, 8–D: D7, E–F: none), random bus on 4 seeds × 1800 ticks; CXBLPF D6 not asserted ([check]) | `DOE` | passes on RTL |
| C6 | `syn`, `blk`, `lum`, `col` equal in both ticks of every colour clock, 4 random 5-line scenes (all registers except RSYNC/WSYNC) | `C6` | **fails on RTL** (4/4: `lum`/`col` change in the odd tick, objects not stepped on colour-clock edges, #126) |
| §4.3 ruling 4, §6.5 | Object counter period 160 advances: M0 and BL at one pixel on every line 1…4 (BL also 0), P0 (8 px) on lines 1…4, RESxx at c = 22, 30, 40, 50, 60, 66, 71 | `PER` | **fails on RTL** (the old `step` wraps every 40 clocks: 4 copies per line) |
| §6.5 object clock | 1 pulse (HM = 9) at c' = 20…53 on a 1-px missile at x_e − 3…x_e + 3 (X ≡ 2 mod 3 reachable): swallowed at x_e, drawn at x_e and x_e + 1 for X = x_e + 1, clean elsewhere; line 2 (net zero) unchanged; 76 scenes | `T6M 1 pulse` | **fails on RTL** (object clock, #126) |
| §6.5 object clock | 15 pulses (HM = 7), c' = 20, 23, …, 38, missile across the whole train; same rule per pulse; 156 scenes | `T6M 15 pulses` | **fails on RTL** |
| §6.5 Players | One pulse on P0, GRP0 = $B5 and $81, x_e from the player's first pixel − 1 to + 9: state(x_e) lost, state(x_e + 1) twice, x_e = first pixel is **not asserted** (spec 6.5 "0 in n+1" vs "consumed", chip-2600#136; line 2 still checked); 242 scenes | `T6P` | **fails on RTL** |
| §6.5 RES vs an advance | RESM0 at c = 22…62 (not c ≡ 2 mod 4, the spec's [check]) with 15 pulses at CLK 74…130 on the same line, some in the window: the reset wins, M0 at 3c − 61 on lines 1 and 2; 30 scenes | `T6R` | **fails on RTL** |
| §6.5 RES over a start in flight (HBLANK, nothing in flight; #266, #280) | An earlier visible RES (c = 30, 40, 55, 70) leaves the main copy due on line 1; RESP0/RESM0 in HBLANK of line 1 (c = 10, 14, 18, 21) draws **no main copy on its own line**, NUSIZ copy still at 19 (P) / 18 (M); lines 2, 3: 3 (P) / 2 (M) plus the copy; 32 scenes | `T5R P HBL none`, `T5R M HBL none` | **fails on RTL** (draws 3 / 2 on its own line: the old #196/#225 reading) |
| §6.5 RES over a start in flight (HBLANK, blank-arm start; #266, #280) | RESP0/RESM0 in HBLANK (c = 10…21) over the post-rst start, alone and followed by a second HBLANK RES on line 1 (c = 10, 15, 21): draws at 3 (P) / 2 (M) on its own line and on every later line, copy at 19 / 18 (NUSIZ0 = %001); 96 scenes | `T5R P HBL blank-arm`, `T5R M HBL blank-arm` | passes on RTL |
| §6.5 player start due at *s* + 1 (visible; #266, #280) | NUSIZ0 = %011, RESP0 at c = 33 (*s* = 34): the copy due at 35 draws unchanged at 35…42, then the post-reset copies at 55 and 71, line 1 main copy at 39; and the contrast: a start due at *s* + 2 (post-rst P, c = 22) moves to *s* + 5 = 6 | `T5R P s+1 kept`, `T5R P s+1 kept ln1`, `T5R P s+2 to s+5` | `s+1 kept` **fails on RTL** (copy moved to 39); the others pass |

The five failing groups ran on `main` 7bf35af, where `tia.v` still steps the objects with `motck | ec` on every colour clock ("TEMPORARY, wrong per ruling 4", its own header). They are expected to pass once #126 (PR #133) is merged and Zura wires the new ports; the bench has not seen a passing run of those sections. If it still fails on the wired top, the first thing to check is the pulse formula above against the RTL, not the RTL alone.

T5R (#280): log `logs/tia-top-t5r.log` is a run of `tb_top` with the earlier sections cut out (the full bench caps the printed FAILs at 80, and the older T6 groups already fill it); the committed bench runs all of it. Not hand-derivable at pixel level, so not asserted in `tb_top`: HBLANK RES with extra pulses after the window (*L* in owned advances), M/BL due at *s* + 1 → *s* + 4 with a NUSIZ copy (only post-rst 2 is reachable at *s* ≡ 1 mod 3: PER cc = 22 covers it), a player start due at *s* + 1 on the blank arm (3 = *s* + 1 needs *s* = 2, unreachable), and a merge delivering clock *L*'s advance in *L* − 1. Those four are arbitrated by MVT `collision/merge-delivery-replant` (legs 1–3, 5–8; `logs/mvt-rtl.log`: FAIL, $39 vs $4D on main) and by Beru's model sweeps (#278).

Not covered: the six serial signals into the collision latches (C6 is checked on the ports only: no internal nets are read); strobes RESxx/HMCLR as 3-tick levels (their effect on landing is T5, T6; HMCLR level is only visible through a following HMOVE); RESM0 with the pulse in colour clock 3c + 4 (c ≡ 2 mod 4, spec [check], Beru #129); a 2×/4× player with a pulse (the phase of its bit stepping is not fixed by the spec); a pulse on or before the player's first pixel (x_e ≤ x0, #136); RESMP; the HMOVE-line landing rule (11/10); NUSIZ copies on pulse lines.

## Coverage: S1 board (`a2600`, spec §8.1, §8.2 S1)

Bench `tb/board/tb_board.sv` (run `tests/board/run_board.sh [mock|rtl]`), written from §2.3, §6.1, §6.8, §7.1, §7.2, §8.1. Each test is a 6507 program run from `rst`; the oracle checks every read cycle after the reset vector from the bus taps (`a`, `d`, `rw`), and that the data accesses are exactly the program's. TIA write decode is seen on the video pins (COLUBK `$09`). Logs: `logs/board-<dut>.log` (`mock` = `tb/board/mock_a2600.sv`, a stand-in built from the spec and the real 6507 and RIOT RTL, not Zura's top). Every read is stored to RAM and the stored value must equal the `d` tap's value for that read, so the core's own input is checked, not just the tap. Mutants: `tests/board/mut_board.sh` (`logs/board-mutants.log`, 26 broken mock boards; `tests/board/mut_board.sh rtl/top.v` → `logs/board-mutants-rtl.log`, 18 broken real-top variants), all fail.

| Spec | Behaviour | Test (prefix of the `ok S1` line) | Mutants that must fail it | Status |
|------|-----------|-----------------------------------|---------------------------|--------|
| §8.1 | A12 = 0, A7 = 0: TIA writes, A0–A5 decoded; A6, A8, A9, A10, A11 free | `TIA write COLUBK via $0009/$0049/$0109/$0209/$0409/$0809/$0F49/$0E09: selected` | `tia_needs_a6`, `tia_needs_a8_low`, `tia_needs_a9_low`, `tia_a7_inverted` | on mock |
| §8.1 (FSM Table 4-1) | TIA write data D7–D1 reach the TIA (COLUBK written with 3 values: bit i of value k = bit k of code 8−i, so every D7–D1 pair differs in one value) and D0 (AUDV0/1 odd and even values, seen on `aud0`/`aud1`, 0 or V and reaches V) | `TIA write COLUBK=$.. via $0009: selected` (3 values), `TIA write AUDV0=$5/$a/$3/$c via $0019`, `AUDV1=$5/$a/$9 via $001a` | `tia_din_b43`, `tia_din_b0`, `tia_din_b63`, `tia_din_b7_inv` | on mock + real top |
| §8.1 (A4, A5, A3–A0 on the TIA) | AUDV0 `$19` and AUDV1 `$1A` reach their registers (A4 set, A5 clear); `$29`, `$39` (A5) and `$19` written as COLUBK do not reach COLUBK or AUDV0 | `TIA write COLUBK=$5a via $0029/$0039/$0019: not selected`, `TIA write AUDV0=$5 via $0029/$0039: not selected`, `AUDV0=$5 via $000B (REFP0): not selected` | `tia_a54_swap`, `tia_a5_zero`, `tia_a4_zero`, `tia_a0_inv` | real top (the mock decodes `$09`/`$19`/`$1A` only) |
| §8.1 | A7 = 1 (RAM, RIOT I/O) and A12 = 1 (cartridge): never reach the TIA | `TIA write COLUBK via $0089…$0F89, $0289, $028D, $0689, $0E8D, $1009…$1FC9: not selected` | `tia_ignores_a7`, `tia_ignores_a12` | on mock |
| §8.1 | RIOT RAM A12 = 0, A7 = 1, A9 = 0, A0–A6; 128 bytes, no aliasing, mirrors on A8, A10, A11 (write via one mirror, read via another) | `RAM bytes 0-63`, `RAM bytes 64-127` | `riot_cs1_a6`, `riot_rs_a8`, `riot_rs_a10`, `riot_rs_inverted`, `riot_cs2_const0` | on mock |
| §8.1 | RIOT register writes (timer, edge control) with the same A0–A6 do not change RAM | the last 6 reads of `RAM bytes …` | — (an RTL-level property of the RIOT) | on mock |
| §8.1 | RIOT I/O A12 = 0, A7 = 1, A9 = 1: SWCHA/SWACNT/SWCHB/SWBCNT, mirrors on A3, A4, A5, A6, A8, A10, A11 | `RIOT I/O and INPTn reads, …` (3 runs) | `riot_rs_*`, `swcha_bit_swap`, `swchb_wrong` | on mock |
| §8.1 | RIOT timer: a `/1024` write through 8 mirrors, INTIM read through 10 mirrors reads N − 1 (§7.2) | `RIOT timer: /1024 write and INTIM read via mirrors` | `riot_rs_*`, `riot_cs1_a6` | on mock |
| §8.1 | A12 = 1: cartridge, A0–A11 to `cart_a`; 4 KB image ($F400+k ≠ $FC00+k); 2 KB image mirrored (reset vector, code and data through the alias); writes to the cartridge do nothing (RAM, TIA) | `cartridge reads, 4 KB image`, `cartridge reads, 2 KB image mirrored` | `cart_a_no_a11`, `cart_a_no_a10`, `cart_a_swap_lo`, `cart_d_ignored_hi`, `cart_leaks_into_ram` | on mock |
| §8.1 | `cart_d` is ignored when A12 = 0 (the bench drives it with garbage on every address) | every RAM/TIA/RIOT read in all programs | `cart_leaks_into_ram`, `residue_is_cart_d` | on mock |
| §6.1, §8.1 | Bus residue: TIA read, D7/D6 from the TIA (collision regs `$0`–`$7`, INPTn D7 only `$8`–`$D`), `$E`/`$F` drive nothing, every other bit = the previous cycle's bus. Previous cycle = a cartridge dummy read (96 reads: 16 addresses × A4, A5, A6 mirrors) and a RAM read (16 reads, `LDA (zp),Y` through a pointer that wraps to A12 = 0) | `bus residue: …` (3 runs: idle, `inpt` 010101, 2 KB image) | `no_residue`, `residue_is_cart_d`, `tia_drives_all`, `tia_mask_d7_only`, `tia_mask_d7d6_inpt`, `tia_e_f_drive` | on mock |
| §8.1 | Idle inputs `swcha_in` = `$FF`, `inpt` = all 1, `swchb_in` = `$0B` read back as such; non-idle values (`$A5/$5A/010101`, `$5A/$A5/101010`) map bit for bit | the 3 `RIOT I/O and INPTn reads` runs | `inpt_swapped`, `inpt_idle_zero`, `swcha_bit_swap`, `swchb_wrong` | on mock |
| §6.8 | INPT0–INPT5 D7 = pin level (VBLANK D7 = 0 after `rst`) | the `INPTn` reads in `RIOT I/O…` and the residue runs | `inpt_swapped`, `inpt_idle_zero` | on mock |

**Status**: passes on the mock (`logs/board-mock.log`, 34 programs) and on the real `rtl/top.v` with the `cyc` pin added in a scratch copy (`logs/board-rtl.log`, 34 programs). `run_board.sh rtl` compiles only once Zura adds `cyc` to `rtl/top.v` (spec PR #158).

Not covered / assumptions: the `d` tap is read at the last model clock of each CPU cycle (`+dtap=n` moves it; spec §2.3 doesn't say when the tap is valid, filed); a residue left by a CPU *write* can't be observed with a plain 6507 program (a write cycle is always followed by an opcode fetch, which drives the bus); CXBLPF D6 is not asserted ([check] in §6.1); RIOT flag register `$285` and timer reads beyond 900 cycles after a write are not checked; PA/PB direction (DDR = 1) is not driven, since the pin resolution isn't in the §2.3 ports.
| §6.5 Start (copy enable) | NUSIZ copy enable read in the step-out's own colour clock, both directions: copies at counts 3, 7, 15 (step-out pixels 13, 29, 61), all 42 ordered pairs of NUSIZ {000, 001, 010, 011, 100, 110, 101}, write windows within 5 pixels of each step-out, P0 moved right by 0, 1, 2 pixels (HMP0 + HMOVE at c = 10 on line 0, comb) so the write reaches every residue and each copy is tested at s - so = -1, 0, +1 (required for all three copies); copy k present iff the value held in the step-out pixel enables it (exact columns, relaxed copy regions when a 101 side); spec worked examples (000 to 001 at c = 26 gives {3, 19}, 001 to 000 at c = 26 gives {3}) included; merged HMOVE pair on the step-out clock: T5H below; missile copies not covered | `tb_top` T5C (`logs/tia-t5c-top.log`) | written; passes on main; fails the late-read mutant and the `s <= so + 1` tb mutant (`logs/tia-t5c-mutant-late.log`, `logs/tia-t5c-mutant-plus1.log`) |
| §6.5 Start (copy enable), step-out in a merged HMOVE pair (chip-2600#457, #447) | the copy enable is read with the NUSIZ held in the colour clock that holds the step-out advance, both directions: step-out = advance 1 of a pair (pulse in the step-out clock, kd 1), advance 2 of a pair (pulse one clock before, kd 2), a single advance (no pulse, kd 0); copies at counts 3, 7, 15 (NUSIZ 001 / 010 / 100); write windows within 4 pixels of the step-out clock, so s - n is -1, 0, +1 at every copy (gm 0: no RES, the lagged ring after rst, P0 moved right by every shift that makes the pulse clock 2 mod 4, sh up to 14 by two HMOVEs; gm 1: RESP0 in the visible line, x0 searched); enable (A = 000) and cancel (B = 000) plus a no-write control; exact columns on the write line and the next (net zero motion). Expected values from the spec rule; `tests/tia/ref_t5h.py` replays the scenes through ref/tia.py. For kd 2 the step-out's colour clock is the pulse's clock n (6.5 "2 in n and 0 in n + 1": n holds both advances; Merges: "the colour clock that holds the second advance") | `tb_top` T5H (`tb_top +t5h_only`, 1 min), `tests/tia/ref_t5h.py` | written; passes on main (`logs/tia-tb-rtl.log`, `logs/tia-t5h-ref.log`); fails the pre-#449 RTL (`tests/tia/mut_t5h.sh`, `logs/tia-t5h-mutants.log`) |
| §6.5 Enable read latency (T5, #345, #349) | EN read one colour clock late: pixel p <= s old, p >= s+1 new (s = 3c - 65). (1) visible, width-8 M0, M1 and ball, write at s = x0-3..x0+10, RES c = 40/41/42, 10 kinds: ENAM0 on/off, ENAM1 on/off, ENABL on/off, VDELBL 0->1 and 1->0, GRP1 write under VDELBL=1 copying old 0->1 and 1->0; (2) collision D7 (CXM0FB, CXM1FB, CXBLPF) of a width-1 object against full PF, same kinds, set iff the object is lit; (3) object held lit in HBLANK (RES at line 1 c72/c73, start 155/158, width 8), writes at c20..25 of line 3, pixels 0.. of the line; (4) seed 185 (GRP1 = $60 at line 3 c19, CXP1FB D6 = 0). Positions are measured in a baseline scene. Not covered: size lines (another T5 clause); RESMPx output gate is T5G; the HBLANK case checks pixels, not a collision latch, except seed 185 | `tb_top +t5e_only` (`logs/tia-t5e-top.log`) | written; passes on main; 8 mutants killed (`tests/tia/mut_t5e.sh`, `logs/tia-t5e-mutants.log`: ball ignores old/new, M0 en on/inverted, M0, M1 and ball one clock late, P1 collision one clock late) |
| §6.5 RESMPx output gate (T5, #340, #440) | missile output = ENAMx & ~RESMPx one colour clock late: pixel p <= s old, p >= s+1 new (s = 3c - 65), lock 0->1 (lit->dark) and release 1->0 (dark->lit), M0 and M1. (1) visible, width-8, write at s = x0-3 (release: x0-2) .. x0+10, 3 sub-cycle phases; lock: M from RESMx at c = 40..42, P far away so the write is outside the lock window n, n+1; release: RESMPx = 1 held from line 0, P placed by RESPx, x0 = P first pixel + 6 (L = n + 4, RESMP = 1 in both n and n+1; the write is at s >= n+2); (2) collision D7 of CXM0FB / CXM1FB, width 1 against full PF, set iff lit; (3) HBLANK, lock only: M held lit through HBLANK (RESMx at line 1 c72/c73), writes at c20..25 of line 3. Positions are measured in a baseline scene. Not covered: the release with the missile parked in HBLANK (no clean expectation: a locked missile's ring is not parked across the line end); the lock window itself is T5L | `tb_top +t5g_only` (`logs/tia-t5g-top.log`) | written; passes on main; 6 mutants killed (`tests/tia/mut_t5g.sh`, `logs/tia-t5g-mutants.log`: RESMP0 / RESMP1 read live at the output, one clock late on M0 / M1, M0 gate dropped) |
