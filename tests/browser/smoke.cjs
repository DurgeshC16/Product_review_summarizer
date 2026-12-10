// Fixture-only browser run against a fresh API. This test never visits a marketplace.
const assert = require("node:assert/strict");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");

async function run() {
  const browser = await chromium.launch({
    headless: true,
    ...(process.env.PLAYWRIGHT_CHROMIUM ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM } : {})
  });
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  try {
    await page.goto(process.env.REVIEW_TEST_ORIGIN || "http://127.0.0.1:8091/");
    await page.getByRole("heading", { name: "Product intelligence" }).waitFor();
    await page.getByLabel("Product identifier").fill("browser-fixture");
    await page.getByLabel("Source name").fill("Playwright synthetic fixture");
    await page.locator("#file").setInputFiles({
      name: "browser-fixture.csv", mimeType: "text/csv",
      buffer: Buffer.from("text,rating\nBattery excellent,5\nBattery terrible,1\nBattery good,4\n" +
        "\"<img src=x onerror=alert(1)> Battery reliable\",4\n")
    });
    await page.getByRole("button", { name: "Import file" }).click();
    await page.getByText("Analysis covers 4 collected reviews.", { exact: false }).waitFor();
    assert.match(await page.locator("#overview").innerText(), /3\.50/);
    await page.getByText("Battery life · product · 4 review(s)").click();
    await page.getByText("Positive and negative reports both appear.").waitFor();
    await page.getByLabel("Question", { exact: true }).fill("Is the battery reliable?");
    await page.getByRole("button", { name: "Find evidence" }).click();
    await page.getByText("These collected excerpts ranked highest for your question.").waitFor();
    await page.getByText("Battery life · 4 collected mentions").click();
    await page.getByRole("button", { name: /^Open review/ }).first().click();
    await page.getByText("1 matching", { exact: true }).waitFor();
    await page.getByLabel("Find a collected product").fill("browser-fixture");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.getByText("1 collected product variant(s) shown.", { exact: true }).waitFor();
    await page.getByRole("combobox", { name: "Collected product", exact: true }).waitFor();
    assert.equal(await page.locator("#records img").count(), 0);
    await page.getByRole("button", { name: "Appearance" }).click();
    assert.match(await page.locator("html").getAttribute("data-theme"), /^(dark|light)$/);
    await page.setViewportSize({ width: 390, height: 800 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.goto(new URL("/docs", page.url()).href);
    await page.getByRole("heading", { name: "API reference" }).waitFor();
    await page.getByText("POST /api/v1/analysis · Analyze", { exact: true }).waitFor();
    assert.deepEqual(errors, []);
    console.log("Playwright dashboard passed: import, aggregate, aspects, Q&A, safe rendering, theme, mobile layout");
  } finally {
    await browser.close();
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
