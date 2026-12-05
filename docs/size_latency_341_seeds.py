# docs/size_latency_341_seeds.py (Igris, chip-2600#341). Usage: python3 docs/size_latency_341_seeds.py SEED... (run from the repo root)
# Full captured TIA stimulus of a run_a2600 seed (bucket_332.capture): RTL vs ref/tia.py as on main, with EN read 1 colour clock late (#345),
# and with EN and the size lines read 1 colour clock late (#341). Prints (mode, differing ticks on rdy/blk/lum/col, first one).
import os, sys
sys.argv = [sys.argv[0]] + sys.argv[1:]
seeds = list(map(int, sys.argv[1:])); sys.argv = sys.argv[:1]
sys.path.insert(0, 'tests/random/a2600'); sys.path.insert(0, 'ref')
import importlib.util
spec = importlib.util.spec_from_file_location('b', 'tests/random/a2600/bucket_332.py')
src = open('tests/random/a2600/bucket_332.py').read().replace('\nmain()\n', '\n')
B = {'__file__': os.path.abspath('tests/random/a2600/bucket_332.py'), '__name__': 'b'}
exec(compile(src, 'bucket_332.py', 'exec'), B)
import tia as T
orig = T.Tia._colour_clock
MODE = {'size': 0, 'en': 0}
def cc(self, *a):
    r = self.r
    keys = []
    if MODE['en']: keys += ['enam0', 'enam1', 'enabl', 'enabl_old', 'vdelbl']
    cur = {k: r[k] for k in keys}; cur['nusiz0'], cur['nusiz1'], cur['ctrlpf'] = r['nusiz0'], r['nusiz1'], r['ctrlpf']
    prev = getattr(self, '_p', cur); sv = dict(cur)
    for k in keys: r[k] = prev[k]
    if MODE['size']:
        for k in ('nusiz0', 'nusiz1', 'ctrlpf'): r[k] = (r[k] & ~0x30) | (prev[k] & 0x30)
    try: orig(self, *a)
    finally:
        for k, v in sv.items(): r[k] = v
        self._p = cur
T.Tia._colour_clock = cc
for seed in seeds:
    stim = B['capture'](seed, 60000); w = B['writes'](stim)
    full = B['build'](stim, w, len(stim))
    rtl = B['R'].sim(B['VVP'], full, 'ig341')
    res = []
    for m in ({'size': 0, 'en': 0}, {'size': 0, 'en': 1}, {'size': 1, 'en': 1}):
        MODE.update(m); t = T.Tia(); bad = []
        for k, s in enumerate(full):
            o = t.step(*s); mm = (o['phi0'], o['d_out'], o['d_oe'], o['rdy'], o['syn'], o['blk'], o['lum'], o['col'], o['aud0'], o['aud1'])
            if any(rtl[k][i] != mm[i] for i in (3, 5, 6, 7)): bad.append(k)
        res.append((m, len(bad), bad[0] if bad else None))
    print(seed, res); sys.stdout.flush()
