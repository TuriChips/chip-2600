// Replays run_tia_pscan.py --dut rtl on one tia_pgfx (rtl/datapath/tia_pgfx.v): per colour clock a cc=1 tick (inputs applied, update at its edge)
// then a cc=0 tick (gfx reload); gfx sampled after it. Stim line (hex): rst adv stA stB nusiz grp_new grp_old vdel refl
`timescale 1ns/1ps
module tb_tia_pscan;
  reg clk=0, rst=0, cc=0, a1=0, a2=0, sa=0, sb=0, vd=0, rf=0; reg [2:0] nz=0; reg [7:0] gn=0, go=0;
  wire gfx, lockpt;
  tia_pgfx u(.clk(clk),.rst(rst),.cc(cc),.adv1(a1),.adv2(a2),.stA(sa),.stB(sb),.mainA(1'b0),.mainB(1'b0),.nusiz(nz),
             .grp_new(gn),.grp_old(go),.vdel(vd),.refl(rf),.gfx(gfx),.lockpt(lockpt));
  integer fi, fo, n, i, rc; reg [1023:0] sf, of;
  integer r, adv, s1, s2, z, g1, g2, v, p;
  initial begin
    if (!$value$plusargs("STIM=%s", sf) || !$value$plusargs("OUT=%s", of) || !$value$plusargs("N=%d", n)) begin $display("need +STIM +OUT +N"); $finish; end
    fi=$fopen(sf,"r"); fo=$fopen(of,"w");
    rst=1; cc=1; #5 clk=1; #5 clk=0; rst=0;
    for (i=0;i<n;i=i+1) begin
      rc=$fscanf(fi,"%h %h %h %h %h %h %h %h %h\n", r, adv, s1, s2, z, g1, g2, v, p);
      rst=r; a1=(adv>=1); a2=(adv>=2); sa=s1; sb=s2; nz=z; gn=g1; go=g2; vd=v; rf=p; cc=1;
      #5 clk=1; #5 clk=0;
      cc=0; a1=0; a2=0; sa=0; sb=0;
      #5 clk=1; #1 $fwrite(fo, "%0h\n", gfx); #4 clk=0;
    end
    $fclose(fo); $finish;
  end
endmodule
