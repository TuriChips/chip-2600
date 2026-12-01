// Scratch model of tia_audio for the T10 self-check (tests/tia/selfcheck/run_audio.sh), written from the spec 6.10 closed-form equations with the
// port convention of tb/tia/tb_audio.sv. Not the RTL, not a design: it only shows that the bench passes a correct block and fails the mutants.
module tia_audio_ch(input clk, input rst, input aphi1, input aphi2, input [4:0] audf, input [3:0] audc, input [3:0] audv, output [3:0] aud);
  reg a1p, a2p; reg [4:0] n; reg [3:0] s; reg [4:0] v; reg x1, x2, sn1, sn5, sen;
  wire c0=audc[0], c1=audc[1];
  wire t = (audc[1:0]==0) ? s[3] : n[2];
  wire nn1 = (audc==0) | (n[4]^t) | ((n==0) & (c0|c1|(s==0)));
  wire en = ~c1 | (c1&c0&n[4]) | (c1&~c0&(n[3:0]==4'b1000));
  reg pp;
  always @* case (audc[3:2]) 0: pp=(s[2]^s[3])|(s==0); 3: pp=~s[2]|(s[0]&~s[1]); 1: pp=~s[0]; default: pp=sn5; endcase
  wire p_f = (audc==0) ? 1'b1 : pp;
  always @(posedge clk) begin
    a1p<=aphi1; a2p<=aphi2;
    if (rst) begin n<=0; s<=0; v<=0; x1<=0; x2<=0; sn1<=1; sn5<=0; sen<=1; end
    else begin
      if (a1p & ~aphi1) begin
        if (x2) begin sn1<=nn1; sn5<=n[4]; sen<=en; end
        x1 <= (v==audf);
      end
      if (a2p & ~aphi2) begin
        x2 <= x1;
        if (x1) begin n <= {n[3:0], sn1}; if (sen) s <= {s[2:0], p_f}; end
        v <= x1 ? 5'd0 : v+5'd1;
      end
    end
  end
  // s9 follows the Q step in the tick where aphi2 falls (spec 6.10 Output): bypass the register.
  wire s9 = (a2p & ~aphi2 & x1 & sen) ? s[2] : s[3];
  assign aud = s9 ? audv : 4'd0;
endmodule
