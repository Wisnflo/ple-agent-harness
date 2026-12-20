The deliverable is complete and verified at both output paths. Final summary:

## What I did

**1. Read the contract documents** — `task.md`, `criteria/takeoff_criteria_manual.md` (E-01…E-22 + conventions C1–C8), `E-002` device & mounting schedule, `ADD-02`, OPR, the four spec sections, the device catalogue and the 2026Q2 price list, plus the legend/keynote/title-block/revision blocks read visually off the sheets.

**2. Built an automated symbol census** (no labels exist on the plans): extracted the 17 legend glyph bitmaps from `E-001` (R1–R8, J1, P1, F1–F6, D1) and template-matched them against all eight device sheets (E-201…E-204, E-211, E-231…E-233) at native 6800×4400 resolution using coverage × background-purity scoring plus connected-blob classification, then visually spot-checked classes.

**3. Applied the conventions**
- Screened (light-tone) symbols beyond match lines rejected as reference-only; only dark scheduled symbols counted.
- Keyed notes added from a census of geometry: 46 structural column bays × 2 walls = 92 F1 (keynote <1>), 2 exit doors = 2 F1 (<4>), 16 CRAH units = 16 R5 (<2>), 6 PDUs = 6 R7 (<3>).
- ADD-02 (2026-08-07) postdates every sheet's rev 2 (2026-07-27) → governs: 2 R1 deleted, 2 R2 added in grid bay A1 (E-201).
- One un-legend symbol (square-with-cross, E-201, south wall near the entry-vestibule shaft) carries **no** quantity and is listed as unresolved.
- R8 = F5 = F6 = 0 (legend entries with no instance anywhere).

**4. Assemblies, pricing, purchase rules** — one assembly per (type mark, condition) from the intersection of the spec and the catalogue; DAMP receptacles use the wet-location GFCI and the absent while-in-use hood is stated but not priced; required quantities priced at the band they earn; purchase rows = ceil(1.05 × required / carton) × carton; basket = sum of attribution rows ($36,048.77).

## Verification performed
- `locations.csv` totals == `takeoff.csv` for all 17 type marks (278 devices).
- Every (type mark, condition) pair in `locations.csv` matches the BOM attribution rows.
- Every purchase quantity ≥ required + 5 % and an exact multiple of its carton quantity (14/14 items).
- No formula errors/empty rows; ZIP integrity checked; identical archive at `final_batch4__…/output/submission.zip` and `/filesystem/output/submission.zip`.

**Known judgment calls recorded in `basis.md`:** the structural-column-bay census for keynote <1> (46 bays/wall) and the grid-bay naming convention used in `locations.csv`.