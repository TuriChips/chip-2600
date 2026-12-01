#!/usr/bin/env python3
"""MVT screenshot compare + PNG writer (spec 9 item 1, caveat (d)).  chip-2600#119.
  mvt_cmp.py cmp  <mvt_dir> <ours.codes> <ref.png> <ours_out.png>
      ours.codes = N x 160 bytes of 7-bit codes (tests/mvt/mvt_main.cpp). Compares with sw/mvt_ref.py ref_codes(),
      pixel-exact, and reports HEIGHT separately (docs/mvt-report.md section 4 rule 4: no leniency for a short frame).
      Prints one line: SHOT PASS|FAIL ...  Also writes our frame as a PNG (NTSC palette, testbench only).
  mvt_cmp.py png  <mvt_dir> <ours.codes> <ours_out.png>      write the PNG only
  mvt_cmp.py roundtrip <mvt_dir>                              self-check: codes -> PNG -> decode -> codes
Nothing from MVT is copied: the palette is read from the pinned missingno source at run time."""
import os, struct, sys, zlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sw'))
import mvt_ref

W = 160

def read_codes(path):
    b = open(path, 'rb').read()
    assert len(b) % W == 0, 'codes file is not a multiple of 160'
    return [list(b[i:i + W]) for i in range(0, len(b), W)]

def write_png(path, rows, pal):
    h = len(rows)
    raw = b''.join(b'\x00' + b''.join(bytes(pal[c & 0x7F]) + b'\xff' for c in r) for r in rows)
    def chunk(t, d): c = struct.pack('>I', len(d)) + t + d; return c + struct.pack('>I', zlib.crc32(t + d))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W, h, 8, 6, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))

def main(a):
    cmd, d = a[0], a[1]
    pal = mvt_ref.ntsc_palette(d)
    if cmd == 'roundtrip':
        rows = [[(x * 3 + y) & 0x7F for x in range(W)] for y in range(259)]
        write_png('/tmp/mvt_rt.png', rows, pal)
        w, h, back = mvt_ref.ref_codes('/tmp/mvt_rt.png', mvt_ref.inverse_map(d))
        ok = (w, h, back) == (W, 259, rows); print('ROUNDTRIP', 'OK' if ok else 'MISMATCH'); return 0 if ok else 1
    ours = read_codes(a[2])
    if cmd == 'png': write_png(a[3], ours, pal); return 0
    write_png(a[4], ours, pal)
    rw, rh, ref = mvt_ref.ref_codes(a[3], mvt_ref.inverse_map(d))
    rows = min(len(ours), rh)
    bad = [(x, y, ours[y][x], ref[y][x]) for y in range(rows) for x in range(W) if ours[y][x] != ref[y][x]]
    height = 'height ok' if len(ours) == rh else 'HEIGHT %d vs reference %d' % (len(ours), rh)
    ok = rw == W and not bad and len(ours) == rh
    first = ' first=' + ','.join('(x%d,y%d ours=%02X ref=%02X)' % b for b in bad[:3]) if bad else ''
    print('SHOT %s mismatches=%d of %d px (%d rows compared), %s%s' % ('PASS' if ok else 'FAIL', len(bad), rows * W, rows, height, first))
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
