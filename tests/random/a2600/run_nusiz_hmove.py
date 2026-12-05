#!/usr/bin/env python3
"""tests/random/a2600/run_nusiz_hmove.py (Beru, chip-2600#372, from the #367 review / #371): NUSIZ write on an HMOVE line, rtl `tia` vs ref/tia.py, every tick, every port.

Spec 6.5 Start: a copy's enable is read at the step-out, so a NUSIZ n -> n2 write near it decides the copy only if its window opens before the step-out;
an HMOVE extra pulse moves the step-out.  Nothing else of record writes NUSIZ on a line that has an HMOVE (run_res_copy.py's `nz` mode is the same shape but
only c2 = 4..22; T5C uses lines without HMOVE).
  setup  line 0: COLU (c1), GRP/ENAM = visible (c2), NUSIZ = n (c3), HM (c4), CTRLPF = 0 (c5); line 1: RES at c1 (20 = HBLANK, 50 = visible);
         line 2: HMOVE at hc (3 = the HBLANK case, 40 / 73 mid-line; 'pair' = HMOVE at hc and hc+1, merged by spec 6.6), then NUSIZ = n2 at c2.
         Compared: line 0 start .. line 3 start.  A c2 that equals an HMOVE cycle is moved to the next free cycle (as in the #371 helper).
  grid   objs p0 p1 m0 m1; c1 {20, 50}; HMOVE (3,$80) (0/1,$60) (0/1,$70) [--full: hc 0/1 x all 16 HM] (3,$70) (3,$F0) (40,$80) (73,$70) pair(3,$70) pair(40,$70) pair(73,$70); 14 NUSIZ pairs (copies at 16/32/64 px, both directions);
         c2 = 0..75.  Default is a stepped subset (--c2-step 8, p0 + m1, 4 pairs) plus the PINNED cases (always run, all c2 around the known cases).
         Full grid: `heavy python3 tests/random/a2600/run_nusiz_hmove.py --full` (~0.4 s per case, ~1 hour).
  python3 tests/random/a2600/run_nusiz_hmove.py [--rtl-dir DIR] [--full] [--objs ..] [--c1 ..] [--c2-step N] [--hc 0 1] [--pairs 0:1 6:5 ..] [--no-pinned] [--show]
Exit 0 only if no diffs; failing cases are listed, not hidden.
"""
import argparse, os, sys, itertools
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import run_tia as R, run_rsync as S

# obj: (COLU, GRP/ENA reg, value, RES, HM reg, NUSIZ reg)
OBJ = {"p0": (0x06, 0x1B, 0xFF, 0x10, 0x20, 0x04), "p1": (0x07, 0x1C, 0xFF, 0x11, 0x21, 0x05),
       "m0": (0x06, 0x1D, 0x02, 0x12, 0x22, 0x04), "m1": (0x07, 0x1E, 0x02, 0x13, 0x23, 0x05)}
L = 76
HMOVES = [("h", 3, 0x80), ("h", 3, 0x70), ("h", 3, 0xF0), ("h", 40, 0x80), ("h", 73, 0x70), ("pair", 3, 0x70), ("pair", 40, 0x70), ("pair", 73, 0x70)]
# #385: HMOVE at hc = 0 / 1 (the step-out clock lines up with a NUSIZ write window only here); the default grid runs the $60/$70 subset, --full all 16 HM values
HMOVES += [("h", hc, hm) for hc in (0, 1) for hm in (0x60, 0x70)]
HMOVES_FULL = HMOVES + [("h", hc, hm << 4) for hc in (0, 1) for hm in range(16) if (hm << 4) not in (0x60, 0x70)]
PAIRS = [(0, 1), (1, 0), (0, 2), (2, 0), (0, 4), (4, 0), (3, 0), (0, 3), (6, 5), (5, 6), (6, 0), (4, 6), (1, 2), (2, 6)]
DEF_PAIRS = [(0, 1), (1, 0), (6, 5), (0, 4)]
# pinned: (obj, c1, hmove kind, hc, hm, n, n2, c2s): #371 (HMP0 = $70, c2 = 24, both directions) and #367 (HMP0 = $80: c2 = 29 for 0<->1, 45 for 6->5 and 0->4)
PINNED = [("p0", 20, "h", 3, 0x70, 0, 1, (23, 24, 25)), ("p0", 20, "h", 3, 0x70, 1, 0, (23, 24, 25)),
          ("p0", 20, "h", 3, 0x80, 0, 1, (28, 29, 30)), ("p0", 20, "h", 3, 0x80, 1, 0, (28, 29, 30)),
          ("p0", 20, "h", 3, 0x80, 6, 5, (44, 45, 46)), ("p0", 20, "h", 3, 0x80, 0, 4, (44, 45, 46)),
          ("m1", 20, "h", 3, 0x70, 0, 1, (23, 24, 25)), ("m1", 20, "h", 3, 0x70, 1, 0, (23, 24, 25)),
          ("m1", 20, "h", 3, 0x80, 0, 1, (28, 29, 30)), ("m1", 20, "h", 3, 0x80, 6, 5, (44, 45, 46))]
