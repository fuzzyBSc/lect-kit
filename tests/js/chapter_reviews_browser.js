/* Drives the spaced reviews of missed items in a browser, for tests/test_chapter_practice.py.
   Needs the `playwright` package where Node can find it.
   Usage: node chapter_reviews_browser.js <site folder> <storage key> <visits as JSON>
   A visit is {page, day, seed, refuse, steps}: the page opens with the clock `day` days on
   from a fixed start, `seed` ({name: value}) is written to storage before the page's
   scripts run, `refuse` makes storage throw, and each step is {click: sel, nth, within}
   {fill: sel, value, within} or {tile: word, within} (`within` is the n-th earlier item). All visits but a
   refused one share one browser profile. Prints JSON: for each visit, the earlier items
   asked (their about lines) and the storage after its steps. */
"use strict";
const fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
const START = Date.UTC(2030, 0, 1), DAY = 86400000;
(async () => {
  const [root, key, visitsJson] = process.argv.slice(2);
  const browser = await chromium.launch();
  const errors = [], types = { ".json": "application/json", ".js": "text/javascript", ".css": "text/css" };
  const shared = await browser.newContext();
  const out = { errors, visits: [] };
  for (const v of JSON.parse(visitsJson)) {
    const context = v.refuse ? await browser.newContext() : shared;
    const page = await context.newPage();
    page.on("pageerror", (e) => errors.push(String(e)));
    await page.addInitScript(([now, seed, refuse]) => {
      Date.now = () => now;
      if (refuse) {
        Object.defineProperty(window, "localStorage", { get() { throw new Error("refused"); } });
        return;
      }
      Object.keys(seed || {}).forEach((k) => window.localStorage.setItem(k, JSON.stringify(seed[k])));
    }, [START + (v.day || 0) * DAY, v.seed || null, !!v.refuse]);
    await page.route("http://fx.test/**", (route) => {
      const f = path.join(root, decodeURIComponent(new URL(route.request().url()).pathname));
      if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: "" });
      return route.fulfill({ body: fs.readFileSync(f), contentType: types[path.extname(f)] || "text/html" });
    });
    await page.goto("http://fx.test/" + v.page);
    await page.waitForSelector(".lkq[data-ready]", { state: "attached" });
    await page.waitForTimeout(300);
    const asked = await page.locator(".lkq-earlier .lkq-about").allTextContents();
    for (const s of v.steps || []) {
      const scope = s.within == null ? page : page.locator(".lkq-earlier .lkq-item").nth(s.within);
      if (s.fill) await scope.locator(s.fill).first().fill(s.value);
      else if (s.tile) await scope.locator(".lkq-tray .lkq-tile", { hasText: s.tile }).first().click();
      else await scope.locator(s.click).nth(s.nth || 0).click();
    }
    const kept = await page.evaluate((k) => {
      try { return [window.localStorage.getItem(k), window.localStorage.getItem(k + ":review")]; } catch (e) { return "refused"; }
    }, key);
    out.visits.push({ asked, kept: Array.isArray(kept) ? kept.map((x) => (x == null ? null : JSON.parse(x))) : kept,
                      ready: await page.locator(".lkq").getAttribute("data-ready") });
    await page.close();
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
