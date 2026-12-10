"use strict";

const lookup = id => document.getElementById(id);
const button = lookup("capture");
const message = lookup("status");
const backendInput = lookup("backend");
const keyInput = lookup("key");
const workspace = lookup("workspace");

function validateBackend(value) {
  const url = new URL(value);
  if (url.protocol !== "http:" || !["localhost", "127.0.0.1"].includes(url.hostname) ||
      url.username || url.password || url.pathname !== "/" || url.search || url.hash) {
    throw new Error("Use an HTTP localhost or 127.0.0.1 backend origin.");
  }
  return url.origin;
}

Promise.all([chrome.storage.local.get("backend"), chrome.storage.session.get("apiKey")]).then(([config, token]) => {
  if (config.backend) backendInput.value = config.backend;
  if (token.apiKey) keyInput.value = token.apiKey;
});

lookup("settings").addEventListener("submit", async event => {
  event.preventDefault();
  try {
    const backend = validateBackend(backendInput.value);
    await chrome.storage.local.set({ backend });
    await chrome.storage.session.set({ apiKey: keyInput.value.trim() });
    message.textContent = "Settings saved.";
  } catch (error) { message.textContent = error.message; }
});

button.addEventListener("click", async () => {
  button.disabled = true;
  workspace.hidden = true;
  message.textContent = "Checking visible reviews…";
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    const url = new URL(tab?.url || "https://example.invalid");
    const supported = /^(www\.)?(amazon\.(com|in|ca|de|fr|it|es|co\.uk|co\.jp|com\.au|com\.br|com\.mx)|flipkart\.com)$/.test(url.hostname);
    if (!supported || url.protocol !== "https:") {
      message.textContent = "Open a supported Amazon or Flipkart product page.";
      return;
    }
    const [{ result }] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: captureVisibleReviews });
    if (result.status !== "ready") {
      message.textContent = result.status === "variant_pending" ? "Wait for the selected product variant to load." :
        result.status === "no_visible_reviews" ? "No visible reviews could be attributed to this product variant." :
        "Open a supported product or review listing.";
      return;
    }
    const current = await chrome.tabs.get(tab.id);
    if (current.url !== tab.url) {
      message.textContent = "The page changed during collection. Run the import again.";
      return;
    }
    const backend = validateBackend(backendInput.value);
    const headers = { "Content-Type": "application/json" };
    if (keyInput.value.trim()) headers.Authorization = "Bearer " + keyInput.value.trim();
    const batch = { product: result.product, source: result.source, reviews: result.reviews };
    const response = await fetch(backend + "/api/v1/reviews", {
      method: "POST", headers, body: JSON.stringify(batch), signal: AbortSignal.timeout(15000)
    });
    if (response.status === 401) throw new Error("Enter the backend key in Backend settings.");
    if (!response.ok) throw new Error("The backend rejected this batch (" + response.status + ").");
    const counts = await response.json();
    message.textContent = counts.inserted + " added · " + counts.duplicates + " already present · visible coverage only.";
    const destination = new URL("/", backend);
    destination.searchParams.set("product", counts.product_key);
    workspace.href = destination.href;
    workspace.hidden = false;
  } catch (error) {
    message.textContent = error.name === "TimeoutError" ? "The backend request timed out." :
      error instanceof TypeError ? "Confirm the local backend is running and reachable." : error.message;
  } finally { button.disabled = false; }
});
