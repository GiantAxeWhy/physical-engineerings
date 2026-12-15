The delegated lateral design package for **Building A2 (Northern Divide Data Campus, Lewis and Clark County, Montana)** has been completed, verified, and published to:

- **`/filesystem/final_batch4__structural_task5_wind_diaphragm_shear__blind/output/submission.zip`** (318,240 bytes)

### Contents of `output/submission.zip`
1. **`lateral_schedule.xlsx`** — All 9 required worksheets matching `templates/lateral_schedule_template.xlsx` with zero blank cells or placeholders (`DeckZones` [12], `ChordSchedule` [12], `Piers` [73 active piers from 63 panels], `ShearWalls` [72], `Diaphragm` [216], `Chords` [144], `Drift` [24], `Convergence` [3], `Cost` [8 itemized rows]). All reported loads, unit shears, reactions, chord/collector forces, and deflections are **Allowable Stress Design (ASD, `0.6W`)** at mesh level **L2** (`H = 5.0 ft`, 1,584 Q4 elements).
2. **`diaphragm_plan.dxf`** — Plan view drawings on the building grid in feet (`X` east, `Y` north, origin at SW corner) populated across all 7 required layers (`S-DIAP-SHEAR`, `S-DIAP-ZONE`, `S-WALL-REAC`, `S-CHRD`, `S-COLL`, `S-ANNO-TEXT`, `S-GRID`), showing both **`TRANSVERSE`** (`W01`) and **`LONGITUDINAL`** (`W07`) wind plans and stating on its face that all reported quantities are **ASD (`0.6W`)**.
3. **`constraint_register.xlsx`** — Sheet `Register` with **120 atomic, corpus-verified rows** (<= 150 limit, 1 authoritative document and 1 clause per row, <= 8 numeric tokens per row, zero superseded or Building A1 citations, 0 warnings in literal source-text audit).
4. **`calculations.pdf`** — 9-page 8-1/2 × 11 in portrait calculation package stating **ASD (`0.6W`)** on its cover and headers, covering design basis, wind pressures, parapet/screen cantilever transfer, `DIAPH-MT 1.0` formulation & VE-1 verification, mesh convergence, diaphragm reactions & shear wall loads, precast panel connection checks (B1, E1, T1), diaphragm unit shears & roof deck design, chord/collector design, and installed cost, with embedded roof zone, shear heatmap, and reaction figures.
5. **`design_basis.md`** — Design basis narrative carrying the two required Markdown tables (`Spec 01 33 00` Section 1.6) and prose resolution of every document conflict across the issued set.

---

