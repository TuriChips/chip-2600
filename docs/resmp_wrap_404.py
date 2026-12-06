# docs/resmp_wrap_404.py (Igris, chip-2600#404): spec 6.5 "A start in flight across the lock", applied by hand-rule to the #402/#403 line-wrap family
# (P0 placed by RESP0 at harness cycle 76 + c1, c1 = 71..75, so its main-copy start is decoded at the end of line 2 and its scan begins at the left of line 3).
# The expected M0 pixels on line 3 are computed from the spec text and observable pixels only, never from model or RTL internals:
#   f  = P0's first pixel on line 3 (same stimulus with GRP0 = $FF, ENAM0 = 0)
#   n  = f + 2w, the clock the main copy's scan enters bit 2 (spec 6.5 "RESMP lock point"; w = 1, 2, 4 for NUSIZ 0, 5, 7)
#   d  = M0's line-3 column with RESMP0 released in HBLANK (harness cycle 228 + 10): the column its start in flight is due at (a release there moves nothing)
#   r  = 3*rc - 68, the first colour clock with RESMP0 = 0 (spec 4.3 C4; the harness's cycle key 228 + rc is spec 4.2 cycle rc - 1 of line 3)
#   r <= n: no lock on line 3.  r = n + 1: reset in n only, L = n + 3.  r >= n + 2: reset in n and n + 1, L = n + 4.
#   d <= n: unchanged; n < d <= L: draws at L; d > L: dropped.  A pixel at x shows only if RESMPx = 0 in x - 1 (spec 6.5 RESMPx output gate).
# Only cases with n < 40 are checked (the left-edge family; a lock at the line end is parts I/J).  Pixels >= 40 are ignored.
# usage: python3 -I docs/resmp_wrap_404.py <repo root> [--rtl]      (with --rtl run it under `heavy`)
import sys
ROOT = sys.argv[1]
sys.path.insert(0, ROOT + "/ref"); sys.path.insert(0, ROOT + "/tests/random/a2600")
import run_tia as R, run_inflight_res as I
vvp = R.build(ROOT) if '--rtl' in sys.argv else None
W = {0: 1, 5: 2, 7: 4}


def mk(c1, hm, rc, nz, grp=0):
    w = {1: (0x06, 0xFE), 2: (0x09, 0), 3: (0x04, nz), 4: (0x1D, 2), 5: (0x28, 2), 76 + c1: (0x10, 0), 96: (0x20, hm), 156: (0x2A, 0), 228 + rc: (0x28, 0)}
    if grp:
        w[6] = (0x1B, 0xFF); w[4] = (0x1D, 0)
    return w


def lit(w, rtl=False):
    stim, mod = I.run(w, 5); F = I.line_start(mod, 3)
    if rtl:
        r = R.sim(vvp, stim, "ig404"); return [x for x in range(160) if I.px(r, F, 1)[x]]
    return [x for x in range(160) if I.px(mod, F, 0)[x]]


n = bad = rbad = 0
for nz in (0, 5, 7):
    for hm in (0, 0xF0, 0xE0, 0x70):
        for c1 in range(71, 76):
            p = set(lit(mk(c1, hm, 10, nz, grp=1))); f = [x for x in p if (x - 1) % 160 not in p][0]; nn = f + 2 * W[nz]
            if nn >= 40:
                continue
            d = lit(mk(c1, hm, 10, nz)); d = d[0] if d else None
            for rc in range(18, 34):
                r = 3 * rc - 68
                if r <= nn:
                    exp = [d] if d is not None and d >= r + 1 else []
                else:
                    Lc = (nn if r == nn + 1 else nn + 1) + 3
                    col = d if (d is None or d <= nn) else Lc if d <= Lc else None
                    exp = [col] if (col is not None and col - 1 >= r) else []
                exp = [x for x in exp if x < 40]
                m = [x for x in lit(mk(c1, hm, rc, nz)) if x < 40]; n += 1
                tag = "nz=%d hm=%02X c1=%d rc=%d f=%d n=%d d=%s r=%d rule=%s" % (nz, hm, c1, rc, f, nn, d, r, exp)
                if m != exp:
                    bad += 1; print("MODEL != RULE  %s model=%s" % (tag, m))
                if vvp:
                    rr = [x for x in lit(mk(c1, hm, rc, nz), rtl=True) if x < 40]
                    if rr != exp:
                        rbad += 1; print("RTL != RULE    %s rtl=%s" % (tag, rr))
print("cases %d, model vs rule %d differences%s" % (n, bad, (", rtl vs rule %d differences" % rbad) if vvp else ""))
