#!/usr/bin/env python3
"""tests/random/a2600/triage_299.py (Beru, chip-2600#299): directed reproducers for the run_tia.py residue on main, rtl `tia` vs ref/tia.py per tick
(lum, col, rdy compared).  One case per root cause found by delta-debugging the random failures (`logs/a2600_tia_triage_299.log`).

  A  RES in HBLANK after an earlier RES (plain lines):  RESP0 at L1 c = a, RESP0 again in HBLANK of L2 (c = 0..20).   -> chip-2600#279 (spec 6.5 "No start of its own, in HBLANK too")
  B  RES in the new HBLANK after an RSYNC at c >= 20:   RSYNC at L2 c = a, RESP0 at c = a+2 .. a+22.                  -> same rule, HBLANK reached by RSYNC (#279)
  D  HMOVE written in two consecutive cycles (M1, HMM1 = $8C): differs for c = 1 mod 4 (chip-2600#315, Igris: spec 6.6 [check])
  C  WSYNC at c = 5: rdy falls one tick later on the RTL than the model (spec 4.3 C3: strobe is a level from tick 6c+6). -> chip-2600 issue for Zura

  python3 tests/random/a2600/triage_299.py
"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "ref"))
import run_tia as R, tia as T
VVP = R.build(R.ROOT)
BASE = [(6 * 2, 0x06, 0x44), (6 * 3, 0x1B, 0xFF), (6 * 4, 0x08, 0x0E), (6 * 5, 0x09, 0x02), (6 * 6, 0x0A, 0)]   # COLUP0, GRP0 = $FF, COLUPF, COLUBK, CTRLPF


def run(ops, nt, ports=(6, 7)):
    st = [(int(k == 0), 0, 1, 0x20, 0, 0x3F) for k in range(nt)]
    for (t, a, d) in ops:
        for j in range(t, t + 3): st[j] = (0, 1, 0, a, d, 0x3F)
    rtl = R.sim(VVP, st, "tr"); t = T.Tia(); bad = []
    for k, s in enumerate(st):
        o = t.step(*s); m = (o['phi0'], o['d_out'], o['d_oe'], o['rdy'], o['syn'], o['blk'], o['lum'], o['col'], o['aud0'], o['aud1'])
        if any(rtl[k][i] != m[i] for i in ports): bad.append(k)
    return bad


def main():
    fails = 0
    print("A: RESP0 on L1 at c = a, then RESP0 in HBLANK of L2 at c = 0, 2 .. 20 (X = lum/col differ)")
    for a in range(24, 76, 6):
        row = "".join("X" if run(BASE + [(456 + 6 * a, 0x10, 0), (456 * 2 + 6 * b, 0x10, 0)], 456 * 5) else "." for b in range(0, 22, 2))
        print("  a = %2d: %s" % (a, row)); fails += row.count("X")
    print("B: RSYNC on L2 at c = a, RESP0 at c = a+2, a+4 .. a+74")
    for a in range(2, 76, 4):
        row = "".join("X" if run(BASE + [(456 * 2 + 6 * a, 3, 0), (456 * 2 + 6 * b, 0x10, 0)], 456 * 6) else "." for b in range(a + 2, a + 76, 2))
        print("  a = %2d: %s" % (a, row)); fails += row.count("X")
    print("C: WSYNC write at L1 c = 5..74 step 7: first tick rdy differs")
    for c in range(5, 75, 7):
        bad = run([(456 + 6 * c, 0x02, 0)], 456 * 2 + 100, ports=(3,))
        print("  c = %2d: rdy differs in ticks %s" % (c, bad[:3])); fails += bool(bad)
    print("D: M1 (HMM1 = $8C), HMOVE at L3 c and c+1, c = 0..74 (single HMOVE as control)")
    d = [(6 * 2, 0x1E, 2), (6 * 3, 0x08, 0x1E), (6 * 4, 0x09, 2), (6 * 5, 0x23, 0x8C), (6 * 6, 0x05, 0x29)]
    row = "".join("X" if run(d + [(456 * 3 + 6 * c, 0x2A, 0), (456 * 3 + 6 * c + 6, 0x2A, 0)], 456 * 6) else "." for c in range(75))
    ctl = "".join("X" if run(d + [(456 * 3 + 6 * c, 0x2A, 0)], 456 * 6) else "." for c in range(75))
    print("  double: %s\n  single: %s" % (row, ctl)); fails += row.count("X") + ctl.count("X")
    print("%d failing cases" % fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
