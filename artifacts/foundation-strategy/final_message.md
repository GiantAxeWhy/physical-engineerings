The Phase 1 foundation strategy package for the Cattail Run Data Campus (`CR-P1` through `CR-P6`) has been completed, verified (304/304 independent checks passed, 0 failures; recorded in `/tmp/_ple_work/verification_matrix.json`), and published to:

- **`/filesystem/dc_structural__foundation_strategy__blind/output/submission.zip`** (`43,586 bytes`, containing the exact six required files at the archive root: `foundation_geometry.json`, `ground_improvement_plan.json`, `foundation_schedule.xlsx`, `foundation_feasibility_matrix.md`, `constraint_register.xlsx`, and `design_basis.md`).

### Key Governing Determinations & Conflict Resolutions

1. **Frost Protection (`LC-BD-26-0774` Amendment 3, `RFI-007`, `UFC 3-220-01` para. 2-4.8.2–2-4.8.4):** Station `USC00444909` (`LINCOLN, VA`) has a 100-year return-period air-freezing index of **`556 °F-days`** in the governing **1981–2010** NOAA NCEI normals product (`NOAA_NCEI_AFI_1981-2010_rtp_tavg_afzndx.txt`), exceeding `500 °F-days` and establishing a minimum bearing depth of **`42 in`** below finished grade. The superseded **1951–1980** edition (`416 °F-days`, which would yield `30 in`) was set aside.
2. **Occupancy Factors of Safety & Bearing Method (`UFC 3-220-01` Table 2-3 & para. 2-4.7.1, `BOD Rev. 3` Sec. 2, `RFI-021`):**
   - `CR-P1`, `CR-P2`, `CR-P3`, `CR-P6` (`Light Industrial, Public`): **`FS = 3.5`**
   - `CR-P4` (`Apartments, Office`): **`FS = 3.0`**
   - `CR-P5` (`Warehouse`): **`FS = 2.5`**
   - Evaluated drained bearing capacity via three widely accepted methods — Brinch Hansen (`UFC 3-220-20` Table 5-8), Meyerhof (`UFC 3-220-20` Table 5-6), and Vesic (`EM 1110-1-1905` Table 4-6) — with `UFC 3-220-20` Fig. 5-6 groundwater corrections (`gamma_w = 62.4 pcf`) and Eq. 5-14 (`q_all,net = q_ult/FS - sigma'_zD`), adopting the conservative least of the three (Brinch Hansen) as the design value. All presumptive bearing values (`3,000 / 4,000 / 5,500 psf`, IBC Table 1806.2) were rejected per `UFC 3-220-01` para. 2-4.5.2/2-4.6.4, AHJ Amendment 4, and `RFI-009`.
3. **Settlement & Tolerable Movement (`UFC 3-220-01` para. 2-4.7.1, `RFI-019`, `FHWA GEC 13` Ch. 5 Eq. 5-11–5-14):** Total settlement `<= 1.0 in` and adjacent angular distortion `<= 1/500 (0.00200)`, computed via 0.25-ft layered elastic compression with 2V:1H stress distribution to `max(4B, 40 ft)` (plus two-layer upper-zone pier settlement `s_uz = q_g / k_g` on improved pads). Competing bridge criteria in `FHWA GEC 6` (`0.004–0.005` angular distortion, `FS_sliding = 1.5`) and cancelled manuals (`UFC 3-220-01N`, `UFC 3-220-10N`) were set aside.
4. **Sulfate Exposure & Concrete Durability (`EM 1110-2-2000` Table 2-2, `UFGS 03 30 00` Sec. 2.5.2, `BOD Rev. 3` Sec. 2–3):**
   - `CR-P1` (`0.14% SO4` → `S1`, `F1/W1/C1/S1`) & `CR-P4` (`0.11% SO4` → `S1`, `F1/W1/C1/S1`): **`f'c = 4,000 psi`, `max w/cm = 0.50`**
   - `CR-P2` (`0.23% SO4` → `S2`, `F1/W1/C1/S2`) & `CR-P6` (`0.26% SO4` → `S2`, `F1/W1/C1/S2`): **`f'c = 4,500 psi`, `max w/cm = 0.45`**
   - `CR-P3` (`0.07% SO4` → `S0`, `F1/W1/C1/S0`; `W1` governs): **`f'c = 4,000 psi`, `max w/cm = 0.50`**
   - `CR-P5` (`0.05% SO4` → `S0`, `F3/W1/C1/S0`; `F3` de-icing governs): **`f'c = 5,000 psi`, `max w/cm = 0.40`**
