# docs/resmp_gate_340.py (Igris, chip-2600#340): TIA-level RTL vs ref on the board stimulus of one run_a2600 seed.
# usage: python3 -I docs/resmp_gate_340.py <repo root whose ref/ to use> <seed> <ticks>
import sys, random
R0 = sys.argv[1]
sys.path.insert(0, R0 + "/tests/random/a2600"); sys.path.insert(0, R0 + "/ref")
import run_tia as R, tia as T, a2600, gen
VVP = R.build(R.ROOT)
seed = int(sys.argv[2]); N = int(sys.argv[3])
rng = random.Random(seed); rom, _ = gen.build(rng, 'board', 300)
b = a2600.Board(rom, random.Random(seed * 7 + 1), False); st = []; orig = b.tia.step
def spy(*a):
    st.append(tuple(a)); return orig(*a)
b.tia.step = spy
for _ in range(N): b.step()
rtl = R.sim(VVP, st, "ig340"); t = T.Tia(); bad = []
for k, s in enumerate(st):
    o = t.step(*s); m = (o['phi0'], o['d_out'], o['d_oe'], o['rdy'], o['syn'], o['blk'], o['lum'], o['col'])
    if any(rtl[k][i] != m[i] for i in (3, 5, 6, 7)): bad.append((k, rtl[k][6], m[6]))
print("ref=%s/ref/tia.py, seed %d, %d ticks: %d differing ticks, first (tick, rtl lum, ref lum) %s" % (R0, seed, N, len(bad), bad[:6]))
