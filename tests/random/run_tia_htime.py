#!/usr/bin/env python3
"""Random horizontal-timing harness (chip-2600#97): tia_htime (Zura, chip-2600#93) vs ref/tia_htime.py, every output on every half CLK.

  --dut ref | --dut mutant:NAME | --dut rtl     (rtl: iverilog on a generated TB + rtl/control/tia_htime.v and the files in --rtl)
Settings that match Zura's header (PR #93): --strobe 1 --pulse-pos 2 --rsync-level  (wsync_s / hmove_s one-tick pulses, rsyn a 3-half level).
  --pulse-pos 0|1 moves the pulse inside the window; --strobe 3 holds wsync/hmove for the whole window.  --poweron: D7 random state.
The model clock is one HALF colour clock (D2): `clk` = one half, 456 per line.
Stimulus per half (hex): rst wsync rsync hmove vsync vblank.  Writes happen only at CPU write opportunities: the model's own Phi2 falls
(phi0 1 -> 0).  A write holds its strobe for --strobe halves (default 3 = the spec 4.2 window, Phi2 low after the fall; 1 = a one-half
pulse at --pulse-pos of the window).  Per opportunity: nothing (default), or WSYNC / HMOVE / RSYNC (RSYNC rarer), and VSYNC /
VBLANK D1 toggle.  Rare rst.  Power-on (D7): without --poweron the run starts from the spec 5 reset state (reset tick = half 0, CLK = 1, ring 00); with --poweron the
reset tick is followed by a random ring phase, CLK level, counter (any of 64 states, ERR included) and divider state, forced into
the RTL by hierarchical writes. Every half from the reset tick on is compared (--skip N drops the first N).
Excluded by default, reported with --overlap: an RSYNC whose window's last half falls in SHB (c = 75 [check]).  WSYNC/HMOVE at c = 0, 74, 75 are
included since spec #104 (6.3, 6.6) and are also run as DIRECTED cases (every c = 0..75, below), because random seeds rarely hit them.
Compared per half: all 15 of tia_htime.OUTS (phi0 hphi1 hphi2 shb hblank hsync syn blk rdy aphi1 aphi2 cntd q ccstep hmove_lat).  Not compared:
cburst (its reset value is a choice, D4) and ce.  CNTD's phase is [check] (spec 4.1): --waive cntd drops it.
RTL port names default to the issue's list (PORTS below); override with --ports file.json {"model signal": "rtl port"}.
Independent checks on the DUT trace (shared no code with the model), on a free run: line = 456 halves between SHB rises, HSYNC 16 CLK,
Phi2 falls at origin + 6k.  (The RSYNC origin +6c+12 is checked in ref/rsync_origin.py and by the model compare.)
"""
import argparse, copy, json, os, random, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "ref"))
import tia_htime as M

PORTS = {"phi0": "phi0", "hphi1": "hphi1", "hphi2": "hphi2", "shb": "shb", "hblank": "hblank", "hsync": "hsync", "syn": "syn",
         "blk": "blk", "rdy": "rdy", "aphi1": "aphi1", "aphi2": "aphi2", "cntd": "cntd", "q": "q", "ccstep": "ccstep", "hmove_lat": "hmove_lat"}
IN_PORTS = {"wsync": "wsync_s", "rsync": "rsyn", "hmove": "hmove_s", "vsync": "vsync", "vblank": "vblank"}   # vblank = VBLANK D1 (1 bit); rsyn is a LEVEL (3-half window)
WIDTH = {"q": 6}
DEFAULT_SYNC_FIELDS = None
MUTANTS = ["ring_steps_odd", "no_hmove_comb", "rsync_ignored", "wsync_never_released", "end_no_reset",
           "syn_and", "aphi1_no_lrhb", "blk_ignores_vblank", "count_58",
           "hml_strobe_direct", "hml_shb_wins", "wsync_ignores_shb"]


