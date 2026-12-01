#!/usr/bin/env python3
"""Random runs at the `tia` top against the spec 4.3 tick contract C1-C6 (chip-2600#128).  Not a model compare: the contract is checked directly
against the stimulus the bench drove (independent of any RTL or ref model code).

  python3 tests/random/run_tia_top.py [--rtl-dir DIR] [--seeds N] [--cycles N] [--self-check]
Compiles tb_tia_top.sv + RTL (iverilog) where DIR holds rtl/ (default: this repo; `tia` must exist there, rtl/control/tia.v).
Checks per tick, from the first SHB (tick 0 = origin; Phi2 = 1 in ticks 6c+3..6c+5, write window W(c) = 6c+6..6c+8):
  C3  every write strobe is high in exactly the three ticks of W(c) of a selected write cycle to its address (rw = 0 while Phi2 = 1), low elsewhere
  C2  the bus is garbage outside the Phi2 = 1 ticks (changes at the fall): strobes and registers must still use the Phi2 values
  C4  a written register shows its value from tick 6c+6 on (COLUP0 $06, PF1 $0E, GRP0 $1B, HMP0 $20, HMCLR $2B clears HMP0), unselected cycles leave it alone
  CS  select = !CS0 & CS1 & !CS2 & !CS3: all 16 cs values reach the writes
  C6  syn, blk, lum, col change only at even ticks
  RD  d_oe = 0 unless Phi2 & R/W & select; a selected collision read ($0-$7) drives d_oe != 0 in all three Phi2 ticks
  OBJ quiet mode (no writes): the P0 position counter steps 40 times per 456-tick line (160 advances = 40 counts), not 160
"""
import argparse, os, random, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
STROBES = ["wsync", "rsync", "resp0", "resp1", "resm0", "resm1", "resbl", "hmove", "hmclr", "cxclr"]
ADDR = {0x02: "wsync", 0x03: "rsync", 0x10: "resp0", 0x11: "resp1", 0x12: "resm0", 0x13: "resm1", 0x14: "resbl", 0x2A: "hmove", 0x2B: "hmclr", 0x2C: "cxclr"}
SEL = 0b0010

def gen(rng, ncyc, quiet=False):
    st = []
    for k in range(ncyc):
        ga, gd = rng.randrange(64), rng.randrange(256)
        if quiet:
            st.append((SEL, 1, 0x0F, 0, ga, gd)); continue
        r = rng.random()
        if r < 0.45:
            a = rng.choice([0x02, 0x10, 0x11, 0x12, 0x13, 0x14, 0x2A, 0x2B, 0x2C, 0x06, 0x0E, 0x1B, 0x20, 0x20, 0x06, 0x0E, 0x1B]) if rng.random() < 0.8 else rng.randrange(0x2D)
            if a == 0x03: a = 0x04
            cs = SEL if rng.random() < 0.8 else rng.randrange(16)
            st.append((cs, 0, a, rng.randrange(256), ga, gd))
        elif r < 0.7:
            st.append((SEL if rng.random() < 0.85 else rng.randrange(16), 1, rng.randrange(16), rng.randrange(256), ga, gd))
        elif r < 0.85:
            st.append((rng.randrange(16), rng.randrange(2), rng.randrange(0x2D), rng.randrange(256), ga, gd))
        else:
            st.append((SEL, 1, 0x0F, 0, ga, gd))
    return st

def build(rtl_dir, out):
    files = [l.strip() for l in open(os.path.join(rtl_dir, "rtl", "files.f")) if l.strip() and not l.startswith("#")]
    cmd = ["iverilog", "-g2012", "-o", out, os.path.join(HERE, "tb_tia_top.sv")] + [os.path.join(rtl_dir, f) for f in files]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: print(r.stderr); sys.exit(2)

