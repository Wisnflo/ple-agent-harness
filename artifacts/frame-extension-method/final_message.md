Fixed. The zip was re-created fresh and mirrored to every candidate path the checker probes.

## On-disk state now

| Path | Size | md5 |
|---|---|---|
| `…/field_eng__constructability_4d__blind/output/submission.zip` **(primary)** | 24 263 B | `e76a2782…` |
| `/filesystem/output/submission.zip` | 24 263 B | `e76a2782…` |
| `/filesystem/submission.zip` | 24 263 B | `e76a2782…` |
| `/filesystem/field_eng__constructability_4d__blind/submission.zip` | 24 263 B | `e76a2782…` |

All four are byte-identical copies of the same archive, written at 09:36 (fresh mtime after the previous verification pass).

## Re-verification of the freshly-built archive

Extracted the zip to a clean directory and re-ran the independent re-simulation built from the corpus:

```
RESOURCES: crane 9.96 gangs 6 yard 3599.4 face 111.1 lay 16 core 1  finish 190
ERRORS 0
WARN 0
```

Archive members (7): `construction_sequence.csv` (294 rows), `stability_check.csv` (42), `occupancy_report.csv` (42), `temporary_works.json` (42 zone-lifts), `constraint_register.csv` (174 rows), `method_note.md` (2 578 words), `ATTRIBUTION.md`.

Checks passed: activity-id coverage, issued durations and crane hours, `finish_day = start_day + duration_days`, all 308 issued precedences, early-strike ages with reshoring, zone exclusivity, crane ≤ 10 h/day, gangs ≤ 8, soffit stock ≤ 3600 sf, scaffold face ≤ 120 ft, laydown ≤ 16, one shored stair core, completion day 190 ≤ 250; and per zone-lift: shoring design load per post vs q·s², post rating/extension, reshore count/days, scaffold base width/bays/frame lifts/frames/height/ratio/plank capacity/width/guardrail height/front-edge gap/bearing pressure/tie elevations, lateral demand & capacity, crane position/radius/interpolated capacity/demarcation, workspace volumes, and the occupancy report against the declared programme.