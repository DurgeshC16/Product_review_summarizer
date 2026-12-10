"use strict";

const $ = id => document.getElementById(id);
const PAGE_SIZE = 8;
const state = { origin: DEFAULT_BACKEND, product: null, tabId: null, context: null, analysis: null,
  priorities: [], aspects: [], epoch: 0, reviewRequest: 0, offset: 0, filters: null, previousQuestion: "", saved: [] };

function element(tag, text, className) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (className) item.className = className;
  return item;
}

async function send(type, details = {}) {
  const response = await chrome.runtime.sendMessage({ type, ...details });
  if (!response || response.error) {
    throw Object.assign(new Error(response?.error || "The extension connection closed. Reopen the panel."),
      { status: response?.status });
  }
  return response.value;
}

function link(label, address, base = state.origin) {
  let url;
  try { url = new URL(address, base); } catch { return null; }
  if (!(url.protocol === "https:" || url.origin === state.origin) || url.username || url.password) return null;
  const anchor = element("a", label);
  anchor.href = url.href;
  anchor.target = "_blank";
  anchor.rel = "noopener noreferrer";
  return anchor;
}

const variant = product => [product.platform === "amazon" ? "Amazon" : product.platform === "flipkart" ? "Flipkart" : product.platform,
  product.market, product.identifier].join(" · ");
const rating = value => typeof value === "number" ? value.toFixed(2) + " / 5" : "Unavailable";
const priceLabel = price => price ? new Intl.NumberFormat("en-IN", { style: "currency", currency: price.currency })
  .format(price.amount) + " observed " + price.observed_at.slice(0, 10) : "Page offer unavailable";
const fitLabels = { insufficient_evidence: "Insufficient evidence", mixed_evidence: "Reviews disagree",
  reported_concerns: "Concerns reported", supportive_evidence: "Supportive reviews" };

function renderTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("theme").textContent = theme === "dark" ? "Light mode" : "Dark mode";
  $("theme").setAttribute("aria-pressed", String(theme === "dark"));
}

function captureEnabled() {
  $("capture").disabled = !state.context?.product || !$("permission-confirmed").checked || state.capturing === true;
}

function resetWorkspace() {
  state.epoch++;
  state.reviewRequest++;
  state.analysis = null;
  state.product = null;
  state.previousQuestion = "";
  state.offset = 0;
  state.filters = null;
  $("intelligence").hidden = true;
  for (const id of ["conversation", "comparison", "suitability", "review-results", "reliability"]) $(id).replaceChildren();
  for (const id of ["question", "question-status", "compare-status", "review-status"]) {
    if (id === "question") $(id).value = ""; else $(id).textContent = "";
  }
  $("follow-up").checked = false;
}

function showContext(result) {
  state.context = result.product ? result : null;
  $("context").textContent = result.product ? variant(result.product) +
    (result.source?.page_number ? " · Review page " + result.source.page_number : "") : "Current tab";
  $("product-title").textContent = result.product?.title || result.product?.identifier || "Open a marketplace product";
  $("status").textContent = ({
    permission_needed: "Open the panel from the marketplace tab or grant that shop access in Connection.",
    variant_pending: "The page is switching variants. Wait for the selection to settle.",
    unsupported: "Open an Amazon or attributable Flipkart variant, or browse collected products.",
    restricted: "The marketplace is showing an access check. Browser collection is unavailable.",
    tab_changed: "The active page changed. Select a product to continue.",
  })[result.status] || "Collect the reviews currently rendered on this page.";
  const reviewPage = marketplaceTab(result.next_review_page || result.review_page);
  $("review-page").hidden = !reviewPage;
  if (reviewPage) {
    $("review-page").href = reviewPage.href;
    $("review-page").textContent = result.next_review_page ? "Open next review page" : "Open marketplace reviews";
  } else $("review-page").removeAttribute("href");
  $("consent-group").hidden = !result.product;
  captureEnabled();
}

