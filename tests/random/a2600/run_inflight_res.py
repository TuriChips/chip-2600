#!/usr/bin/env python3
"""tests/random/a2600/run_inflight_res.py (Beru, chip-2600#229, from the #228 review): TIA-level, rtl `tia` vs ref/tia.py, two sweeps.
Same harness as run_res_landing.py (CPU cycle n -> write; COLUP0=$0E, COLUBK=0, CTRLPF=0, Phi2 = Phi0).

  A  (--part a): spec 6.5 "RES vs what is already in flight": a RESP0 in the visible region while the post-rst blank-arm start of P0 (1x: pixel 3,
     stretched 101/111: pixel 4) is in the pipeline.  Strobe at line 1, c = 20..30, NUSIZ0 = 0, 5, 7, GRP0 = $FF.  The scan takes the advance of the strobe's own
     colour clock s, s+1 and s+2 (no hold, spec 6.5 per #242/#244); a start due at p with s < p <= L draws at L = s+5 (post-rst start at 3: c = 23 -> 6), later is dropped;
     no pixel at a column <= s changes.  Compared per pixel of line 1.  (#244: the old rule lost s+1/s+2; RTL until #252 still holds a running player 2 clocks: A 16/33 differ.)
  F  (--part f, #257 review): a read-modify-write on RESxx (INC RESP0: two writes in consecutive CPU cycles, strobes at s and s + 3) while a start is
     in flight.  The second strobe is a strobe of its own: a start the first one re-phased to L1 is still in flight for it (s + 3 < L1 <= L2), so it draws at
     L2 = (s + 3) + 5 (P) / + 4 (M, BL), the same pixels as the second strobe alone.  P0/M0 NUSIZ 0 and 1, BL; RES on line 1 at c0, pair on line 2 at c1, c1 + 1.
  G  (--part g, #354): RESMP release whose window opens in the lock's 2nd clock: M0 lands at P0 + 3/5/9 (one early), see part_g.
  H  (--part h, #370): the RESMP lock's reset is a RES for the in-flight rules (spec 6.5 "RESMP is a level gate"): a release whose window opens just after the lock
     while the lock line's missile start (due at n + 2) is in flight re-phases that start to L = n + 4 (2 pixels later on that line only), see part_h.
  I  (--part i, #381): RESMP release in n + 1 = the first HBLANK clock (lock at pixel 159), see part_i.
  J  (--part j, #398, from the #395 review): part I with the start in flight swept over the due column, see part_j.
  K  (--part k, #383, wider sweep from the #376 comment): RESMPx held since line 1, released on line 3 within -9..+10 colour clocks of the lock window, M0 and M1 x NUSIZ 0/5/7 x P at every pixel, see part_k.
  L  (--part l, #403, from the #402 review): RESMP release at the line wrap, P0's RESP0 at line 1 c1 = 72..75, release at (3,18..33), see part_l.  in the default parts since #415 (RTL fixed by #409, 0 differences).
  M  (--part m, #410): a re-phased start whose L is the first advance of a merged pair (late HMOVE at (4,21/22)); in the default parts since #464 (spec 6.5 "A pair merged in the window's last clock" ruled in #413, ref/tia.py counts the pair's 2nd advance, 0 differences).
  N  (--part n, #483, bug #482): RESMP relock 0 -> 1 in the lock's n / n + 1 around the line end, see part_n; in the default parts since #486 (RTL fixed by #485, 0 differences).
  O  (--part o, #483): late HMOVE pulses around a release in n + 1, see part_o.
  P  (--part p, #486, from the #485 review): RESMP relock in n + 1 of a lock wholly in HBLANK (P0 carried by HMOVE), see part_p.
  python3 tests/random/a2600/run_inflight_res.py [--part a|b|c|d|e|f|g|h|i|j|k|l|m|n|o|p] [--rtl-dir DIR] [--model-only]
"""
import sys, os, argparse
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import tia as T, run_tia as R


def run(w, lines):
    t = T.Tia(); stim = []; outs = []; prev = 0; n = 0; op = None
    for k in range(456 * lines):
        phi = outs[-1][0] if outs else 0
        if phi == 1 and prev == 0:
            n += 1; op = (1, 0) + w[n] if n in w else None
        prev = phi
        sel, rw, a, d = (op[0], op[1], op[2], op[3]) if (phi and op) else (0, 1, 0x3F, 0xFF)
        o = t.step(int(k == 0), sel, rw, a, d, 0x3F)
        stim.append((int(k == 0), sel, rw, a, d, 0x3F)); outs.append((o['phi0'], o['blk'], o['lum']))
    return stim, outs


