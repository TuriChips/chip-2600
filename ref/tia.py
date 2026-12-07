#!/usr/bin/env python3
"""ref/tia.py (Beru, chip-2600#149): the whole TIA as one tick-level reference model, composed from the block models in ref/ under the spec 4.3
tick contract (C1-C6) and the section 6 rulings.  Written from docs/spec.md and the ref/ block models, not from rtl/control/tia.v.

step(rst, sel, rw, a, d, inpt) is ONE model tick (D2: half a colour clock; 456 per line).  `sel` is the chip-select result (spec 2.1), `a` the 6
address bits, `d` the 8 data bits, `rw` 1 = read; the bus values are those of this tick.  Returns a dict:
   phi0 d_out(2) d_oe(2) rdy syn blk lum col aud0 aud1   (state after the tick; pixel outputs change only at even ticks, C6)

Composition (every box is an existing, separately verified ref/ model):
  tia_htime   horizontal timing, Phi0, WSYNC/RDY, SHB/HBLANK, HMOVE blank latch, AΦ1/AΦ2
  tia_hmove   the ripple counter and the five "more motion" latches -> ec[i]
  tia_objclk  per object: advances (MOTCK, extra pulses, the merge), the /4 ring, the position counter
  tia_pscan   players' pattern scan (merge rule);  tia_mbgfx  missiles' and ball's size window
  tia_rd      collisions, input latches, read mux, playfield index;  tia_prio  priority and colour;  tia_audio  two channels
Glue written here (spec 4.3 and 6.x), the only logic of this file:
  C1/C2/C3  Phi2 = Phi0; the bus is latched while Phi2 = 1; every write strobe is a level, high while Phi2 = 0 after a selected write cycle
  C4        a written register changes on the first tick of the window; GRP/ENABL old copies as 6.5; HMCLR clears HM
  start     a counter step out of a decode state (wrap, or an enabled copy) reaches the scan START_DELAY advances later, in the object's own
            advances (spec 4.3 ruling 5); START_DELAY is calibrated against the 6.5 landing rule by check_landing() below
  RESMP     while RESMPx = 1 the missile counter is reset as a RESMx strobe would at player-scan clock 2w - 2 (spec 6.5 lock, contract +4/+6/+10)
  PF        left scan starts on the HPHI2 after an HPHI1 sample of RHB; right scan starts at CNTD; one bit per HPHI2; index saturates at 19
            (past 19 is unspecified in the spec: ASSUMPTION A1, like rtl/datapath/tia_pf.v)
  collisions  one value per colour clock of the six serial signals, gated only by VBLANK D1 (6.7)
"""
import copy, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tia_htime as H, tia_hmove as HM, tia_objclk as K, tia_pscan as S, tia_mbgfx as MB, tia_rd as RD, tia_prio as PR, tia_audio as AU, tia_objpos as OP

