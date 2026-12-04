"""ref/tia_pscan.py (Beru, chip-2600#139): the player pattern scan under the spec 6.5 Players merge rule, ONE step() per COLOUR CLOCK n.

Written from docs/spec.md 6.5 "Players" (PR #137, reading B) and the MVT merge-delivery* headers, not from any RTL.
Pairs with ref/tia_objclk.py: `ObjClock.advances()` gives the ring's advances per clock (0/1/2, a visible merge = 2 in n then 0 in n+1);
this model decides what the SCAN does with them. Output = the bit drawn in n (state after n's advances), like ref/tia_objclk's scan phase.

Per colour clock the scan is offered `adv` advances (0, 1 or 2). The cell rules:
  * start decode (stA at the first advance, stB at the second): the advance is TAKEN and starts the scan at bit 0 (a stretched 101/111 start
    takes one more advance: `pend`, the spec's "one colour clock later"). A taken second advance leaves n+1 at 0.
  * 1x (width 1), spec 6.5 (#262): bit 0 already drawn (p = 0): taken. NEVER skips bit 0: if the first advance of this very clock started the
    scan (bit 0 not yet drawn) the second is CONSUMED (not taken). Counting (p >= 1): taken ONLY at p = 3 (enters bit 5), else refused.
  * 2x/4x, p = the bit index BEFORE this clock's advances, sub = its clock within the bit: taken only at sub = 0 and p = 1, or p >= 3 with EVEN p
    (4, 6); p = 0 and 2 refused. [check: p = 7 ends either way; 2x/4x where the clock's first advance fires a pending start reads the previous
    scan's p (stale), unruled in #267 - tests/random/run_tia_pscan.py prints it]
  * A second advance NOT taken (consumed or refused) is taken in n+1 instead (chip-2600#136): the scan gets 1 in n and 1 in n+1 (plain
    ticks) and the copy draws exactly as with no pulse. `defer` carries it. Only a TAKEN second advance leaves the scan 0 in n+1.
  * a second advance while the scan is idle does nothing and is not deferred.
Ring and counter keep 2-then-0 regardless (ref/tia_objclk): this rule is the scan's only.

`mode_a=True` is reading A (planted mutant / the superseded reading): a not-taken advance is dropped, n+1 gets 0 whatever happened.
"""


def width(nusiz):
    return {5: 2, 7: 4}.get(nusiz & 7, 1)


class PlayerScan:
    def __init__(self, mode_a=False):
        self.mode_a = mode_a
        self.reset()

    def reset(self):
        self.active = 0; self.pend = 0; self.idx = 0; self.sub = 0; self.defer = 0
        self.taken_log = []             # per clock: 'T' second advance taken, 'R' not taken (deferred), '-' none

    def bit(self, grp_new, grp_old, vdel, refp):
        if not self.active:
            return 0
        g = grp_old if vdel else grp_new
        return (g >> self.idx) & 1 if refp else (g >> (7 - self.idx)) & 1

    def _tick(self):
        if self.sub + 1 >= width(self.nusiz):   # spec 6.5 live-NUSIZ rule (#210): a shrink can leave sub past the new last
            self.sub = 0
            if self.idx == 7: self.active = 0
            else: self.idx += 1
        else:
            self.sub += 1

    def _begin(self):
        self.active = 1; self.idx = 0; self.sub = 0; self.pend = 0

    def _second_taken(self, began):
        """spec 6.5 Players merge rule (#262). p = the scan's bit index BEFORE this clock's advances (self.pre)."""
        idx, sub = self.pre
        if width(self.nusiz) == 1:
            if began and self.idx == 0:
                return False            # consumed: never skips bit 0
            return idx == 0 or idx == 3  # first bit already drawn; counting: only p = 3
        if sub != 0:
            return False
        if idx < 3:
            return idx == 1
        return idx % 2 == 0             # from p = 3 only even p
        # [check] if this clock's first advance fired a pending delayed start, pre is the previous scan's leftover (see #268)

    def step(self, rst, adv, stA, stB, nusiz, grp_new, grp_old, vdel, refp):
        self.nusiz = nusiz
        if rst:
            self.reset(); return 0
        extra, self.defer = self.defer, 0
        self.pre = (self.idx, self.sub)
        began = False; log = '-'
        for i in range(adv):
            second = (i == 1); st = stB if second else stA
            if self.pend:                               # delayed start of a stretched mode takes the advance
                self._begin(); began = (i == 0)
                if second: log = 'T'
            elif st:
                if width(nusiz) > 1: self.pend = 1; began = (i == 0)
                else: self._begin(); began = (i == 0)
                if second: log = 'T'
            elif self.active:
                if second and not self._second_taken(began):
                    log = 'R'
                    if not self.mode_a: self.defer = 1
                else:
                    if second: log = 'T'
                    self._tick()
                began = False if not second else began
        if extra and not self.mode_a:                   # the deferred advance, a plain tick, in n+1
            if self.pend: self._begin()
            elif self.active: self._tick()
        self.taken_log.append(log)
        return self.bit(grp_new, grp_old, vdel, refp)
