// TIA audio, both channels (spec 6.10). Owner: Ada. See tia_audio_ch.v for the channel model and timing.
`default_nettype none
module tia_audio (
    input  wire       clk,
    input  wire       rst,
    input  wire       aphi1,
    input  wire       aphi2,
    input  wire [3:0] audc0,
    input  wire [3:0] audc1,
    input  wire [4:0] audf0,
    input  wire [4:0] audf1,
    input  wire [3:0] audv0,
    input  wire [3:0] audv1,
    output wire [3:0] aud0,
    output wire [3:0] aud1,
    output wire [4:0] dbg_n0, dbg_n1,
    output wire [3:0] dbg_s0, dbg_s1,
    output wire [4:0] dbg_v0, dbg_v1
);
    tia_audio_ch ch0 (.clk(clk), .rst(rst), .aphi1(aphi1), .aphi2(aphi2), .audc(audc0), .audf(audf0), .audv(audv0),
                      .aud(aud0), .dbg_n(dbg_n0), .dbg_s(dbg_s0), .dbg_v(dbg_v0));
    tia_audio_ch ch1 (.clk(clk), .rst(rst), .aphi1(aphi1), .aphi2(aphi2), .audc(audc1), .audf(audf1), .audv(audv1),
                      .aud(aud1), .dbg_n(dbg_n1), .dbg_s(dbg_s1), .dbg_v(dbg_v1));
endmodule
`default_nettype wire