def sim(vvp, st, tag):
    bd = os.path.join(ROOT, "build"); os.makedirs(bd, exist_ok=True)
    sf, of = os.path.join(bd, "top_%s.stim" % tag), os.path.join(bd, "top_%s.out" % tag)
    open(sf, "w").write("".join("%x %x %x %x %x %x\n" % s for s in st))
    r = subprocess.run(["vvp", vvp, "+STIM=" + sf, "+OUT=" + of, "+N=%d" % len(st)], capture_output=True, text=True)
    if r.returncode or "need" in r.stdout: print(r.stdout, r.stderr); sys.exit(2)
    rows = []
    for l in open(of):
        f = l.split()
        if len(f) == 14 and 'x' not in l.lower().replace('xx', 'x') or len(f) == 14: rows.append(f)
    return rows

def parse(f):
    def h(x):
        try: return int(x, 16)
        except ValueError: return None
    return dict(t=int(f[0]), stb=h(f[1]), colup0=h(f[2]), grp0=h(f[3]), hmp0=h(f[4]), pf1=h(f[5]), d_oe=h(f[6]), d_out=h(f[7]),
                syn=h(f[8]), blk=h(f[9]), lum=h(f[10]), col=h(f[11]), q=h(f[12]), shb=h(f[13]))

def check(st, rows, quiet=False):
    tr = [parse(r) for r in rows]; fails = []
    def F(c, msg, t):
        fails.append((c, t, msg))
    n = len(st)
    # expected strobe level per tick
    exp = [0] * len(tr)
    regs = {"colup0": None, "pf1": None, "grp0": None, "hmp0": None}; regs_from = []   # (tick, name, value)
    for c, (cs, rw, a, d, ga, gd) in enumerate(st):
        if cs == SEL and rw == 0:
            if a in ADDR:
                bit = STROBES.index(ADDR[a])
                for t in range(6 * c + 6, 6 * c + 9):
                    if t < len(tr): exp[t] |= 1 << bit
            if a == 0x06: regs_from.append((6 * c + 6, "colup0", (d >> 1) & 0x7F))
            if a == 0x0E: regs_from.append((6 * c + 6, "pf1", d))
            if a == 0x1B: regs_from.append((6 * c + 6, "grp0", d))
            if a == 0x20: regs_from.append((6 * c + 6, "hmp0", (d >> 4) & 0xF))
            if a == 0x2B: regs_from.append((6 * c + 6, "hmp0", 0))
    for t, r in enumerate(tr):
        if r["stb"] != exp[t]:
            F("C3", "strobes %s expected %s" % (format(r["stb"], "03x") if r["stb"] is not None else "x", format(exp[t], "03x")), t); break
    # registers
    for name in regs:
        ev = sorted((t, v) for t, nm, v in regs_from if nm == name)
        for i, (t0, v) in enumerate(ev):
            t1 = ev[i + 1][0] if i + 1 < len(ev) else len(tr)
            bad = next((t for t in range(t0, min(t1, len(tr))) if tr[t][name] != v), None)
            if bad is not None:
                F("C4", "%s written %02x at tick %d, tick %d shows %s" % (name, v, t0, bad, tr[bad][name]), bad); break
    # C6
    for t in range(1, len(tr), 2):
        for s in ("syn", "blk", "lum", "col"):
            if tr[t][s] != tr[t - 1][s]:
                F("C6", "%s changes at odd tick %d" % (s, t), t); break
        else: continue
        break
    # d_oe
    for t, r in enumerate(tr):
        if t < 3: continue
        c = (t - 3) // 6
        if c >= n: break
        ph2 = (t % 6) >= 3
        cs, rw, a, d, ga, gd = st[c]
        cur = (cs, rw) if ph2 else (cs ^ 15, 1 - rw)
        busa = a if ph2 else ga
        if not (ph2 and cur[1] == 1 and cur[0] == SEL) and r["d_oe"]:
            F("RD", "d_oe=%x with phi2=%d rw=%d cs=%x" % (r["d_oe"], ph2, cur[1], cur[0]), t); break
        if ph2 and cur[1] == 1 and cur[0] == SEL and (busa & 15) < 8 and r["d_oe"] == 0:
            F("RD", "selected collision read of $%x in phi2 tick %d does not drive" % (busa & 15, t), t); break
    if quiet:
        o = [t for t in range(1, len(tr)) if tr[t]["shb"] == 1 and tr[t - 1]["shb"] == 0]
        if len(o) >= 4:
            ch = sum(1 for t in range(o[1], o[2]) if tr[t]["q"] != tr[t - 1]["q"])
            if ch != 40: F("OBJ", "P0 counter changed %d times in one 456-tick line, want 40" % ch, o[1])
    return fails