class Mut(M.TiaHtime):
    kind = None

    def step(self, rst, wsync, rsync, hmove, vsync, vblank):
        k = self.kind
        if k == "rsync_ignored": rsync = 0
        if k == "no_hmove_comb": hmove = 0
        old = self.wl
        r = super().step(rst, wsync, rsync, hmove, vsync, vblank)
        if k == "hml_strobe_direct" and hmove and not rst:     # the pre-#104 reading: the strobe sets the blank latch itself
            self.hml = 1; r = self.outputs(vsync, vblank)
        if k == "wsync_ignores_shb" and wsync and not rst:     # SHB does not gate the WSYNC window
            self.wl = 1; r = self.outputs(vsync, vblank)
        if k == "wsync_never_released" and old and not self.wl and not rst:
            self.wl = 1
            r = self.outputs(vsync, vblank)
        return r

    def outputs(self, vsync, vblank):
        o = list(super().outputs(vsync, vblank)); k = self.kind
        I = {n: i for i, n in enumerate(M.OUTS)}
        if k == "syn_and": o[I["syn"]] = int(bool(o[I["hsync"]] and vsync))
        if k == "blk_ignores_vblank": o[I["blk"]] = o[I["hblank"]]
        if k == "aphi1_no_lrhb" and self.q == M.state(19): o[I["aphi1"]] = 0   # the LRHB box output (one box after count 18)
        return tuple(o)


def make_model(kind):
    if kind is None: return M.TiaHtime()
    m = Mut(); m.kind = kind
    if kind == "hml_shb_wins": m.SEC_WINS = False      # c = 74 tie resolved as clear
    if kind in ("count_58", "end_no_reset"):
        # END decode one state late (58 states per line) / never decoded
        old = m.step
        def step(*a):
            saved = M.END
            M.END = M.state(57) if kind == "count_58" else -1
            try: return old(*a)
            finally: M.END = saved
        m.step = step
    if kind == "ring_steps_odd":
        old = m.step
        def step(rst, *a):
            if not rst and m.h % 2 == 1: m.ring = (1 - m.ring[1], m.ring[0])   # ring also steps on odd halves: runs twice as fast
            return old(rst, *a)
        m.step = step
    return m


def gen_stim(rng, n, args, p_op, p_rs, p_rst, warm, pwr=None):
    """Model-driven: the write window of a CPU cycle starts at the half in which the model's phi0 falls (Phi2 low after the fall)."""
    m = M.TiaHtime(); stim = []; prev_phi = None; left = 0; cur = (0, 0, 0); last_hm = -10**9; vs = vb = 0; wlen = args.strobe
    for h in range(n):
        rst = int(h == 0 or rng.random() < p_rst)
        newwin = None
        # the model's phi0 as it is NOW (before this half's step) tells whether this half starts a window: it falls in this half
        # <=> prev_phi == 1 and the step's own phi0 == 0. Peek one step ahead on a copy with no strobe.
        peek = copy.copy(m).step(rst, 0, 0, 0, vs, vb)
        if rst == 0 and prev_phi == 1 and peek[0] == 0 and h > warm and left == 0:
            r = rng.random()
            if r < p_op:
                reg = rng.choices(("wsync", "hmove", "rsync"), weights=(4, 4, 8 * p_rs + 0.0001))[0]
                cur = (int(reg == "wsync"), int(reg == "rsync"), int(reg == "hmove"))
                if reg == "hmove" and h - last_hm < 6 * args.hmove_gap: cur = (0, 0, 0)   # real 6502 writes are >= 3 cycles apart (STA zp)
                left = 3 if any(cur) else 0
                if cur[2]: last_hm = h
                # exclusion: SHB high in the window's last half (c = 75 and the SHB tie)
                if not args.overlap and cur[1]:
                    t = copy.copy(m)
                    sh = 0
                    for j in range(3):
                        sh = t.step(0, 0, 0, 0, vs, vb)[M.OUTS.index("shb")]
                    if sh: cur = (0, 0, 0); left = 0
            if rng.random() < 0.3: vs ^= 1
            if rng.random() < 0.3: vb ^= 1
        if left > 0:
            idx = 3 - left
            on = idx == args.pulse_pos if wlen == 1 else True
            w, rs_, hm = (cur[0] and on, cur[1] and (True if args.rsync_level else on), cur[2] and on)
            left -= 1
        else:
            w = rs_ = hm = 0
        row = [rst, int(bool(w)), int(bool(rs_)), int(bool(hm)), vs, vb]
        stim.append(row)
        o = m.step(*row)
        if h == 0 and pwr:
            m.poweron(*pwr); o = m.outputs(row[4], row[5])
        prev_phi = o[0]
    return stim


