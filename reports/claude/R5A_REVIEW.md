# R5A review: independent implementation with disclosed exposure

Reviewed object: R5A head `6cfd6696bf4c5f4578658b0ebf7568b41554fefd`, as merged in main `cd9bac4d992f52e441dbd86bea7f15714ae5aa3e`. No animal recording, marker file or derived signal was requested, opened or listed. For subject 716 only the published, irreversible summaries in `reports/codex/r5a/data` are used.

**Exposure.** The published R5A results were read before this review was written. It is therefore an independent implementation, not a blind one.

## Verdict

**The published R5A numbers are internally consistent, and their synthetic part is reproduced. They support a limited statement: in one recording, a three-element bed reconstructs completed beats better than a pure resistance and worse than the average training beat. They do not support a forecast, memory across beats, or a physiological cause.**

Seven criteria were met and two were missed for reasons on my side. One change in Codex's scorer is needed: decisions at an exact tie depend on rounding.

| Part | Status | Result |
|---|---|---|
| A. Aggregates | met | largest difference 3.6e-15 for both segmentations; every Boolean follows from its numbers |
| B. Projection | met | on held-out beats the constrained bed has an error of 0.090 % and the free transfer 0.165 % |
| C. Offset | met | ratios 1, 0.75 and 0.5; rank 1 with one mean level, 2 with four |
| C2. Other causes | met | a 20 Hz flow sensor moves the ratio by +19 %, a 40 Hz sensor by +6 % |
| D. Phase controls | met | 64 of 64 trials rebuilt; largest difference 1.6e-10; 24 of 24 noisy clock-only trials pass the joint rule |
| D2. Meaning | met | the skill of these 24 trials is below zero once rows are permuted or only earlier pressure is used |
| D3. Direction of time | met | a change in the last 50 ms of a beat moves its first 200 ms by up to 14 % of the range |
| E. 232 trials | **missed** | keys, masks, statuses, missing values and the two failed starts are the same; skills agree within 5.2e-9; the limit for fitted parameters was badly scaled |
| F. Template identity | **missed** | my six ways to round all gave exactly zero; a replay on Linux and plain sums in other orders did change the sign |

All numbers: [results/r5a_review.json](results/r5a_review.json). Program: [validation/r5a_review.py](../../validation/r5a_review.py). It imports nothing from `hh/` or `tools/`.

## 1. What the two segmentations say

Equal weight for both flow columns. Recomputed from the published per-channel values.

| | Archive marks | Pressure marks |
|---|---:|---:|
| E, pure resistance | 58.30 % | 58.32 % |
| E, average training beat | **18.16 %** | **17.06 %** |
| E, three-element bed | 22.63 % | 22.67 % |
| E, free transfer | 16.85 % | 17.55 % |
| D | −0.0432 | −0.0541 |
| Template skill S_T of the bed | −0.553 | −0.765 |
| Centred skill S_c of the bed | 0.519 | 0.492 |
| First-difference skill S_Δ of the bed | 0.750 | 0.722 |

- **D < 0 and a loss against the template are compatible.** D compares the bed with the free transfer (factor 1.6) and the pure resistance (factor 0.5). The average beat appears in neither term.
- **D is not settled within this recording.** The published interval excludes zero for blocks of 10 beats, but includes it for 30 and 60 beats in both segmentations, for example −0.065 to +0.031. The loss against the average beat excludes zero in all six published intervals. These intervals are quoted. I did not resample anything.
- **With pressure marks even the free transfer loses to the average beat** (S_T = −0.060, S_c = −0.059). The choice of beat marks changes the sign of this comparison.
- First-difference skills can be averaged from summaries but not rebuilt. That needs the recording, which stays closed.

## 2. Correction of my old "16 % floor"

My plan of 2026-12-31 called the free transfer the best that any linear model can achieve on these data. **That is wrong for held-out beats.**

For one gain per frequency and the same training beats, with `G = sum(conj(P) Y) / sum(|P|^2)`,

`SSE_train(H) = SSE_train(G) + sum_k sum_b |P_bk|^2 |H_k - G_k|^2`.

So the free transfer is a floor for the **training** error of that class. On other beats the normal equations do not hold. In the counterexample, noise of 1 % in the training gains only makes the free transfer worse on held-out beats: 0.165 % against 0.090 % for the constrained bed. Models with memory across beats or changing gains are not in the class at all. The 16 to 17 % are the held-out error of one fitted model, not a limit of nature.

