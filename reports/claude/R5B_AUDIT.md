# R5B audit: can pressure history forecast the next beat's flow?

State of 2027-01-02. Synthetic signals only. **All animal recordings stayed sealed.**

| | Commit |
|---|---|
| Baseline, main | `cd9bac4d992f52e441dbd86bea7f15714ae5aa3e` |
| Repair, pull request 24 | `4e72977b8b75880c687cfcf0efef18686b3d9009` |
| **Independent freeze** | `b73b4f18208990a2202218b0046685b39a9a6a3c`, pushed 15:50 UTC |
| Codex R5B candidate | **PENDING**: no branch, pull request or file existed at the freeze or at the end of this audit |

## Verdict

**The challenge is ready and works on synthetic systems. Whether a real kidney carries such a state is not answered, and cannot be answered from pressure and flow alone.**

- **The positive control passes.** With a store of 0.9 to 1.8 s, a gain over the strong baseline was declared in 24 of 24 studies, and a carried state in 24 of 24.
- **No false statement in the six systems without a slow store.** 0 of 24 studies each. With 24 studies the true rate could still be up to 11.7 % (95 % limit) for each system.
- **The same result appears without any vascular store.** Two slow sensors on a pure resistance give a declared gain in 23 and a declared state in 24 of 24 studies. Attributing it to physiology would be wrong every time.
- **No forecast was ever rewritten**, in 384 comparisons with altered futures. Both deliberate leaks were caught.

A candidate has not been tested. This audit therefore gives **no approval** of any R5B result.

## 1. Primary result on withheld cases

One run at the freeze commit, offline, on 1,152 units that had not been generated before. 24 studies of six units per system. Question, margin (5 % less squared error), coverage rule and limits are those of the [protocol](R5B_PROTOCOL.md).

| System | Gain declared | State declared | Mean gain over `strong` | Against reset | Against no store | Frozen limit |
|---|---:|---:|---:|---:|---:|---|
| `storage`, positive control | 24/24 | 24/24 | +0.205 | +0.379 | +0.395 | met |
| `instrument`, slow sensors, no store | 23/24 | 24/24 | +0.214 | +0.378 | +0.403 | met |
| `storage_fast`, 15 to 30 ms | 0/24 | 0/24 | +0.002 | 0.000 | −0.009 | met |
| `forcing`, shared forcing | 0/24 | 0/24 | +0.022 | +0.002 | 0.000 | met |
| `innovation`, unpredictable changes | 0/24 | 0/24 | +0.018 | +0.012 | +0.011 | met |
| `clock`, common jitter | 0/24 | 0/24 | −0.014 | −0.002 | +0.003 | met |
| `drift` of the resistance | 0/24 | 0/24 | **+0.077** | +0.022 | +0.022 | met |
| `abrupt` change after the cutoff | 0/24 | 0/24 | 0.000 | 0.000 | 0.000 | met |

Coverage was complete in all units: 229,797 eligible beats, none missed, late or false, no ledger fault. The secondary outcome, 300 ms after the trigger, gives mean skills within 0.012 of these.

**Most important weakness.** With a drifting resistance the store model is on average 7.7 % better than the strong baseline. That is above the margin. It was not declared only because the units scatter widely. With about 45 units per study instead of six, a gain would be declared, although there is no store. The comparison with the reset model stays at +0.022 and protects the statement about state, but only by a moderate distance. **A gain over the baseline is no evidence of memory.**

**Most of the error is the unknown next pressure, not the bed.** Root mean square error in 10⁻³ mL/s, mean over both channels and 144 units. The last column is a diagnostic that is given the true coming pressure and beat length.

| System | Training mean | `strong` | No store | Reset | Continuous | True pressure given |
|---|---:|---:|---:|---:|---:|---:|
| `storage` | 168 | 98 | 113 | 111 | **87** | 15 |
| `instrument` | 166 | 97 | 111 | 109 | **85** | 14 |
| `storage_fast` | 70 | 34 | 34 | 34 | 34 | 10 |
| `forcing` | 51 | 12 | 12 | 12 | 12 | 6 |
| `innovation` | 60 | 60 | 60 | 60 | 60 | 60 |
| `clock` | 7.7 | 6.8 | 6.9 | 6.9 | 6.9 | 6.1 |
| `drift` | 92 | 75 | 73 | 73 | 72 | 71 |
| `abrupt` | 150 | 140 | 140 | 140 | 140 | 140 |

