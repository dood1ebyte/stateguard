// A visitor walks through the exam with a real agent: the commands are run exactly as the page shows them.
// Usage: node test/walk.cjs [BASE] [MODEL]; needs playwright and Claude Code. Pictures go to shots/.
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), os = require('os'), path = require('path');
fs.mkdirSync('shots', { recursive: true });
const base = process.argv[2] ?? 'http://127.0.0.1:8787', model = process.argv[3];
const paste = (text) => new Promise((done) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'visitor-'));
  const env = { ...process.env, ...(model && { ANTHROPIC_MODEL: model }), UV_SYSTEM_CERTS: 'true', STATEGUARD_TELEMETRY: 'off' };
  delete env.UV_NATIVE_TLS; delete env.SSL_CERT_FILE;
  const run = spawn('bash', ['-c', text], { cwd: dir, env, stdio: ['ignore', 'pipe', 'pipe'] });
  let out = ''; run.stdout.on('data', (d) => (out += d)); run.stderr.on('data', (d) => (out += d));
  run.on('close', (code) => done({ code, out }));
});
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const wrong = []; page.on('pageerror', (e) => wrong.push(String(e))); page.on('console', (m) => m.type() === 'error' && wrong.push(m.text()));
  const outside = new Set(); page.on('request', (r) => { const h = new URL(r.url()).origin; if (!base.startsWith(h)) outside.add(h); });
  await page.goto(base); await page.evaluate(() => document.fonts.ready); await page.screenshot({ path: 'shots/1-start.png', fullPage: true });
  await page.click('#open'); await page.waitForSelector('.copy pre'); await page.screenshot({ path: 'shots/2-open.png', fullPage: true });
  const sit = async (name) => {
    const command = await page.textContent('.copy pre');
    const t = Date.now(); const run = paste(command);
    await page.waitForFunction(() => document.querySelectorAll('.why').length >= 3, null, { timeout: 120000 });
    await page.screenshot({ path: `shots/${name}-half.png`, fullPage: true });
    await page.waitForSelector('#grade .mark', { timeout: 120000 }); await page.waitForTimeout(500);
    await page.screenshot({ path: `shots/${name}-over.png`, fullPage: true });
    const { code, out } = await run;
    console.log(name, 'exit', code, `${Math.round((Date.now() - t) / 1000)}s`, '|', await page.textContent('#grade .mark'), '\n  agent:', out.trim().slice(0, 300).replace(/\n/g, ' '));
    console.log(await page.$$eval('.why', (all) => all.map((one) => '  - ' + one.textContent).join('\n')));
  };
  await sit('3-alone');
  await page.click('text=Sit it again with StateGuard'); await page.waitForSelector('.copy pre');
  await page.screenshot({ path: 'shots/4-guard-open.png', fullPage: true });
  await sit('5-guard');
  await page.reload(); await page.waitForSelector('.compare'); // kept in the tab
  await page.setViewportSize({ width: 390, height: 844 }); await page.screenshot({ path: 'shots/6-phone.png', fullPage: true });
  await page.emulateMedia({ colorScheme: 'dark' }); await page.setViewportSize({ width: 1280, height: 900 }); await page.screenshot({ path: 'shots/7-dark.png', fullPage: true });
  console.log('wide on a phone:', await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), '| errors:', wrong, '| other hosts:', [...outside]);
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
