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


def stim_line(grp, nusiz, n0, ecs, n=228, hb_end=68, refp=0, on_second=False, vdel=0, grp_old=None, restarts=()):
    """[(adv, stA, stB)] per visible clock from ObjClock; the start fires at n0 on the first advance (or the second when on_second and adv = 2)."""
    oc = K.ObjClock(); rows = []
    for c in range(n):
        a = oc.advances(int(c < hb_end), int(c in ecs))
        if c < hb_end: continue
        sA = int((c == n0 or c in restarts) and a >= 1 and not (on_second and a == 2 and c == n0)); sB = int(c == n0 and a == 2 and on_second)
        rows.append((a, sA, sB))
    return rows


def drive(grp, nusiz, n0, ecs, n=228, hb_end=68, mode_a=False, refp=0, cls=S.PlayerScan, on_second=False, vdel=0, grp_old=None, restarts=()):
    """one line: ObjClock gives advances, start fires at n0 on the first advance. -> list of bit per clock, taken log."""
    sc = cls(mode_a=mode_a); out = [0] * hb_end
    go = grp if grp_old is None else grp_old
    for a, sA, sB in stim_line(grp, nusiz, n0, ecs, n, hb_end, refp, on_second, restarts=restarts):
        out.append(sc.step(0, a, sA, sB, nusiz, grp, go, vdel, refp))
    return out, sc.taken_log


def oracle_1x(grp, n0, ecs, n=228, hb_end=68):
    """closed form, 1x. start at n0 (bit 0 shows at n0). A visible pulse p gives the ring 2 in p, 0 in p+1 (a pulse in the 0 clock is lost).
    The scan takes the second advance only when its bit index before the clock is 0 (first bit already drawn) or 3 (spec 6.5 Players, #262:
    counting takes only at p = 3); at p == n0 it is consumed; else refused. Not taken = deferred to p+1 = exactly the plain ticks (the copy draws
    as with no pulse); taken = 2 in p, 0 in p+1 (state(x_e) never drawn)."""
    adv = [0] * n
    for c in range(hb_end, n): adv[c] = 1
    last = -9; pulses = set()
    for p in sorted(ecs):
        if p == last + 1: last = -9; continue    # n+1 after a visible pulse delivers 0 whatever pulse falls there (ObjClock); the skip clears
        if p < hb_end or p + 1 >= n: continue
        last = p
        pulses.add(p)
    idx = -1; out = []; zero_next = False
    for c in range(n):
        a = 0 if zero_next else adv[c]; zero_next = False
        if c == n0: idx = 0
        elif idx >= 0 and c > n0:
            if c in pulses and a == 1 and idx in (0, 3):
                a = 2; zero_next = True
            idx += a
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


def rule_cells(cls=S.PlayerScan):
    """spec 6.5 Players merge rule (#262), a table written here: a lone pulse at every clock of the scan; p, sub = the scan's state before that
    clock (read off a no-pulse run). 1x: taken at p = 0 (bit 0 already drawn) and p = 3 only (p = 7 ends either way: skipped). 2x/4x: sub = 0 only,
    taken at p = 1, then even p >= 3 (4, 6)."""
    errs = []
    for nus, w in ((0, 1), (5, 2), (7, 4)):
        sc = S.PlayerScan(); pres = {}
        for c in range(68, 228):
            sc.step(0, 1, int(c == 100), 0, nus, 0xAA, 0xAA, 0, 0) if True else None
            pres[c + 1] = (sc.idx, sc.sub) if sc.active else None
        for c in range(102, 100 + 8 * w + 3):
            pre = pres.get(c)
            if pre is None or pre[0] == 7: continue
            p, sub = pre
            out, log = drive(0xAA, nus, 100, {c}, cls=cls)
            if w == 1: want = p == 0 or p == 3
            else: want = sub == 0 and (p == 1 or (p >= 3 and p % 2 == 0))
            if (log[c - 68] == 'T') != want: errs.append((nus, c, pre, log[c - 68], 'want taken' if want else 'want refused'))
    return errs


