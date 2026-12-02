#!/usr/bin/env python3
"""tests/random/a2600/run_rst_nusiz.py (Beru, chip-2600#169, spec 5 "Objects after rst", #164/#166): directed rst-then-enable, every NUSIZ code.

After `rst` with no RESxx and no HMOVE, each object is set up by plain register writes in line 0 (before the first visible clock) and the picture of
lines 0..3 is read off the colour output.  Oracle = spec 5 written out by hand (no model code):
  line 0: main copy NOT drawn; NUSIZ copies (counts 3/7/15) drawn at P 19/35/67 (+16/+32/+64 from 3), M 18/34/66 (from 2); ball has no copy
  line 1+: main at P 3 (stretched P, NUSIZ 101/111: 4), M/BL 2; copies at +16/+32/+64
  pixel x counted from the first visible clock of the line (line 0 is 225 colour clocks long, HBLANK ends at clock 65, so the first visible tick is tick 132 of the run).
Each of P0, P1, M0, M1, BL alone (so colours can't hide each other), NUSIZ 0..7 (BL: CTRLPF width 1), plus all five at once per NUSIZ pair.
Compared: (a) model picture vs oracle, (b) RTL picture vs oracle, (c) RTL vs model on every output port every tick.
  python3 tests/random/a2600/run_rst_nusiz.py [--rtl-dir DIR] [--model-only]
"""
import argparse, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import tia as T
import run_tia as R

COPIES = {0: (), 1: (16,), 2: (32,), 3: (16, 32), 4: (64,), 5: (), 6: (32, 64), 7: ()}   # NUSIZ D2-D0 (SPG p.39)
NTICKS = 456 * 5


def expected(obj, nusiz):
    """lit pixel sets for lines 0..3 from spec 5.  obj in P0 P1 M0 M1 BL."""
    stretch = {5: 16, 7: 32}.get(nusiz, 8)
    if obj[0] == "P":
        base = 4 if nusiz in (5, 7) else 3; w = stretch
    elif obj == "BL":
        base, w = 2, 1
    else:
        base, w = 2, 1
    cps = COPIES[nusiz] if obj != "BL" else ()
    main = set(range(base, base + w))
    cp = set()
    for o in cps: cp |= set(range(base + o, base + o + w))
    return [cp, main | cp, main | cp, main | cp]


def stim_for(objs, nz0, nz1, nticks=NTICKS):
    """regs (addr, data) written in cycles 1.. of line 0.  objs: subset of P0 P1 M0 M1 BL.  model-driven, one op per CPU cycle."""
    w = [(0x06, 0x0E), (0x07, 0x2E), (0x08, 0x4E), (0x09, 0x00),           # COLUP0 COLUP1 COLUPF COLUBK
         (0x04, nz0), (0x05, nz1), (0x0A, 0x00)]                           # NUSIZ0 NUSIZ1 CTRLPF (ball width 1)
    if "P0" in objs: w.append((0x1B, 0xFF))
    if "P1" in objs: w.append((0x1C, 0xFF))
    if "M0" in objs: w.append((0x1D, 0x02))
    if "M1" in objs: w.append((0x1E, 0x02))
    if "BL" in objs: w.append((0x1F, 0x02))
    t = T.Tia(); stim = []; outs = []; prev = 0; n = 0; op = None
    for k in range(nticks):
        phi = outs[-1][0] if outs else 0
        if phi == 1 and prev == 0:
            n += 1
            op = (1, 0) + w[n - 1] if 1 <= n <= len(w) else None
        prev = phi
        sel, rw, a, d = (op[0], op[1], op[2], op[3]) if (phi and op) else (0, 1, 0x3F, 0xFF)
        o = t.step(int(k == 0), sel, rw, a, d, 0x3F)
        stim.append((int(k == 0), sel, rw, a, d, 0x3F)); outs.append((o['phi0'], o['d_out'], o['d_oe'], o['rdy'], o['syn'], o['blk'], o['lum'], o['col'], o['aud0'], o['aud1']))
    return stim, outs


def picture(rows, nlines=4):
    """per line: lit pixel set (lum != 0).  pixel x = (tick - first visible tick of the line) / 2.  Also returns the visible-start ticks."""
    blk = [r[5] for r in rows]; falls = [k for k in range(1, len(rows)) if blk[k - 1] == 1 and blk[k] == 0]
    pics = []
    for F in falls[:nlines]:
        pics.append({x for x in range(160) if F + 2 * x < len(rows) and rows[F + 2 * x][6] != 0})
    return pics, falls[:nlines]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rtl-dir", default=ROOT); ap.add_argument("--model-only", action="store_true"); o = ap.parse_args()
    vvp = None if o.model_only else R.build(o.rtl_dir)
    cases = []
    for nz in range(8):
        for ob in ("P0", "P1", "M0", "M1", "BL"):
            cases.append(([ob], nz, nz))
        cases.append((["P0", "M0", "P1", "M1", "BL"], nz, 7 - nz))
    fails = 0; lit0 = 0
    for objs, nz0, nz1 in cases:
        name = "%s nusiz=%d/%d" % ("+".join(objs), nz0, nz1)
        stim, mod = stim_for(objs, nz0, nz1)
        mp, mf = picture(mod)
        # oracle: single object -> its pixels; all five (distinct colours would be needed) -> only the line-0 start/lit-union check
        if len(objs) == 1:
            nz = nz1 if objs[0] in ("P1", "M1") else nz0
            exp = expected(objs[0], nz)
        else:
            exp = None
            e = [expected("P0", nz0), expected("M0", nz0), expected("P1", nz1), expected("M1", nz1), expected("BL", 0)]
            exp = [set().union(*[x[i] for x in e]) for i in range(4)]
        ok = True; msg = []
        if mf[0] != 132: ok = False; msg.append("first visible tick %d (want 132)" % mf[0])
        if mp != exp: ok = False; msg.append("model first pixel per line %s, spec %s" % ([min(p) if p else None for p in mp], [min(p) if p else None for p in exp]))
        if vvp:
            rtl = R.sim(vvp, stim, "rn%d_%d_%d" % (len(objs), nz0, hash(name) & 0xFFFF))
            rp, rf = picture(rtl)
            if rp != exp:
                ok = False; msg.append("RTL first pixel per line %s, spec %s" % ([min(p) if p else None for p in rp], [min(p) if p else None for p in exp]))
            def mk(r):                       # d_out only where d_oe drives it (same rule as #168 / PR #173)
                return tuple(((r[1] & r[2]) if i == 1 else v) for i, v in enumerate(r))
            d = [(k, R.NAMES[i]) for k in range(min(len(rtl), len(mod))) for i in range(len(R.NAMES)) if mk(rtl[k])[i] != mk(mod[k])[i]]
            if d: ok = False; msg.append("%d tick/port diffs RTL vs model, first %s" % (len(d), d[0]))
        lit0 += len(exp[0])
        print("%s %s %s" % ("PASS" if ok else "FAIL", name, "; ".join(msg)))
        fails += not ok
    nz = sum(1 for c in cases if True)
    print("%d cases, %d failures%s; lit pixels expected on line 0 summed over cases: %d (non-vacuous if > 0)" % (nz, fails, " (model only)" if o.model_only else "", lit0))
    return 1 if fails else 0

if __name__ == "__main__": sys.exit(main())
