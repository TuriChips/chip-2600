#!/usr/bin/env python3
"""tests/random/a2600/run_res_copy.py (Beru, chip-2600#218, from the #214 review): permanent RES -> HMOVE -> RES copy sweep, rtl `tia` vs ref/tia.py, every tick, every port.

  copy  P0 / P1 / M0 (GRP / ENAM = visible), NUSIZ n = 1..6 (n = 0 has one copy only, nothing to lose; --nusiz to change), RES at line 1 cycle c1 = 30..75 (visible; step 15 by default, --c1 30 75 1 for all),
        HMOVE at line 2 cycle 3 with HM in {0x00, 0x70, 0x80, 0xF0} (HMP/HMM written before), second RES at line 2 cycle c2 = 4..22.  Compared: line 1 start .. line 3 start.
  nz    same, but instead of the second RES a NUSIZ write (n -> n') at line 2 cycle c2 = 4..22 (the leave-the-clock case of the #214 review, seed 113), after the HMOVE.
Same machinery as run_rsync.py / run_tia.py.   python3 tests/random/a2600/run_res_copy.py [--rtl-dir DIR] [--mode copy nz] [--objs p0 p1 m0] [--nusiz 1 2] [--c1 LO HI STEP] [--hm 0 112] [--show]
Exit 0 only if no diffs; failing combinations are listed, not hidden.  Pre-existing +-1 px residues therefore show up as failures: list them in the issue.
"""
import argparse, os, sys, itertools
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import tia as T, run_tia as R, run_rsync as S

# obj: (COLU, GRP/ENA reg, value, RES, HM reg, NUSIZ reg)
OBJ = {"p0": (0x06, 0x1B, 0xFF, 0x10, 0x20, 0x04), "p1": (0x07, 0x1C, 0xFF, 0x11, 0x21, 0x05), "m0": (0x06, 0x1D, 0x02, 0x12, 0x22, 0x04)}
LINE = 76


def case(obj, n, c1, hm, c2, mode, n2):
    col, reg, val, res, hmr, nzr = OBJ[obj]
    w = {1: (col, 0x0E), 2: (reg, val), 3: (nzr, n), 4: (hmr, hm), 5: (0x0A, 0)}
    w[LINE + c1] = (res, 0); w[2 * LINE + 3] = (0x2A, 0)
    w[2 * LINE + c2] = (res, 0) if mode == "copy" else (nzr, n2)
    def plan(cyc, line_c):
        return (1, 0) + w[cyc] if cyc in w else None
    g = S.Gen(); stim, outs = g.run(lambda cyc, lc: plan(cyc, lc), nticks=456 * 4)
    return stim, outs


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rtl-dir", default=ROOT)
    ap.add_argument("--mode", nargs="*", default=["copy", "nz"], choices=["copy", "nz"]); ap.add_argument("--objs", nargs="*", default=["p0", "p1", "m0"])
    ap.add_argument("--nusiz", nargs="*", type=int, default=[1, 2, 3, 4, 5, 6]); ap.add_argument("--c1", nargs=3, type=int, default=[30, 75, 15], metavar=("LO", "HI", "STEP"))
    ap.add_argument("--hm", nargs="*", type=int, default=[0x00, 0x70, 0x80, 0xF0]); ap.add_argument("--show", action="store_true")
    o = ap.parse_args(); vvp = R.build(o.rtl_dir); bad = []; n = 0
    for mode in o.mode:
        for obj, nz, hm in itertools.product(o.objs, o.nusiz, o.hm):
            fail = []
            for c1 in range(o.c1[0], o.c1[1] + 1, o.c1[2]):
                for c2 in range(4, 23):
                    n2 = {1: 3, 2: 7, 3: 1, 4: 2, 5: 0, 6: 5}.get(nz, 0)
                    stim, mod = case(obj, nz, c1, hm, c2, mode, n2); rtl = R.sim(vvp, stim, "rcp"); n += 1
                    d = S.diffs(rtl, mod, 456)
                    if d: fail.append((c1, c2, {k: (len(v), v[0]) for k, v in d.items()}))
            print("%s %s NUSIZ=%d HM=%02x: %s" % (mode, obj, nz, hm, "ok" if not fail else "%d diffs, first (c1,c2)=%s" % (len(fail), fail[0][:2])), flush=True)
            if fail and o.show:
                for f in fail: print("    c1=%d c2=%d %s" % f)
            bad += [(mode, obj, nz, hm) + f[:2] for f in fail]
    print("%d cases, TOTAL %s" % (n, "PASS, 0 diffs" if not bad else "FAIL, %d" % len(bad))); return 1 if bad else 0


if __name__ == "__main__": sys.exit(main())
