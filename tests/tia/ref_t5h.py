#!/usr/bin/env python3
"""tests/tia/ref_t5h.py (Titus, chip-2600#457): the scenes of tb_top T5H run through ref/tia.py, judged against the same spec rule as the tb.
Same scene list, same bus timeline (tb: phi2 = tick mod 6 >= 3, a write for CPU cycle c = (tt - 3) // 6, line L = ticks 456 L ...), same expected rows.
Usage: python3 tests/tia/ref_t5h.py [--limit N]    Exit 0 only if the ref matches every expected row.  Log: logs/tia-t5h-ref.log (written by the caller).
"""
import os, sys, argparse
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref"))
import tia as T

A_NUSIZ0, A_COLUP0, A_COLUPF, A_RESP0, A_GRP0, A_HMP0, A_HMOVE = 0x04, 0x06, 0x08, 0x10, 0x1B, 0x20, 0x2A


def first_pulse(c):
    w = 3 * c + 3; caught = w + ((2 - (w % 4)) + 4) % 4
    return caught + 8


def run(ops, nlines):
    """-> dict tt -> (lum, col, blk) for tt >= 0; ops: absolute CPU cycle -> (addr, data)."""
    t = T.Tia(); outs = []
    # calibration as in the tb: first tick after rst at which blk falls = tick 136 of a line
    t.step(1, 0, 1, 0, 0, 0x3F); prev = 0; found = -1
    for u in range(1200):
        o = t.step(0, 0, 1, 0, 0, 0x3F)
        if prev == 1 and o["blk"] == 0 and found < 0: found = u
        prev = int(o["blk"] == 1)
        if found >= 0: break
    skip = ((found - 136) % 456) + 456
    t = T.Tia(); t.step(1, 0, 1, 0, 0, 0x3F); res = {}
    for u in range(nlines * 456 + skip):
        tt = u - skip; ph = tt % 6
        sel, rw, a, d = 0, 1, 0, 0
        if ph >= 3 and tt >= 3:
            cy = (tt - 3) // 6
            if cy in ops: sel, rw, a, d = 1, 0, ops[cy][0], ops[cy][1]
        o = t.step(0, sel, rw, a, d, 0x3F)
        if tt >= 0: res[tt] = (o["lum"], o["col"], o["blk"])
    return res


def lit(res, L, x):
    lum, col, blk = res[456 * L + 2 * (68 + x)]
    return lum == 7 and col == 0 and blk == 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--limit", type=int, default=0); o = ap.parse_args()
    nsc = bad = 0
    for kd in range(3):
        for kc in range(3):
            for gm in range(2):
                for sh in range(15):
                    ofc = (10, 26, 58)[kc]; en = (1, 2, 4)[kc]; x0 = -1
                    if gm == 0:
                        if (sh <= 2) if kd == 0 else ((3 + ofc + sh - (1 if kd == 2 else 0)) % 4 == 2): x0 = 3
                    elif sh <= 2:
                        for k5 in range(6, 40, 3):
                            if x0 >= 0: break
                            if kd == 0:
                                if k5 == 12: x0 = k5
                            elif (k5 + ofc + sh - (1 if kd == 2 else 0)) % 4 == 2: x0 = k5
                    if x0 < 0: continue
                    xs = x0 + ofc + sh; nn2 = xs - (1 if kd == 2 else 0); cres = (x0 + 60) // 3; cpp = -1
                    for c in range(20, 54):
                        if first_pulse(c) == 68 + nn2: cpp = c
                    if kd and cpp < 0: continue
                    sh1 = min(sh, 8); sh2 = sh - sh1
                    for dr in range(3):
                        va, vb = (0, en) if dr == 0 else (en, 0)
                        eA, eB = (0, 1) if dr == 0 else (1, 0)
                        for cwn in range(20, 62):
                            if dr == 2 and cwn != 20: continue
                            sw = 3 * cwn - 65
                            if not (dr == 2 or nn2 - 4 <= sw <= nn2 + 4): continue
                            w = {5: (A_COLUP0, 0x0E), 6: (A_COLUPF, 0x0E), 7: (A_NUSIZ0, va), 8: (A_GRP0, 0x80)}
                            hm = lambda k: ((0 - k) & 15) << 4
                            if gm == 1:
                                w[cres] = (A_RESP0, 0)
                                if sh: w[70] = (A_HMP0, hm(sh)); w[78] = (A_HMOVE, 0)
                            else:
                                if sh1: w[9] = (A_HMP0, hm(sh1)); w[10] = (A_HMOVE, 0)
                                if sh2: w[70] = (A_HMP0, hm(sh2)); w[78] = (A_HMOVE, 0)
                            if kd: w[96] = (A_HMP0, 0x90); w[152 + cpp] = (A_HMOVE, 0)
                            if dr != 2: w[152 + cwn] = (A_NUSIZ0, vb)
                            res = run(w, 5)
                            for L in (2, 3):
                                ex = eA if dr == 2 else (eB if L == 3 else (eB if sw <= nn2 else eA))
                                exp = {x0 + sh}
                                if ex: exp.add(x0 + sh + (16, 32, 64)[kc])
                                got = {x for x in range(160) if lit(res, L, x)}
                                nsc += 1
                                if got != exp:
                                    bad += 1; print("DIFF kd=%d kc=%d gm=%d sh=%d dr=%d cw=%d line %d: ref lit %s expected %s" % (kd, kc, gm, sh, dr, cwn, L, sorted(got), sorted(exp)))
                            if o.limit and nsc >= o.limit: print("rows %d  differences %d (limited)" % (nsc, bad)); return bad != 0
    print("T5H ref rows %d  differences %d" % (nsc, bad)); print("PASS" if bad == 0 else "FAIL"); return bad != 0


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
