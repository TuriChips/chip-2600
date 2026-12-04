#!/usr/bin/env python3
"""tests/random/a2600/bucket_332.py (Beru, chip-2600#332): for each differing run_a2600 seed, take the TIA bus stimulus the model board produced,
cut it at the first differing tick, delta-debug the TIA writes (rtl `tia` vs ref/tia.py, lum/col/rdy/blk/syn compared) down to a minimal set and print it as
(line, cycle c, register, data).  Reads are dropped (no TIA state), so only writes can be a cause.

  python3 tests/random/a2600/bucket_332.py SEED [SEED ...]          (RTL run: use `heavy`)
"""
import os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "ref"))
import run_tia as R, tia as T, a2600, gen
VVP = R.build(R.ROOT)
NM = {0:'VSYNC',1:'VBLANK',2:'WSYNC',3:'RSYNC',4:'NUSIZ0',5:'NUSIZ1',6:'COLUP0',7:'COLUP1',8:'COLUPF',9:'COLUBK',10:'CTRLPF',11:'REFP0',12:'REFP1',
      13:'PF0',14:'PF1',15:'PF2',16:'RESP0',17:'RESP1',18:'RESM0',19:'RESM1',20:'RESBL',21:'AUDC0',22:'AUDC1',23:'AUDF0',24:'AUDF1',25:'AUDV0',26:'AUDV1',
      27:'GRP0',28:'GRP1',29:'ENAM0',30:'ENAM1',31:'ENABL',32:'HMP0',33:'HMP1',34:'HMM0',35:'HMM1',36:'HMBL',37:'VDELP0',38:'VDELP1',39:'VDELBL',40:'RESMP0',
      41:'RESMP1',42:'HMOVE',43:'HMCLR',44:'CXCLR'}


def capture(seed, ticks):
    rng = random.Random(seed); rom, _ = gen.build(rng, 'board', 300)
    b = a2600.Board(rom, random.Random(seed * 7 + 1), False); st = []; orig = b.tia.step
    def spy(*a):
        st.append(tuple(a)); return orig(*a)
    b.tia.step = spy
    for _ in range(ticks): b.step()
    return st


def bad_ticks(stim, ports=(3, 5, 6, 7)):
    rtl = R.sim(VVP, stim, "b332"); t = T.Tia(); out = []
    for k, s in enumerate(stim):
        o = t.step(*s); m = (o['phi0'], o['d_out'], o['d_oe'], o['rdy'], o['syn'], o['blk'], o['lum'], o['col'], o['aud0'], o['aud1'])
        if any(rtl[k][i] != m[i] for i in ports): out.append(k)
    return out


def writes(stim):
    """groups of consecutive ticks with the same sel=1, rw=0 write"""
    g = []; k = 0
    while k < len(stim):
        s = stim[k]
        if s[1] == 1 and s[2] == 0 and not s[0]:
            j = k
            while j + 1 < len(stim) and stim[j + 1][1:5] == s[1:5] and not stim[j + 1][0]: j += 1
            g.append((k, j + 1)); k = j + 1
        else: k += 1
    return g


def build(stim, keep, n):
    out = [stim[k] if stim[k][0] else (0, 0, 1, 0x20, 0, 0x3F) for k in range(n)]   # keep the reset ticks of the board
    for (a, b) in keep:
        for j in range(a, min(b, n)): out[j] = stim[j]
    return out


def main():
    for seed in map(int, sys.argv[1:]):
        stim = capture(seed, 60000); w = writes(stim)
        full = bad_ticks(build(stim, w, len(stim)))
        if not full: print("seed %d: no TIA-level difference on the captured stimulus" % seed); continue
        n = full[0] + 400; first = full[0]; w = [g for g in w if g[0] <= first]
        ok = lambda ks: bool(bad_ticks(build(stim, ks, n)))
        if not ok(w): n = len(stim)
        chunk = max(1, len(w) // 2)
        while chunk >= 1:
            i = 0
            while i < len(w):
                c = w[:i] + w[i + chunk:]
                if ok(c): w = c
                else: i += chunk
            chunk //= 2
        print("seed %d: first diff tick %d (line %d c %d); minimal writes (%d):" % (seed, first, first // 456, first % 456 // 6, len(w)))
        for (a, b) in w:
            s = stim[a]; print("    line %d c %2d  %-7s data %02x" % (a // 456, a % 456 // 6, NM.get(s[3], '$%02x' % s[3]), s[4]))
        sys.stdout.flush()


main()