def line_start(mod, L):
    return [k for k in range(L * 456, (L + 1) * 456) if mod[k - 1][1] == 1 and mod[k][1] == 0][0]


def px(rows, F, rtl):
    return [int(bool(rows[F + 2 * x][6 if rtl else 2])) for x in range(160)]


def part_a(vvp):
    bad = n = 0
    for nz in (0, 5, 7):
        for c in range(20, 31):
            w = {1: (0x06, 0x0E), 2: (0x09, 0), 3: (0x04, nz), 4: (0x0A, 0), 5: (0x1B, 0xFF), 76 + c: (0x10, 0)}
            stim, mod = run(w, 3)
            F = line_start(mod, 1); m = px(mod, F, 0); n += 1
            if vvp:
                r = px(R.sim(vvp, stim, "ia"), F, 1)
                if r != m:
                    bad += 1; f = lambda v: "".join(".#"[b] for b in v[:48])
                    print("A DIFF nusiz=%d c=%d\n  model %s\n  rtl   %s" % (nz, c, f(m), f(r)))
    print("part A: %d cases, %d differences" % (n, bad)); return bad


def part_b(vvp):
    bad = n = 0
    for grp in (0xFF, 0):
        for c2 in list(range(-6, 71)):
            w = {1: (0x06, 0x0E), 2: (0x09, 0), 3: (0x04, 0x30), 4: (0x0A, 0), 5: (0x1B, grp), 6: (0x1D, 0x02), 7: (0x28, 0x02), 150: (0x10, 0), 228 + c2: (0x28, 0)}
            stim, mod = run(w, 8); n += 1
            if vvp:
                rtl = R.sim(vvp, stim, "ib")
                for L in range(2, 8):
                    F = line_start(mod, L)
                    if px(mod, F, 0) != px(rtl, F, 1):
                        bad += 1; print("B DIFF grp=%02x release=228%+d line %d" % (grp, c2, L)); break
    print("part B: %d cases, %d with a difference" % (n, bad)); return bad


def part_c(vvp):
    bad = n = 0
    def case(tag, w):
        nonlocal bad, n
        stim, mod = run(w, 8); n += 1
        if vvp:
            rtl = R.sim(vvp, stim, "ic")
            for L in range(2, 8):
                F = line_start(mod, L)
                if px(mod, F, 0) != px(rtl, F, 1):
                    bad += 1; print("C DIFF %s line %d" % (tag, L)); break
    base = {1: (0x06, 0x0E), 2: (0x09, 0), 4: (0x0A, 0), 5: (0x1B, 0), 6: (0x1D, 0x02), 7: (0x28, 0x02), 228 + 40: (0x28, 0)}
    for nz in (0x00, 0x01, 0x03, 0x05, 0x07, 0x30, 0x35, 0x37):
        for rn in range(134, 153):
            case("C1 nusiz=%02x resp0@%d" % (nz, rn), {**base, 3: (0x04, nz), rn: (0x10, 0)})
    for rn in range(147, 152):
        for hm in range(16):
            for hc in (76 + 73, 76 + 74, 76 + 75, 152, 153):
                if hc == rn: continue
                case("C2 resp0@%d hmp0=%X hmove@%d" % (rn, hm, hc), {**base, 3: (0x04, 0), 20: (0x20, hm << 4), rn: (0x10, 0), hc: (0x2A, 0)})
    print("part C: %d cases, %d with a difference" % (n, bad)); return bad


def part_d(vvp):
    bad = n = 0
    base = {1: (0x06, 0x0E), 2: (0x09, 0), 4: (0x0A, 0), 5: (0x1B, 0), 6: (0x1D, 0x02), 7: (0x28, 0x02), 152 + 45: (0x28, 0)}
    for nf in (0, 3, 5, 6, 7):
        for nt in (0, 1, 3, 5, 6, 7):
            if nf <= nt: continue
            for c in range(20, 36):
                w = {**base, 3: (0x04, nf), 152 + c: (0x04, nt)}
                stim, mod = run(w, 8); n += 1
                if vvp:
                    rtl = R.sim(vvp, stim, "id")
                    for L in range(3, 8):
                        F = line_start(mod, L)
                        if px(mod, F, 0) != px(rtl, F, 1):
                            bad += 1; print("D DIFF nusiz %d->%d @line2 c=%d line %d" % (nf, nt, c, L)); break
    print("part D: %d cases, %d with a difference" % (n, bad)); return bad


