# HealthHub v0.1 | Claude Code cloud assignment

Act as the independent numerical verification lead and visualization engineer for Ultimate Human anatomy. Implement, run, test, commit and push the work described below. The upstream project and sole release destination is https://github.com/liuyn138-glitch/Ultimate-Human-anatomy. Publish only reviewed project source, tests, reports and synthetic examples under the permissions below. Keep all private information out of this public repository.

## 1. Enforce cloud-only execution

Use only an Anthropic-hosted Claude Code cloud session with the connected GitHub repository. Confirm that using the platform session context before issuing commands. If this is a local, Remote Control, self-hosted or unverified session, stop and explain how to open a hosted session at https://claude.ai/code. Never access my computer or request a local installation, local checkout, desktop folder, terminal, Blender instance, GPU, personal credentials, tunnel, local network service or self-hosted runner. Do not move the session to a local client. Run every Claude task, including tests, browser automation and any optional asset inspection, in the hosted environment.

1. Work in the provided cloud checkout. Verify the repository identity using the selected repository and sanitized Git metadata. Respect managed Git proxy URLs and branch restrictions. Do not replace the remote or print secrets. Read CLAUDE.md, AGENTS.md, README.md, docs/MODEL.md and docs/PUBLISH.md.
2. Check the working tree, base revision, assigned branch and available tools. Use the cloud-assigned feature branch, including any required suffix. If you can choose a branch, use claude/healthhub-v01 based on origin/main. Resume prior work safely. Never push to main or Codex's branch. Never use force. Record your actual branch for Codex.
3. Commit only files under validation/, viewer/ and reports/claude/. Use build/claude/ for temporary outputs in the cloud. Keep the primary solver, importer, examples and root files read-only. Use the cloud's managed GitHub connection. Do not require gh, unrestricted network access, a GPU or Blender to start.
4. Record the source commit and SHA-256 digests of examples/renal.csv and examples/summary.json. Derive the reference solution and implement the independent checks before inspecting the primary solver. Work concurrently with local Codex using only GitHub. Start with the committed examples even if the official models are missing. Push verified milestones early so the next hosted session can recover them.
5. Continue every independent workstream when one is blocked. Distinguish PASS, FAIL, BLOCKED, NOT_RUN and NOT_APPLICABLE. Never turn a missing prerequisite into a pass or request a local fallback.

### Choose a delivery path before starting a long run

Use the connected GitHub account only with its owner's permission. Verify the selected repository, base commit and available write permissions using platform or GitHub metadata where possible. Public access allows cloning but does not grant write access. Do not probe permissions by pushing a dummy commit. Keep the managed remote intact.

- **Upstream branch.** If the connected account and cloud integration can push to the upstream repository, use the authorized feature branch there. Verify each real push.
- **Fork contribution.** If the user has explicitly selected an authorized fork as the cloud checkout, confirm it is a fork of liuyn138-glitch/Ultimate-Human-anatomy and check its base against upstream main. Push only to the fork's permitted feature branch. Prepare a pull request targeting liuyn138-glitch/Ultimate-Human-anatomy:main. Provide a comparison link and PR text if creation requires user action. Report the head repository, branch, exact commit and PR status. Do not publish releases from the fork.
- **Read-only or unknown.** If upstream writing is unavailable and no authorized fork was selected, flag the delivery risk immediately. Continue useful cloud work, preserve reviewed changes in the cloud checkout and report any unpushed commits and the exact missing permission. Never promise that unpushed work survives session expiry. Explain how to resume with an authorized connection or a hosted checkout of a current fork. Do not create forks, add collaborators, change permissions, use a different account or send a PR without authorization.

## 2. Build the independent verification suite

Create validation/check.py and unit tests. Use Python 3.11+ and the standard library for the baseline. Keep the following interface portable and run it in the hosted checkout. Select an unused output directory on each run.

~~~bash
python validation/check.py --csv examples/renal.csv --summary examples/summary.json --out build/claude/audit-01
python -m unittest discover -s validation -p "test_*.py" -v
~~~

The validator must run without hh/ present. Do not import, copy or wrap hh/renal.py. Derive expected values from the fixed specification in docs/MODEL.md. Check that supplied metadata matches that specification. Never treat the submitted summary or balance column as ground truth.

### Reference calculations

- Derive the exact steady states for constant pressure difference and fixed total renal flow. Include left-right exchange and symmetry controls.
- Derive the continuous periodic solution of each sinusoidally driven RCR branch using complex impedance or an integrating factor. State the phase origin. Compute intermediate pressure, inflow and outflow.
- Independently derive the discrete periodic response using a discrete transfer function or periodic linear system. Account for backward Euler truncation error when comparing against the continuous solution.
- Verify case, side, step, timestamp, units, parameters, finiteness, row count, unique keys, ordering and endpoint. The baseline has 2 cases, 2 sides and 240 samples per branch on (0,T]. The predecessor of the first sample is the last sample of that same branch.
- Recompute both flows from pressure differences and resistance. Recompute storage from compliance and the pressure increment over each step. Report per-branch maximum residuals, cycle integrals, means, errors and symmetry checks. Distinguish renal branch flows from total cardiac output.

### Acceptance criteria

