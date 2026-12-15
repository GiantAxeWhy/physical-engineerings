The 13.8 kV site distribution conveyance study package for Solicitation **FA4610-26-R-0031** (Project PCSFA 24-0117, Pacific Crest Space Force Annex) has been completed, verified, and delivered to:

- `/filesystem/final_batch4__electrical_task12_conveyance_study__blind/output/submission.zip`
  - `conveyance_study.xlsx` (all 11 template sheets with exact template headers and 574 live formulas across `LaborRates`, `Alternatives`, and `Items`)
  - `conveyance_study_report.md` (complete engineering report with per-item recommendations, labor hours, rates used, cost/LF tables, pulling summaries, and Government-furnished document findings)

---

### Summary of Recommended Conveyances (`C01`–`C07`)

| Item | Circuit | Recommended Type | Cable / OH Conductor | Sets | Design Current (A) | Governing Ampacity / Set (A) | Route Length (ft) | Labor (MH) | Direct Cost ($) | Total Project Cost ($) | Cost / LF ($/LF) |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **C01** | SS1-F1 → MB1-ERA (F1) | **CEDB** | 500 kcmil Al | 2 | 640 | 331.55 | 828.5 | 587.8 | $185,016 | **$261,951** | **$316.16** |
| **C02** | SS1-F2 → MB1-ERB (F2) | **CEDB** | 500 kcmil Al | 2 | 560 | 331.55 | 1,062.2 | 734.0 | $224,854 | **$318,355** | **$299.72** |
| **C03** | SS1-F3 → CUP1-S (F3) | **CEDB** | 350 kcmil Al | 1 | 400 | 410.12 | 415.4 | 171.3 | $44,042 | **$62,355** | **$150.12** |
| **C04** | CUP1-E → TX-LS2 (CF-2) | **OH** | 250 kcmil Al / 1/0 ACSR | 1 | 60 | 196.00 | 1,482.3 | 439.8 | $125,652 | **$177,902** | **$120.02** |
| **C05** | MSG-A → USS-A1 (A-3) | **RMC** | 250 kcmil Al | 2 | 200 | 160.00 | 400.0 | 530.5 | $147,515 | **$208,856** | **$522.14** |
| **C06** | SS1-F4 → TX-GH1 (F4) | **OH** | 250 kcmil Al / 1/0 ACSR | 1 | 40 | 196.00 | 1,794.7 | 294.2 | $78,584 | **$111,261** | **$61.99** |
| **C07** | CUP1-N → TX-W3 (CF-1) | **CEDB** | 250 kcmil Al | 1 | 120 | 291.60 | 749.9 | 287.8 | $84,352 | **$119,428** | **$159.25** |
| **Total** | **All 7 Circuits** | — | — | — | — | — | — | **3,045.4** | **$890,015** | **$1,260,109** | — |

---

### Key Engineering & Cost Highlights

1. **Short-Circuit & Jam Ratio Sizing:** Per `PCSFA-IEDS Rev 3 2.4` and `Settings Rev D`, available fault currents at `0.5 s` backup clearing time (`SS-1: 16.5 kA`, `SWG-C1: 14.2 kA`, `MSG-A: 15.8 kA`) exceed `4/0 AWG` Al (`14.1 kA`), establishing **`250 kcmil` Al (`16.6 kA`)** as the minimum cable size on all seven circuits. For `C05` (`200 A` inside MB-1), `350 kcmil` fails ampacity (`195 A`) and `500 kcmil` falls inside the `2.8–3.2` jam ratio zone in `5 in RGS` (`D/d = 3.077`), so `2 sets × 250 kcmil` (`320 A`, `D/d = 3.63`, `22.8%` fill) are installed along the Manhattan-minimum 400 ft orthogonal route through `MR-2` (`16 in >= 6 in`, `25 ft` south of SCIF `IT-1`).
2. **Route & Cost Optimization (Strict `G = 1`):**
   - **Shared `C04` + `C07` Infrastructure:** `C04` and `C07` (both served from CUP-1 `SWG-C1`) share the 50 ft 4-conduit `5 in HDPE` Mission Dr HDD crossing (`84 in` cover beneath `W-12` at `56 in` SUE depth), the `1×3` CE ductbank (`800–1035`), and manhole `MH-C47-1 (1035, 1010)` (in `B-8`, no groundwater, `>= 200 ft` from `FP-1`, `>= 50 ft` from paving) on a 50%/50% cost allocation (`RFP 3.7`).
   - **`C04` Overhead (`OH`) & `C07` Rail Avoidance:** `C04` exits the congested industrial area into the non-congested corridor north of MB-1 (`y = 860`, `40 ft >= 25 ft` from MB-1, `18 ft` clear of `T-209`), spans `DC-1` overhead (`110 ft` span with poles strictly outside the `1575–1665` channel buffer), and achieves `54.5%` OH (`$77,243` TPC below `C04 CEDB`). `C07` stays south of `RR-SPUR-2` (`12.55 ft > 12 ft` clear of outer rail) and turns north east of the rail bumper post (`x = 1002`), avoiding railroad jack-and-bore entirely.
   - **`C02` Single-Manhole Route:** Optimized 1-manhole `CEDB` route (`1,062.2 ft`, `MH-C02-1` at `(845,455)`) with a 40.3 ft deep `62 in` cover trench-box crossing beneath telecom ductbank `T-2` (`30–48 in`), saving `~$60,000` TPC compared to a 2-manhole south bypass.
   - **`C03` Zero-Manhole Unpaved Route:** Routes between `T-202` (`r = 16 ft`) and `P-1` (`x = 300`), staying 100% in borings `B-1 (88)` and `B-6 (85)` (`rho <= 90`), permitting `1 set × 350 kcmil` (`410.1 A >= 400 A`) with zero pavement cuts, zero rebar, zero gas crossings, and zero manholes (`SWBP = 557.6 <= 600 lb/ft`).
   - **`C06` Straight Overhead:** Dodges omitted retained tree `T-208 (170,395, r = 14 ft)` to riser pole `P-C06-1` (`191.6 ft <= 200 ft`, zero manholes) and runs dead-straight `1,583.1 ft` OH (`8` poles including two `50 ft` Mission Dr crossing poles, zero intermediate guys) south of `DC-1` buffer (`$61.99/LF`).
