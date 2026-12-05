#!/usr/bin/env python3
"""docs/rsync_hmove_check.py (Igris, chip-2600#344). Spec 6.6 "RSYNC during an HMOVE pass".

Drives ref/tia.py (TIA level, one step per half CLK, the stimulus format of tests/random/a2600/run_tia.py) with
GRP1 = $FF, COLUP1 = $0E and HMP1 = nibble, then on one line: HMOVE in cycle 2 (pass in HBLANK, pulses at CLK 18 + 4k)
and RSYNC in cycle c. Records the colour clocks in which P1's extra pulse (xxEC-bar low, ec bit 1) reaches the object
clock, from the HMOVE to the end of the pass on the next line.

Claim checked (spec 6.6): the RSYN hold keeps HPHI1 high through CLK 3c + 4 with no HPHI2, so an object whose more-motion
latch is set gets one advance per colour clock of the held HPHI1. Against the same pass without the RSYNC, an object still
moving at the hold gets 1 extra advance for c = 1, 2 mod 4 and 2 for c = 0, 3 mod 4; the HMOVE counter, SEC and the latches
are unchanged (no HPHI2 in the hold). Asserted for HM ^ 8 = 15 (still moving through every hold here, c = 5..23) and for
HM ^ 8 = 0 (no pulses, nothing to add). The table for every nibble is printed.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ref'))
import tia as T

NOP = (0, 0, 1, 0x20, 0, 0x3F)
EXTRA = {0: 2, 1: 1, 2: 1, 3: 2}


def W(a, d):
    return (0, 1, 0, a, d, 0x3F)


def origins(st):
    t, o, p = T.Tia(), [], 0
    for k, s in enumerate(st):
        t.step(*s)
        if t.ht.shb and not p:
            o.append(k)
        p = t.ht.shb
    return o


def run(hm, cr, ch=2, line=4):
    """-> (CLKs of P1 extra pulses, relative to the HMOVE line's origin), RSYNC in cycle cr (None: no RSYNC)."""
    n = 10 * 456
    st = [(1, 0, 1, 0x20, 0, 0x3F)] + [NOP] * (n - 1)

    def put(t, a, d):
        for j in range(6):
            st[t + j] = W(a, d)
    put(4 + 6 * 10, 0x1C, 0xFF)
    put(4 + 6 * 20, 0x07, 0x0E)
    put(4 + 6 * 30, 0x21, hm << 4)
    O = origins(st)[line]
    put(O + 6 * ch + 1, 0x2A, 0)            # HMOVE: strobe halves 6c+6..6c+8 after the origin (spec 4.2)
    if cr is not None:
        put(O + 6 * cr + 1, 0x03, 0)        # RSYNC
    t = T.Tia(); cc = t._colour_clock; rec = []; cur = [0]

    def wrap(ov, s, ec, h1e, h2e, aud):
        if ec & 2:
            rec.append((cur[0] - O) // 2)
        return cc(ov, s, ec, h1e, h2e, aud)
    t._colour_clock = wrap
    for k, s in enumerate(st):
        cur[0] = k
        t.step(*s)
    return [x for x in rec if 0 <= x < 456]


def main():
    bad = 0
    print('HMOVE in cycle 2, RSYNC in cycle c; P1 extra pulses (count, and the colour clocks that differ from the no-RSYNC pass)')
    for hm in range(16):
        n = hm ^ 8
        base = run(hm, None)
        assert len(base) == n, (hm, base)
        row = []
        for cr in range(3, 24):
            p = run(hm, cr)
            row.append(len(p) - n)
            if n == 15 and cr >= 5 and len(p) != 15 + EXTRA[cr % 4]:
                bad += 1
                print('  FAIL hm %x c %d: %d pulses, expected %d' % (hm, cr, len(p), 15 + EXTRA[cr % 4]))
            if n == 0 and p:
                bad += 1
                print('  FAIL hm %x c %d: %s' % (hm, cr, p))
            if hm == 7 and cr in (5, 6, 7, 8):
                print('  HM ^ 8 = 15, c = %d (c mod 4 = %d): pulses at CLK %s' % (cr, cr % 4, p[:6]))
        print('  HM ^ 8 = %2d: extra advances for c = 3..23: %s' % (n, row))
    print('exceptions:', bad)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