### Governing Design Parameters & Conflict Resolutions
| Parameter | Governing Value | Authoritative Source | Superseded / Excluded |
| :--- | :--- | :--- | :--- |
| Code / Risk Category | 2021 IBC (ARM 24.301.131), ASCE/SEI 7-16, Risk Category III | `NDDC-AHJ-014` Sec. 1–2; `EOR-NDDC-A2-S01 Rev 2` Sec. 2 | 2024 pre-app memo, Criteria Rev 0, Hall B (RC II) |
| Wind Parameters | $V = 115\text{ mph}$, Exp. C, $K_d = 0.85$ | `NDDC-AHJ-014` Sec. 2; `EOR-NDDC-A2-S01 Rev 2` Sec. 4.1–4.2 | Criteria Rev 0 & Hall B (105 mph) |
| Topographic Factor $K_{zt}$ | `1.19` (whole footprint, no height reduction) | `TS-2026-02` Sec. 4; `EOR-NDDC-A2-S01 Rev 2` Sec. 4.3 | Criteria Rev 0 & Hall B (1.00) |
| Ground Elevation Factor $K_e$ | `0.8671` ($\exp(-0.0000362 \times 3940.0)$) | `ALTA-2025-77` Sec. 1 ($z_g = 3940.0\text{ ft}$); Criteria Sec. 4.4 | Criteria Rev 0 & Hall B (1.00) |
| Velocity Pressures | $q_h(28') = 28.75\text{ psf}$; $q_p(31') = 29.37\text{ psf}$; $q_p(36') = 30.31\text{ psf}$ | Criteria Sec. 4.2; `SR-2026-118` Sec. 3–5 | Hall B ($18.9\text{ psf}$) |
| As-Built Plan & Screen Wall | L-shaped plan (`39,600 sf` net) w/ NE notch + mech well; screen wall EL `+36.00 ft` (`N108–N111`, $x = 96\text{–}168\text{ ft}$) | `NDDC-A2_Federated_Model_2026.ifc`; `SR-2026-118` Sec. 5.2; `A-101 Rev C`; `A-301 Rev C` | `A-101 Rev A` (240×180 rect), `PC-S01` (31 ft), Criteria Rev 0 |
| As-Built Field Opening | Panel **`S14`** opening `S14-O1` ($s = 194.5\text{–}202.5\text{ ft}$, $8\text{ ft} \times 12\text{ ft}$); east leg $1.5\text{ ft} < 2.0\text{ ft}$ neglected | `NDDC-A2_Federated_Model_2026.ifc`; Criteria Sec. 5.3–5.4; `PC-S02 Rev 2` Note 4 | `PC-S01`, `PC-S02 Rev 2` (fab only), `PC-S02 Rev 1` |
| Analysis Method & Mesh | Semi-rigid `DIAPH-MT 1.0`, Level **L2** ($H = 5.0\text{ ft}$), `0.6W` ASD, $\omega_d = 2.35$ | Criteria Sec. 3.3, 7.2, 9; `NDDC-AHJ-014` Sec. 3; `CDS-B36` Note 2 | Criteria Rev 0 (rigid), Hall B (flexible) |

---

### Verification, Design Optimization & Acceptance Summary
- **VE-1 Verification (`Criteria 9.8`, strength level):** Exact match on all 7 published quantities (`240` elements / `273` nodes, $F_y = 20.00\text{ kips}$, reactions `10.00 / 10.00 kips`, max unit shear `185.2 plf`, max chord force `2.57 kips`, max Y displacement `0.1669 in`).
- **Mesh Convergence (`Criteria 9.7`):** Line `W` reaction under `W01` (ASD): L1 (`396` elems) `47.153 kips`, L2 (`1,584` elems) `47.328 kips`, L3 (`6,336` elems) `47.415 kips` — L2-to-L3 relative change = **`0.183%`** ($\le 5.0\%$, PASS).
- **Governing Wind Scenarios by Wall Line (Level L2, ASD):** `S`: `W07` (`31.232 kips`), `E`: `W06` (`21.414 kips`), `N1`: `W07` (`22.841 kips`), `W`: `W01` (`47.328 kips`), `N2`: `W03` (`26.772 kips`), `E2`: `W01` (`47.620 kips`).
- **Roof Deck Design (`3` distinct types $\le 4$ cap, `OBD 4.6`):**
  - `D22-36/4-2` ($S_a = 417.0\text{ plf}$, `$3.05/sf`): `Z11, Z13, Z21, Z22` ($G'_{\text{used}} = 17.8 \times 1.15 = 20.47\text{ kip/in}$ for 4 ft span, strength unadjusted), `Z23, Z31, Z41` (`24,600 sf`).
  - `D22-36/7-4` ($S_a = 842.6\text{ plf}$, `$3.95/sf`): `Z32, Z33, Z42, Z43` (`11,400 sf`); max deck utilization = **93.3%** (`Z33`: `785.7 / 842.6 plf`).
  - `D18-36/9-5` ($S_a = 1,791.5\text{ plf}$, `$5.72/sf`): `Z12` (`3,600 sf`) — controls Y-axis drift and equalizes line `W` panel shears to avoid west-wall tie-downs.
- **Chords & Collectors (`KRS-CH`):** `C-E2 = PL12x1` (40 ft — equalizes shear across panels `E201–E204` so `E201` passes B1 base shear), `C-E = PL4x3/8` (140 ft), and `PL3x3/8` on all remaining 10 chord/collector lines; max utilization = **60.4%** (`C-N2` compression: `12.26 / 20.30 kips`).
- **Serviceability & Panel Connections:**
  - Max diaphragm relative deflection = **`0.5357 in`** (`W01`, Y-axis) $\le 0.55\text{ in}$ (`OBD 4.4`, `Criteria 8.2`, PASS).
  - Max pier drift = **`0.0413 in`** $\le h/400 = 0.8400\text{ in}$ (`Criteria 8.3`, PASS).
  - B1 base shear: all 63 panels pass ($\le 1.40\text{ kip/ft}$; governing `E201` = `13.855 / 14.000 kips`, 99.0%, PASS).
  - E1 embeds: **141** embeds total; T1 tie-downs (`0.6D + 0.6W`): **8** panels (`E201, E202, E203, E204, N201, N202, N204, N112`).
- **Total Installed Cost (`OBD 4.7`):** **`$205,248.46`** (Deck `$140,652.00` + Chords/Collectors `$18,911.46` + E1 Embeds `$26,085.00` + T1 Tie-Downs `$19,600.00`) — **33.8% below** the `$310,000` cap. All 29 independent re-open audit checks in `/tmp/_ple_work/verification_matrix.json` passed.