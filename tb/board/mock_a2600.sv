// =====================================================================================
// MOCK BOARD, NOT THE 2600.  tb/board/mock_a2600.sv  (chip-2600#148)
// Stand-in for Zura's `a2600` (rtl/top.v, not on main when this was written), only so the S1 bench
// (tb/board/tb_board.sv) and its broken-decode variants (tests/board/mut_board.sh) can be developed and shown to
// work.  It has the spec 2.3 ports, the real 6507 core copy (rtl/cpu) and the real RIOT (rtl/datapath/m6532.v), wired
// as FSM Table 4-1 / spec 8.1 say, and a tiny TIA stand-in that models only what S1 observes: COLUBK ($09) on the video
// pins, collision registers = 0, INPTn D7 = pin, TIA drives D7/D6 (D7 only for INPT).  It is NOT evidence about rtl/top.v:
// the S1 logs (logs/board-*.log) say which DUT they ran on.  Written from the spec, not from rtl/top.v.
// The decode lines carry a  // MOCK:<name>  tag that the mutation script edits.
// =====================================================================================
module a2600 (
  input  wire        clk, rst,
  output wire [11:0] cart_a, input wire [7:0] cart_d,
  input  wire [7:0]  swcha_in, swchb_in, input wire [5:0] inpt,
  output reg         syn, blk, output reg [2:0] lum, output reg [3:0] col,
  output reg  [3:0]  aud0, aud1,
  output wire [12:0] a, output wire [7:0] d, output wire rw, output wire cyc);
  reg [2:0] cnt; always @(posedge clk) cnt <= rst ? 3'd0 : (cnt == 3'd5 ? 3'd0 : cnt + 3'd1);
  wire ce = rst | (cnt == 3'd5);   // reset takes effect on a ce clock (m6502 header)
  assign cyc = (cnt == 3'd5);   // spec 2.3: the cpu ce, tapped
  wire [15:0] a16; wire [7:0] dout; wire rw_w;
  assign a = a16[12:0]; assign rw = rw_w; assign d = bus;
  reg [7:0] res;                                   // bus residue: the last value driven on the bus, per bit
  wire [7:0] rbus; wire [7:0] bus = rw_w ? rbus : dout;
  always @(posedge clk) if (ce) res <= bus;
  m6502 cpu (.clk(clk), .ce(ce), .res_n(~rst), .a(a16), .d_in(bus), .d_out(dout), .d_oe(), .rw(rw_w), .sync(),
             .rdy(1'b1), .irq_n(1'b1), .nmi_n(1'b1), .so_n(1'b1));
  assign cart_a = a[11:0];                                              // MOCK:cart_a
  wire sel_cart = a[12];
  wire sel_tia  = ~a[12] & ~a[7];                                       // MOCK:sel_tia
  wire riot_cs1 = a[7];                                                 // MOCK:riot_cs1
  wire riot_cs2_n = a[12];                                              // MOCK:riot_cs2
  wire riot_rs_n = a[9];                                                // MOCK:riot_rs
  wire [7:0] riot_d; wire riot_oe;
  m6532 riot (.clk(clk), .ce(ce), .res_n(~rst), .cs1(riot_cs1), .cs2_n(riot_cs2_n), .rs_n(riot_rs_n), .rw(rw_w), .a(a[6:0]),
              .d_in(dout), .d_out(riot_d), .d_oe(riot_oe), .pa_in(swcha_in), .pa_out(), .pa_ddr(), .pb_in(swchb_in),
              .pb_out(), .pb_ddr(), .irq_n());                           // MOCK:riot_pa
  // TIA stand-in
  wire [3:0] ra = a[3:0];
  wire [7:0] tia_m = (ra <= 4'd7) ? 8'hC0 : (ra <= 4'd13) ? 8'h80 : 8'h00;   // MOCK:tia_mask
  wire [7:0] tia_v = (ra >= 4'd8 && ra <= 4'd13) ? {inpt[ra - 4'd8], 7'd0} : 8'h00; // MOCK:inpt_map
  assign rbus = sel_cart ? cart_d : sel_tia ? ((res & ~tia_m) | (tia_v & tia_m)) : riot_oe ? riot_d : res;  // MOCK:rbus
  reg [7:0] colubk; reg [8:0] tick; reg [3:0] v0, v1; reg tg;   // MOCK: AUDV0/1 latched, level toggles every 228 ticks
  always @(posedge clk) begin
    if (rst) begin colubk <= 0; tick <= 0; v0 <= 0; v1 <= 0; tg <= 0; end
    else begin
      tick <= (tick == 9'd455) ? 9'd0 : tick + 9'd1;
      if (tick == 9'd227 || tick == 9'd455) tg <= ~tg;
      if (ce && sel_tia && !rw_w && a[5:0] == 6'h09) colubk <= dout;
      if (ce && sel_tia && !rw_w && a[5:0] == 6'h19) v0 <= dout[3:0];
      if (ce && sel_tia && !rw_w && a[5:0] == 6'h1A) v1 <= dout[3:0];
    end
    syn <= 0; aud0 <= tg ? v0 : 4'h0; aud1 <= tg ? v1 : 4'h0;
    blk <= (tick < 9'd136);
    {col, lum} <= (tick < 9'd136) ? 7'd0 : {colubk[7:4], colubk[3:1]};
  end
endmodule
