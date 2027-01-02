# Independent verification suite

Checks the synthetic bilateral renal benchmark and the anatomical assets without
using the primary implementation. References are derived from docs/MODEL.md; see
`reports/claude/DERIVATION.md`. Python 3.11 or later, standard library only unless a table entry
says otherwise.

## Run

```bash
python validation/check.py --csv examples/renal.csv --summary examples/summary.json --out build/claude/audit-01
python -m unittest discover -s validation -p "test_*.py" -v
```

Everything at once, in parallel, with optional prerequisites:

```bash
python validation/reproduce.py --out build/claude/full-01 [--candidate DIR] [--sources DIR] [--experiments FILE] [--bpy PYTHON] [--svzerod PYTHON] [--svoned FILE] [--ct DIR] [--vmtk PYTHON] [--viewer]
```

Output directories must be new or empty, so earlier evidence is never overwritten.

The last lines give a verdict for the stages that ran and, separately, the readiness.
Readiness is COMPLETE only if every stage ran and no test was skipped. A PASS with
readiness INCOMPLETE is not an approval.

## Programs

| File | Purpose |
|---|---|
| `check.py` | audit of `renal.csv` and `summary.json` |
| `convergence.py` | 60, 120, 240, 480 steps; `--with-primary` adds the primary as a black box |
| `experiments.py` | constant drive, exchange, translation, extremes, rejection |
| `fault_injection.py` | 42 defects and 6 controls through the real command line |
| `atlas_check.py` | metadata, official tables, OBJ and GLB geometry, bindings, frames; `--scope body` audits all 2,234 source meshes |
| `blend_inspect.py` | read-only `.blend` inspection; needs `pip install bpy==5.3.1` on CPython 3.13 |
| `cross_audit.py` | recomputes the statistics in `examples/experiments.json` |
| `crosscheck_svzerod.py` | third-party check; needs svZeroDSolver |
| `identifiability.py` | which measurements determine Rp, Rd and C |
| `regulation_study.py` | R1: pressure-dependent resistance and autoregulation, eleven experiments |
| `bayes_study.py` | R2: posterior intervals for Rp, Rd and C, their coverage and typical failures, ten experiments, about one minute on four cores |
| `artery_study.py` | R3: one elastic artery coupled to the RCR bed, nine experiments; needs NumPy, about half a minute on four cores |
| `boileau.py` | R3: two published artery benchmarks; `--source` rebuilds the stored data; needs NumPy |
| `crosscheck_svoned.py` | R3: third-party check; needs a svOneDSolver executable and NumPy |
| `ct_fetch.py` | R4: downloads the public CT series of `data/idc_ct.json`, about 7 GB; needs NumPy and pydicom |
| `lumen_study.py` | R4: centreline and lumen radius of 24 renal arteries, nine experiments; needs NumPy and SciPy, about three minutes on four cores |
| `lumen_review.py` | R4: offline page for the human check |
| `crosscheck_vmtk.py` | R4: third-party check; needs vmtk |
| `renal_pulse.py` | R5: array mathematics for pressure and flow, tested on synthetic signals; its record operations are closed; needs NumPy and SciPy |
| `record_access.py` | the closed gate for animal recordings, access policy 1.1.0 |
| `reproduce_audit.py` | one offline command for the audit of 2027-01-02 (R2 to R5B) |
| `forecast_study.py` | R5B: synthetic forecasting challenge, frozen on 2027-01-02, see `reports/claude/R5B_PROTOCOL.md`; needs NumPy and SciPy. Its `--candidate` is superseded: it accepts a candidate without any forecast |
| `candidate_rounds.py` | R5B: evaluation of a candidate by commitment and reveal, see `reports/claude/R5B_AMENDMENT_1.md`; `smoke` tests the interface on public cases; needs NumPy, SciPy and Linux |
| `candidate_evaluation.py`, `candidate_process.py` | R5B: six separate outcomes, and the closed box around a candidate |
| `candidate_examples.py` | R5B: adversarial and compliant synthetic candidates for the tests |
| `forecast_adapter.py` | R5B: how a candidate process receives pressure and returns sealed forecasts |
| `forecast_summary.py` | R5B: compact record of a run, or `--check` against the stored one |
| `r5a_review.py` | independent review of R5A from its protocol and published summaries; needs NumPy and SciPy |
| `r3_review.py` | review of the Codex artery solver; `--checkout` of the revision; needs NumPy and Numba |
| `r4_records.py`, `strict_json.mjs` | strict JSON copies of the R4 records and both endpoint conventions |
| `self_intersection.py` | exact self-intersection count of the source meshes; needs NumPy, about two minutes on four cores |
| `fixtures.py`, `blend_fixture.py` | synthetic, labelled test assets |

Shared modules: `spec.py` (contract constants), `analytical_reference.py`,
`discrete_reference.py`, `conservation.py`, `dataset.py`, `mesh.py`, `regulation.py`,
`bayes.py`, `artery.py`, `lumen.py`, `forecast_cases.py`, `forecast_reference.py`,
`forecast_score.py`.
`primary_driver.py` is the only file that starts the primary solver; no reference
module imports it. `r3_review.py` loads `hh.pulse` and `reproduce_audit.py --replay` starts
`hh.r5a`, both only as the object under review.

## Exit status

| Program | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| `check.py` | all checks passed | a check failed | unusable input or output directory | |
| `atlas_check.py` | all checks passed | a check failed | unusable arguments | something is BLOCKED |
| `blend_inspect.py`, `crosscheck_svzerod.py`, `crosscheck_svoned.py`, `crosscheck_vmtk.py`, `lumen_study.py`, `r3_review.py` | passed | failed | output exists | tool or data missing |
| others | passed | failed | unusable arguments | |

`renal_pulse.py` always ends with status 4 and one JSON line on stderr: every record
operation is closed.

Statuses are PASS, FAIL, WARN, BLOCKED_ASSET, BLOCKED_TOOL, NOT_RUN and
NOT_APPLICABLE. A missing prerequisite never becomes a pass. Error codes are listed
in `CODES` of `check.py` and `atlas_check.py`.

## Data sources

`data/uberon_renal.json` quotes eight terms of the UBERON ontology (CC BY 3.0),
with commit and digest.

`data/carotid_openbf.json` holds the inflow and the stored results of the carotid
case of openBF, Apache License 2.0, full text in `data/LICENSE.openBF`.

`data/boileau2015.json` holds the three-dimensional reference solutions and the
error measures of six codes from the data supplement of Boileau et al. 2015
(doi:10.1002/cnm.2732, data CC0), read from a public copy named in the file.

`data/idc_ct.json` lists the CT series used for R4 with identifiers, licence
(CC BY 3.0 or 4.0), DOI and digest. The images are de-identified, come from the NCI
Imaging Data Commons and are not stored in this repository.

`data/rabbit_renal.json` is public metadata of doi:10.6084/m9.figshare.29737739: file
names, sizes, digests and the split into one development and five confirmation animals.
It is kept unchanged because the main branch pins its digest. Its sentence about
downloading for analysis is historical: since access policy 1.1.0 no recording, mark or
cached copy may be requested or opened (corrected 2027-01-02).
