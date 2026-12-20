## Delivered: `output/submission.zip` (written to both candidate paths)

**1. `lateral_schedule.xlsx`** — 9 worksheets, headings exactly as specified, no blank/placeholder cells:
| sheet | rows | content |
|---|---|---|
| DeckZones | 12 | 4 catalogue deck types (D22-36/4-2, D20-36/7-4, D16-36/9-4, D16-36/9-5) over 39,600 sf; G′ with the 1.15 ×4 ft-span factor in Z22 only; capacity = nominal/ω_d 2.35 |
| ChordSchedule | 12 | PL3x3/8 on C-S/N1/N2/E/E2/W, K-N2/E2, O-S/N/W/E — 1,300 ft |
| Piers | 73 | every as-built leg, k = 1/(h³/3EcI + 1.2h/GA), embeds, tie-down |
| ShearWalls / Diaphragm / Chords / Drift | 72 / 216 / 144 / 24 | 12 scenarios × 6 wall lines × (1 / 3 stations / 12 lines / 2 axes) |
| Convergence | 3 | L1/L2/L3, L2→L3 reaction change **0.20 %** (limit 5 %) |
| Cost | 15 | installed cost **$240,013** (cap $310,000) |

**2. `diaphragm_plan.dxf`** — TRANSVERSE and LONGITUDINAL plans on the building grid in feet, on all seven required layers (S-DIAP-SHEAR, -ZONE, S-WALL-REAC, S-CHRD, S-COLL, S-ANNO-TEXT, S-GRID), reaction labels and "loads shown are ASD" on the face of the drawing (19 ASD callouts).

**3. `constraint_register.xlsx`** — 147 rows, every cited clause machine-verified to appear in the cited document; no superseded revision or the Hall B study cited; ≤ 8 numbers per row.

**4. `calculations.pdf`** — 6 portrait 8½×11 pages: design basis, wind pressures, parapet/screen-wall transfer, DIAPH-MT model with VE-1 check and mesh convergence, reactions, unit shears, chord forces, drift, pier/base/tie-down, embeds and cost.

**5. `design_basis.md`** — the two required tables (Kzt, Ke, q_h_psf, screen_wall_top_ft, asbuilt_opening_panel, asd_combination, omega_d, analysis_method, mesh_level; governing scenario per wall line) plus eleven conflicts resolved in prose (V/RC, Kzt, 36 ft screen wall, S14 field-cut opening, deck span, zone Z43, superseded/foreign documents, VE-1 chord-force recovery, deflection criterion, internal pressure).

**Checks run:** units and load combination (all ASD, 0.6W); zero formula errors or uncached formulas; panel take-off reconciles to the 840 ft perimeter; zone areas to 39,600 sf; chord lengths to 1,300 ft; cost rows sum to the sheet total; every zone, pier, chord and deflection check passes with ≥ 5 % margin to the MUL 10 % to the criteria limits.