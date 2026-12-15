The coordinated IFC4 model and MEP routing for Data Hall 1 (`hall_seed000_d000`, Rev 2 `2026-07-27`) have been built, validated, and verified.

### Deliverables
- `output/solution.py` — self-contained deterministic Python script (`ifcopenshell==0.8.4` + `numpy` only, no image reads, ~3.5 s runtime) that writes the IFC4 model to `sys.argv[1]` (default `output/model.ifc`).
- `output/model.ifc` — generated IFC4 model (348 KB, 270 products in millimetre units, validated with `express_rules=True`: **0 errors**).
- `output/reconciliation.json` — drawing-note reconciliation log mapping every extracted numeric clearance, elevation, size, and spacing requirement from all seven sheets (`A-101`, `A-301`, `A-601`, `A-602`, `M-101`, `E-101`, `F-101`).

### Rebuilt Hall Coordination Background
- **Hall & Access Floor**: `27000 × 21000 mm` internal hall (`600 mm` tile grid); `35 mm` access floor panel (`IfcCovering` / `FLOORING`, `Z = [-35, 0]`, top of structural slab at `-900 mm`, soffit at `+3600 mm`).
- **Structural Columns (6)**: `IfcColumn` (`COL-A1`..`COL-C2`), `600 × 600 × 3600 mm` (`Z = [0, 3600]`) on grid `X = 8400, 16800, 25200` × `Y = 8400, 16800`.
- **Cabinets (128)**: `IfcFurniture` / `USERDEFINED` / `"Rack"` (`119` × `C1` `600×1200×2000` + `9` × `N1` `800×1200×2000`, 42U, 8.0 kW, 1363 kg) across Rows A–F (`22, 23, 18, 23, 22, 20`) starting at `X = 1800 mm` with `1200 mm` cross aisle east edge at `X = 11400 mm`, matching every A-601 first/last tile (`D05..AF05`, `D10..AG10`, `D14..AF14`, `D19..AG19`, `D23..AF23`, `D28..AG28`) and facing rotations about footprint centres (`0°` North, `180°` South).
- **CRAH Units (22)**: `IfcUnitaryEquipment` (`AIRHANDLER`, `ObjectType="CRAH"`): 4 perimeter units (`CRAH-01..04` at `B01, P01, AC01, AQ01`, `1200×900×2000`, North-facing) + 18 in-row units (`CRAH-A01..F03`, `600×1200×2000`, facing per row).
- **PDUs (6)**: `IfcElectricDistributionBoard` (`DISTRIBUTIONBOARD`, `ObjectType="PDU"`): `PDU-01..06` (`762×813×1959`, 225 kVA) at `AJ05, AK10, AJ14, AK19, AJ23, AK28` with fronts flush with each served row front and `4238 mm` east wall margin on `PDU-06`.
- **Cold-Aisle Containment (`CAC-BC`, `CAC-DE`)**: 4 roof panels (`IfcCovering` / `ROOFING`, `1400 mm` wide × `55.5 mm` thick, `Z = [2000, 2055.5]`) and 8 end doors (`IfcDoor`, `60 × 1400 × 2055.5 mm`), split cleanly at the cross aisle with zero overlap.
- **Sprinklers (79)**: `IfcFireSuppressionTerminal` (`SPRINKLER`): 63 ceiling pendent heads (`Z_deflector = +3574.6 mm`, including column-relocated heads at `(16425, 16500)` and `(25500, 16425)`) + 16 in-aisle pendent heads (`Z_deflector = +1890 mm`, 8 under each containment aisle).

### Coordinated MEP Routing & Verification Results
All three services enter at `(X = 0, Y = 9900)` on the west wall, run trunks in the west service strip (`X ∈ [0, 1800]`), use straight axis-aligned segments with flush butt joints, and occupy strictly disjoint vertical tiers:
- **Power Busway (`BW-1`, `IfcCableSegment` / `BUSBARSEGMENT`, `128 × 147 mm`)**: **Overhead** at `Z = [2650.0, 2797.0]` (`59.672 m`, 5 segments) via three shared hot-aisle headers (`Y = 4500, 9900, 15300`).
- **Telecom Cable Tray (`CT-1`, `IfcCableCarrierSegment` / `CABLELADDERSEGMENT`, `683 × 127 mm`)**: **Under-floor plenum** at `Z = [-200.0, -73.0]` (`59.717 m`, 5 segments) via three shared hot-aisle headers (`Y = 4500, 9900, 15300`), keeping `38 mm` clear below the `-35 mm` access-floor underside (`≥ 20 mm`).
- **Chilled Water (`CHW-1`, `IfcPipeSegment` / `RIGIDSEGMENT`, coordinated ASTM C585 jacket `OD = 168.3 mm`)**: **Under-floor plenum** at `Z_center = -500.0 mm` (`Z = [-584.15, -415.85]`, `86.348 m`, 6 segments) via four headers (`Y = 1700` serving `CRAH-01..04` + Row A; `Y = 7200` serving Rows B/C; `Y = 12600` serving Rows D/E; `Y = 15800` serving Row F).

| Verification Check | Result | Measured Value |
|---|---|---|
| IFC4 Schema (`express_rules=True`) | **PASS** | 0 errors |
| Hard clashes (`> 2 mm`, all pairs) | **PASS** | 0 clashes (also 0 with +25.4 mm extra pipe halo) |
| Connectivity (single network + entry) | **PASS** | Busway 5/5, Tray 5/5, CHW 6/6; `0.0 mm` to `(0, 9900)` |
| Row coverage (`≥ 80%` within `2500 mm`) | **PASS** | Min `85.6%` length (`88.9%–100%` racks) across all 6 rows & 3 services |
| CHW to all 22 CRAHs (`≤ 2500 mm`) | **PASS** | Max `1311.3 mm` (2D) / `828.2 mm` (3D bbox) / `1930.2 mm` (3D centroid) |
| Headroom & vertical zones | **PASS** | `0.0 m` in clear-height band `[0, 2600)`; overhead `≥ 2650 mm`; under-floor `∈ [-584.2, -73.0]` |
| Ceiling sprinkler clearance (`≥ 460 mm` + NFPA 13) | **PASS** | Min `777.6 mm` below deflector (`+3574.6 mm`); max overhead width `128 mm` |
| Tray–Busway separation (`≥ 300 mm` on ≥ 1 axis) | **PASS** | Min `2723.0 mm` vertical separation everywhere |
| PDU `1800 mm` dedicated electrical space | **PASS** | 0 CHW piping above any PDU (all CHW under-floor, `2375 mm` below PDU top) |
| Total routed centreline length | — | **205.737 m** (`59.672 m` overhead + `146.065 m` under-floor) |