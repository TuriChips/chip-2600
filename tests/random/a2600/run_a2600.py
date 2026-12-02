#!/usr/bin/env python3
"""tests/random/a2600/run_a2600.py (Beru, chip-2600#149): the C8-equivalent system random test (spec 8.2): random 6507 programs (tests/random/a2600/gen.py)
run on rtl `a2600` (rtl/top.v) and on the board model (ref/a2600.py), compared every model tick on every output port: syn blk lum col aud0 aud1, and
the CPU-bus taps a[12:0], d, rw in the last Phi2-high tick of every CPU cycle (the only tick where they are defined, spec 4.3 C2).

  python3 tests/random/a2600/run_a2600.py [--seeds N] [--ticks N] [--first S] [--show] [--model-only] [--poweron]
--model-only  run the model only and print what the programs exercise (coverage of the stimulus), no RTL needed
--poweron     D7: random power-on state for the MODEL (TIA phases and counters, RIOT RAM/timer).  The RTL gets the same state only through
              hierarchical deposits, which need the names in Zura's top (not in this file yet): until then every RTL run is from the reset state,
              so --poweron is model-only and D7 is NOT covered by a documented RTL run.
Big runs through `heavy`:  heavy python3 tests/random/a2600/run_a2600.py --seeds 200 --ticks 60000
"""
import argparse, os, random, subprocess, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import a2600, gen
BUILD = os.path.join(ROOT, "build", "a2600"); os.makedirs(BUILD, exist_ok=True)
PORTS = ("syn", "blk", "lum", "col", "aud0", "aud1")
TAPS = ("tap_a", "tap_d", "tap_rw")


def run_model(rom, ticks, rng=None, poweron=False):
    b = a2600.Board(rom, rng, poweron)
    outs = [b.step() for _ in range(ticks)]
    # taps are defined in the last Phi2-high tick of a cycle: tick t with phi0[t] = 1 and phi0[t + 1] = 0
    for t in range(len(outs)):
        outs[t]['tap_ok'] = int(t + 1 < len(outs) and outs[t]['phi0'] == 1 and outs[t + 1]['phi0'] == 0 and not outs[t]['rst'])
    return b, outs


def coverage(b, outs, rom):
    c = collections.Counter()
    for (t, a, rw, val, halted) in b.log:
        reg = a2600.Board.region(a)
        c[reg + (" read" if rw else " write")] += 1
        if halted: c["halted read (RDY low)"] += 1
        if reg == 'tia' and not rw: c["tia write $%02x" % (a & 0x3F)] += 1
    c["ticks with lum != 0"] = sum(1 for o in outs if o['lum'])
    c["ticks with audio != 0"] = sum(1 for o in outs if o['aud0'] or o['aud1'])
    return c


def build(rtl_dir):
    files = [l.strip() for l in open(os.path.join(rtl_dir, "rtl", "files.f")) if l.strip() and not l.startswith("#")]
    out = os.path.join(BUILD, "tb_a2600.vvp")
    r = subprocess.run(["iverilog", "-g2012", "-o", out, os.path.join(HERE, "tb_a2600.sv")] + [os.path.join(rtl_dir, f) for f in files], capture_output=True, text=True)
    if r.returncode: print(r.stderr); sys.exit(2)
    return out


def run_rtl(vvp, rom, ticks, tag):
    rf, of = os.path.join(BUILD, "sys_%s.rom" % tag), os.path.join(BUILD, "sys_%s.out" % tag)
    open(rf, "w").write("\n".join("%02x" % x for x in rom) + "\n")
    r = subprocess.run(["vvp", vvp, "+ROM=" + rf, "+OUT=" + of, "+N=%d" % ticks, "+RST=%d" % a2600.Board.RESET_TICKS], capture_output=True, text=True)
    if r.returncode or "need" in r.stdout: print(r.stdout, r.stderr); sys.exit(2)
    rows = []
    for l in open(of):
        f = l.split()
        rows.append(tuple(int(x, 16) if 'x' not in x.lower() else -1 for x in f))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=3); ap.add_argument("--ticks", type=int, default=30000); ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--show", action="store_true"); ap.add_argument("--model-only", action="store_true"); ap.add_argument("--poweron", action="store_true")
    ap.add_argument("--rtl-dir", default=ROOT)
    o = ap.parse_args()
    model_only = o.model_only or o.poweron
    vvp = None
    if not model_only:
        if not os.path.exists(os.path.join(o.rtl_dir, "rtl", "top.v")):
            print("rtl/top.v (module a2600) is not in this tree yet: run with --model-only, or wait for chip-2600#147"); return 3
        vvp = build(o.rtl_dir)
    cov = collections.Counter(); bad = 0
    for seed in range(o.first, o.first + o.seeds):
        rng = random.Random(seed)
        rom, ops = gen.build(rng, 'board', 300)
        b, mod = run_model(rom, o.ticks, random.Random(seed * 7 + 1), o.poweron)
        cov += coverage(b, mod, rom)
        if model_only:
            print("seed %d: model only, %d cycles, %d halted" % (seed, b.cycle, sum(1 for e in b.log if e[4]))); continue
        rtl = run_rtl(vvp, rom, o.ticks, str(seed))
        diffs = collections.defaultdict(list)
        for t in range(min(len(rtl), len(mod))):
            m, r = mod[t], rtl[t]
            for i, n in enumerate(PORTS):
                if r[i] != m[n]: diffs[n].append(t)
            if m['tap_ok']:
                for i, n in enumerate(TAPS):
                    if r[6 + i] != (m[n] if n != 'tap_d' else m[n]): diffs[n].append(t)
        tot = sum(len(v) for v in diffs.values())
        print("seed %d: %d ticks, %d cycles, %d differing (tick, port) pairs%s" % (seed, o.ticks, b.cycle, tot, "" if not tot else "; per port (count, first tick): %s" % {n: (len(v), v[0]) for n, v in diffs.items()}))
        if tot:
            bad += 1
            if o.show:
                first = min(v[0] for v in diffs.values())
                for t in range(max(0, first - 3), first + 4): print("   tick %d rtl=%s model=%s" % (t, rtl[t], tuple(mod[t][k] for k in PORTS + TAPS)))
    print("coverage over %d seeds: %s" % (o.seeds, dict(sorted(cov.items(), key=lambda kv: kv[0]))))
    print("%d of %d seeds differ" % (bad, o.seeds))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
