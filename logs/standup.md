
## 2026-12-01 Ada
- Passed: private cosim (not evidence) tia_audio_ch vs docs/2600/audio_sim.py Channel, 16 AUDC x AUDF 0/1/5/31 x 40 lines: 0 differences; verilator -Wall lint clean.
- In progress: waiting on review of tia_audio (#109).
- Blocked: nothing
- Zura: tia top (#116): `make lint TOP=tia` clean; open wiring points in #120. In progress: wait for review.
- Zura: #125 tia top/tia_regs to spec 4.3 (CS levels, strobe levels, C4 data, pf C6); object ports (item 4) wait on #126. Passed: logs/zura-125.log. In progress: review. Blocked: item 4 on Ada #126.