def part_e(vvp):
    bad = n = 0
    for nz in (0, 5, 7):
        for hp in range(16):
            for hc in range(36, 50):
                w = {1: (0x06, 0x0E), 2: (0x09, 0), 3: (0x04, nz), 4: (0x0A, 0), 5: (0x1B, 0), 6: (0x1D, 0x02), 7: (0x28, 0x02),
                     20: (0x20, hp << 4), 21: (0x22, 0x80), 40: (0x10, 0), 152 + hc: (0x2A, 0), 152 + 70: (0x28, 0)}
                stim, mod = run(w, 8); n += 1
                if vvp:
                    rtl = R.sim(vvp, stim, "ie")
                    for L in range(3, 8):
                        F = line_start(mod, L)
                        if px(mod, F, 0) != px(rtl, F, 1):
                            bad += 1; print("E DIFF nusiz %d hmp0=%X hmove@line2 c=%d line %d" % (nz, hp, hc, L)); break
    print("part E: %d cases, %d with a difference" % (n, bad)); return bad


def part_f(vvp):
    bad = n = 0
    objs = (("P0", 0x10, (0x1B, 0xFF), 0x04), ("M0", 0x12, (0x1D, 0x02), 0x04), ("BL", 0x14, (0x1F, 0x02), None))
    for name, ra, en, nza in objs:
        for nz in ((0, 1) if nza else (0,)):
            for c0 in (30, 45, 60):
                for c1 in range(c0 - 3, c0 + 4):
                    w = {1: (0x06, 0x0E), 2: (0x08, 0x0E), 3: (0x09, 0), 4: (0x0A, 0), 5: en, 76 + c0: (ra, 0), 152 + c1: (ra, 0), 152 + c1 + 1: (ra, 0)}
                    if nza: w[6] = (nza, nz)
                    stim, mod = run(w, 4); n += 1
                    if vvp:
                        rtl = R.sim(vvp, stim, "if")
                        for L in (2, 3):
                            F = line_start(mod, L); a, b = px(mod, F, 0), px(rtl, F, 1)
                            if a != b:
                                bad += 1; g = lambda v: [x for x in range(160) if v[x]][:16]
                                print("F DIFF %s nusiz %d c0=%d c1=%d line %d model %s rtl %s" % (name, nz, c0, c1, L, g(a), g(b))); break
    print("part F: %d cases, %d with a difference" % (n, bad)); return bad


def part_g(vvp):
    """G (#354, spec 6.5 "RESMP is a level gate"): the release's window opens in the lock's 2nd clock n + 1 (RESMPx = 1 in n only): the reset is asserted in n only and
    the advance of n + 1 is kept, so M0 lands one pixel BEFORE the contract: P0's first pixel + 3 / 5 / 9 (NUSIZ0 = 0 / 5 / 7, window at s - P0 = 6 / 8 / 12), not
    + 4 / 6 / 10.  Every other release phase keeps the contract (checked on the model, absolute; rtl compared per pixel).  P0 is shifted by HMP0 = 0 / $F0 / $E0 + HMOVE
    so that the window reaches the 2nd clock at every size.  The lock is held since line 1; release on line 3; M0 (GRP0 = 0) read on line 4."""
    bad = n = hit = 0
    first = lambda v: next((x for x in range(160) if v[x]), None)
    for nz, c4, wo in ((0, 4, 6), (5, 6, 8), (7, 10, 12)):
        for hm in (0, 0xF0, 0xE0):
            base = {1: (0x06, 0x0E), 2: (0x09, 0), 3: (0x04, nz), 4: (0x0A, 0), 6: (0x1D, 0x02), 7: (0x28, 0x02), 137: (0x10, 0), 140: (0x20, hm), 156: (0x2A, 0)}
            stim, mod = run({**base, 5: (0x1B, 0xFF), 6: (0x1D, 0)}, 6)
            P = first(px(mod, line_start(mod, 4), 0))
            for c2 in range(56, 71):
                stim, mod = run({**base, 5: (0x1B, 0), 228 + c2: (0x28, 0)}, 6); n += 1
                F = line_start(mod, 4); m = px(mod, F, 0); off = first(m) - P
                want = c4 - 1 if 3 * c2 - 65 - P == wo else c4
                hit += want != c4
                if off != want:
                    bad += 1; print("G DIFF model nusiz=%d hmp0=%02X release c=%d: M0 at P0%+d, ruling %+d" % (nz, hm, c2, off, want)); continue
                if vvp:
                    r = px(R.sim(vvp, stim, "ig"), F, 1)
                    if r != m:
                        bad += 1; print("G DIFF rtl nusiz=%d hmp0=%02X release c=%d: M0 at P0%+d (rtl), model %+d" % (nz, hm, c2, first(r) - P, off))
    print("part G: %d cases (%d on the early-landing window), %d with a difference" % (n, hit, bad)); return bad


