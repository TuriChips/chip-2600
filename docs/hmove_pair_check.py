#!/usr/bin/env python3
"""docs/hmove_pair_check.py (Igris, chip-2600#315). Spec 6.6 "Two HMOVE writes in consecutive cycles".

Drives ref/tia_hmove.TiaHmove (the spec 6.6 reading of LD s1) per half CLK with an HMOVE write strobe in CPU cycle c, and
again with writes in c and c + 1 (an RMW on $2A, or STA HMOVE; STA HMOVE). Strobe window for a write in cycle c: halves
6c+6 .. 6c+8 (CLK 3c+3 .. 3c+4.5, spec 4.2). HPHI2 in halves 8m, 8m+1, HPHI1 in 8m+4, 8m+5 (spec 4.2).
Claim checked: for every c = 0..74 and every HM nibble, the pair gives the same SEC trace and the same extra-pulse halves
as the single write in c (the second strobe always lands while the strobe latch is already set or while SEC holds it
clear, never after SEC falls). Also reports what the RTL's D1 = latch OR strobe reading would do, to show the cases it
splits (c = 1 mod 4, and every HM whose match is at count 15, i.e. HM = 8).
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ref'))
import tia_hmove as HM

HALVES = 456 * 2 + 64


class D1OrStrobe(HM.TiaHmove):
    """The RTL's reading before #315 (rtl/datapath/tia_hmove.v: d1 <= sl | hmove_s): the D1 takes the strobe directly,
    so a strobe in an HPHI1 inside SEC's step is not cleared by SEC. The RTL samples per CLK tick, where the strobe is
    still high at its last HPHI1 sample, so here a strobe seen in either half of an HPHI1 holds d1 = 1 for that HPHI1."""
    hit = 0

    def step(self, rst, h1, h2, s, hm):
        r = super().step(rst, h1, h2, s, hm)
        self.hit = int(h1 and (s or self.hit))
        if self.hit and not rst:
            self.d1 = 1
        return r


def run(writes, hm, d1_or_strobe=False):
    m = D1OrStrobe() if d1_or_strobe else HM.TiaHmove()
    strobe = set()
    for c in writes:
        strobe |= {6 * c + 6, 6 * c + 7, 6 * c + 8}
    secs, ecs = [], []
    for h in range(HALVES):
        ph = h % 8
        h1, h2 = ph in (4, 5), ph in (0, 1) and h > 0
        s = int(h in strobe)
        ec, _, sec = m.step(0, h1, h2, s, [hm] * 5)
        secs.append(sec)
        if ec and ph == 4:
            ecs.append(h)
    return secs, ecs


bad = 0
rtl_split = {}
for c in range(75):
    for hm in range(16):
        one = run([c], hm)
        two = run([c, c + 1], hm)
        if one != two:
            bad += 1
            print(f'  MODEL pair != single: c = {c}, HM = {hm:X}')
        alt = run([c, c + 1], hm, d1_or_strobe=True)
        if alt != one:
            rtl_split.setdefault(c, [])
            if alt[1] != one[1]:
                rtl_split[c].append(hm)
print(f'model: pair (c, c+1) == single write at c for c = 0..74 x HM 0..F: {75 * 16 - bad}/{75 * 16}, exceptions {bad}')
print('D1 = latch OR strobe reading (RTL before #315), pair (c, c+1) differs from the single write at c =', sorted(rtl_split))
print('  (SEC gets a second step there) HM nibbles whose extra pulses change, per c:', sorted({tuple(v) for v in rtl_split.values()}))
for c in sorted(rtl_split)[:2]:
    print(f'  c = {c}: single SEC halves {[h for h, s in enumerate(run([c], 8)[0]) if s][:1]}.., '
          f'extra pulses for HM = 8: single {len(run([c], 8)[1])}, D1-or-strobe {len(run([c, c + 1], 8, True)[1])}')
sys.exit(1 if bad else 0)
