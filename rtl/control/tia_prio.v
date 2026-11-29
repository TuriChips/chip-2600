// tia_prio: TIA priority encoder and colour mux (combinational).  Owner: Zura.
// Spec: docs/spec.md 6.9 (priority, colour), 6.4 (SCORE, PFP), 6.2 (blank).
//
// Ports
//   p0 m0 p1 m1 pf bl  in  1  serial outputs of the six objects this colour clock
//   score, pfp         in  1  CTRLPF D1, D2
//   right              in  1  1 in the right half of the visible line (caller derives it from CNT)
//   blk                in  1  6.2 blank
//   colup0 colup1 colupf colubk  in 7 each  register D7-D1
//   lum                out 3  D3-D1 of the selected register
//   col                out 4  D7-D4 of the selected register
//
// Behaviour
//   Normal: P0/M0 (COLUP0) > P1/M1 (COLUP1) > PF/BL (COLUPF) > BK (COLUBK).
//   PFP = 1: PF/BL > P0/M0 > P1/M1 > BK.
//   SCORE = 1: PF acts as P0 (left) / P1 (right) for priority; BL does not.
//   blk = 1: lum = 0, col = 0.
//
// Encoder per spec 6.9 (turichips#73): G0 = PF.SCORE.~right, G1 = PF.SCORE.right (PF only, not BL);
//   PP = (PF+BL).PFP; SelP0 = ~PP.(P0+M0+G0); SelP1 = ~PP.~SelP0.(P1+M1+G1);
//   SelPF = ~SelP0.~SelP1.(PF+BL); else BK.
module tia_prio (
    input  wire       p0,
    input  wire       m0,
    input  wire       p1,
    input  wire       m1,
    input  wire       pf,
    input  wire       bl,
    input  wire       score,
    input  wire       pfp,
    input  wire       right,
    input  wire       blk,
    input  wire [6:0] colup0,
    input  wire [6:0] colup1,
    input  wire [6:0] colupf,
    input  wire [6:0] colubk,
    output wire [2:0] lum,
    output wire [3:0] col
);
    wire g0    = pf & score & ~right;
    wire g1    = pf & score & right;
    wire pp    = (pf | bl) & pfp;
    wire selp0 = ~pp & (p0 | m0 | g0);
    wire selp1 = ~pp & ~selp0 & (p1 | m1 | g1);
    wire selpf = ~selp0 & ~selp1 & (pf | bl);

    wire [6:0] sel = selp0 ? colup0 : selp1 ? colup1 : selpf ? colupf : colubk;

    assign lum = blk ? 3'd0 : sel[2:0];
    assign col = blk ? 4'd0 : sel[6:3];
endmodule
