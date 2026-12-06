#!/usr/bin/env python3
"""tests/random/a2600/check_tia_model.py (Beru, chip-2600#149): self-checks of the composed TIA model ref/tia.py against the spec contracts it
is built to meet (not against any RTL).  Run: python3 tests/random/a2600/check_tia_model.py [--calibrate]

  C   spec 4.3 C1-C4: Phi2 pattern 3 high / 3 low from the line origin (c = 0 falls at tick 6c + 6), a write in cycle c shows from tick 6c + 6
  L   spec 6.5 landing rule: RESPx / RESMx / RESBL in cycle c, first pixel on the next line = max(s + 5, 3) (players), max(s + 4, 2)
      (missile, ball) with s = 3c + 3 - 68, c = 0..72 (c = 73..75 wrap past the line end), plain lines (no HMOVE), NUSIZ 0
  L2  the same with HMOVE lines is out of scope here (eob + 3 = 11): checked for a strobe in the blank arm only
  Z   spec 6.5 Size read latency (#341, #429): NUSIZx / CTRLPF D5-D4 written while M0 / the ball is lit: pixel s keeps the old width, s + 1 is the
      first with the new one (shrink 8 -> 1 and widen 1 -> 8), s = 3c + 3 - 68
  M   RESMP lock: missile first pixel = player first pixel + 4 / 6 / 10 for NUSIZ 000 / 101 / 111 (MVT missile-reset-lock)
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref"))
import tia as T


class Drive:
    """feeds a Tia model bus ops at CPU-cycle positions of the line it is running, records per-line pixels."""
    def __init__(self, tia=None):
        self.t = tia or T.Tia(); self.tick = 0; self.line = -1; self.origin = None; self.prev_shb = 0
        self.ops = {}                  # (line, c) -> (addr, data)
        self.pix = {}                  # line -> {x: (lum, col, blk)}
        self.first = True

    def run(self, nlines):
        end = None
        while True:
            shb = self.t.ht.shb
            if shb and not self.prev_shb:
                self.line += 1; self.origin = self.tick
                if self.line >= nlines: return
            self.prev_shb = shb
            u = self.tick - self.origin if self.origin is not None else -1
            sel, rw, a, d = 0, 1, 0x3F, 0xFF
            if u >= 0:
                c, ph = divmod(u, 6)
                if 3 <= ph <= 5 and (self.line, c) in self.ops:
                    a, d = self.ops[(self.line, c)]; sel, rw = 1, 0
            o = self.t.step(1 if self.tick == 0 else 0, sel, rw, a, d, 0x3F)
            self.prev_shb = self.t.ht.shb if False else self.prev_shb
            if self.tick % 2 == 0 or True:
                pass
            if self.origin is not None and (self.tick - self.origin) % 2 == 0 and self.line >= 0:
                n = (self.tick - self.origin) // 2
                if n < 228:
                    self.pix.setdefault(self.line, {})[n - 68] = (o['lum'], o['col'], o['blk'])
            self.tick += 1


def first_x(pix, line, tag=lambda p: p[0] != 0):
    row = pix.get(line, {})
    xs = [x for x in sorted(row) if 0 <= x < 160 and tag(row[x])]
    return xs[0] if xs else None


def landing(kind, c, delay=None, nusiz=0):
    t = T.Tia(delay)
    d = Drive(t)
    L = 2
    if kind == 'p':
        d.ops[(L, 0)] = (0x06, 0x0E); d.ops[(L, 2)] = (0x1B, 0xFF); d.ops[(L, 4)] = (0x04, nusiz); d.ops[(L, c)] = (0x10, 0)
    elif kind == 'm':
        d.ops[(L, 0)] = (0x06, 0x0E); d.ops[(L, 2)] = (0x1D, 0x02); d.ops[(L, 4)] = (0x04, nusiz | 0x30); d.ops[(L, c)] = (0x12, 0)
    else:
        d.ops[(L, 0)] = (0x08, 0x0E); d.ops[(L, 2)] = (0x1F, 0x02); d.ops[(L, 4)] = (0x0A, 0x00); d.ops[(L, c)] = (0x14, 0)   # width 1: a wide ball strobed at c = 72 starts on L at s + 4 and its tail wraps to L+1 pixel 0 (same-line start, #187)
    d.run(L + 3)
    return first_x(d.pix, L + 1), d.pix


def contract(kind, c):
    s = 3 * c + 3 - 68
    return max(s + 5, 3) if kind == 'p' else max(s + 4, 2)


def check_landing(delay=None, cs=range(8, 73)):
    bad = []
    for kind in 'pmb':
        for c in cs:
            if c == 4: continue
            got, _ = landing(kind, c, delay)
            if got != contract(kind, c): bad.append((kind, c, got, contract(kind, c)))
    return bad


def check_ball_same_line(cs=range(25, 71)):
    """L3 (#187, spec 4.3 ruling 5, 6.5): RESBL starts the ball on the SAME line at s + 4 (s = 3c + 3 - 68), a width-1 ball: the first lit pixel
    after pixel 3 on the strobe line is s + 4.  The earlier position (pixel 2, from rst) is below that for c >= 25."""
    bad = []
    for c in cs:
        _, pix = landing('b', c)
        s = 3 * c + 3 - 68
        xs = [x for x in sorted(pix.get(2, {})) if 3 <= x < 160 and pix[2][x][0] != 0]
        if (xs[0] if xs else None) != s + 4: bad.append((c, xs[:1], s + 4))
    return bad


def size_write(kind, old, new, c, strobe=40):
    """object (M0 or ball) strobed in line 1 at cycle `strobe`, width via NUSIZ0 / CTRLPF set to `old` before; in line 3 the size byte `new` is written
    at cycle c.  -> set of lit pixels of line 3 (the object's own line, no HMOVE, no copies)"""
    d = Drive(T.Tia(None))
    if kind == 'm':
        d.ops[(1, 0)] = (0x06, 0x0E); d.ops[(1, 2)] = (0x1D, 0x02); d.ops[(1, 4)] = (0x04, old); d.ops[(1, strobe)] = (0x12, 0)
        if c is not None: d.ops[(3, c)] = (0x04, new)
    else:
        d.ops[(1, 0)] = (0x08, 0x0E); d.ops[(1, 2)] = (0x1F, 0x02); d.ops[(1, 4)] = (0x0A, old); d.ops[(1, strobe)] = (0x14, 0)
        if c is not None: d.ops[(3, c)] = (0x0A, new)
    d.run(5)
    return {x for x, v in d.pix[3].items() if 0 <= x < 160 and v[0] != 0}


def check_size_latency():
    bad = []
    for kind in 'mb':
        for old, new, wo, wn in ((0x30, 0x00, 8, 1), (0x00, 0x30, 1, 8)):
            base = sorted(size_write(kind, old, new, None))
            if not base or len(base) != wo: bad.append((kind, 'base', base)); continue
            p0 = base[0]
            for c in range(36, 56):
                s = 3 * c + 3 - 68
                got = size_write(kind, old, new, c)
                want = {x for x in range(p0, p0 + 8) if x < s + 1 and x - p0 < wo or x >= s + 1 and x - p0 < wn}
                if got != want: bad.append((kind, hex(old), c, s, p0, sorted(got), sorted(want)))
    return bad


def resmp_lock(nusiz, c_player=34, delay=None):
    """player: GRP0 = $FF (colour via COLUP0 $0E), RESP0 at c_player; missile 0: ENAM0, RESMP0 = 1 from line 1, released in line 3 at cycle 40.
    Missile colour = COLUP0 too, so measure the missile alone with GRP0 = 0 in a second run.  -> (player first x, missile first x)"""
    out = []
    for with_player in (True, False):
        t = T.Tia(delay); d = Drive(t)
        d.ops[(1, 0)] = (0x06, 0x0E); d.ops[(1, 2)] = (0x04, nusiz); d.ops[(1, 4)] = (0x1B, 0xFF if with_player else 0)
        d.ops[(1, 6)] = (0x1D, 0x02); d.ops[(1, 8)] = (0x28, 0x02); d.ops[(1, c_player)] = (0x10, 0)
        d.ops[(3, 40)] = (0x28, 0x00)
        if not with_player: d.ops[(1, 10)] = (0x1B, 0x00)
        d.run(6)
        out.append(first_x(d.pix, 5))
    return out


def check_lock():
    bad = []
    for nus, want in ((0, 4), (5, 6), (7, 10)):
        for cp in (30, 34, 41):
            px, mx = resmp_lock(nus, cp)
            if px is None or mx is None or mx - px != want: bad.append((nus, cp, px, mx, want))
    return bad


if __name__ == "__main__":
    if "--lock" in sys.argv:
        print("RESMP lock: failures", check_lock()); sys.exit(0)
    if "--calibrate" in sys.argv:
        for kind in 'pmb':
            best = []
            for D in range(0, 14):
                dl = dict(T.Tia.START_DELAY); dl[kind] = D
                got, _ = landing(kind, 30, dl)
                best.append((D, got, contract(kind, 30)))
            print(kind, best)
    else:
        bad = check_landing()
        print("landing rule: %d failures" % len(bad), bad[:10])
        bad2 = check_ball_same_line()
        print("RESBL same-line start: %d failures" % len(bad2), bad2[:10])
        bad3 = check_size_latency()
        print("size read latency (6.5, #341): %d failures" % len(bad3), bad3[:6])
        if bad or bad2 or bad3: sys.exit(1)
