#!/usr/bin/env python3
"""ref/m6507.py (Beru, chip-2600#149): cycle-level model of the 6502/6507 core for the board reference, written from the NMOS 6502
programming model (documented opcodes, bus-cycle sequence per addressing mode, as in the MOS/Rockwell cycle tables), plus spec D6's two
extra opcodes: $04 NOP zp (3 cycles, no register or flag change) and $AB LXA #imm (modelled for imm = $00 only: A = X = 0, N = 0, Z = 1;
other operands are unspecified in the spec, the generator never emits them).  Independent of rtl/cpu/.

Interface: one bus cycle per call pair.
    cpu.req()            -> (addr16, rw, dout)   the bus request of the current cycle (rw 1 = read; dout valid for writes)
    cpu.done(din)        -> completes the cycle (din = the byte read; ignored on a write)
RDY (spec 6.3, chip-6502 spec 2): the core halts only on READ cycles, and not during the reset sequence (cpu.nohalt).  The caller simply does
not call done() on a read cycle while RDY = 0 and nohalt is clear: the same request is presented again (the 6502 holds its address).  Writes always complete.

Reset: reset() puts the core into the 8-cycle sequence: three reads at the PC (0 after reset; 6502 has two, chip-6502's RTL has three, observed
in tests/random/a2600/run_cpu.py), three stack reads at $0100+S, S, S-1, S-2
(no writes), then the vector reads at $FFFC and $FFFD.  Then the first opcode fetch is at the vector.  A = X = Y are unchanged by the
sequence (random at power-on, D7), P = I set, others unchanged.  Whether chip-6502 matches this bus trace is checked in
tests/random/run_cpu.py against the RTL, not assumed here.
"""

N, V, U, B, D, I, Z, C = 0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01


