#!/usr/bin/env python3
"""Reference model of one TIA audio channel, spec 6.10 (LD s4 reading, turichips#84 / chip-2600#108), per-tick.  Owner: Beru (chip-2600#111).

Written from the spec's boolean equations (feedback bullets and the "Timing" bullets), NOT from the RTL gate list.  The equations were
cross-checked against the gate netlist of turichips docs/2600/audio_sim.py `nets()` for all 16 AUDC codes x 512 (n, s) states: 0 differences.
It supersedes the #66 model (box Q pins shifted non-inverting): the labelled nodes are a plain shift register  s6 <- NOT P, s7 <- s6,
s8 <- s7, s9 <- s8;  the Q chain steps iff G2 = 0;  the AUDC register's upper output is the true bit.

The model is driven by the actual A-phi1 / A-phi2 LEVELS per tick (not by a line schedule): after `rst` the htime gives no A-phi1 on the first
line, and RSYNC can double or stretch a pulse.  Tick semantics (match the spec 6.10 "Timing" and the register-write rules):
  * A-phi1 high:   the AΦ1 / TΦ1 nodes are transparent, so they hold the value of the LAST tick of the pulse:
                   Y <- (v == F);  if Z: n_in, N5, qs (= G2 == 0) <- samples of n, s and AUDC as they stand on that tick.
  * A-phi2 rise:   Z <- Y;  v <- 0 if Y else v+1 (reset, not reload);  if Y: n <- n_in.            (the tick where aphi2 first reads 1)
  * A-phi2 fall:   if Z and qs: s6..s9 step, P from the sampled N5, s as it stands and AUDC on THIS tick.  (first tick with aphi2 = 0)
  * aud:           combinational, V if s9 else 0.  `pin()` gives it before the tick's edge (s9 already stepped on a fall tick).
A-phi1 and A-phi2 never both read 1 on one tick.
"""
import sys

