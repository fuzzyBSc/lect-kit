/* Drives a rendered site's landing search and its header's edition chooser in a browser,
   for tests/test_shell.py. Needs the `playwright` package where Node can find it.
   Usage: node shell_browser.js <site folder> <page> <storage key> <steps as JSON> [refuse]
   A step is {fill: sel, value}, {focus: sel}, {choose: value} (in the chooser) or
   {goto: page}. With `refuse` the browser's storage throws. Prints JSON: a snapshot as the
   page opens and after each step, and the requests made for JSON files. */
"use strict";
const fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
(async () => {
  const [root, file, storageKey, stepsJson, refuse] = process.argv.slice(2);
  const browser = await chromium.launch();
  const errors = [], fetched = [];
  const types = { ".json": "application/json", ".js": "text/javascript", ".css": "text/css" };
  const page = await (await browser.newContext()).newPage();
  page.on("pageerror", (e) => errors.push(String(e)));
  if (refuse) {
    await page.addInitScript(() => {
      Object.defineProperty(window, "localStorage", { get() { throw new Error("refused"); } });
    });
  }
  await page.route("http://fx.test/**", (route) => {
    const rel = decodeURIComponent(new URL(route.request().url()).pathname);
    const f = path.join(root, rel);
    if (rel.endsWith(".json")) fetched.push(rel);
    if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: "" });
    return route.fulfill({ body: fs.readFileSync(f), contentType: types[path.extname(f)] || "text/html" });
  });
  await page.goto("http://fx.test/" + file);
  const snap = () => page.evaluate((key) => {
    const all = (sel, f) => Array.prototype.map.call(document.querySelectorAll(sel), f);
    const row = (li) => [li.querySelector("a").textContent, li.querySelector("a").getAttribute("href")]
      .concat(Array.prototype.map.call(li.querySelectorAll("span"), (s) => s.textContent));
    const pick = document.querySelector(".lectkit-edition select"), link = document.querySelector("a[data-lectkit-edition-link]");
    let kept = null;
    try { kept = window.localStorage.getItem(key); } catch (e) { kept = "refused"; }
    return {
      path: location.pathname, results: all(".lectkit-results > li:not(.lectkit-kind)", row),
      groups: all(".lectkit-results > li.lectkit-kind", (g) => [g.querySelector("p").textContent, Array.prototype.map.call(g.querySelectorAll("li"), row)]),
      status: (document.querySelector(".lectkit-search .lectkit-status") || { textContent: null }).textContent,
      edition: pick ? pick.value : null, options: pick ? Array.prototype.map.call(pick.options, (o) => o.textContent) : null,
      link: link ? link.getAttribute("href") : null, marked: document.documentElement.getAttribute("data-lectkit-edition"),
      shown: all("[data-edition]", (e) => [e.getAttribute("data-edition"), !e.hidden]), kept
    };
  }, storageKey);
  const out = { errors, fetched, snaps: [await snap()] };
  for (const step of JSON.parse(stepsJson || "[]")) {
    if (step.goto) await page.goto("http://fx.test/" + step.goto);
    else if (step.focus) await page.locator(step.focus).focus();
    else if (step.choose != null) {
      await page.locator(".lectkit-edition select").selectOption(step.choose);
      await page.waitForTimeout(250);
    } else {
      await page.locator(step.fill).fill(step.value);
      await page.waitForFunction(() => !!document.querySelector(".lectkit-search[data-found], .lectkit-search .lectkit-status:not(:empty)") ||
        document.querySelector(".lectkit-results").children.length === 0);
      await page.waitForTimeout(150);
    }
    out.snaps.push(await snap());
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
