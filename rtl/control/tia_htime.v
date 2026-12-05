// TIA horizontal timing (spec 4.1, 4.2, 6.2, 6.3, 6.6 first bullet, 5).  Owner: Zura.
//
// Model clock: `clk` is one tick per HALF colour clock (spec D2, 456 per line).  Colour clock n
// (the "CLK" of 4.1) = ticks 2n (CLK = 1, `clkhi` = 1) and 2n+1 (CLK = 0).  Everything below is
// registered on posedge clk; an output "high in CLK a-b" means high for the ticks of colour clocks a..b-1.
// The origin ("CLK 0") is the tick after whose edge the HSync counter holds 000000 with HPHI2 just risen.
// Uses tia_poly6 (counter) and tia_hdec (decodes) unchanged.
//
// Ports
//   clk, rst    in  1  model clock; synchronous reset to the 5 values (below)
//   rsyn        in  1  RSYN level, spec 4.2/4.3 C3: the RSYNC write strobe, high in the three ticks of W(c) (CLK 3c+3 .. 3c+4.5 for a
//                      write in CPU cycle c).  It is tia_regs.rsync_s unchanged
//   wsync_s     in  1  WSYNC write strobe: a LEVEL, the write window (CLK 3c+3 .. 3c+4.5, like rsyn). Only the part outside SHB sets the latch (6.3)
//   hmove_s     in  1  HMOVE write strobe (pulse or window): sets the strobe latch; the blank latch is set by SEC, 2 CLK after the HPHI1 that catches it (6.6)
//   vsync       in  1  VSYNC D1 (tia_regs.vsync)
//   vblank      in  1  VBLANK D1 (tia_regs.vblank[0], the blank bit)
//   hphi1       out 1  HPHI1, high in CLK 4m+2 (spec 4.2: ring state 00 = HPHI1)
//   hphi2       out 1  HPHI2, high in CLK 4m (ring state 11)
//   ccstep      out 1  1 during the CLK = 1 half of every colour clock (one tick per colour clock): the per-colour-clock step for the
//                      playfield and object scanners (spec D2, 4.1: one colour clock = one pixel)
//   clkhi       out 1  the CLK bus level (= ccstep, kept as the 'CLK' name of 4.1/4.2)
//   q           out 6  HSync counter, q[0] = Q1 .. q[5] = Q6 (4.1: changes in HPHI2; reset to 0, steps to 100000)
//   shb         out 1  SHB = the E/A latch = counter reset: high CLK 0-4 (4.1 "SHB is the counter-reset signal itself")
//   hblank      out 1  HBLANK incl. the HMOVE comb: 1 from CLK 0, 0 from CLK 68 (76 when the HMOVE latch was set) (4.1 HB DL)
//   hsync       out 1  HSYNC: 1 in CLK 20-36 (4.1 HS DL)
//   cburst      out 1  colour burst: 1 in CLK 36-52 (4.1 CB DL, which holds burst-off: set by RCB, reset by D1(RHS); not modelled further, D4)
//   syn         out 1  composite sync = hsync | vsync (6.2). Combining gate and polarity are [check: LD s1 C8]: OR assumed
//   blk         out 1  blank = hblank | vblank (6.2)
//   rdy         out 1  RDY (6.3): 0 from the WSYNC write until SHB, which clears the latch at once (a write while SHB is high is
//                      ignored). The RDY lead time (SPG p.51, 5 OSC before SHB) is [check]: released at SHB, as the issue says
//   aphi1       out 1  APHI1 (4.1 D2 of SHB, LRHB): high CLK 4-8 and 76-80
//   aphi2       out 1  APHI2 (4.1 D2 of RHS, CNT): high CLK 36-40 and 148-152
//   cntd        out 1  CNTD (4.1 D1 of CNT): high CLK 148-152 [check: assumes HPHI1-in/HPHI2-out, spec 4.1 table]
//   phi0        out 1  Phi0 = NOR(L1t, Q2), the PP input (4.2, non-inverting pad); Phi2 = Phi0 (D3). Falls at tick 6k from the origin
//   ce          out 1  clock enable of D3 (6502 core and RIOT): 1 for the one tick after each Phi0 fall (= the Phi2 write-latch edge)
//   hmove_lat   out 1  the HMOVE blank latch (6.6): S = SEC, R = SHB, stepped on HPHI2 edges, SEC wins
//   hp2_pre     out 1  1 in the tick BEFORE each HPHI2 tick (the `upd2` update tick): a register that takes this as its enable changes
//                      in the first tick of HPHI2, i.e. in the first tick of the colour clock (spec 4.3 C6, playfield)
//   cntd_pre    out 1  hp2_pre & the CNT sample: 1 in the tick before CNTD rises (CLK 148 start of the right playfield half)
//   hblank_nx   out 1  HBLANK as it will be in the next colour clock, valid in the ccstep tick (the object clock's lookahead,
//                      spec 4.3 C5/C6, tia_objpos `motck`): hblank, except in the ccstep tick before an HPHI2 update, where it is the
//                      value the HB DL takes at that update
//   phi0_fall_nx out 1 Phi0 falls after this tick (without the RESPHI0 term, see the assign): tia.v starts the RSYNC strobe in this tick
//   hp1_pre     out 1  ccstep tick of the colour clock before HPHI1 (CLK 4m+1): the lookahead of hphi1 & ccstep, for the object
//                      blocks' `ec` (L only changes in HPHI2, so L read here equals L at HPHI1)
//
// Models and [check]s named here:
//  * RSYNC (4.2, 6.2): while rsyn is high the ring is held at 00 (HPHI1 high, HPHI2 low); RSYNL is set, RSYND follows it, and the
//    first HPHI2 after the release (3 ticks later after a CLK-fall release, 4 after a rise) resets the counter and RESPHI0. RSYN wins
//    the race against an END reset (same ring state). Line origin after an RSYNC write in cycle c: strobe ends at the Phi0 rise
//    (CLK 3c+4.5), first HPHI2 at CLK 3c+6. The c = 75 case (strobe at the next line's origin tick, same tick as SHB) stays [check].
//  * HMOVE blank latch: at each HPHI2 edge, 1 if SEC is high in the new step, else 0 if SHB is high, else hold. Comb for c <= 19 same line, c = 74, 75 next line.
//  * WSYNC: wsync_s & ~SHB sets (WSYN pull-down gated by SHB); c = 0 (window CLK 3-4.5) sets in CLK 4-4.5, c = 75 is ignored. RSYNL reaches the HPHI1 stage unclocked.
//  * Reset (5): q = 0, ring at 00 with HPHI1 high and CLK = 1 ("H-phase = H@1 start"), divider all 0, blank on, sync off, burst off (CB DL = 1),
//    all latches clear, rdy = 1.
`default_nettype none
module tia_htime (
    input  wire       clk,
    input  wire       rst,
    input  wire       rsyn,
    input  wire       rsync_wr,   // RSYNC write on the bus (sel & ~rw & a == 3): with phi0_fall_nx_2 it predicts the early RSYN strobe of the next tick
    input  wire       wsync_s,
    input  wire       hmove_s,
    input  wire       vsync,
    input  wire       vblank,
    output wire       hphi1,
    output wire       hphi2,
    output wire       ccstep,
    output wire       clkhi,
    output wire [5:0] q,
    output wire       shb,
    output wire       hblank,
    output wire       hsync,
    output wire       cburst,
    output wire       syn,
    output wire       blk,
    output wire       rdy,
    output wire       aphi1,
    output wire       aphi2,
    output wire       cntd,
    output wire       phi0,
    output wire       ce,
    output wire       hmove_lat,
    output wire       hp2_pre,
    output wire       cntd_pre,
    output wire       hblank_nx,
    output wire       hp1_pre,
    output wire       rsyn_win_nx,
    output wire       phi0_fall_nx
);
    // ---- state ----
    reg       clk_r;                 // CLK bus level (1 in the first half of a colour clock)
    reg [1:0] p;                     // ring phase: 0 = HPHI2 (state 11), 1, 2 = HPHI1 (state 00), 3
    reg       rsynl, node1, node2;   // RSYNL; RSYND (HPHI1 pass gate node); E/A latch = SHB
    reg       sm_hbs, sm_shs, sm_rhs, sm_rcb, sm_a1, sm_a2, sm_cnt;   // decode samples taken in HPHI1
    reg       hbn, hs, cb, d1rhs, ap1, ap2, cd;                      // box outputs, change in HPHI2 (hbn = HBbar: 1 = visible)
    reg       hmv, wsl;              // HMOVE blank latch (S = SEC, R = SHB), WSYNC latch
    reg       hsl, hd1, sec;         // HMOVE strobe latch, its D1 master (HPHI1), SEC (HPHI2); same cells as tia_hmove
    reg       l1t, q1b, m2, q2;      // Phi0 divider (spec 4.2 netlist)
    reg       phi0_d;
    reg       vbl_d1, vbl_d2;        // VBLANK D1 delayed 2 ticks = 1 colour clock before it gates blk (spec 6.2, chip-2600#183)
    wire      rsyn_nx;               // the early RSYNC strobe starts in the next tick

    wire shs, rhs, rcb, rhb, lrhb, cnt, end_, err;
    tia_hdec u_dec (.q(q), .shs(shs), .rhs(rhs), .rcb(rcb), .rhb(rhb), .lrhb(lrhb),
                    .cnt(cnt), .end_(end_), .err(err));

    // ---- next ring phase and edges ----
    wire       clk_n  = ~clk_r;
    wire [1:0] p_n    = rsyn ? 2'd2 : (clk_n ? p + 2'd1 : p);   // ring advances at each CLK rising tick, held at 00 by RSYN
    wire       t_phi1 = (p_n == 2'd2);

    // HPHI2 update tick: the ring enters state 11 on this tick (p was not 0)
    wire upd2 = (p_n == 2'd0) & (p != 2'd0);

    // RSYNL is unclocked (spec 4.2): the HPHI1 stage sees it in the tick where RSYN first goes high
    wire rsynl_n = rsyn | (rsynl & ~upd2);

    // ---- counter and RSYND/E-A path ----
    wire node1_n = t_phi1 ? (err | rsynl_n | end_) : node1;        // HPHI1 pass gate (transparent in HPHI1)
    wire node2_n = upd2 ? node1 : node2;                          // HPHI2 pass gate (reset NOR input of DIR)
    wire rst_ctr = upd2 & node1;                                  // counter reset acts as HPHI2 starts
    wire step    = upd2;
    /* verilator lint_off UNUSEDSIGNAL */ // shb_start: kept as a named observation point, no consumer in the chip
    wire shb_start = upd2 & node1;                               // each counter-reset tick (SHB loads 1; also when RSYNC held it high)
    /* verilator lint_on UNUSEDSIGNAL */

    tia_poly6 u_cnt (.clk(clk), .step(step), .rst(rst | rst_ctr), .q(q));

    // ---- decode-row boxes: sample in HPHI1, change in HPHI2 ----
    wire d_hbs = hmv ? lrhb : rhb;
    // DL: O <= (S + O) & ~R, R acts as HPHI2 starts and holds while high
    wire hbn_n = upd2 ? ((sm_hbs | hbn) & ~node1) : hbn;
    wire d1_n  = upd2 ? sm_rhs : d1rhs;
    wire hs_n  = upd2 ? ((sm_shs | hs) & ~sm_rhs) : hs;
    wire cb_n  = upd2 ? ((sm_rcb | cb) & ~sm_rhs) : cb;

    // ---- HMOVE blank latch, WSYNC latch ----
    wire shb_n = node2_n;
    wire sec_n = upd2 ? hd1 : sec;                                // SEC after this tick's HPHI2 update
    wire hsl_n = sec_n ? 1'b0 : (hsl | hmove_s);                  // SEC clears the strobe latch
    // blank latch, stepped on HPHI2 edges: SEC in the new step sets, else SHB clears, else hold (SEC wins, spec 6.6)
    wire hmv_n = upd2 ? (hd1 | (hmv & ~shb_n)) : hmv;
    // WSYN has a pull-down gated by SHB: only the part of the window outside SHB sets the latch (spec 6.3)
    wire wsl_n = ((wsync_s & ~shb_n) | wsl) & ~shb_n;

    // ---- Phi0 divider (spec 4.2: masters transparent at CLK = 0, slaves at CLK = 1) ----
    wire res_n = node1_n & (p_n == 2'd0);                          // RESPHI0 = RSYND . HPHI2
    reg l1t_n, q1b_n, m2_n, q2_n;
    always @* begin
        l1t_n = l1t; q1b_n = q1b; m2_n = m2; q2_n = q2;
        if (!clk_n) begin
            q1b_n = res_n ? 1'b0 : q1b;
            q2_n  = res_n ? 1'b1 : q2;
            l1t_n = q2_n;
            m2_n  = ~(q1b_n | q2_n);
        end else begin
            q1b_n = res_n ? 1'b0 : l1t;
            q2_n  = m2;
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            clk_r <= 1'b1;  p <= 2'd2;
            rsynl <= 1'b0;  node1 <= 1'b0;  node2 <= 1'b0;
            sm_hbs <= 1'b0; sm_shs <= 1'b0; sm_rhs <= 1'b0; sm_rcb <= 1'b0;
            sm_a1 <= 1'b0;  sm_a2 <= 1'b0;  sm_cnt <= 1'b0;
            hbn <= 1'b0;    hs <= 1'b0;     cb <= 1'b1;     d1rhs <= 1'b0;
            ap1 <= 1'b0;    ap2 <= 1'b0;    cd <= 1'b0;
            hmv <= 1'b0;    wsl <= 1'b0;    hsl <= 1'b0;    hd1 <= 1'b0;    sec <= 1'b0;
            l1t <= 1'b0;    q1b <= 1'b0;    m2 <= 1'b0;     q2 <= 1'b0;
            phi0_d <= 1'b0;
            vbl_d1 <= 1'b0; vbl_d2 <= 1'b0;
        end else begin
            vbl_d1 <= vblank; vbl_d2 <= vbl_d1;
            clk_r <= clk_n;   p <= p_n;
            rsynl <= rsynl_n; node1 <= node1_n; node2 <= node2_n;
            if (t_phi1) begin
                sm_hbs <= d_hbs;  sm_shs <= shs;  sm_rhs <= rhs;  sm_rcb <= rcb;
                sm_a1 <= node2 | lrhb;  sm_a2 <= rhs | cnt;  sm_cnt <= cnt;
            end
            hbn <= hbn_n; hs <= hs_n; cb <= cb_n; d1rhs <= d1_n;
            if (upd2) begin ap1 <= sm_a1; ap2 <= sm_a2; cd <= sm_cnt; end
            hmv <= hmv_n; wsl <= wsl_n; hsl <= hsl_n; sec <= sec_n;
            if (t_phi1) hd1 <= (hsl | hmove_s) & ~sec_n;   // no second strobe into D1 while SEC is set (spec 6.6, #315, #321)
            l1t <= l1t_n; q1b <= q1b_n; m2 <= m2_n; q2 <= q2_n;
            phi0_d <= phi0;
        end
    end

    assign hphi1     = (p == 2'd2);
    assign hphi2     = (p == 2'd0);
    assign ccstep    = clk_r;
    assign clkhi     = clk_r;
    assign shb       = node2;
    assign hblank    = ~hbn;
    assign hsync     = hs;
    assign cburst    = ~cb;
    assign syn       = hs | vsync;
    assign blk       = ~hbn | vbl_d2;
    assign rdy       = ~wsl;
    assign aphi1     = ap1;
    assign aphi2     = ap2;
    assign cntd      = cd;
    assign phi0      = ~(l1t | q2);
    assign ce        = phi0_d & ~phi0;
    assign hmove_lat = hmv;
    assign hp2_pre   = upd2;
    assign cntd_pre  = upd2 & sm_cnt;
    // p = 3 in both ticks of CLK 4m-1: the ccstep tick of it is two ticks before the HB DL update (upd2 is its second tick)
    // the early RSYN strobe (tia.v) starts in the tick after this one and holds the ring at 00, so the HPHI2 update below never happens
    assign hblank_nx = ~((clk_r & (p == 2'd3) & ~rsyn_nx) ? ((sm_hbs | hbn) & ~node1) : hbn);
    assign hp1_pre   = clk_r & (p == 2'd1);
    // Phi0 falls after this tick (spec 4.2 window start: the model's RSYNC/WSYNC write window W(c) starts in this tick).  The divider is
    // evaluated WITHOUT the RESPHI0 term: every RESPHI0 lands on the Phi0 grid (origin = 6k), so the fall is the same with or without it,
    // and the term would make this output depend on the RSYN strobe it is used to form (tia.v: early RSYN, spec 4.2 consecutive writes).
    // masters transparent at CLK = 0 (l1t takes q2), slaves at CLK = 1 (q2 takes m2)
    wire l1t_f = clk_n ? l1t : q2;
    wire q2_f  = clk_n ? m2  : q2;
    assign phi0_fall_nx = phi0 & (l1t_f | q2_f);
    // the same, one tick later (Phi0 falls after the NEXT tick): the divider stepped twice, still without RESPHI0
    wire l1t_1 = clk_n ? l1t : q2;          // state after this tick
    wire q2_1  = clk_n ? m2  : q2;
    wire m2_1  = clk_n ? m2 : ~(q1b | q2);
    wire l1t_2 = clk_n ? q2_1 : l1t_1;      // and after the next one (CLK level flipped)
    wire q2_2  = clk_n ? q2_1 : m2_1;
    wire phi0_1 = ~(l1t_1 | q2_1);
    // the RSYN window (early start + W(c)) includes the NEXT tick: Phi0 is low in it (phi0_1 = 0), or high and falling after it (phi0 low in the one after)
    assign rsyn_win_nx = ~phi0_1 | (l1t_2 | q2_2);
    assign rsyn_nx = clk_r & (p == 2'd3) & rsync_wr & phi0_1 & (l1t_2 | q2_2);
endmodule
`default_nettype wire