def trace(stim, kind, pwr=None):
    m = make_model(kind)
    out = []
    for i, r in enumerate(stim):
        o = m.step(*r)
        if i == 0 and pwr:
            m.poweron(*pwr)
            o = m.outputs(r[4], r[5])
        out.append(o)
    return out


def tb_text(ports):
    ins = ["wsync", "rsync", "hmove", "vsync", "vblank"]
    decl = "".join(f"  wire [{WIDTH.get(n, 1) - 1}:0] o_{n};\n" for n in M.OUTS)
    inst = ",\n".join([".clk(clk)", ".rst(rst)"] + [f".{IN_PORTS[n]}({n})" for n in ins] +
                      [f".{ports[n]}(o_{n})" for n in M.OUTS])
    fmt = " ".join("%0h" for _ in M.OUTS)
    args = ", ".join(f"o_{n}" for n in M.OUTS)
    return f"""// Generated by run_tia_htime.py. Stim line (hex): rst wsync rsync hmove vsync vblank. Output: {' '.join(M.OUTS)}, sampled 1 ns after each posedge.
`timescale 1ns/1ps
module tb_tia_htime;
  reg clk=0, rst=0, wsync=0, rsync=0, hmove=0, vsync=0, vblank=0;
{decl}  tia_htime u(
{inst});
  integer fi, fo, n, i, rc; reg [1023:0] sf, of; integer a, b, c, d, e, f;
  reg [255:0] pws; integer pw_p, pw_clk, pw_q, pw_l1t, pw_q1b, pw_m2, pw_q2; reg pwr;
  initial begin
    if (!$value$plusargs("STIM=%s", sf) || !$value$plusargs("OUT=%s", of) || !$value$plusargs("N=%d", n)) begin $display("need +STIM +OUT +N"); $finish; end
    fi=$fopen(sf,"r"); fo=$fopen(of,"w");
    pwr = 0;
    if ($test$plusargs("PWR")) begin pwr = 1; rc = $value$plusargs("PWR=%s", pws); rc = $sscanf(pws, "%d,%d,%d,%d,%d,%d,%d", pw_p, pw_clk, pw_q, pw_l1t, pw_q1b, pw_m2, pw_q2); end
    for (i=0;i<n;i=i+1) begin
      rc=$fscanf(fi,"%h %h %h %h %h %h\\n", a, b, c, d, e, f);
      rst=a; wsync=b; rsync=c; hmove=d; vsync=e; vblank=f;
      #5 clk=1; #1
      if (i == 0 && pwr) begin   // D7 power-on: overwrite Zura's reset state with a random one (internal names from tia_htime.v)
        u.p = pw_p; u.clk_r = pw_clk; u.u_cnt.q = pw_q; u.l1t = pw_l1t; u.q1b = pw_q1b; u.m2 = pw_m2; u.q2 = pw_q2; #1;
        $fwrite(fo, "{fmt}\\n", {args}); #3 clk=0;
      end else begin
      $fwrite(fo, "{fmt}\\n", {args});
      #4 clk=0; end
    end
    $fclose(fo); $finish;
  end
endmodule
"""


