// Opt-in resource policy for Playwright 1.63.0 on the reviewed HealthHub viewer.
// Preload only for the pinned browser.mjs. No changes to assertions, the page,
// timers, Chromium flags or test selection. Waiting is before context creation.
'use strict';
const {resolve} = require('node:path');

if (process.env.HH_VIEWER_TEST && process.argv[1] &&
    resolve(process.env.HH_VIEWER_TEST) === resolve(process.argv[1])) {
  const assert = require('node:assert/strict');
  const {createHash} = require('node:crypto');
  const {readFileSync} = require('node:fs');
  const {chromium} = require('playwright');

  const sha = createHash('sha256').update(readFileSync(process.argv[1])).digest('hex');
  assert.equal(sha, '43e1a07f06a9c5a93645f3715c3f3e8fdc8dda707e5891f6950eacc96808119a');
  assert.equal(require('playwright/package.json').version, '1.63.0');
  const limit = Number(process.env.HH_VIEWER_CONTEXTS);
  assert.ok([1, 2, 3].includes(limit), 'set HH_VIEWER_CONTEXTS to 1, 2 or 3');
  const waiting = [];
  let open = 0, peak = 0, created = 0, closed = 0;
  function acquire() {
    if (open < limit) {
      open++;
      peak = Math.max(peak, open);
      return Promise.resolve();
    }
    return new Promise(resolveSlot => waiting.push(resolveSlot));
  }
  function release() {
    if (waiting.length) waiting.shift()();
    else open--;
  }

  const launch = chromium.launch.bind(chromium);
  chromium.launch = async opts => {
    const executablePath = process.env.HH_CHROMIUM;
    const browser = await launch(executablePath ? {...opts, executablePath} : opts);
    const create = browser.newContext.bind(browser);
    browser.newContext = async settings => {
      await acquire();
      try {
        const context = await create(settings);
        created++;
        context.once('close', () => { closed++; release(); });
        return context;
      } catch (e) {
        release();
        throw e;
      }
    };
    return browser;
  };
  process.on('exit', () => {
    const summary = {sha, limit, peak, created, closed, queued:waiting.length, active:open};
    const result = JSON.stringify(summary);
    if (process.env.HH_VIEWER_CONTEXT_LOG) {
      require('node:fs').writeFileSync(process.env.HH_VIEWER_CONTEXT_LOG, result + '\n', {flag:'wx'});
    }
    if (created === 0 || closed !== created || peak > limit || waiting.length || open) {
      process.exitCode = 1;
    }
  });
}