def part_h(vvp):
    """H (#370): M0 locked on every line (RESMP0 = 2), released by a write whose window opens just after the lock (line 4, c = 24..26) with the lock line's start in
    flight.  The lock's reset is the RES strobe of "RES vs what is already in flight": the start due at n + 2 draws at L = n + 4.  Reproducer from the issue:
    COLUBK 0, COLUP0 $FE, NUSIZ0 = w, ENAM0 2, RESMP0 2, HMOVE (1, 3), RESM0 (1, 30), RESMP0 = 0 at (4, c).  Compared per pixel of lines 4 and 5 (rtl vs model);
    the model must show the late draw (line 4 later than line 5 for c = 24) at every size."""
    bad = n = late = 0
    first = lambda v: next((x for x in range(160) if v[x]), None)
    for nzw, wd in ((0x00, 1), (0x10, 2), (0x20, 4), (0x30, 8)):
        for c in range(23, 27):
            w = {1: (0x09, 0), 2: (0x06, 0xFE), 3: (0x04, nzw), 4: (0x1D, 2), 5: (0x28, 2), 76 + 3: (0x2A, 0), 76 + 30: (0x12, 0), 304 + c: (0x28, 0)}
            stim, mod = run(w, 6); n += 1
            F4, F5 = line_start(mod, 4), line_start(mod, 5); m4, m5 = px(mod, F4, 0), px(mod, F5, 0)
            late += first(m4) != first(m5)
            if vvp:
                r = R.sim(vvp, stim, "ih")
                for F, m, ln in ((F4, m4, 4), (F5, m5, 5)):
                    rr = px(r, F, 1)
                    if rr != m:
                        bad += 1; f = lambda v: "".join(".#"[b] for b in v[:24])
                        print("H DIFF width=%d c=%d line %d\n  model %s\n  rtl   %s" % (wd, c, ln, f(m), f(rr)))
    print("part H: %d cases (%d with the late start on line 4), %d differences" % (n, late, bad)); return bad


def part_i(vvp):
    """I (#381, from the #379 review): RESMP release in n + 1 when n + 1 is the first HBLANK clock (the lock's n is the last visible clock, pixel 159).  There is
    no advance in n + 1 to lose, so spec 6.5 "RESMP is a level gate" lands M0 as a lock in both clocks.  P0 is moved by RESP0 (line 1, c1 = 66..75) x HMP0 0/$F0/$E0
    + HMOVE (2, 4); NUSIZ0 0/5/7; ENAM0 2, RESMP0 = 2 held from line 1 (1, 10); release at every c on line 3 and at (4, 0..2).  Reproducer: COLUP0 $0E, COLUBK 0,
    NUSIZ0 0, CTRLPF 0, ENAM0 2, RESP0 (1,73), HMP0 $F0 (1,64), HMOVE (2,4), RESMP0 = 2 (3,50), RESMP0 = 0 (4,0).  Lines 4-6 compared per pixel, rtl vs model."""
    bad = n = 0
    rel = [3 * 76 + c for c in range(76)] + [4 * 76 + c for c in range(3)]
    for nz in (0, 5, 7):
        for hm in (0, 0xF0, 0xE0):
            for c1 in range(66, 76):
                for rn in rel:
                    w = {1: (0x06, 0x0E), 2: (0x09, 0), 3: (0x04, nz), 4: (0x0A, 0), 6: (0x1D, 0x02), 10: (0x28, 2), 76 + 64: (0x20, hm), 76 + c1: (0x10, 0), 152 + 4: (0x2A, 0)}
                    w[rn] = (0x28, 0)
                    stim, mod = run(w, 7); n += 1
                    if vvp:
                        r = R.sim(vvp, stim, "ii")
                        for L in (4, 5, 6):
                            F = line_start(mod, L); m = px(mod, F, 0); rr = px(r, F, 1)
                            if rr != m:
                                bad += 1; f = lambda v: "".join(".#"[b] for b in v[:8]) + "..." + "".join(".#"[b] for b in v[-8:])
                                print("I DIFF nusiz=%d hmp0=%02X resp0 c=%d release at cycle %d line %d\n  model %s\n  rtl   %s" % (nz, hm, c1, rn, L, f(m), f(rr)))
    print("part I: %d cases, %d line differences" % (n, bad)); return bad


