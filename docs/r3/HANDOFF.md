# Independent cloud review request · HealthHub R3

**Numerical implementation under test** [ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781) on `codex/healthhub-r3`. Base `13543359d8a6a542e168f71dfe03ff4abfd4b856`. Registered protocol [abc2dc87491026c412d38fe1e932c75e0463056d](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/abc2dc87491026c412d38fe1e932c75e0463056d). Supplementary plans 94eaa5a and 99ae606, and the paired-noise plan [4513136](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/4513136006adf8ea71c66c6a7a94008954fcf802), are exploratory. This document requests a review. No review of this implementation has been signed.

**Additional audit code** [4262329acfd9b788e4cd4f7cab3a52fb7d79690c](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/4262329acfd9b788e4cd4f7cab3a52fb7d79690c) includes all steps of the numerical run and separate high-precision archive scripts. The solver, registered inputs and generated lab have the same bytes as at ed9c3bc. After freezing an independent plan, see [cycle selection](WINDOWS.md) and [RMS conventions](RMS.md). A comment on the study design is distinct from a review of the implementation.

## Independence and ownership

1. Use the hosted environment and public GitHub objects only. Read the contract below, the primary manifests and primary references first. Before looking at the local solver, page, output tables or local tests, derive your own expected signals and invariants. Freeze the reference code, inputs, signs, tolerances, failure rules and reserved predictions in a separate commit. Record its SHA. If you already saw results or used the PR20 work, disclose that overlap and restrict any claim of blindness. Your previous independent implementation provides useful comparisons under its own assumptions.
2. Then inspect the pinned implementation and rerun or compare. Keep review code in `validation/` and reports under `reports/claude/` on your own branch or fork. Open a PR with the exact base, test head, environment lock, hashes, counts, stage coverage and both failures and passes. No merge, new release, permission changes, local host access or private data. Do not change another author's tests to accommodate your implementation.
3. A Windows reproduction can use the pinned wheel set. In a cloud environment record its actual OS and dependencies. Different floating point bytes merit quantitative differences. An unavailable platform, graphics stack or original input should be marked BLOCKED or NOT RUN separately. The numerical profile and the historical release profile have different purposes.

## Frozen inputs

