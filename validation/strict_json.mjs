// node validation/strict_json.mjs HISTORICAL STRICT: independent check of a strict copy.
// Reads the historical text with its own small scanner, so that no value passes through Python.
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";

const [, , historical, copy] = process.argv;
const text = readFileSync(historical, "utf8");
const strict = JSON.parse(readFileSync(copy, "utf8"));

let refused = false;
try { JSON.parse(text); } catch { refused = true; }

// Replace bare NaN and Infinity outside strings by a marker object.
let out = "", found = 0;
for (let i = 0; i < text.length;) {
  if (text[i] === '"') {
    let j = i + 1;
    while (text[j] !== '"') j += text[j] === "\\" ? 2 : 1;
    out += text.slice(i, j + 1);
    i = j + 1;
    continue;
  }
  const token = /^(NaN|-?Infinity)/.exec(text.slice(i, i + 9));
  if (token) { out += `{"__nonfinite":"${token[0]}"}`; found += 1; i += token[0].length; } else { out += text[i]; i += 1; }
}
const original = JSON.parse(out);

const replaced = new Map(strict.replaced.map((r) => [r.path, r]));
const problems = [];
let values = 0, nulls = 0;
const escape = (k) => String(k).replaceAll("~", "~0").replaceAll("/", "~1");
function compare(a, b, path) {
  if (a && typeof a === "object" && "__nonfinite" in a) {
    nulls += 1;
    const r = replaced.get(path);
    if (b !== null || !r || r.was !== a.__nonfinite || r.value !== null || !r.reason) problems.push(path);
  } else if (a && typeof a === "object") {
    if (!b || typeof b !== "object" || Array.isArray(a) !== Array.isArray(b) || Object.keys(a).join("\n") !== Object.keys(b).join("\n")) { problems.push(path); return; }
    for (const k of Object.keys(a)) compare(a[k], b[k], `${path}/${escape(k)}`);
  } else {
    values += 1;
    if (!Object.is(a, b)) problems.push(path);
  }
}
compare(original, strict.data, "");
const sha256 = createHash("sha256").update(text.replaceAll("\r\n", "\n")).digest("hex");
if (sha256 !== strict.source.sha256) problems.push("source digest");
if (nulls !== replaced.size || nulls !== found) problems.push("count of replaced values");
console.log(JSON.stringify({ historical_refused_by_JSON_parse: refused, values_preserved: values, replaced: nulls, problems }));
process.exit(problems.length ? 1 : 0);
