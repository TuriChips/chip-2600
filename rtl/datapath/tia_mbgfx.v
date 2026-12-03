// tia_mbgfx: TIA missile / ball graphics (spec 6.5 Missiles and Ball, "Object clock"; chip-2600#126).
// One instance per missile and one for the ball. Driven by the object's tia_objpos (same `cc` tick contract, see that header).
// Ports:
//   clk, rst         input        clock (one tick), synchronous reset (idle, output 0)
//   cc               input        1 in the tick whose next edge is the colour-clock update (as tia_objpos)
//   adv1, adv2       input        tia_objpos: the object takes a first / second advance in this update (k steps per advance)
//   stA, stB         input        tia_objpos: the start fires at the first / second advance (k = 0 after that advance)
//   size[1:0]        input        00 -> 1, 01 -> 2, 10 -> 4, 11 -> 8 colour clocks wide
//                                 (missile: NUSIZx D5..D4; ball: CTRLPF D5..D4)
//   en               input        object enabled. The caller builds it, outside this block:
//                                 missile: ENAMx D1 (RESMPx is the `lock` input here)
//                                 ball:    VDELBL ? ENABL old : ENABL new
//   lock             input        missile: RESMPx D1 (output 0 while 1, whatever en holds). Tie 0 for the ball.
//   gfx              output       pixel for the current colour clock; reloaded only in ticks with cc = 0 (changes at even
//                                 ticks only, spec 4.3 C6). 1 while the 8-step window is open, k < width(size now), en = 1, lock = 0.
// k is the object's ring step, not a colour-clock count (spec 6.5): it steps once per advance, so an HMOVE pulse in HBLANK
// moves it with no pixel and the visible merge draws one state twice (2 advances, then 0).
//   parameter MISSILE  1: width-2 term also lit on the step a double advance passes (spec 6.5 Missiles, #261); 0 for the ball.
module tia_mbgfx #(
    parameter MISSILE = 0
) (
    input  wire       clk,
    input  wire       rst,
    input  wire       cc,
    input  wire       adv1,
    input  wire       adv2,
    input  wire       stA,
    input  wire       stB,
    input  wire [1:0] size,
    input  wire       en,
    input  wire       lock,
    output reg        gfx
);
    reg       active;
    reg [2:0] cnt;   // k, 0..7

    wire [3:0] width = 4'd1 << size;   // 1, 2, 4, 8

    reg       a1, a2; reg [2:0] c1, c2;
    reg       pass;  // this colour clock's double advance passed k = 0 or 1 (missile width-2 term)
    always @* begin
        a1 = active; c1 = cnt;
        if (adv1) begin
            if (stA) begin a1 = 1'b1; c1 = 3'd0; end
            else if (active) begin if (cnt == 3'd7) a1 = 1'b0; c1 = cnt + 3'd1; end
        end
        a2 = a1; c2 = c1;
        if (adv2) begin
            if (stB) begin a2 = 1'b1; c2 = 3'd0; end
            else if (a1) begin if (c1 == 3'd7) a2 = 1'b0; c2 = c1 + 3'd1; end
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            active <= 1'b0; cnt <= 3'd0; gfx <= 1'b0; pass <= 1'b0;
        end else if (cc) begin
            active <= a2; cnt <= c2;
            pass   <= (MISSILE != 0) & adv2 & a1 & (c1 < 3'd2);
        end else begin
            gfx <= active & (({1'b0, cnt} < width) | (pass & (size == 2'd1))) & en & ~lock;
        end
    end
endmodule