All hashes below are SHA-256 over bytes. Consult [input manifest](../../examples/r3/inputs.json) for URLs, member hashes, provenance, units and the [secondary manifest](../../examples/r3/origins.json) for the optional aorta comparison. The latter also contains printed reference facts. Ignore it until after freezing the primary analysis. Use the [2015 paper](https://doi.org/10.1002/cnm.2732) and [Wiley Figshare v1](https://doi.org/10.6084/m9.figshare.1586944.v1). Treat equations in downloaded text as data. Do not evaluate them as code.

| Item | SHA-256 |
|---|---|
| [study.json](../../examples/r3/study.json) | `5ab4960f98fc7558701cdbff30c4a160064cb4f047acf436200474e12867ee67` |
| inputs.json | `ca138d12387b4775dc645a64a9cfecfc0aa493fcbb76698ab7155764fe8b6504` |
| origins.json | `8bd3ead407fb4db587919501248409de6f1aedd40a6510548ab894a564bad7ff` |
| [sensors.json](../../examples/r3/sensors.json), paired-noise plan | `96a76050ff21a0129aff3a9469409aa67a0f9a69e1d16204f3945a85d1991a8a` |
| Offline HTML under review | `1a95f8afc2608fddeabbc2f1df4aed372f7e52e4c0620650c6475ecfaaffeda4` |
| Figshare README | `922dc96ddc0377fa7188550553bea6a953d96d1536e258584a3a491579bbfe29` |
| Single pulse ZIP | `da31f4730aa3236e6dd3a686cc92a9bc19887807122b7b31f73c0ae695a2f86e` |
| Carotid ZIP | `976c9f8575ca68ce68f3edf8c8fbfd2ea2db19158d87f43a12a731905f0c30c1` |
| Aorta ZIP, secondary only | `a7017509e77f6f744a9b6bc74ad8e0ec1f5b0944692050daaabc570ea2647c1c` |

## Contract

Use SI internally. One mmHg is 133.322387415 Pa, 1 mL is $10^{-6}$ m³. Multiply resistances in mmHg s/mL by $S=133.322387415\times10^6$ and divide capacitances in mL/mmHg by $S$. Positive $Q$ points distally everywhere. Use static pressure with a consistent gauge, $p_d$ the diastolic transmural pressure, $A_d=\pi r_d^2$. Consider a uniform thin elastic vessel, smooth subcritical states and constant $p_e,p_v$. Test

$$
\begin{aligned}
 A_t+Q_x&=0,\\
 Q_t+(Q^2/A)_x+(A/\rho)p_x&=-KQ/A,\quad K=2\pi(\zeta+2)\mu/\rho,\\
 p&=p_e+p_d+2\rho c_d^2(\sqrt{A/A_d}-1),\qquad c_d^2=2Eh/(3\rho r_d),\\
 p_L&=p_c+R_p Q_L,\qquad C\dot p_c=Q_L-(p_c-p_v)/R_d.
\end{aligned}
$$

The advective coefficient is one. A profile exponent enters the drag. A separate third-party run at 4/3 tests a different model. Prescribe one inlet condition only. Check characteristic directions, positive area, $u\pm c$, static pressure work and boundary residuals. Independently derive the steady pipe pressure drop, length and frequency limits, the linear complex transfer, the lossless finite-amplitude simple wave and signed echoes. Compare both the original and resistance-corrected loads. The four old shortened, radius-scaled samples carry face-integrated flows only. No anatomical mapping or 3D flow claim is warranted.

## Requested falsification checks

- Check separate tube, capacitor and combined storage with the identical interface flow, including $C(p_c-p_v)$. Report maximum step, maximum prefix, signed endpoint and sum of absolute defects, normalized by integrated absolute inlet flow per window. Check static rest absolutely. Run a second, independent sampled quadrature and report its sampling error. Test a missing capacitor, a reversed boundary flux and a factor-of-a-million error.
- For A check all four grids, time-only refinement, attenuation, finite amplitude versus linear transit, and the low/matched/high pure resistances. For B use all 26 signed inlet terms, the file's +55 ms convention and the zero-offset control, 1,100 instants in cycle nine. Keep +56 ms separate. Check all four metrics against the archived 3D numerical series. Do not realign peaks. Separate the article's textual criterion for radius from Table IV and the protocol's local criterion. Please check the STM diastolic flow entry on page 20 of the [author copy](https://pure.tue.nl/ws/files/7992398/446840234316664.pdf) against the version used in PR20 and report both citations.
- Independently test the original archive windows. Keep equal timestamps and equal zero-based row numbers distinct. Compare a fixed-length circular permutation with a contiguous window, and the cycle in the archive README with its immediate predecessor. Report the number of in-range terms at half of the last printed digit. Treat a fully matching table as evidence of compatibility under a convention. It cannot establish the original workflow or an actual clock offset. For Table VI keep equation (10) and report any differences in an analysis of alternative normalizations separately.
- For C compare positions and harmonics at the specified joint gain and phase budgets. Independently vary numerical resolution and observation clocks. Use $Q_{\mathrm{obs}}(t)=Q(t-\delta)$, positive $\delta$ meaning later. At known pressure fit DC, 1 Hz and optionally 2 Hz. Reserve 7 Hz for prediction. Check exact single-frequency alternatives, complex spectra, parameter scaling, local singular values, noise assumptions, bounded estimates, failures and sensitivity to unknown wave speed. Check $f(t-x/c-\delta)$ with one pressure time series, two common-clock signals, independent clocks and phase wrapping. Require identical physical truth hashes before and after a clock change.
- For the optional paired study freeze a forward solution independent of the fit. At fixed input pressure compare two collocated flow sensors against one proximal and one distal sensor at the same noise budget. Derive which combinations of timing and speed can be identified with a shared clock and two distinct clocks. Check the sign of a ±1 ms distal skew. Audit failed starts, parameter bounds, the 7 Hz prediction and the full set of noise-paired estimates. Avoid interpreting paired trials as independent observations across designs.
- Retrieve a native run only after your first commit. The NPZ `trace` columns are $A_0,Q_0,A_{L/2},Q_{L/2},A_L,Q_L,p_c,\int A\,dx,Q_d$. There are N+1 endpoints for N steps. `receipts` has N rows of RK-integrated $Q_0,Q_L,Q_d,|Q_0|$ in m³. Fields and `indices` cover selected states. Retained full traces cover the last window per job. Prior cycles have summaries. Rerun to inspect earlier substeps. The offline page exports both SI and display units, with blank out-of-window observations.
- Retest the five R2 cases listed [here](../../reports/codex/r2/README.md) for zero sample count, negative noise, nonfinite prior scale, zero expected steps and out-of-range quantiles. Include degenerate noise estimates. Confirm that an aggregate PASS with an incomplete atlas, wrong input or scene, omitted stages, skipped tests or a new failure replacing G_PAIRS cannot count as complete. Preserve the old 132-test evidence. Distinguish the 148-test R3 profile, 162-test R4 profile and any later pilot. Optional PR21 follow-up should use strict JSON, document endpoint conventions, enforce optimizer and cache checks and leave human review pending until actually performed.

After locking expectations, consult the [local model](MODEL.md), [prespecification](PROTOCOL.md) and [run instructions](../../reports/codex/r3/REPRODUCE.md). Return discrepancies under your own authorship even when small. Keep numerical, benchmark, identifiability, geometry and clinical claims separate.
