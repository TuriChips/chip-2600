#!/usr/bin/env python3
"""ref/a2600.py (Beru, chip-2600#149): reference model of the board (spec 2.3, 8.1, 8.2 C8-equivalent): the 6507 (ref/m6507.py), the TIA
(ref/tia.py), the RIOT (ref/m6532.py), a 4 KB cartridge, the address decode, the data-bus residue and the idle inputs.  One step() per model tick (D2).

Board wiring (spec 8.1, FSM Table 4-1):
  A12 = 1                    cartridge, A11..A0 (a 2 KB image is mirrored by the caller passing 4 KB)
  A12 = 0, A7 = 0            TIA   (cs0 = A12, cs3 = A7, cs1 = 1, cs2 = 0; a = A5..A0, writes decode A0-A5, reads A0-A3)
  A12 = 0, A7 = 1            RIOT  (cs1 = A7, cs2_n = A12, rs_n = A9: 0 RAM A6..A0, 1 I/O and timer)
  A15..A13 are not connected (6507).  Phi2 = the TIA's Phi0 (spec 4.2, D3).  One CPU cycle = one Phi2 pulse; the RIOT is stepped once per pulse
  whatever RDY does (spec 2.2 `ce`), the TIA reads are combinational while Phi2 = 1.
Bus residue (spec 8.1): the data bus keeps the last value any chip or the CPU drove, per bit.  A read cycle: the TIA drives D7/D6 when its d_oe says so,
  the RIOT all eight bits when selected, the cartridge all eight; every other bit is the residue.  A write cycle: the CPU drives all eight.
Idle inputs (spec 8.1): swcha_in = $FF, inpt = 6'b111111, swchb_in = $0B.

Model choices the spec does not fix (named so a ruling is one line; each is listed in tests/random/a2600/README.md):
  RDY_SAMPLE   the CPU's RDY and read data are taken in the last Phi2-high tick of the cycle (spec 4.3 C2's sampling tick)
  RESET_TICKS  rst is high for this many ticks from tick 0; the CPU's reset sequence starts at the first Phi2 pulse after rst falls (run_cpu.py: the
               RTL core spends 3 cycles at address 0, 3 stack reads, then the vector, RDY ignored until the first opcode fetch)
Per-tick outputs: phi0 syn blk lum col aud0 aud1 rdy, plus the taps a (13 bits), d (8), rw of the CPU bus; taps are only defined while Phi2 = 1 (the
caller compares them in the last Phi2-high tick of each cycle, tap_tick = True one tick late, see run_a2600.mark_taps).
"""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m6507, m6532, tia as T

IDLE_SWCHA, IDLE_SWCHB, IDLE_INPT = 0xFF, 0x0B, 0x3F


class Board:
    RESET_TICKS = 8

    def __init__(self, rom, rng=None, poweron=False):
        assert len(rom) == 4096
        self.rom = bytes(rom)
        self.tia = T.Tia(); self.riot = m6532.M6532(); self.cpu = m6507.Cpu()
        self.residue = 0
        if poweron:
            self.tia.poweron(rng); self.riot.power_on(rng)
        self.tick = 0
        self.prev_phi = 1
        self.cap = None            # data/RDY captured in the last Phi2-high tick
        self.swcha, self.swchb, self.inpt = IDLE_SWCHA, IDLE_SWCHB, IDLE_INPT
        self.cycle = 0
        self.log = []              # per completed cycle: (tick, addr, rw, data)

    # -------------------------------------------------------------- decode
    @staticmethod
    def region(a):
        if a & 0x1000: return 'cart'
        return 'tia' if not a & 0x80 else 'riot'

    def step(self):
        t = self.tick
        rst = int(t < self.RESET_TICKS)
        a16, rw, dout = self.cpu.req()
        a = a16 & 0x1FFF
        reg = self.region(a)
        bus_d = dout if not rw else self.residue
        # CPU address phase is held through the cycle; the TIA latches in its Phi2-high ticks (spec 4.3 C2)
        o = self.tia.step(rst, int(reg == 'tia'), rw, a & 0x3F, bus_d, self.inpt)
        phi = o['phi0']
        if rst:
            self.riot._reset(); self.prev_phi = phi
            self.tick += 1
            return self._out(o, a, rw, bus_d, rst)
        if phi:
            # Phi2 high: capture what a read would see now (TIA d_out is combinational on this tick's bus)
            self.cap = (o['d_out'], o['d_oe'], o['rdy'])
        elif self.prev_phi and self.cap is not None:
            self._end_cycle(a, rw, dout, reg)           # Phi2 fell: the cycle that just ended completes
        self.prev_phi = phi
        self.tick += 1
        a16, rw, dout = self.cpu.req()
        return self._out(o, a16 & 0x1FFF, rw, dout if not rw else self._peek_read(a16 & 0x1FFF), rst)

    def _peek_read(self, a):
        return self.residue

    def _end_cycle(self, a, rw, dout, reg):
        d_tia, oe_tia, rdy = self.cap
        self.cap = None
        # RIOT sees every Phi2 pulse (spec 2.2), even while RDY halts the CPU
        rs = int(reg == 'riot')
        ro, roe = 0, 0
        r = self.riot.step(1, 1, int(bool(a & 0x80)), int(bool(a & 0x1000)), (a >> 9) & 1, rw, a & 0x7F, dout if not rw else 0, self.swcha, self.swchb)
        ro, roe = r['d_out'], r['d_oe']
        if rw:
            if reg == 'cart':
                val = self.rom[a & 0xFFF]
            elif reg == 'riot' and roe:
                val = ro
            elif reg == 'tia':
                mask = ((oe_tia >> 1) & 1) << 7 | (oe_tia & 1) << 6
                drv = ((d_tia >> 1) & 1) << 7 | (d_tia & 1) << 6
                val = (self.residue & ~mask & 0xFF) | (drv & mask)
            else:
                val = self.residue
            self.residue = val
        else:
            val = dout
            if reg == 'cart': pass
            self.residue = dout
        halted = rw and not rdy and not self.cpu.nohalt
        self.log.append((self.tick, a, rw, val, int(halted)))
        if rw:
            if not halted: self.cpu.done(val)
        else:
            self.cpu.done(0)
        self.cycle += 1

    def _out(self, o, a, rw, d, rst):
        return dict(rst=rst, phi0=o['phi0'], syn=o['syn'], blk=o['blk'], lum=o['lum'], col=o['col'], aud0=o['aud0'], aud1=o['aud1'], rdy=o['rdy'],
                    tap_a=a, tap_rw=rw, tap_d=d)
