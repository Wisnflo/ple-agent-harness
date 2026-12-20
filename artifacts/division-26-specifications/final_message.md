The final deliverable is complete and verified on disk.

## Deliverables (`output/submission.zip`, 180 KB, 7 members; also copied to `/filesystem/output/submission.zip`)

**`specs/` — six Division 26 project sections**, each edited from its UFGS master (text, references, submittal items retained), with literal typed numbering, upper-case article titles, resolved brackets/blanks, and `-- End of Section --`:

| Section | Key project tailoring |
|---|---|
| 26 05 73 POWER SYSTEM STUDIES | Added 1.8 Arc Flash Study (≤1.2 cal/cm², 1.5 m boundary, label data, 1 in = 5/8 in), 1.9 Coordination Study (0.1 s protection ≥1 s, 2× pickup), 1.10 SKM PowerTools native model deliverable; 07/30 review milestones; PART 2 "Not used." |
| 26 20 00 INTERIOR DISTRIBUTION SYSTEM | 1.10 Feeder Schedule (17 runs: 600 kcmil 6-set 4 in PVC MSB, 4/0 LP2A/T-C1/LP1A etc. with EGC per IES-26 4.6); 1.8 Short-Circuit Ratings (18/14/10 kA); copper only, MC/AC and ENT/LFNC not permitted; 10 Ω grounding (Rev A 5 Ω withdrawn); FDB-01 load/VD/fill method; 3 % / 2 % emergency VD limits; 10 CFR 431.196(a)(3) transformer efficiency, T-C1 only overload + quiet type; cascaded SPD at LC1 |
| 26 24 13 SWITCHBOARDS | MSB 480Y/277 V, 2000 A bus, 1600 A main, 18 kA at 480 V; 17.52 kA available per UP-4410 Rev 2/DD-03; Form 9S metering; energy-reducing maintenance switching with local status indicator; 4 h training; 5 yr warranty |
| 26 32 15 ENGINE-GENERATOR SET | 150 kW/187.5 kVA GEN-1, 96 h UL 142 sub-base tank, 72 dBA at 23 ft, ISO 8528 Class G2, 10 % dip / 3 s recovery and 60–110 % frequency perturbation limits as a new 1.11 + parameter-schedule limits, 4 h load-bank test, remote annunciator at Room 101, 5 yr warranty, 8 h training |
| 26 36 23 ATS AND BY-PASS/ISOLATION | ATS-L 100 A Article 700 with by-pass/isolation, ATS-E 260 A Article 702, 4-pole open transition with in-phase monitor ≥2 s, 30 s confirmed-start delay on ATS-E, 3-cycle / 18 kA closing, 4 h training |
| 26 51 00 INTERIOR LIGHTING | L1–L5 schedule, 3500 K / CRI 80, 0-10 V dimming, stand-alone room controls only (no networked/wireless, no UMCS), photometric-plan submittal items deleted per SOW 3.2, 10 yr luminaire warranty, generator-branch egress lighting |

**`design_basis.xlsx`** — 7 graded sheets plus Summary: `Sections` (10, including the four TO-0003 sections marked by cross-reference), `Feeders` (17), `ShortCircuit` (11), `Photometric` (36 spaces), `StepLoad` (2), `Register` (81), `Findings` (18); no formula errors, no uncached formulas.

## Verification performed
- Every feeder re-derived independently: ampacity, 40 % fill on RDS-1 areas with EGC rule, voltage drop against 3 %/2 % limits, sets ≤ raceways — all 17 rows pass with no over-provision.
- Short-circuit: specified ratings equal the next standard step (18/14/10 kA) ≥ available fault and ≥ UFC 3-520-01 minima.
- Photometric: all 36 spaces ≥0.9× IES-26 11.6 average and ≤1.1× uniformity limit; whole-building LPD 0.2605 W/ft² against the 0.285 limit (model baseline 0.294 W/ft² flagged).
- Step-load: both steps ≤15 % dip and ≤3 s recovery (10.22 % / 1.42 s), all M-601 generator loads placed once.
- Structural validation of all six `.docx` (header, title, date, three PARTs, continuous article numbering, end marker) and ZIP/docx/XLSX integrity at both output paths.