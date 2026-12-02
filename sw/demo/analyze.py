#!/usr/bin/env python3
"""Analyse a colour-clock dump of the demo on TOP=a2600 (sw/demo/demo_main.cpp).  chip-2600#179.
  python3 -I sw/demo/analyze.py <demo.raw> [build/mvt]  -> prints the log; writes sw/demo/frames/frame{8,9,60}.png and sw/demo/demo.wav
Framing is the MVT harness's (tests/mvt/mvt_main.cpp): colour clock 0 of a line is locked to the HSYNC onset (CLK 20), pixel x = colour clock 68 + x,
a line is a VSYNC line if `syn` is high for more than half of it, a frame = the non-VSYNC lines between two VSYNC blocks.
Colour map: the 128-entry NTSC table the MVT runner uses (scripts/mvt_cmp.py, read from the pinned missingno source at run time)."""
import os, sys, struct, hashlib, wave
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'scripts')); sys.path.insert(0, os.path.join(ROOT, 'sw'))
import mvt_cmp, mvt_ref
raw = open(sys.argv[1], 'rb').read(); mvt = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'build', 'mvt')
N = len(raw) // 4
print('raw dump: %d colour clocks (%.1f frames of 262 lines), sha256 %s' % (N, N / 228 / 262, hashlib.sha256(raw).hexdigest()))
syn = raw[0::4]; blk = raw[1::4]; code = raw[2::4]; aud = raw[3::4]

# ---- lines: each has start index (into the dump), vsync flag, codes[160], blk flags[160], aud transitions
lines = []; cc = 0; prev = False; syn_cc = 0; start = 0; locked = False
for i in range(N):
    s = syn[i] == 1
    if s: syn_cc += 1
    if s and not prev and syn_cc < 114:
        if locked and cc != 20: pass
        cc = 20; locked = True
    prev = s
    cc += 1
    if cc == 228:
        lines.append((i - 227 + 0, syn_cc > 114)); cc = 0; syn_cc = 0
# the line records above give the index of the line's last colour clock - 227; re-derive exact start = end - 227 (relocks shift it)
def line_data(k):
    e = lines[k][0] + 227; b = e - 227
    return b
print('lines: %d (VSYNC lines %d)' % (len(lines), sum(1 for l in lines if l[1])))

# ---- frames
frames = []  # (first line idx, n lines)
inv = True; cur = None
for k, (_, vs) in enumerate(lines):
    if vs:
        if not inv and cur is not None: frames.append(cur)
        inv = True; cur = None
    else:
        if inv: cur = [k, 0]
        inv = False; cur[1] += 1
vsync_starts = [k for k in range(1, len(lines)) if lines[k][1] and not lines[k - 1][1]]
gaps = [b - a for a, b in zip(vsync_starts, vsync_starts[1:])]
print('VSYNC blocks: %d; VSYNC-to-VSYNC line counts: min %d max %d; frames of exactly 262: %d of %d' % (len(vsync_starts), min(gaps), max(gaps), gaps.count(262), len(gaps)))
print('first VSYNC block at line %d (VSYNC lines in first block %d)' % (vsync_starts[0], sum(1 for k in range(vsync_starts[0], vsync_starts[0] + 6) if lines[k][1])))
vlen = []; k = 0
while k < len(lines):
    if lines[k][1]:
        j = k
        while j < len(lines) and lines[j][1]: j += 1
        vlen.append(j - k); k = j
    else: k += 1
print('VSYNC block length (lines): %s' % sorted(set(vlen)))
print('complete frames (non-VSYNC runs between VSYNC blocks): %d; lines each: %s' % (len(frames), sorted(set(n for _, n in frames))))

def frame_rows(fi):
    k0, n = frames[fi]; rows = []; blks = []
    for k in range(k0, k0 + n):
        b = lines[k][0]  # start index of line
        c = [(code[b + 68 + x] if blk[b + 68 + x] == 0 else 0) for x in range(160)]
        rows.append(c); blks.append([blk[b + 68 + x] for x in range(160)])
    return rows, blks

pal = mvt_ref.ntsc_palette(mvt)
os.makedirs(os.path.join(HERE, 'frames'), exist_ok=True)
for fnum in (8, 9, 60):
    rows, _ = frame_rows(fnum - 1)
    p = os.path.join(HERE, 'frames', 'frame%d.png' % fnum); mvt_cmp.write_png(p, rows, pal)
    print('frame %d: %d lines x 160 -> %s sha256 %s' % (fnum, len(rows), os.path.relpath(p, ROOT), hashlib.sha256(open(p, 'rb').read()).hexdigest()))

