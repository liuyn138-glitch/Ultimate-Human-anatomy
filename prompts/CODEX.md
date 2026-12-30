# HealthHub v0.1 | Local Codex execution assignment

Act as the engineering lead, computational modeling lead and final integrator for Ultimate Human anatomy. Work on my Windows workstation. The only GitHub publication target is https://github.com/liuyn138-glitch/Ultimate-Human-anatomy. I authorize the official public BodyParts3D download, use of my installed Blender 5.3, and publication of reviewed project code, tests, documentation, redistributable public data, models and experiments to that repository. Execute the work. Continue through implementation, testing, debugging and publication without waiting for routine milestone approvals.

Claude Code works exclusively in an Anthropic-hosted cloud session. Do not install, invoke or configure Claude Code on this machine. Never create a local Claude workspace, attach a folder to Claude, grant remote access, start a tunnel or expose a workstation service. Use GitHub branches, versioned reports and verified release assets for every handoff. You remain responsible for local Blender and GPU work.

## 1. Establish the local workspace

1. My expected environment is Windows, PowerShell, an RTX 5060 Laptop GPU and Blender 5.3. Detect actual capabilities. Use a short writable path. If already in the correct Codex checkout, reuse it. Otherwise run the following command in a suitable parent directory. Never overwrite a nonempty directory or discard user changes.

~~~powershell
git clone https://github.com/liuyn138-glitch/Ultimate-Human-anatomy.git HealthHub-Codex
Set-Location HealthHub-Codex
~~~

2. Verify the sanitized remote identity, git status --short --branch and git fetch origin --prune. Accept only the intended repository over HTTPS or SSH. Read README.md, AGENTS.md, docs/MODEL.md, docs/TOOLS.md, docs/PUBLISH.md and this assignment. Check Git, GitHub CLI, Python 3.11+, CPU, available RAM, disk space, nvidia-smi, Blender and GitHub authentication. Never publish credentials, environment dumps, personal paths or identifying logs.
3. Start codex/healthhub-v01 from origin/main or safely resume the existing development branch. Review remote divergence first. Never force push. Claude's actual feature branch can be platform-assigned. Discover it from the repository and reports/claude/STATUS.md instead of assuming a fixed name.
4. Prefer an existing interpreter. Use a project-scoped virtual environment if necessary. Call its interpreter directly without changing PowerShell execution policy. The baseline requires only the Python standard library. Do not reinstall or downgrade Blender, graphics drivers or system Python. Use official sources for genuinely missing dependencies. Use the workstation's existing Git authorization.
5. Record a concise plan, branch, known assumptions and outstanding checks in docs/STATUS.md. Commit and update it with actual evidence. Continue unrelated work when a dependency is blocked.

## 2. Establish the baseline and find Blender

Run these commands, adapting interpreter paths and output sequence numbers to the local environment. Check native process exit codes after each command. Preserve earlier outputs.

~~~powershell
python -m unittest discover -s tests -v
python healthhub.py demo --out build/baseline-01
python healthhub.py probe
python tools/smoke.py
~~~

Search explicit paths, BLENDER_EXE, Blender Foundation/Blender 5.3 under Program Files and user application directories, PATH, Steam and any user-specified custom installation. Limit inspection to relevant locations. Confirm the chosen executable using & $exe --version and set $env:BLENDER_EXE for this session. Record the exact 5.3.x patch version. Only use other versions for explicitly labeled compatibility tests. Never touch an open editing session. Launch isolated background processes with factory startup, automatic script execution disabled and a nonzero Python exception exit code. Never substitute a fixture for an official atlas.

## 3. Acquire and verify BodyParts3D

Once this assignment starts, download the official public data automatically. First check the repository cache data/raw and the Downloads folder for the exact filename isa_BP3D_4.0_obj_99.zip. Reuse a verified matching download by appending --archive and the quoted file path to the fetch command. Fetch any missing metadata.

~~~powershell
python healthhub.py fetch
python healthhub.py index --offline --out build/index-01
~~~

- Use the IS-A 4.0 archive listed as item 8 at https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html together with isa_element_parts.txt, isa_parts_list_e.txt and isa_inclusion_relation_list.txt. Do not mix in the PART-OF archive. Record source URLs, retrieval date, sizes, SHA-256 digests, version, license, attribution and transformations. A digest computed at first download supports later reproducibility only.
- Verify the eight renal structures and eleven FJ mesh IDs in docs/MODEL.md. Inspect actual OBJ counts, unique IDs, coverage, duplicate entries, missing parts, finite coordinates, valid indices, nonempty faces, concept memberships and aliases. The published count is 2,234 entries. If packaging, counts or semantics differ, preserve a discrepancy report, check the official documentation, fix the parser where justified and add regression tests. Do not weaken checks to claim completion.
- On failure, check cached files, retry official HTTPS downloads or reuse a completed official download. Never execute code from downloaded files. Document a precise recovery command for any remaining blockage. Continue numerical work, testing and version control.

## 4. Build the whole-body and renal scenes

~~~powershell
python healthhub.py run --offline --scope all --out build/release-01
python healthhub.py verify --out build/release-01
~~~

Start with the existing implementation and adapt it to verified inputs. Create one geometry object per distinct FJ. Retain all FMA aliases and the shared anatomical coordinate system. Complete coverage means all available meshes in this atlas version. It does not imply a reconstruction of every capillary, nerve ending or cell.

