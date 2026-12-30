// Reproducible build: src/ + examples/ -> index.html (one file, no network access).
//   node build.mjs          write index.html
//   node build.mjs --check  fail if the committed index.html is out of date
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';
import { flowCss } from './src/contract.js';

const here = dirname(fileURLToPath(import.meta.url));
const read = (...path) => readFileSync(join(here, ...path));
const provenance = JSON.parse(read('src', 'provenance.json'));
for (const [name, expected] of Object.entries(provenance.files)) {
  const actual = createHash('sha256').update(read('..', name)).digest('hex');
  if (actual !== expected) throw new Error(`${name} changed: ${actual}. Review it, then update src/provenance.json.`);
}

const result = await build({
  absWorkingDir: here,
  entryPoints: ['src/main.js'],
  bundle: true,
  format: 'iife',
  target: 'es2022',
  minify: true,
  charset: 'utf8',
  legalComments: 'inline',
  write: false,
  define: {
    BENCHMARK_CSV: JSON.stringify(read('..', 'examples', 'renal.csv').toString('utf8')),
    BENCHMARK_SUMMARY: JSON.stringify(read('..', 'examples', 'summary.json').toString('utf8')),
    PROVENANCE: JSON.stringify(provenance),
  },
});
const licence = `/*! HealthHub viewer. Bundles three.js ${JSON.parse(read('node_modules', 'three', 'package.json')).version}.\n${read('node_modules', 'three', 'LICENSE').toString('utf8').trim()}\n*/\n`;
const script = (licence + result.outputFiles[0].text).replace(/<\/script/gi, '<\\/script').replace(/<!--/g, '\\x3C!--');
const ramp = Array.from({ length: 13 }, (_, i) => flowCss(i * 1.5)).join(', ');
const style = read('src', 'styles.css').toString('utf8').replace('{{RAMP}}', () => ramp);
const hash = (text) => `sha256-${createHash('sha256').update(text, 'utf8').digest('base64')}`;
const values = { SCRIPT_HASH: hash(script), STYLE_HASH: hash(style), STYLE: style, SCRIPT: script };
const html = read('src', 'template.html').toString('utf8').replace(/\{\{(\w+)\}\}/g, (_, key) => values[key]);

const target = join(here, 'index.html');
if (process.argv.includes('--check')) {
  if (readFileSync(target, 'utf8') !== html) {
    console.error('index.html is out of date; run npm run build');
    process.exit(1);
  }
  console.log('index.html matches the sources');
} else {
  writeFileSync(target, html);
  console.log(`index.html ${(html.length / 1024).toFixed(0)} KiB`);
}
