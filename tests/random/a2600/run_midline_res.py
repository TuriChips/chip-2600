#!/usr/bin/env python3
"""tests/random/a2600/run_midline_res.py (Beru, chip-2600#435; sweep of #219): RES during a mid-line HMOVE, rtl `tia` vs ref/tia.py.
Stimulus (ex /tmp/beru200/hm_sweep.py stim_for): CTRLPF/COLU as run_res_landing; NUSIZ0 = nz; P0: GRP0 = $FF, HMP0; M0: ENAM0 = 2, HMM0;
every line (base cycle 153 + 76 L) strobes HMOVE at cycle --hmc (if given) and RESP0/RESM0 at cycle c.  Compared: lum and col of every colour clock.
Sweep: RES at every c (0..75, skipping c == hmc), P0 and M0 x NUSIZ 0..7, 2 lines.  Arms (#219): HMOVE c = 20, 30, 45 with HM $70; c = 25 with HM $90.
  python3 tests/random/a2600/run_midline_res.py [--arm 20|30|45|25|all] [--rtl-dir DIR]           sweep: DIFF line per case, count per arm
  python3 tests/random/a2600/run_midline_res.py --rep OBJ NZ HM HMC C LINES [--rtl-dir DIR]       single case, lit pixels per line (pixel = offset from blank end)
  e.g. --rep M0 0 70 20 24 2   (the #219 reproducer)
"""
import sys, os, argparse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import tia as T, run_tia as R

OBJ = {"P0": (0x10, (0x1B, 0xFF), 0x20), "M0": (0x12, (0x1D, 0x02), 0x22)}
ARMS = {"20": (0x70, 20), "30": (0x70, 30), "45": (0x70, 45), "25": (0x90, 25)}


def stim_for(obj, nz, hm, hmc, rc, lines):
    res, gfx, hmreg = OBJ[obj]
    w = {1: (0x06, 0x0E), 2: (0x09, 0x00), 3: (0x04, nz), 4: (0x0A, 0), 7: (0x08, 0x4E), 5: gfx, 6: (hmreg, hm)}
    for L in range(lines):
        base = 153 + 76 * L
        if hmc is not None: w[base + hmc] = (0x2A, 0)
        w[base + rc] = (res, 0)
    t = T.Tia(); stim = []; outs = []; prev = 0; n = 0; op = None
    for k in range(456 * (lines + 3)):
        phi = outs[-1][0] if outs else 0
        if phi == 1 and prev == 0:
            n += 1; op = (1, 0) + w[n] if n in w else None
        prev = phi
        sel, rw, a, d = (op[0], op[1], op[2], op[3]) if (phi and op) else (0, 1, 0x3F, 0xFF)
        o = t.step(int(k == 0), sel, rw, a, d, 0x3F)
        stim.append((int(k == 0), sel, rw, a, d, 0x3F))
        outs.append((o['phi0'], o['d_out'], o['d_oe'], o['rdy'], o['syn'], o['blk'], o['lum'], o['col'], o['aud0'], o['aud1']))
    return stim, outs


def rep(vvp, a):
    obj, nz, hm, hmc, c, nl = a[0], int(a[1]), int(a[2], 16), (None if a[3] == "-" else int(a[3])), int(a[4]), int(a[5])
    stim, mod = stim_for(obj, nz, hm, hmc, c, nl)
    rtl = R.sim(vvp, stim, "midrep%d" % os.getpid())
    falls = [k for k in range(1, len(mod)) if mod[k - 1][5] and not mod[k][5]]
    lit = lambda rows, F: [(k - F) // 2 for k in range(F, F + 320, 2) if rows[k][6]]
    bad = 0
    for i, F in enumerate(falls):
        m, r = lit(mod, F), lit(rtl, F); bad += m != r
        print("line %d  model %s\n         rtl   %s%s" % (i, m, r, "   <-- DIFF" if m != r else ""))
    return bad


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--arm", default="all"); ap.add_argument("--rtl-dir", default=ROOT)
    ap.add_argument("--rep", nargs=6, metavar=("OBJ", "NZ", "HM", "HMC", "C", "LINES"))
    o = ap.parse_args(); vvp = R.build(o.rtl_dir)
    if o.rep: return 1 if rep(vvp, o.rep) else 0
    total = 0
    for arm in (ARMS if o.arm == "all" else [o.arm]):
        hm, hmc = ARMS[arm]; bad = n = 0
        for obj in ("P0", "M0"):
            for nz in range(8):
                for c in range(76):
                    if c == hmc: continue
                    stim, mod = stim_for(obj, nz, hm, hmc, c, 2)
                    rtl = R.sim(vvp, stim, "mid%d" % os.getpid()); n += 1
                    d = [k for k in range(len(mod)) if mod[k][6:8] != tuple(rtl[k][6:8])]
                    if d: bad += 1; print("DIFF arm=%s %s nz=%02X c=%d: %d ticks, first %d" % (arm, obj, nz, c, len(d), d[0]), flush=True)
        print("arm HMOVE c=%d HM=$%02X: %d cases, %d with differences" % (hmc, hm, n, bad), flush=True); total += bad
    print("TOTAL: %d differing cases" % total)
    return 1 if total else 0


if __name__ == "__main__": sys.exit(main())
