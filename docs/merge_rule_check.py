#!/usr/bin/env python3
"""docs/merge_rule_check.py (Igris, chip-2600#262): runs MVT ROMs on the reference model (ref/a2600.py) with the player merge rule of
spec 6.5 "Players" swapped in, so the rule can be checked against the hardware-verified MVT verdicts without touching ref/ or rtl/.

  python3 -I docs/merge_rule_check.py [--rule new|old] [--mvt build/mvt] [ids...]

  --rule new   spec 6.5 Players as of chip-2600#262 (1x counting: taken only at p = 3; 2x from p = 3: taken only for even p)
  --rule old   the rule before #262 (1x counting takes at every p; 2x takes at odd p), as ref/tia_pscan.py had it on 7c6768c; since #268 ref/ holds the new rule, so this runs the old function below
  ids          <sub>/<test>; default = the six cells of #262 plus -replant.

Self-tests: verdict from RAM $80 (PASS $A5 / FAIL $5A, then CODE/OBSERVED/EXPECTED at $81-$83), as scripts/run_mvt.sh reads it.
Screenshots: the frame rule of tests/mvt/mvt_main.cpp (2 model ticks per colour clock, HSYNC re-lock, VSYNC = syn > half a line,
8th frame), compared pixel-exact with the reference PNG via sw/mvt_ref.py.  Nothing from MVT is copied (rule 9): ROMs and PNGs are read
from the fetched build/mvt (sw/fetch_mvt.sh).
"""
import argparse, os, sys
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'ref')); sys.path.insert(0, os.path.join(REPO, 'sw'))
import a2600, mvt_ref, tia_pscan as S

DEFAULT = ['collision/merge-delivery', 'collision/merge-delivery-stretch', 'collision/merge-delivery-train', 'collision/merge-delivery-replant',
           'tia-timing/hmove-stuck-player', 'tia-timing/hmove-stuck-straddle', 'tia-timing/hmove-stuck-stretch']


def second_taken_262(self, began):
    """spec 6.5 Players (#262). self.pre = (idx, sub) before this clock's advances."""
    p, sub = self.pre
    if S.width(self.nusiz) == 1:
        if began and self.idx == 0:
            return False            # consumed: never skip bit 0
        if p == 0:
            return True             # first bit already drawn
        return p == 3               # counting: only p = 3 (enters bit 5); p = 7 ends on the first advance either way
    if sub != 0:
        return False
    if p < 3:
        return p == 1
    return p % 2 == 0


def second_taken_old(self, began):
    """The rule before #262 (what ref/ had on 7c6768c): 1x counting takes at every p; 2x from p = 3 takes odd p."""
    p, sub = self.pre
    if S.width(self.nusiz) == 1:
        return not (began and self.idx == 0)
    if sub != 0:
        return False
    return p == 1 if p < 3 else p % 2 == 1


def load(path):
    rom = open(path, 'rb').read()
    return rom * 2 if len(rom) == 2048 else rom


def selftest(rom):
    b = a2600.Board(rom); ram = {}; verdict = None; n = 0; after = 0
    while n < 40_000_000:
        b.step(); n += 1
        while b.log:
            _, a, rw, d, _h = b.log.pop(0)
            if not rw and not a & 0x1000 and a & 0x80 and not a & 0x200:
                ram[a & 0x7F] = d
                if (a & 0x7F) == 0 and d in (0xA5, 0x5A) and verdict is None:
                    verdict = d; after = n
        if verdict is not None and n - after > 3 * 228 * 4:
            break
    if verdict is None:
        return 'VERDICT NONE'
    if verdict == 0xA5:
        return 'VERDICT PASS'
    return 'VERDICT FAIL code=$%02X observed=$%02X expected=$%02X' % (ram.get(1, 0), ram.get(2, 0), ram.get(3, 0))


def frame(rom):
    b = a2600.Board(rom); cc = 0; prev = False; syn_cc = 0; pulse = 0; sub = 0; line = [0] * 160
    cur = []; in_vs = True; frames = []
    while len(frames) < 8:
        o = b.step(); sub += 1
        if sub < 2:
            continue
        sub = 0; s = bool(o['syn'])
        if 68 <= cc < 228:
            line[cc - 68] = 0 if o['blk'] else ((o['col'] << 3) | o['lum']) & 0x7F
        if s:
            syn_cc += 1; pulse += 1
        else:
            if prev and pulse <= 24:
                cc = 20 + pulse
            pulse = 0
        prev = s; cc += 1
        if cc == 228:
            if syn_cc > 114:
                if not in_vs and cur:
                    frames.append(cur)
                if not in_vs:
                    cur = []
                in_vs = True
            else:
                in_vs = False; cur.append(line)
            cc = 0; syn_cc = 0; line = [0] * 160
    return frames[7]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rule', choices=['new', 'old'], default='new')
    ap.add_argument('--mvt', default=os.path.join(REPO, 'build', 'mvt'))
    ap.add_argument('ids', nargs='*')
    a = ap.parse_args()
    S.PlayerScan._second_taken = second_taken_262 if a.rule == 'new' else second_taken_old
    inv = mvt_ref.inverse_map(a.mvt)
    for tid in a.ids or DEFAULT:
        rom = load(os.path.join(a.mvt, 'roms', tid + '_ntsc.a26'))
        png = os.path.join(a.mvt, 'refs', tid + '_ntsc.png')
        if os.path.exists(png):
            fr = frame(rom)
            _, h, ref = mvt_ref.ref_codes(png, inv)
            mm = [(x, y) for y in range(min(h, len(fr))) for x in range(160) if fr[y][x] != ref[y][x]]
            ok = not mm and len(fr) == h
            print('%s: SHOT %s mismatches=%d height %d vs %d first=%s [ref, rule %s]' % (tid, 'PASS' if ok else 'FAIL', len(mm), len(fr), h, mm[:3], a.rule))
        else:
            print('%s: %s [ref, rule %s]' % (tid, selftest(rom), a.rule))
        sys.stdout.flush()


if __name__ == '__main__':
    main()