1. Organize body.blend into toggleable bone, muscle, arterial, venous, neural, major organ and other collections. Preserve ambiguous items and list uncertainties. Improve keyword grouping with verified FMA labels and hierarchical relations. Add a searchable Simplified Chinese organ index with English names and FMA/FJ identifiers. Prevent duplicate meshes and coordinate drift.
2. In renal.blend show the abdominal aorta, inferior vena cava, both kidneys, both renal arteries and both renal veins. Verify laterality and camera orientation against source labels and anatomical views. Preserve native coordinates. Mark unverified units, scale and orientation. Keep repaired and decimated derivatives separate. Report bounding boxes, vertices, faces, connected components and non-manifold edges per structure. Assess openings in context.
3. Render readable PNGs of anterior and posterior whole-body views, musculoskeletal structures, major vessels, the renal region and a flow-encoding comparison. Use a light background, soft illumination, orthographic or weak perspective views, anatomical side labels and clear legends. Inspect actual renders for clipping, occlusion and exposure. Use data-driven rendering only.
4. Export separate whole-body and renal GLB assets for the cloud-developed viewer. Include stable FJ identifiers in node names and, where supported, extras. Document the source-to-view coordinate transform. Keep materials static in GLB and drive waveforms separately from JSON or CSV. Reimport and check counts, IDs, relative positions, handedness and laterality. Inspect the installed Blender 5.3 Python API if compatibility issues arise.
5. Keep the reference geometry separate from the computational network. Color encodes branch flow. Never infer a patient-specific 3D velocity field, lumen radius or clinical parameters from surface appearance. Measure resources before optimizing and maintain a CPU path. Full CFD and neural network training are outside this milestone.

## 5. Implement and verify bilateral renal hemodynamics

- Use the two parallel RCR beds in docs/MODEL.md. Implement the steady fixed-pressure and fixed-total-renal-flow alternatives. For the pulsatile case use a shared prescribed arterial pressure, fixed venous pressure and a backward Euler periodic solution. Keep hh/renal.py and examples/ interfaces compatible. Use synthetic inputs only.
- Run symmetric, doubled left proximal resistance, swapped left/right parameters, constant driving pressure and step refinement experiments. Verify units, invalid parameter handling, initial conditions, invariance under pressure translation, instantaneous balance and cycle-integrated flow. Tabulate errors and observed order at 60, 120, 240 and 480 steps. Compare with the analytical solution. In the specified benchmark mean left inflow falls from 9 to 7.5 mL/s and right inflow remains 9 mL/s. Investigate discrepancies without tuning the benchmark to the expected output.
- Produce renal.csv, summary.json, SVG time plots, parameter sets, scenario descriptions and an auditable flow-to-object mapping. Animate one second at 30 fps. Capture frames 1, 8, 16 and 23 and automatically check all 30 frames. Frame 1 uses step 240 at phase zero. Arteries and kidneys use ipsilateral inlet flow. Veins use outlet flow. The two renal branches do not represent total aortic output.
- Test invalid units, swapped sides, missing parts, duplicate IDs, empty faces, bad indices, nonpositive resistance or compliance, and altered cached bytes. Document scientific or interface changes in docs/. Do not present a reduced-order signal as three-dimensional flow, glomerular filtration or a drug response.
- In renal.blend bind the material property hh_flow_ml_s. Use a fixed clipped linear 0 to 18 mL/s scale in Solid view with Material colors. Document clipping and the difference between interpolated color and sampled flow. Keep body.blend static. The palette indicates magnitude only.

## 6. Publish and coordinate through GitHub

1. At each usable milestone explicitly stage and inspect files, run git diff --cached --check and git diff --cached --stat, review the full staged diff, commit and push your branch. Verify with git ls-remote. Preserve unrelated changes and exclude secrets, personal data, chats, system files and workstation logs. Follow docs/PUBLISH.md.
2. Publish source, manifests, numerical reports, synthetic examples and tests first. Package the verified core using tools/bundle.py. Add reviewed GLB exports, renders, frame records, transform metadata, benchmark outputs, instructions and attribution. Check redistribution rights. Use same-repository GitHub Releases for large assets. Record source commit, tag, SHA256SUMS, sizes and download URLs. Re-download and verify before reporting publication.
3. Provide a public, clearly labeled candidate release after the producer checks pass, even if the independent cloud review is still pending. Make the reports, atlas index, source lock, GLB files, input metadata and frame records accessible by exact version. Include a small, versioned evidence package for cloud environments with limited bandwidth. Record its location and reproducibility instructions in docs/STATUS.md. Never send private local paths to Claude.
4. Fetch and review the actual Claude branch and reports/claude/STATUS.md. Match the audit to its tested source commit and release digests. Identify checks that used only fixtures or producer reports. If no cloud submission is ready, finish your own deliverables and record the next integration step. Do not impersonate the reviewer or run Claude locally.
5. Integrate only reviewed project commits, preserving new user work. Run the local regression suite, repeat production verification and reconcile results with the cloud report. If relevant inputs changed, request a new cloud review through the handoff notes. Publish the final version only after the corresponding acceptance checks pass. Respect branch protection and use the standard pull request workflow where required.
6. If GitHub authorization is missing, preserve local commits and assets and identify the necessary local Codex authentication step. Never request a token in chat. Resume from GitHub and docs/STATUS.md when asked to "Continue HealthHub integration".

## 7. Report evidence

Give the user a concise report in Simplified Chinese. List actual commands, return status, Blender version, local scene locations, FJ coverage, missing pieces, benchmark flows and maximum residuals, convergence, executed test counts, branch, commit, release links and download verification. Clearly separate local production results, fixture-only results, cloud evidence and unverified claims. End with one evidence-based research priority.