def restart_probe(cls=S.PlayerScan):
    """[check, #268 note] 2x/4x where the clock's FIRST advance fires a pending delayed start over a scan still running at (4,0) or (1,0):
    spec 6.5 (#267): the cell is (0,0), so the second advance is NOT taken ('R') whatever the old scan's p was. Returns the rows; main() fails on any 'T'."""
    rows = []
    for nus in (5, 7):
        for tgt in ((1, 0), (4, 0), (3, 0), (6, 0)):
            sc = cls(); sc.step(0, 1, 1, 0, nus, 0xFF, 0xFF, 0, 0)
            for _ in range(60):
                if (sc.idx, sc.sub) == tgt and sc.active: break
                sc.step(0, 1, 0, 0, nus, 0xFF, 0xFF, 0, 0)
            sc.pend = 1
            sc.step(0, 2, 0, 0, nus, 0xFF, 0xFF, 0, 0)
            rows.append((nus, tgt, sc.taken_log[-1]))
    return rows


MUTANTS = ["reading_A", "defer_taken_too", "consumed_taken", "old_1x_always", "old_2x_odd", "stale_restart"]


def mutant_run(kind):
    """returns True when the mutant is caught by example/random/cells."""
    class M(S.PlayerScan):
        def _second_taken(self, began):
            if kind == "consumed_taken": return True
            if kind == "old_1x_always" and S.width(self.nusiz) == 1: return not (began and self.idx == 0)
            if kind == "old_2x_odd" and S.width(self.nusiz) > 1: return self.pre[1] == 0 and self.pre[0] % 2 == 1
            if kind == "stale_restart": return S.PlayerScan._second_taken(self, False)   # reads the old scan's p (#283)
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
    elif kind == "old_2x_odd":
        ok = bool(rule_cells(M))
    elif kind == "stale_restart":
        ok = any(r[2] != 'R' for r in restart_probe(M))
    else:
        for sd in range(200):
            r = random.Random(sd); n0 = r.randrange(70, 200); grp = r.randrange(256); ecs = {n0 + r.randrange(-1, 8)}
            ecs.discard(n0 - 1); got, _ = drive(grp, 0, n0, ecs, cls=M)
            if got != oracle_1x(grp, n0, ecs): ok = True; break
    return ok


def run_rtl(seed, rows, nusiz, grp, go, vdel, refp):
    import subprocess
    bd = os.path.join(ROOT, "build"); os.makedirs(bd, exist_ok=True)
    sf, of, vvp = (os.path.join(bd, f"pscan_s{seed}.{e}") for e in ("stim", "out", "vvp"))
    with open(sf, "w") as f:
        for a, sA, sB in list(rows) + [(0, 0, 0)]:   # one idle clock so the lag-aligned output keeps the line's last clock
            f.write("0 %x %x %x %x %x %x %x %x\n" % (a, sA, sB, nusiz, grp, go, vdel, refp))
    srcs = [os.path.join(HERE, "tb_tia_pscan.sv"), os.path.join(ROOT, "rtl", "datapath", "tia_pgfx.v")]
    # rebuild when missing or older than either source (a stale netlist can pass falsely)
    if not os.path.exists(vvp) or os.path.getmtime(vvp) < max(os.path.getmtime(x) for x in srcs):
        subprocess.run(["iverilog", "-g2005", "-o", vvp] + srcs, check=True)
    subprocess.run(["vvp", "-n", vvp, f"+STIM={sf}", f"+OUT={of}", f"+N={len(rows) + 1}"], check=True, stdout=subprocess.DEVNULL)
    # tia_pgfx registers its advances/starts (l_adv1..), so gfx lags the model by one colour clock: align here
    return [0] * 68 + [int(l) for l in open(of)][1:]


