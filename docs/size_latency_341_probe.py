# docs/size_latency_341_probe.py (Igris, chip-2600#341). Usage: python3 docs/size_latency_341_probe.py
# The section 6.5 "Size read latency" worked examples on the ref model (live size read, main) and the RTL tia (tb_tia_cmp, iverilog), line 2 pixels.
import sys
import os; ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(ROOT, 'tests/random/a2600')); sys.path.insert(0, os.path.join(ROOT, 'ref'))
import check_tia_model as C, run_tia as R
VVP = R.build(R.ROOT)
NUSIZ0, COLUP0, ENAM0, CTRLPF, ENABL, COLUPF = 0x04, 0x06, 0x1D, 0x0A, 0x1F, 0x08
def run(init, write, c):
    d = C.Drive(); stim = []; pixmap = []
    orig = d.t.step
    def spy(*a):
        stim.append(a); o = orig(*a); return o
    d.t.step = spy
    d.ops[(1, 0)] = (COLUP0, 0xFF); d.ops[(1, 2)] = (COLUPF, 0xFF)
    for k, (a, v) in enumerate(init): d.ops[(1, 4 + 2 * k)] = (a, v)
    d.ops[(2, c)] = write
    # record origins per line
    origins = {}
    o2 = d.run
    d.run(4)
    ref = sorted(x for x, p in d.pix[2].items() if 0 <= x < 160 and p[0] != 0)
    return stim, ref
def line2_origin(stim):
    # recompute with a fresh Drive to get origin of line 2
    pass
for name, init, w in [("M0 w1->8", [(NUSIZ0, 0x00), (ENAM0, 2)], (NUSIZ0, 0x30)),
                      ("M0 w8->1", [(NUSIZ0, 0x30), (ENAM0, 2)], (NUSIZ0, 0x00)),
                      ("M0 w2->4", [(NUSIZ0, 0x10), (ENAM0, 2)], (NUSIZ0, 0x20)),
                      ("BL w1->8", [(CTRLPF, 0x00), (ENABL, 2)], (CTRLPF, 0x30)),
                      ("BL w8->1", [(CTRLPF, 0x30), (ENABL, 2)], (CTRLPF, 0x00)),
                      ("BL w2->4", [(CTRLPF, 0x10), (ENABL, 2)], (CTRLPF, 0x20))]:
    for c in (23, 24):
        stim, ref = run(init, w, c)
        rtl = R.sim(VVP, stim, 'ig341p')
        # line origins: ticks where syn/blk... use ref Drive origin: rerun quickly
        d = C.Drive(); d.ops = {}
        # find origin of line 2 from ref by stepping same stim
        import tia as T
        t = T.Tia(); prev = 0; line = -1; org = None
        for k, s in enumerate(stim):
            shb = t.ht.shb
            if shb and not prev:
                line += 1
                if line == 2: org = k; break
            prev = shb; t.step(*s)
        px = sorted(n - 68 for n in range(68, 228) if rtl[org + 2 * n][6] != 0)
        print(name, "c=%d" % c, "ref", ref, "rtl", px)
