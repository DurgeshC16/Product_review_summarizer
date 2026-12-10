"use strict";

const byId = id => document.getElementById(id);
const products = byId("product");
const other = byId("other");
const state = { analysis: null, task: null, offset: 0, catalog: [], catalogQuery: "" };
const settingsKey = "review-intelligence-token";
const recentKey = "review-intelligence-recent";
let catalogRequest = 0;
let evidenceRequest = 0;
let answerRequest = 0;
let compareRequest = 0;
byId("token").value = sessionStorage.getItem(settingsKey) || "";
function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  byId("theme").setAttribute("aria-pressed", String(theme === "dark"));
}
setTheme(localStorage.getItem("review-intelligence-theme") ||
  (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
byId("theme").addEventListener("click", () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  setTheme(theme);
  localStorage.setItem("review-intelligence-theme", theme);
});

const tabs = [...document.querySelectorAll(".views [role=tab]")];
function setView(view, focus = false, updateHash = true) {
  const active = tabs.find(tab => tab.getAttribute("aria-controls") === view) || tabs[0];
  for (const tab of tabs) {
    const selected = tab === active;
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
    byId(tab.getAttribute("aria-controls")).hidden = !selected;
  }
  if (updateHash) history.replaceState(null, "", "#" + active.getAttribute("aria-controls"));
  if (focus) active.focus();
}
for (const [index, tab] of tabs.entries()) {
  const open = (target, focus) => setView(tabs[target].getAttribute("aria-controls"), focus);
  tab.addEventListener("click", () => open(index, false));
  tab.addEventListener("keydown", event => {
    const next = { ArrowLeft: (index + tabs.length - 1) % tabs.length, ArrowRight: (index + 1) % tabs.length,
      Home: 0, End: tabs.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    open(next, true);
  });
}
setView(location.hash.slice(1), false, false);
window.addEventListener("hashchange", () => {
  const view = location.hash.slice(1);
  if (tabs.some(tab => tab.getAttribute("aria-controls") === view)) setView(view, false, false);
});
byId("open-import").addEventListener("click", () => byId("import-dialog").showModal());
byId("open-settings").addEventListener("click", () => byId("settings-dialog").showModal());
for (const button of document.querySelectorAll("[data-close]")) {
  button.addEventListener("click", () => byId(button.dataset.close).close());
}

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function status(text, tone = "") {
  const notice = byId("status");
  notice.textContent = text;
  notice.dataset.tone = tone;
}

const number = value => new Intl.NumberFormat().format(value);
const productLabel = product => product.title || product.identifier || product.product_key;
const variantLabel = product => product.platform + " · " + product.market +
  (product.identifier && product.title ? " · " + product.identifier : "");
const reviewCount = count => number(count) + (count === 1 ? " review" : " reviews");

async function api(path, { data, body, signal } = {}) {
  const headers = {};
  if (data !== undefined) headers["Content-Type"] = "application/json";
  if (body !== undefined) headers["X-Review-Upload"] = "1";
  const token = sessionStorage.getItem(settingsKey);
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch(path, {
    method: data !== undefined || body !== undefined ? "POST" : "GET",
    body: data !== undefined ? JSON.stringify(data) : body,
    headers,
    signal
  });
  const result = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401) throw new Error("Enter the API key in Settings.");
    throw new Error(typeof result?.detail === "string" ? result.detail : "The request could not be completed.");
  }
  if (result === null) throw new Error("The service returned an unexpected response.");
  return result;
}

function showCatalog() {
  const panel = byId("catalog");
  const cards = byId("catalog-cards");
  const available = state.catalog.slice(0, 4);
  panel.hidden = !available.length || (!state.catalogQuery && Boolean(state.task || state.analysis));
  cards.replaceChildren();
  if (panel.hidden) return;
  byId("catalog-title").textContent = state.catalogQuery ? "Matching products" : "Browse the catalog";
  for (const product of available) {
    const button = node("button", undefined, "catalog-card");
    button.type = "button";
    button.setAttribute("aria-label", "Analyze " + productLabel(product));
    button.append(node("strong", productLabel(product)),
      node("span", variantLabel(product) + " · " + reviewCount(product.total_reviews)));
    button.addEventListener("click", () => {
      products.value = product.product_key;
      byId("product-query").value = "";
      state.catalogQuery = "";
      analyze();
    });
    cards.append(button);
  }
}

