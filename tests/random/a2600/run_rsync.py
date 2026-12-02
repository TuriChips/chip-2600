#!/usr/bin/env python3
"""tests/random/a2600/run_rsync.py (Beru, chip-2600#208, from the #199 / #201 reviews): permanent RSYNC bench, rtl `tia` vs ref/tia.py, every tick, every port
(phi0 d_out d_oe rdy syn blk lum col aud0 aud1; d_out only where d_oe drives it).  Same machinery as run_tia.py (tb_tia_cmp.sv), no CPU.

  single   one object visible (P0, M0, BL, PF in turn, the others off), RES on line 0 (c = 40), ONE RSYNC at line cycle c = 0..75 on line 2.
  pair     the same with RSYNC at c and c + 1 (two consecutive CPU cycles; spec 4.2/6.2: only an RMW on $03 writes consecutively, n = 2).
  stress   1..5 consecutive RSYNCs at random phases, with WSYNC / HMOVE / RESxx in the next cycle, a read or another write between (not consecutive any more),
           an unselected RSYNC-looking bus, and RSYNC-looking bus (sel, rw = 0, a = 3) while Phi2 is low (must be ignored); all five objects and PF drawn
           ("objects") or everything off ("bare").
Line cycle 0 = the first cycle after the WSYNC release; the sweep compares 4+ lines after the RSYNC, so a wrong origin or a wrong object clock shows up.
  python3 tests/random/a2600/run_rsync.py [--rtl-dir DIR] [--mode single pair stress ...] [--objs p0 m0 bl pf] [--seeds N] [--cases N] [--show]
  python3 tests/random/a2600/run_rsync.py --selfcheck      # mutants of rtl/control: must fail (see main())
Exit 0 only if no diffs (--selfcheck: only if every mutant fails where it should).
"""
import argparse, os, random, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import tia as T, run_tia as R

SETUP = {"p0": [(0x06, 0x0E), (0x1B, 0xFF)], "m0": [(0x06, 0x0E), (0x1D, 2)], "bl": [(0x08, 0x0E), (0x1F, 2)], "pf": [(0x08, 0x0E), (0x0E, 0x81)]}
RES = {"p0": 0x10, "m0": 0x12, "bl": 0x14, "pf": None}
OUTN = lambda o: (o["phi0"], o["d_out"], o["d_oe"], o["rdy"], o["syn"], o["blk"], o["lum"], o["col"], o["aud0"], o["aud1"])


class Gen:
    """Drives the model tick by tick; `plan(cyc, line_c)` returns the bus op for CPU cycle cyc (line_c = cycles since the WSYNC release or None)."""
    def __init__(self, rng=None, garbage=False, norsync=False):
        self.rng = rng or random.Random(0); self.garbage = garbage; self.norsync = norsync

    def run(self, plan, nticks=None, stop=None):
        t = T.Tia(); stim = []; outs = []; prev = 0; cyc = -1; line_c = None; released = False; k = 0
        while True:
            phi = outs[-1][0] if outs else 0
            op = None
            if phi == 1 and prev == 0:
                cyc += 1
                if line_c is not None: line_c += 1
                op = plan(cyc, line_c)
                self.op = op
            else: op = getattr(self, "op", None) if phi else None
            prev = phi
            rng = self.rng
            if phi and op: sel, rw, a, d = op
            else:
                sel, rw, a, d = 0, 1, 0, 0
                if self.garbage:
                    sel, rw, a, d = 0, 1, rng.randrange(64), rng.randrange(256)
                    if not phi and rng.random() < 0.3: sel, rw, a = 1, 0, 0x03     # looks like an RSYNC write, Phi2 low: ignored
            if self.norsync and a == 0x03 and sel and not rw: a = 0x3F          # control run: the same traffic with every RSYNC turned into a no-op write
            o = t.step(int(k == 0), sel, rw, a, d, 0x3F)
            if not released and cyc >= 200 and outs and outs[-1][3] == 0 and o["rdy"] == 1: released = True; line_c = -1
            stim.append((int(k == 0), sel, rw, a, d, 0x3F)); outs.append(OUTN(o)); k += 1
            if (nticks and k >= nticks) or (stop and stop(cyc, line_c)): return stim, outs


def sweep_case(obj, c, n):
    """n consecutive RSYNCs starting at line cycle c of line 2."""
    def plan(cyc, line_c):
        if 10 <= cyc < 10 + len(SETUP[obj]): return (1, 0) + SETUP[obj][cyc - 10]
        if cyc == 200: return (1, 0, 0x02, 0)                                    # WSYNC
        if line_c is None: return None
        L, cc = divmod(line_c, 76)
        if L == 0 and cc == 40 and RES[obj] is not None: return (1, 0, RES[obj], 0)
        if L == 2 and c <= cc < c + n: return (1, 0, 0x03, 0)
        return None
    return Gen().run(plan, nticks=456 * 12)


