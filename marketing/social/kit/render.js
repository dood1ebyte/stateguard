#!/usr/bin/env node
// Render StateGuard slides to JPEG (1080x1350, quality 90).
//   NODE_PATH=$(npm root -g) node kit/render.js IN.html OUT.jpg
//   NODE_PATH=$(npm root -g) node kit/render.js DIR      (every slide-*.html in DIR -> slide-*.jpg)
const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright');

async function main() {
  const [a, b] = process.argv.slice(2);
  if (!a) { console.error('usage: render.js IN.html OUT.jpg | render.js DIR'); process.exit(2); }
  let jobs = [];
  if (fs.statSync(a).isDirectory()) {
    jobs = fs.readdirSync(a).filter(f => /^slide-.*\.html$/.test(f)).sort()
      .map(f => [path.join(a, f), path.join(a, f.replace(/\.html$/, '.jpg'))]);
  } else {
    jobs = [[a, b || a.replace(/\.html$/, '.jpg')]];
  }
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1350 }, deviceScaleFactor: 1 });
  for (const [inp, out] of jobs) {
    await page.goto('file://' + path.resolve(inp));
    await page.evaluate(() => document.fonts.ready);
    // Report overflow so a cut-off slide fails loudly.
    const over = await page.evaluate(() => {
      const s = document.querySelector('.slide');
      const bad = [];
      document.querySelectorAll('.slide *').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.right > 1080.5 || r.bottom > 1350.5) bad.push(el.tagName + '.' + el.className);
      });
      return { scroll: s ? s.scrollHeight > s.clientHeight : false, bad: bad.slice(0, 5) };
    });
    await page.screenshot({ path: out, type: 'jpeg', quality: 90, clip: { x: 0, y: 0, width: 1080, height: 1350 } });
    const warn = (over.scroll || over.bad.length) ? '  WARNING overflow: ' + JSON.stringify(over) : '';
    console.log(out + warn);
  }
  await browser.close();
}
main().catch(e => { console.error(e); process.exit(1); });
