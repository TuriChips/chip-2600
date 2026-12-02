// a2600 (rtl/top.v): the whole machine, spec 2.3 ports, 8.1 board.  Owner: Zura.  chip-2600#147.
// Parts: m6502 (6507 core copy, D3 `ce`, D6), tia, m6532, and the board glue below.  No ROM inside: the cartridge is the
// port cart_a/cart_d (4 KB image, A0..A11; a 2 KB image is the testbench's mirroring, A11 is simply passed on).
//
// Clocks (4.2, D3): TIA phi0 is also the CPU's Phi2 (phi2 = phi0).  ce = 1 for the one tick after phi0 falls (the tick in which
//   the TIA latches a write): the core and the RIOT advance one cycle on the clk edge ending that tick.  So in a cycle the
//   core's address/data/rw change at the start of the tick after ce and are stable through Phi2 = 1 and the ce tick.  ce is
//   rebuilt here (tia keeps its own `ce` internal), same as tia_htime (phi0_d & ~phi0) plus | rst, since phi0 stays 1 in reset.
// Decode (8.1): A12 = 1 cartridge;  A12 = 0, A7 = 0 TIA (cs = {A7, 0, 1, A12}: CS0 = A12, CS1 = 1, CS2 = 0, CS3 = A7, so
//   select = ~CS0 & CS1 & ~CS2 & ~CS3);  A12 = 0, A7 = 1 RIOT (cs1 = A7, cs2_n = A12, rs_n = A9: A9 = 0 RAM, A9 = 1 I/O).
//   A6..A0 / A5..A0 mirror naturally; A8, A10, A11 and A13..A15 are not wired to TIA/RIOT.
// Read data, per bit.  Drivers: TIA D6/D7 (tia d_oe, Phi2 high only), cartridge (A12 & R/W & Phi2 high), RIOT (its d_oe, which is
//   only true in the ce tick).  Everything else is the bus residue `res`: the value any driver or the CPU last put on that bit
//   (8.1 bus residue, Decision).  The core samples d_in on the ce edge, in Phi2 low, so the Phi2-high drivers are held in
//   s_oe/s_d (sampled every clk while Phi2 = 1) and the RIOT is taken live in the ce tick.  Not driven bits read `res`.
// Taps: a[12:0] = core address, rw = core R/W, d = the bus value this tick (CPU data on a write, driven-or-residue on a read).
// Assumptions [check]:
//   [check-1] RIOT port pins: pa_in/pb_in = (ORx | ~DDRx) & swcha_in/swchb_in: output bits drive their latch, an external low wins.
//   [check-2] cartridge drives only while Phi2 = 1 (so a cart_d that changes with cart_a in Phi2 low is never seen).
//   [check-3] tia.rdy goes to the core's rdy through one register (rdy_q, spec 2.3); RIOT ce is Phi2 and never gated by rdy (D3b), as the core's ce is.
`default_nettype none
// verilator lint_off DECLFILENAME
module a2600 (
    input  wire        clk,
    input  wire        rst,
    output wire [11:0] cart_a,
    input  wire [7:0]  cart_d,
    input  wire [7:0]  swcha_in,
    input  wire [7:0]  swchb_in,
    input  wire [5:0]  inpt,
    output wire        syn,
    output wire        blk,
    output wire [2:0]  lum,
    output wire [3:0]  col,
    output wire [3:0]  aud0,
    output wire [3:0]  aud1,
    output wire [12:0] a,
    output wire [7:0]  d,
    output wire        rw,
    output wire        cyc
);
    // ---------------- clocks ----------------
    wire phi0, rdy;
    reg  phi0_d;
    always @(posedge clk) phi0_d <= phi0;
    wire phi2 = phi0;
    wire ce   = (phi0_d & ~phi0) | rst;   // rst: phi0 stays 1 in reset, so force ce to let core + RIOT take reset
    assign cyc = ce;
    reg rdy_q;                            // spec 2.3: RDY registered, so the core sees it one tick later (tick 6c+5)
    always @(posedge clk) rdy_q <= rdy;

    // ---------------- CPU ----------------
    wire [15:0] cpu_a;
    wire [7:0]  cpu_d, cpu_din;
    wire        cpu_rw, cpu_sync_unused, cpu_doe_unused;
    m6502 u_cpu (
        .clk(clk), .ce(ce), .res_n(~rst), .a(cpu_a), .d_in(cpu_din), .d_out(cpu_d), .d_oe(cpu_doe_unused),
        .rw(cpu_rw), .sync(cpu_sync_unused), .rdy(rdy_q), .irq_n(1'b1), .nmi_n(1'b1), .so_n(1'b1)
    );
    assign a      = cpu_a[12:0];
    assign rw     = cpu_rw;
    assign cart_a = cpu_a[11:0];

    // ---------------- decode ----------------
    wire a12 = cpu_a[12], a9 = cpu_a[9], a7 = cpu_a[7];

    // ---------------- TIA ----------------
    wire [1:0] tia_d, tia_oe;
    tia u_tia (
        .clk(clk), .rst(rst), .phi0(phi0), .phi2(phi2), .cs({a7, 1'b0, 1'b1, a12}), .rw(cpu_rw), .a(cpu_a[5:0]),
        .d_in(cpu_d), .d_out(tia_d), .d_oe(tia_oe), .rdy(rdy), .syn(syn), .blk(blk), .lum(lum), .col(col),
        .aud0(aud0), .aud1(aud1), .inpt(inpt)
    );

    // ---------------- RIOT ----------------
    wire [7:0] riot_d, pa_out, pa_ddr, pb_out, pb_ddr;
    wire       riot_oe, riot_irq_unused;
    wire [7:0] pa_pin = (pa_out | ~pa_ddr) & swcha_in;   // [check-1]
    wire [7:0] pb_pin = (pb_out | ~pb_ddr) & swchb_in;
    m6532 u_riot (
        .clk(clk), .ce(ce), .res_n(~rst), .cs1(a7), .cs2_n(a12), .rs_n(a9), .rw(cpu_rw), .a(cpu_a[6:0]),
        .d_in(cpu_d), .d_out(riot_d), .d_oe(riot_oe), .pa_in(pa_pin), .pa_out(pa_out), .pa_ddr(pa_ddr),
        .pb_in(pb_pin), .pb_out(pb_out), .pb_ddr(pb_ddr), .irq_n(riot_irq_unused)
    );

    // ---------------- data bus ----------------
    reg  [7:0] res;                                    // bus residue, per bit
    reg  [7:0] s_oe, s_d;                              // Phi2-high drivers held for the core's sample
    wire       cart_oe = a12 & cpu_rw & phi2;          // [check-2]
    wire [7:0] ph_oe   = {tia_oe[1:0], 6'b0} & {8{phi2}} | {8{cart_oe}};
    wire [7:0] ph_d    = cart_oe ? cart_d : {tia_d[1:0], 6'b0};
    wire [7:0] riot_oev = {8{riot_oe}};

    // live bus: CPU on a write; on a read, the drivers that are active this tick, residue elsewhere
    wire [7:0] live_oe = ph_oe | riot_oev;
    wire [7:0] live_d  = (riot_oe ? riot_d : ph_d);
    wire [7:0] bus     = !cpu_rw ? cpu_d : ((live_d & live_oe) | (res & ~live_oe));
    assign d = bus;

    always @(posedge clk) begin
        if (rst) begin res <= 8'h00; s_oe <= 8'h00; s_d <= 8'h00; end
        else begin
            res <= bus;
            if (phi2) begin s_oe <= ph_oe; s_d <= ph_d; end
        end
    end

    // the core's sample (ce edge, Phi2 low): held Phi2-high drivers, RIOT live, residue for the rest
    wire [7:0] c_oe = s_oe | riot_oev;
    wire [7:0] c_d  = riot_oe ? riot_d : s_d;
    assign cpu_din  = (c_d & c_oe) | (res & ~c_oe);

    wire unused_ok = &{1'b0, cpu_a[15:13], cpu_sync_unused, cpu_doe_unused, riot_irq_unused};
endmodule