async function checkTab() {
  clearTimeout(tabTimer);
  $("permission-confirmed").checked = false;
  resetWorkspace();
  state.context = null;
  captureEnabled();
  $("status").textContent = "Checking the active tab…";
  const epoch = state.epoch;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (epoch !== state.epoch) return;
  state.tabId = tab?.id;
  const result = await send("context", { tabId: state.tabId });
  if (epoch !== state.epoch) return;
  showContext(result);
  if (result.product) {
    const stamp = "capture:" + state.tabId;
    const cached = (await chrome.storage.session.get(stamp))[stamp];
    if (cached?.origin === state.origin && cached.key === productKey(result.product) && epoch === state.epoch) {
      await openProduct(result.product, cached, epoch);
    }
  }
}

function warn(id, error) {
  $(id).textContent = error.message;
  $(id).classList.add("warning");
}

async function submit(form, status, operation) {
  const button = form.querySelector('button[type="submit"]');
  button.disabled = true;
  $(status).classList.remove("warning");
  try { await operation(); } catch (error) { warn(status, error); }
  finally { button.disabled = false; }
}

function metric(name, value) {
  const panel = element("div", undefined, "metric");
  panel.append(element("small", name), element("strong", value));
  return panel;
}

function evidenceCard(review) {
  const card = element("article", undefined, "result");
  if (review.title) card.append(element("h3", review.title));
  const chips = element("div", undefined, "chips");
  const pieces = [review.rating == null ? "Rating unavailable" : rating(review.rating),
    review.verified_purchase === true ? "Verified purchase badge" : null, review.published_date,
    review.language && review.language !== "und" ? review.language : null,
    review.helpful_votes == null ? null : review.helpful_votes + " helpful votes",
    review.media_types?.length ? review.media_types.join(" and ") : null,
    review.critical ? "Critical report" : null];
  for (const item of pieces.filter(Boolean)) chips.append(element("span", item, "chip"));
  card.append(chips, element("blockquote", review.quote));
  if (review.detail?.reported_usage) card.append(element("small", "Reported use · " + review.detail.reported_usage.reported));
  if (review.match_aspects?.length) card.append(element("small", "Topics · " + review.match_aspects.join(", ")));
  const sources = review.sources || [];
  const exact = sources.find(source => {
    const url = marketplaceTab(source.url);
    return source.kind === "browser_visible" && url && /^\/gp\/customer-reviews\/[A-Z0-9]+$/.test(url.pathname);
  });
  const source = exact || sources.find(item => item.url);
  const reference = source && link(exact ? "Open original review" : "Open collection source", source.url);
  if (reference) card.append(reference);
  if (source?.locator && !exact) card.append(element("small", "Source record · " + source.locator));
  return card;
}

function reviewEvidence(identity, quote) {
  const key = productKey(state.product);
  const row = element("div", undefined, "result");
  const button = element("button", "Read full review", "quiet");
  button.type = "button";
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const response = await send("review", { key, reviewId: identity });
      const review = response.reviews.find(item => item.review_id === identity);
      if (!review) throw new Error("That review is no longer available.");
      if (row.isConnected) row.replaceChildren(evidenceCard({ ...review, quote: review.text }));
    } catch (error) {
      if (row.isConnected) row.append(element("p", error.message, "warning"));
      button.disabled = false;
    }
  });
  row.append(element("blockquote", quote), button);
  return row;
}

