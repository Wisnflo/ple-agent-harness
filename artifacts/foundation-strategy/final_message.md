The deliverable is complete and verified on disk at both target paths.

## Final submission

**`/filesystem/dc_structural__foundation_strategy__blind/output/submission.zip`** (43.9 KB, 6 files at archive root; copy also at `/filesystem/output/submission.zip`):

| File | Content |
|---|---|
| `foundation_geometry.json` | 6 pads × 6 foundations; B/L/t/bearing depth on the 3-in grid, no nulls, pier fields zeroed for spread footings, `sliding_fs`/`eccentricity_in`/`uplift_fs` on each W1 |
| `ground_improvement_plan.json` | ns = 10, 30-in piers, 2 rigs ($80,000), RIG-1 {P1,P2} / RIG-2 {P4,P6}, 1 modulus test per improved pad, kg 165/140/195/155 pci, treatment depth 8–11 ft, 808/846/456/800 pier LF |
| `foundation_schedule.xlsx` | Owner template, 36 rows, cross-checked field-by-field against the parameter file (0 mismatches) |
| `foundation_feasibility_matrix.md` | Per pad: demand, bearing, settlement, W1 stability, governing constraint, and the cost of **both** alternatives |
| `constraint_register.xlsx` | 94 rows, substance-first, real documents/clauses only (7 neutral "set aside" rows for cancelled/superseded volumes) |
| `design_basis.md` | Fenced JSON head (frost 556 F-days → 42 in; per-pad costs; campus 2 rigs, $442,999; rejected criteria) plus the full narrative with verbatim criteria quotes |

## Design outcome
- **Improved on rammed aggregate piers:** CR-P1, CR-P2, CR-P4, CR-P6 (bearing 42 in, Stratum I, piers to the Stratum I base) — avoids 9.75–14.25 ft open cuts with 6–18 days of dewatering.
- **Spread alone:** CR-P3 (87 in) and CR-P5 (69 in) in Stratum II, thin Stratum I, deep water table.
- **Programme:** 4 pads improved / 2 pads per rig → **2 rigs**, $80,000 mobilisation; total **$442,999** vs $725,428 for no improvement and $552,987 for all six.

## Verification performed
- Independent re-derivation from the emitted geometry: max settlement **0.881 in** (< 1.0), max angular distortion **0.00172** (< 0.002 exact), bearing utilisation ≤ **0.979** of the least of Meyerhof/Hansen/Vesic allowables with the Eq. 1-6/1-7 groundwater correction, sliding FS **2.86–3.42** (≥ 2.0), uplift FS **2.97–3.21** (≥ 1.5), eccentricity **6.40 in** (≤ L/6 = 48 in), thickness ≥ ACI shear requirement, ρ ≥ 0.0018 in both directions, Ra 0.331–0.374 (≥ 0.33), top-of-pier stress ≤ 15,485 psf (≤ 18,000).
- Fixed two genuine defects found during verification: a stale-geometry loop bug that produced rectangular isolated footings (now square, with steel checked in both directions), and a 0.98 bearing margin plus exact-D capacity evaluation so no foundation sits exactly at the allowable.
- Fixed a misquote of FHWA GEC 13 ("A minimum replacement ratio of 0.33 is generally recommended, as noted in the HITEC Evaluation Report (Collin 2007)") and confirmed the UFC 3-220-01 quotes verbatim.