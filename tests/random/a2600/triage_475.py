#!/usr/bin/env python3
"""tests/random/a2600/triage_475.py (Beru, chip-2600#475): triage of the run_inflight_res parts I/J differences on main.
Part I stimulus (NUSIZ0 0, HMP0 $F0, RESP0 at (1,73), HMOVE (2,4), RESMP0 = 2 held from (0,10)), RESMP0 = 0 written at CPU cycle rn.  Prints M0's lit pixels per line (model, rtl).
Spec 6.5 "RESMP is a level gate": a release outside the lock's n/n + 1 window moves nothing.  Releases at rn = 228 and 304 (c = 0, window opens at clock 3) differ; 229.. do not.
  python3 tests/random/a2600/triage_475.py"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, "ref")); sys.argv = sys.argv[:1]
import run_inflight_res as I
R = I.R; vvp = R.build(ROOT)

def case(nz, hm, c1, rn):
    w = {1: (0x06, 0x0E), 2: (0x09, 0), 3: (0x04, nz), 4: (0x0A, 0), 6: (0x1D, 0x02), 10: (0x28, 2), 76 + 64: (0x20, hm), 76 + c1: (0x10, 0), 152 + 4: (0x2A, 0)}
    w[rn] = (0x28, 0)
    stim, mod = I.run(w, 7); r = R.sim(vvp, stim, "ii"); o = []
    for L in range(3, 7):
        F = I.line_start(mod, L)
        o.append(([i for i, b in enumerate(I.px(mod, F, 0)) if b], [i for i, b in enumerate(I.px(r, F, 1)) if b]))
    return o

bad = 0
for hm in (0xF0, 0):
    for rn in list(range(226, 236)) + [300, 303, 304, 305, 306]:
        o = case(0, hm, 73, rn); d = any(a != b for a, b in o); bad += d
        print("hmp0=%02X release cycle %d (line %d c %d): %s%s" % (hm, rn, rn // 76, rn % 76, " | ".join("L%d model %s rtl %s" % (3 + k, a, b) for k, (a, b) in enumerate(o)), "   DIFF" if d else ""))
print("%d differing releases" % bad)