def part_j(vvp):
    """J (#398, from the #395 review; spec 6.5 "A start in flight across the lock"): part I's stimulus with M0's start in flight due at pixel d of line 4, d = 158..4.
    HMP0 = 0 at (2,30), HMM0 = h at (2,32), HMOVE at (3,4): the extra HMOVE moves only M0, so its start (due 0 with h = 0) is due at d = -h.  Both line-end lock families
    (HMP0 0 -> lock 158/159, HMP0 $F0 -> lock 159 + the first HBLANK clock, n = 158 / 159); release at (4,0..2); NUSIZ0 0/5/7.  The rule (model checked absolute
    for the first column pixel, rtl per pixel on lines 4-6): a start due at p <= n stays put (masked by the gate), n < p <= 2 draws at pixel 2, p > 2 is dropped
    (nothing of M0 on line 4 before the P0-relative landing)."""
    bad = n = 0
    for nz in (0, 5, 7):
        for hm, nl in ((0, 158), (0xF0, 159)):
            for d in (158, 159, 0, 1, 2, 3, 4):
                h = (-(d - 160 if d > 100 else d)) & 15
                for rn in (4 * 76, 4 * 76 + 1, 4 * 76 + 2):
                    w = {1: (0x06, 0x0E), 2: (0x09, 0), 3: (0x04, nz), 4: (0x0A, 0), 6: (0x1D, 0x02), 10: (0x28, 2), 76 + 64: (0x20, hm), 76 + 73: (0x10, 0),
                         152 + 4: (0x2A, 0), 152 + 30: (0x20, 0), 152 + 32: (0x22, h << 4), 228 + 4: (0x2A, 0), rn: (0x28, 0)}
                    stim, mod = run(w, 7); n += 1
                    F4 = line_start(mod, 4); m4 = px(mod, F4, 0)
                    first = next((x for x in range(160) if m4[x]), None)
                    if vvp:
                        r = R.sim(vvp, stim, "ij")
                        for L in (4, 5, 6):
                            F = line_start(mod, L); m = px(mod, F, 0); rr = px(r, F, 1)
                            if rr != m:
                                bad += 1; f = lambda v: "".join(".#"[b] for b in v[:8]) + "..." + "".join(".#"[b] for b in v[-8:])
                                print("J DIFF nusiz=%d lock %d/%d due %d release (4,%d) line %d\n  model %s\n  rtl   %s" % (nz, nl, nl + 1, d, rn - 304, L, f(m), f(rr)))
                    if nz == 0:
                        want = 2 if (d - 160 if d > 100 else d) <= 2 and (d > nl or d <= 2) and not (hm and d in (158, 159)) else None
                        if first != want:
                            bad += 1; print("J DIFF model nusiz=0 lock %d due %d release (4,%d): M0 first pixel %s, rule %s" % (nl, d, rn - 304, first, want))
    print("part J: %d cases, %d line differences" % (n, bad)); return bad


def part_l(vvp):
    """L (#403, from the #402 review; scratch: sweep_resmp_release_376.py 0 5 7): M0 locked from line 2 (RESMP0 = 2 at (0,5)), P0 placed by a RESP0 at line 1 c1 = 72..75
    (so its start comes through the line wrap), HMP0 in 0/$F0/$E0/$70 with HMOVE at (2,4), RESMP0 = 0 at (3,c), c = 18..33.  Compared per pixel on line 3 (the release
    line) between the model and the rtl.  NUSIZ0 0/5/7.  On main ae84a53: 11 line differences, all with P0 at the wrap (c1 = 74/75) and the release at (3,24..28)."""
    bad = n = 0
    for nz in (0, 5, 7):
        for hm in (0, 0xF0, 0xE0, 0x70):
            for c1 in range(72, 76):
                for c in range(18, 34):
                    w = {1: (0x06, 0xFE), 2: (0x09, 0), 3: (0x04, nz), 4: (0x1D, 2), 76 + c1: (0x10, 0), 76 + 20: (0x20, hm), 152 + 4: (0x2A, 0), 5: (0x28, 2), 228 + c: (0x28, 0)}
                    stim, mod = run(w, 5); n += 1
                    if vvp:
                        r = R.sim(vvp, stim, "il")
                        F = line_start(mod, 3); m = px(mod, F, 0); rr = px(r, F, 1)
                        if rr != m:
                            bad += 1
                            print("L DIFF nusiz=%d HMP0=%02X RESP0 (1,%d) release (3,%d): model %s rtl %s" % (nz, hm, c1, c, [x for x in range(160) if m[x]], [x for x in range(160) if rr[x]]))
    print("part L: %d cases, %d line differences" % (n, bad)); return bad