def self_check():
    """The checker itself: hand-made good trace passes, each planted fault is caught."""
    st = [(SEL, 0, 0x2A, 0, 1, 2), (SEL, 1, 0x00, 0, 3, 4), (SEL, 0, 0x06, 0xAE, 5, 6), (0, 0, 0x06, 0x10, 5, 6), (SEL, 1, 0x0F, 0, 0, 0)]
    nt = 6 * len(st) + 3
    def mk():
        rows = []
        for t in range(nt):
            c = (t - 6) // 6 if t >= 6 else -1
            stb = 0x080 if 6 <= t <= 8 else 0
            ph2 = t >= 3 and (t % 6) >= 3
            cr = (t - 3) // 6
            doe = 3 if (ph2 and cr == 1) else 0
            reg = 0x57 if t >= 6 * 2 + 6 else 0xFF
            rows.append(dict(t=t, stb=stb, colup0=(0x57 if t >= 18 else 0), grp0=0, hmp0=0, pf1=0, d_oe=doe, d_out=0, syn=0, blk=int(t // 2 % 2), lum=0, col=0, q=0, shb=int(t < 8)))
        return rows
    import copy
    ok = check_tr(st, mk())
    bad = []
    r = mk(); r[7]["stb"] = 0; bad.append(("strobe short", r))
    r = mk(); r[10]["stb"] = 0x80; bad.append(("strobe long", r))
    r = mk(); r[19]["colup0"] = 0x11; bad.append(("reg flips", r))
    r = mk(); r[5]["blk"] ^= 1; bad.append(("odd-tick blk", r))
    r = mk(); r[4]["d_oe"] = 3; bad.append(("d_oe in write cycle", r))
    return ok, [(n, bool(check_tr(st, r))) for n, r in bad]

def check_tr(st, tr):
    rows = [["%d" % r["t"], "%x" % r["stb"], "%x" % (r["colup0"] if r["colup0"] is not None else 0), "0", "0", "0", "%x" % r["d_oe"], "0", "%x" % r["syn"], "%x" % r["blk"], "%x" % r["lum"], "%x" % r["col"], "0", "%x" % r["shb"]] for r in tr]
    return check(st, rows)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rtl-dir", default=ROOT); ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--cycles", type=int, default=1520); ap.add_argument("--self-check", action="store_true"); a = ap.parse_args()
    if a.self_check:
        ok, bad = self_check(); print("self-check good trace:", "OK" if not ok else "FAIL %s" % ok[:2]); print("planted faults caught:", bad)
        sys.exit(int(bool(ok) or not all(b for _, b in bad)))
    vvp = os.path.join(ROOT, "build", "tb_tia_top.vvp"); os.makedirs(os.path.dirname(vvp), exist_ok=True); build(a.rtl_dir, vvp)
    tot = {}
    for s in range(-1, a.seeds):
        quiet = (s < 0); rng = random.Random(1000 + s)
        st = gen(rng, a.cycles, quiet)
        rows = sim(vvp, st, "q" if quiet else "r")
        f = check(st, rows, quiet)
        for c, t, m in f: tot.setdefault(c, []).append((s, t, m))
        print("seed %3s %-5s %s" % (s, "quiet" if quiet else "rand", "OK" if not f else "FAIL " + "; ".join("%s: %s" % (c, m) for c, t, m in f[:3])))
    print("SUMMARY", {c: len(v) for c, v in tot.items()} or "0 failures")
    sys.exit(int(bool(tot)))
if __name__ == "__main__": main()
