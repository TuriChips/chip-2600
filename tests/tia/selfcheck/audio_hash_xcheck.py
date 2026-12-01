#!/usr/bin/env python3
"""Cross-check of the tb_audio.sv model against Igris's gate-level script (TuriChips/turichips docs/2600/audio_sim.py, spec 6.10).
Reproduces the per-CLK expected-output hashes tb_audio.sv prints for section A ("hash A code C F f: <FNV-1a over aud per CLK>").
Usage: python3 audio_hash_xcheck.py <dir containing audio_sim.py>   (fetch it: gh api repos/TuriChips/turichips/contents/docs/2600/audio_sim.py --jq .content | base64 -d)
The channel is built in the section 5 reset state (registers 0) and AUDC/AUDF are written at CLK 3 of line 0 (write cycle 0), AUDV = 11."""
import sys
sys.path.insert(0, sys.argv[1])
import audio_sim as A
def spg(c): return {0: 1, 11: 1, 1: 15, 2: 465, 3: 465, 4: 2, 5: 2, 6: 31, 10: 31, 7: 31, 8: 511, 9: 31, 12: 6, 13: 6}.get(c, 93)
def trace(code, F, lines):
    ch = A.Channel(0, 0, 15); tr = []; hold = None; until = -1
    for ln in range(lines):
        for c in range(228):
            if ln == 0 and c == 3: ch.audc, ch.audf = code, F
            for t, k in A.LINE_EVENTS:
                if t == c and not (ln == 0 and c == 4):   # no AΦ1 in the first line after rst (SHB = 0, Beru #110)
                    before = ch.s[3]; ch.event(k)
                    if k == 'A2': hold, until = before, c + 4
            tr.append(hold if c < until else ch.s[3])
        until -= 228
    return tr
for code, F in [(0, 0), (0, 1), (0, 31)] + [(c, 0) for c in range(1, 16)]:
    steps = 2 * spg(code) + 64; nl = (steps * (F + 1) + 1) // 2 + 20
    hv = 0x811c9dc5
    for b in trace(code, F, nl): hv = ((hv ^ (11 if b else 0)) * 0x01000193) & 0xffffffff
    print("hash A code %d F %d: %08x" % (code, F, hv))
