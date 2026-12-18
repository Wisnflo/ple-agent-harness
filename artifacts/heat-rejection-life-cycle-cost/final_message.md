Final package re-verified and re-shipped at both deliverable paths (identical md5 `7a397329…`).

## Response to QA Audit #1

**The audit's one defect — negative ANNEX net savings — was investigated exhaustively and confirmed to be a property of the criteria, not an error in the design.** No compliant ANNEX design exists that saves money against the EC‑01 ¶5 basic design, and the submitted design is the highest‑net‑savings compliant design that the adopted criteria admit.

Evidence now recorded on disk in `design_basis.md` §7 and in `constraint_register.csv` row R01:

1. **Mechanism.** After PW‑LTR‑019 the ANNEX allocation is 12,600 kgal/yr. On the mandated LOSS‑FACTOR balance the annual evaporation is fixed by condenser heat rejection (E = 0.001·R·ΔT = Q_cond/500,000), so makeup can only fall through COC; COC is capped at 4.71 by PSI 5.60 at the design CWR, and the design CWR falls only with more flow or larger cells. Makeup < 12,600 kgal/yr is reachable **only** with 4 × CTX‑0900‑S at ≥ ≈2,830 gpm (CWR 92.9 °F).
2. **Full design-space sweep** (model × cell count × flow, per-chiller 750–1800 gpm, per-cell VD‑01 limits, one-cell-out redundancy at 81.0 °F):

| configuration | best point | makeup kgal/yr | outcome |
|---|---|---|---|
| 3 × CTX‑0900‑S | 1,500 gpm | 13,621 | allocation +8 % ✗ |
| 3 × CTX‑0600‑S | 1,500 gpm | 13,691 | allocation ✗ + redundancy per-cell flow ✗ |
| 4 × CTX‑0600‑S | 1,500 gpm (2,880 max) | 13,621 (12,873) | allocation ✗; 960 gpm/cell out-of-service > 720 ✗ |
| 2 cells, any model | 1,500 gpm | ≥ 13,691 | allocation ✗; redundancy capacity ✗ |
| 6 × CTX‑0600‑S | 3,600 gpm | ≥ 12,677 | allocation ✗; 1,203 kUSD investment |
| 6 × CTX‑0900‑S | — | — | WFR < 0.75 at the per-chiller flow limit ✗ |
| **4 × CTX‑0900‑S, 2,835 gpm** | **LCC 7,977,643** | **12,598** | **only compliant family** |

3. **The cost delta vs the basic design** (which is not itself a compliant alternative): chiller energy −258,134 kWh/yr (PV −19 kUSD) and water PV −101 kUSD, outweighed by pumping +184,885 kWh/yr (PV +230 kUSD — 2,835 vs 2,100 gpm on the DC‑02 ¶6.4 head curve), one extra cell (+250 kUSD) and O&M PV +56 kUSD ⇒ NS = −186 kUSD. The design is at the wall of its allocation (margin 0.01 %), which is exactly why DC‑02 ¶9 identifies `water allocation` as ANNEX's governing constraint.

**All other audit items remain green:** 8 zip members, 5 sheets per workbook with no formula errors, 180 off-design rows summing to 8,760 h, all required DXF keys/layers and closed cell polylines, 120-row register citing only adopted documents, and the three `CONFLICT` plus three `GOVERNING CONSTRAINT` lines parse in the prescribed form.