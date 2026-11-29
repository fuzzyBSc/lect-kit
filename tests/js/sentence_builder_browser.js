/* Drives a rendered chapter's sentence builders in a browser, for
   tests/test_sentence_builders.py. Needs the `playwright` package where Node can find it.
   Usage: node sentence_builder_browser.js <site folder> <page> [steps as JSON] [sound]
   With `sound`, a stand-in for the site's sound (window.LKSound) records what it plays.
   A step is {mount: n, pick: "<selector of a select>", nth: k, value: "v"} or
   {mount: n, click: "<selector>"}. Prints JSON: the state of every builder as the page
   opens, then the state of the step's builder after each step. */
"use strict";
const fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
(async () => {
  const [root, file, stepsJson, sound] = process.argv.slice(2);
  const browser = await chromium.launch();
  const errors = [];
  const types = { ".json": "application/json", ".js": "text/javascript", ".css": "text/css" };
  const page = await (await browser.newContext()).newPage();
  page.on("pageerror", (e) => errors.push(String(e)));
  if (sound) {
    await page.addInitScript(() => {
      window.lkPlayed = [];
      window.LKSound = { ready: Promise.resolve(true), speakable: (e) => e !== "_",
                         render: () => ({ samples: { length: 80 }, sr: 8000 }), play: (e) => { window.lkPlayed.push(e); return true; } };
    });
  }
  await page.route("http://fx.test/**", (route) => {
    const f = path.join(root, decodeURIComponent(new URL(route.request().url()).pathname));
    if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: "" });
    return route.fulfill({ body: fs.readFileSync(f), contentType: types[path.extname(f)] || "text/html" });
  });
  await page.goto("http://fx.test/" + file);
  await page.waitForFunction(() => Array.prototype.every.call(
    document.querySelectorAll(".lkb"), (m) => m.hasAttribute("data-ready")));
  const state = (n) => page.evaluate((k) => {
    const m = document.querySelectorAll(".lkb")[k], all = (sel, f) => Array.prototype.map.call(m.querySelectorAll(sel), f);
    const line = m.querySelector(".lkb-gloss");
    return {
      ready: m.getAttribute("data-ready"), point: m.getAttribute("data-point"), allRecorded: m.getAttribute("data-all-recorded"),
      clauses: m.querySelectorAll(".lkb-clause").length,
      sentences: all(".lkb-sentence", (s) => Array.prototype.map.call(s.querySelectorAll(".lkb-form"), (w) => w.textContent)),
      menus: all("select", (s) => [s.className, s.getAttribute("data-role"), s.value,
                                   Array.prototype.map.call(s.options, (o) => o.textContent)]),
      line: line ? line.textContent : null, lineHidden: line ? line.hidden : null,
      sum: (m.querySelector(".lkb-sum") || {}).textContent,
      buttons: all("button", (b) => [b.className, b.textContent, b.getAttribute("aria-pressed"), b.hidden]),
      text: m.children.length ? null : m.textContent,
      heard: all(".lkb-said", (p) => [p.textContent, p.hidden]),
      blocks: all(".lkb-said-block", (b) => b.innerHTML),
      words: all(".lkb-sentence .lkb-word", (w) => [w.textContent, w.className, (w.querySelector(".lkb-form") || {}).getAttribute("lang"),
                                                    w.querySelector(".lkb-form").getAttribute("data-syl")]),
      painted: line ? Array.prototype.map.call(line.querySelectorAll("span"), (s) => [s.textContent, s.className]) : [],
      picks: all(".lkb-pick", (p) => p.className), drawn: m.hasAttribute("data-lectkit-drawn"),
      played: window.lkPlayed ? window.lkPlayed.slice() : null
    };
  }, n);
  const out = { errors, open: [], steps: [], storage: 0 };
  const count = await page.locator(".lkb").count();
  for (let n = 0; n < count; n++) out.open.push(await state(n));
  for (const step of JSON.parse(stepsJson || "[]")) {
    const mount = page.locator(".lkb").nth(step.mount);
    if (step.click) await mount.locator(step.click).click();
    else if (step.wait) await page.waitForTimeout(step.wait);
    else await mount.locator(step.pick).nth(step.nth || 0).selectOption(String(step.value));
    out.steps.push(await state(step.mount));
  }
  out.storage = await page.evaluate(() => window.localStorage.length + window.sessionStorage.length);
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