# write map: addr -> (register name, extractor)
FIELDS = {
    0x00: ('vsync', lambda d: (d >> 1) & 1),
    0x04: ('nusiz0', lambda d: d & 0x37), 0x05: ('nusiz1', lambda d: d & 0x37),
    0x06: ('colup0', lambda d: (d >> 1) & 0x7F), 0x07: ('colup1', lambda d: (d >> 1) & 0x7F),
    0x08: ('colupf', lambda d: (d >> 1) & 0x7F), 0x09: ('colubk', lambda d: (d >> 1) & 0x7F),
    0x0A: ('ctrlpf', lambda d: d & 0x37), 0x0B: ('refp0', lambda d: (d >> 3) & 1), 0x0C: ('refp1', lambda d: (d >> 3) & 1),
    0x0D: ('pf0', lambda d: d >> 4), 0x0E: ('pf1', lambda d: d), 0x0F: ('pf2', lambda d: d),
    0x15: ('audc0', lambda d: d & 15), 0x16: ('audc1', lambda d: d & 15), 0x17: ('audf0', lambda d: d & 31), 0x18: ('audf1', lambda d: d & 31),
    0x19: ('audv0', lambda d: d & 15), 0x1A: ('audv1', lambda d: d & 15),
    0x1B: ('grp0', lambda d: d), 0x1C: ('grp1', lambda d: d),
    0x1D: ('enam0', lambda d: (d >> 1) & 1), 0x1E: ('enam1', lambda d: (d >> 1) & 1), 0x1F: ('enabl', lambda d: (d >> 1) & 1),
    0x20: ('hmp0', lambda d: d >> 4), 0x21: ('hmp1', lambda d: d >> 4), 0x22: ('hmm0', lambda d: d >> 4), 0x23: ('hmm1', lambda d: d >> 4),
    0x24: ('hmbl', lambda d: d >> 4),
    0x25: ('vdelp0', lambda d: d & 1), 0x26: ('vdelp1', lambda d: d & 1), 0x27: ('vdelbl', lambda d: d & 1),
    0x28: ('resmp0', lambda d: (d >> 1) & 1), 0x29: ('resmp1', lambda d: (d >> 1) & 1),
}
STROBE = {0x02: 'wsync', 0x03: 'rsync', 0x10: 'resp0', 0x11: 'resp1', 0x12: 'resm0', 0x13: 'resm1', 0x14: 'resbl', 0x2A: 'hmove', 0x2B: 'hmclr', 0x2C: 'cxclr'}
OBJS = ('p0', 'p1', 'm0', 'm1', 'bl')
RESN = ('resp0', 'resp1', 'resm0', 'resm1', 'resbl')


