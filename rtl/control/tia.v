// tia (rtl/control/tia.v): the TIA chip, top level (spec 2.1 ports, 4 clocks, 6 behaviour).  Owner: Zura.
// Wires the existing blocks unchanged; no logic of its own beyond the glue listed below.
//
// Ports: exactly spec 2.1 (clk rst phi0 phi2 cs rw a d_in d_out d_oe rdy syn blk lum col aud0 aud1 inpt).
//
// Internal nets and the block that drives them
//   Bus glue (this file)
//     sel          chip select: ~cs[0] & cs[1] & ~cs[2] & ~cs[3]  (spec 2.1, 4.3 ruling 1: CS2 is active low)
//     a_l d_l sel_l rw_l   bus sampled on every clk while phi2 = 1, so they hold the values at the Phi2 high->low edge
//     wr           write-window LEVEL, high in all 3 ticks of W(c): ~phi2 & sel_l & ~rw_l  -> tia_regs.wr (spec 4.3 C3)
//     rd_en        phi2 & rw & sel: reads are valid while Phi2 is high -> gates d_oe
//   tia_regs (u_regs)   vsync vblank nusiz0/1 colup0/1/f/bk ctrlpf refp0/1 pf0-2 audc/audf/audv0/1 grp0/1 new/old enam0/1
//                       enabl new/old hm* vdelp0/1 vdelbl resmp0/1, strobes (levels, C3) wsync_s rsync_s resp0_s resp1_s resm0_s resm1_s
//                       resbl_s hmove_s hmclr_s cxclr_s
//   tia_htime (u_htime) hphi1 hphi2 ccstep clkhi q shb hblank hsync cburst syn blk rdy aphi1 aphi2 cntd phi0 ce hmove_lat
//                       (syn, blk, rdy, phi0 go straight to the ports; clkhi cburst hsync ce cntd-unused ones are waived below)
//   hp1t hp2t (glue)    hphi1 & ccstep, hphi2 & ccstep: one-tick enables for tia_hmove and the playfield
//   tia_hmove (u_hmove) ec[4:0] = {BL,M1,M0,P1,P0} extra clocks, cnt, sec (cnt, sec unused)
//   motck ecl (glue)   motck = ~htime.hblank_nx, ecl = tia_hmove.lnx & hp1_la (hp1_pre, or the next tick of an RSYNC-held HPHI1, #351): the LOOKAHEAD inputs of the object blocks, in the ccstep
//                       tick that is their `cc` (spec 4.3 C5/C6, tia_objpos header). tia_hmove's hphi1 enable is hp1t | hp1_pre.
//   tia_objpos x5       adv/st/main handshake to its scanner; lockpt of P0/P1 -> lock_in of M0/M1 (u_pos_p0 u_pos_p1 u_pos_m0 u_pos_m1 u_pos_bl)
//   tia_pgfx x2         gfx_p0 gfx_p1 lock_p0 lock_p1
//   tia_mbgfx x3        gfx_m0 gfx_m1 gfx_bl (en = ENAMx / ball VDELBL mux; lock = RESMPx, built inside the block)
//   tia_hdec (u_hdec)   rhb decoded from htime's counter q (other decodes unused)
//   pf_s1 pf_start_l    rhb sampled on HPHI1, pulse on HPHI2: one-box delay of RHB (6.4)  -> start of the left playfield scan
//   pf_start_r          htime.cntd_pre: start of the right half (CLK 148), taken in the tick before it shows (C6)
//   right               1 from the right-half start until SHB   -> tia_pf.right, tia_prio.right
//   tia_pf (u_pf)       pf     (step = hp2t: once per 4 colour clocks)
//   tia_cx (u_cx)       cx[14:0]   (en = ccstep, vblank = tia_regs.vblank[0])
//   tia_inpt (u_inpt)   inpt_l[5:0]
//   tia_rd (u_rd)       rd_out[1:0] rd_oe[1:0]  (combinational on a[3:0]) -> d_out, d_oe & {2{rd_en}}
//   tia_audio (u_aud)   aud0 aud1 (dbg_* unused)
//   tia_prio (u_prio)   lum col
//
// Lint waivers: unused-output wires are named *_unused and listed in the one UNUSEDSIGNAL block at the bottom.
`default_nettype none
module tia (
    input  wire       clk,
    input  wire       rst,
    output wire       phi0,
    input  wire       phi2,
    input  wire [3:0] cs,
    input  wire       rw,
    input  wire [5:0] a,
    input  wire [7:0] d_in,
    output wire [1:0] d_out,
    output wire [1:0] d_oe,
    output wire       rdy,
    output wire       syn,
    output wire       blk,
    output wire [2:0] lum,
    output wire [3:0] col,
    output wire [3:0] aud0,
    output wire [3:0] aud1,
    input  wire [5:0] inpt
);
    // ---------------- bus ----------------
    wire sel = ~cs[0] & cs[1] & ~cs[2] & ~cs[3];
    reg  [5:0] a_l;
    reg  [7:0] d_l;
    reg        sel_l, rw_l;
    always @(posedge clk) begin
        if (phi2) begin
            a_l <= a; d_l <= d_in; sel_l <= sel; rw_l <= rw;
        end
    end
    // wr: a LEVEL for every tick of the write window W(c) = Phi2 low after a write cycle (spec 4.3 C3); a_l/d_l/sel_l/rw_l hold
    // the last Phi2 = 1 tick's bus (C2).  tia_regs turns it into register values from the window's first tick (C4) and strobe levels.
    wire wr = ~phi2 & sel_l & ~rw_l;
    wire rd_en = phi2 & rw & sel;

    // ---------------- registers ----------------
    wire        vsync, refp0, refp1, enam0, enam1, enabl_new, enabl_old;
    wire        vdelp0, vdelp1, vdelbl, resmp0, resmp1;
    wire [2:0]  vblank;
    wire [4:0]  nusiz0, nusiz1, ctrlpf, audf0, audf1;
    wire [6:0]  colup0, colup1, colupf, colubk;
    wire [3:0]  pf0, audc0, audc1, audv0, audv1, hmp0, hmp1, hmm0, hmm1, hmbl;
    wire [7:0]  pf1, pf2, grp0_new, grp0_old, grp1_new, grp1_old;
    wire        wsync_s, rsync_s, resp0_s, resp1_s, resm0_s, resm1_s, resbl_s, hmove_s, hmclr_s, cxclr_s;

    tia_regs u_regs (
        .clk(clk), .rst(rst), .wr(wr), .a(a_l), .d(d_l),
        .vsync(vsync), .vblank(vblank), .nusiz0(nusiz0), .nusiz1(nusiz1),
        .colup0(colup0), .colup1(colup1), .colupf(colupf), .colubk(colubk),
        .ctrlpf(ctrlpf), .refp0(refp0), .refp1(refp1), .pf0(pf0), .pf1(pf1), .pf2(pf2),
        .audc0(audc0), .audc1(audc1), .audf0(audf0), .audf1(audf1), .audv0(audv0), .audv1(audv1),
        .grp0_new(grp0_new), .grp0_old(grp0_old), .grp1_new(grp1_new), .grp1_old(grp1_old),
        .enam0(enam0), .enam1(enam1), .enabl_new(enabl_new), .enabl_old(enabl_old),
        .hmp0(hmp0), .hmp1(hmp1), .hmm0(hmm0), .hmm1(hmm1), .hmbl(hmbl),
        .vdelp0(vdelp0), .vdelp1(vdelp1), .vdelbl(vdelbl), .resmp0(resmp0), .resmp1(resmp1),
        .wsync_s(wsync_s), .rsync_s(rsync_s), .resp0_s(resp0_s), .resp1_s(resp1_s),
        .resm0_s(resm0_s), .resm1_s(resm1_s), .resbl_s(resbl_s),
        .hmove_s(hmove_s), .hmclr_s(hmclr_s), .cxclr_s(cxclr_s)
    );

    // ---------------- horizontal timing ----------------
    wire hphi1, hphi2, ccstep, clkhi_unused, shb, hblank_unused, hsync_unused, cburst_unused;
    wire cntd_unused, ce_unused, hmove_lat_unused, aphi1, aphi2, hp2_pre, cntd_pre;
    wire [5:0] hq;
    wire hblank_nx, hp1_pre, phi0_fall_nx, rsyn_win_nx;
    // RSYNC strobe, early start (spec 4.2 / chip-2600#197-199): the write window W(c) of 4.3 C3 starts in the tick in which Phi0 falls, but
    // `wr` (from the phi2 input = Phi0 as registered) is one tick later.  For RSYNC the ring must see the strobe in that first tick, so that
    // a write in the next cycle pre-empts this write's origin (only the last of consecutive writes makes one).  The bus is valid and
    // Phi2 is still high in that tick.
    // WSYNC gets the same early start (#308): the level is high in all 3 ticks of W(c), so rdy falls in the first one (spec 4.3 C3, 6.3).
    wire wsync_e = wsync_s | (phi0_fall_nx & sel & ~rw & (a == 6'h02) & ~rst);
    wire rsyn_e = rsync_s | (phi0_fall_nx & sel & ~rw & (a == 6'h03) & ~rst);


    tia_htime u_htime (
        .clk(clk), .rst(rst), .rsyn(rsyn_e), .rsync_wr(sel & ~rw & (a == 6'h03) & ~rst), .wsync_s(wsync_e), .hmove_s(hmove_s),
        .vsync(vsync), .vblank(vblank[0]),
        .hphi1(hphi1), .hphi2(hphi2), .ccstep(ccstep), .clkhi(clkhi_unused), .q(hq),
        .shb(shb), .hblank(hblank_unused), .hsync(hsync_unused), .cburst(cburst_unused),
        .syn(syn), .blk(blk), .rdy(rdy), .aphi1(aphi1), .aphi2(aphi2),
        .cntd(cntd_unused), .phi0(phi0), .ce(ce_unused), .hmove_lat(hmove_lat_unused),
        .hp2_pre(hp2_pre), .cntd_pre(cntd_pre),
        .hblank_nx(hblank_nx), .hp1_pre(hp1_pre), .phi0_fall_nx(phi0_fall_nx), .rsyn_win_nx(rsyn_win_nx)
    );

    wire hp1t = hphi1 & ccstep;
    wire hp2t = hphi2 & ccstep;

    // ---------------- HMOVE and object clocks ----------------
    wire [4:0] ec_unused, lnx;
    wire [3:0] hm_cnt_unused;
    wire       hm_sec_unused;
    tia_hmove u_hmove (
        .clk(clk), .rst(rst), .hphi1(hp1t | hp1_pre), .hphi2(hp2t), .hmove_s(hmove_s),
        .hmp0(hmp0), .hmp1(hmp1), .hmm0(hmm0), .hmm1(hmm1), .hmbl(hmbl),
        .ec(ec_unused), .lnx(lnx), .cnt(hm_cnt_unused), .sec(hm_sec_unused)
    );

    // Object clock inputs (spec 4.3 C5/C6, tia_objpos header): in each ccstep tick (the blocks' `cc`) the blocks take motck and ec
    // as the LOOKAHEAD for colour clock n + 1.  tia_hmove samples twice per HPHI1 (hp1_pre, hp1t): its inputs do not change between
    // the two ticks, so the second sample overwrites the first with the same values; ec at hp1_pre is the lookahead, the ec at hp1t
    // (colour clock 4m+2 itself, not n + 1) is masked off.
    // RESxx: the comb strobe (tia_regs, C3 level) opens in tick 6c+6, an even = cc tick, per spec 4.3 (inputs share the output tick
    // timeline; on the board phi2 = phi0), so the object blocks edge-detect it directly (no register, #185).
    wire [4:0] res_q = {resbl_s, resm1_s, resm0_s, resp1_s, resp0_s};
    wire       motck = ~hblank_nx;
    // RSYNC held HPHI1 (spec 6.6 "RSYNC during an HMOVE pass", #351): the RSYN level holds the ring at 00, so HPHI1 is high in every colour clock
    // of the hold and each one is an advance for an object with L = 1.  hp1_la = hphi1 & ccstep will be 1 at the NEXT cc tick: the normal
    // hp1_pre (ring at 01, unless RSYN takes it to 00 first) or RSYN high in the next tick (the early strobe, or the window going on).
    // The bus decode for the next tick: Phi2 high now = the latches take the bus at this edge.
    wire rs_bus = phi2 ? (sel & ~rw & (a == 6'h03)) : (sel_l & ~rw_l & (a_l == 6'h03));
    wire rsyn_nx1 = rs_bus & rsyn_win_nx & ~rst;
    wire hp1_la = ccstep & (rsyn_nx1 | (hp1_pre & ~rsyn_e));
    // L as it is in the next cc tick (an HPHI2 in this tick updates it): hp1_la needs the new value
    wire [4:0] ecl   = lnx & {5{hp1_la}};

    // ---------------- objects ----------------
    wire [5:0] q_p0_unused, q_p1_unused, q_m0_unused, q_m1_unused, q_bl_unused;
    wire sm_p0_unused, sc_p0_unused, sm_p1_unused, sc_p1_unused, sm_m0_unused, sc_m0_unused, sm_m1_unused, sc_m1_unused;
    wire sm_bl_unused, sc_bl_unused;
    wire a1_p0, a2_p0, sa_p0, sb_p0, ma_p0, mb_p0, a1_p1, a2_p1, sa_p1, sb_p1, ma_p1, mb_p1;
    wire a1_m0, a2_m0, sa_m0, sb_m0, ma_m0_unused, mb_m0_unused, a1_m1, a2_m1, sa_m1, sb_m1, ma_m1_unused, mb_m1_unused;
    wire a1_bl, a2_bl, sa_bl, sb_bl, ma_bl_unused, mb_bl_unused;
    wire lock_p0, lock_p1;
    tia_objpos #(.LAND(7), .BALL(1'b0)) u_pos_p0 (.clk(clk), .rst(rst), .cc(ccstep), .motck(motck), .ec(ecl[0]), .res(res_q[0]),
                         .lock_in(1'b0), .resmp(1'b0), .nusiz(nusiz0[2:0]), .q(q_p0_unused),
                         .start_main(sm_p0_unused), .start_copy(sc_p0_unused),
                         .adv1(a1_p0), .adv2(a2_p0), .stA(sa_p0), .stB(sb_p0), .mainA(ma_p0), .mainB(mb_p0));
    tia_objpos #(.LAND(7), .BALL(1'b0)) u_pos_p1 (.clk(clk), .rst(rst), .cc(ccstep), .motck(motck), .ec(ecl[1]), .res(res_q[1]),
                         .lock_in(1'b0), .resmp(1'b0), .nusiz(nusiz1[2:0]), .q(q_p1_unused),
                         .start_main(sm_p1_unused), .start_copy(sc_p1_unused),
                         .adv1(a1_p1), .adv2(a2_p1), .stA(sa_p1), .stB(sb_p1), .mainA(ma_p1), .mainB(mb_p1));
    tia_objpos #(.LAND(6), .BALL(1'b0)) u_pos_m0 (.clk(clk), .rst(rst), .cc(ccstep), .motck(motck), .ec(ecl[2]), .res(res_q[2]),
                         .lock_in(lock_p0), .resmp(resmp0), .nusiz(nusiz0[2:0]), .q(q_m0_unused),
                         .start_main(sm_m0_unused), .start_copy(sc_m0_unused),
                         .adv1(a1_m0), .adv2(a2_m0), .stA(sa_m0), .stB(sb_m0), .mainA(ma_m0_unused), .mainB(mb_m0_unused));
    tia_objpos #(.LAND(6), .BALL(1'b0)) u_pos_m1 (.clk(clk), .rst(rst), .cc(ccstep), .motck(motck), .ec(ecl[3]), .res(res_q[3]),
                         .lock_in(lock_p1), .resmp(resmp1), .nusiz(nusiz1[2:0]), .q(q_m1_unused),
                         .start_main(sm_m1_unused), .start_copy(sc_m1_unused),
                         .adv1(a1_m1), .adv2(a2_m1), .stA(sa_m1), .stB(sb_m1), .mainA(ma_m1_unused), .mainB(mb_m1_unused));
    tia_objpos #(.LAND(6), .BALL(1'b1)) u_pos_bl (.clk(clk), .rst(rst), .cc(ccstep), .motck(motck), .ec(ecl[4]), .res(res_q[4]),
                         .lock_in(1'b0), .resmp(1'b0), .nusiz(3'b000), .q(q_bl_unused),
                         .start_main(sm_bl_unused), .start_copy(sc_bl_unused),
                         .adv1(a1_bl), .adv2(a2_bl), .stA(sa_bl), .stB(sb_bl), .mainA(ma_bl_unused), .mainB(mb_bl_unused));

    wire gfx_p0, gfx_p1, gfx_m0, gfx_m1, gfx_bl;
    tia_pgfx u_gfx_p0 (.clk(clk), .rst(rst), .cc(ccstep), .adv1(a1_p0), .adv2(a2_p0), .stA(sa_p0), .stB(sb_p0),
                       .mainA(ma_p0), .mainB(mb_p0), .nusiz(nusiz0[2:0]),
                       .grp_new(grp0_new), .grp_old(grp0_old), .vdel(vdelp0), .refl(refp0), .gfx(gfx_p0), .lockpt(lock_p0));
    tia_pgfx u_gfx_p1 (.clk(clk), .rst(rst), .cc(ccstep), .adv1(a1_p1), .adv2(a2_p1), .stA(sa_p1), .stB(sb_p1),
                       .mainA(ma_p1), .mainB(mb_p1), .nusiz(nusiz1[2:0]),
                       .grp_new(grp1_new), .grp_old(grp1_old), .vdel(vdelp1), .refl(refp1), .gfx(gfx_p1), .lockpt(lock_p1));
    tia_mbgfx #(.MISSILE(1)) u_gfx_m0 (.clk(clk), .rst(rst), .cc(ccstep), .adv1(a1_m0), .adv2(a2_m0), .stA(sa_m0), .stB(sb_m0), .size(nusiz0[4:3]), .en(enam0), .lock(resmp0), .gfx(gfx_m0));
    tia_mbgfx #(.MISSILE(1)) u_gfx_m1 (.clk(clk), .rst(rst), .cc(ccstep), .adv1(a1_m1), .adv2(a2_m1), .stA(sa_m1), .stB(sb_m1), .size(nusiz1[4:3]), .en(enam1), .lock(resmp1), .gfx(gfx_m1));
    tia_mbgfx u_gfx_bl (.clk(clk), .rst(rst), .cc(ccstep), .adv1(a1_bl), .adv2(a2_bl), .stA(sa_bl), .stB(sb_bl), .size(ctrlpf[4:3]), .en(vdelbl ? enabl_old : enabl_new), .lock(1'b0), .gfx(gfx_bl));

    // ---------------- playfield ----------------
    wire rhb, shs_unused, rhs_unused, rcb_unused, lrhb_unused, cnt_unused, end_unused, err_unused;
    tia_hdec u_hdec (.q(hq), .shs(shs_unused), .rhs(rhs_unused), .rcb(rcb_unused), .rhb(rhb),
                     .lrhb(lrhb_unused), .cnt(cnt_unused), .end_(end_unused), .err(err_unused));

    reg pf_s1, right_q;
    // The playfield index changes on the edge that ENDS the tick before HPHI2 (enable = hp2_pre), so the new bit is on the output
    // in both ticks of its colour clock (spec 4.3 C6, ruling 7).  `right` changes on the same edge.
    wire pf_start_l = pf_s1 & hp2_pre;
    wire pf_start_r = cntd_pre;
    wire right      = right_q;
    always @(posedge clk) begin
        if (rst) begin
            pf_s1   <= 1'b0;
            right_q <= 1'b0;
        end else begin
            if (hp1t) pf_s1 <= rhb;
            if (shb) right_q <= 1'b0;
            else if (pf_start_r) right_q <= 1'b1;
        end
    end

    // Each cell takes PF0-PF2 in the last tick of the HPhi1 two colour clocks before it (spec 6.4, chip-2600#263).
    wire [3:0] pfs0;
    wire [7:0] pfs1, pfs2;
    tia_pfsamp u_pfs (.clk(clk), .rst(rst), .smp(hphi1 & ~ccstep), .step(hp2_pre),
                      .pf0_i(pf0), .pf1_i(pf1), .pf2_i(pf2), .pf0_o(pfs0), .pf1_o(pfs1), .pf2_o(pfs2));

    wire pf_bit;
    tia_pf u_pf (.clk(clk), .rst(rst), .step(hp2_pre), .start(pf_start_l | pf_start_r), .right(right),
                 .pf_ref(ctrlpf[0]), .pf0(pfs0), .pf1(pfs1), .pf2(pfs2), .pf(pf_bit));

    // ---------------- collisions, inputs, read mux ----------------
    wire [14:0] cx;
    tia_cx u_cx (.clk(clk), .rst(rst), .p0(gfx_p0), .p1(gfx_p1), .m0(gfx_m0), .m1(gfx_m1), .bl(gfx_bl),
                 .pf(pf_bit), .vblank(vblank[0]), .en(ccstep), .cxclr(cxclr_s), .cx(cx));

    wire [5:0] inpt_l;
    tia_inpt u_inpt (.clk(clk), .rst(rst), .inpt_pin(inpt), .vblank(vblank), .inpt(inpt_l));

    wire [1:0] rd_out, rd_oe;
    tia_rd u_rd (.clk(clk), .rst(rst), .a(a[3:0]), .cx(cx), .inpt(inpt_l), .d_out(rd_out), .d_oe(rd_oe));
    assign d_out = rd_out;
    assign d_oe  = rd_oe & {2{rd_en}};

    // ---------------- audio ----------------
    wire [4:0] dbg_n0_unused, dbg_n1_unused, dbg_v0_unused, dbg_v1_unused;
    wire [3:0] dbg_s0_unused, dbg_s1_unused;
    tia_audio u_aud (.clk(clk), .rst(rst), .aphi1(aphi1), .aphi2(aphi2),
                     .audc0(audc0), .audc1(audc1), .audf0(audf0), .audf1(audf1), .audv0(audv0), .audv1(audv1),
                     .aud0(aud0), .aud1(aud1),
                     .dbg_n0(dbg_n0_unused), .dbg_n1(dbg_n1_unused), .dbg_s0(dbg_s0_unused), .dbg_s1(dbg_s1_unused),
                     .dbg_v0(dbg_v0_unused), .dbg_v1(dbg_v1_unused));

    // ---------------- priority and colour ----------------
    tia_prio u_prio (.p0(gfx_p0), .m0(gfx_m0), .p1(gfx_p1), .m1(gfx_m1), .pf(pf_bit), .bl(gfx_bl),
                     .score(ctrlpf[1]), .pfp(ctrlpf[2]), .right(right), .blk(blk),
                     .colup0(colup0), .colup1(colup1), .colupf(colupf), .colubk(colubk),
                     .lum(lum), .col(col));

    // Waiver: block outputs the chip has no use for (debug taps, decodes, test observation points).
    /* verilator lint_off UNUSEDSIGNAL */
    wire unused_ok = &{1'b0, clkhi_unused, hblank_unused, hsync_unused, cburst_unused, ce_unused, hmove_lat_unused, cntd_unused,
                       hm_cnt_unused, hm_sec_unused, q_p0_unused, q_p1_unused, q_m0_unused, q_m1_unused, q_bl_unused,
                       sm_p0_unused, sc_p0_unused, sm_p1_unused, sc_p1_unused, sm_m0_unused, sc_m0_unused, sm_m1_unused, sc_m1_unused,
                       sm_bl_unused, sc_bl_unused, ma_m0_unused, mb_m0_unused, ma_m1_unused, mb_m1_unused, ma_bl_unused, mb_bl_unused,
                       shs_unused, rhs_unused, rcb_unused, lrhb_unused, cnt_unused, end_unused, hmclr_s,
                       err_unused, dbg_n0_unused, dbg_n1_unused, dbg_s0_unused, dbg_s1_unused, dbg_v0_unused, dbg_v1_unused,
                       a_l[5:4], d_l};
    /* verilator lint_on UNUSEDSIGNAL */
endmodule
`default_nettype wire