async function refresh(selected, query = "") {
  const request = ++catalogRequest;
  const desired = selected || products.value;
  try {
    const params = new URLSearchParams({q: query, limit: "50", order: "coverage"});
    const data = await api("/api/v1/products?" + params);
    const options = [...data];
    if (desired && !options.some(item => item.product_key === desired)) {
      const matches = await api("/api/v1/products?" + new URLSearchParams({q: desired.slice(-120), limit: "50"}));
      const exact = matches.find(item => item.product_key === desired);
      if (exact) options.unshift(exact);
    }
    if (request !== catalogRequest) return;
    for (const menu of [products, other]) {
      const previous = menu.value;
      menu.length = 1;
      for (const product of options) {
        const label = productLabel(product) + " · " + variantLabel(product) + " · " + reviewCount(product.total_reviews);
        menu.add(new Option(label, product.product_key));
      }
      if (options.some(item => item.product_key === previous)) menu.value = previous;
    }
    if (desired) products.value = desired;
    state.catalog = data;
    state.catalogQuery = query;
    byId("analyze").disabled = !products.value || Boolean(state.task);
    byId("compare-button").disabled = !state.analysis || !other.value || other.value === state.analysis.product.product_key;
    showCatalog();
    if (query && !data.length) status("No collected products match this search.");
    else if (data.length >= 50) status("Showing up to 50 variants, ordered by collected reviews.");
    else if (data.length) status(data.length + (data.length === 1 ? " collected product variant shown." : " collected product variants shown."));
    else status("Import reviews to analyze your first product.");
  } catch (error) {
    if (request === catalogRequest) status(error.message, "error");
  }
}

byId("product-search").addEventListener("submit", event => {
  event.preventDefault();
  status("Searching the catalog…", "busy");
  refresh(undefined, byId("product-query").value.trim());
});

function clearResults() {
  state.analysis = null;
  state.offset = 0;
  answerRequest++;
  compareRequest++;
  for (const id of ["answer", "records", "compare-results", "timeline", "graph", "distribution", "credibility"]) {
    byId(id).replaceChildren();
    byId(id).removeAttribute("aria-busy");
  }
  byId("context-title").textContent = "Select a product";
  byId("context-meta").textContent = "Search the catalog or import a review file.";
  byId("overview-results").hidden = true;
  byId("overview-empty").hidden = false;
  byId("records").textContent = "Analyze a product to browse its reviews.";
  byId("timeline").textContent = "A timeline requires source timestamps.";
  byId("graph").textContent = "Historical edges require pseudonymous reviewer metadata.";
  byId("answer-status").textContent = "Analyze a product to ask about its reviews.";
  byId("compare-status").textContent = "Analyze the first product to begin.";
  byId("evidence-count").textContent = "";
  byId("citation-state").hidden = true;
  byId("pager").hidden = true;
  for (const id of ["export", "filter-button", "ask-button", "compare-button"]) byId(id).disabled = true;
}

function sourceNode(source) {
  const message = source.name + " · " + source.locator + " · collected " + source.collected_at;
  if (!source.url) return node("p", message, "muted small");
  try {
    const url = new URL(source.url);
    if (url.protocol === "https:" && !url.username && !url.password) {
      const link = node("a", message, "small");
      link.href = url.href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      const paragraph = node("p");
      paragraph.append(link);
      return paragraph;
    }
  } catch {}
  return node("p", message, "muted small");
}

const rate = value => value == null ? "—" : Number(value).toFixed(2);

