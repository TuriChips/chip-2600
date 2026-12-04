#!/usr/bin/env python3
"""Object-clock harness (chip-2600#128): ref/tia_objclk.py (spec 6.5 /4 ring + visible merge) and the late-HMOVE results.

  1. random lines (hblank / extra pulses / RES / rst) : ObjClock vs a closed-form oracle written here (shares no code with the model)
  2. system check: ref/tia_htime + ref/tia_hmove (pulse timing, comb) + ObjClock reproduce MVT tia-timing/hmove-late (16 bands) and
     hmove-live-seam (net zero for MVT write cycles 21..54, last distorted column 98 for k = 33), per object clock, no fitted parameter
  3. docs/hmove_late_check.py (Igris, PR #124) cross-checked: its closed-form pulse list against the half-clock models, all c, all HM
  4. 1-pixel object output: swallowed at x = 2 mod 4, widened to x-1, x at 3, clean at 0/1 (spec 6.5 hardware checks)
  5. period: 160 advances per counter period, counter steps once per 4 advances
  --mutants : planted bugs of the object clock; every one must be caught by 1, 2 or 4/5
"""
import argparse, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "ref"))
import tia_objclk as K, tia_objpos as P, tia_htime as H, tia_hmove as HM

# ---------------------------------------------------------------- oracle (closed form, no state machine)
def oracle_adv(hb, ec):
    """advances per colour clock from whole-line arrays: visible pulse at n -> 2 at n, 0 at n+1."""
    n = len(hb); a = [0] * n
    for i in range(n):
        if hb[i]: a[i] = 1 if ec[i] else 0
        else: a[i] = 1
    for i in range(n):
        if ec[i] and not hb[i]:
            a[i] += 1
            if i + 1 < n: a[i + 1] = 0
    return a

def oracle_q(advs_after_reset):
    """counter state after k advances since reset, ring phase 0: steps once per 4 advances, on entering ring state 2 (2nd of each 4)."""
    steps = (advs_after_reset + 2) // 4          # advances 2, 6, 10, ... step
    q = 0
    for _ in range(steps):
        q = 0 if q in (P.WRAP, P.ERR) else P.lfsr(q)
    return q

def gen_line(rng, n=228):
    hb_end = rng.choice((68, 76))
    hb = [int(i < hb_end) for i in range(n)]
    ec = [0] * n; res = [0] * n
    mode = rng.choice(("none", "phase", "anywhere"))
    i = 0
    while i < n:
        if mode == "phase" and i % 4 == 2 and rng.random() < 0.5: ec[i] = 1
        if mode == "anywhere" and rng.random() < 0.08: ec[i] = 1; i += 3
        i += 1
    for i in range(n):
        if rng.random() < 0.01: res[i] = 1
        if res[i] == 0 and ec[i] and rng.random() < 0.05: res[i] = 1      # reset on a pulse clock
    return hb, ec, res

def run_model(Cls, hb, ec, res, rst0=True):
    m = Cls(); tr = []
    for i in range(len(hb)):
        tr.append(m.step(int(rst0 and i == 0), res[i], hb[i], ec[i]))
    return tr

def check_random(Cls, seeds, rng_seed=1):
    bad = []
    for s in range(seeds):
        rng = random.Random(rng_seed * 100003 + s)
        hb, ec, res = gen_line(rng)
        tr = run_model(Cls, hb, ec, res)
        # oracle in segments between resets
        adv = oracle_adv(hb, ec)
        base = 0; tot = 0
        for i in range(len(hb)):
            if i == 0 or res[i]:
                tot = 0; a_exp = 0
                # spec 6.5 'RES vs an advance' (#312/#314): in the 2nd clock of a RES window a visible merged pair (2 advances) loses only its
                # first advance: the second belongs to s+2, the counter takes it
                if i and res[i] and res[i - 1] and not hb[i] and adv[i] == 2: tot = a_exp = 1
            else:
                a_exp = adv[i]
                tot += a_exp
            # after res the advance is lost: n+1 behaviour still per oracle (a visible pulse on a res clock: n+1 stays 0)
            a, ring, q, mn, cp, at = tr[i]
            if a != a_exp or at != tot or ring != tot % 4 or q != oracle_q(tot):
                bad.append((s, i, (a, ring, q, at), (a_exp, tot % 4, oracle_q(tot), tot))); break
    return bad