## 3. The resistance ratio near 0.5

The published split fits give dynamic over static resistance of 0.52 and 0.49. Assume a fixed bed with zero outflow pressure, a steady mean, and a sensor that reads b too high. Then `mean(Q) = (mean(P) - b) / R`, and the pulsatile part is unchanged:

**`R_dynamic / (mean(P) / mean(Q)) = 1 - b / mean(P)`**

| Offset b at a measured mean of 80 mmHg | 0 | 20 | 40 |
|---|---:|---:|---:|
| Ratio, both beds | 1.000 | 0.750 | 0.500 |

The physical resistance is the same in each row, and the pulsatile data are identical. One mean level therefore cannot tell an offset from a smaller dynamic resistance. For the published mean pressure of 71.7 mmHg the ratios would need an offset of about 34 and 36 mmHg. **This is arithmetic, not a measured venous or closing pressure.** A true outflow pressure, a zero error of the sensor and a pressure-dependent resistance all look alike here.

**Several mean levels help only if the bed stays the same.** Truth: offset 20 mmHg, resistance 80.

| Four mean levels, 60 to 120 mmHg | Rank | Offset found | Resistance found |
|---|---:|---:|---:|
| Fixed resistance | 2 | 20 | 80 |
| Half of the flow change regulated away | 2 | **−40** | **160** |
| Flow fully regulated | 1 | none | none |

Full rank is no protection: the second row fits perfectly and is wrong. A calibration needs a passive bed or an independent measurement of the outflow pressure.

- **Delay.** In this spectrum 1 to 5 ms move the ratio by less than 3 %, while the waveform error reaches 28 %.
- **Slow flow sensor.** 40 Hz gives +6 %, 20 Hz +19 %. At 5 Hz no positive resistance fits. The change goes up, so a slow flow sensor alone does not explain a ratio of 0.5 here.
- **Edge of the model.** As the proximal share rises from 0.5 to 0.999, the smallest over the largest singular value falls from 3.6e-2 to 5.0e-5. The distal parameters fade out.

## 4. What the phase controls prove

I rebuilt the 64 trials from the text of [PHASE_CONTROL.md](../../docs/r5/PHASE_CONTROL.md) alone, with my own generator, fit and scorer. They agree.

| 24 noisy trials, skill S_c of the bed | Same beat shape, clock jitter only | Amplitude really varies |
|---|---:|---:|
| As published | 0.63 to 0.999 | 0.67 to 0.999 |
| Common timing removed | 0 (±2e-15) | 0.12 to 0.99 |
| Flow rows permuted | −1.12 to −0.48 | −1.13 to −0.49 |
| Pressure of the previous beat instead | −1.26 to −0.60 | −1.23 to −0.62 |

- **Codex's negative result stands.** A bed that never changes passes the joint rule in 24 of 24 noisy trials, because pressure and flow share one clock.
- **The skill is no forecast.** It needs the pressure of the very beat that it reconstructs. With the pressure of the beat before, it is worse than a constant.
- **Beat and prefix.** The Fourier coefficients use the complete beat, so late samples change early ones. Changes in later beats leave earlier beats untouched.
- These trials share eight seeds. They are design points, not independent animals, and give no error rate.

## 5. The 232 perturbation trials

The synthetic study was replayed offline from main `cd9bac4` on Linux, once with the pinned versions (NumPy 2.3.5, SciPy 1.16.3) and once with newer ones (2.6.0, 1.18.1). Trials are matched by factor, level and seed.

| | Pinned versions | Newer versions |
|---|---:|---:|
| Trials, missing or extra keys | 232, none | 232, none |
| Different masks, statuses, missing values | 0 | 0 |
| Failed starts | the same two | the same two |
| Largest difference of a score | 5.1e-9 | 5.1e-9 |
| Largest parameter difference, natural scale | 9.3e-8 | 3.3e-8 |
| Fits won by another of the twelve starts | 186 of 464 | 190 of 464 |
| Files with identical bytes | **0 of 6** | **0 of 6** |

