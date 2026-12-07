#!/usr/bin/env python3
"""tests/random/a2600/run_tia.py (Beru, chip-2600#149): TIA-level random compare, rtl `tia` (rtl/control/tia.v) vs ref/tia.py, every tick, every
output port (phi0 d_out d_oe rdy syn blk lum col aud0 aud1).  A stepping stone to the system run (run_a2600.py): same model, same generator style,
no CPU.  The stimulus is generated with the MODEL running (so Phi2 = the model's Phi0 and each op sits in the right cycle): one bus op per CPU cycle,
held through the Phi2-high ticks, garbage (unselected) outside them.

  python3 tests/random/a2600/run_tia.py [--seeds N] [--ticks N] [--first S] [--show]
"""
import argparse, hashlib, os, random, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "ref")); sys.path.insert(0, HERE)
import tia as T
BUILD = os.path.join(ROOT, "build", "a2600"); os.makedirs(BUILD, exist_ok=True)
NAMES = ("phi0", "d_out", "d_oe", "rdy", "syn", "blk", "lum", "col", "aud0", "aud1")
REGS_W = list(range(0x2D))
HOT = [0x02, 0x03, 0x10, 0x11, 0x12, 0x13, 0x14, 0x2A, 0x2B, 0x2C, 0x20, 0x21, 0x22, 0x23, 0x24, 0x04, 0x05, 0x0A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F,
       0x06, 0x07, 0x08, 0x09, 0x0D, 0x0E, 0x0F, 0x01, 0x28, 0x29, 0x25, 0x26, 0x27, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x0B, 0x0C]


def gen(rng, nticks, p_op=0.7, p_rst=0.0, p_rsync=0.01, p_wsync=0.03):
    """returns stim words and the model outputs."""
    t = T.Tia(); stim = []; outs = []
    prev_phi = 0; op = None
    for k in range(nticks):
        rst = int(k == 0 or rng.random() < p_rst / 456)
        phi = outs[-1][0] if outs else 0
        new_cycle = phi == 1 and prev_phi == 0
        if new_cycle:
            r = rng.random()
            if r > p_op: op = None
            else:
                kind = rng.random()
                if kind < 0.7:
                    a = rng.choice(HOT) if rng.random() < 0.85 else rng.choice(REGS_W)
                    if a == 0x03 and rng.random() > p_rsync * 20: a = 0x04
                    if a == 0x02 and rng.random() > p_wsync * 10: a = 0x06
                    dv = rng.randrange(256)
                    if a in (0x20, 0x21, 0x22, 0x23, 0x24) and rng.random() < 0.7: dv = rng.choice([0x00, 0x70, 0x80, 0x10, 0xF0, 0x90, rng.randrange(256)])
                    if a == 0x1B and rng.random() < 0.3: dv = 0xFF
                    op = (1, 0, a, dv)
                elif kind < 0.9: op = (1, 1, rng.randrange(0x10), 0)          # read
                else: op = (rng.choice([0, 1]), rng.randrange(2), rng.randrange(64), rng.randrange(256))  # other bus noise (sel may be 0)
        prev_phi = phi
        if phi and op: sel, rw, a, d = op
        else: sel, rw, a, d = 0, 1, rng.randrange(64), rng.randrange(256)
        inp = 0x3F if rng.random() > 0.002 else rng.randrange(64)
        if k > 0 and outs: pass
        o = t.step(rst, sel, rw, a, d, inp)
        stim.append((rst, sel, rw, a, d, inp)); outs.append((o['phi0'], o['d_out'], o['d_oe'], o['rdy'], o['syn'], o['blk'], o['lum'], o['col'], o['aud0'], o['aud1']))
    return stim, outs


def build(rtl_dir):
    # one vvp per rtl_dir (chip-2600#372): building two trees in one process must not overwrite one with the other
    rtl_dir = os.path.abspath(rtl_dir)
    out = os.path.join(BUILD, "tb_tia_cmp_%s.vvp" % hashlib.sha1(rtl_dir.encode()).hexdigest()[:10])
    files = [l.strip() for l in open(os.path.join(rtl_dir, "rtl", "files.f")) if l.strip() and not l.startswith("#")]
    tmp = "%s.%d.tmp" % (out, os.getpid())  # build aside, os.replace below: a running sim keeps its old inode (#382)
    r = subprocess.run(["iverilog", "-g2012", "-o", tmp, os.path.join(HERE, "tb_tia_cmp.sv")] + [os.path.join(rtl_dir, f) for f in files], capture_output=True, text=True)
    if r.returncode:
        print(r.stderr)
        if os.path.exists(tmp): os.remove(tmp)
        sys.exit(2)
    os.replace(tmp, out)
    return out


def sim(vvp, stim, tag):
    sf, of = os.path.join(BUILD, "tia_%s_%d.stim" % (tag, os.getpid())), os.path.join(BUILD, "tia_%s_%d.out" % (tag, os.getpid()))
    open(sf, "w").write("".join("%x\n" % ((s[0] << 22) | (s[1] << 21) | (s[2] << 20) | (s[3] << 14) | (s[4] << 6) | s[5]) for s in stim))
    r = subprocess.run(["vvp", vvp, "+STIM=" + sf, "+OUT=" + of, "+N=%d" % len(stim)], capture_output=True, text=True)
    if r.returncode or "need" in r.stdout: print(r.stdout, r.stderr); sys.exit(2)
    rows = []
    for l in open(of):
        f = l.split()
        rows.append(tuple(int(x, 16) if 'x' not in x.lower() else -1 for x in f))
    os.remove(sf); os.remove(of)
    return rows


def mask(oe):
    # d_oe is one bit per line (D7, D6); an x (-1) keeps all bits so it still shows as a diff
    return 3 if oe < 0 else oe & 3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=3); ap.add_argument("--ticks", type=int, default=20000); ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--show", action="store_true"); ap.add_argument("--rtl-dir", default=ROOT)
    o = ap.parse_args()
    vvp = build(o.rtl_dir); bad = 0
    for seed in range(o.first, o.first + o.seeds):
        rng = random.Random(seed)
        stim, mod = gen(rng, o.ticks)
        rtl = sim(vvp, stim, str(seed))
        diffs = {n: [] for n in NAMES}
        for k in range(min(len(rtl), len(mod))):
            for i, n in enumerate(NAMES):
                if n == "d_out":  # d_out is a pin value only where d_oe drives it (spec 2.1, tri-state)
                    # compared only on the last tick of each drive (the Φ2 sample tick, spec 2.3/4.3 C2); earlier ticks of a read are unspecified.
                    nxt = mask(mod[k + 1][2]) if k + 1 < len(mod) else 0
                    m = mask(mod[k][2]) & ~nxt
                    if (rtl[k][1] & m) != (mod[k][1] & m): diffs[n].append(k)
                elif rtl[k][i] != mod[k][i]: diffs[n].append(k)
        tot = sum(len(v) for v in diffs.values())
        first = min((v[0] for v in diffs.values() if v), default=None)
        print("seed %d: %d ticks, %d differing (tick, port) pairs%s" % (seed, o.ticks, tot, "" if not tot else "; first at tick %d; per port: %s" % (
            first, {n: (len(v), v[0]) for n, v in diffs.items() if v})))
        if tot: bad += 1
        if tot and o.show:
            for k in range(max(0, first - 3), first + 4):
                print("   %d in=%s rtl=%s model=%s" % (k, stim[k], rtl[k], mod[k]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