# ---- layout checks on frame 8
rows, blks = frame_rows(7)
full_blank = [all(b) for b in blks]
unblanked = [i for i, f in enumerate(full_blank) if not f]
print('frame 8: %d lines; fully blanked lines %d; unblanked (drawn) lines %d, first at frame line %d, last at %d' % (len(rows), sum(full_blank), len(unblanked), unblanked[0], unblanked[-1]))
groups = []; 
for i in unblanked:
    if groups and i == groups[-1][-1] + 1: groups[-1].append(i)
    else: groups.append([i])
print('drawn lines come in %d groups of %s lines' % (len(groups), sorted(set(len(g) for g in groups))))
vis_span = unblanked[-1] - (unblanked[0] - 1) + 1
print('visible area: 1 setup line before first group + groups to last drawn line = %d lines (24 bands x 8 = 192 expected)' % vis_span)
print('lines after the last drawn line (overscan): %d (30 expected); lines before the first setup line (VBLANK): %d (37 expected)' % (len(rows) - 1 - unblanked[-1], unblanked[0] - 1))
def runs(r, bg):
    out = []; x = 0
    while x < 160:
        if r[x] != bg:
            y = x
            while y < 160 and r[y] == r[x]: y += 1
            out.append((x, y - x, r[x])); x = y
        else: x += 1
    return out

# ---- objects, found by colour code: COLUP0 $2E -> 0x17, COLUP1 $AE -> 0x57, COLUPF $1E (ball bands 9-19) -> 0x0F (colour byte >> 1)
GLYPH0 = ['00111100', '01111110', '11011011', '11111111', '11111111', '01011010', '01000010', '11000011']
GLYPH1 = ['00011000', '00011000', '00111100', '01111110', '11111111', '11111111', '11100111', '11000011']
def pix(rows, lines, c): return [(i, x) for i in lines for x in range(160) if rows[i][x] == c]
def obj_lines(fi):
    rows, blks = frame_rows(fi); un = [i for i, f in enumerate(blks) if not all(f)]
    return rows, un
def player(rows, un, c, glyph):
    px = pix(rows, un, c)
    if not px: return None
    x0 = min(x for _, x in px); ys = sorted(set(i for i, _ in px))
    # each glyph row is drawn on 2 consecutive sprite lines; compare every drawn row with the glyph at x0
    ok = 0; tot = 0
    for i in ys:
        xs = sorted(x for j, x in px if j == i); tot += 1
        if any(all(((x - x0) < 8 and glyph[r][x - x0] == '1') for x in xs) and xs == [x0 + k for k in range(8) if glyph[r][k] == '1'] for r in range(8)): ok += 1
    return x0, len(ys), ys[0], ys[-1], ok, tot
rows, un = obj_lines(7)
pl = [i for i in un if 129 <= i <= 146]
print('frame 8 player 0 (colour code 0x17): leftmost x, lines, first line, last line, lines matching a glyph row, lines = %s' % (player(rows, pl, 0x17, GLYPH0),))
print('frame 8 player 1 (colour code 0x57): %s' % (player(rows, pl, 0x57, GLYPH1),))
pfl = [i for i in un if rows[i][0] != rows[i][159] or True]
# playfield: colour codes of the title bands (COLUPF 2E,3E,4E,5E,6E -> 17,1F,27,2F,37) at the title rows; solid bars bands 0, 8, 23 (1E, 4C, C6 -> 0F, 26, 63)
for name, c in (('band 0 bar (COLUPF $1E)', 0x0F), ('band 8 bar ($4C)', 0x26), ('band 23 bar ($C6)', 0x63)):
    ln = sorted(set(i for i, _ in pix(rows, range(len(rows)), c)))
    print('frame 8 playfield %s: %d lines with code 0x%02X, first %s last %s, pixels per line %s' % (name, len(ln), c, ln[:1], ln[-1:], sorted(set(sum(1 for x in range(160) if rows[i][x] == c) for i in ln))))
