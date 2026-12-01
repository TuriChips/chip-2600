#!/usr/bin/env python3
"""ref/tia_hmove.py (Beru; from scratch hmove_sim.py, reviewed on turichips#74). TIA HMOVE (spec section 6.6), simulated from Igris's reading of LD s1 (400 dpi,
turichips#67, 2026-11-29). One step = one half CLK; origin h = 0 is the CLK
rising edge on which the HSync counter enters 000000 (section 4.1), HPHI2 is
high in halves 8m, 8m+1 and HPHI1 in halves 8m+4, 8m+5 (section 4.2).

Reading (each cell is HPHI1-in / HPHI2-out, like every other LD s1 box):
  HMOVE strobe latch : NOR pair, set by the HMOVE write strobe, cleared by SEC.
  SEC                : latch -> D1 (HPHI1, HPHI2).  A third HPHI1-gated device
                       beside it is drawn but its role is [check]; every SEC
                       consumer samples SEC in HPHI1, so it changes nothing here.
  ripple counter     : 4 cells; cell i: Q' = Q xor V_i, borrow V_{i+1} = V_i & ~Q
                       (decrement).  [check] the top line T of the typical cell is
                       taken as the cell's own ~Q: the only reading that counts.
  Z                  : wired NOR of the cells' ~Q lines (20/6 pull-downs, load
                       at the column foot) = 1 at count 15.
  V_0                : NAND(~SEC, Z) = ~Z | SEC.  The counter rests at 15; one
                       SEC starts a 16-step pass 15, 14, ... 0, 15 and it stops.
  match M (per object): the 40/6 line, high iff every HM bit differs from the
                       counter bit, D7 compared inverted => count == 15 - (HM ^ 8).
  more-motion latch L: NOR2 = NOR(L, SEC) sampled in HPHI1; L = NOR(NOR2, M_d)
                       after HPHI2, M_d = M through a D1 (HPHI1, HPHI2).
                       So at each HPHI2: L' = (L | SEC) & ~M (inputs from HPHI1).
  extra clock        : EC_n = NAND(HPHI1, L): one extra pulse per HPHI1 with L = 1.

Write strobe window: active while Phi2 is low after the write's Phi2 fall
(spec section 4.2: RSYN-type decodes are pulled down while Phi0 is high), i.e.
halves 6c+6 .. 6c+8 for a write in CPU cycle c (cycle numbering of section 4.2).
"""


def pulses(hm, c, halves=456 * 2, hm_changes=None, q0=15, nor2_0=1, strobe_on=True):
    """Extra-clock pulse halves (start half of each HPHI1 with L = 1) for one object
    with HMxx D7-D4 = hm (0..15), HMOVE written in CPU cycle c of line 0.
    hm_changes: {half: new hm} to model a rewrite."""
    strobe = {6 * c + 6, 6 * c + 7, 6 * c + 8} if strobe_on else set()
    sl = 0          # strobe latch
    d1 = x = 0      # SEC D1: master, output (SEC = x)
    q = q0          # counter at rest (reset value, turichips#74: 15, 0 or 1 are safe)
    qm = q0
    L, nor2, md = 0, nor2_0, 0   # rest state: L = 0, so NOR2 = 1 (turichips#74)
    out = []
    for h in range(halves):
        if hm_changes and h in hm_changes:
            hm = hm_changes[h]
        ph = h % 8
        sec = x
        if ph in (0, 1) and h > 0:                       # HPHI2: outputs update
            x = d1
            q = qm
            L = int(not (nor2 or md))
            sec = x
        if sec:
            sl = 0
        elif h in strobe:
            sl = 1
        if ph in (4, 5):                                 # HPHI1: inputs sampled
            z = int(q == 15)
            v = int((not z) or sec)
            nq, b = 0, v
            for i in range(4):
                bit = (q >> i) & 1
                nq |= (bit ^ b) << i
                b = b & (1 - bit)
            qm = nq
            d1 = sl
            nor2 = int(not (L or sec))
            md = int(q == 15 - (hm ^ 8))
            if ph == 4 and L:
                out.append(h)
    return out


class TiaHmove:
    """Per-clk stateful form of pulses() for the RTL port list (chip-2600#97): step(rst, hphi1, hphi2, hmove_s, hm) with
    hm = five HM D7..D4 nibbles (P0, P1, M0, M1, BL) -> (ec[5], cnt, sec).  hphi1 / hphi2 are enables of any width; every
    update is idempotent while an enable is held, as pulses() applies it on both halves.  ec[i] = hphi1 & L[i]; the
    outputs are the state after the edge.  Reset (spec 5): counter 15 in both stages, L = 0 with NOR2 = 1, M delayed = 0,
    strobe latch and SEC = 0.  SEC wins a tie with the strobe latch's set (as in pulses())."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.sl = self.d1 = self.x = 0
        self.q = self.qm = 15
        self.L = [0] * 5
        self.nor2 = [1] * 5
        self.md = [0] * 5

    def step(self, rst, h1, h2, s, hm):
        if rst:
            self.reset()
        else:
            if h2:
                self.x = self.d1
                self.q = self.qm
                self.L = [int(not (n or m)) for n, m in zip(self.nor2, self.md)]
            if self.x:
                self.sl = 0
            elif s:
                self.sl = 1
            if h1:
                z = int(self.q == 15)
                v = int((not z) or self.x)
                nq, b = 0, v
                for i in range(4):
                    bit = (self.q >> i) & 1
                    nq |= (bit ^ b) << i
                    b = b & (1 - bit)
                self.qm = nq
                self.d1 = self.sl
                self.nor2 = [int(not (l or self.x)) for l in self.L]
                self.md = [int(self.q == 15 - (h ^ 8)) for h in hm]
        ec = sum((int(h1 and l) << i) for i, l in enumerate(self.L))
        return ec, self.q, self.x


if __name__ == '__main__':
    print('HMOVE: extra pulses per HM value, write cycle c = 0..75 (all must equal HM ^ 8)')
    bad = 0
    for c in range(76):
        for hm in range(16):
            n = len(pulses(hm, c))
            if n != hm ^ 8:
                bad += 1
    print('  exceptions:', bad)
    for c in (0, 1, 2, 3):
        p = pulses(7, c)          # HM = +7: 15 pulses
        print(f'  write in cycle {c} (latched at CLK {3 * c + 3}): SEC sampled at CLK {(p[0] - 8) // 2}, '
              f'15 pulses at CLK {[h // 2 for h in p]}')
    # timing table: CLK of first and last pulse for HM ^ 8 = n, write cycle c
    print('  first pulse CLK by write cycle c (any HM with HM^8 >= 1): ',
          {c: pulses(7, c)[0] // 2 for c in range(8)})
