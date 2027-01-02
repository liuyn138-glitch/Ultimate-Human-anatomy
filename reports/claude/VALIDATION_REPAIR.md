# Validation repair, checkpoint A

2027-01-02. Branch `claude/healthhub-validation-repair`, based on main `cd9bac4d992f52e441dbd86bea7f15714ae5aa3e` (after PR 23). Work was done in an Anthropic-hosted cloud session. No animal recording, mark or cached copy was requested, opened, listed or hashed for this work. Only `validation/` and `reports/claude/` changed.

## Result

| Defect on main | State |
|---|---|
| `validation/renal_pulse.py` could still download and read a recording of rabbit 716 | closed |
| 9 of 12 fault-injection tests never started | repaired, 12 of 12 run and pass |
| The suite could print `PASS` while stages were missing | the summary now states readiness separately |

This is a software repair. It changes no scientific result and opens no data.

## 1. Record access

`fetch()`, `load()`, `pilot()` and `main()` refuse before they look at an argument. The gate is `validation/record_access.py`.

- **Direct calls** raise `RecordAccessClosed` with the reason of the main branch: *record access suspended pending licence clarification (R5A access 1.1.0)*. It is neither an `OSError` nor a `ValueError`, so no handler for missing files can swallow it.
- **The command** prints one JSON line on stderr and ends with status 4. It does so before it imports `argparse`, NumPy or SciPy, so no argument is parsed.
- **There is no switch.** No option, environment variable or configuration file opens it.

The array mathematics is unchanged. The checks of layout and digest that used to sit inside `load()` and `fetch()` are now `recording()` and `verified()`; they accept values in memory only.

Three permissions are kept apart: reading the development recording, opening the confirmation animals, and scientific readiness. None is granted. [R5_PLAN.md](R5_PLAN.md) states this at the top and no longer contains commands that obtain data.

**How it was tested**

- Sentinel arguments fail on any conversion, comparison, joining or formatting. Twenty-eight functions for files, folders, hashes and the network are replaced by tripwires.
- The command runs under an audit hook that reports every look at the disk or the network except loading Python source.
- Unguarded fakes prove that the tripwires work: seven in-process and five as commands. They only meet sentinels and empty temporary folders.
- In an isolated copy, eight mutations of the gate were all detected, and the unchanged control passed.
- The policy file and the reason string of the main branch are read as data and compared. No production module is imported.

Two old tests were replaced because they expected the forbidden behaviour: `test_only_the_development_animal_is_opened` expected an attempted fetch, and `test_changed_file_is_refused` expected a file read. They were not run for this work.

**Not covered**

- Commit `5a3c58b` in the history still contains the open functions. `tools/r5a/legacy.py` on main imports that version in a separate checkout and says it only calls the array functions. Requested change for the owner of `tools/`: refuse this import as well, or confirm that the separate checkout has no network access.
- `validation/data/rabbit_renal.json` keeps an outdated sentence about downloading. It is unchanged because main pins its digest.

## 2. Fault-injection suite

**Cause.** `setUpClass` and one test hashed every entry of `examples/`. Since `examples/r3/` and `examples/r5a/` exist, the first directory stopped the class with `IsADirectoryError`. unittest reports this as one error, while nine tests silently never start.

**Repair.** Both places now use `validation/snapshot.py`. It hashes regular files recursively by relative POSIX path in a fixed order.

| Entry | Treatment |
|---|---|
| Regular file | SHA-256 of the content |
| Directory | recorded, so an added or removed empty one is noticed |
| Link inside the directory | recorded with its target text, never followed |
| Link that leaves the directory, also through a chain | refused |
| Pipe, socket, device | refused without being opened |
| Root that is a link, a file or missing | refused |

The assertion that inputs stay unchanged is kept and now covers the subdirectories. No example was moved and no failure is suppressed. The failing tests were committed before the repair.

## 3. Counts

Tested commit `8564fe64af8eb0b6c2ad22bae79797f4ba8cdd4c`; only this report, the status page and the evidence file changed afterwards.

| Suite | main `cd9bac4` | This branch | Exit |
|---|---|---|---:|
| Fault injection | 12 found, 3 run, **9 never started**, 1 class error | 12 run, 12 pass | 0 |
| All of `validation/` | 167 found, suite fails | 189 run, 189 pass, 0 skipped | 0 |
| Viewer, Node | not run here, same code | 15 pass | 0 |
| Main's own `tests/` | 266 pass | 266 pass | 0 |

167 − 2 replaced + 24 new = 189 unique test names. The results of R1, R2 and R3 are byte-identical to the archived files.

Stages executed, skipped and pending are listed separately:

- **Executed and passed:** every unit test module, `audit`, `convergence`, `cross_audit`, `experiments`, `faults`, `identifiability`, `r1`, `r2`, `r3`, `svzerod`, `svoned`, and the three viewer stages with 27 browser checks. Two unit tests inspect synthetic Blender scenes with Blender 5.3.1.
- **Failed:** none.
- **Skipped tests:** none.
- **Pending:** `r4` and `vmtk` need CT volumes, which were not supplied or downloaded for this assignment. `scene` and the full `atlas` check need release files.

Readiness is therefore **INCOMPLETE**. This is not an approval of a release.

The earlier statement "167 tests passed" described the old branch before `examples/` had subdirectories. It never held for the integrated main.

## Reproduce

Offline, Python 3.11 or later with NumPy and SciPy:

```bash
python -m unittest discover -s validation -p 'test_fault_injection.py' -v
python -m unittest discover -s validation -p 'test_renal_pulse.py' -v
python -m unittest discover -s validation -v
node --test viewer/test/*.test.mjs
```

The counts with unique test names are in [repair_tests.json](results/repair_tests.json).