function renderAnalysis(analysis, capture) {
  $("metrics").replaceChildren(metric("Collected rating", rating(analysis.raw_rating)),
    metric("Trust-adjusted rating", rating(analysis.trust_adjusted_rating)),
    metric("Collected reviews", String(analysis.total_reviews)), metric("Rated reviews", String(analysis.rated_reviews)));
  const report = [
    capture?.price ? priceLabel(capture.price) + ". This is a page snapshot." : "",
    "Partial coverage. Credibility is unassessed for " + (analysis.risk_distribution.unassessed || 0) + " collected reviews.",
    capture?.imported ? "This collection sent " + capture.imported.received + " reviews and added " + capture.imported.inserted + " to the corpus." : "",
    capture?.coverage?.capped ? "This capture reached the 100-review page limit." : "",
    capture?.coverage?.skipped_blocks ? capture.coverage.skipped_blocks + " visible blocks were skipped as duplicates or unattributable." : "",
    capture?.source?.reported_review_total == null ? "" :
      "Marketplace page reports " + capture.source.reported_review_total + " reviews, which may include other variants.",
    capture?.warning || "",
  ].filter(Boolean);
  $("coverage").textContent = report.join(" ");
  const workspace = new URL("/", state.origin);
  workspace.searchParams.set("product", productKey(state.product));
  $("dashboard").href = workspace.href;
  const options = Object.keys(analysis.coverage.languages).map(code => new Option(code === "und" ? "Undetermined" : code, code));
  $("language").replaceChildren(new Option("All languages", ""), ...options);
  $("aspect-filter").replaceChildren(new Option("All aspects", ""), ...analysis.aspects.map(aspect => new Option(aspect.name, aspect.name)));
  const groups = [["What buyers liked", "positive", analysis.summary.strengths],
    ["What buyers disliked", "negative", analysis.summary.weaknesses]];
  $("highlights").replaceChildren(...groups.filter(group => group[2].length).map(([title, polarity, items]) => {
    const section = element("details", undefined, "result");
    section.append(element("summary", title));
    for (const item of items.slice(0, 2)) {
      const evidence = analysis.aspects.find(aspect => aspect.name === item.aspect)?.evidence
        .find(entry => entry.polarity === polarity);
      section.append(element("p", item.aspect + " · " + item.review_ids.length + " reports"));
      if (evidence) section.append(reviewEvidence(evidence.review_id, evidence.quotes[0]));
    }
    return section;
  }));
  renderSaved();
}

async function openProduct(product, capture, epoch = state.epoch) {
  $("status").textContent = "Analyzing collected reviews…";
  const analysis = await send("analysis", { payload: { product_key: productKey(product), top_k: 3 } });
  if (epoch !== state.epoch) return;
  state.product = capture?.price ? { ...product, price: capture.price } : product;
  state.analysis = analysis;
  if (!capture) {
    $("context").textContent = "Collected variant · " + variant(product);
    $("product-title").textContent = product.title || product.identifier;
  }
  $("intelligence").hidden = false;
  $("status").textContent = "Analysis covers " + analysis.total_reviews + " collected review" +
    (analysis.total_reviews === 1 ? "." : "s.");
  renderAnalysis(analysis, capture);
  renderPriorities();
  await searchReviews(0, true);
}

function renderPriorities() {
  $("priority-form").hidden = !state.aspects.length;
  $("add-aspect").replaceChildren(new Option("Choose an aspect", ""),
    ...state.aspects.filter(name => !state.priorities.some(item => item.aspect === name)).map(name => new Option(name, name)));
  $("priorities").replaceChildren(...state.priorities.map((priority, index) => {
    const row = element("div", undefined, "priority");
    const weight = element("select");
    weight.setAttribute("aria-label", "Importance of " + priority.aspect);
    for (let level = 1; level <= 5; level++) weight.add(new Option(String(level), String(level)));
    weight.value = String(priority.weight);
    weight.addEventListener("change", () => { priority.weight = Number(weight.value); });
    const required = element("input");
    required.type = "checkbox";
    required.checked = priority.required;
    required.addEventListener("change", () => { priority.required = required.checked; });
    const label = element("label", undefined, "check");
    label.append(required, document.createTextNode("Required"));
    const remove = element("button", "Remove", "quiet");
    remove.type = "button";
    remove.setAttribute("aria-label", "Remove " + priority.aspect);
    remove.addEventListener("click", () => { state.priorities.splice(index, 1); renderPriorities(); });
    row.append(element("strong", priority.aspect), weight, label, remove);
    return row;
  }));
}

