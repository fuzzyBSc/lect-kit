/* Drives what a room of people uses in a chapter's practice, a record item's fold and the
   placement check, in a browser, for tests/test_chapter_practice.py. Needs the
   `playwright` package where Node can find it.
   Usage: node chapter_groups_browser.js <site folder> <page> <ready selector> <steps as JSON>
   A step is {click: sel, nth}, {fill: sel, value}, {key: name}, {pair: n} (turn up a
   card of pair n that is face down) or {media: "print" | "screen"}. Prints JSON: a snapshot as the page opens and after
   each step. window.print is counted, not run. */
"use strict";
const fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
(async () => {
  const [root, file, ready, stepsJson] = process.argv.slice(2);
  const browser = await chromium.launch();
  const errors = [];
  const types = { ".json": "application/json", ".js": "text/javascript", ".css": "text/css" };
  const page = await (await browser.newContext()).newPage();
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.addInitScript(() => { window.lkPrinted = 0; window.print = () => { window.lkPrinted += 1; }; });
  await page.route("http://fx.test/**", (route) => {
    const f = path.join(root, decodeURIComponent(new URL(route.request().url()).pathname));
    if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: "" });
    return route.fulfill({ body: fs.readFileSync(f), contentType: types[path.extname(f)] || "text/html" });
  });
  await page.goto("http://fx.test/" + file);
  await page.waitForSelector(ready, { state: "attached" });
  const snap = () => page.evaluate(() => {
    const all = (sel, f, from) => Array.prototype.map.call((from || document).querySelectorAll(sel), f);
    const text = (e) => e.textContent;
    const screen = document.querySelector(".lkq-screen"), place = document.querySelector(".lkq-placement");
    return {
      groups: all(".lkq-groups button", text), groupsText: all(".lkq-groups p", text),
      screen: screen ? {
        where: text(screen.querySelector(".lkq-where")), nav: all(".lkq-nav button", (b) => [b.textContent, b.disabled], screen),
        about: all(".lkq-about", text, screen), asks: all(".lkq-ask", text, screen),
        held: all(".lkq-held", text, screen), checks: screen.querySelectorAll(".lkq-check").length,
        results: all(".lkq-item", (i) => i.getAttribute("data-result"), screen), said: all(".lkq-said", text, screen),
        sources: all(".lkq-source", text, screen), cards: all(".lkq-card", (c) => [c.getAttribute("data-pair"), c.getAttribute("data-up"), c.classList.contains("lkq-matched")], screen),
        call: all(".lkq-call", text, screen), meaning: all(".lkq-meaning", (m) => [m.textContent, m.hidden], screen),
        tables: all(".lkq-cards table", (t) => t.querySelectorAll("td").length, screen), label: screen.getAttribute("aria-label")
      } : null,
      how: all(".lkq-how", (d) => all("summary, p", text, d)), sourcesOnPage: all(".lkq-record .lkq-source", text),
      cited: all(".lkq-item div.cited, .lkq-how div.cited", (b) => [b.outerHTML, b.parentElement.className,
        b.previousElementSibling ? b.previousElementSibling.className : "", getComputedStyle(b.querySelector("p")).marginTop]),
      place: place ? {
        ready: place.getAttribute("data-ready"), placed: place.getAttribute("data-placed"), step: all(".lkq-step", text, place),
        about: all(".lkq-about", text, place), result: all(".lkq-place-result", text, place),
        link: all(".lkq-place-result a", (a) => a.getAttribute("href"), place), buttons: all(".lkq-steps > button", text, place),
        note: all(".lkq-note", text, place), failed: place.children.length ? null : place.textContent
      } : null,
      marks: screen ? all(".lkq-about, .lkq-tile, .lkq-card, .lkq-call, .lkq-meaning, td", (e) => [e.className || e.tagName, e.textContent, e.getAttribute("lang"), e.getAttribute("data-syl")], screen) : null,
      sheet: (() => {
        const sh = document.querySelector(".lkq-sheet");
        return sh ? { h: all("h1, h2", text, sh), questions: all(".lkq-pask", text, sh), options: all(".lkq-popts", (u) => all("li", text, u), sh),
                      tiles: all(".lkq-ptiles", (u) => all(".lkq-ptile", text, u), sh), write: sh.querySelectorAll(".lkq-pwrite").length,
                      key: all(".lkq-pans", text, sh), notes: all(".lkq-pkey .lkq-note", text, sh), parts: all(".lkq-pkey h3", text, sh), bar: all(".lkq-sheet-bar button", (b) => [b.textContent, getComputedStyle(b.parentNode).display], sh),
                      shown: getComputedStyle(sh).display, page: getComputedStyle(document.querySelector("main") || document.body.firstElementChild).display } : null;
      })(),
      printView: document.documentElement.classList.contains("lkq-print"),
      itemsShown: all(".lkq-item, .lkq, .lkq-group", (e) => getComputedStyle(e).display !== "none").filter(Boolean).length,
      folds: all("details[data-lkq]", (e) => getComputedStyle(e).display !== "none").filter(Boolean).length,
      progress: all(".lkq-progress", text), printed: window.lkPrinted, printing: document.documentElement.classList.contains("lkq-printing"),
      storage: (() => { try { return window.localStorage.length + window.sessionStorage.length; } catch (e) { return -1; } })()
    };
  });
  const out = { errors, snaps: [await snap()] };
  for (const step of JSON.parse(stepsJson || "[]")) {
    if (step.media) await page.emulateMedia({ media: step.media });
    else if (step.key) await page.keyboard.press(step.key);
    else if (step.fill) await page.locator(step.fill).first().fill(step.value);
    else if (step.pair != null) await page.locator(`.lkq-card[data-pair="${step.pair}"][data-up="0"]`).first().click();
    else await page.locator(step.click).nth(step.nth || 0).click();
    out.snaps.push(await snap());
  }
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
