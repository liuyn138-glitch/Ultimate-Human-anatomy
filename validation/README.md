# Independent verification suite

Checks the synthetic bilateral renal benchmark and the anatomical assets without
using the primary implementation. References are derived from docs/MODEL.md; see
`reports/claude/DERIVATION.md`. Python 3.11 or later, standard library only.

## Run

```bash
python validation/check.py --csv examples/renal.csv --summary examples/summary.json --out build/claude/audit-01
python -m unittest discover -s validation -p "test_*.py" -v
```

Everything at once, in parallel, with optional prerequisites:

```bash
python validation/reproduce.py --out build/claude/full-01 [--candidate DIR] [--sources DIR] [--experiments FILE] [--bpy PYTHON] [--svzerod PYTHON] [--viewer]
```

Output directories must be new or empty, so earlier evidence is never overwritten.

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
| `self_intersection.py` | exact self-intersection count of the source meshes; needs NumPy, about two minutes on four cores |
| `fixtures.py`, `blend_fixture.py` | synthetic, labelled test assets |

Shared modules: `spec.py` (contract constants), `analytical_reference.py`,
`discrete_reference.py`, `conservation.py`, `dataset.py`, `mesh.py`, `regulation.py`,
`bayes.py`.
`primary_driver.py` is the only file that starts the primary solver; no reference
module imports it.

## Exit status

| Program | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| `check.py` | all checks passed | a check failed | unusable input or output directory | |
| `atlas_check.py` | all checks passed | a check failed | unusable arguments | something is BLOCKED |
| `blend_inspect.py`, `crosscheck_svzerod.py` | passed | failed | output exists | tool missing |
| others | passed | failed | unusable arguments | |

Statuses are PASS, FAIL, WARN, BLOCKED_ASSET, BLOCKED_TOOL, NOT_RUN and
NOT_APPLICABLE. A missing prerequisite never becomes a pass. Error codes are listed
in `CODES` of `check.py` and `atlas_check.py`.

## Data source

`data/uberon_renal.json` quotes eight terms of the UBERON ontology (CC BY 3.0),
with commit and digest.
