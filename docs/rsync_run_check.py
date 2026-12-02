#!/usr/bin/env python3
"""Check of the spec 4.2 rule for RSYNC written in consecutive CPU cycles (chip-2600#197).

Case: a run of RSYNC writes in cycles c, c+1, ..., c+n-1 (INC/DEC/ASL/LSR/ROL/ROR $03 write twice in a row, n = 2, the only
software-reachable case; pushes write descending addresses, so at most one hits RSYNC. n = 3 is a model generalisation). Write k's strobe window is halves 6(c+k)+6..+8
(spec 4.2 C3). A single write's origin HPHI2 is at half 6c+12 (CLK 3c+6) and that is exactly the first half of the
next write's window: the same CLK edge that would step the HPHI ring into HPHI2 also raises the next RSYN, which forces
the ring to 00. This is the ring-step race already ruled in 4.2 ("the model lets RSYN win").

Two runs of the reduced model of ref/rsync_origin.py (ported from turichips docs/2600/div3_sim.py, turichips#67):
  * RSYN wins (the 4.2 convention): only the LAST write makes an origin, at half 6(c+n-1)+12. No HPHI2 occurs from
    the first write's window to that origin, so the HSync counter is frozen and SHB does not rise at 6c+12.
  * ring wins (the [check] alternative): a runt HPHI2 at each earlier write's origin also resets the counter.
Then the full model ref/tia_htime.py (Beru, written from the spec text) is checked against the RSYN-wins result.
Output: docs/rsync_run_check.log. Exit 0 iff every asserted case matches.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ref'))
import rsync_origin as R
import tia_htime as T


def reduced(cs, rsyn_wins=True, halves=4 * 456):
    """Reduced ring/counter model with strobes for every write cycle in cs (line-relative, write in line 2).
    Returns the halves (relative to line 2's origin) where the counter reset fires after the first strobe."""
    ring, q, master, rsynd, rsynl = (1, 1), (0,) * 6, (0,) * 6, 0, 0
    base = 2 * 456
    strobe = set()
    for c in cs:
        strobe |= {base + 6 * c + 6, base + 6 * c + 7, base + 6 * c + 8}
    res = []
    for h in range(halves):
        if h > 0 and h % 2 == 0:
            ring = (1 - ring[1], ring[0])
        if h in strobe:
            if not rsyn_wins and (h - 1) not in strobe and ring == (1, 1):
                # the ring settles into HPHI2 first: a runt HPHI2 completes its transfer
                if rsynd:
                    res.append(h)
                q = (0,) * 6 if rsynd else master
            ring, rsynl = (0, 0), 1
        h1, h2 = ring == (0, 0), ring == (1, 1)
        if h2:
            rsynl = 0
        if h1:
            master = R.nxt(q)
            rsynd = int(q in (R.END_Q, R.ERR_Q) or rsynl)
        if h2:
            if rsynd:
                res.append(h)
            q = (0,) * 6 if rsynd else master
    first = base + 6 * cs[0] + 6
    return [r - base for r in res if r > first]


def full(cs):
    """ref/tia_htime.py with the strobes in line 2; returns the halves (rel. to line 2's origin) after the first strobe
    where RESPHI0 fires (the counter reset; SHB is already high for c <= 11, so its rise is not used)."""
    n = 5 * 456
    m = T.TiaHtime()
    outs = [m.step(1, 0, 0, 0, 0, 0)]
    resl = [0]
    base = None
    for i in range(1, n):
        if base is None:
            o = T.origins(outs)
            if len(o) >= 2:
                base = o[1]
        rs = int(base is not None and any(base + 6 * c + 6 <= i <= base + 6 * c + 8 for c in cs))
        outs.append(m.step(0, 0, rs, 0, 0, 0))
        resl.append(m.res)
    first = base + 6 * cs[0] + 6
    shb = T.sig(outs, 'shb')
    r = [t - base for t in range(first + 1, n) if resl[t]]
    assert all(shb[t + base] for t in r[:1]), 'SHB not high at the new origin'
    return r


def main():
    ok = True
    print('RSYNC written in consecutive cycles c..c+n-1 (spec 4.2, chip-2600#197); halves from the line origin')
    for n in (1, 2, 3):
        bad = []
        for c in range(0, 76 - n):          # the last write must be at c+n-1 <= 74 (c = 75 is [check], 4.2)
            cs = list(range(c, c + n))
            want = 6 * (c + n - 1) + 12
            a = reduced(cs, True)
            w = reduced(cs, False)
            f = full(cs)
            if a[:1] != [want]:
                bad.append((c, 'reduced RSYN-wins', a[:2]))
            if w[:n] != [6 * (c + k) + 12 for k in range(n)]:
                bad.append((c, 'reduced ring-wins', w[:n]))
            if f[:1] != [want]:
                bad.append((c, 'full tia_htime', f[:2]))
            if c in (0, 49, 76 - n - 1):
                print(f'  n={n} c={c:2d}: RSYN wins -> origin {a[0]} (want {want}); ring wins -> resets {w[:n]};'
                      f' ref/tia_htime.py RESPHI0 {f[0]}')
        print(f'  n={n}: c = 0..{75 - n}:', 'ok' if not bad else f'{len(bad)} DIFFERENCES {bad[:4]}')
        ok = ok and not bad
    print('  runs whose last write is at c = 75: [check] spec 4.2, not asserted')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