function renderShopping(result) {
  const plan = result.plan.map(item => {
    const card = element("article", undefined, "result");
    const counts = item.counts;
    card.append(element("h3", item.aspect),
      element("p", fitLabels[item.status] + (item.required ? " · Required" : "")),
      element("small", counts.positive + " positive · " + counts.negative + " negative · " + counts.mixed +
        " mixed · " + counts.neutral + " neutral across " + item.review_count + " distinct review texts"));
    for (const entry of item.evidence.slice(0, 3)) card.append(reviewEvidence(entry.review_id, entry.quotes[0]));
    return card;
  });
  const fit = result.suitability;
  const verdict = { insufficient_evidence: "Too little evidence to assess overall fit.",
    required_priority_concerns: "Read the concerns for your required priorities.",
    supportive_evidence: "Collected reviews support the assessed priorities.",
    mixed_evidence: "Collected reviews give a mixed assessment." }[fit.verdict];
  $("suitability").replaceChildren(...(verdict ? [element("p", verdict, "muted"), element("small",
    fit.assessed_priorities + " of " + fit.total_priorities + " priorities have enough evaluative mentions.")] : []), ...plan);
  const complaints = result.recurring_complaints.map(item => {
    const card = element("article", undefined, "result");
    card.append(element("h3", item.aspect),
      element("small", item.scope + " · " + item.reports + " adverse reports among " + item.aspect_mentions + " aspect mentions"),
      ...item.evidence.slice(0, 2).map(entry => reviewEvidence(entry.review_id, entry.quotes[0])));
    return card;
  });
  const usage = result.reported_usage;
  const dates = state.analysis.timeline;
  const timeline = dates.length ? dates[0].date + " to " + dates.at(-1).date + " across " + dates.length + " observed dates." : "Publication dates unavailable.";
  const history = element("details", undefined, "result");
  history.append(element("summary", "Publication timeline · " + dates.length + " dates"));
  for (const day of dates.slice(-12).reverse()) {
    history.append(element("p", day.date + " · " + day.reviews + " reviews · " + day.low_ratings + " rated 1–2 / 5"));
  }
  if (dates.length > 12) history.append(element("small", "The advanced workspace shows earlier dates."));
  $("reliability").replaceChildren(
    element("p", "Timeline · " + timeline),
    element("p", "Reported use · " + (usage.under_30_days || 0) + " under 30 days · " +
      (usage["30_to_89_days"] || 0) + " at 30–89 days · " + (usage["90_days_or_more"] || 0) + " at 90+ days"),
    element("small", result.distinct_texts + " distinct collected texts. Usage and complaints are self-reported."),
    ...(complaints.length ? complaints : [element("small", "Too few matching reports to show a recurring complaint.")]));
  if (dates.length) $("reliability").append(history);
  for (const finding of result.long_term_findings) {
    const card = element("article", undefined, "result");
    card.append(element("h3", finding.name + " after reported 90+ days"),
      element("small", finding.review_count + " distinct mentions · " + finding.counts.negative + " negative · " +
        finding.counts.mixed + " mixed · " + finding.counts.positive + " positive"),
      ...finding.evidence.map(entry => reviewEvidence(entry.review_id, entry.quotes[0])));
    $("reliability").append(card);
  }
}

function readFilters() {
  return { query: $("query").value.trim(), verified_only: $("verified").checked, detailed_only: $("detailed").checked,
    media_only: $("media").checked, long_term_only: $("long-term").checked, language: $("language").value || null,
    opinion: $("opinion").value, aspect: $("aspect-filter").value || null, published_since: $("since").value || null };
}

