# ref/: reference models (Beru)

`m6532.py`: cycle-level 6532 RIOT, one `step()` per Φ2 pulse, written from RIOT DS and
`docs/spec.md` §7 only. Independent of the RTL. Outputs per pulse: `d_out`, `d_oe`, `irq_n`,
`pa_out/pa_ddr`, `pb_out/pb_ddr`.

Timer (spec §7.2): write on pulse 0, decrement on pulses 1, 1+D, …; underflow on pulse N·D+1
(reads `$FF`, flag set, then once-per-pulse free-run); a read ON the underflow pulse keeps the
flag; any other INTIM read clears it and ends free-run. A timer write clears the flag.
PA7: edge on the resolved pin (output or input), arming writes set nothing (ruled 2026-11-26).

Open items, as class attributes so a ruling is one line:
- `READ_A3_SETS_EN` (default False): spec §7.2 [check], does a timer read's A3 change the IRQ enable?
- `PRESCALER_KEEPS_PHASE` (default True): spec §7.2 [check], where ÷D resumes after the read that ends free-run.
- `res_n` leaves timer, RAM and the two flags alone (spec §2.2 decision; flags unspecified in DS p.10). Power-on randomises them (D7).
- ÷1 second wrap (`$00` → `$FF` again, 256 pulses after underflow) re-sets the flag; spec §7.2 [check].

The TIA model is not started: it waits for the §4.2 RSYNC/Φ2 check on turichips#48.

