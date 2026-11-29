/* Drives a rendered chapter's practice in a browser, for tests/test_chapter_practice.py:
   the record set and the items missed in an earlier chapter. Needs the `playwright`
   package where Node can find it.
   Usage: node chapter_practice_browser.js <site folder> <page> <storage key>. Prints JSON. */
"use strict";
const fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
(async () => {
  const [root, file, storageKey] = process.argv.slice(2);
  const browser = await chromium.launch();
  const errors = [];
  const types = { ".json": "application/json", ".js": "text/javascript", ".css": "text/css" };
  async function open(context, before) {
    const page = await context.newPage();
    page.on("pageerror", (e) => errors.push(String(e)));
    if (before) await page.addInitScript(before, storageKey);
    await page.route("http://fx.test/**", (route) => {
      const f = path.join(root, decodeURIComponent(new URL(route.request().url()).pathname));
      if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: "" });
      return route.fulfill({ body: fs.readFileSync(f), contentType: types[path.extname(f)] || "text/html" });
    });
    await page.goto("http://fx.test/" + file);
    await page.waitForSelector(".lkq[data-ready]");
    return page;
  }
  const texts = (page, sel) => page.locator(sel).allTextContents();
  const out = { errors };
  const context = await browser.newContext();
  const page = await open(context, (key) => {
    if (!window.localStorage.getItem(key)) window.localStorage.setItem(key, JSON.stringify({ c1_ea: { A2: "w", A1: "r" } }));
  });
  out.ready = await page.locator(".lkq").getAttribute("data-ready");
  await page.waitForSelector(".lkq-earlier .lkq-item");
  out.record = { heading: await page.locator(".lkq-record h3").textContent(), note: await page.locator(".lkq-record .lkq-note").textContent(),
                 about: await texts(page, ".lkq-record .lkq-about"), asks: await texts(page, ".lkq-record .lkq-ask") };
  out.earlier = { heading: await page.locator(".lkq-earlier h3").textContent(), note: await page.locator(".lkq-earlier .lkq-note").textContent(),
                  from: await page.locator(".lkq-earlier .lkq-from").textContent(),
                  href: await page.locator(".lkq-earlier .lkq-from a").getAttribute("href"),
                  about: await texts(page, ".lkq-earlier .lkq-about"), count: await page.locator(".lkq").getAttribute("data-earlier") };
  out.order = [await page.locator(".lkq-record").evaluate((e) => e.previousElementSibling.className),
               await page.locator(".lkq-earlier").evaluate((e) => e.nextElementSibling.tagName)];
  /* the earlier item is a build: tap its two words in order */
  const item = page.locator(".lkq-earlier .lkq-item");
  for (const word of ["meko", "kepo"]) await item.locator(".lkq-tray .lkq-tile", { hasText: word }).first().click();
  await item.locator(".lkq-check").click();
  const kept = () => page.evaluate((key) => JSON.parse(window.localStorage.getItem(key)), storageKey);
  out.afterRight = { said: await item.locator(".lkq-said").textContent(), kept: (await kept()).c1_ea.A2 };
  /* the chapter's own first question, to see that its own progress is kept as before */
  const own = page.locator(".lkq-item.lkq-form").first();
  await own.locator("input").fill("motek");
  await own.locator(".lkq-check").click();
  out.afterRight.own = (await kept()).c2_ea["1"];
  out.progress = await page.locator(".lkq-progress").textContent();
  const again = await open(context, null);
  await again.waitForTimeout(300);
  out.nextVisit = await again.locator(".lkq-earlier").count();
  /* a browser that refuses storage */
  const closed = await open(await browser.newContext(), () => {
    Object.defineProperty(window, "localStorage", { get() { throw new Error("refused"); } });
  });
  await closed.waitForTimeout(300);
  const first = closed.locator(".lkq-item.lkq-form").first();
  await first.locator("input").fill("motek");
  await first.locator(".lkq-check").click();
  out.refused = { ready: await closed.locator(".lkq").getAttribute("data-ready"), earlier: await closed.locator(".lkq-earlier").count(),
                  record: await closed.locator(".lkq-record .lkq-item").count(), said: await first.locator(".lkq-said").textContent() };
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
