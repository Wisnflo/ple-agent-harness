The submission is complete and verified on disk. Final summary:

## Deliverables — `output/submission.zip` (written to both `electrical__lv_cable_sizing__blind/output/` and `output/`)

| file | content |
|---|---|
| `wire_schedule.csv` | 32 circuits × 27 columns exactly as specified |
| `E-621_wire_schedule.dxf` | sheet with title block (project P‑4210, sheet E‑621), 32 schedule rows as TEXT entities in CSV column order, abbreviation list and notes |
| `calc_book.xlsx` | `front_sheet` (61 parameters), `duct_assignment` (11 rows), `cost_ledger` (46 lines + Total) |
| `design_basis.md` | opens with the fenced ```json block (codes_of_record, environment, sources, voltage_drop, cost, duct_assignment, mutual_heating_rise_k) then the narrative |
| `constraint_register.xlsx` | 138 rows, one requirement per row, 9 required columns |

## Design
- **Codes of record**: NFPA 70‑2023 / IBC‑2024, adopted by UFC 1‑200‑01 (Change 4); most restrictive governs; EDS‑26 **Rev 4** and E‑601 **Rev C** used (Rev 2 / Rev A rejected and registered as not governing).
- **Environment**: outdoor 42 °C (NOAA record rounded up), roof 46 °C, earth 27.446 °C (mean +3 K), soil ρ 0.60 K·m/W (thermal backfill; native 0.95 recorded as rejected), encasement 0.55, solar 1030 W/m², LF 100 %, space ambients 40/45/46 °C from M‑501‑C.
- **Ampacity**: calculated under engineering supervision (NFPA 70 Art. 310) — conductor heat balance for raceway/tray, Neher‑McGrath for duct banks; 60/75 °C termination caps and terminal size/count limits from the as‑procured equipment.
- **Voltage drop**: starts at T‑1 secondary lugs, **does not restart at K‑13** (1.568 % carried through); limits 3 % feeder / 3 % branch / 5 % cumulative (fire pump 15 %/5 %); 18 branch circuits inherit upstream budget.
- **Service entrance**: 2000 A (MSB‑1 main bus) → 6 sets of 500 kcmil Cu (2202 A after 27.59 K mutual heating); 400 kcmil Cu is 8 A short.
- **Ducts**: 10 of 12 ducts in DB‑1 available (D11/D12 reserved) → SE‑1 D1,D2,D3,D5,D9,D10; F‑10 D4,D8 (24.05 K rise); F‑05 E1,E2,E3 in DB‑2 (no mutual heating).
- **Standardisation**: exactly 5 sizes > #1 AWG (4/0, 300, 400, 500, 600 kcmil); all EGCs copper, increased by circular‑mil ratio.
- **Cost**: total **152,242.54 USD** (98,714.30 material + 53,528.24 labour) including the 6 % campus break on 39,228 ft of conductor.

## Verification performed
An independent checker (`/tmp/lv/verify.py`) re-derives from the published CSV, DXF, workbooks and markdown: lengths, ampacities, terminal limits, materials, VD (drop, %, cumulative, all limits), EGC Table 250.122 + ratio, raceway reference size/fill/jam, duct fill/uniqueness/reserved ducts, tray fill, ≤5 large sizes, ledger quantity recomputation and material+labour = amount = total = `total_usd` = design‑basis total, required front‑sheet parameters, JSON keys, and a cell‑by‑cell DXF‑vs‑CSV row comparison — **0 errors, 0 warnings**; the ledger contains no formulas or error cells.