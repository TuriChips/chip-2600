#!/usr/bin/env python3
"""tests/random/a2600/run_inflight_res.py (Beru, chip-2600#229, from the #228 review): TIA-level, rtl `tia` vs ref/tia.py, two sweeps.
Same harness as run_res_landing.py (CPU cycle n -> write; COLUP0=$0E, COLUBK=0, CTRLPF=0, Phi2 = Phi0).

  A  (--part a): spec 6.5 "RES vs what is already in flight": a RESP0 in the visible region while the post-rst blank-arm start of P0 (1x: pixel 3,
     stretched 101/111: pixel 4) is in the pipeline.  Strobe at line 1, c = 20..30, NUSIZ0 = 0, 5, 7, GRP0 = $FF.  The scan takes the advance of the strobe's own
     colour clock s and loses s+1 and s+2, so no pixel at a column <= s changes (a stretched start at 4 with s = 4 stays drawn).  Compared per pixel of line 1.
  B  (--part b): RESMP0 released while P0's scan wraps the line edge.  NUSIZ0 = $30 (8-px missile), GRP0 = $FF or 0, ENAM0 = 2, RESMP0 = 2 (cycle 7), RESP0 at
     cycle 150 (P0's first pixel 159), RESMP0 = 0 at cycle 228 + c2, c2 = -6..70.  Compared per pixel on lines 2..7.
     Spec 6.5: the lock fires when the main scan enters bit 2 (2 clocks after the first pixel for 1x), release = first pixel + 4 counted in advances (HBLANK stops
     them), so M0 = pixel 3 from line 4 when the release comes after the lock (c2 >= 24), and a release before the lock fires leaves the earlier reset
     (7, from the post-rst P0 at pixel 3) alone.  RTL (main 265e2f9..#228): lock fired at the first pixel and taken on the blank arm when that clock is the last
     visible one: M0 = 2 for c2 = 0..70 (chip-2600 issue for Ada).
  C  (--part c, #234, from the #233 review): RESMP lock window at the line edge.  GRP0 = 0 (so the missile is not hidden by P0), ENAM0 = 2, RESMP0 = 2 from cycle 7, RESMP0 = 0 at line 3 c = 40,
     compared per pixel on lines 2..7.  C1: NUSIZ0 in {00,01,03,05,07,30,35,37} x RESP0 at n = 134..152 (lock entering bit 2 at pixel 158: main right, #233 gives 159).
     C2: RESP0 n = 147..151 x HMP0 0..F x HMOVE at c = 73,74,75 (line 1) and 0,1 (line 2) (lock reached through HMOVE pulses in HBLANK: main wrong, #233 right).
  D  (--part d, #237): NUSIZ0 written around the RESMP lock (lock = scan event idx 1->2, spec 6.5 line 310).  P0 at the post-rst position, GRP0 = 0, RESMP0 on from cycle 7,
     NUSIZ0 nf (cycle 3) then nt (line 2, c = 20..35), nf > nt, nf in {0,3,5,6,7}, nt in {0,1,3,5,6,7}; RESMP0 off at line 2 c = 45; M0 pixels compared on lines 3..7.
  E  (--part e, #239): the RESMP lock when a visible HMOVE merge carries the scan through bit 1 in one clock (0->2 or 1->3; the lock clock contains the 1->2 step).  NUSIZ0 in {0,5,7}, ENAM0 = 2, RESMP0 on from cycle 7,
     HMP0 = 0..F, HMM0 = $80, RESP0 at n = 40, HMOVE at line 2 c = 36..49, RESMP0 off at line 2 c = 70; M0 compared on lines 3..7.
  Old ref (lastidx == 1 and idx == 2): E 56/672 differ; fixed ref (lastidx < 2 <= idx): 0/672 (logs/a2600_inflight_res_e_239.log).
  Result on main d8a6d22 (RTL vs ref), GRP0 = 0: C 504 cases, 56 differences (C1: 8 = the lock-in-HBLANK rows nusiz 00,01,03,30 @150, 05,35 @149, 07,37 @147; C2: 48, resp0 @150,151 -- the HMOVE-lock bug fixed by #233).  With GRP0 = $FF P0 hides M0 and C2 shows nothing.
  python3 tests/random/a2600/run_inflight_res.py [--part a|b|c|d|e] [--rtl-dir DIR] [--model-only]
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


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--part", default="abcde"); ap.add_argument("--rtl-dir", default=ROOT); ap.add_argument("--model-only", action="store_true")
    o = ap.parse_args()
    vvp = None if o.model_only else R.build(o.rtl_dir)
    f = 0
    if "a" in o.part: f += part_a(vvp)
    if "b" in o.part: f += part_b(vvp)
    if "c" in o.part: f += part_c(vvp)
    if "d" in o.part: f += part_d(vvp)
    if "e" in o.part: f += part_e(vvp)
    sys.exit(1 if f else 0)
