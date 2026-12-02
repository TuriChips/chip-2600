// tb_a2600.sv (Beru, chip-2600#149): rtl `a2600` (rtl/top.v, spec 2.3) with a 4 KB cartridge ROM, idle inputs, one output line per model tick.
// Written to the spec 2.3 port list: clk rst cart_a[11:0] cart_d[7:0] swcha_in swchb_in inpt[5:0], outputs syn blk lum col aud0 aud1, taps a[12:0] d[7:0] rw.
// Port names are the spec's; if Zura's top differs, adjust the instance below only.
// +ROM=file (4096 hex bytes) +OUT=file +N=ticks +RST=ticks (rst high for the first RST ticks, applied before the posedge that starts the tick)
// out line (hex): syn blk lum col aud0 aud1 a d rw     (sampled mid-tick: inputs change 1 ns after the posedge, outputs sampled 3 ns after it)
`timescale 1ns/1ps
module tb_a2600;
    reg clk = 0, rst = 0;
    wire [11:0] cart_a; wire [7:0] cart_d;
    reg [7:0] rom [0:4095];
    assign cart_d = rom[cart_a];
    wire syn, blk, rw; wire [2:0] lum; wire [3:0] col, aud0, aud1; wire [12:0] a; wire [7:0] d;
    a2600 dut (.clk(clk), .rst(rst), .cart_a(cart_a), .cart_d(cart_d), .swcha_in(8'hFF), .swchb_in(8'h0B), .inpt(6'h3F),
               .syn(syn), .blk(blk), .lum(lum), .col(col), .aud0(aud0), .aud1(aud1), .a(a), .d(d), .rw(rw));
    integer n, nr, i, f; reg [1023:0] romf, outf;
    initial begin
        if (!$value$plusargs("ROM=%s", romf) || !$value$plusargs("OUT=%s", outf) || !$value$plusargs("N=%d", n) || !$value$plusargs("RST=%d", nr)) begin
            $display("need +ROM +OUT +N +RST"); $finish; end
        $readmemh(romf, rom); f = $fopen(outf, "w");
        for (i = 0; i < n; i = i + 1) begin
            rst = (i < nr);
            #1 clk = 1;
            #3;
            $fwrite(f, "%h %h %h %h %h %h %h %h %h\n", syn, blk, lum, col, aud0, aud1, a, d, rw);
            #1 clk = 0; #5;
        end
        $fclose(f); $finish;
    end
endmodule
