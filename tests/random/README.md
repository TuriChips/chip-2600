# tests/random: RIOT random harness (Beru)

- `mvt_riot_checks.py`: replays the four hardware-verified MVT RIOT headers (`timer-vblank-spin`,
  `timer-underflow-read`, `timer-divisors`, `pa7-polarity`) against `ref/m6532.py`.
- `run_random.py`: random register reads/writes (RAM, ports, DDRs, timer ÷1/8/64/1024, flags,
  edge control, unselected accesses, ce gaps) and PA/PB pin changes (PA7 flips often), compared
  per pulse between the model and a DUT, plus a closed-form timer oracle (spec §7.2) that shares
  no code with the model. Random power-on timer/prescaler/RAM/flags per seed (D7).
  - `--dut ref`: ref vs ref (until the RTL exists). `--dut mutant`: v0.1 timer, must fail (harness self-check).
  - `--emit DIR`: writes each seed's stimulus; the RTL testbench replays it and writes its outputs
    (trace compare is not wired until Ada/Titus's testbench exists).
  - `--reset-prob P`: random mid-run `res_n` (off by default: flags after reset are unspecified).

Run: `python3 tests/random/mvt_riot_checks.py && python3 tests/random/run_random.py --seeds 200 --pulses 20000`

Note: ref vs ref is 0 diffs by construction. The only independent check today is the timer oracle (INTIM and the D7 flag). irq_n, the PA7 flag, ports and RAM are checked only once the RTL trace is wired.

## Core copy: `ce` gating × `rdy` (WSYNC), chip-2600#16

- `tb_ce_rdy.sv` + `run_ce_rdy.sh`: the gated `m6502` (random `ce` gaps, 0..7 clocks, sometimes up to 63) against an ungated copy given the same `rdy` pattern in `ce` time (single-cycle lows, bursts, WSYNC-like windows up to ~100 cycles). B's `rdy` glitches randomly on the `ce` = 0 clocks. Per `ce` pulse B's `a`, `rw`, `sync`, `d_oe` and write data must equal A's, from the first clock after reset (reset cycles included); on `ce` = 0 clocks B's outputs must not move. Independent of A/B: `rdy` = 0 on a read cycle holds `a`/`rw`/`sync`.
- Programs: the random images from `tests/core/gen_cycles6502.py` (s1..s4) × 3 rdy modes, 4000 cycles each. `irq_n`/`nmi_n`/`so_n` tied to 1 (D1); not covered here, note for R-family reuse.
- Run: `heavy tests/random/run_ce_rdy.sh [RTL_DIR] [N_PROGRAMS]` (about 11 s for 4 programs). Log: `logs/ce-rdy-random.log`.
- Self-check: mutants of `m6502_timing.v` (rdy sampled on every clock; rdy honoured on writes; t counter clocked by `ce | ~rdy`) all fail; the unmodified copy passes (`logs/ce-rdy-random.log`).

## TIA write side (chip-2600#22)
- `run_tia_regs.py`: random (`rst`, `wr`, `a`, `d`) sequences, all 64 addresses (45%+ of writes on GRP0/GRP1/ENABL/HM*/HMCLR), resets, compared every `clk` on all 48 outputs against `ref/tia_regs.py`. `--dut ref` (self-check), `--dut mutant:NAME` (8 planted bugs, all caught: `logs/tia-regs-random.log`), `--dut rtl` (compiles `tb_tia_regs.sv` + `rtl/control/tia_regs.v`, same compare).
- `tb_tia_regs.sv`: generated from the model's port list (names and widths from #20); samples 1 ns after each posedge. First clk of every run is a reset.
- Status: `tia_regs` RTL is not merged, so `--dut rtl` has only been checked against a throwaway stub written from the same table (plumbing only, not evidence). Run `python3 tests/random/run_tia_regs.py --dut rtl --seeds 200` once Zura's PR lands.
- Open for #20: strobes are modelled as registered pulses (high in the cycle after the write edge); `TiaRegs.STROBES_REGISTERED` documents it.

## TIA read side and playfield (chip-2600#30)
- `ref/tia_rd.py`: `TiaCx` (15 latches, VBLANK D1-only gating, CXCLR beats set), `TiaInpt` (dump, I4/I5 latch), `read_mux` ($0-$F, `d_out`/`d_oe`), `TiaPf` (20-bit scan, copy/reflect). Packings are in the file header.
- `run_tia_rd.py` + `tb_tia_rd.sv`: random per-clk object outputs, VBLANK/CXCLR/pin traffic, random reads (tia_rd gets independent random cx/inpt), random scan start/step with random PF/REF/right. `--dut ref|mutant:NAME|rtl`. 13 planted bugs, all caught. CXBLPF D6 is masked.
- Status: RTL not merged yet; only the self-check has run (`logs/tia-rd-random.log`). Run `python3 tests/random/run_tia_rd.py --dut rtl --seeds 200` when #27/#28 land.
- Model choices the RTL may differ on (will be filed as issues if so): `tia_inpt` output is the latch state after the edge (cleared by a 0 on the pin at that edge); latches reset to 1 on rst or D6=0; scan index beyond 19 and simultaneous step+start are not stimulated.
- `ref` is a SystemVerilog keyword: #27's `tia_pf` port `ref` only compiles as Verilog-2005 (-g2005); the harness uses -g2005. If Ada renames it, the TB instance needs the new name.

## TIA player graphics (chip-2600#39)
- `ref/tia_pgfx.py`: serial bit of one player (select old/new by VDELPx, D7-first or D0-first by REFPx, 1/2/4 clocks per bit by NUSIZ, `start` restarts, output 0 when idle). Output is the state after the edge.
- `run_tia_pgfx.py` + `tb_tia_pgfx.sv`: two players, GRP/VDEL via `ref/tia_regs.py` random writes (vertical-delay copy end to end), random start/step, resets. Config changes only while the player is idle unless `--live`. 9 planted bugs, all caught; ref self-check 200 seeds x 5000 clks. Log: `logs/tia-pgfx-random.log`.
- Status: `tb_tia_pgfx.sv` uses the real `tia_pgfx` header ports (`refl`, `gfx`); `python3 tests/random/run_tia_pgfx.py --dut rtl --seeds 200` = 0 diffs over 1,000,000 clks (`logs/tia-pgfx-random-rtl.log`). Fixed on the way: the generator never advanced its own idle model, so config changes hit mid-scan (the ref and RTL legitimately differ there). `--live` (mid-scan changes) still differs: RTL compares `sub == last`, so shrinking NUSIZ mid-bit lets the counter run past; the spec does not say, so it is not a bug.
- Model choices the RTL may differ on: start wins over a same-clk step; width/GRP/REFP read live (hence idle-only changes by default); output registered-index/combinational like `tia_pf`.

## TIA position counters (chip-2600#63)
- `ref/tia_objpos.py` + `run_tia_objpos.py` + `tb_tia_objpos.sv`: random `step`/`res`/`nusiz` (res with step on the same clk, nusiz changing at any time), rare `rst`; compares `(q, start_main, start_copy)` every clk. Structural check first: from reset the sequence has period 40, wrap at count 39, copies at 3/7/15 and each NUSIZ code enables exactly its table decodes. 18 planted bugs, all caught (`logs/tia-objpos-random.log`).
- ERR (111111) is unreachable from reset, so the harness forces it (`inj` column: hierarchical write to `tia_objpos.u_cnt.q` in the TB, `q = ERR` in the model) at ~0.002/clk; 1913 injections in the RTL run. 18 planted bugs, all caught.
- RTL run: `--dut rtl --seeds 200` = 0 diffs over 1,000,000 clks (`logs/tia-objpos-random.log`). Model choices: res beats step, rst beats res, nusiz gating is combinational on the current state. The TB's forced ERR depends on the instance name `u_cnt` in `tia_objpos.v`.
- `ref/tia_prio.py` + `run_tia_prio.py` + `tb_tia_prio.sv` (#73): random object bits, score, pfp, right, blk and four colour registers (usually all different), compares `(lum, col)` every vector. Vectors with SCORE=1 and (BL=1 or PFP=1) are unsettled (§6.9 [check], turichips#48): the DUT is run but not compared, and the count is printed (`unsettled_excluded`). RTL run: `--dut rtl --seeds 200` = 0 diffs on 638,086 compared vectors, 361,914 excluded (`logs/tia-prio-random.log`). 19 planted bugs: 18 caught; `score_on_bl_pf_normal` survives on purpose, because it lives only in the excluded region. Once LD s5 is read, drop `unsettled()` and that mutant becomes catchable.

## HMOVE reset (chip-2600#80, turichips#74)
- `ref/tia_hmove.py` (`pulses(hm, c, q0=15, nor2_0=1)`): per-object extra-clock model of §6.6 from Igris's LD s1 reading. `run_tia_hmove_reset.py`: (1) after `rst`, no HMOVE, HM 0..15: 0 extra clocks in 3 lines; (2) HMOVE in line 0, HM 0..15 x write cycle 0..75: exactly HM ^ 8 clocks.
- Self-check: NOR2 node reset to 0 and counter reset to 2/8/14 all fail (`logs/tia-hmove-reset-random.log`). Ref run passes by construction; there is no HMOVE RTL yet, so `--dut rtl` is not wired. Wire it when the HMOVE block lands.
- §5 wording (turichips#74) is not in the chip-2600 spec copy yet; the model follows Beru's review there (counter 15, NOR2 node 1).

## TIA horizontal timing (chip-2600#97)
- `run_tia_htime.py` + generated `build/htime_*.sv`: `tia_htime` vs `ref/tia_htime.py`, all 15 outputs on every half CLK. Writes (WSYNC, HMOVE, RSYNC; VSYNC/VBLANK D1 toggles) only at the model's own Φ2 falls, random power-on state (`--poweron`, D7: ring phase, CLK level, counter incl. ERR, divider, forced into the RTL by hierarchical writes to Zura's `p`, `clk_r`, `u_cnt.q`, `l1t`, `q1b`, `m2`, `q2`). Only an RSYNC whose window ends inside SHB (c = 75, still [check]) is excluded unless `--overlap`; WSYNC/HMOVE at c = 0, 74, 75 are in the random run since spec #104 (chip-2600#106). **Directed cases** (`directed()`, run first): HMOVE and WSYNC at every c = 0..75 of one line, checked on the DUT trace against spec 6.3/6.6 expectations (comb line L for c ≤ 19, line L+1 for c = 74, 75, none for 20..73; RDY low from the first non-SHB strobe half to the next SHB, full line for c = 0, never for c = 75) and against the model. `--hmove-gap N` (default 3 CPU cycles, the real 6502 minimum between writes): at 0 the RTL differs from the model/spec when an HMOVE strobe lands in the one step SEC is high (RTL's D1 samples the raw strobe, bypassing SEC's clear of the strobe latch); not reachable from a real CPU, filed for Zura. Independent structural checks on the DUT (456-half line, HSYNC CLK 20–36, Φ2 falls at 6k). Self-check: 12 planted model bugs (3 new for #106: `hml_strobe_direct`, `hml_shb_wins`, `wsync_ignores_shb`), all caught. Log: `logs/tia-htime-random.log`. Settings for Zura's ports: `--strobe 1 --pulse-pos 2 --rsync-level`.
- Not covered yet: `cburst`, `ce`, the `a2600` wiring of `rsyn` (the top builds it from `rsync_s`), CNTD's phase ([check]).

## HMOVE (chip-2600#97)
- `run_tia_hmove.py` + `tb_tia_hmove.sv`: `tia_hmove` vs `ref/tia_hmove.py` `TiaHmove`: random HM nibbles rewritten at random clks, strobes 1–3 clks wide spaced ≥ 24 HΦ2 apart (a second HMOVE inside a pass is [check], spec 6.6: `--second` allows it, diffs are report-only), HΦ enables as `clk` (1 wide, period 4) or `half` (2 wide, period 8). An oracle that shares no code with the model counts ec pulses per pass = HM ^ 8 for all 16 HM values and every HΦ/strobe phase. Self-check: 7 planted bugs caught (an 8th, strobe-latch set-wins, only shows with `--second`). Log: `logs/tia-hmove-random.log`: 0 diffs on Ada's RTL, both HΦ widths, 200 seeds x 6000 clks each.

## Audio (chip-2600#111)
- `run_tia_audio.py` (+ `run_tia_audio.sh`, log `logs/tia-audio-random.log`): `tia_audio` (both channels) vs `ref/tia_audio.py`, per tick: `aud` before and after the edge (the pin is combinational), dbg n/s/v. Modes: `htime2` (aphi from `ref/tia_htime.py` at 2 ticks/CLK, random RSYNC/WSYNC/HMOVE and rst, so pulses double, stretch or are lost), `htime1` (the same at 1 tick/CLK), `free` (free-form pulse trains, AΦ1 may double, 1–6 tick pulses, abutting pulses). AUDC/AUDF/AUDV of each channel are rewritten on any tick; rst mid-run. Self-check: 7 planted model bugs (old #66 non-inverting chain, G2 = 1, complement AUDC, first-tick AΦ1 sample, reload, TΦ1 sample without Z, registered pin), all caught.
- `run_tia_resmerge.py` (#129): RESxx vs an HMOVE extra pulse when W(c) half-covers the pulse. HMOVE at c = 0, 2, 6, 10, 14, 19 x all HM x RES at c = 10..69 through `ref/tia_objclk`, under `--rule all` (spec 6.5: reset over 3c+3 and 3c+4, default) and `--rule first` (3c+3 only). Closed-form oracle: 0 failures on 5760 cases. The two rules differ only for RES c = 2 mod 4 with the pulse in 3c+4 (159 cases, always by exactly one advance); c = 5 (MVT hmove-reset-merge) loses the pulse under both. 2 planted bugs caught. Still [check: LD s3, s5] in the spec, so no hardware verdict yet. An RTL run waits for #133 (`tia_objpos` ports); the strobes to feed are WSYNC, STA HMOVE, RESBL at c = 6, 10, 14 and the check is `adv_total`/`q`. Log: `logs/tia-resmerge-random.log`.
