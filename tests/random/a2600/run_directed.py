#!/usr/bin/env python3
"""tests/random/a2600/run_directed.py (Beru, chip-2600#160): directed system checks on rtl `a2600` (spec 2.3, #158) with ref/a2600.py as the second opinion.
  1. WSYNC release (spec 6.3, 6.6): `STA WSYNC; STA HMOVE` writes HMOVE in cycle c = 2, i.e. its `cyc` tick is 6*2 + 6 = 18 ticks after the line origin
     (the origin is the tick HBLANK goes high in the RTL's blk output, spec 4.1: blank from CLK 0).  c = 1 is the #158 break 1 (RDY read one tick late).
  2. Input pins vs the `cyc` tick (spec 2.3 `d` on a read cycle): the ROM loops  LDA INPT4 ; LDA SWCHA ; JMP.  INPT4 bit 7 and SWCHA bit 7 fall in one tick T of
     a sweep.  j = (T - first cyc tick) mod 6 = 1..5 (the edge that starts tick 6c + j, j = 6 is the `cyc` tick itself, written j = 0): the RTL's read data must equal
     the model's.  j = 0 is outside the spec (the TIA would see the old value and the RIOT the new one, spec 2.3 Decision): the sweep prints what the RTL does there, as information, and never fails on it.
  python3 tests/random/a2600/run_directed.py [--rtl-dir DIR]
"""
import argparse, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import run_a2600 as R

def rom_of(prog, base=0xF000):
    rom = [0xEA] * 4096
    for i, b in enumerate(prog): rom[base - 0xF000 + i] = b
    rom[0xFFC], rom[0xFFD] = base & 0xFF, base >> 8
    return rom

def check(name, ok, detail=""):
    print("%-4s %s %s" % ("PASS" if ok else "FAIL", name, detail)); return ok

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rtl-dir", default=ROOT); o = ap.parse_args()
    vvp = R.build(o.rtl_dir); ok = True
    # ---- 1. WSYNC release
    rom = rom_of([0x85, 0x02, 0x85, 0x2A, 0x4C, 0x00, 0xF0])            # STA WSYNC; STA HMOVE; JMP $F000
    n = 456 * 8
    rows = R.run_rtl(vvp, rom, n, "wsync"); b, mod = R.run_model(rom, n)
    blk = [t for t in range(1, n) if rows[t][1] == 1 and rows[t - 1][1] == 0]; origin = blk[0] % 456
    res = {}
    for who, f in (("rtl", lambda t: rows[t]), ("model", None)):
        cs = []
        for t in range(40, n):
            if who == "rtl": hit = rows[t][9] == 1 and rows[t][8] == 0 and (rows[t][6] & 0x1FFF) == 0x2A
            else: hit = mod[t]['tap_ok'] and not mod[t]['tap_rw'] and mod[t]['tap_a'] == 0x2A
            if hit: cs.append(((t - origin) % 456 - 6) / 6)
        res[who] = cs
    for who, cs in res.items():
        ok &= check("WSYNC; HMOVE writes at c = 2 (%s)" % who, len(cs) >= 6 and all(c == 2 for c in cs), "origin tick %d, write c values %s" % (origin, sorted(set(cs))))
    # ---- 2. pin edge vs cyc tick
    rom = rom_of([0xA5, 0x0C, 0xAD, 0x80, 0x02, 0x4C, 0x00, 0xF0])        # LDA $0C (INPT4); LDA $0280 (SWCHA); JMP
    n = 600
    base = R.run_rtl(vvp, rom, n, "pin0"); first = next(t for t in range(40, n) if base[t][9] == 1)
    bad = {}; info = {}; seen = {}
    for T in range(200, 236):
        pins = [(0x3F, 0xFF) if t < T else (0x2F, 0x7F) for t in range(n)]    # INPT4 = inpt[4]; SWCHA bit 7
        rows = R.run_rtl(vvp, rom, n, "pin%d" % T, pins); b, mod = R.run_model(rom, n, None, False, pins)
        j = (T - first) % 6
        for t in range(40, n):
            if rows[t][9] and rows[t][8] == 1 and rows[t][6] in (0x0C, 0x280): seen.setdefault((rows[t][6], rows[t][7] >> 7), 0); seen[(rows[t][6], rows[t][7] >> 7)] += 1
        diff = [t for t in range(40, n) if mod[t]['tap_ok'] and rows[t][9] and rows[t][7] != mod[t]['tap_d']]
        (info if j == 0 else bad).setdefault(j, []).append((T, len(diff)))
    for j in range(1, 6):
        ok &= check("pin falls on the edge that starts tick 6c+%d: RTL read data = model" % j, all(d == 0 for _, d in bad[j]), str(bad[j][:3]))
    ok &= check("sweep is not vacuous: both pins are read as 1 and as 0", len(seen) == 4, str(sorted(seen)))
    print("INFO pin falls on the edge that starts the cyc tick (outside spec 2.3): (T, differing cyc samples) %s" % info.get(0))
    print("ALL PASS" if ok else "FAILURES"); return 0 if ok else 1

if __name__ == "__main__": sys.exit(main())
