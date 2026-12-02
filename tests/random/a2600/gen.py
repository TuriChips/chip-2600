"""tests/random/a2600/gen.py (Beru, chip-2600#149): random 6507 programs for the CPU-level and board-level random tests.

A program is a 4 KB ROM image (cartridge, A11..A0, mapped at $1000..$1FFF, reset vector $1000).  Instruction mix: all documented opcodes
plus D6's $04 (NOP zp) and $AB #$00, with legal control flow:
  * branches, JMP abs and JMP (ind) land on instruction starts (ind through a pointer table in ROM, one entry across a page end: the NMOS bug);
  * JSR goes to an RTS stub, BRK to an RTI stub through the IRQ vector (so RTS/RTI always return to a legal place);
  * PHA/PHP are always followed by PLA/PLP (S never drifts), TXS only in the prologue; the second instruction of a pair is never a jump target.
Modes:  'cpu'   addresses are drawn from RAM $0000-$0FFF (the cpu-only bench has 4 KB RAM below the ROM);
        'board' addresses are drawn from TIA / RIOT / RAM / ROM with mirrors, writes biased to TIA and RIOT registers (spec 8.2 C8).
Everything is a function of the rng, so a seed reproduces the program.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "ref"))
from m6507 import Cpu

T = Cpu.TABLE
MODE_LEN = {'imm': 2, 'zp': 2, 'zpx': 2, 'zpy': 2, 'abs': 3, 'abx': 3, 'aby': 3, 'izx': 2, 'izy': 2, 'acc': 1, 'imp': 1, 'rel': 2, 'ind': 3}
def oplen(opc):
    return 2 if opc == 0x00 else MODE_LEN[T[opc][2]]       # BRK has a padding byte


RTS_AT, RTI_AT, PTR_AT, PTR_N = 0xFE0, 0xFE1, 0xF00, 32     # ROM offsets
TIA_W = list(range(0x2D))
# write registers by weight: the picture and its timing first, sync strobes rare (RSYNC / VSYNC / VBLANK / WSYNC would otherwise dominate the run)
_W = {0x00: 1, 0x01: 1, 0x02: 8, 0x03: 1, 0x2C: 3, 0x2A: 6, 0x2B: 3}
for _r in range(0x2D):
    _W.setdefault(_r, 5 if _r not in range(0x10, 0x15) else 7)
TIA_HOT = [r for r, w in _W.items() for _ in range(w)]
RIOT_IO = [0x280, 0x281, 0x282, 0x283, 0x284, 0x285, 0x294, 0x295, 0x296, 0x297, 0x2A4, 0x2A5, 0x2A6, 0x2A7]


def board_addr(rng, write):
    r = rng.random()
    if r < (0.55 if write else 0.25):                       # TIA, with mirrors (A12 = 0, A7 = 0)
        reg = rng.choice(TIA_HOT) if write else rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0xA, 0xB, 0xC, 0xD, 0xE, 0xF])
        return reg | (rng.choice([0, 0x40, 0x100, 0x140, 0x200, 0x300, 0x500]) if rng.random() < 0.3 else 0)
    if r < (0.75 if write else 0.45):                        # RIOT I/O and timer (A12 = 0, A7 = 1, A9 = 1)
        return rng.choice(RIOT_IO) | (rng.choice([0, 0x100, 0x400, 0x500]) if rng.random() < 0.3 else 0)
    if r < (0.9 if write else 0.7):                          # RIOT RAM (A7 = 1, A9 = 0)
        return 0x80 | rng.randrange(0x80) | (rng.choice([0, 0x100, 0x400]) if rng.random() < 0.3 else 0)
    return 0x1000 | rng.randrange(0x1000)                    # cartridge


def pick_target(rng, starts, i, end, nojump):
    """mostly forward (the program falls through to its end and loops), a few short backward jumps: every instruction gets executed."""
    for _ in range(20):
        if rng.random() < 0.06 and i > 3:
            j = max(0, i - rng.randrange(1, 8))
        else:
            j = i + 1 + int(rng.expovariate(1 / 5.0))
        if j >= len(starts): return end
        if j not in nojump: return starts[j]
    return end


def cpu_addr(rng, write):
    return rng.randrange(0x1000)


def build(rng, mode='board', n=300):
    """returns (rom bytes (4096), op list)."""
    addr_of = board_addr if mode == 'board' else cpu_addr
    ops = []           # (opcode, operand kind, operand)
    nojump = set()     # op indices that must not be a jump target (the PLA/PLP of a PHA/PHP pair: S would drift)
    pool = [o for o, (k, op, m) in T.items() if k in ('r', 'w', 'm', 'a', 'i') and op != 'txs']
    ctl = ['branch', 'jmp', 'jmpind', 'jsr', 'brk', 'pair']
    ops += [(0xA2, 'b', 0xFF), (0x9A, None, 0), (0xA9, 'b', rng.randrange(256)), (0xA0, 'b', rng.randrange(256)), (0xA2, 'b', rng.randrange(256))]
    if rng.random() < 0.5:
        ops.append((0xD8, None, 0))
    if mode == 'board':       # a visible picture from the start: colours, playfield, objects, motion
        for reg in (0x09, 0x06, 0x07, 0x08, 0x04, 0x05, 0x0A, 0x0D, 0x0E, 0x0F, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27):
            v = rng.randrange(256)
            if reg in (0x1D, 0x1E, 0x1F): v |= 2
            if reg == 0x09: v = rng.randrange(256) & 0xEE
            ops.append((0xA9, 'b', v)); ops.append((0x85, 'b', reg))
        for reg in (0x10, 0x11, 0x12, 0x13, 0x14):
            ops.append((0x85, 'b', reg))
    for _ in range(n):
        r = rng.random()
        if r < 0.12:
            c = rng.choice(ctl)
            if c == 'branch': ops.append((rng.choice([0x10, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0]), 't', None))
            elif c == 'jmp': ops.append((0x4C, 't', None))
            elif c == 'jmpind': ops.append((0x6C, 'p', rng.randrange(PTR_N + 1)))
            elif c == 'jsr': ops.append((0x20, 'r', None))
            elif c == 'brk': ops.append((0x00, 'b', rng.randrange(256)))
            else:
                a = rng.choice([0x48, 0x08]); ops.append((a, None, 0)); nojump.add(len(ops)); ops.append((0x68 if a == 0x48 else 0x28, None, 0))
            continue
        if r < 0.30 and mode == 'board':               # LDA #v ; STA reg: keeps the interesting writes frequent
            ops.append((0xA9, 'b', rng.randrange(256)))
            ops.append((rng.choice([0x85, 0x8D]), 'a', addr_of(rng, True)))
            continue
        op = rng.choice(pool)
        if op == 0xAB:
            ops.append((0xAB, 'b', 0)); continue
        k, name, m = T[op]
        write = k in ('w', 'm')
        if m == 'imm': ops.append((op, 'b', rng.randrange(256)))
        elif m in ('imp', 'acc'): ops.append((op, None, 0))
        elif m in ('zp', 'zpx', 'zpy'): ops.append((op, 'b', addr_of(rng, write) & 0xFF))
        elif m in ('izx', 'izy'): ops.append((op, 'b', rng.randrange(256)))
        else: ops.append((op, 'a', addr_of(rng, write)))
    # layout
    pos, starts = 0, []
    for o in ops:
        starts.append(pos)
        pos += oplen(o[0])
    assert pos < 0xAF0, pos
    sset = set(starts) | {pos}
    rom = bytearray(4096)
    for i, (opc, kind, arg) in enumerate(ops):
        p = starts[i]
        rom[p] = opc
        ml = oplen(opc)
        if kind == 'b': rom[p + 1] = arg
        elif kind == 'a': rom[p + 1], rom[p + 2] = arg & 0xFF, (arg >> 8) & 0xFF
        elif kind == 't':
            tgt = pick_target(rng, starts, i, pos, nojump)
            if ml == 2:
                off = tgt - (p + 2)
                rom[p + 1] = off & 0xFF if -128 <= off <= 127 else 0
            else:
                rom[p + 1], rom[p + 2] = tgt & 0xFF, 0x10 | (tgt >> 8)
        elif kind == 'r': rom[p + 1], rom[p + 2] = RTS_AT & 0xFF, 0x10 | (RTS_AT >> 8)
        elif kind == 'p':
            ptr = (0x1000 | (PTR_AT + 2 * arg)) if arg < PTR_N else 0x1BFF
            rom[p + 1], rom[p + 2] = ptr & 0xFF, ptr >> 8
    rom[pos] = 0x4C; rom[pos + 1], rom[pos + 2] = 0x00, 0x10          # end: loop to the start
    okst = [st for j, st in enumerate(starts) if j not in nojump]
    for k in range(PTR_N):
        t = okst[rng.randrange(len(okst))] | 0x1000
        rom[PTR_AT + 2 * k], rom[PTR_AT + 2 * k + 1] = t & 0xFF, t >> 8
    t = okst[rng.randrange(len(okst))] | 0x1000
    rom[0xBFF], rom[0xB00] = t & 0xFF, t >> 8
    rom[RTS_AT] = 0x60; rom[RTI_AT] = 0x40
    rom[0xFFC], rom[0xFFD] = 0x00, 0x10
    rom[0xFFE], rom[0xFFF] = RTI_AT & 0xFF, 0x10 | (RTI_AT >> 8)
    return bytes(rom), ops
