#!/bin/sh
# tia_audio random runs (chip-2600#111): model self-check, RTL in 3 modes, planted-bug mutants.  Log: logs/tia-audio-random.log
cd "$(dirname "$0")/../.." || exit 1
{
echo "# python3 ref/tia_audio.py  (SPG p.43 closure of the model, 16 codes x 512 start states)"; python3 ref/tia_audio.py || echo "SELF-CHECK FAIL"
for m in htime2 htime1 free; do
  echo "# --dut rtl --mode $m"; python3 tests/random/run_tia_audio.py --dut rtl --mode $m --seeds 60 --ticks 20000
done
for mu in noninv_chain qclk_g2_1 audc_complement a1_first_tick reload z_ignored aud_registered; do
  for m in htime2 htime1 free; do echo "# mutant $mu / $m (must differ)"; python3 tests/random/run_tia_audio.py --dut mutant:$mu --mode $m --seeds 20 --ticks 20000 | tail -1 | cut -c1-260; done
done
} > logs/tia-audio-random.log 2>&1
