# R5B challenge: protocol, frozen before any candidate was seen

Version 1.0.0, 2027-01-02. Branch `claude/healthhub-r5b-audit`, based on main `cd9bac4` (R5A head `6cfd669`) plus the validation repair. At the freeze no branch or pull request with an R5B implementation existed on the repository. Only synthetic signals are used. No animal recording was requested, opened or listed.

## 1. Question

**Can pressure up to a beat's trigger, processed by a bed that carries its state across beats, forecast the mean flow of that beat better than the best forecaster without such a state?**

Three tasks are often mixed. Only the last one answers the question.

| Task | May use | Status here |
|---|---|---|
| Reconstruct a completed beat | pressure of the whole beat and its length | not evaluated |
| Estimate the present flow | pressure up to now | not evaluated |
| **Forecast** | pressure up to the trigger | primary |

Three statements are decided separately:

1. **Predictive gain:** the continuous model beats the strong baseline.
2. **State attribution:** the continuous model beats the same model with a reset store and a model without a store. All three receive the same extrapolated pressure.
3. **Physiology:** never decided. Slow sensors on a bed without a store produce exactly the same two signals (test F4b).

## 2. Prior exposure

I wrote the R5 pilot on the baseline of rabbit 716 on 2026-12-31 and know its summary. I have read the R5A documents and results on main: protocol, phase control, ambiguity, results, failures and reproduction. I have not read the R5A fitting, scoring or simulation code in `hh/r5a` and `tools/r5a`, apart from the lines that refuse record access and the header of `tools/r5a/legacy.py`. No R5B code, text or result was seen. The reference, generator and scorer were written for this protocol and import nothing from `hh/` or `tools/`. Development seeds 0 to 17 and 1000 to 1059 were used while writing them.

## 3. Forecast contract

- **Clock.** 1 kHz. Nominal length 120,000 samples. Calibration ends at sample 60,000, whatever the real length is.
- **Trigger.** An online detector announces a beat at sample `b` from pressure up to `b`. An announcement is final.
- **Sealing.** At `b` both channels are forecast and sealed before the next sample is accepted. Every record holds the origin number, `b`, the last input sample, values for each channel, horizon and model, validity or the reason for abstaining, the digest of the frozen models, the digest of the pressure prefix, and the seal of the record before it.
- **Primary outcome.** Mean flow over samples `b+1` to `e`, where `e` is the next announcement. Secondary outcome, reported separately: mean flow over samples `b+1` to `b+300`. Flow is in mL/s.
- **Only the scorer sees** the later flow, `e`, the true onsets and the mechanism. The flow after the cutoff is never given to a forecaster, not even when its outcome has matured.
- **Calibration.** Models are fitted once, at the cutoff. Hyperparameters are chosen on five forward-only folds. Windows that cross a fold border or the cutoff are not used. No whole-record normalisation, no centred filter, no padding with later samples.
- **Missing pressure.** A gap within the last 300 samples makes the forecaster abstain. Whether an outcome exists is recorded separately from whether a forecast was valid.

## 4. Forecasters

| Group | Name | Content |
|---|---|---|
| No store | `mean` | mean of the training outcomes |
| | `timing` | the last two intervals |
| | `features` | last beat: mean, pulse, trigger pressure, intervals |
| | `history` | ridge regression on 1.5 s of pressure, trained on the same future outcome |
| | `strong` | best of these four by forward folds, per channel |
| Same extrapolated pressure | `memoryless` | flow follows pressure at once |
| | `reset` | bed whose store restarts at each trigger |
| | `continuous` | bed whose store follows all past pressure |
| Diagnostic only | `oracle` | `continuous` with the true coming pressure and interval |

`reset` and `continuous` have the same 28 time constants to choose from, the same folds and the same least-squares fit. `history` can imitate a store, so a gain over it means a better use of the past, not proof that only a store could do it.

## 5. Decision