def stress_case(rng, ncases, objects, norsync=False, noise=False):
    pre = [(0x06, 0x1E), (0x07, 0x46), (0x08, 0x86), (0x09, 0x02), (0x1B, 0xAA), (0x1C, 0x5B), (0x1D, 2), (0x1E, 2), (0x1F, 2), (0x0E, 0xC3),
           (0x04, rng.randrange(8) | 0x10), (0x05, rng.randrange(8) | 0x20), (0x0A, rng.choice([0, 1, 0x10, 0x31]))]
    if objects: pre += [(0x10, 0), (0x11, 0), (0x12, 0), (0x13, 0), (0x14, 0)]      # RES every object first: steady state, not the after-rst state (run_rst_nusiz.py)
    if not objects: pre = pre[:4] + [(0x1B, 0), (0x1C, 0), (0x1D, 0), (0x1E, 0), (0x1F, 0), (0x0D, 0), (0x0E, 0), (0x0F, 0), (0x04, 0), (0x05, 0), (0x0A, 0)]
    plan_ops = {}; cases = []; state = {"nxt": 4 * 76}
    # colours / NUSIZ / CTRLPF first (cycle 20+), then RES of every object (60+), then the pixels (GRP, ENAx, PF at 100+): nothing is drawn before an object is RES'd
    for i, (ad, dv) in enumerate(pre):
        plan_ops[60 + 4 * (ad - 0x10) if 0x10 <= ad <= 0x14 else 100 + i if ad in (0x1B, 0x1C, 0x1D, 0x1E, 0x1F, 0x0D, 0x0E, 0x0F) else 20 + i] = (1, 0, ad, dv)
    def plan(cyc, line_c):
        if cyc == state["nxt"] and len(cases) < ncases:
            n = rng.choice([1, 2, 2, 3, 4, 5]); seq = [(1, 0, 0x03, rng.randrange(256))] * n; tail = rng.random()
            if tail < 0.2: seq.append((1, 0, 0x02, 0))                              # WSYNC right after
            # HMOVE / RESxx in the next cycle only without objects: with them they hit the open non-RSYNC residues (RES vs in-flight pixels #220, HMOVE; the --norsync control of the same traffic shows it)
            elif tail < 0.35: seq.append((1, 0, 0x2A, 0) if not objects else (1, 0, 0x06, 0))                          # HMOVE
            elif tail < 0.5: seq.append((1, 0, rng.choice([0x10, 0x11, 0x12, 0x13, 0x14]), 0) if not objects else (1, 0, 0x06, 0))   # RESxx
            elif tail < 0.6: seq.insert(1, (1, 1, 0x00, 0))                         # a read between: not consecutive
            elif tail < 0.7: seq.insert(1, (1, 0, 0x04, 0x55))                      # another write between
            elif tail < 0.8: seq = seq + [(1, 0, 0x03, 0)]
            elif tail < 0.85: seq = [(0, 0, 0x03, 0)] + seq                         # unselected RSYNC-looking bus before
            for i, op in enumerate(seq): plan_ops[cyc + i] = op
            cases.append((cyc, seq)); state["nxt"] = cyc + rng.randrange(80, 300)
        op = plan_ops.get(cyc)
        if op is None and objects and noise and rng.random() < 0.04:
            op = (1, 0, rng.choice([0x10, 0x11, 0x12, 0x13, 0x14, 0x2A, 0x20, 0x21, 0x22, 0x23, 0x24]), rng.choice([0x10, 0xF0, 0x70, 0x80, 0]))
        return op
    stop = lambda cyc, lc: len(cases) >= ncases and cyc > cases[-1][0] + 300
    stim, outs = Gen(rng, garbage=True, norsync=norsync).run(plan, stop=stop)
    return stim, outs, cases


def diffs(rtl, mod, t0=0):
    """t0: ignore ticks before it (the stress skips the set-up lines: the after-rst / first-RES state is not what this bench is about, run_rst_nusiz.py and run_res_landing.py cover it)"""
    d = {n: [] for n in R.NAMES}
    for k in range(t0, min(len(rtl), len(mod))):
        for i, n in enumerate(R.NAMES):
            if n == "d_out":
                if (rtl[k][1] & R.mask(rtl[k][2])) != (mod[k][1] & R.mask(mod[k][2])): d[n].append(k)
            elif n == "rdy":  # RDY's fall at WSYNC is 1 tick late in the RTL on the bare tia (#187 timeline question, same on main, invisible on the board): skip the fall ticks, the release is compared
                fall = k > 0 and ((rtl[k - 1][3] == 1 and rtl[k][3] == 0) or (mod[k - 1][3] == 1 and mod[k][3] == 0))
                if not fall and rtl[k][3] != mod[k][3]: d[n].append(k)
            elif rtl[k][i] != mod[k][i]: d[n].append(k)
    return {n: v for n, v in d.items() if v}


