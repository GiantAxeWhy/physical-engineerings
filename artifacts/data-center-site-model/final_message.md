The phased 3D BIM site design for `p6_002` has been generated, independently re-parsed and verified against all IFC4 contract gates and all 17 binding requirements (for both full build-out and Phase 1 standalone), and delivered to **`submission/model.ifc`** (175 lines, 166 STEP entities, 10,894 bytes).

### Building Massing & Layout (`IfcBuilding` solids + `DCD_Layout`)

All 7 program items are modeled as simple, convex, counter-clockwise 4-vertex rectangular `IfcExtrudedAreaSolid` bodies (`Body` / `SweptSolid`) in SI metres with `IfcBuildingStorey` entities aggregated under each building and complete `DCD_Layout` property sets (`LayoutId`, `LayoutType`, `Phase`, `HeightM`, `GrossFloorAreaM2`):

| ID | Type | Phase | Footprint `[x0, x1] × [y0, y1]` (m) | Area (m²) | Storeys (elev. m) | Height (m) | GFA (m²) |
|---|---|---:|---|---:|---|---:|---:|
| `DH_P1` | `data_hall` | 1 | `[175, 245] × [178, 243]` | 4,550 | 2 (`0.0, 4.5`) | 9.0 | 9,100 |
| `DH_P2` | `data_hall` | 2 | `[96, 167] × [186, 251]` | 4,615 | 2 (`0.0, 4.5`) | 9.0 | 9,230 |
| `SUB` | `substation` | 1 | `[265, 301] × [177, 206]` | 1,044 | 1 (`0.0`) | 5.0 | 1,044 |
| `GEN` | `generator_yard` | 1 | `[276, 301] × [240, 261]` | 525 | 1 (`0.0`) | 3.5 | 525 |
| `CTP` | `cooling_plant` | 1 | `[189, 244] × [246, 261]` | 825 | 1 (`0.0`) | 4.5 | 825 |
| `BRM` | `berm` | 1 | `[263, 302] × [227, 236]` | 351 | 1 (`0.0`) | 8.0 | 351 |
| `RET` | `stormwater_retention` | 1 | `[30, 110] × [10, 40]` | 2,400 | 1 (`0.0`) | 0.0 (`[-0.3, 0.0]`) | 2,400 |

### Road & Medium-Voltage Networks (`DCD_Networks` on `IfcSite`)

- **`ROAD_P1`** (`road`, `phase: 1`, `width_m: 6.0`, length `327.71 m`): enters perpendicularly at `[175, 0]` on the south frontage, traverses the upland corridor at `x = 175` clear of both wetlands and their 8 m buffers, turns east at `y = 172.5`, and runs north at `x = 258` to `[261, 244]`, serving all 5 occupied/hazardous structures within `16.10 m <= 18.0 m` with `>= 5.0 m` centerline clearance (`>= 2.0 m` pavement edge clearance) from every building.
- **Medium-Voltage Distribution** (all 3 cables meet at shared bus `[264.0, 176.0]`, `1.41 m` outside `SUB`, strictly disjoint from all building footprints and non-overlapping):
  - **`MV_UTIL`** (`phase: 1`, `64.17 m`): `[320, 195] -> [302, 176] -> [264, 176]` (`utility_feed` `UTIL–SUB`)
  - **`MV_DH1`** (`phase: 1`, `54.02 m`): `[264, 176] -> [210, 177.5]` (`power_feed` `SUB–DH_P1`)
  - **`MV_DH2`** (`phase: 2`, `148.50 m`): `[264, 176] -> [126, 175] -> [126, 185.5]` (`power_feed` `SUB–DH_P2`)

### Verification Summary (Re-Parsed Directly from `submission/model.ifc`)

- **IFC4 & Semantic Gates**: Valid `IFC4` STEP syntax, 1 `IfcProject`, SI `METRE` length unit, 43 unique 22-char IFC GUIDs, 7 simple positive-volume extruded solids (scene extent `272.0 m × 251.0 m`), valid storey elevations inside solid z-ranges with exact `GrossFloorAreaM2` and `HeightM` matches, zero BoundingBox representations, valid `DCD_Networks` JSON payload.
- **Zoning & Setbacks (2.3, 2.5)**: Min lot-line setback `19.00 m >= 18.0 m` (all 5 non-exempt structures); lot coverage `12.901%` full / `7.750%` Phase 1 (`<= 15.1%`).
- **Fire & Life Safety (3.1, 3.2, 3.3, Sched B/C)**: Single entrance on south frontage (`y = 0`); apparatus access max `16.10 m <= 18.0 m`; `GEN` hazard separation min `31.00 m >= 28.0 m`.
- **Wetlands & Stormwater (4.1, 4.2, 4.4)**: Min building distance `11.23 m` to `WET1` and `18.00 m` to `WET2` (`>= 8.0 m`); min road centerline distance `15.00 m` to `WET1` and `12.50 m` to `WET2`; `RET = 2,400 m² >= 1,596 m²` (standard) / `1,637 m²` (strict incl. berm).
- **Noise & 3D Visual Screening (5.1, 5.2, A.2, A.6)**:
  - Cumulative noise: Full `R1 = 36.61 dB(A)`, `R2 = 36.86 dB(A)`; Phase 1 `R1 = 36.31 dB(A)`, `R2 = 36.60 dB(A)` (`<= 42.35 dB(A)`).
  - 3D visual screening of `GEN` (eye height `1.7 m`): all corners & centroid blocked from `R1` by `DH_P1` (`+6.10 m` vertical margin, `>= 60.6 m` span) and from `R2` by `BRM` (`+4.59 m` vertical margin, `>= 8.19 m` span).
- **3D Massing (A.1, A.3, A.4, A.5)**: `DH_P1` GFA `9,100 m²`, `DH_P2` GFA `9,230 m²` (`>= 7,200 m²`), aspect ratios `1.077` / `1.092` (`<= 2.5`), heights `<= 9.0 m <= 13.8 m`, floor-to-floor `4.5 m ∈ [3.2, 5.5] m`.
- **Phasing & Design-to-Cost (6.2–6.5, 7.1, 7.3–7.5)**:
  - Phase 1 weighted objective: **`216.51`** (`118.19 m` MV + `0.3 × 327.71 m` road) `<= 314`
  - Full build-out weighted objective: **`365.01`** (`266.69 m` MV + `0.3 × 327.71 m` road) `<= 473` (reference `454.7`)
  - Zero cross-phase utility/footprint intersections; passes all `±0.25 m` coordinate perturbation checks. Full verification matrix saved at `/tmp/_ple_work/verification_matrix.json`.