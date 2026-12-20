Corrected and re-verified on disk.

## What the audit actually turned up

Reading the audit closely: items 1–4 each conclude the arithmetic "checks out / is consistent," so the only substantive defect is item 5, whose text is truncated mid-sentence at "…with an end sill at natural grade, then claims 't…". I diagnosed and confirmed it independently, and it was real:

**The stilling basin was dimensioned from the wrong datum.** I had set the floor 2.279 ft below natural grade using the sequent depth computed on the *grade* datum (E = 6.80 ft). But depressing a floor adds exactly as much approach energy as it adds tailwater while the sequent depth grows with the energy — so at that floor E = 9.079 ft, y₂ = **2.480 ft** against a 2.279 ft pool: **deficient by 0.201 ft, the jump sweeps out** and the jet leaves the basin at 23.93 ft/s. The basin could not have worked as dimensioned.

## Fixes now in the document

- **New §4.3** setting out the iteration explicitly, with a three-row table: the rejected grade-datum floor (2,850.72 ft, deficient 0.201 ft), the balance point (d = y₂ → d* = 2.49652 ft, zero margin), and the adopted floor **2,850.30 ft** (d = 2.700 ft, y₂ = 2.512 ft, margin +0.188 ft).
- **Re-derived basin geometry:** y₁ = 0.1815 ft, V₁ = 24.50 ft/s, Fr₁ = 10.13, jump length 6.0 y₂ = 15.07 ft → basin **26 ft × 16 ft**; V₂ = 1.770 ft/s → 12 in D50 apron below the sill is adequate (D50 required 0.48 in); ΔE = 6.939 ft; end-sill check shows 1.091 ft of head over the 26 ft sill raising actual tailwater to 3.791 ft (margin 1.279 ft).
- **Lining changed to cast-in-place reinforced concrete** — the 24.50 ft/s floor velocity exceeds the 8.865 ft/s of 12 in D50 loose stone and the 10.857 ft/s of the largest armor item in the County bond schedule (18 in grouted riprap, item 2.43), so a riprap-lined depression is not defensible; carried as an actual-priced estimate item on the item 2.45 convention.
- **Positive drainage added** — the floor at 2,850.30 ft sits 0.70 ft below the basin bottom (2,851.00 ft) and 0.45 ft below the outfall stub invert (2,850.75 ft); three 4 in weep holes through the sill.
- **Every dependent statement updated:** §1 disposition row 3, §4.2 pointer sentence, §4.3 disposition paragraph, §6.1 items 5–7 (lining chain now 16.50 + 16.00 + 6.00 = 38.50 ft), §6.3 estimate row, §6.4 proposed response wording, and Attachment A.3.

## Re-verification

- 65 independent recomputations of every derived number quoted in the memo (weir capacities, required heads, crest lengths, orifice flows, fill times, extended storage, embankment quantity, apron geometry, all jet/basin hydraulics, Isbash stone sizes, sill head, S‑15 freeboard): **65 checks, 0 failures**.
- Stale-value sweep confirms no surviving 2,850.7 / 2.28 ft / 13.68 ft / 1.95 ft/s / 22.50 ft / 14 ft references; the only appearances are the intentionally labelled rejected row and the contextual bond-schedule statement.
- Re-rendered to PDF: 14 pages, tables and new §4.3 table display correctly; header rows now repeat across page breaks.
- `/filesystem/Memo_to_Callaway_Spillway_2026-10-31.docx` on disk (59,307 bytes, 134 paragraphs, 13 tables), dated 10/31/2026, addressed to Garrett Nokes, Callaway Land Partners, for your signature, one disposition per question.