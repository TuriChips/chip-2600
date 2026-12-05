# docs/size_latency_341.py (Igris, chip-2600#341). Usage: python3 docs/size_latency_341.py <rom.a26> [frames=12]
# For each MVT ROM: run the ref board, report every tick in which a missile/ball's size lines (NUSIZx D5-D4, CTRLPF D5-D4) change while the
# object is enabled, its window is open and k < width differs between the old and the new size (the only case where the consumer latency of the
# size lines can change a pixel or a collision).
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
        size = (r['nusiz%d' % k] >> 4) & 3 if k < 2 else (r['ctrlpf'] >> 4) & 3
        m = t.mg[k]
        if prev[k] is not None and size != prev[k] and m.active and en_of(r, k) and (m.cnt < MB.width(size)) != (m.cnt < MB.width(prev[k])):
            ev.append((n // 456, (n % 456) // 2, ('m0', 'm1', 'bl')[k], prev[k], size, m.cnt))
        prev[k] = size
name = '/'.join(sys.argv[1].split('/')[-2:])
print(name, 'ticks', n, 'events', len(ev), ev[:6]); sys.stdout.flush()
