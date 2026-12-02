#!/usr/bin/env python3
"""tests/random/a2600/run_cpu.py (Beru, chip-2600#149): CPU-level random check.  Compares the per-cycle bus trace (A15..A0, R/W, write data) of
rtl/cpu/m6502.v (ce = 1) against ref/m6507.py on random programs with random RDY, 4 KB RAM below a 4 KB ROM.  Establishes that the CPU part
of the board reference matches the RTL (spec D3, D6) before the board-level compare means anything.

  python3 tests/random/a2600/run_cpu.py [--seeds N] [--cycles N] [--first S] [--rdy P] [--show]
"""
import argparse, os, random, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, "ref"))
import gen
from m6507 import Cpu
BUILD = os.path.join(ROOT, "build", "a2600"); os.makedirs(BUILD, exist_ok=True)


def build_tb():
    out = os.path.join(BUILD, "tb_cpu.vvp")
    srcs = [os.path.join(ROOT, "rtl", "cpu", f) for f in sorted(os.listdir(os.path.join(ROOT, "rtl", "cpu"))) if f.endswith(".v")]
    r = subprocess.run(["iverilog", "-g2012", "-o", out, os.path.join(HERE, "tb_cpu.sv")] + srcs, capture_output=True, text=True)
    if r.returncode: print(r.stderr); sys.exit(2)
    return out


def model_trace(mem, rdyv, n):
    cpu = Cpu()
    tr = []
    for i in range(n):
        a, rw, d = cpu.req()
        if rw == 0:
            tr.append((i, a, 0, d))
            if not a & 0x1000: mem[a & 0x1FFF] = d
            cpu.done(0)
        else:
            tr.append((i, a, 1, 0))
            if rdyv[i] or cpu.nohalt: cpu.done(mem[a & 0x1FFF])
    return tr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20); ap.add_argument("--cycles", type=int, default=4000)
    ap.add_argument("--first", type=int, default=1); ap.add_argument("--rdy", type=float, default=0.3); ap.add_argument("--show", action="store_true")
    ap.add_argument("--no-reset-cmp", action="store_true", help="skip the first 7 cycles (reset sequence)")
    o = ap.parse_args()
    vvp = build_tb(); bad = 0
    for seed in range(o.first, o.first + o.seeds):
        rng = random.Random(seed)
        rom, ops = gen.build(rng, 'cpu', 300)
        ram = [rng.randrange(256) for _ in range(4096)]
        mem = ram + list(rom)
        rdyv = [1 if rng.random() > o.rdy else 0 for _ in range(o.cycles)]
        mf, rf, of = [os.path.join(BUILD, "cpu_%d.%s" % (seed, e)) for e in ("mem", "rdy", "out")]
        open(mf, "w").write("\n".join("%02x" % b for b in mem) + "\n")
        open(rf, "w").write("\n".join("%d" % b for b in rdyv) + "\n")
        r = subprocess.run(["vvp", vvp, "+MEM=" + mf, "+RDY=" + rf, "+OUT=" + of, "+N=%d" % o.cycles], capture_output=True, text=True)
        if r.returncode or "need" in r.stdout: print(r.stdout, r.stderr); sys.exit(2)
        rtl = []
        for l in open(of):
            i, a, rw, d = l.split(); rtl.append((int(i), int(a, 16), int(rw), int(d, 16)))
        mod = model_trace(list(mem), rdyv, o.cycles)
        lo = 7 if o.no_reset_cmp else 0
        diff = next((k for k in range(lo, o.cycles) if rtl[k] != mod[k]), None)
        if diff is None:
            print("seed %d: %d cycles, 0 differences" % (seed, o.cycles))
        else:
            bad += 1
            print("seed %d: DIFF at cycle %d  rtl=%s model=%s" % (seed, diff, rtl[diff], mod[diff]))
            if o.show:
                for k in range(max(0, diff - 8), diff + 3): print("   %d rdy=%d rtl=%s model=%s" % (k, rdyv[k], rtl[k], mod[k]))
    print("%d of %d seeds differ" % (bad, o.seeds)); return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
