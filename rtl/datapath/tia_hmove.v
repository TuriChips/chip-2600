// TIA HMOVE (spec 6.6, LD s1 "MOTION REGISTERS"): strobe latch, SEC, ripple counter, compares, more-motion latches.
// Ports:
//   clk, rst     in 1  clock (one CLK); synchronous reset to the 5 reset state (spec 5)
//   hphi1, hphi2 in 1  H-phase enables from tia_htime (spec 4.2), one CLK wide, HPHI2 then HPHI1 2 CLK later.
//                      HPHI1 samples (inputs), HPHI2 updates (outputs), like every LD s1 cell.
//   hmove_s      in 1  HMOVE write strobe from tia_regs; sets the strobe latch (SEC clears it, SEC wins)
//   hmp0..hmbl   in 4  HMxx D7..D4 from tia_regs, live (combinational compare)
//   ec           out 5 extra-clock pulses {BL, M1, M0, P1, P0}: ec[i] = hphi1 & L[i] (EC_n = NAND(HPHI1, L), active high here)
//   lnx          out 5 L as it will be after this tick's edge (hphi2 ? NOR(nor2, md) : L), for the lookahead of tia.v
//   cnt, sec     out   counter (4) and SEC (1), for the testbench
// Spec: 6.6 (all), 5 (reset: counter = 15 in both stages, L = 0 with NOR2 = 1, M delayed = 0, strobe latch and SEC = 0).
// Per HPHI1: sample d1 <= latch, nor2 <= NOR(L, SEC), md <= match, counter next value. Per HPHI2: SEC <= d1, count <= next, L <= NOR(nor2, md).
// match = (count == 15 - (HM ^ 8)) = (count == HM ^ 7).
// [check] Second HMOVE during a pass (6.6): no preset. SEC only forces V0 = 1, the counter carries on and SEC re-arms every latch.
// [check] counter cell top line = Q_n; inverter at the counter head = SEC; HPHI1 device beside SEC (no effect here); HPHI2 hook in the latch cell (6.6).
`default_nettype none
module tia_hmove (
    input  wire       clk,
    input  wire       rst,
    input  wire       hphi1,
    input  wire       hphi2,
    input  wire       hmove_s,
    input  wire [3:0] hmp0,
    input  wire [3:0] hmp1,
    input  wire [3:0] hmm0,
    input  wire [3:0] hmm1,
    input  wire [3:0] hmbl,
    output wire [4:0] ec,
    output wire [4:0] lnx,
    output wire [3:0] cnt,
    output wire       sec
);
    reg       sl;        // strobe latch
    reg       d1;        // SEC D1 master
    reg       x;         // SEC
    reg [3:0] q;         // counter output stage (HPHI2)
    reg [3:0] qm;        // counter HPHI1 stage
    reg [4:0] l;         // more-motion latches
    reg [4:0] nor2;      // NOR(L, SEC) sampled in HPHI1
    reg [4:0] md;        // match through its D1

    assign cnt = q;
    assign sec = x;

    wire [19:0] hm = {hmbl, hmm1, hmm0, hmp1, hmp0};
    wire [4:0]  m;
    genvar i;
    generate
        for (i = 0; i < 5; i = i + 1) begin : g_cmp
            assign m[i] = (q == (hm[4*i +: 4] ^ 4'b0111));
        end
    endgenerate

    wire       sec_n = hphi2 ? d1 : x;                   // SEC after this edge's HPHI2 update
    wire       z     = (q == 4'd15);
    wire       v0    = ~z | x;

    // decrement with borrow chain: bit i toggles when v_i, v_{i+1} = v_i & ~q_i
    wire v1 = v0 & ~q[0];
    wire v2 = v1 & ~q[1];
    wire v3 = v2 & ~q[2];
    wire [3:0] nxt = q ^ {v3, v2, v1, v0};

    always @(posedge clk) begin
        if (rst) begin
            sl <= 1'b0; d1 <= 1'b0; x <= 1'b0;
            q <= 4'd15; qm <= 4'd15;
            l <= 5'b0; nor2 <= 5'b11111; md <= 5'b0;
        end else begin
            sl <= sec_n ? 1'b0 : (sl | hmove_s);
            if (hphi2) begin
                x <= d1;
                q <= qm;
                l <= ~(nor2 | md);
            end
            if (hphi1) begin
                d1   <= (sl | hmove_s) & ~sec_n;   // SEC holds the set side at 0: a strobe inside its step never reaches D1 (6.6, #315)
                qm   <= nxt;
                nor2 <= ~(l | {5{x}});
                md   <= m;
            end
        end
    end

    assign ec = {5{hphi1}} & l;
    assign lnx = hphi2 ? ~(nor2 | md) : l;   // L as after this edge (an HPHI2 in this tick updates it): the object clocks' lookahead (tia.v, #351)
endmodule
`default_nettype wire
