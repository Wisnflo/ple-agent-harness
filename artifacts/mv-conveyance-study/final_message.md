The deliverable is complete and verified on disk.

**`output/submission.zip`** (73,458 B) contains `conveyance_study.xlsx` and `conveyance_study_report.md` at the root.

**Workbook** — all 11 template sheets with the template headers, one record per row:
- **Items** (7), **Segments** (47), **Structures** (25), **Pulls** (26), **Alternatives** (34 = 6 items × 5 site types + C05 × 4 interior types), **Takeoff** (733 priced lines), **LaborRates** (9, `loaded_rate_usd` as formula), **EquipmentRates** (10), **Markups** (9 parameters), **Register** (55 requirements), **Findings** (12 Government-furnished-document defects).
- 383 live formulas (`direct_cost_usd` → `cost_per_lf_usd` referencing own cells and the **Markups** values; `R`/`Leg` arithmetic only), zero `#REF!`/`#DIV/0!`/`#N/A` cells, no cached values required.

**Recommendations** (lowest total project cost among permitted types):

| Item | Type | Cable / conductor | Sets | Ampacity/set | Length ft | Total project cost | USD/LF |
|---|---|---|---|---|---|---|---|
| C01 | CEDB | 500 kcmil | 2 | 332 A | 848 | $330,431 | 389.61 |
| C02 | CEDB | 500 kcmil | 2 | 332 A | 1,144 | $433,360 | 378.76 |
| C03 | CEDB | 350 kcmil | 1 | 410 A | 515 | $106,446 | 206.51 |
| C04 | CEDB | 250 kcmil | 1 | 330 A | 1,320 | $338,384 | 256.35 |
| C05 | RMC | 500 kcmil | 1 | 245 A | 414 | $117,943 | 284.89 |
| C06 | OH | ACSR 1/0 | 1 | 196 A | 1,962 | $194,055 | 98.89 |
| C07 | CEDB | 250 kcmil | 1 | 330 A | 680 | $202,984 | 298.51 |

Total $1,723,604; bond applied to the seven-design sum S = $1,504,880 (premium $18,590, 1.2353 %); escalation 1.019388; contingency 5 %; SIOH 5.7 %; ACF 1.00; WD CA20260022 Mod 5.

**Verified checks run:** take-off ↔ Alternatives component sums reconcile (differences ≤ $0.01 rounding); exactly one `Y` in `recommended` per item; segment polylines contiguous end-to-end and summing to the stated route lengths; pull lengths summing to the route lengths; structure coordinates on the routes; admissibility clauses cited per type/item; HDD subcontract priced at the $14,000 per-bore minimum (bores 50–60 LF); reinforced encasement saw-cut/asphalt taken off for the 100 LF of C04 in the CUP-1 service yard at 24 in cover; jamb ratio, fill, tension and sidewall values reported for every pull.