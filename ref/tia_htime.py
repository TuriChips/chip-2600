#!/usr/bin/env python3
"""ref/tia_htime.py (Beru, chip-2600#97): TIA horizontal timing, one step() per HALF colour clock (D2, 456 per line).

Written from docs/spec.md v1 (sections 4.1, 4.2, 5, 6.2, 6.3, 6.6 first bullet) and the gate-level reading in
turichips docs/2600/div3_sim.py; not from Zura's RTL. Same half-CLK style as ref/tia_hmove.py.

Half numbering: the tick in which rst = 1 is half 0 (CLK = 1); the first step() after it is half 1. Even h is a CLK = 1 half (the CLK rising edge starts it), odd h is CLK = 0.
The origin of a line ("CLK 0", spec 4.1) is the half in which the HSync counter enters 000000; it is an even h.

State (spec 4.1/4.2, every cell HPHI1-in / HPHI2-out):
  ring   : (Q1, Q2) twisted ring, steps on every even h: Q1' = ~Q2, Q2' = Q1  (11 -> 01 -> 00 -> 10 -> 11).
           HPHI1 = 00, HPHI2 = 11, each 2 halves in 8.  RSYNC strobe forces 00 for as long as it is high (RSYN wins the
           race with the ring step, spec 4.2 "ordering assumption").
  q      : HSync counter Q1..Q6 (bit0 = Q1, like tia_poly6), Q1' = XNOR(Q5, Q6), steps in HPHI2.
  RSYNL  : set by the RSYNC strobe, cleared at ring state 11.
  RSYND  : (END | ERR | RSYNL) sampled in HPHI1.  At HPHI2: q = 0 if RSYND else the HPHI1-sampled next state;
           SHB = RSYND as latched at HPHI2 (high for the 8 halves of CLK 0..4 of the line).
  RESPHI0: RSYND & HPHI2, forces the divide-by-3 (div3_sim.py netlist).  phi0 = PP(NOR(L1t, Q2)), PP non-inverting (D3: Phi2 = Phi0).
  boxes  : D1 / D2 / DL sample their decode in HPHI1 and change their output in HPHI2 (4 CLK per box, spec 4.1 table).
           HB DL: S = RHB&~hml | LRHB&hml, R = SHB (acts at once).   HS DL: S = SHS, R = D1(RHS).
           CB DL: S = RCB, R = D1(RHS).   AP1 = D2(SHB, LRHB).   AP2 = D2(RHS, CNT).   CNTD = D1(CNT).
  hml    : HMOVE blank latch (6.6): S = SEC (strobe latch -> D1 -> SEC), R = SHB, stepped at each HPHI2 edge, SEC wins (spec 6.6, #104)
           The strobe is never applied to the latch directly (the old model did, and put c = 74/75 on the wrong line).
  wl     : WSYNC latch (6.3): set by the WSYNC strobe, released by SHB; the strobe window is modelled per half, so c = 75 (all inside SHB) is ignored and c = 0 sets in its last half (full line), spec 6.3.

Inputs (all levels sampled at this half): rst, wsync, rsync, hmove (write-strobe windows: high for the 3 halves in which Phi2 is
low after a write's Phi2 fall, i.e. h = 6c + 6 .. 6c + 8 from the line origin for a write in CPU cycle c, spec 4.2), vsync
(VSYNC D1), vblank (VBLANK D1).
Outputs (state after this half), tuple order = OUTS:  phi0 hphi1 hphi2 shb hblank hsync syn blk rdy aphi1 aphi2 cntd q ccstep hmove_lat
  ccstep = CLK bus level (1 in even halves: one tick per colour clock, spec D2);  hmove_lat = the HMOVE blank latch (6.6).
  hblank = blank incl. the HMOVE extension (not H̄B̄);  blk = hblank | vblank;  syn = hsync combined with vsync (6.2, gate and
  polarity [check]: SYN_MODE, default 'or');  rdy = 0 while the WSYNC latch holds (released at SHB).
Reset (rst = 1, spec 5): q = 0, ring = 00 (HPHI1 high, "H@1 start") with CLK = 1 in the reset tick itself, divider (0, 0, 0, 0), every latch 0.
  The first line after reset is odd by construction; spec 5 does not fix the ring phase beyond "H@1 start" (D7 randomises it).
"""

OUTS = ('phi0', 'hphi1', 'hphi2', 'shb', 'hblank', 'hsync', 'syn', 'blk', 'rdy', 'aphi1', 'aphi2', 'cntd', 'q', 'ccstep', 'hmove_lat')


def nxt(q):
    """One counter step, q bit0 = Q1: Q1' = XNOR(Q5, Q6), Qk' = old Q(k-1)."""
    fb = 1 - (((q >> 4) ^ (q >> 5)) & 1)
    return ((q << 1) & 0x3F) | fb


def bits(s):
    """'Q1..Q6' string -> int, bit0 = Q1."""
    return sum(int(c) << i for i, c in enumerate(s))