function evidenceCard(item, openInExplorer = false) {
  const card = node("article", undefined, "record");
  card.append(node("p", (item.rating == null ? "Rating unavailable" : rate(item.rating) + " / 5") +
    " · " + (item.language || "Language unavailable") + " · " + item.review_id.slice(0, 12), "record-meta"));
  card.append(node("blockquote", item.quote ?? item.text));
  if (item.risk) {
    const observation = item.observations;
    const risk = item.risk.probability == null ? item.risk.status : item.risk.status + " (" + rate(item.risk.probability) + ")";
    card.append(node("p", "Manipulation risk: " + risk +
      " · Other exact copies: " + observation.exact_text_other_records +
      " · Prior reviews in this corpus: " + (observation.prior_timestamped_reviews_in_corpus ?? "unavailable")));
  }
  for (const source of item.sources) card.append(sourceNode(source));
  if (openInExplorer) card.append(citationButton(item.review_id));
  return card;
}

function renderGraph(graph) {
  const panel = byId("graph");
  panel.replaceChildren();
  if (!graph.edges.length) {
    panel.textContent = "No pseudonymous reviewer history is available for this product.";
    return;
  }
  const reviewer = new Map();
  for (const edge of graph.edges) {
    if (!reviewer.has(edge.reviewer)) reviewer.set(edge.reviewer, []);
    reviewer.get(edge.reviewer).push(edge);
  }
  const selector = node("select");
  selector.setAttribute("aria-label", "Filter by pseudonymous reviewer");
  for (const id of reviewer.keys()) selector.add(new Option("Reviewer " + id.slice(0, 8), id));
  const view = node("ul", undefined, "graph-list");
  const visual = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  visual.setAttribute("class", "graph-visual");
  visual.setAttribute("viewBox", "0 0 280 170");
  visual.setAttribute("aria-hidden", "true");
  function plot(tag, attributes, label) {
    const child = document.createElementNS(visual.namespaceURI, tag);
    for (const [attribute, value] of Object.entries(attributes)) child.setAttribute(attribute, value);
    if (label) child.textContent = label;
    visual.append(child);
  }
  function render() {
    view.replaceChildren();
    visual.replaceChildren();
    const edges = reviewer.get(selector.value) || [];
    for (const edge of edges) {
      view.append(node("li", edge.product + " · " + edge.weight + " review(s)" +
        (edge.first_at ? " · " + edge.first_at.slice(0, 10) + " to " + edge.last_at.slice(0, 10) : "")));
    }
    for (const [index, edge] of edges.slice(0, 6).entries()) {
      const y = 20 + 26 * index;
      plot("line", {x1: 46, x2: 133, y1: 85, y2: y, "stroke-width": Math.min(7, edge.weight + 1)});
      plot("circle", {cx: 133, cy: y, r: 5});
      plot("text", {x: 146, y: y + 4}, edge.product.slice(0, 23));
    }
    plot("circle", {cx: 46, cy: 85, r: 9});
    plot("text", {x: 12, y: 109}, "Reviewer");
    if (edges.length > 6) plot("text", {x: 146, y: 162}, "More edges below");
  }
  selector.addEventListener("change", render);
  panel.append(node("p", graph.reviewers_in_product + " pseudonymous reviewers" + (graph.truncated ? " · Partial graph" : "")),
    selector, visual, view, node("p", graph.shared_products.length + " shown product(s) shared by multiple reviewers. Shared activity is an observation."));
  render();
}

function showRecent(newAnalysis) {
  let items = [];
  try { items = JSON.parse(sessionStorage.getItem(recentKey) || "[]"); } catch {}
  if (newAnalysis) {
    const key = newAnalysis.product.product_key;
    items = [{ key, title: newAnalysis.product.title || key }, ...items.filter(item => item.key !== key)].slice(0, 6);
    sessionStorage.setItem(recentKey, JSON.stringify(items));
  }
  const place = byId("recent");
  byId("history").hidden = !items.length;
  if (!items.length) return;
  place.replaceChildren();
  for (const item of items) {
    const button = node("button", item.title, "quiet");
    button.type = "button";
    button.addEventListener("click", async () => {
      await refresh(item.key);
      if (products.value === item.key) analyze();
    });
    place.append(button);
  }
}

function polarityCounts(counts) {
  const group = node("div", undefined, "polarity-list");
  for (const [label, count] of Object.entries(counts)) {
    const value = node("span", number(count) + " " + label);
    value.dataset.polarity = label;
    group.append(value);
  }
  return group;
}