5. **Ground Improvement Parameters (`FHWA GEC 13` Ch. 5 Sec. 4.2, `RFI-011`, `KGS-26-0917`):** `ns = 10.0`, `D = 30 in`, clear spacing `>= 1.0 ft` (2D coordinates verified inside every improved footing), `Ra >= 0.33` (`0.334–0.374`), `q_g <= 18,000 psf` (max `14,995 psf`), whole-foot treatment depths `8–9 ft` (within `8–25 ft`), pad-specific `k_g` (`165 / 140 / 195 / 155 pci`), and `1` production modulus test per improved pad (`$9,500/EA`).
6. **Structural Design & Stability (`EM 1110-2-2104` Ch. 4–5 & App. D, `EM 1110-2-2502`, `UFC 3-220-20`):** One-way and two-way punching shear sized with `phi_v = 0.75` (`1.2D + 1.6L`, `d = t - 4 in`, `t >= 12 in`), flexure with `phi_f = 0.90` (`rho >= As/(b*d)`), minimum steel `>= 0.0018` (`>= 0.0030` on thick footings `> 36 in` with `#4` min bar and `<= 12 in` spacing). All six shear-wall footings (`W1`) satisfy `sliding_fs >= 2.60 >= 2.0`, `eccentricity_in <= 7.06 in << B/6`, and `uplift_fs >= 3.01 >= 1.5`.

### Campus Optimisation Summary

| Pad | Building | Decision | Bearing Depth (in) | Dewatering (days) | Governing Constraint | Spread-Only Cost (USD) | Improved Cost excl. Mob (USD) | Selected Direct Cost (USD) |
|---|---|---|---:|---:|---|---:|---:|---:|
| `CR-P1` | Data Hall 1 | **IMPROVED_SPREAD** | 48 | 0 | `BEARING` | $206,219.37 | $85,006.76 | $85,006.76 |
| `CR-P2` | Data Hall 2 | **IMPROVED_SPREAD** | 48 | 0 | `BEARING` | $250,737.89 | $91,732.19 | $91,732.19 |
| `CR-P3` | Electrical Yard Building | **SPREAD** | 42 | 0 | `SETTLEMENT` | $33,243.32 | $57,298.21 | $33,243.32 |
| `CR-P4` | Admin & Operations Building | **IMPROVED_SPREAD** | 48 | 0 | `BEARING` | $53,674.68 | $47,175.86 | $47,175.86 |
| `CR-P5` | Logistics & Spares Warehouse | **SPREAD** | 45 | 0 | `BEARING` | $18,336.03 | $36,826.65 | $18,336.03 |
| `CR-P6` | Data Hall 3 | **IMPROVED_SPREAD** | 48 | 0 | `BEARING` | $202,114.00 | $87,960.88 | $87,960.88 |

- **Improved Pads (4):** `CR-P1`, `CR-P2`, `CR-P4`, `CR-P6` (`2,642` total pier LF; `4` production modulus tests).
- **Rigs Mobilised (2):** `RIG-1` (`CR-P1`, `CR-P2`) and `RIG-2` (`CR-P4`, `CR-P6`) @ `$40,000/rig` = **`$80,000.00`** (improving the three soft-soil data halls already obligates 2 rigs, so `CR-P4` uses Rig 2's spare slot at `$0` incremental mobilisation to save `$6,498.82`).
- **Campus Total Phase 1 Cost:** **`$443,455.04`** (`$363,455.04` direct pad construction + `$80,000.00` mobilisation), saving **`$320,870.25`** compared to the optimal all-spread baseline (`$764,325.29`).