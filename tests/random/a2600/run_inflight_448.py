#!/usr/bin/env python3
"""tests/random/a2600/run_inflight_448.py (Beru, chip-2600#448): a lit missile run that comes from a RESMP release, then a RESM strobe whose window's
last clock s + 1 holds an HMOVE-train pair (stuck extra pulses every 4th clock after the RSYNC line).  Spec 6.5 "RES vs what is already in flight":
a lit run takes its advances as with no strobe (no hold), so a width-8 run lit at 118 ends at 125.  ref/tia.py used to take only the counter's one
advance of the pair in s + 1 (res_adv = 1) and so held the run for one advance: it drew 118-127.  Minimal reproducer delta-debugged from seed 1 of
run_tia.py on dc32bbc (#444): 10 bus writes, tick = start of the Phi2 window.  Compares every port, rtl `tia` vs ref/tia.py, and also checks the
model's M1 run length (the COLUP1 pixels).

  python3 tests/random/a2600/run_inflight_448.py [--rtl-dir DIR] [--model-only]
"""
import argparse, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run_tia as R
T = R.T
BASE = [(22590, 0x2A, 0x4B), (22596, 0x09, 0xC1), (22602, 0x23, 0x7A), (22692, 0x2B, 0), (22836, 0x29, 0x17), (22872, 0x1E, 0x9A), (23442, 0x03, 0),
        (23802, 0x29, 0xB4), (23814, 0x05, 0xB9), (23826, 0x13, 0)]
# (name, nusiz1, RESM1 tick, expected lit pixels or None = compare with the RTL only)
CASES = [("width 8 (the reproducer)", 0xB9, 23826, range(118, 126)),
         ("width 4", 0xA9, 23826, None), ("width 2", 0x99, 23826, None),
         ("RESM1 one cycle earlier [OPEN]", 0xB9, 23820, None), ("RESM1 one cycle later", 0xB9, 23832, None), ("RESM1 two cycles later", 0xB9, 23838, None)]


def build_stim(ops, n):
    t = T.Tia(); stim = []; outs = []; prev = 0; cur = None; by = {k: (a, d) for k, a, d in ops}
    for k in range(n):
        phi = outs[-1][0] if outs else 0
        if phi == 1 and prev == 0: cur = by.get(k)
        prev = phi
        sel, rw, a, d = (1, 0, cur[0], cur[1]) if (phi and cur) else (0, 1, 0, 0)
        rst = int(k == 0)
        o = t.step(rst, sel, rw, a, d, 0x3F)
        stim.append((rst, sel, rw, a, d, 0x3F)); outs.append(tuple(o[x] for x in R.NAMES))
    return stim, outs


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rtl-dir", default=R.ROOT); ap.add_argument("--model-only", action="store_true")
    o = ap.parse_args(); vvp = None if o.model_only else R.build(o.rtl_dir); bad = 0
    for name, nus, tk, want in CASES:
        ops = [x for x in BASE if x[0] not in (23814, 23826)] + [(23814, 0x05, nus), (tk, 0x13, 0)]
        stim, mod = build_stim(sorted(ops), 24200)
        lit = [(k - 23450) // 2 - 68 for k in range(23790, 23850, 2) if mod[k][7] != mod[23850][7]]
        msg = "%-26s model lit pixels %s" % (name, (lit[0], lit[-1], len(lit)) if lit else "none")
        ok = True
        if want is not None and lit != list(want): ok = False; msg += "  EXPECTED %d-%d" % (want[0], want[-1])
        if vvp:
            rtl = R.sim(vvp, stim, "448")
            d = [k for k in range(min(len(rtl), len(mod))) if any((rtl[k][i] != mod[k][i]) for i in range(len(R.NAMES)) if R.NAMES[i] != "d_out")]
            msg += "; rtl vs model: %d differing ticks%s" % (len(d), "" if not d else ", first %d" % d[0])
            if d: ok = False
        if not ok and "[OPEN]" in name: ok = None      # a start fired by the 2nd advance of a pair delivered in clock s (belongs to s + 1): ref moves it to L, RTL keeps it; open spec question, not asserted
        print(("PASS " if ok else "OPEN " if ok is None else "FAIL ") + msg); bad += (ok is False)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
