#!/usr/bin/env python3
"""Random HMOVE harness (chip-2600#97): tia_hmove vs ref/tia_hmove.py (class TiaHmove), (ec[4:0], cnt, sec) every clk.

  --dut ref | --dut mutant:NAME | --dut rtl     (rtl: iverilog tb_tia_hmove.sv + rtl/datapath/tia_hmove.v, Ada, PR #98)
Stimulus per clk (hex): rst hphi1 hphi2 hmove_s hmp0 hmp1 hmm0 hmm1 hmbl.
  --hphi clk : HPHI2 one clk every 4, HPHI1 2 clk later (the PR #98 header: "one CLK wide").  --hphi half : width 2, every 8 (spec 4.2
  in half-CLK units).  Random phase offset per seed.  hmove_s is 1..3 clks wide at random clks, random HM nibbles that are
  REWRITTEN at random clks (live compare, spec 6.6), rare rst.
  Strobes are spaced >= GAP clks (24 HPHI2 periods = a whole 16-step pass + settle) so no second HMOVE lands in a pass: the
  second HMOVE during a pass is [check] in spec 6.6.  --second drops the spacing; the diffs it finds are REPORTED ONLY
  (exit code stays 0 unless the main run also differs).
Independent oracle (shares no code with the model), run on the DUT trace: for one isolated strobe with HM held, the number of
distinct ec[i] pulses in the pass is exactly HM_i ^ 8 (spec 6.6 "Result"), for all 16 HM values on all five objects, every
phase offset and strobe position in a HPHI period.
"""
import argparse, os, random, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "ref"))
import tia_hmove as M

MUTANTS = ["d7_not_inverted", "sec_never_clears_latch", "no_nor2_term", "preset_15_on_sec", "match_off_by_one", "ec_not_gated_by_hphi1",
           "rst_counter_0_nor2_0", "strobe_latch_set_wins"]


class Mut(M.TiaHmove):
    kind = None

    def reset(self):
        super().reset()
        if self.kind == "rst_counter_0_nor2_0":
            self.q = self.qm = 7
            self.nor2 = [0] * 5

    def step(self, rst, h1, h2, s, hm):
        k = self.kind
        if k == "d7_not_inverted": hm = [h ^ 8 for h in hm]
        if k == "match_off_by_one": hm = [(h + 1) & 15 for h in hm]
        if rst:
            self.reset()
        else:
            if h2:
                self.x = self.d1; self.q = self.qm
                self.L = [int(not (n or m)) for n, m in zip(self.nor2, self.md)]
            if k == "sec_never_clears_latch": self.sl |= s          # SEC does not clear the strobe latch
            elif k == "strobe_latch_set_wins": self.sl = int(s or (self.sl and not self.x))
            elif self.x: self.sl = 0
            elif s: self.sl = 1
            if h1:
                z = int(self.q == 15); v = int((not z) or self.x)
                if k == "preset_15_on_sec" and self.x: self.qm = 15
                else:
                    nq, b = 0, v
                    for i in range(4):
                        bit = (self.q >> i) & 1; nq |= (bit ^ b) << i; b &= 1 - bit
                    self.qm = nq
                self.d1 = self.sl
                self.nor2 = [int(not (l or (self.x and k != "no_nor2_term"))) for l in self.L]
                self.md = [int(self.q == 15 - (h ^ 8)) for h in hm]
        ec = sum((int((h1 or k == "ec_not_gated_by_hphi1") and l) << i) for i, l in enumerate(self.L))
        return ec, self.q, self.x