function citationButton(reviewId) {
  const button = node("button", "Open review " + reviewId.slice(0, 12), "quiet");
  button.type = "button";
  button.addEventListener("click", () => browse(reviewId));
  return button;
}

function renderAnalysis(data) {
  state.analysis = data;
  const address = new URL(location.href);
  address.searchParams.set("product", data.product.product_key);
  history.replaceState(null, "", address);
  byId("overview-empty").hidden = true;
  byId("overview-results").hidden = false;
  byId("export").disabled = false;
  byId("filter-button").disabled = false;
  byId("ask-button").disabled = false;
  byId("compare-button").disabled = !other.value || other.value === data.product.product_key;
  byId("answer-status").textContent = "";
  byId("compare-status").textContent = "";
  byId("context-title").textContent = productLabel(data.product);
  byId("context-meta").textContent = variantLabel(data.product) + " · " + reviewCount(data.total_reviews);
  const values = [number(data.total_reviews), rate(data.raw_rating), rate(data.trust_adjusted_rating)];
  document.querySelectorAll("#metrics strong").forEach((element, i) => { element.textContent = values[i]; });
  const coverage = byId("coverage");
  coverage.textContent = data.status === "insufficient_data" ? "Insufficient data" : "Partial coverage";
  coverage.dataset.tone = "limited";
  byId("collection-meta").textContent = number(data.coverage.timestamped_reviews) + " with timestamps";
  byId("rating-meta").textContent = data.rated_reviews ? "Out of 5 · " + number(data.rated_reviews) + " rated" : "No ratings in this collection";
  byId("trust-meta").textContent = data.adjustment_status === "unassessed" ? "Manipulation risk unassessed" :
    data.trust_adjusted_rating === null ? "Adjustment unavailable" : "Out of 5 · " + number(data.scored_rated_reviews) + " assessed ratings";
  byId("verdict").textContent = data.summary_text;
  const distribution = byId("distribution");
  distribution.replaceChildren();
  const bins = new Map(Object.entries(data.rating_distribution).map(([key, value]) => [Number(key), value]));
  const scores = [...new Set([5, 4, 3, 2, 1, ...bins.keys()])].sort((a, b) => b - a);
  for (const stars of scores) {
    const count = bins.get(stars) || 0;
    const bar = node("div", undefined, "bar");
    const progress = node("progress");
    progress.max = data.rated_reviews || 1;
    progress.value = count;
    progress.setAttribute("aria-label", stars + " stars, " + count + " reviews");
    bar.append(node("span", stars + " ★"), progress, node("span", number(count)));
    distribution.append(bar);
  }
  const assessed = number(data.coverage.assessed_reviews) + " of " + number(data.total_reviews) + " assessed";
  const assessmentBar = node("progress", undefined, "credibility-track");
  assessmentBar.max = data.total_reviews || 1;
  assessmentBar.value = data.coverage.assessed_reviews;
  assessmentBar.setAttribute("aria-label", assessed);
  byId("credibility").replaceChildren(node("p", assessed, "credibility-count"), assessmentBar,
    node("p", data.coverage.assessed_reviews ?
      "Assessment coverage applies to this collection." : "No manipulation assessment is available for this collection.", "muted small"));
  const topics = byId("aspects");
  topics.replaceChildren();
  if (!data.aspects.length) topics.textContent = "No supported aspect mentions were found.";
  for (const aspect of data.aspects) {
    const detail = node("details", undefined, "topic");
    detail.append(node("summary", aspect.name + " · " + aspect.scope + " · " + reviewCount(aspect.review_count)));
    const body = node("div", undefined, "aspect-body");
    body.append(polarityCounts(aspect.counts));
    if (aspect.contradictory) body.append(node("p", "Positive and negative reports both appear."));
    for (const item of aspect.evidence.slice(0, 12)) {
      const citation = node("div", undefined, "aspect-quote");
      citation.append(node("p", item.polarity, "record-meta"));
      for (const quote of item.quotes) citation.append(node("p", quote));
      citation.append(citationButton(item.review_id));
      body.append(citation);
    }
    if (aspect.evidence.length > 12) body.append(node("p", "Export the report for all supporting review IDs."));
    detail.append(body);
    topics.append(detail);
  }
  const timeline = byId("timeline");
  timeline.replaceChildren();
  if (!data.timeline.length) timeline.textContent = "No source timestamps available.";
  for (const point of data.timeline.slice(-8).reverse()) {
    const row = node("div", undefined, "activity-row");
    const detail = node("span", reviewCount(point.reviews) + " · " + point.low_ratings + " low · " + point.high_ratings + " high");
    if (point.activity_spike) detail.append(node("span", " · activity spike", "activity-hint"));
    row.append(node("strong", point.date, "activity-date"), detail);
    timeline.append(row);
  }
  if (data.timeline.length > 8) timeline.append(node("p", "Last 8 review dates shown. See the export for the full timeline.", "small"));
  renderGraph(data.graph);
  showRecent(data);
}