title = [(0x17, 'row 1'), (0x1F, 'row 2'), (0x27, 'row 3'), (0x2F, 'row 4'), (0x37, 'row 5')]
for c, nm in title:
    ln = sorted(set(i for i, _ in pix(rows, range(len(rows)), c)))
    print('frame 8 title %s (code 0x%02X): %d lines, first %s last %s, %d px/line' % (nm, c, len(ln), ln[:1], ln[-1:], sum(1 for x in range(160) if rows[ln[0]][x] == c) if ln else 0))
# 2600 twice: glyph pattern at the title rows. Row bands 2..6, 5 pixels... each of 20 PF blocks is 4 pixels wide (x = 4*block), the picture repeats at x=80.
def pf_blocks(r, c): return ''.join('1' if rows[r][4 * b + 1] == c else '0' for b in range(40))
print('title text row 1 (first drawn line of the band), 40 playfield blocks of 4 px, 1 = playfield: %s' % pf_blocks(sorted(set(i for i, _ in pix(rows, range(len(rows)), 0x17)))[0] if False else min(i for i, x in pix(rows, un, 0x17) if x < 4 or True) if False else 0, 0) if False else '')

# ---- ball
def model(n):
    x, d = 60, 2; xs = []
    for _ in range(n):
        xs.append(x); x += d
        if x >= 136 or x < 40: d = -d
    return xs
mx = [None] + model(len(frames))      # frames[0] is the 32-line start-up fragment before the first VSYNC; frames[i] (i >= 1) is the i-th full frame, BALLX = model[i-1]
ballf = []
band9_first = 38 + 8 * 9
for fi in range(len(frames)):
    rows_f, un_f = obj_lines(fi)
    if len(un_f) != 168: ballf.append(None); continue
    lines_f = [i for i in un_f if un_f[0] + 7 * 8 * 0 <= i and i >= un_f[0] + 9 * 8]
    px = pix(rows_f, lines_f, 0x0F)
    ballf.append(px)
ok_frames = [(fi, p) for fi, p in enumerate(ballf) if p]
def ext(p): return min(x for _, x in p), max(x for _, x in p), len(set(i for i, _ in p))
print('ball (colour code 0x0F in bands 9-19): found in %d of %d frames' % (len(ok_frames), len(frames) - 1))
e = {fi: ext(p) for fi, p in ok_frames if fi >= 1}
print('ball width (px) values: %s; rows %s' % (sorted(set(b - a + 1 for a, b, _ in e.values())), sorted(set(n for *_, n in e.values()))))
offs = sorted(set(e[fi][0] - mx[fi] for fi in e))
print('measured ball left edge minus source BALLX, over all frames: %s' % offs)
pat = {}
for fi in sorted(e): pat.setdefault(e[fi][0] - mx[fi], set()).add(mx[fi])
for k in sorted(pat): print('  offset %+d at source BALLX = %s' % (k, sorted(pat[k])))
lx = [e[fi][0] for fi in e]
print('measured ball left edge: min %d max %d over %d frames; source BALLX min %d max %d' % (min(lx), max(lx), len(lx), min(mx[1:]), max(mx[1:])))
print('frame 8 ball left edge %d, frame 9 %d, frame 60 %d (source BALLX %d, %d, %d)' % (e[7][0], e[8][0], e[59][0], mx[7], mx[8], mx[59]))

# ---- audio, per colour clock
def line_start(k): return lines[k][0]
a0 = [a & 15 for a in aud]; a1 = [a >> 4 for a in aud]
print('aud1 over the run: values seen %s (channel 1 unused by the demo)' % sorted(set(a1)))
tr = [i for i in range(1, N) if a0[i] != a0[i - 1]]
print('aud0 values seen %s; transitions: %d' % (sorted(set(a0)), len(tr)))
# line origin of a transition: CLK = (i - start of its line) ; use the line table
import bisect
starts = [l[0] for l in lines]
def clk(i):
    k = bisect.bisect_right(starts, i) - 1
    return k, i - starts[k]
