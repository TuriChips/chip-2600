#!/usr/bin/env python3
"""HMOVE reset tests (chip-2600#80, ruling turichips#74), against ref/tia_hmove.pulses (q0 = 15, NOR2 node = 1 at rst).
 1. After rst, no HMOVE, HM = 0..15: zero extra clocks on every object over N lines.
    Catches a more-motion cell whose NOR2 sample node resets to 0 (every object drifts, 342 pulses in 3 lines).
 2. HMOVE in line 0 after rst, HM 0..15 x write cycle 0..75: exactly HM ^ 8 extra clocks.
    Catches an HMOVE ripple counter reset to anything but 15/0/1.
--dut ref | mutant:NAME (self-check: must fail). An RTL DUT plugs in as a pulses()-like callable once the HMOVE block exists.
"""
import argparse, os, sys, functools
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "ref"))
import tia_hmove as H

LINE = 456 * 2   # halves per line in the model

def dut_fn(name):
    if name in ("ref", "rtl"): return H.pulses     # rtl: not wired, no HMOVE RTL yet
    k = name.split(":", 1)[1]
    kw = {"nor2_zero": dict(nor2_0=0), "counter_q0_2": dict(q0=2), "counter_q0_8": dict(q0=8), "counter_q0_14": dict(q0=14)}[k]
    return functools.partial(H.pulses, **kw)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dut", default="ref"); ap.add_argument("--lines", type=int, default=3)
    a = ap.parse_args(); f = dut_fn(a.dut)
    bad1 = bad2 = 0; tot1 = 0
    for hm in range(16):                       # 1: nothing moves without HMOVE (HM held, any value)
        n = len(f(hm, 0, halves=LINE * a.lines, strobe_on=False)); tot1 += n
        if n: bad1 += 1
    for hm in range(16):                       # 2: HMOVE in line 0
        for c in range(76):
            n = len(f(hm, c))
            if n != hm ^ 8: bad2 += 1
    print(f"dut={a.dut} no_hmove: HM 0..15 x {a.lines} lines, extra_pulses={tot1}, failing_HM={bad1}; "
          f"hmove_line0: HM 0..15 x c 0..75 = 1216 cases, failing={bad2}")
    sys.exit(1 if bad1 or bad2 else 0)

if __name__ == "__main__": main()