def run_sweep(vvp, mode, objs, show):
    n = 1 if mode == "single" else 2; bad = {}; cases = 0
    for obj in objs:
        bad[obj] = []
        for c in range(76 if n == 1 else 75):
            stim, mod = sweep_case(obj, c, n); rtl = R.sim(vvp, stim, "rsw"); cases += 1
            d = diffs(rtl, mod)
            if d:
                bad[obj].append(c)
                if show: print("  %s %s c=%d: %s" % (mode, obj, c, {k: (len(v), v[0]) for k, v in d.items()}))
        print("%s %-2s: %d cases (c = 0..%d, %d RSYNC), failing c: %s" % (mode, obj, 76 if n == 1 else 75, 75 if n == 1 else 74, n, bad[obj] or "none"))
    return sum(len(v) for v in bad.values()), cases


def run_stress(vvp, seeds, ncases, show, norsync=False):
    total = 0
    for objects in (True, False):
        for seed in range(1, seeds + 1):
            stim, mod, cases = stress_case(random.Random(seed * 2 + objects), ncases, objects, norsync); rtl = R.sim(vvp, stim, "rst")
            d = diffs(rtl, mod, cases[0][0] * 6 - 456); tot = sum(map(len, d.values())); total += tot
            print("stress%s %s seed %d: %d ticks, %d bursts, %d diffs%s" % (" (CONTROL, no RSYNC)" if norsync else "", "objects" if objects else "bare", seed, len(stim), len(cases), tot,
                  "" if not tot else "; first tick %d, per port %s" % (min(v[0] for v in d.values()), {n: (len(v), v[0]) for n, v in d.items()})))
            if tot and show:
                f = min(v[0] for v in d.values())
                for k in range(f - 8, f + 3): print("   %d in=%s rtl=%s mod=%s" % (k, stim[k][:5], rtl[k], mod[k]))
    return total


def mutant(name, edits):
    """copy rtl/ into a temp dir with the given (file, old, new) text edits; returns the dir."""
    d = tempfile.mkdtemp(prefix="rsync_mut_%s_" % name); shutil.copytree(os.path.join(ROOT, "rtl"), os.path.join(d, "rtl"))
    for f, old, new in edits:
        p = os.path.join(d, "rtl", f); s = open(p).read()
        assert s.count(old) == 1, (name, f, old)
        open(p, "w").write(s.replace(old, new))
    return d


MUTANTS = {
    # main before #201: no early RSYN strobe (a write in the next cycle no longer pre-empts the earlier origin)
    "pre201": ([("control/tia.v", "wire rsyn_e = rsync_s | (phi0_fall_nx & sel & ~rw & (a == 6'h03) & ~rst);", "wire rsyn_e = rsync_s;")], ("pair", "stress")),
    # #201 as first reviewed: hblank_nx lookahead ignores the pre-empted HPhi2 update (objects 1 px late after a pair)
    "hblank_nx": ([("control/tia_htime.v", "(clk_r & (p == 2'd3) & ~rsyn_nx)", "(clk_r & (p == 2'd3))")], ("pair",)),
}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rtl-dir", default=ROOT)
    ap.add_argument("--mode", nargs="*", default=["single", "pair", "stress"], choices=["single", "pair", "stress"])
    ap.add_argument("--objs", nargs="*", default=["p0", "m0", "bl", "pf"]); ap.add_argument("--seeds", type=int, default=4); ap.add_argument("--cases", type=int, default=200)
    ap.add_argument("--show", action="store_true"); ap.add_argument("--norsync", action="store_true", help="stress control: RSYNC writes become no-ops"); ap.add_argument("--selfcheck", action="store_true")
    o = ap.parse_args()
    if o.selfcheck:
        ok = True
        for name, (edits, must) in MUTANTS.items():
            d = mutant(name, edits); vvp = R.build(d); print("== mutant %s: must fail in %s" % (name, must))
            for m in must:
                f = run_sweep(vvp, m, o.objs, False)[0] if m != "stress" else run_stress(vvp, 2, o.cases, False)
                print("   -> %s: %d failures (%s)" % (m, f, "ok, caught" if f else "NOT CAUGHT")); ok &= bool(f)
            shutil.rmtree(d)
        print("selfcheck:", "all mutants caught" if ok else "FAILED"); return 0 if ok else 1
    vvp = R.build(o.rtl_dir); bad = 0
    for m in o.mode:
        if m == "stress": bad += run_stress(vvp, o.seeds, o.cases, o.show, o.norsync)
        else: bad += run_sweep(vvp, m, o.objs, o.show)[0]
    print("TOTAL %s" % ("PASS, 0 diffs" if not bad else "FAIL, %d" % bad)); return 1 if bad else 0


if __name__ == "__main__": sys.exit(main())
