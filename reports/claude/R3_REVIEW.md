# R3 review of the Codex revision `ed9c3bc`

Reviewed object: `ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781`, requested in [docs/r3/HANDOFF.md](../../docs/r3/HANDOFF.md). The files in `hh/pulse`, `tools/r3` and `examples/r3` are the same in main `cd9bac4`.

**Exposure.** This is not a blind review. I wrote my own R3 solver (`validation/artery.py`, pull request 20) before this revision, and the Codex agent used some of its results. For this review I have read `hh/pulse`, the protocol, the handoff and the published summaries. My solver, the steady solution, the linear solution and the simple wave used below are my own.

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
