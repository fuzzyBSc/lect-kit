/* Drives a rendered trainer page in a browser, for tests/test_page_trainer.py. Needs the
   `playwright` package where Node can find it; the test is skipped where it is absent.
   Usage: node trainer_browser.js <site folder> <page file>. Prints what it saw as JSON. */
"use strict";
const fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
(async () => {
  const [root, file] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.route("http://fx.test/**", (route) => {
    const f = path.join(root, decodeURIComponent(new URL(route.request().url()).pathname));
    if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: "" });
    return route.fulfill({ body: fs.readFileSync(f), contentType: f.endsWith(".json") ? "application/json" : "text/html" });
  });
  await page.goto("http://fx.test/" + file);
  await page.selectOption("#lkd-pool", "all");
  const text = (id) => page.locator("#lkd-" + id).textContent();
  async function find(head, sub) {          /* restart until the card asks for this cell */
    for (let n = 0; n < 200; n++) {
      if ((await text("hw")).startsWith(head + " ") && (await text("sub")) === sub) return true;
      await page.click("#lkd-restart");
    }
    return false;
  }
  const out = { errors };
  out.found = await find("stemA", "One");
  out.coverage = [await text("m-coverage"), await text("m-coverage-label")];
  await page.click("#lkd-hint");
  out.hint1 = await text("hinted");
  await page.click("#lkd-hint");
  out.hint2 = await text("hinted");
  out.hintOff = await page.locator("#lkd-hint").isDisabled();
  await page.fill("#lkd-guess", "stemAkato");
  await page.click("#lkd-check");
  out.banner = await page.locator(".lkd-banner").textContent();
  out.diff = await page.locator(".lkd-diff").evaluateAll((els) => els.map((e) =>
    Array.from(e.children).map((c) => [c.className, c.textContent])));
  out.fix = await page.locator(".lkd-fix").locator("h4, p").allTextContents();
  out.formMarks = await page.locator(".lkd-form strong").evaluate((e) => [e.getAttribute("lang"), e.getAttribute("data-syl")]);
  await page.click("#lkd-next");
  out.found2 = await find("stemB", "One");
  await page.click("#lkd-hint");
  await page.fill("#lkd-guess", "stemB-ka");
  await page.click("#lkd-check");
  out.right = await page.locator("#lkd-verdict p").allTextContents();
  await page.click("#lkd-next");
  out.found3 = await find("stemA", "One");
  await page.fill("#lkd-guess", "sto");
  await page.click("#lkd-check");
  out.fix2 = await page.locator(".lkd-fix p").allTextContents();
  out.diff2 = await page.locator(".lkd-diff").evaluateAll((els) => els.map((e) =>
    Array.from(e.children).map((c) => [c.className, c.textContent])));
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
