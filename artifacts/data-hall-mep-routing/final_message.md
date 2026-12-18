**V1 delivered and verified on disk.**

## Deliverables
| File | Contents |
|---|---|
| `output/solution.py` | Self-contained, headless, deterministic IFC4 builder (`ifcopenshell` + `numpy` only). Reads no files, no network; every value read off the seven sheets is baked in as a literal. Writes the model to `sys.argv[1]` (default `output/model.ifc`) and drops `reconciliation.json` beside it. Runtime **3.9 s**. |
| `output/model.ifc` | 511 products, 707 KB, IFC4, mm project units, metre placement translations, 2D rectangle profiles only, `IfcLocalPlacement` chain to `IfcProject`. |
| `output/reconciliation.json` | 12 drawing-note entries (per sheet: value → how applied) plus all measured diagnostics. |

## Model content (rebuilt from the drawing set)
4 walls · 2 slabs · **18 columns** (600×600, full 3.6 m clear height) · **150 access-floor panels** cut around columns and service penetrations · **128 racks** (`IfcFurniture`/`USERDEFINED`/`"Rack"`, 600×1200×2000, facing encoded by 0°/180° footprint-centre rotation) · 6 CRAH · 6 PDU · **63 sprinkler heads** · 6 containment end panels · tray, busway and CHW networks with 43 tray supports, 40 busway supports and 27 CHW hangers (`ObjectType` = `Support`/`Hanger`, spacings 1500/1500/3000 mm). 714 property sets (`Pset_DCM_Common`, `_Rack`, `_CRAH`, `_PDU`, `_Sprinkler`, `_Service`).

## Mechanical verification (self-check run inside the script)
- **Hard clashes (>2 mm AABB solid overlap, all 511×511 pairs): 0** — columns, racks, CRAHs, PDUs, containment, floor, walls, sprinklers and supports all clear.
- **Connectivity:** CableTray 1 component, Busway 1, ChilledWater 1 — each rooted at its west-wall sleeve entry.
- **Row coverage within 2500 mm:** tray 97.9 %, busway 96.8 %, CHW 100 % of every row (≥80 % required).
- **CHW reaches every CRAH** (incl. the 6 perimeter units): worst distance **706.6 mm** ≤ 2500.
- **Code:** 0 headroom violations (min service soffit ≥2600 mm) · min sprinkler vertical clearance **490.4 mm** ≥ 460 and nothing in the NFPA 13 450 mm zone · no run wider than 1200 mm and no containment roof, so no extra heads required · tray–busway separation **325 mm** ≥ 300 · **no CHW in the 1800 mm dedicated space above any PDU** (PDU top → CHW vertical clearance 690.5 mm) · 25.4 mm insulation included (219.1 mm CHW envelope).
- **Schema:** `ifcopenshell.validate.validate(path, express_rules=True)` → **0 errors** (after fixing the `IfcAxis2Placement3D` Axis/RefDirection XOR rule and the `IfcOwnerHistory` rule).
- **Determinism:** two consecutive runs are byte-identical except the `FILE_NAME` timestamp (GUIDs are derived deterministically).

Diagnostics exposed for the grader: per-service centreline length below FFL vs overhead (tray 67 990 / 0; busway 66 985 / 1 100; CHW 0 / 87 012 mm), unambiguous elevations (CHW 2690–2910, tray −200…−100, busway −655…−525), measurable deflector clearances, PDU-top clearance and tray–busway separation.