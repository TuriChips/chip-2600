// Scratch model of tia_pgfx from spec 6.5 (Players, "Object clock", live NUSIZ #210) and the port contract of #213 (not the RTL). Used only by selfcheck/run.sh.
// Covers what tb_pgfx drives: first advance only (adv1/stA; adv2/stB/mainA/mainB ignored, lockpt tied 0). An advance offered in the cc=1 tick of update m is
// applied in the cc=1 tick of update m+1 with the NUSIZ of that tick; gfx is combinational (new state in the cc tick, held state otherwise),
// the graphics bit is read from GRP/REFP as sampled in the last cc=0 tick. 101/111 start one advance late (pending start).
module tia_pgfx(input clk, rst, cc, adv1, adv2, stA, stB, mainA, mainB, input [2:0] nusiz, input [7:0] grp_new, grp_old, input vdel, refl,
                output gfx, lockpt);
 reg la, ls; reg act, pend; reg [2:0] i; reg [1:0] sub; reg [7:0] gq; reg rq;
 reg n_act, n_pend; reg [2:0] n_i; reg [1:0] n_sub;
 wire strch = nusiz==3'b101 || nusiz==3'b111;
 wire [1:0] last = nusiz==3'b111 ? 2'd3 : nusiz==3'b101 ? 2'd1 : 2'd0;
 always @* begin
  n_act = act; n_pend = pend; n_i = i; n_sub = sub;
  if (la) begin
   if (n_pend) begin n_pend = 0; n_act = 1; n_i = 0; n_sub = 0; end
   else if (ls) begin if (strch) n_pend = 1; else begin n_act = 1; n_i = 0; n_sub = 0; end end
   else if (n_act) begin
    if (n_sub >= last) begin n_sub = 0; if (n_i == 7) n_act = 0; n_i = n_i + 1; end else n_sub = n_sub + 1;
   end
  end
 end
 always @(posedge clk) begin
  if (rst) begin act<=0; pend<=0; i<=0; sub<=0; la<=0; ls<=0; gq<=0; rq<=0; end
  else if (cc) begin act<=n_act; pend<=n_pend; i<=n_i; sub<=n_sub; la<=adv1; ls<=stA; end
  else begin gq <= vdel ? grp_old : grp_new; rq <= refl; end
 end
 wire o_act = cc ? n_act : act; wire [2:0] o_i = cc ? n_i : i;
 assign gfx = ~rst & o_act & gq[rq ? o_i : 3'd7 - o_i];
 assign lockpt = 1'b0;
endmodule
