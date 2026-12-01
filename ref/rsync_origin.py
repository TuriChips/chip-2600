#!/usr/bin/env python3
"""ref/rsync_origin.py (Beru, chip-2600#97): evidence for spec 4.2 "Line origin after an RSYNC write" and 6.2.

run(), nxt()/_state()/END_Q/ERR_Q and rsync_origin() are ported unchanged from turichips docs/2600/div3_sim.py
(Igris, turichips#67; the netlist reading of LD s1 and the reduced ring/counter/divider model). main() then compares that
reduced model against the independent full model ref/tia_htime.py (written from the spec text, half by half): for every write
cycle c = 0..74 (c = 75 is [check], spec 4.2) the new line origin must be at h = 6c + 12 from the old origin (CLK 3c + 6),
SHB must rise there, phi0 half-periods must all be 3 halves, and phi2 must fall on origin + 6k. Output: logs/rsync-origin.log.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tia_htime as T

def run(halves, res_at=None, res_len=2, state=(0, 0, 0, 0), res_set=None, q1_force=0):
    l1t, q1b, m2, q2 = state
    out = []
    for t in range(halves):
        clk = t & 1
        res = (t in res_set) if res_set is not None else (
            res_at is not None and res_at <= t < res_at + res_len)
        for _ in range(3):  # let the combinational paths settle
            if clk == 1:
                q1b, q2 = l1t, m2
            if res:
                q1b = q1_force
                if clk == 0:
                    q2 = 1
            if clk == 0:
                l1t, m2 = q2, int(not (q1b or q2))
        out.append(int(not (q2 or l1t)))
    return out



def nxt(q):
    """One HSync counter step, Q1..Q6 as a tuple; new Q1 = XNOR(Q5, Q6)."""
    return (int(q[4] == q[5]),) + q[:5]


def _state(count):
    q = (0,) * 6
    for _ in range(count):
        q = nxt(q)
    return q


END_Q, ERR_Q = _state(56), (1,) * 6
assert END_Q == (0, 1, 0, 1, 0, 0)  # LD label 12 octal, section 4.1



def rsync_origin(c, halves=4 * 456):
    """Return (new origin half relative to the line's origin, Phi0 falls after it
    relative to it, set of Phi0 half-period lengths from line 0 on)."""
    ring = (1, 1)                        # at h = 0 the ring is in 11 (HPHI2, origin)
    q, master, rsynd, rsynl = (0,) * 6, (0,) * 6, 0, 0
    base = 2 * 456                       # write in line 2; the END at 456 has line-locked Phi0
    strobe = {base + 6 * c + 6, base + 6 * c + 7, base + 6 * c + 8}
    res, origin = set(), None
    for h in range(halves):
        if h > 0 and h % 2 == 0:
            ring = (1 - ring[1], ring[0])
        if h in strobe:
            ring, rsynl = (0, 0), 1
        h1, h2 = ring == (0, 0), ring == (1, 1)
        if h2:
            rsynl = 0
        if h1:
            master = nxt(q)
            rsynd = int(q in (END_Q, ERR_Q) or rsynl)
        if h2:
            if rsynd:
                res.add(h)
                if origin is None and h > base + 6 * c + 6:
                    origin = h
            q = (0,) * 6 if rsynd else master
    # run() has CLK = 1 on odd halves, so shift by one half (t = h + 1).
    o = run(halves + 457, res_set={t + 1 for t in res}, state=(0, 1, 0, 1))
    falls = [t - origin - 1 for t in range(origin + 1, origin + 457) if o[t - 1] and not o[t]]
    segs, n = [], 1
    for a, b in zip(o[500:], o[501:]):
        if a == b:
            n += 1
        else:
            segs.append(n); n = 1
    return origin - base, falls, set(segs[1:])


def main():
    ok = True
    print('RSYNC written in cycle c (Phi2 fall at CLK 3c+3): div3_sim.rsync_origin vs ref/tia_htime.py')
    for c in range(76):
        org, falls, segs = rsync_origin(c)
        assert org == 6 * c + 12 and segs == {3}, (c, org, segs)
        if c == 75:
            continue
        # full model: reset, run two lines, put the strobe window in line 2 (even write phase), look at q
        n = 5 * 456
        m = T.TiaHtime()
        base = None
        outs = []
        resl = []
        for i in range(n):
            if i == 0:
                outs.append(m.step(1, 0, 0, 0, 0, 0)); resl.append(0); continue
            h = i - 1
            if base is None and outs and T.origins(outs) and len(T.origins(outs)) >= 2:
                base = T.origins(outs)[1]
            rs = int(base is not None and base + 6 * c + 6 <= i <= base + 6 * c + 8)
            outs.append(m.step(0, 0, rs, 0, 0, 0)); resl.append(m.res)
        o = T.origins(outs)
        base = o[1]
        new = [t for t in range(base + 6 * c + 7, len(resl)) if resl[t]][0]   # first RESPHI0 after the strobe
        shb = T.sig(outs, 'shb')
        ph = T.sig(outs, 'phi0')
        falls2 = [t - new for t in range(new, new + 456) if ph[t - 1] and not ph[t]]
        good = (new - base == 6 * c + 12 and shb[new] == 1
                and all(f % 6 == 0 for f in falls2) and len(falls2) >= 75)
        segs2, k, run_ = set(), 1, []
        for a, b in zip(ph[new + 20:new + 450], ph[new + 21:new + 450]):
            if a == b: k += 1
            else: run_.append(k); k = 1
        segs2 = set(run_[1:])      # the first segment of the window is partial
        good = good and segs2 <= {3}
        if not good:
            ok = False
            print(f'  c={c}: MISMATCH full model origin +{new - base} (want {6 * c + 12}) segs {segs2}')
    print('  c = 0..74: origin at +6c+12 halves, SHB rises there, phi0 half-periods 3, phi2 falls at new origin + 6k:',
          'ok in both models' if ok else 'DIFFERENCES')
    print('  c = 75: [check] spec 4.2 (RSYN vs END RESPHI0 ordering), not asserted')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