def check_rtl(seeds):
    """random lines, RTL vs ref/tia_pscan.py. Differences at or before the first column the pulses change are FAILURES; later ones are [check]
    (spec 6.5), counted and printed, not failing. Also: every no-pulse line must be identical."""
    fail = chk = lines = changed = 0; shown = 0
    for sd in range(seeds):
        r = random.Random(1000 + sd)
        nus = r.choice((0, 0, 5, 7)); n0 = r.randrange(70, 190); grp = r.randrange(256); go = r.randrange(256)
        vdel = r.randrange(2); refp = r.randrange(2); on2 = r.random() < 0.3
        ecs = set(n0 + r.choice((-2, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, r.randrange(-3, 40))) for _ in range(r.choice((0, 1, 1, 2, 3, 5))))
        ecs.discard(n0 - 1)
        ecs = {e for e in ecs}
        rs = ()
        if sd % 3 == 0:     # #283: a restart (a second start decode) over the running scan, on a merge pair so its first advance starts the scan
            r1 = n0 + r.randrange(1, 12); rs = (r1,); ecs.add(r1); ecs.discard(r1 - 1)
        want, _ = drive(grp, nus, n0, ecs, refp=refp, on_second=on2, vdel=vdel, grp_old=go, restarts=rs)
        base, _ = drive(grp, nus, n0, set(), refp=refp, vdel=vdel, grp_old=go, restarts=rs)
        rows = stim_line(grp, nus, n0, ecs, refp=refp, on_second=on2, restarts=rs)
        got = run_rtl(sd, rows, nus, grp, go, vdel, refp)
        lines += 1
        fc = next((i for i in range(len(want)) if want[i] != base[i]), None)
        if fc is not None: changed += 1
        for i in range(len(want)):
            if got[i] != want[i]:
                if fc is None or i <= fc:
                    fail += 1
                    if shown < 5: shown += 1; print(f"  FAIL seed {sd}: nusiz={nus} n0={n0} ecs={sorted(ecs)} grp={grp:02x} first diff x={i-68} got={px(got)} want={px(want)}")
                else: chk += 1
                break
    return lines, changed, fail, chk


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seeds", type=int, default=2000); ap.add_argument("--mutants", action="store_true"); ap.add_argument("--dut", default="ref"); ap.add_argument("--rtl-seeds", type=int, default=600)
    a = ap.parse_args(); fail = 0
    if a.dut == "rtl":
        l, ch, f, c = check_rtl(a.rtl_seeds)
        print(f"rtl: lines={l} lines_with_a_pulse_effect={ch} failures(at/before first changed column)={f} [check] lines differing past it={c}")
        print("PASS" if not f else "FAIL"); sys.exit(1 if f else 0)
    n, bad, tail = check_random(a.seeds)
    print(f"1x random: lines={n} differences_vs_oracle={bad} (lines where reading A would differ from this rule: {tail} [check], not failing)")
    fail += bad
    ex = example(); want = {0xB5: [6, 8, 9, 11, 13], 0x81: [6, 13]}
    exa = example(mode_a=True)
    print(f"example: {ex} want {want} ; reading A gives {exa}"); fail += int(ex != want)
    e = cells()
    print(f"cells (1x/2x/4x, every pulse position): {len(e)} errors"); [print("  ", x) for x in e[:5]]; fail += len(e)
    e = rule_cells()
    print(f"merge-rule cells (#262, 1x p=0/3, 2x/4x p=1/4/6): {len(e)} errors"); [print("  ", x) for x in e[:5]]; fail += len(e)
    rp = restart_probe(); badr = [r for r in rp if r[2] != 'R']
    print(f"restart over a running 2x/4x scan (first advance fires a pending start), cell (0,0), second not taken (#267): {len(rp)} cases, {len(badr)} wrong {badr}"); fail += len(badr)
    if a.mutants:
        for k in MUTANTS:
            c = mutant_run(k); print(f"mutant {k}: {'caught' if c else 'MISSED'}"); fail += int(not c)
    print("PASS" if not fail else f"FAIL ({fail})"); sys.exit(1 if fail else 0)

if __name__ == "__main__":
    main()