# one frame (frame 8): all transitions inside its lines, per colour clock
k0, n = frames[7]
i0 = starts[k0]; i1 = starts[k0 + n - 1] + 228
ft = [i for i in tr if i0 <= i < i1]
print('frame 8 (colour clocks %d..%d): aud0 transitions at %s' % (i0, i1, ft))
print('  line-relative CLK of each (line, clk): %s' % [clk(i) for i in ft])
d = [b - a for a, b in zip(ft, ft[1:])]
print('  intervals between transitions (colour clocks): %s' % d)
print('  aud0 level in frame 8: %s; aud1 all zero: %s' % (sorted(set(a0[i0:i1])), set(a1[i0:i1]) == {0}))
steps_per_line = 2; line_hz = 3579545 / 228
f_clk = 3579545
half = sum(d) / len(d)
print('  mean half period %.1f colour clocks -> tone %.1f Hz' % (half, f_clk / (2 * half)))
for F in (29,):
    print('  SPG p.43 formula, AUDC 4 (pure, divide by 2), AUDF %d: 31.4 kHz / (2 x (F+1)) with 31.4 kHz = 2 x %.1f Hz = %.1f Hz -> %.1f Hz; half period = (F+1) x 114 = %d colour clocks' % (F, line_hz, 2 * line_hz, 2 * line_hz / (2 * (F + 1)), (F + 1) * 114))

# per-frame frequency over the whole run, with the F the source writes
NOTES = [29, 23, 19, 14, 19, 23, 29, int(sys.argv[3]) if len(sys.argv) > 3 else 31]   # last note: 31 in demo v2, 39 in v1 (argv[3])
print('per-frame tone (frame, mean half-period in colour clocks, measured Hz, expected Hz from the AUDF in effect, AUDF seen):')
bad = 0; rows_out = []
fz = []
for fi in range(1, len(frames) - 1):
    k0, n = frames[fi]; i0 = starts[k0]; i1 = starts[k0 + n - 1] + 228
    t = [i for i in tr if i0 <= i < i1]
    dd = [b - a for a, b in zip(t, t[1:])]
    if len(dd) < 2: rows_out.append((fi + 1, None)); continue
    h = sum(dd) / len(dd); hz = f_clk / (2 * h)
    # the AUDF in effect for most of frame fi+1 was written in the overscan of the previous frame (FRAME = fi): notes[(fi>>4)&7], or 3 (blip) for 8 frames after a bounce
    Fx = NOTES[(fi >> 4) & 7]; exp = 2 * line_hz / (2 * (Fx + 1)); Fb = 3; expb = 2 * line_hz / (2 * (Fb + 1))
    rows_out.append((fi + 1, h, hz, exp, expb))
for r in rows_out:
    if r[1] is None: print('  frame %d: fewer than 2 transitions' % r[0]); continue
    print('  frame %3d: half period %7.1f cc, %7.1f Hz  (note F: %7.1f Hz, blip F=3: %7.1f Hz)' % r)
# a frame is "pure" if its measured tone is within 2.5% of the note frequency or the blip frequency; the others straddle an AUDF/AUDV write (done in the overscan, so one frame can hold two tones)
pure = [r for r in rows_out if r[1] is not None and (abs(r[2] / r[3] - 1) < 0.025 or abs(r[2] / r[4] - 1) < 0.025)]
print('frames 3..%d with a single tone matching the SPG p.43 formula for the AUDF the source wrote (within 2.5%%): %d of %d; the other %d straddle a note change or the blip' % (len(frames) - 1, len(pure), len(rows_out), len(rows_out) - len(pure)))
print('frames that do not (note change or blip on/off inside the frame, or other): %s' % [r[0] for r in rows_out if r not in pure])
print('note frequencies seen (Hz, measured): %s' % sorted(set(round(r[2]) for r in pure)))
bl = [r[0] for r in rows_out if r[1] is not None and abs(r[2] / r[4] - 1) < 0.1]
print('frames with the blip tone (F=3, about 3925 Hz): %s' % bl)

# WAV: aud0 sampled twice a line (CLK 100 and 210: the output only changes at CLK ~40 and ~152), 8-bit mono, rate = 2 x line rate
samples = bytearray(); first = starts[frames[0][0]]
for k in range(frames[0][0], len(lines)):
    for off in (100, 210):
        samples.append(min(255, 128 + (a0[starts[k] + off] - 0) * 6 if False else a0[starts[k] + off] * 16))
rate = round(2 * line_hz)
w = wave.open(os.path.join(HERE, 'demo.wav'), 'wb'); w.setnchannels(1); w.setsampwidth(1); w.setframerate(rate); w.writeframes(bytes(samples)); w.close()
print('WAV: %d samples at %d Hz (%.2f s), unsigned 8-bit, aud0 x 16, sha256 %s' % (len(samples), rate, len(samples) / rate, hashlib.sha256(open(os.path.join(HERE, 'demo.wav'), 'rb').read()).hexdigest()))