async function searchReviews(offset, resetFilters = false) {
  if (!state.product) return;
  if (resetFilters || !state.filters) state.filters = readFilters();
  const request = ++state.reviewRequest;
  const epoch = state.epoch;
  $("review-status").textContent = "Finding matching evidence…";
  const result = await send("discover", { payload: {
    product_key: productKey(state.product), priorities: state.priorities, ...state.filters, limit: PAGE_SIZE, offset,
  } });
  if (epoch !== state.epoch || request !== state.reviewRequest) return;
  state.offset = offset;
  $("review-results").replaceChildren(...result.reviews.map(evidenceCard));
  $("review-status").textContent = result.reviews.length
    ? (offset + 1) + "–" + (offset + result.reviews.length) + " of " + result.ranked_distinct + " ranked matches"
    : "No collected reviews match these requirements and filters.";
  $("previous-reviews").hidden = !offset;
  $("more-reviews").hidden = offset + PAGE_SIZE >= result.ranked_distinct || offset + PAGE_SIZE > 500;
  renderShopping(result);
}

function renderSaved() {
  const result = $("saved-list");
  result.replaceChildren();
  const current = state.product ? productKey(state.product) : "";
  $("save").textContent = state.saved.some(item => productKey(item) === current) ? "Saved" : "Save product";
  $("save").disabled = !current || state.saved.some(item => productKey(item) === current) || state.saved.length >= 30;
  if (!state.saved.length) result.append(element("p", "Save collected variants to compare them across tabs.", "muted"));
  for (const item of state.saved) {
    const card = element("article", undefined, "result");
    const controls = element("div", undefined, "actions");
    const open = element("button", "Open", "quiet");
    open.type = "button";
    open.addEventListener("click", () => chooseCatalog(item));
    const remove = element("button", "Remove", "quiet");
    remove.type = "button";
    remove.addEventListener("click", async () => {
      state.saved = state.saved.filter(value => productKey(value) !== productKey(item));
      await chrome.storage.local.set({ ["saved:" + state.origin]: state.saved });
      renderSaved();
    });
    controls.append(open, remove);
    if (current && current !== productKey(item)) {
      const compare = element("button", "Compare", "quiet");
      compare.type = "button";
      compare.addEventListener("click", () => compareWith(item).catch(error => warn("compare-status", error)));
      controls.append(compare);
    }
    card.append(element("strong", item.title || item.identifier), element("small", variant(item)), controls);
    result.append(card);
  }
}

async function compareWith(item) {
  const epoch = state.epoch;
  const current = state.analysis;
  const selected = state.product;
  const priorities = state.priorities;
  $("compare-status").textContent = "Comparing two collected variants…";
  const [other, left, right] = await Promise.all([
    send("analysis", { payload: { product_key: productKey(item), top_k: 2 } }),
    ...[selected, item].map(product => send("discover", { payload: { product_key: productKey(product), priorities, limit: 1 } })),
  ]);
  if (epoch !== state.epoch) return;
  $("comparison").replaceChildren(...[[current, left, selected.price], [other, right, item.price]].map(([analysis, shopping, price]) => {
    const card = element("article", undefined, "result");
    card.append(element("h3", analysis.product.title || analysis.product.identifier),
      element("small", variant(analysis.product)),
      element("p", rating(analysis.raw_rating) + " · " + analysis.total_reviews + " collected reviews"),
      element("small", "Adjusted rating · " + rating(analysis.trust_adjusted_rating)),
      element("small", priceLabel(price)));
    for (const plan of shopping.plan) card.append(element("p", plan.aspect + " · " + fitLabels[plan.status]));
    card.append(element("small", (shopping.reported_usage["90_days_or_more"] || 0) + " reports of at least 90 days of use"));
    for (const issue of shopping.recurring_complaints.slice(0, 2)) {
      card.append(element("small", issue.aspect + " · " + issue.reports + " adverse reports"));
    }
    return card;
  }));
  $("compare-status").textContent = "Separate variants and review samples. Listed prices are dated page observations.";
}

function chooseCatalog(product) {
  resetWorkspace();
  openProduct(product, null).catch(error => warn("status", error));
}

