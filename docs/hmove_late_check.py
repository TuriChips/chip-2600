#!/usr/bin/env python3
"""Check of the spec 6.6 object-advance rule (chip-2600#120) against MVT hardware results.

Rule under test (spec 6.5 "Object clock", 6.6):
  * a write in CPU cycle c opens its strobe window at CLK 3c+3 (4.2);
  * the HMOVE strobe latch is caught by the first HPHI1 (CLK 4m+2) whose colour clock is >= 3c+3;
  * pulses fall at the HPHI1s from catch+8, one every 4 CLK, HM^8 of them (6.6 Result);
  * a pulse in HBLANK moves the object one pixel left; a pulse in the visible region nets zero;
  * the comb (c <= 19) ends blank at CLK 76, withholding 8 ordinary clocks (8 pixels right).
MVT numbering: k = c + 1 (spec 6.6).

Sources: missingno-vcs-tests 891c079, tia-timing/hmove-late.asm header (bands 0..15 = 20 21 23 24 26 27 29 23..23,
HMM0 = $70, bands 2 cycles apart) and hmove-live-seam.asm header (nets zero for write cycles k = 21..54; rightmost
distorted column x = 98 for k = 33). Both verified on hardware per their headers.
"""


def pulses(c, n):
    w = 3 * c + 3
    catch = next(t for t in range(2, 400, 4) if t >= w)
    p0 = catch + 8
    return [p0 + 4 * j for j in range(n)]


def net_left(c, n=15):
    hb_end = 76 if c <= 19 else 68
    ps = pulses(c, n)
    in_hb = sum(1 for p in ps if p < hb_end or p >= 228)   # >= 228: next line's HBLANK
    return in_hb - (8 if c <= 19 else 0)


def main():
    fails = 0
    # hmove-late source: "HMOVE strobed at write cycle 8 + 2*BAND" (MVT k), so c = 7 + 2b; "sta RESM0 ; base px 23".
    # No parameter is fitted.
    want = [20, 21, 23, 24, 26, 27, 29] + [23] * 9
    base = 23
    got = [base - net_left(7 + 2 * b) for b in range(16)]
    print("hmove-late  want", want)
    print("hmove-late  got ", got)
    fails += sum(a != b for a, b in zip(want, got))
    # hmove-live-seam: "write cycles 21 through 54" (k) net zero, i.e. c = 20..53; the neighbours c = 19 (comb) and
    # c = 54 (last pulse wraps into the next HBLANK) must not.  (c = 11 also nets zero, by cancelling the comb.)
    inside = [net_left(c) for c in range(20, 54)]
    edges = (net_left(19), net_left(54))
    print("live-seam   net for c = 20..53:", sorted(set(inside)), " c = 19, 54:", edges)
    fails += any(inside) + (0 in edges)
    last = pulses(32, 15)[-1] - 68
    print("live-seam   last pulse pixel for k = 33:", last, "(header: rightmost distorted column 98)")
    fails += last != 98
    print("FAILS", fails)
    return fails


if __name__ == "__main__":
    raise SystemExit(main())
