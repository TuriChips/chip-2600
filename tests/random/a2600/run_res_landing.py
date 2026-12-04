#!/usr/bin/env python3
"""tests/random/a2600/run_res_landing.py (Beru, chip-2600#196, from the #190 review): RES landing sweep, permanent.

RESP0 (NUSIZ 0 and 7), RESM0 and RESBL strobed at every CPU cycle c = 0..75 of a line, TIA level, Phi2 = Phi0 (the board timeline, spec 4.3).
Oracle = spec 6.5 landing rule written out by hand (no model code): player first pixel = later of s+5 and 3 (end of blank), missile/ball later of s+4 and 2,
stretched player +1, s = colour clock of the strobe window - 68, pixel counted from the first visible clock.  Checked: the line after the strobe, and also the
strobe's own line when it falls in HBLANK: the start in flight re-phased to L (blank arm, 3/2), or dark when nothing is in flight (spec 6.5, #266).
Modes (--pre): 0 = no earlier RES; 1/2/5/13 = an earlier RES of the same object that many CPU cycles before; 76 = an earlier RES one line before (#195: object
already on the blank arm, RES'd again in HBLANK).  Default: all of them.
  python3 tests/random/a2600/run_res_landing.py [--rtl-dir DIR] [--model-only] [--pre N ...]
"""
import sys, os
import argparse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import tia as T, run_tia as R
OBJ = {"P0": (0x10, [(0x1B, 0xFF)]), "M0": (0x12, [(0x1D, 0x02)]), "BL": (0x14, [(0x1F, 0x02)])}
def stim_for(obj, nz, resn, PRE, pre_n=None):
    w = {1: (0x06, 0x0E), 2: (0x09, 0x00), 3: (0x04, nz), 4: (0x0A, 0), 7: (0x08, 0x4E)}
    for i, x in enumerate(OBJ[obj][1]): w[5 + i] = x
    w[resn] = (OBJ[obj][0], 0)
    if PRE: w[resn - (456 // 6 if PRE == 76 else PRE)] = (OBJ[obj][0], 0)
    if pre_n: w[pre_n] = (OBJ[obj][0], 0)
    t = T.Tia(); stim = []; outs = []; prev = 0; n = 0; op = None; wt = None
    for k in range(456 * 6):
        phi = outs[-1][0] if outs else 0
        if phi == 1 and prev == 0:
            n += 1; op = (1, 0) + w[n] if n in w else None
        if phi == 0 and prev == 1 and n == resn and wt is None: wt = k
        prev = phi
        sel, rw, a, d = (op[0], op[1], op[2], op[3]) if (phi and op) else (0, 1, 0x3F, 0xFF)
        o = t.step(int(k == 0), sel, rw, a, d, 0x3F)
        stim.append((int(k == 0), sel, rw, a, d, 0x3F)); outs.append((o['phi0'], o['d_out'], o['d_oe'], o['rdy'], o['syn'], o['blk'], o['lum'], o['col'], o['aud0'], o['aud1']))
    return stim, outs, wt
def first_px(rows, F):
    for x in range(160):
        if rows[F + 2 * x][6]: return x
    return None
def inflight(blk, falls, Fn, wt, PRE):
    """Is a start in flight at an HBLANK strobe at tick wt (spec 6.5, #266)?  By hand, no model code.  The object's counter wraps once per 160 visible advances,
    so with no earlier RES (PRE 0: free-running since rst) or one a line earlier (PRE 76, in HBLANK too) its wrap start is due across HBLANK, on the 4th (P) / 3rd (M)
    visible advance.  An earlier RES in the SAME HBLANK (PRE 1..13) inherits that start (the first strobe re-phased it to L, the second takes it over again).
    An earlier RES in the visible region of the previous line leaves the counter wrapping on the strobe's line, in the visible region: nothing in flight."""
    if PRE in (0, 76): return True
    t0 = wt - 6 * PRE
    return blk[t0] == 1 and min(f for f in falls if f > t0) == Fn
def sweep(vvp, PRE):
    fails = 0; n = 0
    for obj in ("P0", "M0", "BL"):
        for nz in ((0, 7) if obj == "P0" else (0,)):
            for c in range(76):
                resn = 120 + c
                stim, mod, wt = stim_for(obj, nz, resn, PRE)
                blk = [r[5] for r in mod]; falls = [k for k in range(1, len(mod)) if blk[k - 1] == 1 and blk[k] == 0]
                Fn = min(f for f in falls if f > wt)
                inblank = blk[wt] == 1
                Fp = max([f for f in falls if f <= wt] or [-1])
                s = (wt - Fn) // 2 if inblank else (wt - Fp) // 2
                base = (5 if obj == "P0" else 4); blank = (3 if obj == "P0" else 2)
                x = max(s + base, blank) if inblank else s + base
                if obj == "P0" and nz == 7: x += 1
                if x + (32 if nz == 7 else 8 if obj == "P0" else 1) > 160: continue
                Fchk = falls[falls.index(Fn) + 1]
                chk = [Fn, Fchk] if inblank else [Fchk]
                res = {"model": tuple(first_px(mod, F) for F in chk)}
                if vvp: rtl = R.sim(vvp, stim, "rl"); res["rtl"] = tuple(first_px(rtl, F) for F in chk)
                x = tuple(x for F in chk)
                if inblank and obj != "BL" and not inflight(blk, falls, Fn, wt, PRE):
                    x = (None,) + x[1:]                    # spec 6.5 (#266): a RESPx/RESMx issues no start of its own, so nothing in flight = dark on its own line
                n += 1
                bad = {k: v for k, v in res.items() if v != x}
                if bad: fails += 1; print("FAIL pre=%d %s nusiz=%d c=%d s=%d %s: want %s got %s" % (PRE, obj, nz, c, s, "blank" if inblank else "vis", x, res))
    print("pre=%d: %d cases, %d failures" % (PRE, n, fails))
    return fails

def sweep_vis(vvp, c1s=(23, 30, 40, 50, 60, 70)):
    """#223: a RES at column c1 of line L (visible, moves the object), then a RES in HBLANK (c2 = 0..21) on L+1.  Spec 6.5 (#266): nothing is in flight at that RES (the counter wraps in the
    visible region of L+1), so P/M are dark on L+1 itself and sit on the blank arm (P 3 / M 2) on every line after.  Oracle by hand, no model code."""
    fails = 0; n = 0
    for obj in ("P0", "M0"):
        for c1 in c1s:
            for c2 in range(22):
                resn = 152 + c2; stim, mod, wt = stim_for(obj, 0, resn, 0, pre_n=76 + c1)
                blk = [r[5] for r in mod]; falls = [k for k in range(1, len(mod)) if blk[k - 1] == 1 and blk[k] == 0]
                Fn = min(f for f in falls if f > wt)
                if blk[wt] != 1: continue
                chk = [Fn, falls[falls.index(Fn) + 1]]; x = (None, 3 if obj == "P0" else 2)    # #266: the visible RES on line L leaves the counter wrapping in the visible region of L+1, so nothing is in flight at the HBLANK RES: dark on its own line, blank arm on the line after
                res = {"model": tuple(first_px(mod, F) for F in chk)}
                if vvp: rtl = R.sim(vvp, stim, "rv"); res["rtl"] = tuple(first_px(rtl, F) for F in chk)
                n += 1; bad = {k: v for k, v in res.items() if v != x}
                if bad: fails += 1; print("FAIL vis %s c1=%d c2=%d: want %s got %s" % (obj, c1, c2, x, res))
    print("vis: %d cases, %d failures" % (n, fails)); return fails

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rtl-dir", default=ROOT); ap.add_argument("--model-only", action="store_true")
    ap.add_argument("--pre", type=int, nargs="*", default=[0, 1, 2, 5, 13, 76]); ap.add_argument("--vis", action="store_true", help="only the visible-RES -> next-line HBLANK-RES sweep (#223)"); o = ap.parse_args()
    vvp = None if o.model_only else R.build(o.rtl_dir)
    if o.vis: return 1 if sweep_vis(vvp) else 0
    f = sum(sweep(vvp, p) for p in o.pre)
    print("%d failures total%s" % (f, " (model only)" if o.model_only else ""))
    return 1 if f else 0

if __name__ == "__main__": sys.exit(main())
