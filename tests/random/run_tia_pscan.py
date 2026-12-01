#!/usr/bin/env python3
"""Player scan merge-rule harness (chip-2600#139): ref/tia_pscan.py (spec 6.5 Players, #136/#137) driven by ref/tia_objclk.py.

  1. 1x random lines: ObjClock pulses + one start per line -> PlayerScan vs a closed-form oracle written here (no shared code):
     pixels past the first changed column are [check] (spec 6.5), so they are COUNTED and reported, not failing: the oracle is the rule itself,
     the disagreement count against reading A is printed.
  2. spec 6.5 worked example: pulse on the first pixel, GRP0 $B5 -> 6 8 9 11 13, $81 -> 6 13 (reading A: 6 7 9 10 12 14 / 6 7 14).
  3. cells: consumed / refused cells draw as with no pulse; taken cells lose state(x_e) and draw state(x_e+1) twice; scan gets 0 in n+1 only when taken.
  --mutants : planted bugs; each must be caught.
  --dut rtl : NOT YET (waits for Ada's #138, tia_pgfx.v takes adv1/adv2/stA/stB; no bench for it yet). Pixels past the first changed
              column would be [check]: reported, not failing.
"""
import argparse, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "ref"))
import tia_objclk as K, tia_pscan as S


def drive(grp, nusiz, n0, ecs, n=228, hb_end=68, mode_a=False, refp=0, cls=S.PlayerScan):
    """one line: ObjClock gives advances, start fires at n0 on the first advance. -> list of bit per clock, taken log."""
    oc = K.ObjClock(); sc = cls(mode_a=mode_a); out = []
    for c in range(n):
        a = oc.advances(int(c < hb_end), int(c in ecs))
        # keep ObjClock's own state coherent: advances() is stateful (skip), counter not needed here
        out.append(sc.step(0, a, int(c == n0 and a >= 1), 0, nusiz, grp, grp, 0, refp) if c >= hb_end else 0)
    return out, sc.taken_log


def oracle_1x(grp, n0, ecs, n=228, hb_end=68):
    """closed form: advances to the scan per clock, 1x. start at n0 (bit 0 shows at n0). Pulse p (visible): 2 in p, 0 in p+1,
    except p == n0 (consumed: bit 0 is not skipped; the second advance is a plain tick in p+1, so the copy draws as with no pulse)."""
    adv = [0] * n
    for c in range(hb_end, n): adv[c] = 1
    last = -9
    for p in sorted(ecs):
        if p == last + 1: last = -9; continue    # n+1 after a visible pulse delivers 0 whatever pulse falls there (ObjClock); the skip clears
        if p < hb_end or p + 1 >= n: continue
        last = p
        if p < n0: continue                  # scan idle: the ring takes it, the scan ignores it
        if p == n0: continue                 # consumed -> deferred -> exactly one tick each in p, p+1: plain
        if adv[p] == 0: continue             # p is itself the 0 after an earlier pulse
        adv[p] = 2; adv[p + 1] = 0
    idx = -1; out = []
    for c in range(n):
        if c == n0: idx = 0
        elif idx >= 0 and c > n0: idx += adv[c]
        out.append((grp >> (7 - idx)) & 1 if 0 <= idx <= 7 else 0)
    return out


def px(out, hb_end=68): return [c - hb_end for c, v in enumerate(out) if v]


def check_random(seeds, mode_a=False):
    bad = 0; checked = 0; tail_diff_vs_A = 0
    for sd in range(seeds):
        r = random.Random(sd)
        n0 = r.randrange(70, 200); grp = r.randrange(256)
        ecs = set()
        for _ in range(r.choice((0, 1, 1, 2, 3))):
            ecs.add(n0 + r.choice((-2, -1, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, r.randrange(-5, 12))))
        ecs.discard(n0 - 1)      # n0 would get 0 advances: no advance, no start decode
        got, _ = drive(grp, 0, n0, ecs, mode_a=mode_a)
        want = oracle_1x(grp, n0, ecs)
        checked += 1
        if got != want:
            bad += 1
            if bad <= 3: print(f"  seed {sd}: n0={n0} ecs={sorted(ecs)} grp={grp:02x} got={px(got)} want={px(want)}")
        if not mode_a:
            a, _ = drive(grp, 0, n0, ecs, mode_a=True)
            tail_diff_vs_A += int(a != want)
    return checked, bad, tail_diff_vs_A


