/* Drives a rendered trainer page's closed-table kind and further drill in a browser, for
   tests/test_page_trainer.py. Needs the `playwright` package where Node can find it.
   Usage: node trainer_drills_browser.js <site folder> <page file>. Prints what it saw as JSON. */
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
  const shown = async (id) => !(await page.locator("#lkd-" + id + "-ctl").evaluate((e) => e.hidden));
  async function find(hw, sub) {            /* step through the pool until the card is this one */
    for (let n = 0; n < 300; n++) {
      if ((await text("hw")).trim() === hw && (await text("sub")) === sub) return true;
      await page.click("#lkd-show");
      await page.click("#lkd-next");
    }
    return false;
  }
  async function answer(value) {
    await page.fill("#lkd-guess", value);
    await page.click("#lkd-check");
  }
  const banner = () => page.locator(".lkd-banner").textContent();
  const good = () => page.locator(".lkd-banner").evaluate((e) => e.classList.contains("lkd-good"));
  const out = { errors, found: [] };
  out.shownControls = { drill: await shown("drill"), "class": await shown("class"), group: await shown("group") };

  /* the ordinary drill: an ending another class has */
  out.found.push(await find("stemA First thing, other", "Two"));
  await answer("stemAmo");
  out.fix = await page.locator(".lkd-fix").locator("h4, p").allTextContents();
  await page.click("#lkd-next");

  /* the further drill */
  await page.selectOption("#lkd-drill", "fx-from");
  out.found.push(await find("First thing, other", "From One alone"));
  out.drillCard = { hw: (await text("hw")).trim(), given: await text("given"), ask: await text("ask"), sub: await text("sub"),
                    givenMarks: await page.locator("#lkd-given strong").evaluate((e) => [e.getAttribute("lang"), e.getAttribute("data-syl")]) };
  await answer("stemAka");
  out.sameAsGiven = [await banner(), await good()];
  out.lessonShared = await page.locator(".lkd-lesson").textContent();
  await page.click("#lkd-next");
  out.found.push(await find("sixth", "From One alone"));
  await answer("stemFmo");
  out.maybe = await banner();
  out.lessonException = await page.locator(".lkd-lesson").textContent();
  await page.click("#lkd-next");
  out.found.push(await find("fifth", "From One alone"));
  await answer("stemEbo");
  out.other = [await banner(), await good()];
  await page.click("#lkd-next");
  await page.selectOption("#lkd-pool", "rec");
  out.drillRecordedOnly = [(await text("hw")).trim()];       /* one pair has both cells recorded */
  await page.click("#lkd-show");
  await page.click("#lkd-next");
  out.drillRecordedOnly.push((await text("hw")).trim());
  await page.selectOption("#lkd-pool", "all");

  /* the closed table */
  await page.selectOption("#lkd-kind", "1");
  await page.waitForFunction(() => document.getElementById("lkd-sub").textContent !== "");
  out.closedControls = { drill: await shown("drill"), "class": await shown("class"), group: await shown("group") };
  out.found.push(await find("stemA The fam", "One"));
  out.closedCard = { prompt: await text("prompt"), hw: (await text("hw")).trim(), ask: await text("ask"), sub: await text("sub") };
  await answer("stemA");
  out.closedRight = await banner();
  out.closedLink = await page.locator(".lkd-more a").evaluate((e) => e.href);
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
