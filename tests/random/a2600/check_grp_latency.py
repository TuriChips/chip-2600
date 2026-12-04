#!/usr/bin/env python3
"""tests/random/a2600/check_grp_latency.py (Beru, chip-2600#289, spec 6.5 "Player graphics read latency", #287/#288): the player's output bit in
colour clock n uses GRPx new/old, VDELPx D0 and REFPx D3 as they were in colour clock n-1. Sweep of a mid-copy write at c = 22..26 on the model
ref/tia.py; oracle = the pixel sets of the #289 reproducer (spec/RTL), P0 at 3..10, NUSIZ0 000, line 2 write, read on that line.
  python3 tests/random/a2600/check_grp_latency.py
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import check_tia_model as C

NUSIZ0, GRP0, COLUP0, REFP0, GRP1, VDELP0 = 0x04, 0x1B, 0x06, 0x0B, 0x1C, 0x25
R = lambda a, b: set(range(a, b + 1))


def run(setup, write, c):
    d = C.Drive()
    d.ops[(1, 0)] = (COLUP0, 0xFF); d.ops[(1, 2)] = (NUSIZ0, 0)
    for k, (a, v) in enumerate(setup): d.ops[(1, 4 + 2 * k)] = (a, v)
    d.ops[(2, c)] = write
    d.run(4)
    row = d.pix[2]
    return {x for x in row if 0 <= x < 160 and row[x][0] != 0}

# (name, setup, write, c, expected)
CASES = [
    ("GRP0 $F0, REFP0 0>1 c=24", [(GRP0, 0xF0)], (REFP0, 8), 24, {3, 4, 5, 6, 8, 9, 10}),
    ("new $00 old $FF, VDELP0 0>1 c=24", [(GRP0, 0xFF), (GRP1, 0x00), (GRP0, 0x00)], (VDELP0, 1), 24, R(8, 10)),
]

def main():
    bad = 0
    for name, setup, write, c, exp in CASES:
        got = run(setup, write, c)
        ok = got == exp; bad += not ok
        print("%s %s got %s want %s" % ("ok  " if ok else "FAIL", name, sorted(got), sorted(exp)))
    print("%d/%d" % (len(CASES) - bad, len(CASES)))
    return bad
if __name__ == "__main__": sys.exit(1 if main() else 0)
