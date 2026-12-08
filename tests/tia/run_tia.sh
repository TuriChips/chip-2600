#!/usr/bin/env bash
# TIA tests T1-T3 (htime), T1-T5, T6, T7, T8, read map (spec 4.1, 5, 6.1, 6.4, 6.5, 6.6, 6.7, 6.8) on rtl/datapath/tia_poly6.v, tia_objdec.v, tia_pf.v and rtl/control/tia_hdec.v, tia_regs.v, tia_cx.v, tia_inpt.v, tia_rd.v.
# Usage: tests/tia/run_tia.sh   (Icarus). Log: logs/tia-tb-rtl.log. Exit 1 on any failure.
set -u
cd "$(git rev-parse --show-toplevel)"; mkdir -p build logs; rc=0; L=logs/tia-tb-rtl.log; : > "$L"
run() { # name tb sources...
  n=$1; tb=$2; shift 2
  iverilog -g2012 -o build/$n.vvp "$tb" "$@" >>"$L" 2>&1 || { echo "$n: COMPILE FAIL" | tee -a "$L"; rc=1; return; }
  out=$(vvp -n build/$n.vvp ${AUDIO_ONLY:+$( [ $n = audio ] && echo +only=$AUDIO_ONLY )}); echo "== $n"; echo "$out" | grep -vE 'finish' >>"$L"
  echo "$n: $(echo "$out" | grep -E '^(PASS|FAIL:)')" | tee -a "$L"; echo "$out" | grep -q '^PASS' || rc=1; }
run poly tb/tia/tb_poly.sv rtl/datapath/tia_poly6.v rtl/datapath/tia_objdec.v rtl/control/tia_hdec.v
run regs tb/tia/tb_regs.sv rtl/control/tia_regs.v
run cx tb/tia/tb_cx.sv rtl/control/tia_cx.v rtl/control/tia_inpt.v rtl/control/tia_rd.v
run pf tb/tia/tb_pf.sv rtl/datapath/tia_pf.v
if [ -f rtl/datapath/tia_pgfx.v ]; then run pgfx tb/tia/tb_pgfx.sv rtl/datapath/tia_pgfx.v rtl/control/tia_regs.v; else echo "pgfx: SKIPPED (rtl/datapath/tia_pgfx.v not merged, chip-2600#37)" | tee -a "$L"; fi
if [ -f rtl/datapath/tia_mbgfx.v ]; then run mbgfx tb/tia/tb_mbgfx.sv rtl/datapath/tia_mbgfx.v; else echo "mbgfx: SKIPPED (rtl/datapath/tia_mbgfx.v not merged, chip-2600#51)" | tee -a "$L"; fi
if [ -f rtl/control/tia_prio.v ]; then run prio tb/tia/tb_prio.sv rtl/control/tia_prio.v; else echo "prio: SKIPPED (rtl/control/tia_prio.v not merged, chip-2600#61)" | tee -a "$L"; fi
if [ -f rtl/datapath/tia_objpos.v ]; then run objpos tb/tia/tb_objpos.sv rtl/datapath/tia_objpos.v rtl/datapath/tia_poly6.v rtl/datapath/tia_objdec.v; else echo "objpos: SKIPPED (rtl/datapath/tia_objpos.v not merged)" | tee -a "$L"; fi
if [ -f rtl/datapath/tia_hmove.v ]; then run hmove tb/tia/tb_hmove.sv rtl/datapath/tia_hmove.v; else echo "hmove: SKIPPED (rtl/datapath/tia_hmove.v not merged, chip-2600#94)" | tee -a "$L"; fi
if [ -f rtl/control/tia_htime.v ]; then run htime tb/tia/tb_htime.sv rtl/control/tia_htime.v rtl/control/tia_hdec.v rtl/datapath/tia_poly6.v; else echo "htime: SKIPPED (rtl/control/tia_htime.v not merged, chip-2600#93)" | tee -a "$L"; fi
# T10 audio: about 5.5 minutes (Icarus), so run the whole script through `heavy`. Sections: AUDIO_ONLY=ACE etc. (A modes, B AUDF change, C writes in pulses, D AUDV, E RSYNC, F rst).
if [ -f rtl/datapath/tia_audio_ch.v ]; then run audio tb/tia/tb_audio.sv rtl/datapath/tia_audio_ch.v; else echo "audio: SKIPPED (rtl/datapath/tia_audio_ch.v not merged, chip-2600#109)" | tee -a "$L"; fi
# T11 top level (spec 4.3) and T6 visible-region pulses (6.5): whole `tia` top, about 35 s. Fails until the object blocks (#126) are wired into the top.
# rtl/files.f also lists a2600 (rtl/top.v) and m6532; tb_top is the tia top only, so -s tb_top and leave those two out.
run top tb/tia/tb_top.sv $(grep -v '^#' rtl/files.f | grep -v -e m6532 -e '^rtl/top.v$')
# Directed whole-TIA scenes (rtl `tia` vs ref/tia.py), step-out copy enable of NUSIZ (spec 6.5 Start #342): #472 lone HBLANK pulse, #494 visible RESM0 + HMOVE pulse train (seed 17, #491). Seconds each.
for d in 472 494; do
  python3 -I tests/tia/directed_$d.py . > logs/tia-directed-$d.log 2>&1 && echo "directed_$d: PASS" | tee -a "$L" || { echo "directed_$d: FAIL (logs/tia-directed-$d.log)" | tee -a "$L"; rc=1; }
done
[ $rc -eq 0 ] && echo "tia: ALL PASS" | tee -a "$L" || echo "tia: FAILURES" | tee -a "$L"
exit $rc
