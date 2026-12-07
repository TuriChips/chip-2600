#!/usr/bin/env python3
"""tests/random/a2600/run_inflight_453.py (Beru, chip-2600#453; the #452 review repro, spec 6.5 ruling #451): M0 and ball, width 1 and 8.
Line 1: COLUBK 0, COLUP0/COLUPF $0E, NUSIZ0/CTRLPF, ENAM0/ENABL 2, HMOVE (1,3), RESM0/RESBL (1,25), HMM0/HMBL $70 (1,50): a late HMOVE (4,21) (pair train)
puts a start in flight; RESx at (4,26) strobes over it.  Ruling: for M/BL both advances of a pair delivered in clock s are unchanged, so the start in flight
fires as with no strobe (the hardware-measured resbl-kill rule).  The ball additionally has RESBL's own same-line start at s + 4, which is not affected.
Asserts line-4 lit pixels == WANT per case, and ref == RTL on those pixels.  Main's ref before #453 drew nothing for M0 width 1.
  python3 tests/random/a2600/run_inflight_453.py [--model-only]"""
import argparse, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import run_tia as R, run_inflight_res as I

CASES = [("M0 width 1", 0x12, 0x1D, 0x22, 0x06, (0x04, 0x00), [10, 11]),
         ("M0 width 8", 0x12, 0x1D, 0x22, 0x06, (0x04, 0x30), list(range(10, 18))),
         ("BL width 1", 0x14, 0x1F, 0x24, 0x08, (0x0A, 0x00), [10, 11]),
         ("BL width 8", 0x14, 0x1F, 0x24, 0x08, (0x0A, 0x30), list(range(10, 22)))]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--model-only", action="store_true"); o = ap.parse_args()
    vvp = None if o.model_only else R.build(ROOT); bad = 0
    for name, res, en, hm, col, nz, want in CASES:
        w = {1: (0x09, 0), 2: (col, 0x0E), 3: nz, 4: (en, 2), 76 + 3: (0x2A, 0), 76 + 25: (res, 0), 76 + 50: (hm, 0x70), 304 + 21: (0x2A, 0), 304 + 26: (res, 0)}
        stim, mod = I.run(w, 6); F = I.line_start(mod, 4)
        m = [x for x, b in enumerate(I.px(mod, F, 0)) if b]
        w2 = dict(w); del w2[304 + 26]; _, mod2 = I.run(w2, 6); ns = [x for x, b in enumerate(I.px(mod2, I.line_start(mod2, 4), 0)) if b]
        msg = "%-11s ref %s no-strobe %s" % (name, (m[0], m[-1], len(m)) if m else "none", (ns[0], ns[-1], len(ns)) if ns else "none")
        ok = bool(m) and m[:2] == ns[:2] and (want is None or m == want)    # the unchanged start's pixels equal the no-strobe ones (first two columns at least)
        if want is not None and m != want: msg += "  EXPECTED %s" % want
        if vvp:
            r = [x for x, b in enumerate(I.px(R.sim(vvp, stim, "453"), F, 1)) if b]
            msg += "; rtl %s" % ("equal" if r == m else "DIFFERS %s" % r[:8]); ok = ok and r == m
        print(("PASS " if ok else "FAIL ") + msg); bad += (not ok)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
