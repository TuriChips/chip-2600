// Scratch model of tia_mbgfx from spec 6.5 (Missiles and Ball, "Object clock") and chip-2600#51/#126 (not the RTL). Used only by selfcheck/run.sh.
// Port contract: an advance (adv1, then adv2) is applied at the cc=1 tick; a start (stA/stB) wins over the step of that advance and puts the ring at k=0;
// gfx is reloaded in cc=0 ticks only: gfx = window open & k < width(size now) & en & ~lock. The window closes with the advance after k=7.
module tia_mbgfx(input clk, rst, cc, adv1, adv2, stA, stB, input [1:0] size, input en, lock, output reg gfx);
 reg act; reg [3:0] n; reg a; reg [3:0] c;
 wire [3:0] w = 4'd1 << size;
 task automatic ap(input st); begin
   if (st) begin a = 1; c = 0; end
   else if (a) begin if (c == 7) a = 0; c = c + 1; end
 end endtask
 always @(posedge clk) begin
  if (rst) begin act<=0; n<=0; gfx<=0; end
  else if (cc) begin
   a = act; c = n;
   if (adv1) ap(stA);
   if (adv2) ap(stB);
   act <= a; n <= c;
  end else gfx <= act & (n < w) & en & ~lock;
 end
endmodule