def part_m(vvp):
    """M (#410, from the #409 review): a start re-phased to L (RESMP lock, and a plain RESM0 strobe) where L's advance is the FIRST of a merged pair (a late HMOVE at
    (4,21)/(4,22) puts visible 2,0,1,1 pulses on the line).  The model takes the pair's second advance after the start (k = 0 -> 1: a width-1 missile is swallowed, as
    for any start at residue 2, MVT hmove-stuck-widths); the rtl leaves k = 0.  Ruled in #413 (the rtl is right): in the default parts since #464.
    Lock: COLUBK 0, COLUP0 $FE, NUSIZ0 w, ENAM0 2, RESMP0 2 at (0,5), HMOVE (1,3), RESM0 (1,30), HMM0 h at (1,40), HMOVE (4,h2), RESMP0 = 0 at (4,c): w 0/$10/$30,
    h $70/$10/$F0/$80, c 22..27, h2 c-4..c+1 (432 cases, 24 line differences on main 028e1ac).  Strobe: the same with RESM0 at (4,c), c 18..33, h2 21/22."""
    bad = n = 0
    def cmp1(w, tag):
        nonlocal bad, n
        stim, mod = run(w, 6); n += 1
        if vvp:
            r = R.sim(vvp, stim, "im")
            F = line_start(mod, 4); m = px(mod, F, 0); rr = px(r, F, 1)
            if rr != m:
                bad += 1; print("M DIFF %s: model %s rtl %s" % (tag, [x for x in range(160) if m[x]], [x for x in range(160) if rr[x]]))
    for nz in (0x00, 0x10, 0x30):
        for hm in (0x70, 0x10, 0xF0, 0x80):
            for c in range(22, 28):
                for h2 in range(c - 4, c + 2):
                    w = {1: (0x09, 0), 2: (0x06, 0xFE), 3: (0x04, nz), 4: (0x1D, 2), 5: (0x28, 2), 76 + 3: (0x2A, 0), 76 + 30: (0x12, 0), 76 + 40: (0x22, hm), 304 + c: (0x28, 0), 304 + h2: (0x2A, 0)}
                    cmp1(w, "lock NUSIZ0=%02X HMM0=%02X release (4,%d) HMOVE (4,%d)" % (nz, hm, c, h2))
    for hm in (0x70, 0x10):
        for h2 in (21, 22):
            for c in range(18, 34):
                if c == h2: continue
                w = {1: (0x09, 0), 2: (0x06, 0xFE), 3: (0x04, 0), 4: (0x1D, 2), 76 + 3: (0x2A, 0), 76 + 30: (0x12, 0), 76 + 40: (0x22, hm), 304 + c: (0x12, 0), 304 + h2: (0x2A, 0)}
                cmp1(w, "strobe HMM0=%02X RESM0 (4,%d) HMOVE (4,%d)" % (hm, c, h2))
    print("part M: %d cases, %d line differences" % (n, bad)); return bad


def part_n(vvp):
    """N (#483, from the #481 review; bug #482): RESMP0 released at (3,60) and locked again (0 -> 1) in the lock's n / n + 1 around the line end, (3,74), (3,75), (4,0..2),
    released for good at (5,20).  Spec 6.5 "RESMP is a level gate": a lock in n + 1 (the first HBLANK clock) locks the missile on that line.  P0 by RESP0 (1,66..75) x
    HMP0 0/$F0/$E0 + HMOVE (2,4), NUSIZ0 0/5/7, ENAM0 2.  Lines 4-6 per pixel, rtl vs model (450 cases).  On main 309da62: 3 differences (line 5, relock at (4,0), lock at 159:
    nz 0 HMP0 $F0 c 73; nz 5 $F0 c 72; nz 7 $00 c 71), #482.  Not in the default parts until #482 is fixed (then add it, as for L and M)."""
    bad = n = 0
    for nz in (0, 5, 7):
        for hm in (0, 0xF0, 0xE0):
            for c1 in range(66, 76):
                for rl in (3 * 76 + 74, 3 * 76 + 75, 4 * 76, 4 * 76 + 1, 4 * 76 + 2):
                    w = {1: (0x06, 0x0E), 2: (0x09, 0), 3: (0x04, nz), 4: (0x0A, 0), 6: (0x1D, 0x02), 10: (0x28, 2), 76 + 64: (0x20, hm), 76 + c1: (0x10, 0), 152 + 4: (0x2A, 0),
                         3 * 76 + 60: (0x28, 0), rl: (0x28, 2), 5 * 76 + 20: (0x28, 0)}
                    stim, mod = run(w, 7); n += 1
                    if vvp:
                        r = R.sim(vvp, stim, "in")
                        for L in (4, 5, 6):
                            F = line_start(mod, L); m = px(mod, F, 0); rr = px(r, F, 1)
                            if rr != m:
                                bad += 1
                                print("N DIFF nusiz=%d HMP0=%02X RESP0 (1,%d) relock cycle %d line %d: model %s rtl %s" % (nz, hm, c1, rl, L, [x for x in range(160) if m[x]], [x for x in range(160) if rr[x]]))
    print("part N: %d cases, %d line differences" % (n, bad)); return bad


