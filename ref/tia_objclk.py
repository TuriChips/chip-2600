"""ref/tia_objclk.py (Beru, chip-2600#128): the spec 6.5 "Object clock and the /4 ring" for ONE object, one step() per COLOUR CLOCK n.

Written from docs/spec.md as changed by PR #124 (6.5 Object clock, 4.3 C6), not from any RTL. Pairs with ref/tia_objpos.py (the counter).

Inputs per colour clock n (line origin = SHB, 4.1; HBLANK includes the comb, 6.6):
  hblank : 1 while the object clock is stopped (n < 68, or < 76 when the HMOVE latch is set; VBLANK does NOT stop it)
  ec     : this object's extra pulse falls in n (6.6: xxEC-bar low in the HPHI1 at CLK n = 2 mod 4; the model accepts any n)
  res    : RESxx strobe whose effect lands this colour clock (reset wins, the advance is lost: MVT hmove-reset-merge)
  rst    : power-on reset
Advances delivered in n (6.5):
  n in HBLANK                         : 1 if ec else 0
  n visible, no visible ec in n, n-1  : 1 (MOTCK)
  n visible with ec                   : 2 in n, then 0 in n+1 (the pulse and MOTCK merge into one stretched pulse), net motion 0
  (an ec in HBLANK at n-1 does not suppress n: only a VISIBLE pulse's n+1 is the 0.)
The ring is the object's own /4 twisted ring (00 -> 10 -> 11 -> 01), one step per advance; the position counter (ref/tia_objpos) steps once
per 4 advances.  Scanner state (pgfx bit index, mbgfx k) steps on EVERY advance: `adv_total` / `scan` here.

Choices the spec does not pin (listed in tests/random/README.md, filed on #128):
  * RING_STEP_AT: the counter steps on the advance that ENTERS ring state 11 (= BPHI2, the BPHI1-in/BPHI2-out D1; 6.5 ball: start1/start2 change at
    state 11).  Only the 1-in-4 phase depends on it; the period (160 advances) does not.
  * a RES strobe resets the counter and puts the ring at 00 (spec says nothing about the ring on RES; the landing rule in pixels needs a fixed phase).
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tia_objpos as P

RING_ENTER_STEP = 2      # ring state index (0=00, 1=10, 2=11, 3=01) on whose entry the counter steps


class ObjClock:
    def __init__(self):
        self.pos = P.TiaObjpos()
        self.ring = 0
        self.owe = 0            # second advance owed to the NEXT clock? (no: n+1 gets 0) -> flag "n+1 delivers 0"
        self.skip = 0
        self.adv_total = 0      # advances absorbed since the last reset (scanner phase)
        self.events = []        # per advance of the last step(): (start_main, start_copy) = this advance steps the counter OUT of a decode state
                                # (spec 6.5: a copy decoded at count c starts drawing one count later; used by ref/tia.py)

    def advances(self, hblank, ec):
        if self.skip:           # n+1 after a visible merge
            self.skip = 0
            return 0
        if hblank:
            return 1 if ec else 0
        if ec:
            self.skip = 1
            return 2
        return 1

    def step(self, rst, res, hblank, ec, nusiz=0):
        """-> (adv, ring, q, start_main, start_copy, adv_total): state after this colour clock."""
        a = self.advances(hblank, ec)
        self.events = []
        self.scan_adv = a       # what the lit run / player scan takes in this clock: all of the clock's advances (no hold, spec 6.5 'RES vs what is already in flight')
        self.res_adv = a        # what a strobe's clock took away from the counter (the scan keeps this one, spec 6.5 'RES vs what is already in flight')
        pres = getattr(self, '_pres', 0); self._pres = int(bool(res and not rst))
        if rst or res:
            self.ring = 0; self.adv_total = 0
            if rst: self.skip = 0
            q, m, c = self.pos.step(rst, 0, res, nusiz)
            if not (res and not rst and pres and a == 2 and not hblank):
                return 0, self.ring, q, m, c, 0
            # spec 6.5 'RES vs an advance' (#312): a pair merged in s+1 -- its 2nd advance belongs to s+2, the counter takes it
            a = 1
            self.res_adv = 1
        q = m = c = None
        for _ in range(a):
            _, pm, pc = self.pos.outputs(nusiz)
            self.ring = (self.ring + 1) % 4
            self.adv_total += 1
            stepped = int(self.ring == RING_ENTER_STEP)
            q, m, c = self.pos.step(0, stepped, 0, nusiz)
            self.events.append((int(pm and stepped), int(pc and stepped)))
        if q is None:
            q, m, c = self.pos.outputs(nusiz)
        return a, self.ring, q, m, c, self.adv_total

    def preadvance(self, n, nusiz=0):
        """n plain advances right after a reset, appended to `events` (the RESMP lock: spec 6.5 fires it on a scan event, bit 2's entry clock, whose
        reset lands as if it had been taken n clocks earlier: the +4/+6/+10 contract). ref/tia.py calls it once, on the lock's first clock."""
        for _ in range(n):
            _, pm, pc = self.pos.outputs(nusiz)
            self.ring = (self.ring + 1) % 4
            self.adv_total += 1
            stepped = int(self.ring == RING_ENTER_STEP)
            self.pos.step(0, stepped, 0, nusiz)
            self.events.append((int(pm and stepped), int(pc and stepped)))