class Tia:
    # start delay in the object's own advances after the counter leaves a decode state; set by calibrate() (see check_landing)
    START_DELAY = {'p': 6, 'm': 5, 'b': 5, 'bres': 3}

    def __init__(self, delay=None):
        self.delay = dict(delay or self.START_DELAY)
        self.reset_all()

    # ------------------------------------------------------------------ state
    def reset_all(self):
        self.ht = H.TiaHtime()
        self.hm = HM.TiaHmove()
        self.r = {n: 0 for n, _ in FIELDS.values()}
        self.gl = [(0, 0, 0, 0), (0, 0, 0, 0)]; self.el = (0, 0, 0, 0, 0, 0, 0, 0); self.rpl = (0, 0)
        self.r.update(vblank=0, grp0_old=0, grp1_old=0, enabl_old=0)      # vblank packed {D7, D6, D1}
        self.oc = [K.ObjClock() for _ in OBJS]
        self.pend = [[] for _ in OBJS]
        self.vb_d = 0; self.vb_snap = 0; self.cc_prev = 0; self.pf_snap = self.pf_in = (0, 0, 0)
        self.sprev = [0] * 5                      # strobe level of the previous colour clock (a new strobe = rising edge; RMW writes are 3 clocks apart)
        self.infl = [None] * 5                     # starts in flight over a RES strobe (spec 6.5, #266)
        self.ps = [S.PlayerScan(), S.PlayerScan()]
        self.mg = [MB.TiaMbgfx() for _ in range(3)]
        self.cx = RD.TiaCx(); self.inpt = RD.TiaInpt(); self.pfi = 0
        self.ch = [AU.Channel(), AU.Channel()]
        self.pf_s1 = 0; self.right = 0
        self.al = self.dl = 0; self.sel_l = 0; self.rw_l = 1
        self.wr_prev = 0; self.phi2 = 1
        self.el = (0, 0, 0, 0, 0, 0, 0, 0); self.rpl = (0, 0)
        self.gl = [(0, 0, 0, 0), (0, 0, 0, 0)]      # GRPx new/old as the scan sees them: the registers one colour clock ago (midline-grp)
        self.lockres = [0, 0]           # per missile: the reset was asserted in the lock's 1st clock n (RESMPx = 1 in n)
        self.lock = [0, 0]              # per missile: the lock's reset event of the previous clock (it spans two clocks like a strobe)
        self.mark_main = [False, False]; self.was_active = [False, False]
        self.lastidx = [0, 0]
        self.elapsed = [None, None]     # player main-copy scan: clocks since its first clock (None = not a main scan)
        self.pix = dict(lum=0, col=0)
        self.out = None
        self.cxv = 0; self.inptv = 0x3F

    def poweron(self, rng):
        """D7 random power-on: H-phase, divider, counter, ring phase, object counters and rings, RIOT is the board's."""
        self.reset_all()
        self.ht.reset()
        self.ht.poweron(rng.randrange(4), rng.randrange(2), rng.randrange(64), [rng.randrange(2) for _ in range(4)])
        for o in self.oc:
            o.pos.q = rng.randrange(64)
            o.ring = rng.randrange(4)

    # ------------------------------------------------------------------ one tick
    def _strobes(self, phi2):
        wr = (not phi2) and self.sel_l and not self.rw_l
        a = self.al
        s = {n: int(bool(wr and a == ad)) for ad, n in STROBE.items()}
        return int(bool(wr)), s

    def step(self, rst, sel, rw, a, d, inpt):
        r = self.r
        if rst:
            self.reset_all()
            o = self.ht.step(1, 0, 0, 0, 0, 0)
            self.hm.step(1, 0, 0, 0, [0] * 5)
            self.phi2 = o[0]
            self.out = dict(phi0=o[0], d_out=0, d_oe=0, rdy=o[8], syn=o[6], blk=o[7], lum=0, col=0, aud0=0, aud1=0)
            return self.out
        # ---- Phi2 = the tick's Phi0 (trial step; Phi0 can only depend on this tick's strobes through RSYN, so iterate once)
        guess = self.phi2
        for _ in range(3):
            if guess:
                al, dl, sl, rl = a, d, sel, rw
            else:
                al, dl, sl, rl = self.al, self.dl, self.sel_l, self.rw_l
            wr = (not guess) and sl and not rl
            s = {n: int(bool(wr and al == ad)) for ad, n in STROBE.items()}
            trial = copy.copy(self.ht)
            ph = trial.step(0, s['wsync'], s['rsync'], s['hmove'], r['vsync'], self.vb_d)[0]
            if ph == guess:
                break
            guess = ph
        phi2 = guess
        if phi2:
            self.al, self.dl, self.sel_l, self.rw_l = a, d, int(bool(sel)), rw
        wr, s = self._strobes(phi2)
        self.phi2 = phi2
        # ---- C4: register writes on the first tick of the window
        if wr and not self.wr_prev:
            ad, dv = self.al, self.dl
            if ad in FIELDS:
                n, f = FIELDS[ad]
                if ad == 0x1B: r['grp1_old'] = r['grp1']
                elif ad == 0x1C: r['grp0_old'] = r['grp0']; r['enabl_old'] = r['enabl']
                r[n] = f(dv)
            elif ad == 0x01:
                r['vblank'] = ((dv >> 7) & 1) << 2 | ((dv >> 6) & 1) << 1 | ((dv >> 1) & 1)
            if ad == 0x2B:
                for h in ('hmp0', 'hmp1', 'hmm0', 'hmm1', 'hmbl'): r[h] = 0
        self.wr_prev = wr
        if s['hmclr']:
            for h in ('hmp0', 'hmp1', 'hmm0', 'hmm1', 'hmbl'): r[h] = 0
        # ---- timing
        if not self.cc_prev:      # VBLANK D1 reaches blk one colour clock after the write (spec 6.2, #260)
            self.vb_d = self.vb_snap; self.vb_snap = r['vblank'] & 1
        o = self.ht.step(0, s['wsync'], s['rsync'], s['hmove'], r['vsync'], self.vb_d)
        ov = dict(zip(H.OUTS, o))
        even = ov['ccstep']; self.cc_prev = even
        h1e, h2e = ov['hphi1'] & even, ov['hphi2'] & even
        ec, _, _ = self.hm.step(0, h1e, h2e, s['hmove'], [r['hmp0'], r['hmp1'], r['hmm0'], r['hmm1'], r['hmbl']])
        aud = [self.ch[k].step(0, ov['aphi1'], ov['aphi2'], r['audc%d' % k], r['audf%d' % k], r['audv%d' % k]) for k in (0, 1)]
        self.inptv = self.inpt.step(0, inpt, r['vblank'])
        # ---- one colour clock
        if even:
            self._colour_clock(ov, s, ec, h1e, h2e, aud)
        # ---- read side
        rd_en = bool(phi2 and rw and sel)
        dout, doe = RD.read_mux(a & 15, self.cxv, self.inptv) if rd_en else (0, 0)
        self.out = dict(phi0=ov['phi0'], d_out=dout, d_oe=doe if rd_en else 0, rdy=ov['rdy'], syn=ov['syn'], blk=ov['blk'],
                        lum=self.pix['lum'], col=self.pix['col'], aud0=aud[0], aud1=aud[1])
        return self.out

    # ------------------------------------------------------------------ colour clock (even tick)
    def _colour_clock(self, ov, s, ec, h1e, h2e, aud):
        r = self.r
        gprev = self.gl                 # the player scan reads GRP as it was one colour clock ago (midline-grp, hardware)
        self.gl = [(r['grp%d' % k], r['grp%d_old' % k], r['vdelp%d' % k], r['refp%d' % k]) for k in (0, 1)]
        eprev = self.el                 # spec 6.5 Enable read latency (#345): EN as it was one colour clock ago
        self.el = (r['enam0'], r['enam1'], r['enabl'], r['enabl_old'], r['vdelbl'], r['nusiz0'], r['nusiz1'], r['ctrlpf']); rp = self.rpl; self.rpl = (r['resmp0'], r['resmp1'])
        hb = ov['hblank']
        # playfield index
        if h1e:
            self.pf_s1 = int(ov['q'] == H.RHB)
            self.pf_in = (r['pf0'], r['pf1'], r['pf2'])      # each cell takes its bit in the HPHI1 2 CLK before it (spec 6.4, #260)
        if h2e: self.pf_snap = self.pf_in                  # HPHI2: the cell takes the HPHI1 sample
        start_l = self.pf_s1 and h2e
        start_r = ov['cntd'] and h2e
        if ov['shb']: self.right = 0
        elif start_r: self.right = 1
        if start_l or start_r: self.pfi = 0
        elif h2e: self.pfi = min(19, self.pfi + 1)
        pf = int(RD.TiaPf.pf_bit(self.pfi, self.right, r['ctrlpf'] & 1, *self.pf_snap))
        # objects
        nus = (r['nusiz0'], r['nusiz1'], r['nusiz0'], r['nusiz1'], 0)
        gfx = {}
        res = [s[n] for n in RESN]
        newlock = [0, 0]
        for i, name in enumerate(OBJS):
            oc = self.oc[i]
            if i in (2, 3) and r['resmp%d' % (i - 2)] and (newlock[i - 2] or self.lock[i - 2]):
                res[i] = 1                                  # RESMP lock: a RESMx-like reset in this and the next clock
            oc.step(0, res[i], hb, (ec >> i) & 1, nus[i] & 7)
            npre = 0
            if i in (2, 3) and self.lock[i - 2] and (r['resmp%d' % (i - 2)] or self.lockres[i - 2]):
                # RESMP = 1 in n only (released in n + 1, spec 6.5, #343/#354): n+1's own advance is kept, so the missile lands 1 pixel early
                npre = 2
                oc.preadvance(2, nus[i] & 7)                # lock on bit 2's entry clock = the old 2w - 2 count plus 2 (see ObjClock.preadvance)
            ev = oc.events
            # spec 6.5 "RES vs what is already in flight" (#242, #244, #266), strobe in any colour clock.  From the strobe's first clock s on, every start in
            # flight (pending, or an earlier strobe's, not yet resolved) is a record `nat` = the index (1-based, from clock s's) of the advance it would fire
            # on with no strobe.  Each delivered advance belongs to a clock: the 1st to the clock it is delivered in, the 2nd of a merged pair to the next.
            # Advances belonging to <= s+1 (P) / <= s (M, BL) are unchanged.  The others are counted: the records due by the L-th (4th P / 3rd M, BL)
            # fire on it, later ones are dropped.  A strobe issues no start of its own for P and M (RESBL's, below, is a separate entry).
            real = bool(s[RESN[i]]) or (i in (2, 3) and bool(res[i]))   # the RESMP lock's reset is a RES for #266 (spec 6.5, #370)
            edge = real and not self.sprev[i]; self.sprev[i] = int(real)
            if edge:
                recs = [[x[0], x[1]] for x in self.pend[i]]
                old = self.infl[i]
                if old:                         # a 2nd strobe (RMW double write, #258) over an unresolved one: its records are due on its L, or dropped
                    Lidx = old['jd'] + old['lc'] - old['kk']
                    recs += [[Lidx - old['jd'], x[1]] for x in old['recs'] if x[0] <= Lidx]
                self.pend[i] = []
                self.infl[i] = dict(recs=recs, jd=0, kk=0, off=0, lc=4 if i < 2 else 3, ub=1 if i < 2 else 0)
            if i == 4 and res[4]:                           # RESBL starts the ball on the same line (spec 4.3 ruling 5, 6.5): fires at the 3rd advance after the window
                self.pend[4].append([self.delay['bres'], True, 'new'])
            kind = 'p' if i < 2 else 'm' if i < 4 else 'b'
            inres = bool(res[i])
            nadv = oc.res_adv if (inres and self.infl[i]) else len(ev)
            nscan = oc.scan_adv if (inres and self.infl[i]) else nadv   # the lit run / scan takes the clock's advances as with no strobe (a pair merged in s+1: both, #448)
            sh = nscan - nadv                               # that pair's 1st advance is the window's: the counter's / the L count's advance is the scan's 2nd
            split = sh > 0                                  # a pair merged in the window's last clock (spec 6.5, #413): its 1st advance is the window's, its 2nd the 1st counted one
            nadv_i = nscan if split else nadv if inres else nadv - npre     # the lock's 2 preadvance events are a counter phase shift, not clocks: they are not advances of the L count (#387)
            trk = []
            st = self.infl[i]
            if st is not None and npre and not inres:
                st['off'] += 1                              # reset in n only: clock n+1 is no part of the strobe's window, its advance is a counted one (spec 6.5, #387)
            if st is not None:
                for k in range(nadv_i):
                    st['jd'] += 1
                    fire = False; mainf = False
                    if (st['off'] + k <= 1) if i < 2 else (st['off'] == 0):   # unchanged advance: P belongs to <= s+1, M/BL delivered in s (both advances of a pair, spec 6.5, #451/#452)
                        for x in st['recs']:
                            if x[0] == st['jd']: fire = True; mainf = mainf or bool(x[1])
                        st['recs'] = [x for x in st['recs'] if x[0] != st['jd']]
                    elif st['off'] + k <= 1: pass                  # belongs to s+1 (M, BL): the window's, neither unchanged nor counted
                    else:
                        st['kk'] += 1
                        if st['kk'] >= st['lc']:            # L
                            for x in st['recs']:
                                if x[0] <= st['jd']: fire = True; mainf = mainf or bool(x[1])
                            st['recs'] = []
                    trk.append((fire, mainf))
                st['off'] += 1
                if st['kk'] >= st['lc']: self.infl[i] = None
            fl = []
            for j in range(nscan):                          # per advance: first pending starts that mature, then new ones
                fire = 0; mainf = False
                if 0 <= j - sh < len(ev):
                    ev_m, ev_c = ev[j - sh]
                    for x in self.pend[i]:
                        x[0] -= 1
                    done = [x for x in self.pend[i] if x[0] <= 0]
                    self.pend[i] = [x for x in self.pend[i] if x[0] > 0]
                    fire = len(done); mainf = any(x[1] for x in done)
                    if ev_m or ev_c:
                        dl = self.delay[kind]
                        if dl <= 0: fire += 1; mainf = mainf or bool(ev_m)
                        else: self.pend[i].append([dl, bool(ev_m)])
                jt = j if split else j - sh
                if 0 <= jt < len(trk): fire += trk[jt][0]; mainf = mainf or trk[jt][1]
                fl.append((fire > 0, mainf))
            adv = len(fl)
            if i < 2:
                stA = fl[0][0] if adv > 0 else False
                stB = fl[1][0] if adv > 1 else False
                g_new, g_old, vd, rf = gprev[i]
                gfx[name] = self.ps[i].step(0, adv, stA, stB, nus[i] & 7, g_new, g_old, vd, rf)
                # RESMP lock (spec 6.5): clocks since the first clock of a MAIN-copy scan; reset event at 2w - 2
                sc = self.ps[i]
                w = S.width(nus[i] & 7)
                for f, m in fl:
                    if f: self.mark_main[i] = m
                began = sc.active and sc.idx == 0 and sc.sub == 0 and not self.was_active[i]
                self.was_active[i] = sc.active
                if began:
                    self.elapsed[i] = 0 if self.mark_main[i] else None
                    self.lastidx[i] = 0
                elif self.elapsed[i] is not None:
                    if not sc.active: self.elapsed[i] = None
                    else:
                        if self.lastidx[i] < 2 <= sc.idx:       # spec 6.5 RESMP lock: a scan EVENT (bit 1 -> 2), whatever w was along the way (#210)
                            newlock[i] = 1
                        self.lastidx[i] = sc.idx
            else:
                size = (eprev[5 + i - 2] >> 4) & 3 if i < 4 else (eprev[7] >> 4) & 3      # spec 6.5 Size read latency (#341): size lines one colour clock ago
                en = (eprev[i - 2] and not rp[i - 2]) if i < 4 else (eprev[3] if eprev[4] else eprev[2])
                bit = 0; passed = 0
                for j in range(max(adv, 1)):
                    st = fl[j][0] if j < adv else False
                    stp = 1 if j < adv else 0
                    if j > 0 and i < 4:                     # spec 6.5 Missiles (#261): the ring state passed on the way to the last advance
                        passed |= self.mg[i - 2].w2_lit(size, int(bool(en)))
                    bit = self.mg[i - 2].step(0, stp, st, size, int(bool(en)))
                bit |= passed
                gfx[name] = bit
        self.lockres = [int(newlock[k] and r['resmp%d' % k]) for k in (0, 1)]
        self.lock = list(newlock)
        # collisions (VBLANK D1 gates only)
        objs = dict(p0=gfx['p0'], p1=gfx['p1'], m0=gfx['m0'], m1=gfx['m1'], bl=gfx['bl'], pf=pf)
        self.cxv = self.cx.step(0, 1, objs, r['vblank'] & 1, s['cxclr'])
        lum, col = PR.prio(gfx['p0'], gfx['m0'], gfx['p1'], gfx['m1'], pf, gfx['bl'], (r['ctrlpf'] >> 1) & 1, (r['ctrlpf'] >> 2) & 1,
                           self.right, ov['blk'], r['colup0'], r['colup1'], r['colupf'], r['colubk'])
        self.pix = dict(lum=lum, col=col)
        self.gfx = gfx; self.pfv = pf

    cxv = 0