def part_o(vvp):
    """O (#483, from the #481 review): late HMOVE pulses around a release in n + 1.  RESMP0 = 2 held from line 1, P0 by RESP0 (1,70..75) x HMP0 0/$F0 + HMOVE (2,4),
    HMM0 = 0/$70/$F0/$80 at (3,40), a second HMOVE at (3,73..75) or (4,0), release at (3,75) or (4,0..2) (not the HMOVE's own cycle).  Lines 4-6 per pixel (672 cases, 0 differences on #481)."""
    bad = n = 0
    for hm in (0, 0xF0):
        for c1 in range(70, 76):
            for hmm in (0x00, 0x70, 0xF0, 0x80):
                for h2 in (3 * 76 + 73, 3 * 76 + 74, 3 * 76 + 75, 4 * 76):
                    for rn in (3 * 76 + 75, 4 * 76, 4 * 76 + 1, 4 * 76 + 2):
                        if rn == h2: continue
                        w = {1: (0x06, 0x0E), 2: (0x09, 0), 3: (0x04, 0), 4: (0x0A, 0), 6: (0x1D, 0x02), 10: (0x28, 2), 76 + 64: (0x20, hm), 76 + c1: (0x10, 0), 152 + 4: (0x2A, 0),
                             228 + 40: (0x22, hmm), h2: (0x2A, 0), rn: (0x28, 0)}
                        stim, mod = run(w, 7); n += 1
                        if vvp:
                            r = R.sim(vvp, stim, "io")
                            for L in (4, 5, 6):
                                F = line_start(mod, L); m = px(mod, F, 0); rr = px(r, F, 1)
                                if rr != m:
                                    bad += 1
                                    print("O DIFF HMP0=%02X RESP0 (1,%d) HMM0=%02X HMOVE cycle %d release cycle %d line %d: model %s rtl %s" % (hm, c1, hmm, h2, rn, L, [x for x in range(160) if m[x]], [x for x in range(160) if rr[x]]))
    print("part O: %d cases, %d line differences" % (n, bad)); return bad


def part_p(vvp):
    """P (#486, from the #485 review): RESMP relock (0 -> 1) in n + 1 of a lock that lies wholly in HBLANK (spec 6.5 "RESMP is a level gate").  P0 by RESP0 (1,73..75) x HMP0
    0/$F0/$E0 at (1,64) + HMOVE (2,4), then HMP0 $70/$30 at (3,40) + HMOVE (4,0) carry it through scan bit 1 -> 2.  COLUP0 $0E, COLUBK 0, CTRLPF 0, ENAM0 2, NUSIZ0 0/5.
    RESMP0 = 2 at (1,10), released (3,60), relocked at (4,1..14), released (5,20).  Lines 4-6 per pixel, rtl vs model (504 cases).  0 differences on #485;
    on main 0011b28: 8 line differences (e.g. nz 0, RESP0 (1,75), HMP0 $00/$30, relock (4,9): M0 at 4, model 5)."""
    bad = n = 0
    for nz in (0, 5):
        for hm in (0, 0xF0, 0xE0):
            for c1 in (73, 74, 75):
                for h2 in (0x70, 0x30):
                    for rl in range(4 * 76 + 1, 4 * 76 + 15):
                        w = {1: (0x06, 0x0E), 2: (0x09, 0), 3: (0x04, nz), 4: (0x0A, 0), 6: (0x1D, 0x02), 10: (0x28, 2), 76 + 64: (0x20, hm), 76 + c1: (0x10, 0), 152 + 4: (0x2A, 0),
                             228 + 40: (0x20, h2), 3 * 76 + 60: (0x28, 0), 4 * 76: (0x2A, 0), rl: (0x28, 2), 5 * 76 + 20: (0x28, 0)}
                        stim, mod = run(w, 7); n += 1
                        if vvp:
                            r = R.sim(vvp, stim, "in")
                            for L in (4, 5, 6):
                                F = line_start(mod, L); m = px(mod, F, 0); rr = px(r, F, 1)
                                if rr != m:
                                    bad += 1
                                    print("P DIFF nusiz=%d HMP0=%02X RESP0 (1,%d) HMP0b=%02X relock cycle %d line %d: model %s rtl %s" % (nz, hm, c1, h2, rl, L, [x for x in range(160) if m[x]], [x for x in range(160) if rr[x]]))
    print("part P: %d cases, %d line differences" % (n, bad)); return bad


