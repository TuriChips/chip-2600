# tests/tia/directed_494.py (Titus, chip-2600#494): directed scene, NUSIZ copy-enable when the count-3 step-out is an HMOVE ec pulse in HBLANK after a VISIBLE RESM0
# (spec 6.5 NUSIZ "Start", #342: "the step-out advance reads NUSIZ as it is in its own colour clock ... a write whose window opens in the step-out's colour clock decides").
# #457/T5H covers the merged-visible-pair arm, #472 the lone-HBLANK-pulse arm; this is the arm of whole-TIA seed 17 (#491, Zura's analysis on #490): a visible RESM0 puts the
# RTL ring one advance behind the ref's (tia_objpos `off` = 1), so the RTL leaves count 3 three advances after the true step-out; across HBLANK ec pulses (one advance per 4 cc)
# that is 24 ticks, and a NUSIZ write can fall inside.
# Stimulus (cycles relative to the RSYNC write at O, line L cycle c = O + 76 L + c; model-checked, see the probe numbers below):
#   RSYNC; NUSIZ0 = $36 (count 3 not enabled; 6 enables counts 7 and 15) at O+3; COLUP0 = $35, ENAM0 = 2 early; RESM0 on line 2 cycle 73 (visible, off = 1);
#   HMM0 = $00 before, HMOVE at line 3 cycle 0, HMM0 = $80 at cycle 7 (late write in the comb: 16 ec pulses for M0, as in seed 17).  M0's counter leaves count 3 on the HMOVE's 14th ec pulse (ref tick 1606, in HBLANK).
#   NUSIZ0 = $33 (count 3 enabled, size 8) written at line 3 cycle cw.  The copy shows on line 3 at columns 2..9 iff it was enabled (the main copy is at 18..25).
# Rule: the write must open its window no later than the step-out clock.  The ref switches between cw = 20 (enabled) and cw = 21 (not): (a) cw 19, 18 before the step-out,
# (b) cw 20 in the step-out clock, (c) cw 21 after it, (d) cw 24, 26, 28: 12..24 ticks after it, inside the HBLANK gap before the next advance (on main ab43c49 this geometry passes (d): the old RTL's late read is only about one advance after the step-out here, so it fails at cw 21 only; seed 17's 3-advance gap needs its longer history).
# Expected: copy enabled for (a), (b); not for (c), (d).  Copy columns come from the ref (found right here by #490/#491).  Controls: $33 held from line 0 (copy), $36 held (none).
# usage: python3 -I tests/tia/directed_494.py <repo root> [--model-only]   exit 0 only if every check holds.  Log: logs/tia-directed-494-*.log (written by the caller)
import sys
ROOT = sys.argv[1]
sys.path.insert(0, ROOT + "/ref"); sys.path.insert(0, ROOT + "/tests/random/a2600")
import run_tia as R, run_inflight_res as I
rtl = "--model-only" not in sys.argv
vvp = R.build(ROOT) if rtl else None
O = 20
COPY = tuple(range(2, 10))


def mk(cw):
    w = {O: (0x03, 0), O + 3: (0x04, 0x36), O + 4: (0x06, 0x35), O + 5: (0x1D, 0x02), O + 76 * 2 + 73: (0x12, 0), O + 76 * 3 - 3: (0x22, 0x00), O + 76 * 3: (0x2A, 0), O + 76 * 3 + 7: (0x22, 0x80)}
    if cw is None: w[O + 6] = (0x04, 0x33)                       # control: $33 from line 0
    elif cw is not False: w[O + 76 * 3 + cw] = (0x04, 0x33)
    return w


def lit(w, tag):
    stim, mod = I.run(w, 5); F = I.line_start(mod, 3)
    m = tuple(x for x in range(40) if I.px(mod, F, 0)[x])
    if not rtl: return m, None
    r = R.sim(vvp, stim, tag); return m, tuple(x for x in range(40) if I.px(r, F, 1)[x])


fails = n = 0
def fmt(t): return ','.join(map(str, t[:3])) + ('..' + str(t[-1]) if len(t) > 3 else '')
def chk(name, exp_copy, base, got, who):
    global fails, n
    n += 1; exp = tuple(sorted(set(base) | set(COPY))) if exp_copy else base; ok = got == exp
    if not ok: fails += 1
    print("%s %-46s %-4s copy %-3s expected %s got %s" % ("ok  " if ok else "FAIL", name, who, "yes" if exp_copy else "no", fmt(exp), fmt(got)))


nocopy, _ = lit(mk(False), "d494")
assert not set(COPY) & set(nocopy), "base ($36 held) must have no copy at 2..9"
cases = [("control $33 held from line 0", None, True), ("(a) write 18, window before the step-out", 18, True), ("(a) write 19", 19, True),
         ("(b) write 20, window in the step-out clock", 20, True), ("(c) write 21, window after the step-out", 21, False), ("(c) write 22", 22, False),
         ("(d) write 24, window 12+ ticks after", 24, False), ("(d) write 26", 26, False), ("(d) write 28, 24 ticks after", 28, False)]
for name, cw, ec in cases:
    m, r = lit(mk(cw), "d494")
    chk(name, ec, nocopy, m, "ref")
    if rtl: chk(name, ec, nocopy, r, "rtl")
m, r = lit(mk(False), "d494"); chk("control $36 held (no copy)", False, nocopy, m, "ref")
if rtl: chk("control $36 held (no copy)", False, nocopy, r, "rtl")
print("directed_494: %d checks, %d failures" % (n, fails)); print("PASS" if fails == 0 else "FAIL"); sys.exit(1 if fails else 0)