$("theme").addEventListener("click", async () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  renderTheme(theme);
  await chrome.storage.local.set({ theme });
});
$("permission-confirmed").addEventListener("change", captureEnabled);
$("refresh-tab").addEventListener("click", () => checkTab().catch(error => warn("status", error)));
$("capture").addEventListener("click", async () => {
  const tabId = state.tabId;
  resetWorkspace();
  const epoch = state.epoch;
  state.capturing = true;
  captureEnabled();
  $("status").textContent = "Collecting rendered reviews on this page…";
  try {
    const result = await send("collect", { tabId });
    if (epoch !== state.epoch) return;
    if (!result.imported) {
      showContext(result);
      if (result.status === "no_visible_reviews") {
        $("status").textContent = "No rendered reviews matched this variant. Open a permitted review page or browse collected products.";
      }
      return;
    }
    const capture = { ...result, origin: state.origin, key: productKey(result.product) };
    await chrome.storage.session.set({ ["capture:" + tabId]: capture });
    if (epoch === state.epoch) await openProduct(result.product, capture, epoch);
  } catch (error) {
    if (epoch === state.epoch) warn("status", error);
  } finally {
    state.capturing = false;
    captureEnabled();
  }
});

$("settings").addEventListener("submit", event => {
  event.preventDefault();
  submit(event.currentTarget, "connection-status", async () => {
    const origin = backendOrigin($("backend").value);
    const token = $("token").value.trim();
    if (new URL(origin).protocol === "https:" && !token) throw new Error("An HTTPS backend requires a token.");
    if (new URL(origin).protocol === "https:" && !await chrome.permissions.request({ origins: [backendPermission(origin)] })) {
      throw new Error("Backend permission was declined.");
    }
    await chrome.storage.session.set({ credentials: { origin, token } });
    await chrome.storage.local.set({ backend: origin });
    state.origin = origin;
    $("consent-destination").textContent = origin;
    state.saved = (await chrome.storage.local.get("saved:" + origin))["saved:" + origin] || [];
    await checkTab();
    await send("catalog", { query: "" });
    $("connection-status").textContent = "Backend connected. Review text is sent here only after you choose to collect.";
    renderSaved();
  });
});

for (const [id, site] of [["authorize-amazon", "amazon.in"], ["authorize-flipkart", "flipkart.com"]]) {
  $(id).addEventListener("click", async () => {
    try {
      const allowed = await chrome.permissions.request({ origins: ["https://www." + site + "/*", "https://" + site + "/*"] });
      $("connection-status").textContent = allowed ? "Marketplace tab access granted." : "Marketplace permission was declined.";
      if (allowed) await checkTab();
    } catch (error) { warn("connection-status", error); }
  });
}

$("catalog-search").addEventListener("submit", event => {
  event.preventDefault();
  submit(event.currentTarget, "catalog-status", async () => {
    if (!$("catalog-query").value.trim()) $("catalog-status").textContent = "Loading collected products…";
    const result = await send("catalog", { query: $("catalog-query").value.trim() });
    $("catalog-status").textContent = result.length ? result.length + " collected variants shown." : "No collected variants match.";
    $("catalog-results").replaceChildren(...result.map(product => {
      const row = element("article", undefined, "result");
      const button = element("button", "Open " + (product.title || product.identifier), "quiet");
      button.type = "button";
      button.addEventListener("click", () => chooseCatalog(product));
      row.append(button, element("small", variant(product) + " · " + product.total_reviews + " reviews"));
      return row;
    }));
  });
});

$("intent-form").addEventListener("submit", event => {
  event.preventDefault();
  submit(event.currentTarget, "intent-status", async () => {
    const epoch = state.epoch;
    const intent = await send("intent", { payload: { text: $("intent").value.trim() } });
    if (epoch !== state.epoch) return;
    state.priorities = intent.priorities;
    state.aspects = intent.available_aspects;
    renderPriorities();
    $("intent-status").textContent = [intent.category, ...(intent.use_cases || []),
      intent.budget ? (intent.budget.currency ? intent.budget.currency + " " : "") + intent.budget.amount + " stated budget." : null,
      state.priorities.length ? "Review or adjust your priorities below." : "Choose priorities below."].filter(Boolean).join(" · ");
  });
});