async function browse(reviewId) {
  const analysis = state.analysis;
  if (!analysis) return;
  const request = ++evidenceRequest;
  if (reviewId) setView("evidence");
  const fields = reviewId ? new URLSearchParams({review_id: reviewId}) :
    new URLSearchParams(new FormData(byId("filter")));
  fields.set("product_key", analysis.product.product_key);
  fields.set("offset", reviewId ? 0 : state.offset);
  fields.set("limit", 10);
  if (!fields.get("rating")) fields.delete("rating");
  byId("records").setAttribute("aria-busy", "true");
  try {
    const response = await api("/api/v1/reviews?" + fields);
    if (analysis !== state.analysis || request !== evidenceRequest) return;
    if (response.dataset_version !== analysis.dataset_version) {
      byId("records").textContent = "The collection has changed. Analyze again to refresh the snapshot.";
      byId("citation-state").hidden = true;
      byId("pager").hidden = true;
      byId("evidence-count").textContent = "";
      return;
    }
    byId("evidence-count").textContent = number(response.total) + " matching";
    byId("citation-state").hidden = !reviewId;
    byId("records").replaceChildren(...response.reviews.map(item => evidenceCard(item)));
    if (!response.reviews.length) byId("records").textContent = reviewId ? "This cited review is unavailable." : "No reviews match the selected filters.";
    byId("pager").hidden = Boolean(reviewId) || response.total <= 10;
    byId("page-range").textContent = "Showing " + (state.offset + 1) + "–" +
      (state.offset + response.reviews.length) + " of " + number(response.total);
    byId("prev").disabled = state.offset === 0;
    byId("next").disabled = state.offset + 10 >= response.total;
    if (reviewId) {
      const section = byId("evidence");
      section.tabIndex = -1;
      section.focus({preventScroll: true});
      section.scrollIntoView({block: "start"});
    }
  } catch (error) {
    if (analysis === state.analysis && request === evidenceRequest) byId("records").textContent = error.message;
  } finally {
    if (request === evidenceRequest) byId("records").removeAttribute("aria-busy");
  }
}

async function analyze() {
  if (!products.value) {
    status("Select a collected product.", "error");
    return;
  }
  const key = products.value;
  if (state.task) requestCancellation(state.task);
  const task = new AbortController();
  state.task = task;
  byId("cancel").hidden = false;
  byId("analyze").disabled = true;
  clearResults();
  showCatalog();
  setView("overview");
  byId("context-title").textContent = key;
  byId("context-meta").textContent = "Analysis in progress";
  byId("overview-empty").querySelector("h2").textContent = "Analyzing reviews";
  byId("overview-empty").querySelector("p").textContent = "Results will appear once the analysis is complete.";
  status("Analyzing collected reviews…", "busy");
  try {
    let job = await api("/api/v1/jobs", { data: { product_key: key } });
    task.jobID = job.id;
    if (task.signal.aborted) {
      await requestCancellation(task);
      return;
    }
    while (["queued", "running"].includes(job.status) && !task.signal.aborted) {
      status(job.status === "queued" ? "Analysis queued…" : "Analyzing collected reviews…", "busy");
      await new Promise(resolve => setTimeout(resolve, 550));
      if (task.signal.aborted) return;
      job = await api("/api/v1/jobs/" + job.id, { signal: task.signal });
    }
    if (state.task !== task) return;
    if (job.status === "cancelled") { status("Analysis cancelled."); return; }
    if (job.status !== "complete") throw new Error(job.error || "Analysis unavailable.");
    const data = job.result;
    renderAnalysis(data);
    status("Analysis ready · " + productLabel(data.product));
    showCatalog();
    state.offset = 0;
    await browse();
  } catch (error) {
    if (state.task === task && !task.signal.aborted) status(error.message, "error");
  } finally {
    if (state.task === task) {
      state.task = null;
      byId("analyze").disabled = !products.value;
      byId("cancel").hidden = true;
      resetEmptyOverview();
      showCatalog();
    }
  }
}