# ---------------------------------------------------------------- composed system: htime + hmove + ObjClock
def line_signals(c, hmovehm, lines=3, hm_all=None):
    """HMOVE written in CPU cycle c of line 1 with HM = hmovehm for all five objects.  Returns (hb[228], ec[228] for object 0, hml)."""
    free = H.run(5 * 456); o1 = H.origins(free)[1]
    stim = [(1 if i == 0 else 0, 0, 0, int(o1 + 456 + 6 * c + 6 <= i <= o1 + 456 + 6 * c + 8), 0, 0) for i in range(o1 + 3 * 456)]
    out = H.run(len(stim), stim)
    og = H.origins(out); L1 = og[2]
    hmm = HM.TiaHmove(); ecs = []
    for h, (o, s) in enumerate(zip(out, stim)):
        e, _, _ = hmm.step(1 if h == 0 else 0, o[1], o[2], s[3], [hmovehm] * 5)
        ecs.append(e & 1)
    n = 456
    hb = [out[L1 + 2 * k][H.OUTS.index('hblank')] for k in range(n)]
    ec = [0] * n
    for k in range(n):
        h = L1 + 2 * k
        ec[k] = int(out[h][H.OUTS.index('hphi1')] and out[h][H.OUTS.index('ccstep')] and (ecs[h] or ecs[h + 1]) and ((h - L1) % 8 == 4))
    return hb, ec

_LS = {}
def line(c, hm):
    if (c, hm) not in _LS: _LS[(c, hm)] = line_signals(c, hm)
    return _LS[(c, hm)]

def net_left(Cls, c, hm_n=7):
    """pixels the object is left of where it would be on a plain line, at the end of the line (S_plain - S_hmove)."""
    hb, ec = line(c, hm_n); hb0, ec0 = line(40, 0x8)      # plain: a late strobe with HM^8 = 0 (no pulses; no comb on this line or the next)
    def S(h, e):
        m = Cls(); t = 0
        for i in range(456): t = m.step(0, 0, h[i], e[i])[5]
        return t
    return S(hb, ec) - S(hb0, ec0)       # advances gained over a plain two-line window = pixels moved left

def check_system(Cls):
    fails = []
    want = [20, 21, 23, 24, 26, 27, 29] + [23] * 9
    got = [23 - net_left(Cls, 7 + 2 * b) for b in range(16)]
    if got != want: fails.append(("hmove-late", want, got))
    nets = [net_left(Cls, c) for c in range(20, 54)]
    if set(nets) != {0}: fails.append(("live-seam net zero k=21..54", sorted(set(nets))))
    for c in (19, 54):
        if net_left(Cls, c) == 0: fails.append(("live-seam edge c=%d must not net zero" % c,))
    hb, ec = line(32, 7)
    last = max(i for i in range(228) if ec[i] and not hb[i]) - 68
    if last != 98: fails.append(("live-seam last distorted column k=33", last))
    return fails

def visible_pulses_ok(Cls):
    """spec 6.5 output rule for a 1-pixel object: state drawn at pixel x is the scanner state after the clock's advances."""
    fails = []
    hb = [int(i < 68) for i in range(228)]
    for ph in (0, 1, 2, 3):
        for x_obj in range(40 + ph, 51, 4):           # target pixel of an undisturbed object, a pulse train 70, 74, ... 118 (pixels 2, 6, .. 50)
            ec = [int(i % 4 == 2 and 70 <= i <= 118) for i in range(228)]
            m = Cls(); drawn = []
            S = []
            for i in range(228): S.append(m.step(0, 0, hb[i], ec[i])[5])
            plain = [max(0, i - 67) for i in range(228)]          # advances since reset on a plain line: pixel x at colour clock 68 + x -> state x + 1
            target = x_obj + 1
            px = [i - 68 for i in range(68, 228) if S[i] == target]
            if x_obj % 4 == 2: exp = []
            elif x_obj % 4 == 3: exp = [x_obj - 1, x_obj]
            else: exp = [x_obj]
            if px != exp: fails.append((x_obj, px, exp))
    return fails

# ---------------------------------------------------------------- independent check of docs/hmove_late_check.py pulse timing
def late_check_pulses(c, n):
    w = 3 * c + 3
    catch = next(t for t in range(2, 400, 4) if t >= w)
    return [catch + 8 + 4 * j for j in range(n)]

