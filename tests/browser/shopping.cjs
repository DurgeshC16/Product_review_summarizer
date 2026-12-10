// Loads the actual MV3 panel and worker. Only fixture marketplace host permissions are pregranted.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");

async function run() {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), "review-shopping-"));
  const extension = path.join(temp, "extension");
  fs.cpSync(path.resolve("extension"), extension, { recursive: true });
  const manifestPath = path.join(extension, "manifest.json");
  const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  const tlsPin = process.env.REVIEW_TEST_TLS_PIN;
  const backendToken = process.env.REVIEW_TEST_API_KEY;
  assert.equal(manifest.side_panel.default_path, "panel.html");
  assert.equal(manifest.content_scripts, undefined);
  assert.ok(!manifest.host_permissions.some(pattern => pattern.includes("amazon.in")));
  manifest.host_permissions.push("https://www.amazon.in/*", "https://www.flipkart.com/*");
  if (tlsPin) manifest.host_permissions.push("https://127.0.0.1/*");
  fs.writeFileSync(manifestPath, JSON.stringify(manifest));
  let context;
  try {
    context = await chromium.launchPersistentContext(path.join(temp, "profile"), {
      headless: true, channel: "chromium", viewport: { width: 320, height: 900 },
      args: ["--disable-extensions-except=" + extension, "--load-extension=" + extension,
        ...(tlsPin ? ["--ignore-certificate-errors-spki-list=" + tlsPin] : [])],
    });
    const origin = new URL(process.env.REVIEW_TEST_ORIGIN || "http://127.0.0.1:8091/").origin;
    const worker = context.serviceWorkers()[0] || await context.waitForEvent("serviceworker");
    await worker.evaluate(backend => chrome.storage.local.set({ backend }), origin);
    const extensionId = new URL(worker.url()).hostname;
    if (process.env.REVIEW_TEST_REAL_CORPUS === "1") {
      const panel = await context.newPage();
      await panel.goto("chrome-extension://" + extensionId + "/panel.html");
      await panel.locator("#catalog > summary").click();
      await panel.getByRole("button", { name: "Search catalog" }).click();
      await panel.locator("#catalog-results button").first().click();
      await panel.getByRole("heading", { name: "Review overview" }).waitFor();
      await panel.locator("#review-results blockquote").first().waitFor();
      const evidence = panel.locator("#review-results").getByRole("link", { name: "Open collection source" }).first();
      assert.match(await evidence.getAttribute("href"), /^https:\/\/huggingface\.co\/datasets\/McAuley-Lab\//);
      await panel.getByLabel("Describe what you’re shopping for").fill("I want excellent sound quality.");
      await panel.getByRole("button", { name: "Find priorities" }).click();
      await panel.getByLabel("Importance of Sound").waitFor();
      await panel.getByRole("button", { name: "Apply priorities" }).click();
      await panel.locator("#suitability").getByRole("heading", { name: "Sound", exact: true }).waitFor();
      console.log("MV3 real-data catalogue passed: published Amazon dataset, review excerpts, source and personalized finding");
      return;
    }
    const original = fs.readFileSync("tests/browser/fixtures/amazon-in.html", "utf8");
    const nextPage = original.replace('id="customer_review-RSHOP3"', 'id="customer_review-RSHOP4"')
      .replace("Good noise isolation during study sessions and comfortable on my ears.",
        "The ANC was excellent on the bus even after 5 months.");
    await context.route("https://www.amazon.in/**", route => route.fulfill({
      contentType: "text/html", body: route.request().url().includes("pageNumber=2") ? nextPage : original,
    }));
    await context.route("https://www.flipkart.com/**", route => route.fulfill({
      contentType: "text/html", path: "tests/browser/fixtures/flipkart-in.html",
    }));
    const market = await context.newPage();
    await market.goto("https://www.amazon.in/dp/B000SHOP01");
    const panel = await context.newPage();
    const errors = [];
    panel.on("pageerror", error => errors.push(error.message));
    await panel.goto("chrome-extension://" + extensionId + "/panel.html");
    if (tlsPin) {
      await panel.locator("#connection > summary").click();
      await panel.locator("#backend").waitFor();
      await panel.locator("#token").fill("incorrect-fixture-token");
      await panel.getByRole("button", { name: "Connect", exact: true }).click();
      await panel.getByText("The backend rejected the access token.", { exact: true }).waitFor();
      await panel.locator("#token").fill(backendToken);
      await panel.getByRole("button", { name: "Connect", exact: true }).click();
      await panel.getByText("Backend connected.", { exact: false }).waitFor();
      console.log("Authenticated HTTPS connection passed with a locally pinned fixture certificate");
    }
    await market.bringToFront();
    // An extension page opened in a test tab uses the same worker, markup and controller as the side panel.
    const update = async () => panel.locator("#refresh-tab").evaluate(button => button.click());
    const collect = async () => {
      await panel.locator("#capture").waitFor();
      await panel.locator("#permission-confirmed").evaluate(input => input.click());
      await panel.locator("#capture").evaluate(button => button.click());
    };
    await update();
    await panel.getByRole("heading", { name: "Hostel Headphones fixture" }).waitFor();
    const captureStart = performance.now();
    await collect();
    await panel.getByText("Analysis covers 3 collected reviews.", { exact: false }).waitFor();
    const captureMilliseconds = Math.round(performance.now() - captureStart);
    await panel.getByText("Marketplace page reports", { exact: false }).waitFor();
    await panel.getByText("₹2,499.50 observed", { exact: false }).waitFor();
    await panel.getByRole("link", { name: "Open original review" }).first().waitFor();
    await panel.locator("#intent").evaluate(input => { input.value = "I need headphones for studying in a noisy hostel."; });
    await panel.locator("#intent-form button").evaluate(button => button.click());
    await panel.getByLabel("Importance of Noise isolation").waitFor();
    await panel.locator("#priority-form button[type=submit]").evaluate(button => button.click());
    await panel.getByText("Reviews disagree", { exact: false }).waitFor();
    if (process.env.REVIEW_TEST_PANEL_SCREENSHOT) {
      await panel.setViewportSize({ width: 390, height: 960 });
      await panel.screenshot({ path: process.env.REVIEW_TEST_PANEL_SCREENSHOT });
      await panel.setViewportSize({ width: 320, height: 900 });
    }
    await panel.getByRole("button", { name: "Read full review" }).first().evaluate(button => button.click());
    await panel.locator("#suitability").getByText("The noise isolation was poor", { exact: false }).waitFor();
    await panel.locator("#question").evaluate(input => { input.value = "What is the noise isolation like?"; });
    await panel.locator("#question-form button").evaluate(button => button.click());
    await panel.locator("#conversation blockquote").first().waitFor();
    await panel.locator("#save").evaluate(button => button.click());
    await panel.getByRole("button", { name: "Saved", exact: true }).waitFor();
    await panel.reload();
    await market.bringToFront();
    await update();
    await panel.getByText("Analysis covers 3 collected reviews.", { exact: false }).waitFor();
    await panel.getByRole("button", { name: "Saved", exact: true }).waitFor();
    await panel.getByLabel("Importance of Noise isolation").waitFor();

    await market.goto("https://www.amazon.in/product-reviews/B000SHOP01?sortBy=recent");
    await update();
    const nextLink = panel.getByRole("link", { name: "Open next review page" });
    await nextLink.waitFor();
    const nextAddress = await nextLink.getAttribute("href");
    assert.equal(nextAddress, "https://www.amazon.in/product-reviews/B000SHOP01?pageNumber=2&sortBy=recent");
    await market.goto(nextAddress);
    await update();
    await panel.getByText("Review page 2", { exact: false }).waitFor();
    await collect();
    await panel.getByText("Analysis covers 4 collected reviews.", { exact: false }).waitFor();
    await panel.getByText("added 1 to the corpus", { exact: false }).waitFor();
    assert.equal(await panel.getByRole("link", { name: "Open next review page" }).count(), 0);
    const stored = await worker.evaluate(() => request("/api/v1/reviews?product_key=amazon:in:B000SHOP01"));
    const rows = stored.reviews;
    const dated = rows.find(row => row.published_date === "2025-04-25");
    assert.equal(dated.timestamp, null);
    assert.equal(dated.verified_purchase, true);
    assert.equal(dated.helpful_votes, 2);
    assert.deepEqual(dated.media_types, ["image"]);
    assert.ok(rows.some(row => row.published_date === "2025-04-26"));

    await market.locator("#ASIN").evaluate(input => { input.value = "B000SHOP02"; });
    await update();
    await panel.getByText("The page is switching variants", { exact: false }).waitFor();
    assert.equal(await panel.locator("#intelligence").isHidden(), true);

    const secondTab = await context.newPage();
    await secondTab.goto("https://www.flipkart.com/cooker/p/itmabc123?pid=INDUCT123");
    await secondTab.bringToFront();
    await update();
    await panel.getByRole("heading", { name: "Induction model fixture" }).waitFor();
    assert.equal(await panel.locator("#conversation").innerText(), "");
    await collect();
    await panel.getByText("Analysis covers 1 collected review.", { exact: false }).waitFor();
    await panel.locator("#saved-list").getByRole("button", { name: "Compare", exact: true }).evaluate(button => button.click());
    await panel.locator("#comparison").getByRole("heading", { name: "Hostel Headphones fixture" }).waitFor();
    await panel.locator("#comparison").getByText("₹2,499.50 observed", { exact: false }).waitFor();
    assert.ok(await panel.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth));
    if (!tlsPin) {
      // A refused local connection produces a visible error and no fallback review content.
      await worker.evaluate(() => chrome.storage.local.set({ backend: "http://127.0.0.1:1" }));
      await panel.locator("#catalog > summary").evaluate(summary => summary.click());
      await panel.getByRole("button", { name: "Search catalog" }).evaluate(button => button.click());
      await panel.getByText("The backend is unreachable", { exact: false }).waitFor();
    }
    assert.deepEqual(errors, []);
    console.log("MV3 shopping flow passed: two tabs, visible capture, incremental deduplication, priorities, exact evidence, Q&A and compare");
    console.log("Fixture click to visible overview: " + captureMilliseconds + " ms");
  } finally {
    if (context) await context.close();
    fs.rmSync(temp, { recursive: true, force: true, maxRetries: 10, retryDelay: 150 });
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
