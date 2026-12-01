// Replays the stimulus of run_tia_hmove.py on one tia_hmove (Ada, PR #98 ports).
// Stim line (hex): rst hphi1 hphi2 hmove_s hmp0 hmp1 hmm0 hmm1 hmbl.  Output line: ec cnt sec, sampled 1 ns after each posedge.
`timescale 1ns/1ps
module tb_tia_hmove;
  reg clk=0, rst=0, h1=0, h2=0, s=0; reg [3:0] p0=0, p1=0, m0=0, m1=0, bl=0;
  wire [4:0] ec; wire [3:0] cnt; wire sec;
  tia_hmove u(.clk(clk),.rst(rst),.hphi1(h1),.hphi2(h2),.hmove_s(s),.hmp0(p0),.hmp1(p1),.hmm0(m0),.hmm1(m1),.hmbl(bl),
              .ec(ec),.cnt(cnt),.sec(sec));
  integer fi, fo, n, i, rc; reg [1023:0] sf, of; integer a, b, c, d, e, f, g, h, k;
  initial begin
    if (!$value$plusargs("STIM=%s", sf) || !$value$plusargs("OUT=%s", of) || !$value$plusargs("N=%d", n)) begin $display("need +STIM +OUT +N"); $finish; end
    fi=$fopen(sf,"r"); fo=$fopen(of,"w");
    for (i=0;i<n;i=i+1) begin
      rc=$fscanf(fi,"%h %h %h %h %h %h %h %h %h\n", a, b, c, d, e, f, g, h, k);
      rst=a; h1=b; h2=c; s=d; p0=e; p1=f; m0=g; m1=h; bl=k;
      #5 clk=1; #1 if ($test$plusargs("DBG")) $display("%0d h1=%b h2=%b s=%b sl=%b d1=%b x=%b q=%0d", i, h1, h2, s, u.sl, u.d1, u.x, u.q);
      $fwrite(fo, "%0h %0h %0h\n", ec, cnt, sec);
      #4 clk=0;
    end
    $fclose(fo); $finish;
  end
endmodule
