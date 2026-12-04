#!/usr/bin/env python3
"""tests/random/a2600/run_hmove_pair.py (Beru, chip-2600#323; found in the #322 review of #315/#321): HMOVE pair sweep, rtl `tia` vs ref/tia.py, per tick.

Two HMOVE writes (STA HMOVE, STA HMOVE) in consecutive cycles c, c+1 for c = 0..74, plus a single write at c = 0..75, in line 3, with M1 on (HMM1 = each
value in --hm, default four of them) so a wrong HMOVE strobe moves the missile.  Compared on lum/col/blk per tick (the picture), line 3 on.
Why it exists: spec 6.6 says two HMOVE writes in consecutive cycles act as ONE HMOVE; on main df6fa76 the RTL differed at c = 73 for every HM
(a second strobe inside SEC's step re-armed the D1 latch).  tests/random/run_tia_htime.py cannot see that pair (its outputs do not include the
HMOVE strobe seen by tia_hmove) and the 6502 never writes this fast through the random generators.  Expect: 0 failing (c, HM).

  python3 tests/random/a2600/run_hmove_pair.py [--hm 00,70,0F,F0] [--root DIR]     (--root: build the RTL of another checkout, e.g. a worktree of an old commit)
Self-test: --root of a checkout before 5173179 fails at c = 73 (X in the c = 73 column for every HM)."""
import argparse, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import run_tia as R, tia as T

BASE = [(456 + 12, 0x1E, 2), (456 + 18, 0x05, 0x29), (456 + 24, 0x07, 0x44), (456 + 30, 0x09, 0x02), (456 + 36 * 2, 0x13, 0)]   # setup writes (reg, value) in line 1, as in the #322 review scratch script


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--hm", default="00,70,0F,F0"); ap.add_argument("--root", default=ROOT)
    a = ap.parse_args()
    vvp = R.build(os.path.abspath(a.root))

    def run(ops, nt):
        st = [(int(k == 0), 0, 1, 0x20, 0, 0x3F) for k in range(nt)]
        for (t, ad, d) in ops:
            for j in range(t, t + 3): st[j] = (0, 1, 0, ad, d, 0x3F)       # Phi2-high window of the write cycle
        rtl = R.sim(vvp, st, "hpair"); t = T.Tia(); bad = []
        for k, s in enumerate(st):
            o = t.step(*s); m = (o['blk'], o['lum'], o['col'])
            if any(rtl[k][i] != m[j] for j, i in enumerate((5, 6, 7))): bad.append(k)
        return bad

    fails = 0
    for hm in [int(x, 16) for x in a.hm.split(",")]:
        row1 = row2 = ""
        for c in range(76):
            b = run(BASE + [(456 + 84, 0x23, hm), (456 * 3 + 6 * c, 0x2A, 0)], 456 * 6); row1 += "X" if b else "."; fails += bool(b)
        for c in range(75):
            b = run(BASE + [(456 + 84, 0x23, hm), (456 * 3 + 6 * c, 0x2A, 0), (456 * 3 + 6 * (c + 1), 0x2A, 0)], 456 * 6); row2 += "X" if b else "."; fails += bool(b)
        print(f"HMM1={hm:02X} single c=0..75 {row1}\n        pair   c=0..74 {row2}", flush=True)
    print(f"failing (c, HM) cases: {fails}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