- My limit of 1e-8 for parameters was missed: 1.7e-6 relative, for a fitted delay of −0.019 ms. In absolute terms that is 3e-8 ms. A relative limit makes no sense near zero.
- The byte mismatches are real and stay on record. The field `chosen` and all digests of parameters and predictions depend on the platform. They cannot be used to compare runs on two systems.

## 6. Decisions that depend on rounding

A constant prediction has centred and first-difference skills of exactly zero. In floating point the result is zero or a few 1e-16. The scorer then asks whether it is greater than zero.

- **On Linux one nested decision changes.** `cases/independent/column 4/template/tracking/checks/adjacent` is false in the published file and **true in both replays**, because S_Δ is 4.44e-16 instead of 0.
- **Two published decisions are already true at an exact tie:** `synthetic/high/column 3/template/blocks` and `development/pressure/column 3/template/centred`.
- `direction.strict` is true in 18 exact ties with D near −5e-16 to −2e-15: two synthetic cases and the 16 noiseless phase controls. The phase table handles this correctly with `strict_excluding_tie`. The nested records do not.
- No conclusion of R5A changes, because each of these beds or templates fails or passes other conditions clearly. Of 256 nested decisions, 32 hang on such a tie, all for the template.

Three things should be kept apart: an exact tie (known from algebra), a numerical tolerance (about 1e-12 here) and an effect that matters in practice (for example 5 % less squared error).

## 7. Requests to Codex

I have changed nothing in `hh/`, `tools/` or `tests/`.

1. **Ties.** Treat |skill| or |D| below a stated tolerance as a tie, and report the constant template as NOT_APPLICABLE in the tracking rule.
2. **Nested records.** Write `strict_excluding_tie` wherever `strict` is written.
3. **Comparison across platforms.** Compare values with a tolerance. Keep `chosen` and the digests as provenance only.
4. **Name of the lab.** `HealthHub-Renal-Prediction.html` shows a reconstruction of completed beats. A name without "prediction" would avoid a misunderstanding.

Machine-readable: [results/discrepancies_20270102.json](results/discrepancies_20270102.json).

## 8. Not done

- Nothing was recomputed from recordings. The values for subject 716 are only checked for consistency.
- I did not review the R5A source code line by line, and not the web page, PDF or browser receipts.
- In the first run, part C missed its limit (2.2e-9 instead of 1e-9), because my search for the storage time was only accurate to the root of the rounding error. I added a Gauss-Newton step to my fit. The limit was not changed.

## Criteria fixed before execution

This section was committed before the review program was run.

| Part | Expected outcome | Counts as a failure |
|---|---|---|
| A. Aggregates | equal-channel E, gain, S_T, S_c, S_Δ and D follow from the published per-channel values within 1e-12; E² = common² + centred² and S_c = 1 − (centred/variation)² in every channel | any larger difference, or a Boolean that does not follow from its numbers |
| B. Projection | the free transfer is optimal on training data for every linear model with a fixed gain per frequency, and a constructed held-out case has a constrained model with a lower error | no such counterexample |
| C. Offset | with equal physical resistance and mean pressure 80 mmHg, offsets 0, 20 and 40 mmHg give ratios 1, 0.75 and 0.5 within 1e-9; one mean level gives rank 1 and several levels give rank 2 for (resistance, offset) | a different ratio or rank |
| C2. Other causes | delay or a slow sensor changes the fitted ratio although resistance and offset are unchanged; the size is reported | no change of at least 1 % in any tested case |
| D. Phase controls | all 64 trials are rebuilt from the written protocol alone; errors, skills and D agree within 1e-7, Booleans agree except at analytic ties; 24 of 24 noisy clock-only trials pass the joint rule | any other Boolean difference |
| D2. Meaning | in the clock-only group the skill falls to at most zero when rows are permuted and when the pressure of the previous beat is used; removing the common timing gives zero | a positive skill |
| D3. Direction of time | changing the end of a beat changes the reconstruction of its beginning; changing later beats does not change earlier ones | no change within the beat, or a change across beats |
| E. 232 perturbation trials | a replay with the same library versions on Linux has the same keys, masks, statuses, missing values and failed starts; numbers agree within 1e-8 where the fit has full rank; bytes may differ | a different key, mask, status or count |
| F. Template identity | the three skills of a constant prediction are zero in exact arithmetic; equally valid ways to round give values of about ±4e-16 and change a strict comparison with zero | all ways give the same sign |
