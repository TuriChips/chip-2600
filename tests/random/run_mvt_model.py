#!/usr/bin/env python3
"""tests/random/run_mvt_model.py (Beru, chip-2600#273): run an MVT ROM on the Python board model (ref/a2600.py) and compare the 8th frame
with the MVT hardware reference PNG, pixel for pixel.  The frame rule is the one of tests/mvt/mvt_main.cpp (2 model ticks per colour clock,
HSYNC lock on the falling edge, 8 step_frame calls, keep the last frame).  Not an RTL run: it judges the MODEL (ref/) against hardware.

  python3 tests/random/run_mvt_model.py <mvt_build_dir> <test e.g. tia-timing/hmove-stuck-widths> [--show]
  <mvt_build_dir> holds roms/<test>_ntsc.a26 and refs/<test>_ntsc.png (build/mvt after scripts/run_mvt.sh fetch).
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, os.path.join(ROOT, "sw"))
import a2600, mvt_ref

CC, HB, VIS, HS0, HSMAX = 228, 68, 160, 20, 24


def run(rom, frames=8, budget=400):
    b = a2600.Board(rom)
    cc = sub = syn_cc = pulse = 0; prev = False; line = [0] * VIS
    cur, kept, in_vs, calls, lines_call = [], None, True, 0, 0; call_got = False
    for _ in range(frames * budget * CC * 2):
        o = b.step(); sub += 1
        if sub < 2: continue
        sub = 0; s = bool(o['syn'])
        if HB <= cc < HB + VIS: line[cc - HB] = 0 if o['blk'] else ((o['col'] << 3) | o['lum']) & 0x7F
        if s: syn_cc += 1; pulse += 1
        else:
            if prev and pulse <= HSMAX: cc = HS0 + pulse
            pulse = 0
        prev = s; cc += 1; got = False
        if cc == CC:
            vs = syn_cc > CC // 2; lines_call += 1
            if vs:
                if not in_vs and cur: kept = list(cur); got = True
                if not in_vs: cur = []
                in_vs = True
            else:
                in_vs = False
                if len(cur) < budget: cur.append(list(line))
            cc = syn_cc = 0; line = [0] * VIS
        if got: call_got = True; last = kept
        if call_got or lines_call >= budget:
            calls += 1; lines_call = 0; call_got = False
            if calls >= frames: break
    return last


if __name__ == '__main__':
    d, t = sys.argv[1], sys.argv[2]
    rom = open(os.path.join(d, 'roms', t + '_ntsc.a26'), 'rb').read()
    if len(rom) == 2048: rom = rom * 2
    inv = mvt_ref.inverse_map(d)
    w, h, ref = mvt_ref.ref_codes(os.path.join(d, 'refs', t + '_ntsc.png'), inv)
    ours = run(rom)
    bad = [(x, y, ours[y][x], ref[y][x]) for y in range(min(len(ours), h)) for x in range(VIS) if ours[y][x] != ref[y][x]]
    print('%s: lines ours=%d ref=%d mismatches=%d %s' % (t, len(ours), h, len(bad), ('first=' + str(bad[:8])) if bad else ''))
    sys.exit(1 if bad or len(ours) != h else 0)
