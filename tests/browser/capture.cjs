const assert = require("node:assert/strict");
const { resolve } = require("node:path");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");

async function main() {
  const browser = await chromium.launch({
    headless: true,
    ...(process.env.PLAYWRIGHT_CHROMIUM ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM } : {})
  });
  const page = await browser.newPage();
  const marketplace = "https://www.amazon.com";
  const destination = marketplace + "/dp/B000000001";
  await page.route(destination, route => route.fulfill({ contentType: "text/html", body:
    '<h1 id="productTitle">Capture test fixture</h1><input id="ASIN" value="B000000001">' +
    '<div id="customer_review-R123" data-hook="review"><p data-hook="review-body">Visible sample</p>' +
    '<span data-hook="review-star-rating">4.0 out of 5 stars</span><span data-hook="avp-badge">Verified Purchase</span>' +
    '<a href="/gp/customer-reviews/R123?track=1">Review permalink</a></div>' +
    '<div data-hook="review"><p data-hook="review-body">Missing values stay absent</p></div>' +
    '<div data-hook="review" hidden><p data-hook="review-body">Hidden data</p></div>' +
    '<div data-hook="review"><p data-hook="review-body">Different variant</p>' +
    '<a data-hook="format-strip" href="/dp/B000000002">Variant</a></div>'
  }));
  try {
    await page.goto(destination);
    await page.addScriptTag({ path: resolve("extension/capture.js") });
    const result = await page.evaluate(() => captureVisibleReviews());
    assert.equal(result.status, "ready");
    assert.equal(result.product.identifier, "B000000001");
    assert.equal(result.reviews.length, 2);
    assert.equal(result.reviews[0].rating, 4);
    assert.equal(result.reviews[0].verified_purchase, true);
    assert.equal(result.reviews[0].url, marketplace + "/gp/customer-reviews/R123");
    assert.deepEqual(result.reviews[1], { text: "Missing values stay absent" });
    assert.equal("reviewer_id" in result.reviews[0], false);
    assert.equal("timestamp" in result.reviews[0], false);
    await page.locator("#ASIN").evaluate(element => { element.value = "B000000002"; });
    assert.equal((await page.evaluate(() => captureVisibleReviews())).status, "variant_pending");
    console.log("Playwright capture passed: visible review, explicit variant, missing metadata and safe provenance");
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
