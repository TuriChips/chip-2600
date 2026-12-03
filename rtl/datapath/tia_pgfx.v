// tia_pgfx: TIA player graphics scanner (spec 6.5 Players, Vertical delay, "Object clock"; chip-2600#126).
// Driven by the player's tia_objpos (same `cc` tick contract, see that header).
// Ports:
//   clk, rst         input        clock (one tick), synchronous reset (idle, output 0)
//   cc               input        1 in the tick whose next edge is the colour-clock update (as tia_objpos)
//   adv1, adv2       input        tia_objpos: first / second advance in this update (the scan steps once per advance)
//   stA, stB         input        tia_objpos: the start fires at the first / second advance (bit 0 from that advance)
//   mainA, mainB     input        that start is the main copy (only the main copy sets lockpt)
//   nusiz[2:0]       input        NUSIZ D2..D0: 101 -> 2 advances/bit, 111 -> 4, others -> 1 (SPG p.22). 101 and 111 start one
//                                 advance later (spec 6.5, MVT tia-render/nusiz: x = 19 instead of 18).
//   grp_new[7:0]     input        GRPx new copy
//   grp_old[7:0]     input        GRPx old copy
//   vdel             input        VDELPx D0: 1 selects old, 0 selects new
//   refl             input        REFPx D3: 1 scans D0 first, 0 scans D7 first (SPG p.41)
//   gfx              output       current graphics bit, 0 when not drawing. Reloaded only in ticks with cc = 0 (C6).
//   lockpt           output       1 for one update after the main-copy scan reaches the point where RESMPx releases its
//                                 missile: 2, 4 or 8 advances after the first pixel for 1x / 101 / 111 = the scan's entry into bit 2 (spec 6.5; MVT missile-reset-lock:
//                                 missile first pixel = player first pixel + 4 / 6 / 10). It is the scan event idx 1 -> 2, not a count. Feed it to that missile's tia_objpos lock_in.
// Merge rule (spec 6.5, MVT merge-delivery): an update with 2 advances steps the scan twice, except that a second advance that
// would carry the scan off bit 0 in the same update that started it is consumed: bit 0 is never skipped.
// A 2x/4x scan already counting takes the second advance only in the first clock of its 2nd, 4th, ... bit (idx odd, sub 0, state before the update).
// A start in the same update (stretched: pend) takes the second advance as its delayed start.
// A second advance the scan does not take is taken in n + 1 instead (spec 6.5, #136): 1 advance in n, 1 in n + 1. GRP and size read live.
// NUSIZ is read live (spec 6.5 "NUSIZ D2-D0 written during a player scan", #210): the advances of colour clock m (offered by tia_objpos one
// update early, as a lookahead) are held in l_* and applied with the NUSIZ of the first tick of clock m (the cc tick of update m), the tick in
// which a write of 6c + 6 = 2m first shows (4.3 C4). A bit ends at the first advance with sub + 1 >= w(now). gfx and lockpt are
// combinational from the state, the held advances and `nusiz`: in the cc tick they show the advances of this update, in the next
// tick the state they left (same ticks as before: pixel x = ticks 2(68 + x), 2(68 + x) + 1).
`default_nettype none
module tia_pgfx (
    input  wire       clk,
    input  wire       rst,
    input  wire       cc,
    input  wire       adv1,
    input  wire       adv2,
    input  wire       stA,
    input  wire       stB,
    input  wire       kill,
    input  wire       mainA,
    input  wire       mainB,
    input  wire [2:0] nusiz,
    input  wire [7:0] grp_new,
    input  wire [7:0] grp_old,
    input  wire       vdel,
    input  wire       refl,
    output reg        gfx,
    output reg        lockpt
);
    reg       l_adv1, l_adv2, l_stA, l_stB, l_mA, l_mB, l_kill;   // tia_objpos's outputs of the previous update: the advances of this one
    reg       active, pend, ismain, dfr;   // dfr: a second advance the scan did not take is owed in the next update
    reg [2:0] idx;
    reg [1:0] sub;
    reg [7:0] gq;    // GRP selected and reflected as it was in the last cc = 0 tick (the pixel's bit order, read live per pixel)
    reg       rq;

    // width - 1, stretched-start flag and the lock point for the NUSIZ of this tick. Regs set at the top of the always @* below, from `nusiz`
    // (a task body is not part of a block's sensitivity list, so they are written there, not as wires).
    reg [1:0] last;
    reg       strch;

    wire [7:0] gsel = vdel ? grp_old : grp_new;
    reg       n_act, n_pend, n_main, hit, began, n_dfr;
    reg [2:0] n_idx; reg [1:0] n_sub;
    task automatic adv(input st, input mn, input second);
        reg wasbegan;
        begin
            wasbegan = began;
            if (n_pend) begin                  // delayed start of a stretched mode
                n_pend = 1'b0; n_act = 1'b1; n_idx = 3'd0; n_sub = 2'd0; began = 1'b1;
            end else if (st) begin
                if (strch) n_pend = 1'b1;
                else begin n_act = 1'b1; n_idx = 3'd0; n_sub = 2'd0; began = 1'b1; n_main = mn; end
                if (strch) n_main = mn;
            end else if (n_act) begin
                if (second && (strch ? ~(sub == 2'd0 & idx[0]) : (wasbegan && n_idx == 3'd0 && n_sub >= last))) n_dfr = 1'b1;   // not taken (1x: consumed; 2x/4x: refused off the bit-stepping phase, state before this update): taken in n + 1 (spec 6.5, #136)
                else begin
                    if (n_sub >= last) begin
                        n_sub = 2'd0;
                        if (n_idx == 3'd7) n_act = 1'b0;
                        n_idx = n_idx + 3'd1;
                        if (n_main && n_idx == 3'd2) hit = 1'b1;   // the lock is the scan event bit 1 -> 2, whatever w was along the way (spec 6.5, #210)
                    end else n_sub = n_sub + 2'd1;
                end
            end
        end
    endtask
    always @* begin
        last  = (nusiz == 3'b111) ? 2'd3 : (nusiz == 3'b101) ? 2'd1 : 2'd0;
        strch = (nusiz == 3'b111) | (nusiz == 3'b101);
        n_act = active; n_pend = pend; n_main = ismain; n_idx = idx; n_sub = sub; hit = 1'b0; began = 1'b0; n_dfr = 1'b0;
        if (dfr) adv(1'b0, 1'b0, 1'b0);       // the owed advance, a plain tick (n + 1 has adv1 = adv2 = 0)
        if (l_adv1) adv(l_stA, l_mA, 1'b0);
        if (l_adv2) adv(l_stB, l_mB, 1'b1);
        if (l_kill) begin n_act = 1'b0; n_pend = 1'b0; n_dfr = 1'b0; hit = 1'b0; end   // a visible RES: the scan lit at s ends at s (spec 6.5, #242)
    end
    wire       o_act = cc ? n_act : active;
    wire [2:0] o_idx = cc ? n_idx : idx;

    always @(posedge clk) begin
        if (rst) begin
            active <= 1'b0; pend <= 1'b0; ismain <= 1'b0; dfr <= 1'b0; idx <= 3'd0; sub <= 2'd0;
            l_adv1 <= 1'b0; l_adv2 <= 1'b0; l_stA <= 1'b0; l_stB <= 1'b0; l_mA <= 1'b0; l_mB <= 1'b0; l_kill <= 1'b0; gq <= 8'd0; rq <= 1'b0;
        end else if (cc) begin
            active <= n_act; pend <= n_pend; ismain <= n_main; dfr <= n_dfr; idx <= n_idx; sub <= n_sub;
            l_adv1 <= adv1; l_adv2 <= adv2; l_stA <= stA; l_stB <= stB; l_mA <= mainA; l_mB <= mainB; l_kill <= kill;
        end else begin
            gq <= gsel; rq <= refl;
        end
    end
    always @* begin
        gfx    = ~rst & o_act & gq[rq ? o_idx : ~o_idx];
        lockpt = ~rst & hit;
    end
endmodule
`default_nettype wire
