#!/usr/bin/env python3
"""tests/random/a2600/check_nusiz_live.py (Beru, chip-2600#212, spec 6.5 "NUSIZ D2-D0 written during a player scan", #210/#211): the spec's worked
examples and the shrink cases of #212, checked on the model ref/tia.py (oracle = the pixel sets written in the spec, no model code).
Setup on one line, the NUSIZ0 write on the next with its window at s = 3c + 3 - 68 (c = 23, 24, 25 -> s = 4, 7, 10), pixels read from that line.
  python3 tests/random/a2600/check_nusiz_live.py [--rtl-dir DIR is not used: model only]
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import check_tia_model as C

NUSIZ0, GRP0, COLUP0, ENAM0, RESMP0, HMCLR = 0x04, 0x1B, 0x06, 0x1D, 0x28, 0x2B
S = {23: 4, 24: 7, 25: 10}
R = lambda a, b: set(range(a, b + 1))


def run(nz_from, grp, nz_to, c, extra=None, wline=2):
    d = C.Drive()
    d.ops[(1, 0)] = (COLUP0, 0xFF); d.ops[(1, 2)] = (NUSIZ0, nz_from); d.ops[(1, 4)] = (GRP0, grp)
    for k, (a, v) in enumerate(extra or ()): d.ops[(1, 6 + 2 * k)] = (a, v)
    d.ops[(wline, c)] = (NUSIZ0, nz_to)
    d.run(wline + 2)
    row = d.pix[wline]
    return {x for x in row if 0 <= x < 160 and row[x][0] != 0}


CASES = []
for c, sol in ((23, 4), (24, 7), (25, 10)):
    CASES += [
        ("000>111 s=%d" % sol, 0, 0x82, 7, c, {23: {3,4,5,6,27,28,29,30}, 24: {3,18,19,20,21}, 25: {3,9,10,11,12}}[c]),
        ("000>101 s=%d" % sol, 0, 0x82, 5, c, {23: {3,4,15,16}, 24: {3,12,13}, 25: {3,9,10}}[c]),
        ("111>000 s=%d" % sol, 7, 0xFF, 0, c, {23: R(4, 11), 24: R(4, 13), 25: R(4, 15)}[c]),
        ("111>101 s=%d" % sol, 7, 0xFF, 5, c, {23: R(4, 19), 24: R(4, 20), 25: R(4, 21)}[c]),
    ]
for c in (26, 27, 28):
    CASES.append(("000>001 c=%d copy" % c, 0, 0x80, 1, c, {3, 19} if c == 26 else {3}))
for c in (26, 27, 28):
    CASES.append(("001>000 c=%d copy" % c, 1, 0x80, 0, c, {3} if c == 26 else {3, 19}))

# Far copy (spec 6.5 Start, chip-2600#342 seed 52, moved +1 clock because the Drive phase only gives s = 1 mod 3, #356 replay):
# COLUP1 != 0, GRP1 = $E0, NUSIZ1 = 110 from the line start, RESP1 on line 1 at c = 29 (s = 22; main copy 27 on line 2), count-15 copy at 91,
# step-out at s = 85 (c = 50).  A second NUSIZ1 write at c = 50 cancels the copy; at c = 51 (s = 88) it has started.
def far_run(c2=None, nz2=0):
    d = C.Drive()
    d.ops[(1, 0)] = (0x07, 0xFF); d.ops[(1, 2)] = (0x1C, 0xE0); d.ops[(1, 4)] = (0x05, 6); d.ops[(1, 29)] = (0x11, 0)
    if c2 is not None: d.ops[(2, c2)] = (0x05, nz2)
    d.run(4)
    row = d.pix[2]
    return {x for x in row if 80 <= x < 160 and row[x][0] != 0}   # from 80 on: the main (27) and medium (59) copies are not under test


FAR = [("far copy, no 2nd write", None, 0, {91, 92, 93}),
       ("far copy 110>101 at step-out s=85", 50, 5, set()),
       ("far copy 110>000 at step-out s=85", 50, 0, set()),
       ("far copy 110>101 after start s=88", 51, 5, R(92, 97)),
       ("far copy 110>000 after start s=88", 51, 0, {91, 92, 93})]


def lock_case(c=24, nz_to=0, nz_from=7):
    """RESMP lock after NUSIZ0 nz_from > nz_to at cycle c (spec 6.5 RESMP lock point, 111 > 000 at c = 24: bit 2 enters at 8, missile starts at 10).
    The missile is hidden while locked, so read its position after release: RESMP0 off at c = 30 of the same line, first lit pixel of the NEXT line
    (the counter free-runs 160 per line).  GRP0 = 0 in the second run so only the missile shows (same colour)."""
    for_p = []
    for with_player in (True, False):
        d = C.Drive()
        d.ops[(1, 0)] = (COLUP0, 0x0E); d.ops[(1, 2)] = (NUSIZ0, nz_from); d.ops[(1, 4)] = (GRP0, 0xFF if with_player else 0)
        d.ops[(1, 6)] = (ENAM0, 2); d.ops[(1, 8)] = (RESMP0, 2)
        d.ops[(2, c)] = (NUSIZ0, nz_to); d.ops[(2, 30)] = (RESMP0, 0)
        d.run(5)
        for_p.append(C.first_x(d.pix, 3))
    return for_p


if __name__ == "__main__":
    bad = 0
    for name, nf, grp, nt, c, want in CASES:
        got = run(nf, grp, nt, c)
        ok = got == want
        bad += not ok
        print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  got %s want %s" % (sorted(got), sorted(want))))
    for name, c2, nz2, want in FAR:
        got = far_run(c2, nz2)
        ok = got == want
        bad += not ok
        print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  got %s want %s" % (sorted(got), sorted(want))))
    px, mx = lock_case()
    ok = mx == 10
    bad += not ok
    print("%s RESMP lock after 111>000 at c=24: missile first pixel %s (player %s), want 10" % ("PASS" if ok else "FAIL", mx, px))
    print("%d cases, %d failures" % (len(CASES) + len(FAR) + 1, bad))
    sys.exit(1 if bad else 0)
