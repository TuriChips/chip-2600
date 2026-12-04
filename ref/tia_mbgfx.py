"""Reference model of the missile / ball graphics run (spec 6.5 "Size is combinational", turichips#73; chip-2600#79).

Written from docs/spec.md only, not from the RTL. One step() per `clk` edge; the returned bit is the state
AFTER the edge (inputs held), like ref/tia_pgfx.py. One instance per missile / ball.

  start : the object's decode fires: k = 0 and the 8-step start1/start2 window opens (also mid-window: restarts it).
          Wins over a same-clk step.
  step  : one ring step: k += 1. The window closes when k reaches 8 (start1 = k 0-3, start2 = k 4-7).
  size  : 00 -> 1, 01 -> 2, 10 -> 4, 11 -> 8 (missile NUSIZ D5-D4, ball CTRLPF D5-D4). Read LIVE every clk.
  w2_lit: missile-only extra term for the step a double advance passes (see method).
  en    : supplied by the caller. Read live.
  Output = window open AND k < width(size now) AND en. So a pixel is drawn iff k < width(now): a shrink below k ends the
  run at once (no step needed), and a growth while the window is still open draws from the current k, even if the
  run had already ended at the old width. After the window closes (k = 8) or after rst, output is 0.
"""


def width(size):
    return 1 << (size & 3)


class TiaMbgfx:
    def __init__(self):
        self.active = 0; self.cnt = 0

    def step(self, rst, step, start, size, en):
        if rst:
            self.active = 0; self.cnt = 0
        elif start:
            self.active = 1; self.cnt = 0
        elif step and self.active:
            self.cnt += 1
            if self.cnt >= 8:
                self.active = 0; self.cnt = 0
        return int(self.active and self.cnt < width(size) and en)

    def w2_lit(self, size, en):
        """Missile only (spec 6.5 Missiles, chip-2600#261/#273): the width-2 term (size 01) is also lit on a step the ring PASSES
        in a colour clock that takes 2 advances (k < 2 there).  Call before the last advance's step(); OR the result into the pixel.
        The ball does not use it."""
        return int(self.active and size == 1 and self.cnt < 2 and en)
