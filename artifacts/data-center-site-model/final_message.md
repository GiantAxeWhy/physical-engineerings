The phased 3D BIM site design for campus `p6_002` has been generated, verified end-to-end, and delivered to `/app/files/frontier__DCBim__p6_002/submission/model.ifc`.

### 1. Spatial Layout & 3D Massing (`IfcBuilding` Solids)

All 7 program items are modeled as extruded `IfcExtrudedAreaSolid` (`'Body'`, `'SweptSolid'`) solids in SI metres under `SITE_p6_002`, with real `IfcBuildingStorey` entities aggregated per building and complete `DCD_Layout` property sets (`LayoutId`, `LayoutType`, `Phase`, `HeightM`, `GrossFloorAreaM2`):

| ID | Type | Phase | Footprint (m) | Area (m²) | Height (m) | Storeys (Elev., m) | GFA (m²) | Lot Setback (m) | WET1 / WET2 Clear (m) |
|---|---|---|---|---:|---:|---|---:|---:|---:|
| `DH_P1` | `data_hall` | 1 | `[94, 172] × [20, 80]` (South) | 4,680.0 | 9.0 | 2 (`0.0, 4.5`) | 9,360.0 | 20.0 | 10.0 / 28.0 |
| `DH_P2` | `data_hall` | 2 | `[102, 174] × [190, 254]` (North) | 4,608.0 | 9.0 | 2 (`0.0, 4.5`) | 9,216.0 | 26.0 | 15.7 / 43.1 |
| `SUB` | `substation` | 1 | `[190, 220] × [178, 222]` (North) | 1,320.0 | 5.2 | 1 (`0.0`) | 1,320.0 | 58.0 | 31.0 / 18.0 |
| `CTP` | `cooling_plant` | 1 | `[223, 247] × [218, 256]` (North) | 912.0 | 3.6 | 1 (`0.0`) | 912.0 | 24.0 | 79.2 / 59.3 |
| `GEN` | `generator_yard` | 1 | `[278, 301] × [236, 260]` (NE) | 552.0 | 3.6 | 1 (`0.0`) | 552.0 | 19.0 | 135.2 / 82.0 |
| `BRM` | `berm` | 1 | L-berm wrapping W & S of `GEN` (`[268..302, 226..260]`, 6 m wide) | 372.0 | 6.5 | 1 (`0.0`) | 372.0 | 18.0 | 121.7 / 71.2 |
| `RET` | `stormwater_retention` | 1 | `[20, 80] × [20, 70]` (SW) | 3,000.0 | 0.0 (`z ∈ [-0.3, 0.0]`) | 1 (`0.0`) | 3,000.0 | 20.0 | 25.1 / 120.0 |

### 2. Road & Medium-Voltage Networks (`DCD_Networks` on `IfcSite`)

- **Roads (`width_m = 6.5 m`)**: One continuous network originating at a single south frontage entrance `(182.0, 0.0)` and traversing the upland corridor clear of both wetland 8 m buffers:
  - `RD_P1_ENTRY` (Phase 1): `[[182.0, 0.0], [182.0, 172.5]]` (`172.50 m`)
  - `RD_P1_EAST` (Phase 1): `[[182.0, 172.5], [230.0, 172.5], [255.0, 218.0], [274.0, 221.0]]` (`119.15 m`)
  - `RD_P2_NORTH` (Phase 2): `[[182.0, 172.5], [182.0, 198.0]]` (`25.50 m`)
  - All three polylines join at the exact shared endpoint `(182.0, 172.5)` (`0.0 m` gap). Minimum road pavement edge clearance to wetlands is `9.25 m` (`WET2`) and `18.75 m` (`WET1`) (`≥ 8.0 m`), and minimum centerline distance to any building is `5.00 m` (`> 3.25 m` half-width).
