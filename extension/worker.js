"use strict";

importScripts("connection.js", "capture.js");

const PANEL = chrome.runtime.getURL("panel.html");
const routes = {
  analysis: "/api/v1/analysis", intent: "/api/v1/shopping/intent",
  discover: "/api/v1/shopping/discover", answer: "/api/v1/answer",
};

chrome.runtime.onInstalled.addListener(() => {
  chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(console.error);
});

async function request(path, body, timeout = 12000) {
  const { backend = DEFAULT_BACKEND } = await chrome.storage.local.get("backend");
  const origin = backendOrigin(backend);
  if (!await chrome.permissions.contains({ origins: [backendPermission(origin)] })) {
    throw new Error("Grant access to your selected backend in Connection.");
  }
  const { credentials } = await chrome.storage.session.get("credentials");
  const token = credentials?.origin === origin ? credentials.token : "";
  if (new URL(origin).protocol === "https:" && !token) {
    throw new Error("Enter the access token for this HTTPS backend.");
  }
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = "Bearer " + token;
  let response;
  try {
    response = await fetch(origin + path, {
      method: body === undefined ? "GET" : "POST", headers, credentials: "omit", redirect: "error",
      body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(timeout),
    });
  } catch (error) {
    if (error.name === "TimeoutError") throw Object.assign(new Error("The backend timed out. Try again."), { code: "timeout" });
    throw new Error("The backend is unreachable or redirected the request. Check Connection.");
  }
  if (!response.ok) {
    const messages = { 401: "The backend rejected the access token.", 404: "No collected reviews for this variant.",
      409: "A previously collected review has conflicting fields.", 422: "The backend rejected the request. Check that it supports this extension version.",
      429: "The backend is busy. Retry shortly.", 503: "The review service is temporarily unavailable." };
    throw Object.assign(new Error(messages[response.status] || "The review service could not complete the request."),
      { status: response.status });
  }
  return response.json();
}

async function readTab(tabId, collect) {
  if (!Number.isInteger(tabId)) return { status: "unsupported" };
  const tab = await chrome.tabs.get(tabId);
  if (!tab.active) return { status: "tab_changed" };
  const url = marketplaceTab(tab.url);
  if (!url) return { status: tab.url ? "unsupported" : "permission_needed" };
  let result;
  try {
    [{ result }] = await chrome.scripting.executeScript({
      target: { tabId, frameIds: [0] }, func: captureVisibleReviews, args: [collect ? "collect" : "context"],
    });
  } catch {
    return { status: "permission_needed" };
  }
  const current = await chrome.tabs.get(tabId);
  if (!current.active || current.url !== tab.url) return { status: "tab_changed" };
  if (result.product && !marketplaceTab(result.source?.url)) return { status: "unsupported" };
  return result;
}

async function collect(tabId) {
  const result = await readTab(tabId, true);
  if (result.status !== "ready") return result;
  const summary = { received: 0, inserted: 0, duplicates: 0 };
  const encoder = new TextEncoder();
  let pending = [];
  let bytes = 0;
  let warning;
  async function submit() {
    if (!pending.length) return;
    const saved = await request("/api/v1/reviews", { product: result.product, source: result.source, reviews: pending });
    if (saved.product_key !== productKey(result.product)) throw new Error("The backend returned a different product.");
    for (const name of Object.keys(summary)) summary[name] += saved[name];
    pending = [];
    bytes = 0;
  }
  try {
    for (const review of result.reviews) {
      const size = encoder.encode(JSON.stringify(review)).byteLength + 1;
      if (bytes + size > 800000) await submit();
      pending.push(review);
      bytes += size;
    }
    await submit();
  } catch (error) {
    if (!summary.received) throw error;
    warning = error.message;
  }
  return { status: warning ? "partial_import" : "ready", product: result.product, source: result.source,
    review_page: result.review_page, next_review_page: result.next_review_page, coverage: result.coverage, imported: summary, warning,
    price: result.price ? { ...result.price, observed_at: new Date().toISOString() } : undefined };
}

async function answer(payload) {
  if (!payload?.use_provider) return request(routes.answer, payload);
  try {
    return await request(routes.answer, payload, 8000);
  } catch (error) {
    if (error.code !== "timeout") throw error;
    const result = await request(routes.answer, { ...payload, use_provider: false });
    return { ...result, generation: { status: "degraded" } };
  }
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (sender.id !== chrome.runtime.id || sender.url !== PANEL || !message || typeof message.type !== "string") return false;
  let operation;
  if (message.type === "context") operation = readTab(message.tabId, false);
  else if (message.type === "collect") operation = collect(message.tabId);
  else if (message.type === "catalog") {
    operation = request("/api/v1/products?" + new URLSearchParams({
      q: String(message.query || "").slice(0, 120), limit: "20", order: "coverage",
    }));
  } else if (message.type === "review" && /^[a-f0-9]{64}$/.test(message.reviewId)) {
    operation = request("/api/v1/reviews?" + new URLSearchParams({
      product_key: message.key, review_id: message.reviewId, limit: "1",
    }));
  } else if (message.type === "answer") operation = answer(message.payload);
  else if (Object.hasOwn(routes, message.type)) operation = request(routes[message.type], message.payload);
  else return false;
  operation.then(value => sendResponse({ value }), error => sendResponse({ error: error.message, status: error.status }));
  return true;
});

chrome.tabs.onRemoved.addListener(tabId => chrome.storage.session.remove("capture:" + tabId));
