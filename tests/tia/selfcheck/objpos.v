// Scratch model of tia_objpos from the spec 4.1, 6.5 (not the RTL). Used only by selfcheck/run.sh.
// Ports are those of tb/tia/tb_objpos.sv (adv/st/main outputs are not modelled: the bench leaves them open).
// Spec 6.5 "Object clock": advances per update = 1 (motck), HBLANK with extra pulse ec = 1, motck+ec = 2 then 0 in the next update;
// the counter steps once per 4 advances. RES/rst: counter and ring cleared, the reset wins, and the reset is held until the first
// update with motck=1 (HBLANK pulses ignored, that update's advance lost).
module tia_objpos(input clk, rst, cc, motck, ec, res, lock_in, resmp, input [2:0] nusiz, output [5:0] q, output start_main, start_copy,
                  output adv1, adv2, stA, stB, mainA, mainB);
 reg [5:0] qr = 0; reg [1:0] ring = 0; reg skip = 0, hold = 0;
 assign q = qr;
 assign {adv1, adv2, stA, stB, mainA, mainB} = 6'b0;
 wire [5:0] r = {qr[0],qr[1],qr[2],qr[3],qr[4],qr[5]};   // Q1..Q6 as a string
 wire e = r==6'b111111, w = r==6'b101101, a3 = r==6'b111000, a7 = r==6'b101111, a15 = r==6'b111001;
 wire [1:0] adv = skip ? 2'd0 : (motck&ec) ? 2'd2 : (motck|ec) ? 2'd1 : 2'd0;
 wire [2:0] sum = {1'b0, ring} + {1'b0, adv};
 wire step = sum[2];
 wire clr = rst|res|(step&(w|e));
 always @(posedge clk) if (cc) begin
   if (rst|res) begin qr<=0; ring<=0; skip<=0; hold<=1; end
   else if (hold) begin skip<=0; if (motck) hold<=0; end
   else begin
     skip <= motck&ec&!skip; ring <= sum[1:0];
     if (clr) qr<=0; else if (step) qr<={qr[4:0], ~(qr[4]^qr[5])};
   end
 end
 assign start_main = w;
 assign start_copy = (a3 & (nusiz==1|nusiz==3)) | (a7 & (nusiz==2|nusiz==3|nusiz==6)) | (a15 & (nusiz==4|nusiz==6));
endmodule
