/* Drives a rendered page in a browser and reports the citation blocks its script drew, for
   the tests of the pages that show a recorded unit (paradigm pages, trainer, lessons,
   chapter practice). Needs the `playwright` package where Node can find it.
   Usage: node cited_browser.js <site folder> <page file> <steps as JSON>
   A step is {wait: sel}, {click: sel, nth: k}, {fill: sel, value: v}, {select: sel, value: v},
   {until: {click: sel, see: sel, text: t}} (click until the element `see` reads `t`) or
   {snap: name}. Prints JSON: {errors, <name>: [{html, parent, before, inside, margin}]} for each
   snap: each block's own markup, its parent's class, the class of the element before it,
   whether an element of the page's own sits inside it, and its first line's computed margin. */
"use strict";
const fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
(async () => {
  const [root, file, stepsJson] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await (await browser.newContext()).newPage();
  const errors = [];
  const types = { ".json": "application/json", ".js": "text/javascript", ".css": "text/css" };
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.route("http://fx.test/**", (route) => {
    const f = path.join(root, decodeURIComponent(new URL(route.request().url()).pathname));
    if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: "" });
    return route.fulfill({ body: fs.readFileSync(f), contentType: types[path.extname(f)] || "text/html" });
  });
  await page.goto("http://fx.test/" + file);
  const out = { errors };
  for (const s of JSON.parse(stepsJson || "[]")) {
    if (s.wait) await page.waitForSelector(s.wait, { state: "attached" });
    else if (s.click) await page.locator(s.click).nth(s.nth || 0).click();
    else if (s.fill) await page.fill(s.fill, s.value);
    else if (s.select) await page.selectOption(s.select, s.value);
    else if (s.until) {
      let n = 0;
      while ((await page.locator(s.until.see).textContent()) !== s.until.text) {
        if (++n > 400) throw new Error("never saw " + s.until.text);
        await page.click(s.until.click);
      }
    } else if (s.snap) {
      out[s.snap] = await page.evaluate(() => Array.prototype.map.call(document.querySelectorAll("div.cited"), (b) => ({
        html: b.outerHTML,
        parent: b.parentElement.className || b.parentElement.tagName.toLowerCase(),
        before: b.previousElementSibling ? b.previousElementSibling.className || b.previousElementSibling.tagName.toLowerCase() : "",
        inside: Array.prototype.some.call(b.querySelectorAll("*"), (e) => /\blk[a-z]-/.test(e.className)),
        margin: getComputedStyle(b.querySelector("p")).marginTop + " " + getComputedStyle(b).borderLeftWidth,
      })));
    }
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
