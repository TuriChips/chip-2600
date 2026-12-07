# docs/resmp_wrap_468.py (Beru, chip-2600#468, from Titus's triage of whole-TIA seed 49 on #465): the #404 stimulus family continued across a line wrap,
# plus two late HMOVEs and a NUSIZ0 write before the release.  Base stimulus (9 writes, cycles relative to the RSYNC write, line L = 76*L + c):
#   RSYNC; RESP0 at (1, rp = 75); RESMP0 = $96 lock at (2, 64); ENAM0 = $CE at (3, 33); HMOVE at (3, 35) and (3, 51); COLUP0 = $35 at (3, 52);
#   NUSIZ0 at (4, 18); RESMP0 = $B4 release at (4, rc = 25).      Pixels are read on line 4 (the release line), lum != 0 = M0.
# Rule checked (spec 6.5 "RESMP is a level gate", last bullet "A release anywhere else, in HBLANK included, moves nothing"):
#   R2  a release whose window opens after the lock's last clock (rc = 14, 17, 20: colour clocks 45..63, HBLANK) moves nothing: the three lines are equal.
# usage: python3 -I docs/resmp_wrap_468.py <repo root> [--quick]       (run under `heavy`: ~1100 RTL runs of 7 lines)
import sys
ROOT = sys.argv[1]
sys.path.insert(0, ROOT + "/ref"); sys.path.insert(0, ROOT + "/tests/random/a2600")
import run_tia as R, run_inflight_res as I
vvp = R.build(ROOT)
O = 20


def mk(rp=75, nh=2, rc=25, nz=0xB1, hm=0):
    w = {O: (0x03, 0), O + 76 + rp: (0x10, 0), O + 216: (0x28, 0x96), O + 261: (0x1D, 0xCE), O + 280: (0x06, 0x35), O + 304 + 18: (0x04, nz), O + 304 + rc: (0x28, 0xB4)}
    if hm: w[O + 2] = (0x20, hm); w[O + 3] = (0x24, hm)   # HMP0, HMM0
    if nh >= 1: w[O + 263] = (0x2A, 0)
    if nh >= 2: w[O + 279] = (0x2A, 0)
    return w


def lit(w, rtl=False):
    stim, mod = I.run(w, 7); F = I.line_start(mod, 4)
    if rtl:
        r = R.sim(vvp, stim, "b468"); return tuple(x for x in range(160) if I.px(r, F, 1)[x])
    return tuple(x for x in range(160) if I.px(mod, F, 0)[x])


quick = "--quick" in sys.argv
RCS = (-4, 0, 3, 4, 8, 14, 17, 20, 24, 25, 26, 28)
n = nd = 0; r2m = r2r = stim_n = 0; r1m = r1r = r1n = 0
for rp in (74, 75):
    for nh in (0, 1, 2):
        for hm in ((0,) if quick else (0, 0xF0, 0xE0, 0x70)):
            for sz in (0x01, 0x11, 0x21, 0xB1):          # missile width 1, 2, 4, 8; NUSIZ0 low bits 001: two copies close
                res = {}
                for rc in RCS:
                    w = mk(rp, nh, rc, sz, hm); m = lit(w); r = lit(w, True); res[rc] = (m, r); n += 1
                    if m != r:
                        nd += 1; print("MODEL != RTL rp=%d nh=%d hm=%02X nz=%02X rc=%d model=%s rtl=%s" % (rp, nh, hm, sz, rc, m[:10], r[:10]))
                stim_n += 1
                for k, tag in ((0, "model"), (1, "rtl")):
                    if len({res[rc][k] for rc in (14, 17, 20)}) > 1:
                        if k == 0: r2m += 1
                        else: r2r += 1
                        print("R2 broken by %s rp=%d nh=%d hm=%02X nz=%02X: %s" % (tag, rp, nh, hm, sz, [res[rc][k][:6] for rc in (14, 17, 20)]))
print("points %d, model vs RTL %d differences" % (n, nd))
print("R2 (release after the lock moves nothing), %d stimuli: model breaks it in %d, RTL in %d" % (stim_n, r2m, r2r))
