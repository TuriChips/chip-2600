# tests/tia/directed_472.py (Titus, chip-2600#472): directed scene, NUSIZ copy-enable when the count-3 step-out is a lone extra pulse in HBLANK
# (spec 6.5 NUSIZ "Start", #342: "the step-out advance reads NUSIZ as it is in its own colour clock ... a write whose window opens in the step-out's colour clock decides";
# #465 ruling, #470).  #457/T5H covers the merged-visible-pair arm; this is the lone-HBLANK-pulse arm.
# Stimulus = Beru's #468 base (docs/resmp_wrap_468.py, cycles relative to the RSYNC write, line L = 76 L + c): RSYNC; RESP0 at (1,75); RESMP0 = $96 lock at (2,64);
# ENAM0 = $CE at (3,33); HMOVE at (3,35) and (3,51) (a jam: pulses every 4 clocks into line 4's HBLANK); COLUP0 = $35 at (3,52); NUSIZ0 = A (copy) at (4,cw);
# RESMP0 = $B4 release at (4,14).  M0 (size 8 = NUSIZ $B1, copy at count 3) is read on line 4: main at 145..152, copy at 1..8 iff the copy was enabled.
# Rule (ruling on #465): the count-3 step-out is the HBLANK extra pulse in colour clock 60 of line 4 (14 clocks before the blank end).  A write at cycle cw opens its
# window in clock 3 cw + 3: cw = 18 -> 57 (a: before the step-out), 19 -> 60 (b: in the step-out clock), 20 -> 63 (c: after).  Expected: copy enabled for (a), (b); not for (c).
# Controls: NUSIZ $B1 written on line 0 (copy present), $B0 (no copy anywhere).  Columns of the copy come from the ref (the ruling found it right here).
# usage: python3 -I tests/tia/directed_472.py <repo root> [--model-only]   exit 0 only if every check holds.  Log: logs/tia-directed-472-*.log (written by the caller)
import sys
ROOT = sys.argv[1]
sys.path.insert(0, ROOT + "/ref"); sys.path.insert(0, ROOT + "/tests/random/a2600")
import run_tia as R, run_inflight_res as I
rtl = "--model-only" not in sys.argv
vvp = R.build(ROOT) if rtl else None
O = 20
MAIN = tuple(range(145, 153)); COPY = tuple(range(1, 9))


def mk(nz, cw):
    w = {O: (0x03, 0), O + 76 + 75: (0x10, 0), O + 216: (0x28, 0x96), O + 261: (0x1D, 0xCE), O + 263: (0x2A, 0), O + 279: (0x2A, 0), O + 280: (0x06, 0x35),
         O + 304 + 14: (0x28, 0xB4)}
    if cw is not None: w[O + 304 + cw] = (0x04, nz)
    else: w[O + 1] = (0x04, nz)                                  # control: held from line 0
    return w


def lit(w, tag):
    stim, mod = I.run(w, 7); F = I.line_start(mod, 4)
    m = tuple(x for x in range(160) if I.px(mod, F, 0)[x])
    if not rtl: return m, None
    r = R.sim(vvp, stim, tag); return m, tuple(x for x in range(160) if I.px(r, F, 1)[x])


fails = n = 0
def fmt(t): return ','.join(map(str, t[:2])) + ('..' + str(t[-1]) if len(t) > 2 else '')
def chk(name, exp, got, who):
    global fails, n
    n += 1; ok = got == exp
    if not ok: fails += 1
    print("%s %-44s %-5s expected %s got %s" % ("ok  " if ok else "FAIL", name, who, fmt(exp), fmt(got)))

with_copy = COPY + MAIN; main_only = MAIN
cases = [("(a) write 18, window opens before step-out", 18, with_copy), ("(a) write 17", 17, with_copy), ("(b) write 19, window in step-out clock", 19, with_copy),
         ("(c) write 20, window after step-out", 20, main_only), ("(c) write 21", 21, main_only), ("(c) write 24", 24, main_only)]
for name, cw, exp in cases:
    m, r = lit(mk(0xB1, cw), "d472")
    chk(name, exp, m, "ref")
    if rtl: chk(name, exp, r, "rtl")
for name, cw, exp in (("control NUSIZ $B1 from line 0", None, with_copy), ):
    m, r = lit(mk(0xB1, cw), "d472"); chk(name, exp, m, "ref")
    if rtl: chk(name, exp, r, "rtl")
m, r = lit(mk(0xB0, 18), "d472"); chk("control $B0 (no copy) written at 18", main_only, m, "ref")
if rtl: chk("control $B0 (no copy) written at 18", main_only, r, "rtl")
print("directed_472: %d checks, %d failures" % (n, fails)); print("PASS" if fails == 0 else "FAIL"); sys.exit(1 if fails else 0)