function resetEmptyOverview() {
  byId("overview-empty").querySelector("h2").textContent = "Start an analysis";
  byId("overview-empty").querySelector("p").textContent = "Choose a collected product above to see rating coverage and review findings.";
  if (!state.analysis) {
    byId("context-title").textContent = products.value || "Select a product";
    byId("context-meta").textContent = products.value ? "Ready to analyze" : "Search the catalog or import a review file.";
  }
}

async function requestCancellation(task) {
  task.abort();
  if (!task.jobID) return;
  try {
    const job = await api("/api/v1/jobs/" + task.jobID + "/cancel", { body: "" });
    if (state.task === task || !state.task) {
      status(job.status === "cancelled" ? "Analysis cancelled." : "Analysis already ended.");
    }
  } catch (error) {
    if (state.task === task || !state.task) status(error.message);
  }
}

byId("analyze").addEventListener("click", analyze);
byId("cancel").addEventListener("click", () => { if (state.task) requestCancellation(state.task); });
products.addEventListener("change", () => {
  if (state.task) {
    requestCancellation(state.task);
    state.task = null;
    byId("cancel").hidden = true;
  }
  clearResults();
  byId("analyze").disabled = !products.value;
  resetEmptyOverview();
  showCatalog();
  status(products.value ? "Product selected. Analyze to load the latest snapshot." : "Select a product from the catalog.");
});
byId("settings-form").addEventListener("submit", event => {
  event.preventDefault();
  if (state.task) requestCancellation(state.task);
  sessionStorage.setItem(settingsKey, byId("token").value.trim());
  clearResults();
  byId("settings-dialog").close();
  refresh();
});
byId("filter").addEventListener("submit", event => { event.preventDefault(); state.offset = 0; browse(); });
byId("clear-citation").addEventListener("click", async () => {
  await browse();
  byId("filter").elements.namedItem("text").focus();
});
byId("prev").addEventListener("click", () => { state.offset = Math.max(0, state.offset - 10); browse(); });
byId("next").addEventListener("click", () => { state.offset += 10; browse(); });

byId("ask").addEventListener("submit", async event => {
  event.preventDefault();
  const analysis = state.analysis;
  const panel = byId("answer");
  if (!analysis) return;
  const request = ++answerRequest;
  const output = byId("answer-status");
  byId("ask-button").disabled = true;
  output.textContent = "Finding review evidence…";
  panel.replaceChildren();
  panel.setAttribute("aria-busy", "true");
  try {
    const result = await api("/api/v1/answer", { data: { product_key: analysis.product.product_key,
      question: byId("question").value.trim() } });
    if (analysis !== state.analysis || request !== answerRequest) return;
    if (result.dataset_version !== analysis.dataset_version) {
      output.textContent = "The collection has changed. Analyze again to refresh the snapshot.";
      return;
    }
    output.textContent = result.answer;
    for (const finding of result.aspect_findings || []) {
      const detail = node("details", undefined, "record");
      detail.append(node("summary", finding.aspect + " · " + finding.review_count + " collected mentions"));
      const references = node("div", undefined, "aspect-body");
      references.append(polarityCounts(finding.counts));
      for (const item of finding.evidence.slice(0, 12)) {
        const entry = node("div", undefined, "aspect-quote");
        entry.append(node("p", item.quotes[0] || item.polarity, "small"), citationButton(item.review_id));
        references.append(entry);
      }
      detail.append(references);
      panel.append(detail);
    }
    panel.append(...result.evidence.map(item => evidenceCard(item, true)));
    if (result.generation.status === "degraded") {
      panel.prepend(node("p", "Ollama unavailable. Showing retrieval results.", "small muted"));
    }
  } catch (error) {
    if (request === answerRequest) output.textContent = error.message;
  } finally {
    if (request === answerRequest) {
      panel.removeAttribute("aria-busy");
      byId("ask-button").disabled = !state.analysis;
    }
  }
});