So a reconstruction with the measured pressure of the beat can look five times better than the best honest forecast of the same system. Results of the two kinds must not be compared. MAE and bias for every model, channel and horizon are in [r5b.json](results/r5b.json).

## 2. The five falsification tests

| Test | Status | Result |
|---|---|---|
| F1 identical prefixes | PASS | 384 of 384 earlier ledgers byte-identical for changed values, timing, length and gaps, one sample and chunks, full and resumed runs. A leak of one later sample was caught in all 18 cuts right after a trigger, a leak of the beat length in all 24 |
| F2 detectors | PASS | online marks before sample 6,297 stay; the offline detector moves 6,200 to 6,300, its half-count edge from 6,200 to 6,500 |
| F3a memory formula | PASS | `(1 - exp(-N h/u)) / (N expm1(h/u))` agrees with simulation within 2.1e-14 |
| F3b memory sweep | PASS | see below |
| F4 mechanisms | PASS | section 1 |
| F4b sensors or store | PASS | the transfer functions agree within 8e-16 and the sampled readings within 2e-6: not separable |
| F5a harness | PASS | the reference gives the same ledger in its own process, sample by sample and in chunks |
| F5b candidate | **PENDING** | nothing to test |

**When can a state be seen at all?** Share of the initial store left in the mean flow of the next 300 ms, and skill against the reset model:

| Time constant | Share left | Skill at 2 % noise | Skill at 20 % noise |
|---:|---:|---:|---:|
| 0.03 s | 10 % | +0.007 | −0.001 |
| 0.1 s | 32 % | +0.059 | +0.011 |
| 0.3 s | 63 % | +0.222 | +0.124 |
| 1 s | 86 % | +0.411 | +0.278 |
| 3 s | 95 % | +0.417 | +0.296 |

With 60 % noise the skill at 1 s falls to +0.083. For comparison, the R5A fits to one animal have `u = Rp Rd C / (Rp + Rd)` of about 0.13 and 0.16 s. **A state this fast lies at the edge of what this outcome can show:** between the rows for 0.1 and 0.3 s, so a skill somewhere between +0.01 and +0.22 depending on the noise. A null result on real data would then say little about memory.

## 3. Checks of the challenge itself

- 26 contract tests in `validation/test_forecast.py`. Twelve deliberate mutations of the code were all detected, two of them only after I had added tests, before the freeze.
- 48 withheld units were repeated with NumPy 2.3.5 and SciPy 1.16.3 instead of 2.6.0 and 1.18.1. All skills agree within rounding of the stored values (5e-7).
- The withheld seeds are released now: [r5b_withheld.json](results/r5b_withheld.json), SHA-256 `79e7eaaf…49cad` as frozen. They are no longer secret and must not be used as withheld cases again.
- Compact results with every unit: [r5b.json](results/r5b.json).

## 4. How a candidate will be tested

1. Record its full commit SHA. Its withheld seeds follow from that SHA and the frozen digest, so nobody can know them earlier.
2. Inspect its entry points, then run it as a separate process that receives pressure **one sample at a time** ([forecast_adapter.py](../../validation/forecast_adapter.py) describes the messages). No flow after the cutoff is ever sent.
3. Require: no protocol error, no change of earlier records with other futures, no ledger fault. Then report gain and state per system, at the candidate's own trigger times.

```bash
python validation/forecast_study.py --out build/claude/r5b-candidate --candidate "COMMAND" --candidate-head FULL_SHA
```

The reference process itself was sent through this path and passed. A candidate that used the last value of each message was caught.

**If Codex has already started R5B:** please do not adapt it to this challenge after reading it, or state what was adapted.

## 5. Limits

- I chose the systems, the parameter ranges and the noise. The rates hold for them only.
- The reference models know the class of the positive control: one store, linear, constant parameters. A real bed may have several stores or regulation.
- The detector was written for pulses like the synthetic ones and never failed here. That says nothing about arrhythmia or artefacts.
- Exposure to R5A and to one animal's summaries is disclosed in the protocol.
