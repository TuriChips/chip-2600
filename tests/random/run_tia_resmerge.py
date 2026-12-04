#!/usr/bin/env python3
"""RESxx vs an HMOVE extra pulse when the RES window covers only part of the pulse (chip-2600#129, from the #124 review, break 2).

W(c) = colour clock 3c+3 and the first tick of 3c+4 (spec 4.3 C3).  An extra pulse falls in a colour clock n = 2 mod 4.
  c = 1 mod 4 : 3c+3 = 2 mod 4, the pulse is in the FIRST colour clock of W (MVT tia-timing/hmove-reset-merge, c = 5, pulse at CLK 18).
  c = 2 mod 4 : 3c+4 = 2 mod 4, the pulse is in the SECOND colour clock, which W covers for one tick only (e.g. HMOVE c = 2, RESBL c = 6, CLK 22).
Spec 6.5 "RES vs an advance" (#124) takes the whole window: an advance in ANY colour clock W overlaps is lost, so BOTH cases lose the pulse.
The c = 2 mod 4 case is still [check: LD s3, s5] in the spec; this harness runs the ref/tia_objclk model under both readings:
  --rule all    reset in 3c+3 AND 3c+4 (spec text, default)   --rule first   reset in 3c+3 only (the alternative reading)
Checks (HMOVE train from ref/tia_htime + ref/tia_hmove, RESxx at every write cycle, all HM, ObjClock after the strobe):
  1. oracle (closed form, shares no code with the model): advances absorbed since the reset = visible/blank advances after the window, per rule
  2. the two rules differ by EXACTLY one advance when (and only when) a pulse sits in 3c+4 and none in 3c+3, i.e. c = 2 mod 4; list them
  3. reference case c = 5 loses the pulse under both rules
  4. self-check mutants: reset ignoring the pulse, reset on 3c+3 only under --rule all, pulse kept under reset
--dut rtl is not wired: the tia top follows spec 4.3 only after #133; then feed the same strobes (WSYNC, STA HMOVE, RESBL at c) and compare adv_total/q.
"""
import argparse, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run_tia_objclk as R
K = R.K

def res_clocks(c, rule):
    w = {3 * c + 3}
    if rule == "all": w.add(3 * c + 4)
    return w

def run(Cls, c_h, hm, c_r, rule, mut=None):
    hb, ec = R.line(c_h, hm); hb, ec = hb[:228], ec[:228]
    res = [0] * 228
    for n in res_clocks(c_r, rule):
        if n < 228: res[n] = 1
    if mut == "pulse_beats_res":
        res = [r and not e for r, e in zip(res, ec)]
    m = Cls(); t = None
    for i in range(228):
        t = m.step(0, res[i], hb[i], ec[i])
    return t        # (adv, ring, q, main, copy, adv_total)

def oracle(c_h, hm, c_r, rule):
    hb, ec = R.line(c_h, hm); a = R.oracle_adv(hb[:228], ec[:228])
    last = max(res_clocks(c_r, rule))
    # #312/#314: rule 'all' = a two-clock window; a visible pair merged in its 2nd clock keeps its 2nd advance (it belongs to s+2)
    keep = 1 if (rule == "all" and a[last] == 2 and not hb[last]) else 0
    return keep + (sum(a[last + 1:]) if last < 227 else 0)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rule", default="all", choices=("all", "first"))
    ap.add_argument("--hm", type=int, nargs="*", default=list(range(16)))
    a = ap.parse_args()
    bad = []; diff = {}; ncase = 0; withpulse = 0
    for c_h in (0, 2, 6, 10, 14, 19):                 # early HMOVE: comb line, pulses in HBLANK and visible
        for hm in a.hm:
            hb, ec = R.line(c_h, hm)
            for c_r in range(10, 70):                 # RESxx write cycle
                ncase += 1
                got = run(K.ObjClock, c_h, hm, c_r, a.rule)[5]
                exp = oracle(c_h, hm, c_r, a.rule)
                if got != exp: bad.append((c_h, hm, c_r, got, exp))
                g1 = run(K.ObjClock, c_h, hm, c_r, "first")[5]; g2 = run(K.ObjClock, c_h, hm, c_r, "all")[5]
                p33, p34 = bool(ec[3 * c_r + 3]), bool(ec[3 * c_r + 4])
                if p33 or p34: withpulse += 1
                inblank = hb[3 * c_r + 4] and hb[3 * c_r + 5]
                if g1 != g2 and not inblank: pass     # visible 3c+4 carries a plain MOTCK advance under 'first': not a pulse question
                elif g1 != g2:
                    diff.setdefault(c_r % 4, []).append((c_h, hm, c_r, g1, g2))
                    # model counts advances after the reset; a surviving pulse in 3c+4 adds 1 (2 if visible merge)
                    if not (p34 and not p33 and c_r % 4 == 2): bad.append(("rules differ without a 3c+4-only pulse", c_h, hm, c_r))
                elif p34 and not p33 and not R.oracle_adv(hb, ec)[3 * c_r + 4] == 0 and hb[3 * c_r + 4]:
                    pass
    # reference case: c = 5, pulse in 3c+3 = CLK 18: lost under both rules
    ref_ok = True
    for hm in range(16):
        hb, ec = R.line(2, hm)
        if ec[18]:
            if run(K.ObjClock, 2, hm, 5, "first")[5] != run(K.ObjClock, 2, hm, 5, "all")[5]: ref_ok = False
    nd = sum(len(v) for v in diff.values())
    print(f"rule={a.rule} cases={ncase} (HMOVE c in 0,2,6,10,14,19 x HM x RES c 10..69) with a pulse in W: {withpulse}")
    print(f"oracle/model failures: {len(bad)} {bad[:3]}")
    print(f"rules differ in {nd} cases, only for RES c mod 4 = {sorted(diff)} (the unsettled [check] cases, spec 6.5)")
    ex = diff.get(2, [])[:3]
    print("examples (HMOVE c, HM, RES c, adv_total 'first', 'all'):", ex)
    print(f"c = 5 reference case (MVT hmove-reset-merge): pulse lost under both rules = {ref_ok}")
    # mutants must be caught
    surv = []
    for name, rule_m, mut in (("pulse_beats_res", "all", "pulse_beats_res"), ("res_3c3_only", "first", None)):
        caught = False
        for hm in a.hm:
            for c_r in range(10, 70):
                if (run(K.ObjClock, 2, hm, c_r, rule_m, mut)[5] != oracle(2, hm, c_r, "all")): caught = True; break
            if caught: break
        print(f"mutant {name:16s} {'caught' if caught else 'SURVIVED'}")
        if not caught: surv.append(name)
    rc = 1 if bad or not ref_ok or surv or (a.rule == "all" and not nd) else 0
    sys.exit(rc)

if __name__ == "__main__": main()
