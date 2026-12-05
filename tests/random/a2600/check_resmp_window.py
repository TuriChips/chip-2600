#!/usr/bin/env python3
"""tests/random/a2600/check_resmp_window.py (Beru, chip-2600#361 review): ref/tia.py self-check of spec 6.5 "RESMP is a level gate" (#343).
Same scenes as tb_top T5L (Titus, #355), written from the spec, not from the tb: P0 GRP0 = $80, RESP0 line 0 c = 40, HMP0 = 0/1/2 with HMOVE at
line 1 c = 3, ENAM0 = 2.  x0 = P0's first lit pixel on line 3 (no RESMP), contract = x0 + 4/6/10 (NUSIZ0 000/101/111), bit-2 entry clock
n = contract - 2 (pixels); an RESMP0 write in cycle c first holds at pixel 3c - 65 (4.3 C4), d = (3c - 65) - n, d = -3..4.
  lock    (0 -> 1 on line 2, HBLANK release line 3): d <= 1 contract, d >= 2 no lock (missile stays at its post-rst column 2)
  release (1 from line 1 HBLANK, 1 -> 0 on line 2):   d <= 0 or d >= 2 contract, d = 1 contract - 1 (reset in n only) [check: LD s3]
Line 3 compared pixel by pixel.  Cycle C = 76 * line + c, line 0 = the first full line after rst.  Run: python3 tests/random/a2600/check_resmp_window.py
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref"))
import tia as T


def run(w, lines, c0off):
    """w: {C: (addr, data)}; the bus carries cycle C's write while Phi2 = 1 (Phi2 = the model's Phi0)."""
    t = T.Tia(); outs = []; prev = 0; n = 0; op = None; rise = []
    for k in range(456 * lines):
        phi = outs[-1][0] if outs else 0
        if phi == 1 and prev == 0:
            n += 1; rise.append(k); op = w.get(n + c0off)
        prev = phi
        sel, rw, a, d = (1, 0, op[0], op[1]) if (phi and op) else (0, 1, 0x3F, 0xFF)
        o = t.step(int(k == 0), sel, rw, a, d, 0x3F)
        outs.append((o['phi0'], o['blk'], o['lum'], o['col']))
    return outs, rise


def calibrate():
    outs, rise = run({}, 4, 0)
    starts = [k - 136 for k in range(1, len(outs)) if outs[k - 1][1] == 1 and outs[k][1] == 0]
    L0 = [s for s in starts if s >= rise[0]][0]
    n = [i + 1 for i, k in enumerate(rise) if k - 1 == L0 + 3][0]      # Phi2 of cycle c rises at tick 6c + 3 of the line (C1)
    return L0, -n


def main():
    L0, c0off = calibrate()
    lit = lambda o, x: o[L0 + 456 * 3 + 2 * (68 + x)][1:] == (0, 7, 0)
    def base(nzv, hm):
        return {5: (0x06, 0x0E), 6: (0x08, 0x0E), 7: (0x04, nzv), 8: (0x1B, 0x80), 9: (0x20, hm << 4), 40: (0x10, 0), 79: (0x2A, 0)}
    bad = n = 0; seen = set()
    for nzv, wdt, off in ((0, 1, 4), (5, 2, 6), (7, 4, 10)):
        for hm in range(3):
            o, _ = run(base(nzv, hm), 5, c0off)
            x0 = min(x for x in range(160) if lit(o, x)); nb = x0 + off - 2
            for kind in ('lock', 'release'):
                for c in range(76):
                    d = 3 * c - 65 - nb
                    if not -3 <= d <= 4: continue
                    w = base(nzv, hm); w[10] = (0x1D, 2)
                    if kind == 'lock': w[152 + c] = (0x28, 2); w[228 + 10] = (0x28, 0)
                    else: w[76 + 6] = (0x28, 2); w[152 + c] = (0x28, 0)
                    o, _ = run(w, 5, c0off)
                    got = [x for x in range(160) if lit(o, x)]
                    if kind == 'lock': m = x0 + off if d <= 1 else 2
                    else: m = x0 + off - 1 if d == 1 else x0 + off
                    exp = sorted(set(list(range(x0, x0 + wdt)) + [m]))
                    n += 1; seen.add((nzv, d))
                    if got != exp:
                        bad += 1; print("DIFF %s NUSIZ0=%d hm=%d c=%d d=%d x0=%d got %s exp %s" % (kind, nzv, hm, c, d, x0, got, exp))
    miss = [(z, d) for z in (0, 5, 7) for d in (-1, 0, 1, 2) if (z, d) not in seen]
    print("RESMP window: %d scenes, %d differences, d -1..2 unreached: %s" % (n, bad, miss))
    return 1 if bad or miss else 0


if __name__ == "__main__":
    sys.exit(main())
