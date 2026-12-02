// tb_a2600.sv (Beru, chip-2600#149): rtl `a2600` (rtl/top.v, spec 2.3) with a 4 KB cartridge ROM, idle inputs, one output line per model tick.
// Written to the spec 2.3 port list: clk rst cart_a[11:0] cart_d[7:0] swcha_in swchb_in inpt[5:0], outputs syn blk lum col aud0 aud1, taps a[12:0] d[7:0] rw cyc (spec 2.3, #155/#158).
// Port names are the spec's; if Zura's top differs, adjust the instance below only.
// +PINS=file (optional, one line per tick: hex inpt[5:0] and swcha_in; the value is applied 1 ns after the posedge that starts that tick, so it is the
//   pin value during that tick; default idle).
// +ROM=file (4096 hex bytes) +OUT=file +N=ticks +RST=ticks (rst high for the first RST ticks, applied before the posedge that starts the tick)
// out line (hex): syn blk lum col aud0 aud1 a d rw cyc     (sampled mid-tick: inputs change 1 ns after the posedge, outputs sampled 3 ns after it)
`timescale 1ns/1ps
module tb_a2600;
    reg clk = 0, rst = 0;
    wire [11:0] cart_a; wire [7:0] cart_d;
    reg [7:0] rom [0:4095];
    assign cart_d = rom[cart_a];
    wire syn, blk, rw, cyc; wire [2:0] lum; wire [3:0] col, aud0, aud1; wire [12:0] a; wire [7:0] d;
    a2600 dut (.clk(clk), .rst(rst), .cart_a(cart_a), .cart_d(cart_d), .swcha_in(swcha), .swchb_in(8'h0B), .inpt(inpt),
               .syn(syn), .blk(blk), .lum(lum), .col(col), .aud0(aud0), .aud1(aud1), .a(a), .d(d), .rw(rw), .cyc(cyc));
    reg [5:0] inpt = 6'h3F; reg [7:0] swcha = 8'hFF;
    reg [5:0] pin_i [0:65535]; reg [7:0] pin_a [0:65535]; integer pf, pk; reg [1023:0] pinsf;
    integer n, nr, i, f; reg [1023:0] romf, outf;
    initial begin
        if (!$value$plusargs("ROM=%s", romf) || !$value$plusargs("OUT=%s", outf) || !$value$plusargs("N=%d", n) || !$value$plusargs("RST=%d", nr)) begin
            $display("need +ROM +OUT +N +RST"); $finish; end
        $readmemh(romf, rom);
        pf = 0;
        if ($value$plusargs("PINS=%s", pinsf)) begin
            pf = $fopen(pinsf, "r");
            for (pk = 0; pk < n && $fscanf(pf, "%h %h\n", pin_i[pk], pin_a[pk]) == 2; pk = pk + 1) ;
        end
        for (i = 0; i < 128; i = i + 1) dut.u_riot.ram[i] = 8'h00;   // RIOT RAM is not reset (spec 2.2); the model starts it at 0, so both sides do
        dut.u_riot.tval = 8'h00; dut.u_riot.tdiv = 11'd1; dut.u_riot.tleft = 11'd1; dut.u_riot.tfree = 1'b0;   // timer state likewise: the model's initial Board state
        dut.u_riot.tflag = 1'b0; dut.u_riot.pflag = 1'b0; dut.u_riot.ten = 1'b0; f = $fopen(outf, "w");
        for (i = 0; i < n; i = i + 1) begin
            rst = (i < nr);
            #1 clk = 1;
            if (pf != 0) begin inpt = pin_i[i]; swcha = pin_a[i]; end
            #3;
            $fwrite(f, "%h %h %h %h %h %h %h %h %h %h\n", syn, blk, lum, col, aud0, aud1, a, d, rw, cyc);
            #1 clk = 0; #5;
        end
        $fclose(f); $finish;
    end
endmodule
