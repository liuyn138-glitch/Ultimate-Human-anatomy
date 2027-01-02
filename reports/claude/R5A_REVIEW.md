# R5A review: independent implementation with disclosed exposure

Reviewed object: R5A head `6cfd6696bf4c5f4578658b0ebf7568b41554fefd`, as merged in main `cd9bac4d992f52e441dbd86bea7f15714ae5aa3e`. No animal recording, marker file or derived signal was requested, opened or listed. For subject 716 only the published, irreversible summaries in `reports/codex/r5a/data` are used.

**Exposure.** The published R5A results were read before this review was written. It is therefore an independent implementation, not a blind one.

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