class Channel:
    MUT = None      # planted-bug name, for harness self-checks (run_tia_audio.py --dut mutant:NAME)

    def __init__(self, mut=None):
        self.MUT = mut
        self.reset(0, 0)

    # ---- spec 5 reset state: n = s = v = 0, match latches 0, TΦ1 samples = what a TΦ1 would sample from that state ----
    def reset(self, audc, audf):
        self.n, self.s, self.v, self.y, self.z, self.a2d = [0] * 5, [0] * 4, 0, 0, 0, 0
        self.sample(audc)

    def n1_next(self, n, s, c):
        c0, c1 = c & 1, (c >> 1) & 1
        zero = int(not any(n))
        t = s[3] if (c0 == 0 and c1 == 0) else n[2]
        return int(c == 0) | (n[4] ^ t) | (zero & (c0 | c1 | int(not any(s))))

    def qen(self, n, c):
        """Q chain steps iff G2 = 0 (spec 6.10).  Mutant qclk_g2_1: the other polarity."""
        c0, c1 = c & 1, (c >> 1) & 1
        e = int(c1 == 0) | (c1 & c0 & n[4]) | (c1 & (1 - c0) & int(n[:4] == [0, 0, 0, 1]))
        return e ^ (1 if self.MUT == "qclk_g2_1" else 0)

    def p_next_s6(self, s, n5s, c):
        """s6 <- NOT P (spec 6.10 Q chain)."""
        c2, c3 = (c >> 2) & 1, (c >> 3) & 1
        if self.MUT == "audc_complement": c = c ^ 15; c2, c3 = (c >> 2) & 1, (c >> 3) & 1
        sz = int(not any(s))
        if c == 0: return 1
        k = (c3, c2)
        if k == (0, 0): return (s[2] ^ s[3]) | sz
        if k == (1, 1): return int(not s[2]) | (s[0] & int(not s[1]))
        if k == (0, 1): return 1 - s[0]
        return 1 - n5s                   # (1, 0): s6 <- n5  (n5s = N5 = NOT n5 as sampled)

    def sample(self, c):
        self.n_in = [self.n1_next(self.n, self.s, c)] + self.n[:4]
        self.n5s = 1 - self.n[4]       # N5 = NOT n5
        self.qs = self.qen(self.n, c)

    def shift(self, c):
        """New s6..s9 for a Q step now."""
        if self.MUT == "noninv_chain":    # the #66 reading: box Q pins shifted non-inverting
            t = [1 - self.s[0], self.s[1], 1 - self.s[2], self.s[3]]
            s6 = self.p_next_s6(self.s, self.n5s, c)
            t2 = [1 - s6, t[0], t[1], t[2]]
            return [1 - t2[0], t2[1], 1 - t2[2], t2[3]]
        return [self.p_next_s6(self.s, self.n5s, c)] + self.s[:3]

    def pin(self, a2, audv, audc):
        """aud before this tick's clock edge (inputs applied, registers not yet updated)."""
        fall = (not a2) and self.a2d
        s9 = self.shift(audc)[3] if (fall and self.z and self.qs) else self.s[3]
        if self.MUT == "aud_registered": s9 = self.s[3]
        return audv if s9 else 0

    def step(self, rst, a1, a2, audc, audf, audv):
        """One tick.  Returns aud after the edge."""
        if rst:
            self.reset(0, 0)       # spec 5: every write register is 0 at reset, so the TΦ1 samples are those of AUDC = 0
        else:
            rise = a2 and not self.a2d
            fall = (not a2) and self.a2d
            m = self.MUT
            if m == "a1_first_tick" and a1 and self.a1d: a1 = 0      # samples taken on the FIRST tick of AΦ1 only
            # every action of a tick reads the state from BEFORE the tick (an A-phi1 can start on the tick A-phi2 falls)
            old = (self.y, self.z, self.qs, self.n5s, list(self.n), list(self.s), self.v)
            ystate, z0, qs0 = old[0], old[1], old[2]
            if fall and z0 and qs0:
                self.s = self.shift(audc)             # P: sampled N5 and qs, s and AUDC as they stand
            if a1:
                self.y = int(self.v == audf)
                if z0 or m == "z_ignored":
                    n, s = old[4], old[5]
                    self.n_in = [self.n1_next(n, s, audc)] + n[:4]
                    self.n5s = 1 - n[4]
                    self.qs = self.qen(n, audc)
            if rise:
                self.z = ystate
                self.v = (audf if m == "reload" else 0) if ystate else (self.v + 1) & 31
                if ystate: self.n = list(self.n_in)
            self.a2d = int(bool(a2))
        self.a1d = int(bool(a1))
        return self.audv_out(audv)

    def audv_out(self, audv):
        return audv if self.s[3] else 0

# ----------------------------------------------------------------------------------------------------------------------------------
# Self-check against SPG p.43 (mode names).  Free-running noise clock (one step = one divider match), all 512 start states.
PERIOD = {0: 1, 1: 15, 2: 465, 3: 465, 4: 2, 5: 2, 6: 31, 7: 31, 8: 511, 9: 31, 10: 31, 11: 1, 12: 6, 13: 6, 14: 93, 15: 93}
ONES = {0: 1, 1: 8, 8: 256, 9: 16, 11: 1}

def spg_closure():
    ch = Channel(); bad = 0
    for c in range(16):
        pers = set()
        for x in range(512):
            ch.n = [(x >> i) & 1 for i in range(5)]; ch.s = [(x >> (5 + i)) & 1 for i in range(4)]
            seq = []
            for _ in range(2000):
                ch.sample(c)
                seq.append(ch.s[3]); ch.n = list(ch.n_in)
                if ch.qs: ch.s = ch.shift(c)
            tail = seq[1000:]
            p = next(q for q in range(1, 1001) if all(tail[i] == tail[i + q] for i in range(1000 - q)) )
            pers.add((p, sum(tail[:p])))
        ok = all(p == PERIOD[c] for p, _ in pers) and (c not in ONES or all(o == ONES[c] for _, o in pers))
        print(f"AUDC {c:2d}: periods/ones {sorted(pers)} {'OK' if ok else 'FAIL'} (want period {PERIOD[c]})")
        bad += not ok
    return bad

if __name__ == "__main__":
    sys.exit(1 if spg_closure() else 0)
