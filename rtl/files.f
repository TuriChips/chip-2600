# RTL file list for TOP, paths relative to the repo root. Used by `make lint`.
# Tops (spec §2): m6532 (RIOT), tia, a2600 (whole machine). Select with: make lint TOP=<name>
# Only files that exist and belong to TOP are listed; add the others as their PRs land.
# The 6507 core (rtl/cpu/, chip-2600#2) joins when it is merged, for TOP=a2600.
rtl/datapath/m6532.v
rtl/datapath/tia_pgfx.v
rtl/datapath/tia_mbgfx.v
rtl/datapath/tia_poly6.v
rtl/datapath/tia_audio_ch.v
rtl/datapath/tia_audio.v
rtl/datapath/tia_objdec.v
rtl/datapath/tia_objpos.v
rtl/control/tia_prio.v
rtl/control/tia_hdec.v
rtl/control/tia_htime.v
rtl/datapath/tia_hmove.v
rtl/control/tia_regs.v
rtl/datapath/tia_pf.v
rtl/datapath/tia_pfsamp.v
rtl/control/tia_cx.v
rtl/control/tia_inpt.v
rtl/control/tia_rd.v
rtl/control/tia.v
rtl/cpu/m6502_decode.v
rtl/cpu/m6502_plan.v
rtl/cpu/m6502_timing.v
rtl/cpu/m6502_alu.v
rtl/cpu/m6502_regs.v
rtl/cpu/m6502_control.v
rtl/cpu/m6502.v
rtl/top.v
