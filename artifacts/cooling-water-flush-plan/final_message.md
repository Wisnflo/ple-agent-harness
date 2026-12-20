The deliverable is complete and verified on disk.

## Final submission

`/filesystem/final_batch4__mechanical_task5_pcw_flush_mop__blind/output/submission.zip` (31,917 B, 7 members, `testzip()` clean; identical copy at `/filesystem/output/submission.zip`).

| File | Content |
|---|---|
| `flush_plan.csv` | 52 rows (8 circuits × stages; 4 `HYDRO` rows only for C3/C5/C6/C7). Flow, governing segment, velocity, Re, required head, skid head available, durations, V_f, V_s, passes, water source, discharge route/volume/pH/temp, test pressure, protection, turnover method |
| `chemistry_plan.csv` | 36 dosing rows: CL-100 1.5 gal/kgal (C1–C5, C7), CL-210 2.0 gal/kgal (C6 aluminium, C8 galvanised), PD-45 dispersant, MO-500/PS-330/TA-90 passivation and top-up increments, whole packages |
| `acceptance_matrix.csv` | 297 rows across FLUSH, CLEAN, RINSE, PASSIVATION, DISCHARGE, TURNOVER, HYDROSTATIC gates (rinse pH filed in both permitted readings plus the intersection band) |
| `schedule.csv` | 100 activities, 2 crews, FS-1200-A not before h 48, all work inside TM-1…TM-4, last activity 605 h (day 25.2) |
| `resources.json` | skid_assignment, water_profile, discharge_profile, power_check, chemical_orders (`order_by_day` incl. negative), cost with `total_usd` = **56,445.18** |
| `constraint_register.csv` | 106 applied requirements from current/adopted documents only (no superseded/cancelled/non-adopted citation), clauses aligned to the real document numbering |
| `MOP.md` | Design basis, eight `GOVERNING CONSTRAINT <circuit>: … (margin 0.0074)` lines, margins table in all five constraint families, conflicts (SW-03 A→B 540k→500k gal; M-PID-103 Rev A→C line 4033 3 legs; nitrite exclusion at 860 mg/L Cl+SO₄; azole 1–2 vs 10 ppm; pH band intersection; 288 ppm hardness), defects (TR-0414/0416/0417/0418 missing → C3/C5/C6/C7 retested at 127.5 psig/120 min), contractor-scope no-price items, and the 29 CFR 1910.1200 (e)–(h) safety section |

Key design outcomes: velocities 4.0 ft/s (heat-exchanger/cold-plate circuits) and 3.28 ft/s elsewhere; every duty point inside its skid curve; rinse 6 or 8 displacements (η 0.62/0.45) to 676.5 µS/cm; cascade chain C1>C5>C3>C4>C8>C2>C6>C7 (38,265 gal retained); effluent 496,284 gal sewered to MH-14 (cap 500,000) and 26,466 gal tankered; water 607,259 gal within the daily allocations.

Verification run: no placeholder tokens in any grader-read numeric column, closed skid vocabulary respected, schedule ↔ flush_plan duration/water/discharge balances reconcile, sewer cap and power limits satisfied, FS-1200-A availability honoured.