def run_rtl(tag, stim, args, ports, pwr=None):
    bd = os.path.join(ROOT, "build"); os.makedirs(bd, exist_ok=True)
    sf, of, vvp, tb = (os.path.join(bd, f"htime_{tag}.{e}") for e in ("stim", "out", "vvp", "sv"))
    with open(tb, "w") as f: f.write(tb_text(ports))
    with open(sf, "w") as f:
        for r in stim: f.write(" ".join("%x" % x for x in r) + "\n")
    with open(tb, "w") as f: f.write(tb_text(ports))
    srcs = [os.path.join(ROOT, x) for x in args.rtl]
    subprocess.run(["iverilog", "-g2005", "-o", vvp, tb] + srcs, check=True)
    pw = [f"+PWR={','.join(str(x) for x in (pwr[0], pwr[1], pwr[2], *pwr[3]))}"] if pwr else []
    subprocess.run(["vvp", "-n", vvp, f"+STIM={sf}", f"+OUT={of}", f"+N={len(stim)}"] + pw, check=True, stdout=subprocess.DEVNULL)
    with open(of) as f:
        return [tuple(int(x, 16) for x in line.split()) for line in f]


def structural(out):
    """Checks on a free run (reset, no writes) that share no code with the model."""
    bad = []
    shb = [o[M.OUTS.index("shb")] for o in out]; hs = [o[M.OUTS.index("hsync")] for o in out]
    ph = [o[0] for o in out]
    ups = [t for t in range(1, len(shb)) if shb[t] and not shb[t - 1]]
    if len(ups) < 3: return ["fewer than 3 SHB rises in a free run"]
    for a, b in zip(ups[1:], ups[2:]):
        if b - a != 456: bad.append(f"line {b - a} halves between SHB rises")
    o = ups[1]
    runs, st = [], None
    for t in range(o, o + 456):
        if hs[t] and st is None: st = t
        if not hs[t] and st is not None: runs.append((st - o, t - o)); st = None
    if runs != [(40, 72)]: bad.append(f"HSYNC halves {runs}, want [(40, 72)] = CLK 20..36")
    falls = [t - o for t in range(o, o + 456) if ph[t - 1] and not ph[t]]
    if falls != list(range(0, 456, 6)): bad.append(f"phi0 falls {falls[:4]}..., want 6k")
    return bad


def seg_on(seg, x, reg): return bool(seg[x][reg])


