# R3 review of the Codex revision `ed9c3bc`

Reviewed object: `ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781`, requested in [docs/r3/HANDOFF.md](../../docs/r3/HANDOFF.md). The files in `hh/pulse`, `tools/r3` and `examples/r3` are the same in main `cd9bac4`.

**Exposure.** This is not a blind review. I wrote my own R3 solver (`validation/artery.py`, pull request 20) before this revision, and the Codex agent used some of its results. For this review I have read `hh/pulse`, the protocol, the handoff and the published summaries. My solver, the steady solution, the linear solution and the simple wave used below are my own.

## Verdict

**No error was found in the parts that I checked.** Both solvers agree within 1e-6 of the wave range on the same problems. The handoff asks for more than this. The open items are listed below, so this is **not a complete review of the revision**.

| Check | Status | Result |
|---|---|---|
| K1 pins | met | head, clean checkout and all five digests |
| K2 steady flow | met | six cases, largest relative difference 2.1e-12 |
| K3 linear waves | **missed** | 105 combinations and two drives agree within 3.5e-15; my low-frequency limit was wrong |
| K4 nonlinear waves | met | flow drive, pressure drive and carotid: at most 8.9e-7 of the range, 2.7e-7 on finer grids |
| K5 carotid benchmark | met | sixteen error measures differ by at most 0.0001 percentage points; without the 55 ms the flow error is 35 times larger |
| K6 volume | met | defect 9.5e-10 of the inflow; three injected faults give 0.15 to 2.0 |
| K7 clock | met | see below |
| K8 sensors | met | rank 1 of 2, 2 of 2, 2 of 3 |
| K9 rest and pulse | **missed** | rest is exact; the pulse error is 6.1 %, 1.0 % and 0.13 % on 1600, 3200 and 6400 cells |

Numbers: [results/r3_review.json](results/r3_review.json). Program: [validation/r3_review.py](../../validation/r3_review.py). About one minute, offline.

**The two missed criteria are mine, not Codex's.**

- **K3.** I expected bed plus pipe resistance at 0.01 Hz within 1 %. The deviation is 3.1 % for the longest pipe, because I forgot the compliance of the pipe. With it, the deviation is 0.02 %.
- **K9.** A limit of 1 % was too strict for 1600 cells, which give only ten cells per pulse width. The observed orders are 2.6 and 2.9, and the finest registered grid meets the limit.

## Clock: what one harmonic cannot show

Mean and first harmonic of a bed (4, 8, 0.12), flow clock 5 ms late.

| Assumed delay, ms | Error of C | Misfit of the data used | Error at 2 Hz | Error at 7 Hz |
|---:|---:|---:|---:|---:|
| −5 | +27.3 % | 2e-16 | 9.1 % | 42 % |
| 0 | +12.05 % | 2e-16 | 4.5 % | 21 % |
| 2.5 | +5.7 % | 1e-16 | 2.3 % | 11 % |
| 5 (true) | 0 | 1e-16 | 0 | 0 |
| 10 | −9.7 % | 2e-16 | 4.6 % | 22 % |

A perfect fit says nothing about the delay. A known second harmonic raises the local rank from 3 to 4. The value 12.05 % confirms the number that Codex published for R2.

## Table VI, page 20

The handoff asks for the STM diastolic flow entry. My table held 12.95, the author copy read by Codex has 2.95, and the curves give 2.9476. The error was in my third-party source. It is corrected in version 1.1.0 of my reference ([R3.md](R3.md)). The publisher's page was not reachable, so I did not see the page myself.

## Checks of the handoff that were not performed

| Item | Reason |
|---|---|
| Full replay of the 40 archives, 38 estimates and 14 exports | not run; I compared selected cases |
| Case A with friction, all four grids, time-only refinement and the decay law | only the inviscid pulse was checked |
| Low, matched and high pure resistances, echoes | not run |
| Archive windows, equal rows against equal times on the **original** files, circular permutation | the original archive was not downloaded; my copy comes from a third party and has no complete period from 0 ms |
| Equation (10) and other normalisations | not run |
| Case C: all gain and phase budgets, drift of the observation clock | not run |
| Paired-noise study with two sensors, failed starts, parameter bounds | not run, optional in the handoff |
| Offline page, browsers and CSV exports | not run |
| Windows byte comparison | not possible here |

## Criteria fixed before execution

Committed before the comparison program was run.

| Check | Expected outcome |
|---|---|
| K1 pins | the five frozen files in Git have the SHA-256 values of the handoff |
| K2 steady flow | pressure drop of the nonlinear pipe agrees with my own integration of the differential equation within 1e-8 |
| K3 linear waves | pressure and flow at both ends agree with my transmission-line solution within 1e-9 for five lengths and seven frequencies; at 0.01 Hz the input impedance is the bed plus the pipe resistance within 1 % |
| K4 nonlinear waves | both solvers agree within 0.5 % of the wave range for flow drive, pressure drive and the carotid case; the difference falls when both grids are refined |
| K5 carotid benchmark | at +55 ms all sixteen error measures of the two solvers differ by less than 0.05 percentage points; without the offset the flow error is at least five times larger |
| K6 volume | my own quadrature of the recorded end values closes within 1e-4 of the inflow; a missing capacitor, a reversed boundary flow and a factor of a million are all detected |
| K7 clock | for every assumed delay from −5 to +10 ms, mean and first harmonic are reproduced exactly by another set of parameters; the local rank is 3 with one harmonic and 4 with two; the 7 Hz prediction of the alternatives differs |
| K8 sensors | wave speed and delay: one sensor gives rank 1, two sensors on one clock rank 2, two sensors on two clocks rank 2 of 3 |
| K9 rest and pulse | a resting state stays at rest within 1e-16 m³/s; the inviscid pulse agrees with my exact simple wave within 1 % of its peak |
