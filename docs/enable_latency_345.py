# docs/enable_latency_345.py (Igris, chip-2600#345). Usage: python3 docs/enable_latency_345.py <rom.a26> [frames=12]
# For each MVT ROM: run the ref board, report every tick in which a missile/ball's effective enable changes while its ring is in a lit state
# (the only case where the consumer latency of ENAMx/ENABL/VDELBL/RESMPx/GRP1-copy can change a pixel or a collision).
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ref'))
import a2600, tia_mbgfx as MB
rom = open(sys.argv[1], 'rb').read()
if len(rom) == 2048: rom = rom * 2
b = a2600.Board(rom); t = b.tia
FR = int(sys.argv[2]) if len(sys.argv) > 2 else 6
prev = [None] * 3; ev = []; n = 0; verdict = None; after = 0
def en_of(r, k):
    if k < 2: return int(bool((r['enam%d' % k]) and not r['resmp%d' % k]))
    return int(bool(r['enabl_old'] if r['vdelbl'] else r['enabl']))
while n < FR * 262 * 456:
    b.step(); n += 1
    while b.log:
        tt, a, rw, d, _h = b.log.pop(0)
        if not rw and not a & 0x1000 and a & 0x80 and not a & 0x200 and (a & 0x7f) == 0 and d in (0xA5, 0x5A) and verdict is None: verdict = d; after = n
    if verdict is not None and n - after > 3 * 228 * 4: break
    r = t.r
    for k in range(3):
        e = en_of(r, k); m = t.mg[k]
        size = (r['nusiz%d' % k] >> 4) & 3 if k < 2 else (r['ctrlpf'] >> 4) & 3
        lit = m.active and m.cnt < MB.width(size)
        if prev[k] is not None and e != prev[k] and lit:
            ev.append((n // 456, (n % 456) // 2, ('m0', 'm1', 'bl')[k], e, r['vblank'] & 2))
        prev[k] = e
name = '/'.join(sys.argv[1].split('/')[-2:])
print(name, 'ticks', n, 'events', len(ev), ev[:6]); sys.stdout.flush()