def state(count):
    q = 0
    for _ in range(count):
        q = nxt(q)
    return q


# decodes, spec 4.1 table (Q1..Q6 strings), cross-checked against the counts below
SHS, RHS, RCB, RHB = bits('111100'), bits('110111'), bits('001111'), bits('011100')
LRHB, CNT, END, ERR = bits('010111'), bits('101100'), bits('010100'), bits('111111')
for _c, _s in ((4, SHS), (8, RHS), (12, RCB), (16, RHB), (18, LRHB), (36, CNT), (56, END)):
    assert state(_c) == _s, _c


class TiaHtime:
    SEC_WINS = True            # blank latch tie SEC & SHB: set (spec 6.6, MVT hmove-line-end); False only for the harness self-check
    SYN_MODE = 'or'            # [check] spec 6.2: 'or' | 'xor' | 'and'
    VBL_DELAY = 0              # 2: VBLANK D1 reaches blk 2 ticks late (spec 6.2, #183), for a caller that passes the raw D1 (run_tia_htime.py).
                               # 0: the caller already delays it (ref/tia.py passes vb_d).

    def __init__(self, ring0=(0, 0), div0=(0, 0, 0, 0)):
        self.ring0, self.div0 = ring0, div0
        self.reset()

    def reset(self):
        self.ring = self.ring0
        self.q = self.master = 0
        self.rsynl = self.rsynd = 0
        self.shb = 0
        self.div = self.div0
        self.phi0 = int(not (self.div[3] or self.div[0]))
        self.s_hb = self.s_hs = self.s_cb = self.s_rhs = self.s_a1 = self.s_a2 = self.s_cn = 0
        self.vis = self.hs = self.cb = self.d1rhs = self.a1 = self.a2 = self.cntd = 0
        self.hml = self.wl = 0
        self.vd1 = self.vd2 = 0                 # VBLANK D1 delay line (VBL_DELAY = 2), cleared by reset like the RTL's vbl_d1/2
        self.hsl = self.hd1 = self.sec = 0      # HMOVE strobe latch, its D1 master (HPHI1) and SEC (HPHI2 output), spec 6.6
        self.was_h2 = 0
        self.res = 0           # 1 in the halves where RESPHI0 fires (internal, not an output)
        self.h = 1             # the reset tick is half 0 (CLK = 1); the next step() is half 1 (CLK = 0)

    def poweron(self, p, clk, q, div):
        """D7 random power-on: replace the reset state by an arbitrary one, right after the reset tick.  p = ring state index in the
        order 11, 01, 00, 10 (0..3: 0 = HPHI2, 2 = HPHI1); clk = CLK level of the reset tick (1 = a CLK = 1 half); q = counter (any of
        64 values, 63 = ERR); div = the four divider nodes (l1t, q1b, m2, q2).  Every other latch stays at its reset value."""
        self.ring = ((1, 1), (0, 1), (0, 0), (1, 0))[p]
        self.q = q
        self.div = tuple(div)
        self.phi0 = int(not (self.div[3] or self.div[0]))
        self.was_h2 = int(p == 0)
        self.h = 1 if clk else 2          # the next half must be CLK = 0 if this one is CLK = 1

    def _div_step(self, clk, res):
        l1t, q1b, m2, q2 = self.div
        for _ in range(3):
            if clk == 1:
                q1b, q2 = l1t, m2
            if res:
                q1b = 0
                if clk == 0:
                    q2 = 1
            if clk == 0:
                l1t, m2 = q2, int(not (q1b or q2))
        self.div = (l1t, q1b, m2, q2)
        self.phi0 = int(not (q2 or l1t))

    def step(self, rst, wsync, rsync, hmove, vsync, vblank):
        if rst:
            self.reset()
            return self.outputs(vsync, vblank)
        self.vd2, self.vd1 = self.vd1, int(bool(vblank))
        h = self.h
        self.h += 1
        if h % 2 == 0:
            self.ring = (1 - self.ring[1], self.ring[0])
        if rsync:
            self.ring, self.rsynl = (0, 0), 1
        h1, h2 = self.ring == (0, 0), self.ring == (1, 1)
        first2 = h2 and not self.was_h2          # the counter steps once per HPHI2, in its first half
        self.was_h2 = h2
        if h2:
            self.rsynl = 0
        res = 0
        self.res = 0
        if h1:
            self.master = nxt(self.q)
            self.rsynd = int(self.q in (END, ERR) or self.rsynl)
            q = self.q
            self.s_hb = int((q == RHB and not self.hml) or (q == LRHB and self.hml))
            self.s_hs, self.s_cb, self.s_rhs = int(q == SHS), int(q == RCB), int(q == RHS)
            self.s_a1 = int(self.shb or q == LRHB)
            self.s_a2 = int(q == RHS or q == CNT)
            self.s_cn = int(q == CNT)
        if h2:
            res = self.res = self.rsynd
            if first2 or self.rsynd:
                self.q = 0 if self.rsynd else nxt(self.q)   # = the HPHI1-sampled master once one HPHI1 has passed; also right at a random power-on
            self.shb = self.rsynd
            self.d1rhs = self.s_rhs
            self.hs = int((self.s_hs or self.hs) and not self.d1rhs)
            self.cb = int((self.s_cb or self.cb) and not self.d1rhs)
            self.vis = int((self.s_hb or self.vis) and not self.shb)
            self.a1, self.a2, self.cntd = self.s_a1, self.s_a2, self.s_cn
        # HMOVE (spec 6.6): strobe latch -> D1 (HPHI1 in, HPHI2 out) = SEC; SEC clears the strobe latch.  Blank latch S = SEC, R = SHB,
        # stepped at each HPHI2 edge, SEC in the new step wins (so c = 74 and 75 set it for the NEXT line, c <= 19 for this one).
        if h2:
            self.sec = self.hd1
        if self.sec:
            self.hsl = 0
        elif hmove:
            self.hsl = 1
        if h1:
            self.hd1 = self.hsl
        if first2:
            if self.sec and (self.SEC_WINS or not self.shb):
                self.hml = 1
            elif self.shb:
                self.hml = 0
        if self.shb:
            self.wl = 0                   # WSYNC released at SHB, which clears at once; a write while SHB is high is ignored [check]
        elif wsync:
            self.wl = 1
        self._div_step(1 - (h & 1), res)
        return self.outputs(vsync, vblank)

    def outputs(self, vsync, vblank):
        if self.VBL_DELAY == 2: vblank = self.vd2
        vis = self.vis and not self.shb
        hblank = int(not vis)
        hsync = self.hs and not self.d1rhs
        if self.SYN_MODE == 'or':
            syn = int(bool(hsync or vsync))
        elif self.SYN_MODE == 'xor':
            syn = int(bool(hsync) != bool(vsync))
        else:
            syn = int(bool(hsync and vsync))
        return (self.phi0, int(self.ring == (0, 0)), int(self.ring == (1, 1)), self.shb, hblank, int(bool(hsync)), syn,
                int(bool(hblank or vblank)), int(not self.wl), int(self.a1), int(self.a2), int(self.cntd), self.q,
                int((self.h - 1) % 2 == 0), int(self.hml))