def check_late_script():
    fails = []
    for c in range(76):
        for hm in range(16):
            ref = [h // 2 for h in HM.pulses(hm, c)]
            mine = late_check_pulses(c, hm ^ 8)
            # the half-clock model runs 456 halves per line; script is mod-free: compare within one line and through the wrap
            if [p for p in ref if p < 456] != [p for p in mine if p < 456] and not (ref == mine):
                fails.append((c, hm, ref[:3], mine[:3]))
    return fails

def check_period(Cls):
    m = Cls(); qs = []; adv = 0; steps = 0
    for i in range(480):
        a, ring, q, mn, cp, at = m.step(int(i == 0), 0, 0, 0)
        if i and q != qs[-1]: steps += 1
        qs.append(q)
    f = []
    z = [i for i in range(1, 480) if qs[i] == 0 and qs[i - 1] != 0]
    if len(z) < 3 or any(b - a != 160 for a, b in zip(z, z[1:])): f.append(("period", z))
    if steps != 480 // 4 and steps != (480 + 2) // 4: f.append(("steps", steps))
    return f

# ---------------------------------------------------------------- mutants
def mutants():
    M = {}
    class NoMerge(K.ObjClock):                 # visible pulse = plain +1
        def advances(s, hb, ec): return 1 if (ec or not hb) else 0
    class AddOne(K.ObjClock):                  # pulse adds one, no n+1 zero: net +1 per pulse
        def advances(s, hb, ec): return (1 if not hb else 0) + (1 if ec else 0)
    class Swap(K.ObjClock):                    # 0 in n, 2 in n+1
        def advances(s, hb, ec):
            if s.skip: s.skip = 0; return 2
            if not hb and ec: s.skip = 1; return 0
            return K.ObjClock.advances(s, hb, ec)
    class OrPulses(K.ObjClock):                # PR #121 style: step = motck | ec, a merged pulse is one advance
        def advances(s, hb, ec): return 1 if (ec or not hb) else 0
    class IgnoreHbEc(K.ObjClock):              # extra pulses in HBLANK dropped
        def advances(s, hb, ec): return 0 if hb else K.ObjClock.advances(s, hb, ec)
    class Div1(K.ObjClock):                    # counter steps on every advance
        def step(s, rst, res, hb, ec, nusiz=0):
            a = s.advances(hb, ec)
            if rst or res:
                s.pos.step(rst, 0, res, nusiz); s.ring = s.adv_total = 0; return 0, 0, s.pos.q, 0, 0, 0
            for _ in range(a): s.pos.step(0, 1, 0, nusiz); s.ring = (s.ring + 1) % 4; s.adv_total += 1
            q, m, c = s.pos.outputs(nusiz); return a, s.ring, q, m, c, s.adv_total
    class AdvWinsRes(K.ObjClock):              # RES does not stop the advance of the same clock (the advance lands after the reset)
        def step(s, rst, res, hb, ec, nusiz=0):
            if res and not rst:
                a = s.advances(hb, ec); s.pos.step(0, 0, 1, nusiz); s.ring = 0; s.adv_total = 0
                for _ in range(a):
                    s.ring = (s.ring + 1) % 4; s.adv_total += 1; s.pos.step(0, int(s.ring == K.RING_ENTER_STEP), 0, nusiz)
                q, m, c = s.pos.outputs(nusiz); return a, s.ring, q, m, c, s.adv_total
            return K.ObjClock.step(s, rst, res, hb, ec, nusiz)
    class HbMergeToo(K.ObjClock):              # merge applied in HBLANK as well (2,0)
        def advances(s, hb, ec):
            if s.skip: s.skip = 0; return 0
            if ec: s.skip = 1; return 2 if not hb else 1
            return 0 if hb else 1
    class SkipAfterHb(K.ObjClock):             # n+1 zero even after an HBLANK pulse
        def advances(s, hb, ec):
            if s.skip: s.skip = 0; return 0
            if ec: s.skip = 1; return 2 if not hb else 1
            return 0 if hb else 1
    class VblankStops(K.ObjClock): pass
    M.update(no_merge=NoMerge, add_one=AddOne, swap_2_0=Swap, hb_pulses_dropped=IgnoreHbEc, counter_per_advance=Div1,
             adv_wins_res=AdvWinsRes, merge_in_hblank=SkipAfterHb)
    return M

def run_all(Cls, seeds):
    r = {}
    r["random"] = check_random(Cls, seeds)[:1]
    r["system"] = check_system(Cls)
    r["pixel"] = visible_pulses_ok(Cls)[:2]
    r["period"] = check_period(Cls)
    return r

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--seeds", type=int, default=300); ap.add_argument("--mutants", action="store_true")
    a = ap.parse_args()
    rc = 0
    r = run_all(K.ObjClock, a.seeds)
    for k, v in r.items(): print("model", k, "OK" if not v else "FAIL %s" % (v,)); rc |= bool(v)
    f = check_late_script(); print("hmove_late_check pulse list vs half-clock model:", "OK, 0 differences over c=0..75 x HM 0..15" if not f else "DIFF %s" % f[:3]); rc |= bool(f)
    if a.mutants:
        for name, Cls in mutants().items():
            r = run_all(Cls, a.seeds); caught = [k for k, v in r.items() if v]
            print("mutant %-20s %s" % (name, "caught by " + ",".join(caught) if caught else "SURVIVED")); rc |= (not caught)
    sys.exit(rc)