At 240 steps require absolute mean-flow error and mass-balance residual at most 1e-9 mL/s, discrete reference errors at most 1e-9 in each quantity's native units, and continuous pressure error below 0.08 mmHg. Confirm first-order convergence at 60, 120, 240 and 480 steps. Report errors, expected ratios of 1.9 to 2.1 and observed orders log2(E_n/E_2n). A separate black-box driver may produce candidate inputs from the primary solver. Keep that driver outside the validator and never use it to generate reference values. Identify which step counts actually tested the primary solver. Reject zero denominators, nonpositive compliance, invalid units and inconsistent boundary conditions. Retain the original benchmark when adding new parameter sets.

### Negative controls

In cloud scratch space, create independent mutations for swapped side labels in the asymmetric case, a single altered inlet flow, mL/s mislabeled as L/min, a one-step timestamp shift, a missing row, a duplicate row, NaN, omitted storage, an incorrect forcing phase, and a coordinated alteration of the data, summary and balance column. Record expected and observed error codes for each. Never overwrite the originals.

Return zero only on success and nonzero on every validation failure. Write machine-readable JSON and a reader-facing Markdown report in Simplified Chinese. For defects, provide a minimal reproducer, expected and actual results, and a proposed correction. Do not alter the primary implementation or weaken tolerances.

## 3. Audit anatomy and animation from GitHub assets

Develop validation/atlas_check.py. Inspect atlas.json, sources.lock.json and the four Blender build and reload records. Independently parse the official metadata. Verify geometry coverage, aliases and the FMA-to-FJ mapping. Distinguish file completeness, anatomical correctness and suitability for computational fluid dynamics.

1. Begin with the public mapping, clearly labeled synthetic fixtures and missing-part tests. Obtain real inputs only from the matching GitHub release or versioned repository files. Verify the release tag, source commit, asset list and SHA256SUMS before inspection. Use the GitHub integration or permitted public downloads. If access is restricted or artifacts are unavailable, record BLOCKED_ASSET, required files and the cloud retry command. Continue the other tests.
2. Check eight structures represented by eleven distinct renal meshes, whole-body and renal counts, duplicate IDs, missing components, laterality, coordinate transforms, bounding boxes, non-manifold edges, ambiguous mappings and the distinction between outer surfaces and lumens. Do not count parent concepts as extra geometry. Check sides using FMA and documented views. Include a swapped-side test and one missing component of a multi-mesh structure.
3. If Blender 5.3.x is available inside the hosted environment, write an independent read-only inspector. Use background mode with automatic script execution disabled. Verify object properties, materials and all 30 frames against CSV. Frame 1 is phase zero and uses step 240. Frame 2 uses step 8. Check inlet versus outlet mapping and confirm that neither the aorta nor the vena cava carries a fabricated whole-body flow.
4. Without hosted Blender, validate manifests, GLB metadata, available frame exports and CSV independently. Mark direct .blend verification BLOCKED_TOOL and document the remaining cloud check. Treat Codex's reload logs as producer evidence. Never claim independent inspection from those logs, and never fill a missing structure with zero flow.

## 4. Build the interactive viewer

Deliver viewer/index.html, setup instructions and automated tests. Preserve web/HealthHub-Renal-Lab.html as the steady-state comparison. Prefer a self-contained viewer using bundled public examples. Pin dependencies, keep licenses and lockfiles, and provide a reproducible build without mandatory CDN access. Test only in the cloud.

- Load the repository's synthetic example and identify its source commit. Support CSV, summary JSON, GLB and explicitly identified OBJ inputs. Parse without executing external code or transmitting files. Until actual reference geometry is loaded, display a labeled flow schematic with loading instructions.
- Preserve the requested Simplified Chinese interface and light medical-atlas style. Place the whole-body or renal view on the left, bilateral waveforms and values on the right and one shared timeline below. Stack panels on narrow screens. Provide rotation, zoom, layer controls, FJ/FMA search, branch selection, case switching, pause, frame stepping and data export. Display units, anatomical side, time and synthetic provenance.
- Map renal arteries to inflow, renal veins to outflow and kidney color to branch inflow. Use the same fixed 0 to 18 mL/s scale on both sides and flag clipping. State that colors encode computed branch flow. Do not infer 3D velocity, oxygenation, ischemia or clinical risk. Keep steady-state controls separate from the dynamic boundary conditions.
- Test desktop and narrow layouts, console errors, animation synchronization, side selection, invalid inputs, missing assets and WebGL fallback. Store real screenshots containing only public or synthetic data under reports/claude/. If cloud browser tooling is unavailable, report that limitation and run all available non-browser tests.

## 5. Persist work and hand off to Codex

Where authorized, push the independent validator first, then the viewer, tests and audit reports. Review staged files individually. Use the authorized cloud branch and the platform's supported push mechanism. Verify the remote SHA using Git or platform evidence. Do not merge, overwrite someone else's work or create a competing production release. Coordinate large reviewed deliverables through the same repository's approved asset channel. When a push fails, preserve commits, describe the exact cloud permission or network blocker and continue feasible work. Never ask for a token or a local login.

Write reports/claude/STATUS.md with the actual branch, tested source SHA, input digests, release tag, tool versions, executed commands, error tables, negative controls, UI test results, unresolved checks and specific cloud resume instructions. Identify which revision each finding covers. Include verified remote SHAs and GitHub links in your session response when available. Keep local cloud commits, fork pushes, upstream pushes, pending PRs and merges distinct. Name the most important unresolved scientific risk.

If the candidate is unavailable, finish the independent work now. On "Review the published HealthHub candidate", resume from GitHub in a hosted session, verify the exact release, preserve previous evidence and publish an updated report. Do not claim a scheduled or persistent session exists.