- **MV Power (`width_m = 0.0 m`)** & **Connectivity Graph**:
  - `MV_UTIL_SUB` (Phase 1): `[[320.0, 195.0], [220.5, 195.0]]` (`99.50 m`, `utility_feed` `UTILITY ↔ SUB`)
  - `MV_SUB_DH1` (Phase 1): `[[189.5, 177.5], [172.5, 80.5]]` (`98.48 m`, `power_feed` `SUB ↔ DH_P1`)
  - `MV_SUB_DH2` (Phase 2): `[[189.5, 200.0], [174.5, 200.0]]` (`15.00 m`, `power_feed` `SUB ↔ DH_P2`)
  - All MV segments are strictly disjoint from every building footprint (`0.50–0.71 m ≤ 5.0 m` connection tolerance, avoiding cross-phase overlap per Clause 7.5), connect via the `SUB` common bus (Clause 6.3), and do not cross either wetland.

### 3. Binding Compliance & Objective Verification

An independent STEP parser and roundtrip site verifier was run directly on the delivered `/app/files/frontier__DCBim__p6_002/submission/model.ifc` (166 entities, all GUIDs unique and valid IFC Base64, all references and IFC4 attribute counts verified, 0 errors, 0 warnings):

- **Lot coverage (2.5)**: `12,072 / 89,600 = 13.47% ≤ 15.10%` (`1,457.6 m²` margin).
- **Setbacks (2.3) & Wetlands (4.1, 4.4)**: All buildings `≥ 18.0 m` from lot lines and `≥ 10.0 m` from wetlands; all road pavement edges `≥ 9.25 m` from wetlands.
- **Data hall geometry & massing (A.1, A.3–A.5)**: Aspect ratios `1.30` (`DH_P1`) and `1.125` (`DH_P2`) `≤ 2.5`; GFA `9,360` and `9,216 m² ≥ 7,200 m²`; floor-to-floor height `4.5 m ∈ [3.2, 5.5] m`; max height `9.0 m ≤ 13.8 m`.
- **Hazard separation (3.2 / Schedule B)**: `GEN` edge-to-edge clearance to occupied structures is `31.00 m` (`CTP`), `59.67 m` (`SUB`), `104.00 m` (`DH_P2`), and `188.61 m` (`DH_P1`) (`≥ 28.0 m`).
- **Apparatus access (3.1, 3.3 / Schedule C)**: Single entrance at `(182.0, 0.0)`; max distance to active road is `15.52 m` (`GEN`), `10.00 m` (`DH_P1`), `8.00 m` (`DH_P2`), `7.01 m` (`CTP`), `5.50 m` (`SUB`) (`≤ 18.0 m`).
- **Stormwater retention (4.2)**: `RET = 3,000.0 m²` vs. required `1,667.8 m²` (`11.8%` of roofs + roads; `1,711.6 m²` even if `BRM` were counted).
- **3D Acoustic compliance (5.1, A.6, limit `42.35 dB(A)`)**:
  - Phase 1 standalone: `R1 = 36.46 dB(A)`, `R2 = 38.37 dB(A)` (`GEN` shielded by `BRM`/`SUB`, `CTP` shielded by `SUB` toward both `R1` and `R2` with `> 1.9 m` vertical margin and `> 5.1 m` chord length).
  - Full build-out: `R1 = 36.96 dB(A)`, `R2 = 38.39 dB(A)` (`≥ 3.96 dB` margin).
- **3D Visual screening (5.2, A.2, eye height `1.7 m`)**: Centroid and all 4 roof corners of `GEN` (`z = 3.6 m`) are blocked by Phase 1 `BRM` (`h = 6.5 m`) with `≥ 2.93 m` vertical clearance toward both `R1` and `R2`.
- **Phasing & Design-to-Cost Objective (6.2, 6.4, 7.1, 7.3–7.5)**:
  - **Phase 1**: `MV = 197.98 m` (`≥ 165.5 m` max centroid straight-line distance), `Road = 291.65 m`, **weighted cost = `285.47 ≤ 314.0`** (`28.53` margin).
  - **Full build-out**: `MV = 212.98 m`, `Road = 317.15 m`, **weighted cost = `308.12 ≤ 473.0`** (`146.58` below the `454.7` reference cost).