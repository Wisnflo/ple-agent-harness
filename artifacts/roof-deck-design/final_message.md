The deliverable is complete and verified on disk at both required paths.

## Deliverable — `output/submission.zip` (32.3 kB, 4 members)

**1. `deck_design.xlsx`** — 6 sheets, headers exactly as specified:
| Sheet | Content |
|---|---|
| Zones | 14 rectangles in 3 zones, 2 gages, 3 attachment patterns (limits 14/3/2) |
| DesignBasis | all 17 keys: `PG_PSF 63`, `CE 0.90`, `CT 1.0`, `IS 1.10`, `PF_PSF 43.66`, `GAMMA_PCF 22.19`, `LR_PSF 20`, `QH_PSF 29.93`, `A_ZONE_FT 12.8`, `SDS 0.44`, `IE 1.25`, `R 3.25`, `W_SEISMIC_PSF 26.73`, `FPX_KIP 195.4`, `WIND_X 118`, `WIND_Y 152`, `DIAPHRAGM_CLASS semi-rigid` |
| Drifts | MEP-PH-1 W 104.3 psf (41.2–60), SCR-N S 89.5 (147.5–163.7), PARAPET N 34.0 (167.1–179.3), RTU-1 E 98.2 (36.0–53.7) |
| CalcSummary | Z1 18ga 36/9 SCREW-10 ×4 (S04 gov.), Z2 18ga 36/7 ×3 (S02), Z3 20ga 36/7 ×4 (S04) — all demands ≤ capacities (shear 919/1039, 590/743, 694/713 plf; gravity 161/177, 161/177, 127/130 psf; uplift 101/126, 32/99, 74/76 psf) |
| Diaphragm | S05–S08, S10 (wind/seismic ± x,y + overstrength collectors): max shear 919 plf, max deflection 1.588 in (< 1.60), chord 28.9 kip (< 38), collector 57.8 kip amplified (< 58), semi-rigid |
| BOM | 25,488 sf 18 ga + 16,704 sf 20 ga, 18,408 support fasteners, 8,960 sidelap connectors; installed cost **$226,082** |

**2. `roof_deck_plan.dxf`** — feet, grid 1-A origin: 14 closed LWPOLYLINEs on `S-DECK-ZONE`, 3 zone TEXT labels on `S-DECK-TEXT`, 48 framing lines on `S-FRAMING`, 3 opening polylines on `S-OPENING` (rendered and visually checked).

**3. `constraint_register.xlsx`** — 91 rows, one document + one clause per row, no row exceeding 7 numbers, citing EOR-DC-RD-01 Rev 2, LAT-2026-003 Rev 1, the NORDECK B-36 2026 Design Manual, UFC 3-301-01 (Table E-1 item 51, ¶3-4.1) and 29 CFR 1926.754(e)(3) only (no superseded revisions).

**4. `design_basis.md`** — document precedence (model governs over 2-D drawings; SCR-N/E relocated), snow/drift basis, seismic weight including 20 % snow (pf > 30 psf), the in-plane model and G′-dependent semi-rigid classification, and the zoning rationale.

## Verification performed
- Zip integrity, xlsx reload from inside the zip, exact sheet/header strings, no `#REF!`/`#DIV/0!` cells.
- Zone rectangles tile the 240×180 roof with zero overlap and full coverage of all 1,172 deck cells (openings remove the 28 cells they touch).
- Capacities re-derived from the catalogue basis (`Sn`, `G′`, pull-over, allowable loads) and confirmed in `build/deck_design.xlsx`; uplift, shear, gravity and deflection margins all positive under the strictest interpretation; load-path regularising springs carry < 0.7 % of the applied work (limit 2 %).
- Cost/frontier scan over 72 gage–pattern combinations confirmed the chosen zoning gives the best achievable constraint margin (r = 0.996) at the lowest cost among fully compliant options.