3. **Estimating Parameters & Live Formulas:** Wage Determination **`CA20260022 Mod 5`** (`2026-08-06`, per `29 CFR 1.6(c)(2)(ii)(A)`), `area_cost_factor_applied = 1` (`UFS 3-701-01 4-1.1`), EP 1110-1-8 Vol. 7 Region VII equipment rates adjusted for jobsite fuel/FOG (`$4.38/gal` off-road diesel, `$5.12/gal` gasoline), BLS PPI `WPU102603` index adjustment `1.023796` (`494.096 / 482.612`) for `(I)` conductors, `JOOH = 9.5%`, `HOOH = 4.5%`, Weighted Guidelines `Profit = 7.9494%`, Graduated 15-month Surety Bond `1.3111%`, `Escalation Factor = 1.019388`, `Design Contingency = 5.0%`, and `SIOH = 5.7%` on Contract Cost + Contingency.
4. **Government-Furnished Document Findings Reported (`F-01`–`F-09`):**
   - `F-01`: `E-001 Rev B` shows F1 pickup `560 A` vs. `Settings Rev D` **`640 A`**.
   - `F-02`: `TD-15AL-133` catalog SWBP `1,000 lb/ft` vs. approved submittal `SUB-33 71 02-07` **`600 lb/ft`**.
   - `F-03`: `Government_Estimate_Template_PCSFA_FY26.xlsx` erroneously applies `ACF = 1.16` to a bottom-up local estimate (`UFS 3-701-01 4-1.1` requires **`1.0`**).
   - `F-04`: Solicitation Attachment J-3 attaches `CA20260022 Mod 2` (`2026-01-30`) vs. governing **`Mod 5`** (`2026-08-06`).
   - `F-05`: `C-101` shows `W-12` water main top depth `72 in` vs. `SUE-24-0117` QL-A measured **`56 in`**.
   - `F-06`: `GEO-24-0117 Table 2` classifies borings `B-7` and `B-10` as OSHA Type B vs. boring logs showing granular `SP`/`SM` sands and groundwater at `4.0 ft`/`3.0 ft` (**OSHA Type C**).
   - `F-07`: `C-101` omits retained tree **`T-208`** `(170, 395, 14" DBH)` documented in `TS-24-0117`.
   - `F-08`: `C-101` draws tree TPZ circles at `0.8 ft/in` DBH instead of **`1.0 ft/in`** DBH (`PCSFA-IEDS 4.14`).
   - `F-09`: `Transmittal T-0117-09` lists report dates for `SUE-24-0117` and `GEO-24-0117` inconsistent with the transmitted report dates.

### Verification Performed
- Reopened `/filesystem/final_batch4__electrical_task12_conveyance_study__blind/output/submission.zip` and verified both root deliverables, all 11 workbook sheets, exact template headers, 34 alternatives (`1` recommended per item), and 574 live formulas (`0` formula errors, `0` hardcoded totals, exact live propagation verified under `Markups!B2` and `LaborRates!D2` perturbations).
- Ran 1,098 automated engineering compliance checks across all seven recommended designs (`0` failures; full audit logged in `/tmp/_ple_work/verification_matrix.json`).