# #380 / #385: p0 and m1, c1=20, HM $60 and $70, NUSIZ 0<->1, c2=20..24 at hc=0 and hc=1 (#380 at b8fc58e fails c2=21; main 30a9a7e fails c2=22 HM $70 and c2=22-24 HM $60)
PINNED += [(ob, 20, "h", hc, hm, n, n2, tuple(range(20, 25))) for ob in ("p0", "m1") for hm in (0x60, 0x70) for hc in (0, 1) for (n, n2) in ((0, 1), (1, 0))]


def case(obj, c1, kind, hc, hm, n, n2, c2):
    col, reg, val, res, hmr, nzr = OBJ[obj]
    w = {1: (col, 0x0E), 2: (reg, val), 3: (nzr, n), 4: (hmr, hm), 5: (0x0A, 0)}
    w[L + c1] = (res, 0); w[2 * L + hc] = (0x2A, 0)
    if kind == "pair": w[2 * L + hc + 1] = (0x2A, 0)
    while 2 * L + c2 in w: c2 += 1
    w[2 * L + c2] = (nzr, n2)
    return S.Gen().run(lambda cyc, lc: (1, 0) + w[cyc] if cyc in w else None, nticks=456 * 4)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rtl-dir", default=ROOT); ap.add_argument("--full", action="store_true")
    ap.add_argument("--objs", nargs="*", choices=list(OBJ)); ap.add_argument("--c1", nargs="*", type=int, default=[20, 50])
    ap.add_argument("--c2-step", type=int); ap.add_argument("--pairs", nargs="*"); ap.add_argument("--hc", nargs="*", type=int, help="only HMOVE kinds at these hc"); ap.add_argument("--no-pinned", action="store_true"); ap.add_argument("--show", action="store_true")
    o = ap.parse_args(); vvp = R.build(o.rtl_dir)
    objs = o.objs or (list(OBJ) if o.full else ["p0", "m1"]); step = o.c2_step or (1 if o.full else 8)
    pairs = [tuple(int(x) for x in p.split(":")) for p in o.pairs] if o.pairs else (PAIRS if o.full else DEF_PAIRS)
    jobs = []
    if not o.no_pinned: jobs += [(ob, c1, k, hc, hm, n, n2, c2) for ob, c1, k, hc, hm, n, n2, cs in PINNED for c2 in cs]
    jobs += [(ob, c1, k, hc, hm, n, n2, c2) for ob in objs for c1 in o.c1 for (k, hc, hm) in (HMOVES_FULL if o.full else HMOVES) if o.hc is None or hc in o.hc for (n, n2) in pairs for c2 in range(0, 76, step)]
    seen = set(); bad = []; nrun = 0
    for j in jobs:
        if j in seen: continue
        seen.add(j); stim, mod = case(*j); rtl = R.sim(vvp, stim, "nzh"); nrun += 1
        d = S.diffs(rtl, mod, 456)
        if d:
            bad.append(j); print("DIFF %s c1=%d %s hc=%d hm=%02x NUSIZ %d->%d c2=%d: %s" % (j[0], j[1], j[2], j[3], j[4], j[5], j[6], j[7], {k: (len(v), v[0]) for k, v in d.items()}), flush=True)
        if nrun % 100 == 0: print("... %d cases, %d diffs" % (nrun, len(bad)), flush=True)
    print("%d cases, TOTAL %s" % (nrun, "PASS, 0 diffs" if not bad else "FAIL, %d" % len(bad))); return 1 if bad else 0


if __name__ == "__main__": sys.exit(main())
