The package is complete and verified on disk at both required paths.

## Deliverable: `output/submission.zip` (5 files, no enclosing folder)

| file | content |
|---|---|
| `design_record.json` | sfrs `intermediate_precast`, LRFD, all template keys populated (12 design cases, 12 zones, 20 collector lines, 4 wall lines, as-built piers, conflicts, and every reported quantity) |
| `diaphragm_plan.dxf` | E-W and N-S roof plans in feet on all 7 required layers + `OPENING`/`NOTE`; w_px, per-zone design unit shear and pattern, wall-line F_x, chord/collector runs with axial forces, grid, revision block, LRFD statement |
| `seismic_calculations.xlsx` | `WEIGHTS`, `BASE_SHEAR`, `DIAPHRAGM_FORCES`, `WALL_FORCES` (all 12 cases), `PARAPET_ANCHORAGE`, `CHORD_FORCES` — zero formula errors |
| `constraint_register.xlsx` | 59 cited requirement rows (document / clause / value / items bound / hard-soft), all 34-family topics covered |
| `design_basis.md` | 10 sections: basis, SFRS selection + cost argument, all document conflicts and the reading taken, analysis, forces, anchorage, governing check per wall line, cost vs budget, rejected alternatives, erection stage |

## Engineering content
- **Seismic**: Site D, RC III, SDC D, SDS 0.44 g / SD1 0.24 g (ASCE 7-22 RC III product), Ie 1.25, **R = 4, Ω₀ = 2.0 (reduced from 2.5 for the flexible diaphragm), Cd = 4**, intermediate precast shear walls (UFC 3-301-01 Table 3-1 item A6, hₙ 31 ft ≤ 40 ft limit) — the cheapest system permitted in SDC D. Ta 0.263 s, Cs 0.1375, W 2,270.5 kip (net 39,200 sf roof DL + 45 kip RTUs + 1,716 plf wall lever action), V 312.2 kip.
- **Analysis** follows DAP-2 Rev 1: Stage A jointed panel segments (reproduces the published VP-1 verification exactly: k_seg 1279.4 kip/in, joint shears 0.2630/0.2527, base moment 88.91 kip-in/kip, 769.2 unconnected), Stage B 24×18 membrane FE on the 10 ft grid with G′ by zone, envelope of flexible/rigid/semi-rigid, 5 % accidental torsion, Ax, 100/30 combinations, future mass and truncated erection stage with the 0.5 ERC-07 load.
- **Design**: zone patterns P2–P5 chosen for ≥ 10 % margin (max v_u 999 plf in Z1), deflection 3.61 in ≤ 4.0 in, one JC1 per joint, BA2 base anchors, WA1 wall anchors at 4 ft. **Installed cost $365,014 vs $395,000 budget (92.4 %).**