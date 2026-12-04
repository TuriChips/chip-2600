// tia_pfsamp: the playfield cell's register snapshot (spec 6.4, chip-2600#183/#263).
// A 4-clock cell takes PF0/PF1/PF2 once, in the last tick of the HPhi1 two colour clocks before the cell starts
// (tick 2n - 3), and shows that bit from the cell's first colour clock.  Stage 1 takes the registers on `smp`;
// stage 2 copies stage 1 on `step` (the tick before the cell, the same edge on which tia_pf's index moves), so
// tia_pf, reading stage 2 with its new index, sees the bit as it was at the sample tick.
module tia_pfsamp (
    input  wire       clk,
    input  wire       rst,
    input  wire       smp,
    input  wire       step,
    input  wire [3:0] pf0_i,
    input  wire [7:0] pf1_i,
    input  wire [7:0] pf2_i,
    output reg  [3:0] pf0_o,
    output reg  [7:0] pf1_o,
    output reg  [7:0] pf2_o
);
    reg [3:0] a0;
    reg [7:0] a1, a2;
    always @(posedge clk) begin
        if (rst) begin
            a0 <= 4'd0; a1 <= 8'd0; a2 <= 8'd0;
            pf0_o <= 4'd0; pf1_o <= 8'd0; pf2_o <= 8'd0;
        end else begin
            if (smp)  begin a0 <= pf0_i; a1 <= pf1_i; a2 <= pf2_i; end
            if (step) begin pf0_o <= a0; pf1_o <= a1; pf2_o <= a2; end
        end
    end
endmodule
