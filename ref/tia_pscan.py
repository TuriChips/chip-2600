"""ref/tia_pscan.py (Beru, chip-2600#139): the player pattern scan under the spec 6.5 Players merge rule, ONE step() per COLOUR CLOCK n.

Written from docs/spec.md 6.5 "Players" (PR #137, reading B) and the MVT merge-delivery* headers, not from any RTL.
Pairs with ref/tia_objclk.py: `ObjClock.advances()` gives the ring's advances per clock (0/1/2, a visible merge = 2 in n then 0 in n+1);
this model decides what the SCAN does with them. Output = the bit drawn in n (state after n's advances), like ref/tia_objclk's scan phase.

Per colour clock the scan is offered `adv` advances (0, 1 or 2). The cell rules:
  * start decode (stA at the first advance, stB at the second): the advance is TAKEN and starts the scan at bit 0 (a stretched 101/111 start
    takes one more advance: `pend`, the spec's "one colour clock later"). A taken second advance leaves n+1 at 0.
  * 1x (width 1): a second advance takes at every phase while the scan is on its first bit, but NEVER skips bit 0: if the first advance of
    this very clock started the scan (bit 0 not yet drawn) the second is CONSUMED. Consumed = not taken.
  * 2x/4x scan already counting: the second advance is taken only on the phase the scan's own bit-stepping uses. Modelled as MVT
    merge-delivery-stretch words it: the 2nd, 4th... bits' first clock take it, the 1st, 3rd... bits' first clock REFUSE it, the second
    clock of a bit refuses. "First clock" = the state the scan is in BEFORE this clock's advances (taken: that bit's second clock is skipped and the
    next bit draws a clock early, MVT leg 4). [check: LD s3; train: from the 4th bit on the step grid decides, `grid_ok` knob; nothing here is asserted past the
    first changed column, spec 6.5]
  * A second advance NOT taken (consumed or refused) is taken in n+1 instead (chip-2600#136): the scan gets 1 in n and 1 in n+1 (plain
    ticks) and the copy draws exactly as with no pulse. `defer` carries it. Only a TAKEN second advance leaves the scan 0 in n+1.
  * a second advance while the scan is idle does nothing and is not deferred.
Ring and counter keep 2-then-0 regardless (ref/tia_objclk): this rule is the scan's only.

`mode_a=True` is reading A (planted mutant / the superseded reading): a not-taken advance is dropped, n+1 gets 0 whatever happened.
"""


def width(nusiz):
    return {5: 2, 7: 4}.get(nusiz & 7, 1)


class PlayerScan:
    def __init__(self, mode_a=False, grid_ok=None):
        self.mode_a = mode_a
        self.grid_ok = grid_ok          # optional f(idx, sub) -> bool for idx >= 3 in 2x/4x (the step grid gate); None = the odd-bit rule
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
        w = width(self.nusiz)
        if w == 1:
            return not (began and self.idx == 0)
        idx, sub = self.pre              # the cell is the state BEFORE this clock's advances: its (first) clock gets the pulse, MVT stretch
        if sub != 0:
            return False
        if idx >= 3 and self.grid_ok is not None:
            return bool(self.grid_ok(idx, sub))
        return idx % 2 == 1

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