class Cpu:
    def __init__(self):
        self.a = self.x = self.y = 0
        self.s = 0x00          # S = 0 at reset like the RTL; the three stack reads leave it at $FD
        self.p = I | U
        self.pc = 0
        self.gen = None
        self.cur = None
        self.reset()

    # ---------------------------------------------------------------- interface
    def reset(self, pc_junk=0):
        self.nohalt = True     # RDY is ignored during the reset sequence (observed on the RTL, run_cpu.py)
        self.gen = self._reset_seq(pc_junk)
        self.cur = next(self.gen)

    def req(self):
        return self.cur

    def done(self, din):
        self.cur = self.gen.send(din & 0xFF)

    # ---------------------------------------------------------------- helpers
    def _fl(self, v):
        self.p = (self.p & ~(N | Z)) | (N if v & 0x80 else 0) | (Z if (v & 0xFF) == 0 else 0)

    def _push(self, v):
        r = (0x100 | self.s, 0, v)
        self.s = (self.s - 1) & 0xFF
        return r

    def _reset_seq(self, pc_junk):
        for _ in range(3):
            yield (pc_junk & 0xFFFF, 1, 0)
        for _ in range(3):
            yield (0x100 | self.s, 1, 0)
            self.s = (self.s - 1) & 0xFF
        self.p |= I | U
        lo = yield (0xFFFC, 1, 0)
        hi = yield (0xFFFD, 1, 0)
        self.nohalt = False
        self.pc = lo | (hi << 8)
        while True:
            yield from self._instr()

    def _fetch(self):
        d = yield (self.pc, 1, 0)
        self.pc = (self.pc + 1) & 0xFFFF
        return d

    # ---------------------------------------------------------------- ALU
    def _adc(self, m):
        a, c = self.a, self.p & C
        if self.p & D:
            lo = (a & 15) + (m & 15) + c
            hi = (a >> 4) + (m >> 4)
            z = (a + m + c) & 0xFF == 0
            if lo > 9: lo += 6
            if lo > 15: hi += 1
            n = hi & 8
            v = (~(a ^ m) & (a ^ (hi << 4)) & 0x80) != 0
            if hi > 9: hi += 6
            r = ((hi << 4) | (lo & 15)) & 0xFF
            cf = hi > 15
            self.p = (self.p & ~(N | V | Z | C)) | (N if n else 0) | (V if v else 0) | (Z if z else 0) | (C if cf else 0)
            self.a = r
        else:
            t = a + m + c
            v = (~(a ^ m) & (a ^ t) & 0x80) != 0
            self.a = t & 0xFF
            self.p = (self.p & ~(V | C)) | (V if v else 0) | (C if t > 255 else 0)
            self._fl(self.a)

    def _sbc(self, m):
        a, c = self.a, self.p & C
        t = a - m - (1 - c)
        v = ((a ^ m) & (a ^ t) & 0x80) != 0
        if self.p & D:
            lo = (a & 15) - (m & 15) - (1 - c)
            hi = (a >> 4) - (m >> 4)
            if lo < 0:
                lo -= 6; hi -= 1
            if hi < 0: hi -= 6
            r = ((hi << 4) | (lo & 15)) & 0xFF
            cf = t >= 0
            self.p = (self.p & ~(V | C)) | (V if v else 0) | (C if cf else 0)
            self._fl(t & 0xFF)          # NMOS: N, Z from the binary result
            self.a = r
        else:
            self.a = t & 0xFF
            self.p = (self.p & ~(V | C)) | (V if v else 0) | (C if t >= 0 else 0)
            self._fl(self.a)

    def _cmp(self, r, m):
        t = r - m
        self.p = (self.p & ~C) | (C if t >= 0 else 0)
        self._fl(t & 0xFF)

    def _alu(self, op, m):
        """read-type operation op on operand m."""
        if op == 'ora': self.a |= m; self._fl(self.a)
        elif op == 'and': self.a &= m; self._fl(self.a)
        elif op == 'eor': self.a ^= m; self._fl(self.a)
        elif op == 'adc': self._adc(m)
        elif op == 'sbc': self._sbc(m)
        elif op == 'cmp': self._cmp(self.a, m)
        elif op == 'cpx': self._cmp(self.x, m)
        elif op == 'cpy': self._cmp(self.y, m)
        elif op == 'lda': self.a = m; self._fl(m)
        elif op == 'ldx': self.x = m; self._fl(m)
        elif op == 'ldy': self.y = m; self._fl(m)
        elif op == 'bit':
            self.p = (self.p & ~(N | V | Z)) | (m & (N | V)) | (Z if (self.a & m) == 0 else 0)
        elif op == 'nop': pass
        elif op == 'lxa': self.a = self.x = m; self._fl(m)       # $AB, imm = 0 only
        else: raise ValueError(op)

    def _rmw(self, op, m):
        c = self.p & C
        if op == 'asl': self.p = (self.p & ~C) | (C if m & 0x80 else 0); r = (m << 1) & 0xFF
        elif op == 'lsr': self.p = (self.p & ~C) | (C if m & 1 else 0); r = m >> 1
        elif op == 'rol': self.p = (self.p & ~C) | (C if m & 0x80 else 0); r = ((m << 1) | c) & 0xFF
        elif op == 'ror': self.p = (self.p & ~C) | (C if m & 1 else 0); r = (m >> 1) | (0x80 if c else 0)
        elif op == 'inc': r = (m + 1) & 0xFF
        elif op == 'dec': r = (m - 1) & 0xFF
        else: raise ValueError(op)
        self._fl(r)
        return r

    # ---------------------------------------------------------------- instruction decode
    READ = {'ora': 0x01, 'and': 0x21, 'eor': 0x41, 'adc': 0x61, 'cmp': 0xC1, 'sbc': 0xE1, 'lda': 0xA1}
    # opcode -> (kind, op, mode): kind r(ead) w(rite) m(rmw)
    TABLE = {}

    @classmethod
    def _build(cls):
        T = cls.TABLE
        g1 = ['ora', 'and', 'eor', 'adc', 'sta', 'lda', 'cmp', 'sbc']
        m1 = {0: 'izx', 1: 'zp', 2: 'imm', 3: 'abs', 4: 'izy', 5: 'zpx', 6: 'aby', 7: 'abx'}
        for i, op in enumerate(g1):
            for m, mode in m1.items():
                if op == 'sta' and mode == 'imm': continue
                T[i * 32 + m * 4 + 1] = ('w' if op == 'sta' else 'r', op, mode)
        g2 = ['asl', 'rol', 'lsr', 'ror', 'stx', 'ldx', 'dec', 'inc']
        m2 = {0: 'imm', 1: 'zp', 2: 'acc', 3: 'abs', 5: 'zpx', 7: 'abx'}
        for i, op in enumerate(g2):
            for m, mode in m2.items():
                if mode == 'imm' and op != 'ldx': continue
                if mode == 'acc' and op not in ('asl', 'rol', 'lsr', 'ror'): continue
                if op in ('stx', 'ldx'):
                    if mode in ('acc',): continue
                    if mode == 'abx': mode = 'aby'
                    if mode == 'zpx': mode = 'zpy'
                    if op == 'stx' and mode in ('imm', 'aby'): continue
                    T[i * 32 + m * 4 + 2] = ('w' if op == 'stx' else 'r', op, mode)
                else:
                    T[i * 32 + m * 4 + 2] = ('a' if mode == 'acc' else 'm', op, mode)
        # group 0
        for opc, op, mode in [(0x24, 'bit', 'zp'), (0x2C, 'bit', 'abs'), (0x84, 'sty', 'zp'), (0x8C, 'sty', 'abs'), (0x94, 'sty', 'zpx'),
                              (0xA0, 'ldy', 'imm'), (0xA4, 'ldy', 'zp'), (0xAC, 'ldy', 'abs'), (0xB4, 'ldy', 'zpx'), (0xBC, 'ldy', 'abx'),
                              (0xC0, 'cpy', 'imm'), (0xC4, 'cpy', 'zp'), (0xCC, 'cpy', 'abs'),
                              (0xE0, 'cpx', 'imm'), (0xE4, 'cpx', 'zp'), (0xEC, 'cpx', 'abs')]:
            T[opc] = ('w' if op == 'sty' else 'r', op, mode)
        T[0x04] = ('r', 'nop', 'zp')           # D6
        T[0xAB] = ('r', 'lxa', 'imm')          # D6, imm = 0
        T[0x4C] = ('j', 'jmp', 'abs'); T[0x6C] = ('j', 'jmp', 'ind')
        for opc, op in [(0x10, 'bpl'), (0x30, 'bmi'), (0x50, 'bvc'), (0x70, 'bvs'), (0x90, 'bcc'), (0xB0, 'bcs'), (0xD0, 'bne'), (0xF0, 'beq')]:
            T[opc] = ('b', op, 'rel')
        for opc, op in [(0x18, 'clc'), (0x38, 'sec'), (0x58, 'cli'), (0x78, 'sei'), (0xB8, 'clv'), (0xD8, 'cld'), (0xF8, 'sed'),
                        (0xAA, 'tax'), (0x8A, 'txa'), (0xA8, 'tay'), (0x98, 'tya'), (0xBA, 'tsx'), (0x9A, 'txs'),
                        (0xE8, 'inx'), (0xCA, 'dex'), (0xC8, 'iny'), (0x88, 'dey'), (0xEA, 'nop')]:
            T[opc] = ('i', op, 'imp')
        T[0x48] = ('s', 'pha', 'imp'); T[0x08] = ('s', 'php', 'imp'); T[0x68] = ('s', 'pla', 'imp'); T[0x28] = ('s', 'plp', 'imp')
        T[0x20] = ('c', 'jsr', 'abs'); T[0x60] = ('c', 'rts', 'imp'); T[0x40] = ('c', 'rti', 'imp'); T[0x00] = ('c', 'brk', 'imp')

    def _ea(self, mode, kind):
        """generator: runs the address cycles, returns the effective address.  kind r/w/m (page-cross dummy rule)."""
        if mode == 'zp':
            a = yield from self._fetch(); return a
        if mode in ('zpx', 'zpy'):
            a = yield from self._fetch()
            yield (a, 1, 0)
            return (a + (self.x if mode == 'zpx' else self.y)) & 0xFF
        if mode == 'abs':
            lo = yield from self._fetch(); hi = yield from self._fetch(); return lo | (hi << 8)
        if mode in ('abx', 'aby'):
            lo = yield from self._fetch(); hi = yield from self._fetch()
            idx = self.x if mode == 'abx' else self.y
            base = lo | (hi << 8); ea = (base + idx) & 0xFFFF
            if kind != 'r' or (lo + idx) > 255:
                yield ((base & 0xFF00) | (ea & 0xFF), 1, 0)
            return ea
        if mode == 'izx':
            z = yield from self._fetch()
            yield (z, 1, 0)
            z = (z + self.x) & 0xFF
            lo = yield (z, 1, 0); hi = yield ((z + 1) & 0xFF, 1, 0)
            return lo | (hi << 8)
        if mode == 'izy':
            z = yield from self._fetch()
            lo = yield (z, 1, 0); hi = yield ((z + 1) & 0xFF, 1, 0)
            base = lo | (hi << 8); ea = (base + self.y) & 0xFFFF
            if kind != 'r' or (lo + self.y) > 255:
                yield ((base & 0xFF00) | (ea & 0xFF), 1, 0)
            return ea
        raise ValueError(mode)

    def _instr(self):
        opc = yield from self._fetch()
        kind, op, mode = self.TABLE[opc]
        if kind == 'r':
            if mode == 'imm':
                m = yield from self._fetch()
            else:
                ea = yield from self._ea(mode, 'r')
                m = yield (ea, 1, 0)
            self._alu(op, m)
        elif kind == 'w':
            ea = yield from self._ea(mode, 'w')
            v = {'sta': self.a, 'stx': self.x, 'sty': self.y}[op]
            yield (ea, 0, v)
        elif kind == 'm':
            ea = yield from self._ea(mode, 'm')
            m = yield (ea, 1, 0)
            yield (ea, 0, m)
            yield (ea, 0, self._rmw(op, m))
        elif kind == 'a':
            yield (self.pc, 1, 0)
            self.a = self._rmw(op, self.a)
        elif kind == 'i':
            yield (self.pc, 1, 0)
            self._implied(op)
        elif kind == 'b':
            off = yield from self._fetch()
            take = {'bpl': not self.p & N, 'bmi': self.p & N, 'bvc': not self.p & V, 'bvs': self.p & V,
                    'bcc': not self.p & C, 'bcs': self.p & C, 'bne': not self.p & Z, 'beq': self.p & Z}[op]
            if take:
                yield (self.pc, 1, 0)
                if off & 0x80: off -= 256
                npc = (self.pc + off) & 0xFFFF
                if (npc ^ self.pc) & 0xFF00:
                    yield ((self.pc & 0xFF00) | (npc & 0xFF), 1, 0)
                self.pc = npc
        elif kind == 'j':
            lo = yield from self._fetch(); hi = yield from self._fetch()
            if mode == 'abs':
                self.pc = lo | (hi << 8)
            else:
                p = lo | (hi << 8)
                l2 = yield (p, 1, 0)
                h2 = yield ((p & 0xFF00) | ((p + 1) & 0xFF), 1, 0)
                self.pc = l2 | (h2 << 8)
        elif kind == 's':
            yield (self.pc, 1, 0)
            if op == 'pha': yield self._push(self.a)
            elif op == 'php': yield self._push(self.p | B | U)
            else:
                yield (0x100 | self.s, 1, 0)
                self.s = (self.s + 1) & 0xFF
                v = yield (0x100 | self.s, 1, 0)
                if op == 'pla': self.a = v; self._fl(v)
                else: self.p = (v & ~B) | U
        else:
            yield from self._ctl(op)

    def _implied(self, op):
        if op == 'clc': self.p &= ~C
        elif op == 'sec': self.p |= C
        elif op == 'cli': self.p &= ~I
        elif op == 'sei': self.p |= I
        elif op == 'clv': self.p &= ~V
        elif op == 'cld': self.p &= ~D
        elif op == 'sed': self.p |= D
        elif op == 'tax': self.x = self.a; self._fl(self.x)
        elif op == 'txa': self.a = self.x; self._fl(self.a)
        elif op == 'tay': self.y = self.a; self._fl(self.y)
        elif op == 'tya': self.a = self.y; self._fl(self.a)
        elif op == 'tsx': self.x = self.s; self._fl(self.x)
        elif op == 'txs': self.s = self.x
        elif op == 'inx': self.x = (self.x + 1) & 0xFF; self._fl(self.x)
        elif op == 'dex': self.x = (self.x - 1) & 0xFF; self._fl(self.x)
        elif op == 'iny': self.y = (self.y + 1) & 0xFF; self._fl(self.y)
        elif op == 'dey': self.y = (self.y - 1) & 0xFF; self._fl(self.y)

    def _ctl(self, op):
        if op == 'jsr':
            lo = yield from self._fetch()
            yield (0x100 | self.s, 1, 0)
            yield self._push(self.pc >> 8)
            yield self._push(self.pc & 0xFF)
            hi = yield (self.pc, 1, 0)
            self.pc = lo | (hi << 8)
        elif op == 'rts':
            yield (self.pc, 1, 0)
            yield (0x100 | self.s, 1, 0)
            self.s = (self.s + 1) & 0xFF
            lo = yield (0x100 | self.s, 1, 0)
            self.s = (self.s + 1) & 0xFF
            hi = yield (0x100 | self.s, 1, 0)
            self.pc = lo | (hi << 8)
            yield (self.pc, 1, 0)
            self.pc = (self.pc + 1) & 0xFFFF
        elif op == 'rti':
            yield (self.pc, 1, 0)
            yield (0x100 | self.s, 1, 0)
            self.s = (self.s + 1) & 0xFF
            v = yield (0x100 | self.s, 1, 0)
            self.p = (v & ~B) | U
            self.s = (self.s + 1) & 0xFF
            lo = yield (0x100 | self.s, 1, 0)
            self.s = (self.s + 1) & 0xFF
            hi = yield (0x100 | self.s, 1, 0)
            self.pc = lo | (hi << 8)
        else:   # brk
            yield (self.pc, 1, 0)
            self.pc = (self.pc + 1) & 0xFFFF
            yield self._push(self.pc >> 8)
            yield self._push(self.pc & 0xFF)
            yield self._push(self.p | B | U)
            self.p |= I
            lo = yield (0xFFFE, 1, 0)
            hi = yield (0xFFFF, 1, 0)
            self.pc = lo | (hi << 8)


Cpu._build()

# opcodes the random generator may use: everything in TABLE except BRK/RTI/JSR/RTS/JMP/branches/stack-changing ones are handled by the
# program generator (it builds control flow itself); see tests/random/a2600/gen.py
DOCUMENTED = sorted(k for k in Cpu.TABLE if k not in (0x04, 0xAB))
