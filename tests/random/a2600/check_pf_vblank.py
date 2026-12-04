#!/usr/bin/env python3
"""tests/random/a2600/check_pf_vblank.py (Beru, chip-2600#265, spec 6.4 / 6.2, #260): model-only check of ref/tia.py.
 (1) a PF2 write in cycle c: the cell starting at colour clock n takes its bit at tick 2n-3, so the first new cell is the first with n >= 3c+5
     (spec worked examples: c=40 $FF over $00 -> lit from pixel 60 (cell 124 = 3c+4 stays dark); c=41 $00 over $FF -> pixel 60 dark, 56 lit).
 (2) a VBLANK D1 write in cycle c gates blk from colour clock 3c+4 = pixel 3c-64, for set and for clear.
  python3 tests/random/a2600/check_pf_vblank.py
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import check_tia_model as C

COLUPF, COLUBK, PF2, VBLANK = 0x08, 0x09, 0x0F, 0x01

def pf_row(old, new, c):
    d = C.Drive()
    d.ops[(1, 0)] = (COLUPF, 0xFF); d.ops[(1, 2)] = (PF2, old); d.ops[(2, c)] = (PF2, new)
    d.run(4)
    return d.pix[2]

def vb_row(v0, v1, c):
    d = C.Drive()
    d.ops[(1, 0)] = (COLUPF, 0xFF); d.ops[(1, 2)] = (PF2, 0xFF); d.ops[(1, 4)] = (VBLANK, v0); d.ops[(2, c)] = (VBLANK, v1)
    d.run(4)
    return d.pix[2]

def main():
    bad = 0
    def chk(name, got, want):
        nonlocal bad
        ok = got == want; bad += not ok
        print("%s %s got %s want %s" % ("ok  " if ok else "FAIL", name, got, want))
    for c, want in ((38, 52), (39, 56), (40, 60), (41, 60), (42, 64)):
        row = pf_row(0x00, 0xFF, c)
        chk("PF2 $00>$FF c=%d first lit pixel" % c, next((x for x in range(48, 80) if row[x][0] != 0), None), want)
    row = pf_row(0xFF, 0x00, 41)
    chk("PF2 $FF>$00 c=41 px 56 lit, 60 dark", (row[56][0] != 0, row[60][0] == 0), (True, True))
    for c in (30, 40, 44):
        row = vb_row(0, 2, c)
        chk("VBLANK set c=%d first blk pixel" % c, next((x for x in range(0, 160) if row[x][2]), None), 3 * c - 64)
        row = vb_row(2, 0, c)
        chk("VBLANK clear c=%d first unblanked pixel" % c, next((x for x in range(0, 160) if not row[x][2]), None), 3 * c - 64 if 3 * c - 64 >= 0 else 0)
    print("bad", bad)
    return bad
if __name__ == "__main__": sys.exit(1 if main() else 0)