def directed(a, get):
    """Directed HMOVE / WSYNC at every CPU cycle c = 0..75 of one line (chip-2600#106).  One concatenated run: each case is a reset, a free run,
    and one strobe in line L.  Expected results are written from spec 6.3 / 6.6 and checked on the DUT trace itself (no model code):
      HMOVE at c: comb (HBLANK ends at CLK 76, not 68) on line L for c <= 19, on line L+1 for c = 74, 75, nowhere for 20..73.
      WSYNC at c: RDY low from the write window's first non-SHB half to the next SHB (c = 0: CLK 4 to the next line, a full line), never low for c = 75.
    Returns (list of failures, trace compare diffs vs ref)."""
    free = [[1, 0, 0, 0, 0, 0]] + [[0, 0, 0, 0, 0, 0]] * (5 * 456)
    f = get("dfree", free)
    shb = [o[M.OUTS.index("shb")] for o in f]
    ups = [t for t in range(1, len(shb)) if shb[t] and not shb[t - 1]]
    O = ups[1]; n = O + 4 * 456
    hbi, rdi = M.OUTS.index("hblank"), M.OUTS.index("rdy")
    def fall(tr, o):      # first half in [o+8, o+456) with HBLANK = 0, relative to o
        for t in range(o + 8, o + 456):
            if not tr[t][hbi]: return t - o
        return None
    base = fall(f, O)
    bad = []
    if base != 136: bad.append(f"free-run HBLANK falls at half {base}, want 136 (CLK 68)")
    cases = []
    for reg in (1, 3):                # stim column: 1 = wsync, 3 = hmove
        for c in range(76):
            win = [O + 6 * c + 6 + j for j in range(3)]
            on = win if a.strobe == 3 else [win[a.pulse_pos]]
            seg = [[1 if t == 0 else 0, 0, 0, 0, 0, 0] for t in range(n)]
            for t in on: seg[t][reg] = 1
            cases.append((reg, c, seg))
    stim = [r for _, _, seg in cases for r in seg]
    out = get("dir", stim)
    ref = trace(stim, None)
    diffs = sum(1 for x, y in zip(ref, out) for u, v in zip(x, y) if u != v)
    for i, (reg, c, seg) in enumerate(cases):
        tr = out[i * n:(i + 1) * n]
        if reg == 3:
            t = [x for x in range(n) if seg_on(seg, x, reg)][0] - O          # first half of the strobe, relative to the origin
            f0, f1, f2 = fall(tr, O), fall(tr, O + 456), fall(tr, O + 912)
            # caught at the HPHI1 (half 8m+4/5): SEC 2 CLK later; the comb needs it set before the HB DL samples RHB (CLK 66 = half 132).
            # Same line iff the strobe is on by half 125 (c <= 19); next line iff caught at/after the HPHI1 at CLK 226 (half 446) (c = 74, 75).
            want = (152 if t <= 125 else 136, 152 if 446 <= t <= 460 else 136, 136)
            if (f0, f1, f2) != want: bad.append(f"HMOVE c={c}: HBLANK falls (line L, L+1, L+2) = {(f0, f1, f2)}, want {want}")
        else:
            low = [t for t in range(O, O + 912) if not tr[t][rdi]]
            t = [x for x in range(O + 8, O + 456) if seg_on(seg, x, reg)][:1]   # first strobe half outside SHB (CLK 0-4 of line L); later-line SHB writes are ignored
            want = list(range(t[0], O + 456)) if t else []
            if low != want: bad.append(f"WSYNC c={c}: RDY low halves {low[:1]}..{low[-1:]} ({len(low)}), want {want[:1]}..{want[-1:]} ({len(want)})")
    # HMOVE CHAINS inside SEC's step (chip-2600#321, #322): HMOVE in consecutive cycles c .. c+k-1, k = 2 and 4, c = 0..74 (back-to-back STA writes;
    # 6502 writes are >= 3 cycles apart, so this is the --hmove-gap 0 case made directed).  Compared with the model on every half of every output
    # (spec 6.6: a strobe while SEC is set is ignored).  Measured on the pre-#322 RTL (5173179^): k = 2 shows NO diff at these outputs (the pair
    # bug at c = 73 is visible only through tia_hmove, see run_tia_hmove_pair.py), k = 4 differs on hmove_lat at c = 71.
    pairs = []; tags = []
    for k in (2, 4):
        for c in range(75):
            seg = [[1 if t == 0 else 0, 0, 0, 0, 0, 0] for t in range(n)]
            for cc in range(c, c + k):
                win = [O + 6 * cc + 6 + j for j in range(3)]
                for t in (win if a.strobe == 3 else [win[a.pulse_pos]]): seg[t][3] = 1
            pairs.append(seg); tags.append((k, c))
    pstim = [r for seg in pairs for r in seg]
    pout = get("dpair", pstim)
    pref = trace(pstim, None)
    pbad = [tags[i] for i in range(len(pairs)) if any(x != y for x, y in zip(pref[i * n:(i + 1) * n], pout[i * n:(i + 1) * n]))]
    if pbad: bad.append(f"HMOVE chain (length, first cycle) differs from the model at {pbad}")
    return bad, diffs, len(cases) + len(pairs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=100); ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--halves", type=int, default=12000); ap.add_argument("--dut", default="ref")
    ap.add_argument("--strobe", type=int, choices=(1, 3), default=3); ap.add_argument("--overlap", action="store_true")
    ap.add_argument("--pulse-pos", type=int, choices=(0, 1, 2), default=2); ap.add_argument("--rsync-level", action="store_true")
    ap.add_argument("--poweron", action="store_true", help="D7: random ring phase, CLK, counter (incl. ERR) and divider at power-on (RTL: hierarchical write to tia_htime.p/clk_r/u_cnt.q/l1t..q2)")
    ap.add_argument("--hmove-gap", type=int, default=3, help="min CPU cycles between HMOVE writes (default 3, the real minimum, STA zp). 0 = any: finds an RTL difference when a strobe overlaps SEC (see README)")
    ap.add_argument("--skip", type=int, default=0); ap.add_argument("--waive", default="")
    ap.add_argument("--rtl", nargs="*", default=["rtl/control/tia_htime.v", "rtl/control/tia_hdec.v", "rtl/datapath/tia_poly6.v"])
    ap.add_argument("--ports"); ap.add_argument("--syn", default="or")
    a = ap.parse_args()
    M.TiaHtime.SYN_MODE = a.syn
    M.TiaHtime.VBL_DELAY = 2          # the RTL delays VBLANK D1 2 ticks inside tia_htime (spec 6.2, #183); ref/tia.py delays it outside
    ports = dict(PORTS)
    if a.ports: ports.update(json.load(open(a.ports)))
    waive = set(x for x in a.waive.split(",") if x)
    kind = None if a.dut in ("ref", "rtl") else a.dut.split(":", 1)[1]
    get = (lambda tag, st, pwr=None: run_rtl(tag, st, a, ports, pwr)) if a.dut == "rtl" else (lambda tag, st, pwr=None: trace(st, kind, pwr))
    free = [[1, 0, 0, 0, 0, 0]] + [[0, 0, 0, 0, 0, 0]] * (5 * 456)
    sb = structural(get("free", free))
    for b in sb: print("structural:", b)
    db, dd, dn = directed(a, get)
    for b in db: print("directed:", b)
    print(f"directed cases={dn} (HMOVE and WSYNC, c = 0..75, and HMOVE chains of 2 and 4) failures={len(db)} diffs_vs_ref={dd}")
    tot = bad = 0; writes = {"wsync": 0, "rsync": 0, "hmove": 0}; per = {n: 0 for n in M.OUTS}; origins = 0; vtog = 0
    for sd in range(a.seed0, a.seed0 + a.seeds):
        rng = random.Random(sd)
        p_op = rng.choice((0.1, 0.3, 0.6)); p_rs = rng.choice((0.0, 0.05, 0.2)); p_rst = rng.choice((0.0, 0.0005)); warm = rng.randrange(0, 2 * 456)
        pwr = (rng.randrange(4), rng.randrange(2), rng.randrange(64), [rng.randrange(2) for _ in range(4)]) if a.poweron else None
        stim = gen_stim(rng, a.halves, a, p_op, p_rs, p_rst, warm, pwr)
        ref = trace(stim, None, pwr)
        dut = get(f"s{sd}", stim, pwr)
        for p, r in zip([[0] * 6] + stim, stim):
            for i, n in ((1, "wsync"), (2, "rsync"), (3, "hmove")): writes[n] += int(r[i] and not p[i])
            vtog += int(r[4] != p[4]) + int(r[5] != p[5])
        origins += sum(1 for p, r in zip(ref, ref[1:]) if r[3] and not p[3])
        diffs = []
        for i in range(a.skip, len(ref)):
            for k, n in enumerate(M.OUTS):
                if n in waive: continue
                if ref[i][k] != dut[i][k]:
                    diffs.append((i, n)); per[n] += 1
        tot += len(diffs)
        if diffs:
            bad += 1; i, n = diffs[0]
            print(f"seed {sd}: {len(diffs)} diffs; first at half {i} on {n}: ref={ref[i]} dut={dut[i]}; stim={stim[i]}")
    print(f"dut={a.dut} seeds={a.seeds} seed0={a.seed0} halves/seed={a.halves} total_halves={a.seeds * a.halves} strobe={a.strobe} overlap={a.overlap} "
          f"writes wsync/rsync/hmove={writes['wsync']}/{writes['rsync']}/{writes['hmove']} vsync+vblank_toggles={vtog} SHB_rises={origins} "
          f"structural_fails={len(sb)} seeds_with_diffs={bad} diffs={tot} by_signal={ {k: v for k, v in per.items() if v} }")
    sys.exit(1 if tot or sb or db or dd else 0)

if __name__ == "__main__":
    main()