`tia_regs.py` (chip-2600#22): TIA write side, one `step(rst, wr, a, d)` per `clk`. Write map §6.1, vertical delay §6.5
(GRP0 write: GRP1 new → old; GRP1 write: GRP0 new → old and ENABL new → old), HMCLR §6.6, reset §5. Packing and the
registered-strobe assumption are in the file header. The rest of the TIA model still waits on §4.2.

`tia_mbgfx.py` (chip-2600#53): missile / ball graphics run, `step(rst, step, start, size, en)`: a run of 1/2/4/8 colour clocks
(`size` 00..11), `start` wins over `step` and restarts, `gfx = drawing & en`. Harness retired (chip-2600#172); covered by whole-TIA compare `tests/random/a2600/run_tia.py` and `tests/tia`. `w2_lit(size, en)` (chip-2600#273, spec 6.5 Missiles): missile only, the width-2 term on the step a double advance passes; `ref/tia.py` ORs it in. Checked against hardware with `tests/random/run_mvt_model.py` (log `logs/mvt_model_273.log`).

`tia_objpos.py` (chip-2600#63): one object position counter, `step(rst, step, res, nusiz)` -> `(q, start_main, start_copy)`. LFSR rule §4.1, wrap/ERR -> 0, copy decodes gated by the §6.5 NUSIZ table. Harness retired (chip-2600#172); covered by `tests/random/run_tia_objclk.py` and `tests/tia`.

`tia_prio.py` (chip-2600#73): `prio(p0,m0,p1,m1,pf,bl,score,pfp,right,blk,colup0,colup1,colupf,colubk)` -> `(lum, col)`, from §6.9, §6.4, §6.2. `unsettled(score,pfp,bl)` marks SCORE=1 with BL=1 or PFP=1 (§6.9 [check], turichips#48): no colour is claimed there. Harness: `tests/random/run_tia_prio.py`.

`tia_htime.py` (chip-2600#97): TIA horizontal timing, one `step(rst, wsync, rsync, hmove, vsync, vblank)` per HALF colour clock (D2), outputs `OUTS` = `phi0 hphi1 hphi2 shb hblank hsync syn blk rdy aphi1 aphi2 cntd q ccstep hmove_lat`. HΦ twisted ring, HSync counter in HΦ2, END/ERR/RSYNL → RSYND → reset, SHB, the §4.1 box table (D1/D2/DL, HΦ1-in/HΦ2-out), Φ0 divider (div3_sim netlist) with RESΦ0, RSYN-wins RSYNC origin, HMOVE blank latch / comb, `syn`/`blk`, WSYNC/RDY. Written from the spec, not the RTL. `rsync` is a LEVEL (the 3-half Φ2-low window of §4.2), `wsync`/`hmove` are strobes. Reset tick = half 0 (CLK = 1), ring 00. `poweron()` sets an arbitrary D7 state. Line-boundary tie-breaks follow spec #104 (§4.2, §6.3, §6.6): the HMOVE blank latch is S = SEC, R = SHB (strobe latch → D1 → SEC, stepped at each HΦ2 edge, SEC wins), so the comb comes on the same line for c ≤ 19 and on the next line for c = 74, 75; WSYNC written while SHB is high is ignored (c = 75 ignored, c = 0 halts a full line); RSYNL kept as before. `syn` = OR stays [check]. A c = 0 RSYNC keeps SHB high continuously from the old origin to the new one (no new rising edge); origins are found by RESΦ0, not by an SHB edge. Harness: `tests/random/run_tia_htime.py`.

`rsync_origin.py` (chip-2600#97): `run()`, the counter helpers and `rsync_origin()` ported unchanged from turichips `docs/2600/div3_sim.py` (the evidence spec §4.2 / §6.2 cite), plus a cross-check of that reduced model against `tia_htime.py` for RSYNC in every cycle c = 0…74 (origin at +6c+12 halves, SHB there, Φ0 half-periods 3, Φ2 falls at origin + 6k). c = 75 stays [check]. Log: `logs/rsync-origin.log`.

`tia_hmove.py` gained `TiaHmove` (chip-2600#97): the per-clk stateful form of `pulses()` for Ada's `tia_hmove` ports, `step(rst, hphi1, hphi2, hmove_s, hm[5])` → `(ec[4:0], cnt, sec)`. HΦ enables are inputs of any width. Harness: `tests/random/run_tia_hmove.py`.

`tia_audio.py` (chip-2600#111, replaces the #66 model): one audio channel per spec 6.10 (LD s4 reading, turichips#84), per tick: `Channel.step(rst, aphi1, aphi2, audc, audf, audv)` → `aud`, `pin()` for the combinational pin before the edge. Written from the spec's boolean equations (cross-checked against `docs/2600/audio_sim.py` `nets()`: 16 codes × 512 states, 0 differences), with the Q6–Q9 polarity fix (labelled nodes are a plain shift register s6 ← NOT P, s7 ← s6 …), Q chain steps iff G2 = 0, AUDC upper output = true bit. Driven by the actual aphi1/aphi2 levels, not a line schedule: after `rst` the htime gives no AΦ1 on the first line. AΦ1/TΦ1 nodes hold the last tick of the pulse, n steps at the AΦ2 rise, s steps and P reads AUDC on the fall tick, every action reads the state from before the tick. At reset the TΦ1 samples are those of AUDC = 0 (spec 5: write registers are 0). `python3 ref/tia_audio.py` runs the SPG p.43 closure (period and ones of all 16 codes from all 512 start states). Harness: `tests/random/run_tia_audio.py`.

`tia_pscan.py` (chip-2600#139): the player pattern scan under the spec §6.5 Players merge rule, `step(rst, adv, stA, stB, nusiz, grp_new, grp_old, vdel, refp)` per colour clock, `adv` = the advances `ObjClock.advances()` delivers (0/1/2). Start decode takes the second advance; 1× never skips bit 0 (consumed); 2×/4× take it only on the cell MVT `merge-delivery-stretch` names (cell = state before the clock's advances, 2nd/4th bit's first clock; grid gate from the 4th bit is a `grid_ok` knob, [check]); a second advance not taken is taken in n+1 (#136); a taken one leaves n+1 at 0. `mode_a=True` is the superseded reading A. Harness: `tests/random/run_tia_pscan.py [--mutants]`.