$("add-aspect").addEventListener("change", () => {
  if (!$("add-aspect").value || state.priorities.length >= 10) return;
  state.priorities.push({ aspect: $("add-aspect").value, weight: 3, required: false });
  renderPriorities();
});

$("priority-form").addEventListener("submit", event => {
  event.preventDefault();
  submit(event.currentTarget, "intent-status", async () => {
    await chrome.storage.local.set({ preferences: { priorities: state.priorities, aspects: state.aspects } });
    $("intent-status").textContent = "Priorities applied to this and other collected variants.";
    await searchReviews(0, true);
  });
});

$("discovery-form").addEventListener("submit", event => {
  event.preventDefault();
  submit(event.currentTarget, "review-status", () => searchReviews(0, true));
});
for (const [id, direction] of [["previous-reviews", -1], ["more-reviews", 1]]) {
  $(id).addEventListener("click", () => searchReviews(state.offset + direction * PAGE_SIZE).catch(error => warn("review-status", error)));
}

$("question-form").addEventListener("submit", event => {
  event.preventDefault();
  submit(event.currentTarget, "question-status", async () => {
    const epoch = state.epoch;
    const product = state.product;
    const current = $("question").value.trim();
    const previous = $("follow-up").checked ? state.previousQuestion : "";
    const question = previous ? current.slice(0, 260) + " Previous question: " + previous.slice(0, 119) : current;
    $("question-status").textContent = "Searching reviews for this variant…";
    const answer = await send("answer", { payload: { product_key: productKey(product), question, top_k: 4,
      use_provider: $("deeper-answer").checked } });
    if (epoch !== state.epoch) return;
    state.previousQuestion = current;
    const item = element("article", undefined, "result");
    item.append(element("h3", current), element("p", answer.answer), ...answer.evidence.map(evidenceCard));
    if (answer.generation?.status && answer.generation.status !== "selected") {
      item.append(element("small", "Evidence retrieval used for this response."));
    }
    $("conversation").append(item);
    if ($("conversation").childElementCount > 4) $("conversation").firstElementChild.remove();
    $("question-status").textContent = "";
    $("question").value = "";
  });
});

$("save").addEventListener("click", async () => {
  if (!state.product || state.saved.length >= 30) return;
  state.saved = state.saved.concat(state.product);
  await chrome.storage.local.set({ ["saved:" + state.origin]: state.saved });
  renderSaved();
});

let tabTimer;
function scheduleCheck() {
  clearTimeout(tabTimer);
  tabTimer = setTimeout(() => checkTab().catch(error => warn("status", error)), 200);
}
chrome.tabs.onActivated.addListener(scheduleCheck);
chrome.tabs.onUpdated.addListener((tabId, change) => {
  if (tabId === state.tabId && (change.url || change.status === "complete")) scheduleCheck();
});

async function initialize() {
  const config = await chrome.storage.local.get(["backend", "theme", "preferences"]);
  state.origin = backendOrigin(config.backend || DEFAULT_BACKEND);
  $("backend").value = state.origin;
  $("consent-destination").textContent = state.origin;
  const { credentials } = await chrome.storage.session.get("credentials");
  $("token").value = credentials?.origin === state.origin ? credentials.token : "";
  if (config.preferences) {
    state.priorities = config.preferences.priorities;
    state.aspects = config.preferences.aspects;
  }
  state.saved = (await chrome.storage.local.get("saved:" + state.origin))["saved:" + state.origin] || [];
  renderTheme(config.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  renderSaved();
  await checkTab();
}
initialize().catch(error => warn("status", error));
