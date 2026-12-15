The verification memorandum for Package A Verification Register **Item 051** has been issued and saved to:

**`/filesystem/Thelbridge_Verification_Memo_Item051_BlockC.docx`**

Built from `/filesystem/Thelbridge_Verification_Memo_TEMPLATE_v1.docx`, it preserves Thelbridge's letterhead, signature block, and all five required sections (`1. PURPOSE`, `2. DOCUMENTS REVIEWED`, `3. BASIS OF REVIEW`, `4. FINDINGS`, and `5. CONCLUSION AND RECOMMENDATION`), addressed **from** Rahul Nimkar (Geotechnical Reviewer) **to** Adrian Vance (Project Engineer), **copied to** Rachel Marlbeck (University Program Director, Thornbury State University), dated **07/20/2026** (record anchor **07/15/2026**).

---

### Executive Summary of Determination & Working

* **Recommended Disposition:** **`NOT VERIFIED`** (Register Status remains **`Open`**; per Thelbridge verification register conventions, design-review dispositions are `VERIFIED` / `VERIFIED WITH COMMENT` / `NOT VERIFIED`).
* **Immediate Hold-Point / Field Action:** **Specification Section 31 20 00 Rev. 3 Article 3.6.B is triggered immediately** by predicted settlement exceedance. No additional permanent or construction loads (concrete placement, façade/cladding, MEP, partitions, or material staging) may be applied to Block C foundations until a formal written engineering disposition is issued by the EOR and verified by Thelbridge. No Level-3 placement or load-adding work tributary to Block C may proceed on **07/22/2026**, and any partial release restricted to Blocks A/B requires written EOR confirmation of structural isolation from Block C (in addition to separate closure of Items 050, 052, 053, 055, and 057).

#### Key Findings & Calculations

1. **Omission of Primary Consolidation in `CB-GEO-007` (Finding 4.1):**
   * `CB-GEO-007` Rev. 0 (`09/30/2025`, Calloway Braddock) transcribes all ASTM D2435 parameters from Vantree Report `VMT-2025-0109-CON` (`01/09/2025`) and Kelbrook GIR Rev. 2 (`KGI-2024-0417`, `02/14/2025`) onto Sheet 5, but leaves Sheet 4 (*Consolidation*) completely blank (`—`) with the note: *"Not computed. Serviceability taken from the immediate settlement result on Sheet 3."*
   * Relying solely on Schmertmann immediate elastic settlement ($S_i = 0.90\text{ in}$ max at F-C6, $0.20\text{ in}$ differential) contravenes Kelbrook GIR Rev. 2 §§8.1 and 9.1 (pp. 14–17), Vantree's Design Statement of Applicability (`VMT-2025-0109-CON` Summary row 38), and DBM Rev. 2 §7.3 (p. 8).