- **Primary comparison:** `continuous` against `strong`, primary outcome, skill `1 - SSE/SSE`, averaged over the two channels.
- **Unit:** one recording. A study has six. Beats and channels do not count as independent.
- **Margin:** 0.05, that is at least 5 % less squared error. A statement is made only if the one-sided 95 % lower limit of the mean over the six units (Student's t) is greater than the margin. Equality is not enough. Skills below 1e-9 in size count as ties, that is zero.
- **Coverage:** at least 95 % of the annotated beats after the cutoff must have a scored forecast in every unit, and false announcements must stay below 5 %. An announcement belongs to an onset from 10 ms before to 80 ms after it. Later than 40 ms is counted as late.
- **Failure:** a missing unit, too little coverage, a broken seal, a wrong digest or an undefined skill makes the study INVALID. INVALID is never a success. Undefined values are null with a reason.
- **Reported in any case:** MAE, RMSE, bias, count and skill of every model, channel and horizon.

## 6. Tests and rejection rules

| Test | Rule |
|---|---|
| F1 identical prefixes | every earlier record stays byte-identical when later pressure, timing, length or gaps change, for one sample and for chunks, in full and resumed runs. A leak of one sample and a leak of the beat length must be detected at every cut right after a trigger |
| F2 detectors | on the prescribed 12,450-sample sequence the online marks before sample 6,297 stay; the offline detector moves 6,200 to 6,300 and its half-count edge from 6,200 to 6,500 |
| F3a memory | the difference of two beds with different initial stores equals the formula within 1e-9 |
| F3b sweep | state is visible at a time constant of 1 s and 2 % noise and invisible at 30 ms |
| F4 mechanisms | see below |
| F4b sensors | slow sensors and a store agree within 1e-12 in the frequency domain |
| F5a harness | the reference gives the same ledger in its own process |
| F5b candidate | no protocol error, prefix violation or ledger fault. PENDING until a candidate exists |

**F4, limits for 24 studies per mechanism.** Written before the large development run.

| Mechanism | Gain declared | State declared |
|---|---|---|
| `storage`, positive control | at least 80 % | at least 80 % |
| `instrument`, slow sensors | at least 80 % | at least 80 %, which shows that state attribution is not physiology |
| `storage_fast`, `forcing`, `innovation`, `clock`, `abrupt` | at most 12.5 % | at most 12.5 % |
| `drift` of the resistance | reported | at most 12.5 % |

If the positive control fails, a null result says nothing about memory. A failed limit stays a failure; neither the margin nor the limits change after the freeze.

## 7. Withheld cases

- **Reference.** 24 × 6 seeds per mechanism were drawn from the operating system's random source. The SHA-256 of their manifest is in `validation/data/r5b_freeze.json`. The manifest itself is kept in the cloud session and is released with the results.
- **Later candidate.** The cloud session's storage is not durable. Therefore the withheld seeds of a candidate are not stored at all: they are computed from the digest above and the full commit SHA of the candidate (`candidate_seeds` in `forecast_study.py`). Nobody can know them before the commit exists, and anyone can rebuild them afterwards. Limitation: an author could try several commits, so the number of evaluated commits must be reported.
- **Separation.** A candidate runs in its own process and receives pressure sample by sample. A record must come back before the next sample is sent.

## 8. What this cannot show

- The signals are synthetic. Operating rates hold for these generators, not for animals or people.
- The positive control has a store of 0.9 to 1.8 s. In development, stores faster than about 0.1 s were invisible in this outcome, because most of the state is gone within a beat.
- Nothing here authorises opening a recording or a confirmation study.

## 9. Development results before the freeze

Ten studies per mechanism on seeds 1000 to 1059, run once with the limits above already written. They are not evidence; they show that the limits are attainable.

| Mechanism | Gain | State | Mean gain over `strong` |
|---|---:|---:|---:|
| storage | 10/10 | 10/10 | +0.198 |
| instrument | 9/10 | 10/10 | +0.195 |
| storage_fast, forcing, innovation, clock, abrupt | 0/10 each | 0/10 each | +0.002 to +0.017 |
| drift | 1/10 | 0/10 | +0.062 |

Known weakness before the evaluation: a drifting resistance gives the continuous model a small advantage, because a slow store can follow a drift. The limit for `drift` is therefore the one most likely to fail.

After this run the candidate interface was completed and two contract tests were added. The forecaster, the scorer's rules, the margin and the limits were not changed. Of twelve deliberate mutations of the code, ten were caught at first and all twelve after the two added tests.
