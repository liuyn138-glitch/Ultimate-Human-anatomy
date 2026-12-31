# HealthHub viewer

`index.html` is the complete viewer in one file. Open it in a current desktop or
mobile browser; no server, installation or network access is needed. The user
interface is in Simplified Chinese.

It shows the synthetic bilateral renal flow benchmark from `examples/`. Until a
reader loads reference geometry, the stage shows a labelled hydraulic schematic of
the RCR equations, which is not anatomy.

## Use

| Task | How |
|---|---|
| Compare cases and sides | 工况, 支路, 着色 at the top |
| Step through the cycle | timeline, ‹ ›, 播放, or click a curve |
| Load another batch | 载入数据: choose `renal.csv` and its `summary.json` together |
| Load anatomy | 载入 GLB / OBJ, or drop files on the stage. OBJ files must be named by FJ ID or carry `# File ID:` |
| Export | 导出 CSV (chosen case and sides), 导出此帧 (one frame as JSON with provenance) |

Frame `f` shows sample `(f-1)*n/30`, and frame 1 shows sample `n` (docs/MODEL.md).
Renal arteries and kidneys use inflow, renal veins use outflow, and both sides share
the fixed 0 to 18 mL/s scale defined for the Blender scenes. The aorta and vena cava
carry no flow. Colour is a scalar branch flow, not a velocity field.

Storage and mass-balance residuals are recomputed in the browser from pressure, flow
and compliance; the columns in the file are not trusted.

## Safety

Files are parsed as data and never leave the browser. The page's content security
policy allows only its own hashed script and blocks all network requests. GLB files
that reference external URIs or need extra decoders are rejected. A part whose
metadata contradict docs/MODEL.md loses its signal binding and is reported.

## Build and test

Requires Node 20 or later. Versions are pinned in `package-lock.json`.

```bash
cd viewer
npm ci
npm run build          # writes index.html
npm run check          # fails if index.html is not what the sources produce
npm test               # data and asset unit tests
npm run test:browser   # Chromium tests; needs playwright 1.63.0 and python3
```

`npm run test:browser -- --out results.json --shots DIR` also stores results and
screenshots. The build refuses to run if `examples/` no longer matches the digests in
`src/provenance.json`; review the new data before updating them.

## Layout

| File | Role |
|---|---|
| `src/contract.js` | identity table, frame mapping, colour scale |
| `src/data.js` | strict CSV and summary adapters, conservation, exports |
| `src/assets.js` | GLB preflight, OBJ parser, identity rules, digests |
| `src/stage.js` | Three.js stage: schematic and loaded surfaces |
| `src/schematic2d.js` | complete 2D fallback without WebGL |
| `src/charts.js` | waveforms with shared time axis |
| `src/main.js` | state and wiring |

Runtime dependency: three.js 0.188.0 (MIT; its licence text is included in
`index.html`). Build dependency: esbuild 0.28.2 (MIT). Reference geometry is not
included. When loaded, credit it as: BodyParts3D, © The Database Center for Life
Science licensed under CC Attribution 4.0 International.
