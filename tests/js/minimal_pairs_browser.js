/* Drives a rendered minimal pairs page's listening drill in a browser, for
   tests/test_page_minimal_pairs.py, with the site's sound stood in for by an object that
   records what it is asked to play. Needs the `playwright` package where Node can find it.
   Usage: node minimal_pairs_browser.js <site folder> <page file> [slow factor]. With a
   factor the stand-in says it can play slowly. Prints what it saw as JSON. */
"use strict";
const fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
(async () => {
  const [root, file, slowArg] = process.argv.slice(2);
  const slow = Number(slowArg || 0);
  const browser = await chromium.launch();
  const errors = [];
  async function open(ready) {
    const page = await browser.newPage();
    page.on("pageerror", (e) => errors.push(String(e)));
    await page.addInitScript(([ok, factor]) => {
      window.played = [];
      window.playedSlow = [];
      window.release = null;
      window.LKSound = { ready: new Promise((done) => { window.release = () => done(ok); }), slow: factor,
                         play: (entry, opts) => { (opts && opts.slow ? window.playedSlow : window.played).push(entry); return true; } };
    }, [ready, slow]);
    await page.route("http://fx.test/**", (route) => {
      const f = path.join(root, decodeURIComponent(new URL(route.request().url()).pathname));
      if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: "" });
      return route.fulfill({ body: fs.readFileSync(f), contentType: "text/html" });
    });
    await page.goto("http://fx.test/" + file);
    return page;
  }
  const out = { errors, rounds: [] };
  const page = await open(true);
  const drill = page.locator("#lkm-drill");
  out.hiddenBefore = await drill.evaluate((e) => e.hidden);
  await page.evaluate(() => window.release());
  await page.waitForSelector("#lkm-drill .lkm-play");
  out.shownAfter = !(await drill.evaluate((e) => e.hidden));
  out.statement = await drill.locator(".lkm-statement").textContent();
  out.legend = await drill.locator("legend").textContent();
  out.choices = (await drill.locator(".lkm-pick label").allTextContents()).map((s) => s.trim());
  out.slowButton = await drill.locator(".lkm-slow").allTextContents();
  if (out.slowButton.length) {
    await drill.locator(".lkm-slow").click();
    await drill.locator(".lkm-play").click();
    out.slowPlayed = await page.evaluate(() => [window.playedSlow.slice(), window.played.slice()]);
    await page.evaluate(() => { window.played = []; });
  }
  async function look() {
    const words = await drill.locator(".lkm-word .lkm-form").evaluateAll((els) =>
      els.map((e) => [e.textContent, e.getAttribute("lang"), e.getAttribute("data-syl")]));
    const r = { words, labels: await drill.locator(".lkm-ab").allTextContents(), chip: await drill.locator(".lkm-x").textContent(),
                picks: await drill.locator(".lkm-row button:not(.lkm-play):not(.lkm-slow):not(.lkm-next)").allTextContents(),
                note: await drill.locator(".lkm-round .note").textContent() };
    await drill.locator(".lkm-play").click();
    r.played = await page.evaluate(() => window.played[window.played.length - 1]);
    return r;
  }
  const pickButtons = () => drill.locator(".lkm-row button:not(.lkm-play):not(.lkm-slow):not(.lkm-next)");
  /* a right pick */
  const first = await look();
  const at = first.words.findIndex((w) => w[2] === first.played);
  await pickButtons().nth(at).click();
  first.rightResult = await drill.locator(".lkm-result").textContent();
  first.chipAfter = await drill.locator(".lkm-x").textContent();
  first.disabled = await pickButtons().first().isDisabled();
  out.rounds.push(first);
  /* a wrong pick */
  await drill.locator(".lkm-next").click();
  const second = await look();
  const other = second.words.findIndex((w) => w[2] !== second.played);
  await pickButtons().nth(other).click();
  out.wrongResult = [await drill.locator(".lkm-result").textContent(), second.words[1 - other][0]];
  /* one contrast only */
  await drill.locator(".lkm-pick input").nth(1).check();
  out.narrowed = [];
  for (let i = 0; i < 6; i++) {
    out.narrowed.push(await drill.locator(".lkm-round .note").textContent());
    await drill.locator(".lkm-next").click();
  }
  out.stored = await page.evaluate(() => [localStorage.length, sessionStorage.length]);
  /* a site whose sound never becomes ready */
  const dead = await open(false);
  await dead.evaluate(() => window.release());
  await dead.waitForTimeout(200);
  out.neverReady = await dead.locator("#lkm-drill").evaluate((e) => e.hidden);
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