function syncCompareButton() {
  byId("compare-button").disabled = !state.analysis || !other.value ||
    other.value === state.analysis.product.product_key;
}
other.addEventListener("change", () => {
  compareRequest++;
  byId("compare-results").replaceChildren();
  byId("compare-status").textContent = "";
  syncCompareButton();
});

byId("compare").addEventListener("submit", async event => {
  event.preventDefault();
  const analysis = state.analysis;
  const candidate = other.value;
  const panel = byId("compare-results");
  if (!analysis || !candidate || candidate === analysis.product.product_key) return;
  const request = ++compareRequest;
  const output = byId("compare-status");
  output.textContent = "Comparing collected reviews…";
  byId("compare-button").disabled = true;
  panel.replaceChildren();
  try {
    const result = await api("/api/v1/compare", { data: { product_keys: [analysis.product.product_key, candidate] } });
    if (request !== compareRequest || analysis !== state.analysis || candidate !== other.value) return;
    output.textContent = "Each variant is evaluated on its own review collection.";
    const cards = node("div", undefined, "comparison-grid");
    for (const product of result.products) {
      const card = node("article", undefined, "comparison-card");
      const metrics = node("dl");
      for (const [label, value] of [
        ["Collected reviews", number(product.total_reviews)],
        ["Raw rating", rate(product.raw_rating)],
        ["Trust-adjusted rating", rate(product.trust_adjusted_rating)]
      ]) metrics.append(node("dt", label), node("dd", value));
      card.append(node("h3", productLabel(product.product)), node("p", variantLabel(product.product), "muted small"), metrics);
      cards.append(card);
    }
    panel.replaceChildren(cards);
  } catch (error) {
    if (request === compareRequest) output.textContent = error.message;
  } finally {
    if (request === compareRequest) syncCompareButton();
  }
});

byId("import").addEventListener("submit", async event => {
  event.preventDefault();
  const file = byId("file").files[0];
  const message = byId("import-status");
  const form = new FormData(event.currentTarget);
  const params = new URLSearchParams([...form].filter(([, value]) => typeof value === "string" && value));
  const format = file?.name.split(".").at(-1).toLowerCase();
  if (!file || !["csv", "jsonl"].includes(format) || file.size > 2 * 1024 * 1024) {
    message.textContent = "Choose a CSV or JSONL file of at most 2 MiB.";
    return;
  }
  params.set("file_format", format);
  message.textContent = "Validating and importing…";
  byId("import-button").disabled = true;
  try {
    const result = await api("/api/v1/uploads?" + params, { body: file });
    message.textContent = result.inserted + " added · " + result.duplicates + " already present.";
    byId("import-dialog").close();
    byId("file").value = "";
    byId("product-query").value = "";
    await refresh(result.product_key);
    if (products.value === result.product_key) await analyze();
  } catch (error) { message.textContent = error.message; }
  finally { byId("import-button").disabled = false; }
});

byId("export").addEventListener("click", () => {
  if (!state.analysis) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(state.analysis, null, 2)], { type: "application/json" }));
  const link = node("a");
  link.href = url;
  link.download = "review-intelligence-" + state.analysis.product.product_key.replace(/[^A-Za-z0-9-]+/g, "-") + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
const linkedProduct = new URLSearchParams(location.search).get("product");
const validLink = /^[a-z0-9_.-]{1,100}:[a-z0-9_.-]{1,100}:[a-zA-Z0-9_.-]{1,100}$/.test(linkedProduct || "");
refresh(validLink ? linkedProduct : undefined).then(() => {
  if (linkedProduct && products.value === linkedProduct) resetEmptyOverview();
});
showRecent();
