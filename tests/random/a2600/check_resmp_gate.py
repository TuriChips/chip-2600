#!/usr/bin/env python3
"""tests/random/a2600/check_resmp_gate.py (Beru, chip-2600#387 from the #384 review): spec 6.5 "RESMPx output gate": the missile output in colour clock n is
ENAMx(n-1) * not RESMPx(n-1), so a RESMPx write changes M0 (and its collision input) from pixel s + 1, exactly as an ENAM0 write in the same cycle does.

Per case two scenes are run (model, and rtl unless --model-only) and line 3 is compared per pixel on columns 0..119:
  release  A: ENAM0 = 2, RESMP0 = 2 held (written line 2, c = 70: its window is past the lock, no lock on line 2), RESMP0 = 0 at (3, c)
           B: RESMP0 never written, ENAM0 = 0, then ENAM0 = 2 at (3, c)
  lock     A: ENAM0 = 2, RESMP0 = 2 at (3, c)             B: RESMP0 never written, ENAM0 = 2, then ENAM0 = 0 at (3, c)
A and B must show the same M0 pixels (the gate is ENAM's latch stage).  Missile width 1/2/4/8 (NUSIZ0 D5-D4) x HMM0 0/$F0/$E0 (three phases of M0 mod 3) x c = 28..36
(window s = 3c + 3 - 68 = 19..43 around M0's run at ~29..36), 216 cases per rtl.  P0 sits at ~126 (RESP0 line 1, c = 62), so the lock reset (clocks 128, 129) is past column 119:
only the gate is compared.  Also fails if no case exercised the gate (the write cut or started a lit run).  Cycle key = 76 * line + c, as run_inflight_res.py.
  python3 tests/random/a2600/check_resmp_gate.py [--rtl-dir DIR] [--model-only]
"""
import sys, os, argparse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import run_inflight_res as I, run_tia as R

NC = 120


def scene(nzv, hm, kind, c):
    w = {1: (0x06, 0x0E), 2: (0x09, 0), 3: (0x04, nzv << 4), 4: (0x0A, 0), 6: (0x22, hm), 76 + 30: (0x12, 0), 76 + 62: (0x10, 0), 152 + 3: (0x2A, 0)}
    if kind == 'relA':   w[7] = (0x1D, 2); w[152 + 70] = (0x28, 2); w[228 + c] = (0x28, 0)
    elif kind == 'relB': w[7] = (0x1D, 0); w[228 + c] = (0x1D, 2)
    elif kind == 'lkA':  w[7] = (0x1D, 2); w[228 + c] = (0x28, 2)
    elif kind == 'lkB':  w[7] = (0x1D, 2); w[228 + c] = (0x1D, 0)
    return w


def line3(rows, F, rtl):
    return I.px(rows, F, rtl)[:NC]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rtl-dir", default=ROOT); ap.add_argument("--model-only", action="store_true")
    o = ap.parse_args()
    vvp = None if o.model_only else R.build(o.rtl_dir)
    bad = n = cut = 0
    for nzv in range(4):
        for hm in (0, 0xF0, 0xE0):
            for c in range(28, 37):
                for pa, pb, nm in (('relA', 'relB', 'release'), ('lkA', 'lkB', 'lock')):
                    got = {}
                    for kind in (pa, pb):
                        stim, mod = I.run(scene(nzv, hm, kind, c), 5)
                        F = I.line_start(mod, 3)
                        got[kind] = [line3(mod, F, 0)] + ([line3(R.sim(vvp, stim, "rg"), F, 1)] if vvp else [])
                    n += 1
                    ref = got[pb][0]
                    stim, mod = I.run({k: v for k, v in scene(nzv, hm, pa, c).items() if k != 228 + c}, 5)     # no write at all: the cut / start must change something
                    cut += line3(mod, I.line_start(mod, 3), 0) != ref
                    for who, a, b in zip(("model", "rtl"), got[pa], got[pb]):
                        if a != b or a != ref:
                            bad += 1; f = lambda v: "".join(".#"[x] for x in v[16:56])
                            print("DIFF %s %s nusiz=%d hmm0=%02X c=%d s=%d\n  RESMP  %s\n  ENAM   %s" % (who, nm, nzv, hm, c, 3 * c - 65, f(a), f(b)))
    print("RESMP output gate vs ENAM: %d cases%s, %d differences, %d cases where the write changed the line" % (n, "" if vvp else " (model only)", bad, cut))
    return 1 if bad or cut < n // 2 else 0


if __name__ == "__main__":
    sys.exit(main())
