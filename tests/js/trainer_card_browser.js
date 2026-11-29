/* Drives a rendered trainer page's class card in a browser, for tests/test_page_trainer.py.
   Needs the `playwright` package where Node can find it.
   Usage: node trainer_card_browser.js <site folder> <page file> <steps as JSON>
   A step is {open: true}, {close: true}, {print: true}, {media: "print" | "screen"} or
   {select: id, value}. window.print is counted, not run. Prints JSON: what the card shows
   after each step. */
"use strict";
const fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
(async () => {
  const [root, file, stepsJson] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.addInitScript(() => { window.lkPrinted = 0; window.print = () => { window.lkPrinted += 1; }; });
  await page.route("http://fx.test/**", (route) => {
    const f = path.join(root, decodeURIComponent(new URL(route.request().url()).pathname));
    if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: "" });
    return route.fulfill({ body: fs.readFileSync(f), contentType: f.endsWith(".json") ? "application/json" : "text/html" });
  });
  await page.goto("http://fx.test/" + file);
  await page.waitForFunction(() => document.querySelector("#lkd-hw") && document.querySelector("#lkd-hw").textContent);
  const snap = () => page.evaluate(() => {
    const card = document.querySelector(".lkd-classcard"), all = (sel, f, from) => Array.prototype.map.call((from || document).querySelectorAll(sel), f);
    return {
      card: card ? { heading: card.querySelector("h2").textContent, head: all("thead th", (t) => t.textContent, card),
                     rows: all("tbody tr", (r) => all("th, td", (c) => c.textContent, r), card),
                     buttons: all(".lkd-card-bar button", (b) => [b.textContent, getComputedStyle(b.parentNode).display], card),
                     note: (card.querySelector(".note") || {}).textContent, shown: getComputedStyle(card).display } : null,
      page: getComputedStyle(document.querySelector(".lkd").closest("body > *")).display, printing: document.documentElement.classList.contains("lkd-printing"),
      printed: window.lkPrinted, control: !!document.querySelector("#lkd-classcard")
    };
  });
  const out = { errors, snaps: [await snap()] };
  for (const step of JSON.parse(stepsJson || "[]")) {
    if (step.open) await page.click("#lkd-classcard");
    else if (step.close) await page.click(".lkd-card-close");
    else if (step.print) await page.click(".lkd-card-print");
    else if (step.media) await page.emulateMedia({ media: step.media });
    else await page.selectOption("#lkd-" + step.select, String(step.value));
    out.snaps.push(await snap());
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