def example(mode_a=False):
    res = {}
    for grp in (0xB5, 0x81):
        out, _ = drive(grp, 0, 74, {74}, mode_a=mode_a)   # x0 = 6, pulse CLK 74 -> x_e = 6
        res[grp] = px(out)
    return res


def cells():
    """1x/2x/4x, one lone pulse at every position: not taken -> draws exactly as with no pulse; taken -> out(p) = base(p+1), rest as base
    (state(x_e) never drawn, state(x_e+1) twice); the start cell of a stretched scan draws the first bit a clock early; 1x consumed case at the start clock."""
    errs = []; g = 0xAA
    for nus, w in ((0, 1), (5, 2), (7, 4)):
        base, _ = drive(g, nus, 100, set())
        first = next(c for c, v in enumerate(base) if v)
        for p in range(101, 100 + 8 * w + 3):
            out, log = drive(g, nus, 100, {p})
            L = log[p - 68]
            want = list(base)
            if L == 'T': want[p] = base[p + 1]
            if out != want: errs.append((nus, p, L, "taken" if L == 'T' else "refused/none", px(out), px(want)))
        out, log = drive(g, nus, 100, {100})
        if w == 1:
            if out != base or log[100 - 68] != 'R': errs.append((nus, 100, "consumed case", px(out), px(base)))
        else:
            if log[100 - 68] != 'T' or next(c for c, v in enumerate(out) if v) != first - 1: errs.append((nus, 100, "start cell", px(out), px(base)))
    return errs


MUTANTS = ["reading_A", "defer_taken_too", "consumed_taken"]


def mutant_run(kind):
    """returns True when the mutant is caught by example/random/cells."""
    class M(S.PlayerScan):
        def _second_taken(self, began):
            if kind == "consumed_taken": return True
            return S.PlayerScan._second_taken(self, began)
        def step(self, *a, **k):
            r = S.PlayerScan.step(self, *a, **k)
            if kind == "defer_taken_too" and self.taken_log and self.taken_log[-1] == 'T':
                self.defer = 1
            return r
    global_cls = M
    ok = False
    if kind == "reading_A":
        if example(mode_a=True) == {0xB5: [6, 8, 9, 11, 13], 0x81: [6, 13]}: pass
        else: ok = True
    else:
        for sd in range(200):
            r = random.Random(sd); n0 = r.randrange(70, 200); grp = r.randrange(256); ecs = {n0 + r.randrange(-1, 8)}
            ecs.discard(n0 - 1); got, _ = drive(grp, 0, n0, ecs, cls=M)
            if got != oracle_1x(grp, n0, ecs): ok = True; break
    return ok


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seeds", type=int, default=2000); ap.add_argument("--mutants", action="store_true")
    a = ap.parse_args(); fail = 0
    n, bad, tail = check_random(a.seeds)
    print(f"1x random: lines={n} differences_vs_oracle={bad} (lines where reading A would differ from this rule: {tail} [check], not failing)")
    fail += bad
    ex = example(); want = {0xB5: [6, 8, 9, 11, 13], 0x81: [6, 13]}
    exa = example(mode_a=True)
    print(f"example: {ex} want {want} ; reading A gives {exa}"); fail += int(ex != want)
    e = cells()
    print(f"cells (1x/2x/4x, every pulse position): {len(e)} errors"); [print("  ", x) for x in e[:5]]; fail += len(e)
    if a.mutants:
        for k in MUTANTS:
            c = mutant_run(k); print(f"mutant {k}: {'caught' if c else 'MISSED'}"); fail += int(not c)
    print("PASS" if not fail else f"FAIL ({fail})"); sys.exit(1 if fail else 0)

if __name__ == "__main__":
    main()