2. **Total Long-Term Settlement Exceeds 1.0 in Tolerance by 6.0× to 6.3× (Finding 4.2):**
   * Controlling Stratum 2 CL clay parameters (El. 738.0 to El. 720.0): $H = 18\text{ ft} = 216\text{ in}$, $e_0 = 0.92$, $H/(1+e_0) = 112.50\text{ in}$, $C_c = 0.28$, $C_r = 0.045$, $\sigma'_0 = 1,850\text{ psf}$, $\sigma'_p = 1,900\text{ psf}$ ($\text{OCR} = 1.03$, normally consolidated), $\Delta\sigma = 900\text{ psf}$ at mid-depth El. 729.0 ($\sigma'_f = 2,750\text{ psf} > \sigma'_p$).
   * **Two-Branch Formulation ($\sigma'_0 < \sigma'_p < \sigma'_f$):**
     $$S_c = 112.50 \left[ 0.045 \log_{10}\!\left(\frac{1,900}{1,850}\right) + 0.28 \log_{10}\!\left(\frac{2,750}{1,900}\right) \right] = 0.059 + 5.058 = \mathbf{5.12\text{ in}}$$
     $$S_{\text{total}} = S_i + S_c = 0.90 + 5.12 = \mathbf{6.02\text{ in}} \quad (\mathbf{602\%}\text{ of }1.0\text{ in limit})$$
   * **Kelbrook GIR Rev. 2 §8.1 Normally-Consolidated Equation (benchmarked against GIR Table 8-1):**
     $$S_c = 31.50 \log_{10}\!\left(\frac{1,850 + 900}{1,850}\right) = \mathbf{5.42\text{ in}} \implies S_{\text{total}} = 0.90 + 5.42 = \mathbf{6.32\text{ in}} \quad (\mathbf{632\%}\text{ of }1.0\text{ in limit})$$
   * Secondary compression (creep) adds further unquantified long-term settlement. Sensitivity checks confirm failure even under lower $\sigma'_0$ ($1,810\text{ psf} \implies S_c = 4.96\text{ in}$) or shallower footing underside El. 746.0 per Detail 3/S-201 ($\Delta\sigma \approx 540\text{–}590\text{ psf} \implies S_c \approx 3.2\text{–}3.8\text{ in}$).

3. **Differential Settlement & Angular Distortion Exceed 0.5 in / 30 ft and 1/500 Limits (Finding 4.3):**
   * Projected long-term differential settlement is **~1.5 to 3.0 in** (3× to 6× the 0.5 in tolerance; angular distortion ~1/100 to 1/200 vs. 1/500 limit).
   * Field monitoring as of `06/26/2026` **already** measures **0.23 in** orthogonal differential over 24 ft (MP-7 vs. MP-3 and MP-8 vs. MP-12; slope 1/1,252) and **0.30 in** diagonal/overall differential (MP-7 at −0.61 in vs. MP-12 at −0.31 in; slope 1/1,415) — already surpassing `CB-GEO-007`'s 0.20 in design prediction and reaching 60% of the 0.50 in limit.

4. **Time-Rate & Field Monitoring Correlation (Finding 4.4):**
   * Double-drained clay ($H_{dr} = 9.0\text{ ft}$) with virgin $c_v = 4.4 \times 10^{-4}\text{ cm}^2/\text{s}$ mean ($0.0409\text{ ft}^2/\text{day}$; range $4.3\text{–}4.5 \times 10^{-4}\text{ cm}^2/\text{s}$) yields **$t_{50} \approx 1.07\text{ yr}$**, **$t_{90} \approx 4.60\text{ yr}$**, and **$t_{95} \approx 6.12\text{ yr}$**.
   * Monitoring (`Settlement_Monitoring_BlockC.xlsx`, Rounds 1–15, `12/12/2025`–`06/26/2026`, 196 days) shows MP-7 at **−0.61 in** with an **accelerating, concave-downward rate** — 14-day increments more than doubled from −0.03 in (−0.00214 in/day) to **−0.07 in (−0.00500 in/day)** as staged dead loads drove the clay past $\sigma'_p$ into virgin compression. Even with zero added load, MP-7 will breach 1.00 in in ~78 days (~mid-September 2026). Round 16 (nominally due `07/10/2026`) is overdue from the Project Record.

5. **Document Discrepancies & As-Built Constraints (Finding 4.5):**
   * Footing elevation/size conflict between `CB-GEO-007` (El. 740.5, 1.5 ft below WT El. 742.0; 8.5–10.5 ft footings matching the monitoring log) and Detail 3/S-201 Rev. 4 (El. 746.0; 7'-6" × 7'-6" footing); unsubstantiated Sheet 3 moduli ($E_s = 130\text{ tsf}$ / $150\text{ tsf}$ citing GIR §5.2 and non-existent CU-triaxial tests) and sublayer boundary extending 2.75 ft into clay; governing footing mismatch (F-C6 vs. FTG-C7 / MP-7); and as-built construction status (footings cast `12/2025`, superstructure framing/Level-2 slab/podium SOG in place) precluding pre-construction footing/mat/driven-pile alternatives.

---

### Deliverables Required Before Item 051 Can Be Closed (and Responsible Parties)

1. **Calloway Braddock Structural Engineers, LLC (Gregory Nash, PE — EOR, OH PE #E-63421):**
   * Issue sealed **`CB-GEO-007` Rev. 1** completing Sheet 4 (1-D primary consolidation, time-rate & monitoring back-analysis, secondary compression, footing-by-footing total/differential settlement for C-1 through C-12), reconciling as-built elevations/dimensions/moduli against `S-101`/`S-201` Rev. 4;
   * Issue a **sealed remedial foundation design** (e.g., underpinning via micropiles or jacked piles to Stratum 3 SW-GW below El. 720.0, or engineered ground improvement) and formal **written Spec 31 20 00 Article 3.6.B disposition** governing any load resumption;
   * Confirm in writing whether any proposed Block A/B segment of the `07/22/2026` Level-3 pour is structurally isolated from Block C.
2. **Kelbrook Geotechnical, Inc. (Alden Roscombe, PE — Geotechnical Consultant of Record):**
   * Issue written geotechnical concurrence on EOR consolidation back-analysis, remedial deep-element bearing/downdrag parameters, and positive aquitard-sealing details through Stratum 2 CL clay per GIR Rev. 2 §9.6 (preserving the El. 738.0 confined SW-GW aquifer).
3. **Rowan Bay Constructors, Inc. (Steven Kendrow, PX; Marcus Whitfield, Supt.; Dennis Halloran, PLS):**
   * Immediately enforce the Spec 31 20 00 Article 3.6.B load hold on Block C;
   * Transmit overdue Round 16 monitoring immediately and increase survey cadence from bi-weekly to **weekly (7-day)** with 24-hour reporting per Article 3.6.C;
   * Submit as-built survey verification of Block C spread-footing underside elevations and dimensions (cast `12/2025`) and remedial execution plan/schedule once EOR design is issued.
4. **Keil & Draycott Architects, LLC (AOR) with Calloway Braddock (EOR):**
   * Assess architectural/finish movement compatibility (CMU partitions, tile, masonry veneer, Block B/C podium joints) against the 0.61 in total / 0.30 in differential settlement already accrued and any residual post-remediation movement.
5. **Thelbridge Project Management Services (Adrian Vance, Project Engineer; Rahul Nimkar, Geotechnical Reviewer):**
   * Issue written `NOT VERIFIED` notice and Article 3.6.B load hold on `07/20/2026`, retain Item 051 as `Open`, and perform independent verification of Deliverables 1–4 prior to register closure or loading release on Block C.