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
    await page.getByRole("button", { name: "Import reviews", exact: true }).click();
    await page.getByRole("dialog", { name: "Import reviews" }).waitFor();
    await page.getByLabel("Product identifier").fill("browser-fixture");
    await page.getByLabel("Source name").fill("Playwright synthetic fixture");
    await page.locator("#file").setInputFiles({
      name: "browser-fixture.csv", mimeType: "text/csv",
      buffer: Buffer.from("text,rating\nBattery excellent,5\nBattery terrible,1\nBattery good,4\n" +
        "\"<img src=x onerror=alert(1)> Battery reliable\",4\n")
    });
    await page.getByRole("button", { name: "Import file" }).click();
    await page.getByText("Analysis covers 4 collected reviews.", { exact: false }).waitFor();
    assert.equal(new URL(page.url()).searchParams.get("product"), "manual:local:browser-fixture");
    assert.match(await page.locator("#overview").innerText(), /3\.50/);
    await page.getByText("Battery life · product · 4 reviews").click();
    await page.getByText("Positive and negative reports both appear.").waitFor();
    await page.getByRole("tab", { name: "Overview" }).focus();
    await page.keyboard.press("ArrowRight");
    assert.equal(await page.getByRole("tab", { name: "Evidence" }).getAttribute("aria-selected"), "true");
    await page.getByRole("tabpanel", { name: "Evidence" }).waitFor();
    await page.keyboard.press("ArrowRight");
    await page.getByRole("tabpanel", { name: "Assistant" }).waitFor();
    await page.getByLabel("Question", { exact: true }).fill("Is the battery reliable?");
    await page.getByRole("button", { name: "Find evidence" }).click();
    await page.getByText("These collected excerpts ranked highest for your question.").waitFor();
    await page.getByText("Battery life · 4 collected mentions").click();
    await page.getByRole("button", { name: /^Open review/ }).first().click();
    await page.getByText("1 matching", { exact: true }).waitFor();
    assert.equal(await page.getByRole("tab", { name: "Evidence" }).getAttribute("aria-selected"), "true");
    await page.getByRole("button", { name: "Back to filtered reviews" }).click();
    await page.getByText("4 matching", { exact: true }).waitFor();
    await page.getByLabel("Find a collected product").fill("browser-fixture");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.getByText("1 collected product variant shown.", { exact: true }).waitFor();
    await page.getByRole("combobox", { name: "Collected product", exact: true }).waitFor();
    assert.equal(await page.locator("#records img").count(), 0);
    const second = await page.request.post(new URL("/api/v1/reviews", page.url()).href, { data: {
      product: { platform: "manual", market: "local", identifier: "browser-comparison", title: "Comparison fixture" },
      source: { kind: "user_provided", name: "Comparison fixture" },
      reviews: [{ text: "Excellent audio.", rating: 5 }, { text: "Good build quality.", rating: 4 }]
    } });
    assert.equal(second.ok(), true);
    const { product_key: secondKey } = await second.json();
    await page.getByLabel("Find a collected product").fill("");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.getByText("2 collected product variants shown.", { exact: true }).waitFor();
    await page.getByRole("tab", { name: "Compare" }).click();
    await page.getByRole("combobox", { name: "Compare with", exact: true }).selectOption(secondKey);
    await page.getByRole("button", { name: "Compare", exact: true }).click();
    await page.locator(".comparison-card").getByText("4.50", { exact: true }).waitFor();
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export report" }).click();
    assert.equal((await download).suggestedFilename(), "review-intelligence-manual-local-browser-fixture.json");
    await page.getByRole("button", { name: "Dark mode" }).click();
    assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
    for (const width of [390, 320]) {
      await page.setViewportSize({ width, height: 800 });
      const { contentWidth, viewportWidth } = await page.evaluate(() => ({
        contentWidth: document.documentElement.scrollWidth,
        viewportWidth: document.documentElement.clientWidth
      }));
      assert.ok(contentWidth <= viewportWidth,
        `At ${width}px, the dashboard is ${contentWidth}px wide in a ${viewportWidth}px viewport`);
    }
    await page.getByRole("button", { name: "Settings", exact: true }).click();
    await page.getByRole("dialog", { name: "API settings" }).waitFor();
    await page.keyboard.press("Escape");
    assert.equal(await page.getByRole("dialog", { name: "API settings" }).count(), 0);
    const link = new URL("/", page.url());
    link.searchParams.set("product", secondKey);
    await page.goto(link.href);
    await page.getByText("Ready to analyze", { exact: true }).waitFor();
    assert.equal(await page.getByRole("combobox", { name: "Collected product", exact: true }).inputValue(), secondKey);
    await page.goto(new URL("/docs", page.url()).href);
    await page.getByRole("heading", { name: "API reference" }).waitFor();
    await page.getByText("POST /api/v1/analysis · Analyze", { exact: true }).waitFor();
    assert.deepEqual(errors, []);
    console.log("Playwright dashboard passed: import, keyboard tabs, analysis, Q&A, citations, search, comparison, export, dialogs and mobile layout");
  } finally {
    await browser.close();
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