def hphi(period, width, off, n):
    p = []
    for k in range(n):
        ph = (k - off) % period
        p.append((int(period // 2 <= ph < period // 2 + width), int(ph < width)))   # (hphi1, hphi2)
    return p


def gen_stim(rng, n, mode, second):
    period, width = (4, 1) if mode == "clk" else (8, 2)
    off = rng.randrange(period)
    hp = hphi(period, width, off, n)
    gap = 24 * period
    hm = [rng.randrange(16) for _ in range(5)]
    chg = rng.choice((0.0, 0.003, 0.02, 0.1)); rate = rng.choice((0.002, 0.01, 0.05)); rst_p = rng.choice((0.0, 0.001))
    stim, last, left = [], -10 ** 9, 0
    for k in range(n):
        if rng.random() < chg:
            if rng.random() < 0.5: hm[rng.randrange(5)] = rng.randrange(16)
            else: hm = [rng.randrange(16) for _ in range(5)]
        if left == 0 and rng.random() < rate and (second or k - last >= gap):
            left = rng.choice((1, 1, 2, 3)); last = k
        s = int(left > 0); left -= s
        stim.append([int(rng.random() < rst_p), hp[k][0], hp[k][1], s] + list(hm))
    stim[0][0] = 1
    return stim


def oracle_stim(mode, off, pos, n_hm=16):
    """Reset, then for each HM value v (objects get (v + i) & 15): one strobe at a clk of the HPHI period, then a quiet pass."""
    period, width = (4, 1) if mode == "clk" else (8, 2)
    rows, per = [], 28 * period
    hp = hphi(period, width, off, per * n_hm + 8)
    for k in range(len(hp)):
        v = min(k // per, n_hm - 1)
        s = int((k % per) == pos % period + 2)
        rows.append([int(k == 0), hp[k][0], hp[k][1], s] + [(v + i) & 15 for i in range(5)])
    return rows, per


def trace(stim, kind):
    m = Mut() if kind else M.TiaHmove()
    if kind: m.kind = kind
    return [m.step(r[0], r[1], r[2], r[3], r[4:]) for r in stim]


def run_rtl(tag, stim):
    bd = os.path.join(ROOT, "build"); os.makedirs(bd, exist_ok=True)
    sf, of, vvp = (os.path.join(bd, f"hmove_{tag}.{e}") for e in ("stim", "out", "vvp"))
    with open(sf, "w") as f:
        for r in stim: f.write(" ".join("%x" % x for x in r) + "\n")
    subprocess.run(["iverilog", "-g2005", "-o", vvp, os.path.join(HERE, "tb_tia_hmove.sv"),
                    os.path.join(ROOT, "rtl", "datapath", "tia_hmove.v")], check=True)
    subprocess.run(["vvp", "-n", vvp, f"+STIM={sf}", f"+OUT={of}", f"+N={len(stim)}"], check=True, stdout=subprocess.DEVNULL)
    with open(of) as f:
        return [tuple(int(x, 16) for x in line.split()) for line in f]


def oracle(dut, per, n_hm=16):
    """HM_i ^ 8 distinct ec[i] pulses per strobe window (rising edges of ec[i])."""
    bad = []
    for v in range(n_hm):
        seg = dut[v * per:(v + 1) * per]
        for i in range(5):
            want = ((v + i) & 15) ^ 8
            got = sum(1 for a, b in zip([0] + [x[0] >> i & 1 for x in seg], [x[0] >> i & 1 for x in seg]) if b and not a)
            # width > 1 clk pulses are single rising edges; consecutive pulses are 1 HPHI1 apart so always separated by >= 1 clk low
            if got != want: bad.append(f"HM={(v + i) & 15} obj {i}: {got} pulses, want {want}")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=200); ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--clks", type=int, default=6000); ap.add_argument("--dut", default="ref")
    ap.add_argument("--hphi", choices=("clk", "half"), default="clk"); ap.add_argument("--second", action="store_true")
    a = ap.parse_args()
    kind = None if a.dut in ("ref", "rtl") else a.dut.split(":", 1)[1]
    get = (lambda tag, st: run_rtl(tag, st)) if a.dut == "rtl" else (lambda tag, st: trace(st, kind))
    # oracle: every phase offset and strobe position
    ob = []
    period = 4 if a.hphi == "clk" else 8
    for off in range(period):
        for pos in range(period):
            st, per = oracle_stim(a.hphi, off, pos)
            ob += [f"off={off} pos={pos}: {m}" for m in oracle(get(f"orc{off}_{pos}", st), per)]
    for b in ob[:10]: print("oracle:", b)
    tot = bad = 0; pulses = strobes = rewrites = 0
    for sd in range(a.seed0, a.seed0 + a.seeds):
        stim = gen_stim(random.Random(sd), a.clks, a.hphi, a.second)
        ref = trace(stim, None)
        dut = get(f"s{sd}", stim)
        strobes += sum(1 for p, r in zip([[0] * 9] + stim, stim) if r[3] and not p[3])
        rewrites += sum(1 for p, r in zip(stim, stim[1:]) if p[4:] != r[4:])
        pulses += sum(bin(x[0]).count("1") for x in ref)
        diffs = [i for i in range(len(ref)) if ref[i] != dut[i]]
        tot += len(diffs)
        if diffs:
            bad += 1; i = diffs[0]
            print(f"seed {sd}: {len(diffs)} diffs; first at clk {i}: ref={ref[i]} dut={dut[i]}; stim={stim[i]}")
    print(f"dut={a.dut} hphi={a.hphi} seeds={a.seeds} seed0={a.seed0} clks/seed={a.clks} total_clks={a.seeds * a.clks} strobes={strobes} "
          f"hm_rewrites={rewrites} ec_clk_highs={pulses} oracle_fails={len(ob)} seeds_with_diffs={bad} diffs={tot}"
          + (" (second HMOVE allowed: [check], reported only)" if a.second else ""))
    sys.exit(0 if (a.second and not ob) else (1 if tot or ob else 0))

if __name__ == "__main__":
    main()