def part_k(vvp):
    """K (#383, from the #376 comment's wider sweep): RESMPx held since line 1, released on line 3 at every phase within about +-9 colour clocks of the lock
    window relative to the player's first pixel P (3 * c2 - 65 - P = nz-window - 9 .. + 10), P at every pixel (RESPx c1 = 23..75 x HMPx 0/$F0/$E0 + HMOVE),
    NUSIZ 0/5/7, M0 and M1.  Lines 3-5 compared per pixel, rtl vs model."""
    bad = n = 0
    first = lambda v: next((x for x in range(160) if v[x]), None)
    objs = (dict(nm="M0", col=0x06, nus=0x04, en=0x1D, rm=0x28, res=0x10, hmp=0x20, grp=0x1B),
            dict(nm="M1", col=0x07, nus=0x05, en=0x1E, rm=0x29, res=0x11, hmp=0x21, grp=0x1C))
    for o in objs:
        for nz, wo in ((0, 6), (5, 8), (7, 12)):
            for hm in (0, 0xF0, 0xE0):
                for c1 in range(23, 76):
                    base = {1: (0x06, 0x0E), 2: (0x09, 0), 3: (o["nus"], nz), 4: (0x0A, 0), 6: (o["en"], 0x02), 7: (o["rm"], 0x02), 8: (0x07, 0x0E), 76 + c1: (o["res"], 0), 76 + 64: (o["hmp"], hm), 152 + 4: (0x2A, 0)}
                    stim, mod = run({**base, 5: (o["grp"], 0xFF), 6: (o["en"], 0), 7: (0x09, 0)}, 6)
                    P = first(px(mod, line_start(mod, 4), 0))
                    if P is None: continue
                    for c2 in range(40, 77):
                        if not wo - 9 <= 3 * c2 - 65 - P <= wo + 10: continue
                        w = {**base, 228 + c2: (o["rm"], 0)}
                        stim, mod = run(w, 6); n += 1
                        if vvp:
                            r = R.sim(vvp, stim, "ik")
                            for L in (3, 4, 5):
                                F = line_start(mod, L)
                                if px(mod, F, 0) != px(r, F, 1):
                                    bad += 1; print("K DIFF %s nusiz=%d hmp=%02X resp c=%d release (3,%d) line %d" % (o["nm"], nz, hm, c1, c2, L)); break
    print("part K: %d cases, %d with a difference" % (n, bad)); return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--part", default="abcdefghijklmnop"); ap.add_argument("--rtl-dir", default=ROOT); ap.add_argument("--model-only", action="store_true")
    o = ap.parse_args()
    vvp = None if o.model_only else R.build(o.rtl_dir)
    f = 0
    if "a" in o.part: f += part_a(vvp)
    if "b" in o.part: f += part_b(vvp)
    if "c" in o.part: f += part_c(vvp)
    if "d" in o.part: f += part_d(vvp)
    if "e" in o.part: f += part_e(vvp)
    if "f" in o.part: f += part_f(vvp)
    if "g" in o.part: f += part_g(vvp)
    if "h" in o.part: f += part_h(vvp)
    if "i" in o.part: f += part_i(vvp)
    if "j" in o.part: f += part_j(vvp)
    if "k" in o.part: f += part_k(vvp)
    if "l" in o.part: f += part_l(vvp)
    if "m" in o.part: f += part_m(vvp)
    if "n" in o.part: f += part_n(vvp)
    if "o" in o.part: f += part_o(vvp)
    if "p" in o.part: f += part_p(vvp)
    sys.exit(1 if f else 0)