def run(n, stim=None, **kw):
    """stim: iterable of (rst, wsync, rsync, hmove, vsync, vblank) per half; default one reset then free run."""
    m = TiaHtime(**kw)
    out = []
    for i in range(n):
        s = stim[i] if stim else (1 if i == 0 else 0, 0, 0, 0, 0, 0)
        out.append(m.step(*s))
    return out


def sig(out, name):
    k = OUTS.index(name)
    return [o[k] for o in out]


def spans(v, lo, hi):
    """(start, end) half pairs of 1-runs of v inside [lo, hi)."""
    r, st = [], None
    for t in range(lo, hi + 1):
        x = v[t] if t < hi else 0
        if x and st is None:
            st = t
        if not x and st is not None:
            r.append((st - lo, t - lo))
            st = None
    return r


def origins(out):
    """Output indices at which SHB rises: the line origins (the counter enters 000000 on the same half)."""
    v = sig(out, 'shb')
    return [t for t in range(1, len(v)) if v[t] and not v[t - 1]]


if __name__ == '__main__':
    out = run(5 * 456)
    org = origins(out)
    print('origins (halves):', org)
    o = org[1]
    assert org[2] - o == 456 and org[3] - o == 912, 'line is not 456 halves'
    q = sig(out, 'q')
    assert len({q[t] for t in range(o, o + 456)}) == 57
    print('line = 456 halves = 228 CLK, 57 counter states: ok')
    for name in ('shb', 'hsync', 'hblank', 'aphi1', 'aphi2', 'cntd', 'rdy'):
        v = sig(out, name)
        print(f'  {name:7s} high in CLK (start, end):', [(a / 2, b / 2) for a, b in spans(v, o, o + 456)])
    ph = sig(out, 'phi0')
    falls = [t - o for t in range(o, o + 456) if ph[t - 1] and not ph[t]]
    assert falls == list(range(0, 456, 6)), falls[:5]
    print('  phi0 falls at h = 6k, k = 0..75: ok')
    # HMOVE comb: strobe in cycle 2 of line 1 -> blank ends at 76
    stim = [(1 if i == 0 else 0, 0, 0, int(o + 6 * 2 + 6 <= i <= o + 6 * 2 + 8), 0, 0) for i in range(3 * 456)]
    out2 = run(3 * 456, stim)
    o1 = origins(out2)[1]
    hb = sig(out2, 'hblank')
    print('  with HMOVE in cycle 2: hblank high CLK', [(a / 2, b / 2) for a, b in spans(hb, o1, o1 + 456)])
