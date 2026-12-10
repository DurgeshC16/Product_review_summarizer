"use strict";

const byId = id => document.getElementById(id);
const products = byId("product");
const other = byId("other");
const state = { analysis: null, task: null, offset: 0 };
const settingsKey = "review-intelligence-token";
const recentKey = "review-intelligence-recent";
let catalogRequest = 0;
let evidenceRequest = 0;
byId("token").value = sessionStorage.getItem(settingsKey) || "";
document.documentElement.dataset.theme = localStorage.getItem("review-intelligence-theme") ||
  (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
byId("theme").addEventListener("click", () => {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("review-intelligence-theme", root.dataset.theme);
});

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function status(text) {
  byId("status").textContent = text;
}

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
  const result = await response.json();
  if (!response.ok) {
    if (response.status === 401) throw new Error("Enter the API key under API settings.");
    throw new Error(typeof result.detail === "string" ? result.detail : "Check the required fields and try again.");
  }
  return result;
}

async function refresh(selected, query = "") {
  const request = ++catalogRequest;
  try {
    const params = new URLSearchParams({q: query, limit: "50", order: "coverage"});
    const data = await api("/api/v1/products?" + params);
    if (selected && !data.some(item => item.product_key === selected)) {
      const exact = await api("/api/v1/products?" + new URLSearchParams({q: selected, limit: "1"}));
      if (exact[0]?.product_key === selected) data.unshift(exact[0]);
    }
    if (request !== catalogRequest) return;
    for (const menu of [products, other]) {
      const previous = menu.value;
      menu.length = 1;
      for (const product of data) {
        const label = (product.title || product.identifier) + " · " + product.platform + " / " + product.market +
          " · " + product.total_reviews + (product.total_reviews === 1 ? " review" : " reviews");
        menu.add(new Option(label, product.product_key));
      }
      if (data.some(item => item.product_key === previous)) menu.value = previous;
    }
    if (selected) products.value = selected;
    if (query && !data.length) status("No collected products match this search.");
    else if (data.length >= 50) status("Showing the products with the most collected reviews. Search to narrow the list.");
    else if (data.length) status(data.length + " collected product variant(s) shown.");
    else status("Import reviews to analyze your first product.");
  } catch (error) {
    if (request === catalogRequest) status(error.message);
  }
}

byId("product-search").addEventListener("submit", event => {
  event.preventDefault();
  refresh(undefined, byId("product-query").value.trim());
});

function clearResults() {
  for (const id of ["answer", "records", "compare-results", "timeline", "graph", "distribution", "credibility"]) {
    byId(id).replaceChildren();
  }
  byId("coverage").textContent = "Awaiting analysis";
  byId("verdict").textContent = "Choose Analyze product to load the selected variant.";
  byId("aspects").textContent = "";
  byId("evidence-count").textContent = "";
  for (const value of document.querySelectorAll("#metrics strong")) value.textContent = "—";
  state.analysis = null;
  byId("pager").hidden = true;
  byId("export").disabled = true;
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

function evidenceCard(item) {
  const card = node("article", undefined, "record");
  card.append(node("p", (item.rating == null ? "Rating unavailable" : rate(item.rating) + " / 5") +
    " · " + item.language + " · " + item.review_id.slice(0, 12), "muted"));
  card.append(node("blockquote", item.quote ?? item.text));
  if (item.risk) {
    const observation = item.observations;
    const risk = item.risk.probability == null ? item.risk.status : item.risk.status + " (" + rate(item.risk.probability) + ")";
    card.append(node("p", "Manipulation risk: " + risk +
      " · Other exact copies: " + observation.exact_text_other_records +
      " · Prior reviews in this corpus: " + (observation.prior_timestamped_reviews_in_corpus ?? "unavailable")));
  }
  for (const source of item.sources) card.append(sourceNode(source));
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

function renderAnalysis(data) {
  state.analysis = data;
  byId("export").disabled = false;
  const values = [data.total_reviews, rate(data.raw_rating), rate(data.trust_adjusted_rating)];
  document.querySelectorAll("#metrics strong").forEach((element, i) => { element.textContent = values[i]; });
  byId("coverage").textContent = data.status === "insufficient_data" ? "Insufficient data" : "Partial coverage";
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
    bar.append(node("span", stars + "★"), progress, node("span", count));
    distribution.append(bar);
  }
  byId("credibility").textContent = data.coverage.assessed_reviews + " of " + data.total_reviews +
    " assessed. Rating adjustment: " + data.adjustment_status.replaceAll("_", " ") + ".";
  const topics = byId("aspects");
  topics.replaceChildren();
  if (!data.aspects.length) topics.textContent = "No supported aspect mentions were found.";
  for (const aspect of data.aspects) {
    const detail = node("details", undefined, "topic");
    const counts = Object.entries(aspect.counts).map(([label, count]) => count + " " + label).join(" · ");
    detail.append(node("summary", aspect.name + " · " + aspect.scope + " · " + aspect.review_count + " review(s)"));
    const body = node("div", undefined, "aspect-body");
    body.append(node("p", counts));
    if (aspect.contradictory) body.append(node("p", "Positive and negative reports both appear."));
    for (const item of aspect.evidence.slice(0, 12)) {
      body.append(node("p", item.polarity + " · " + item.review_id.slice(0, 12)));
      for (const quote of item.quotes) body.append(node("p", quote));
    }
    if (aspect.evidence.length > 12) body.append(node("p", "Export the report for all supporting review IDs."));
    detail.append(body);
    topics.append(detail);
  }
  byId("timeline").replaceChildren(...data.timeline.map(point => node("div", point.date + " · " + point.reviews +
    " review(s) · " + point.low_ratings + " low · " + point.high_ratings + " high" +
    (point.activity_spike ? " · activity spike" : ""), "small")));
  if (!data.timeline.length) byId("timeline").textContent = "No source timestamps available.";
  renderGraph(data.graph);
  showRecent(data);
}

async function browse(reviewId) {
  const analysis = state.analysis;
  if (!analysis) return;
  const request = ++evidenceRequest;
  const fields = reviewId ? new URLSearchParams({review_id: reviewId}) :
    new URLSearchParams(new FormData(byId("filter")));
  fields.set("product_key", analysis.product.product_key);
  fields.set("offset", reviewId ? 0 : state.offset);
  fields.set("limit", 10);
  if (!fields.get("rating")) fields.delete("rating");
  try {
    const response = await api("/api/v1/reviews?" + fields);
    if (analysis !== state.analysis || request !== evidenceRequest) return;
    if (response.dataset_version !== analysis.dataset_version) {
      status("New reviews are available. Analyze again to refresh the snapshot.");
      return;
    }
    byId("evidence-count").textContent = response.total + " matching";
    byId("records").replaceChildren(...response.reviews.map(evidenceCard));
    if (!response.reviews.length) byId("records").textContent = "No reviews match the selected filters.";
    byId("pager").hidden = response.total <= 10;
    byId("prev").disabled = state.offset === 0;
    byId("next").disabled = state.offset + 10 >= response.total;
    if (reviewId) {
      const section = byId("evidence");
      section.tabIndex = -1;
      section.focus({preventScroll: true});
      section.scrollIntoView({block: "start"});
    }
  } catch (error) {
    if (request === evidenceRequest) status(error.message);
  }
}

async function analyze() {
  if (!products.value) {
    status("Select a collected product.");
    return;
  }
  if (state.task) requestCancellation(state.task);
  const task = new AbortController();
  state.task = task;
  byId("cancel").hidden = false;
  clearResults();
  status("Analyzing collected reviews…");
  try {
    let job = await api("/api/v1/jobs", { data: { product_key: products.value } });
    task.jobID = job.id;
    if (task.signal.aborted) {
      await requestCancellation(task);
      return;
    }
    while (["queued", "running"].includes(job.status) && !task.signal.aborted) {
      status(job.status === "queued" ? "Analysis queued…" : "Analyzing collected reviews…");
      await new Promise(resolve => setTimeout(resolve, 550));
      if (task.signal.aborted) return;
      job = await api("/api/v1/jobs/" + job.id, { signal: task.signal });
    }
    if (state.task !== task) return;
    if (job.status === "cancelled") { status("Analysis cancelled."); return; }
    if (job.status !== "complete") throw new Error(job.error || "Analysis unavailable.");
    const data = job.result;
    renderAnalysis(data);
    status(data.product.title || data.product.product_key);
    state.offset = 0;
    await browse();
  } catch (error) {
    if (state.task === task) status(error.name === "AbortError" ? "Analysis view cancelled." : error.message);
  } finally {
    if (state.task === task) {
      state.task = null;
      byId("cancel").hidden = true;
    }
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
});
byId("connect").addEventListener("click", () => {
  sessionStorage.setItem(settingsKey, byId("token").value.trim());
  clearResults();
  refresh();
});
byId("filter").addEventListener("submit", event => { event.preventDefault(); state.offset = 0; browse(); });
byId("prev").addEventListener("click", () => { state.offset = Math.max(0, state.offset - 10); browse(); });
byId("next").addEventListener("click", () => { state.offset += 10; browse(); });

byId("ask").addEventListener("submit", async event => {
  event.preventDefault();
  const product = state.analysis?.product.product_key;
  const panel = byId("answer");
  if (!product) { panel.textContent = "Analyze a product first."; return; }
  panel.textContent = "Finding review evidence…";
  try {
    const result = await api("/api/v1/answer", { data: { product_key: product, question: byId("question").value } });
    if (product !== state.analysis?.product.product_key) return;
    if (result.dataset_version !== state.analysis.dataset_version) {
      panel.textContent = "The corpus has changed. Analyze again to refresh the snapshot.";
      return;
    }
    panel.replaceChildren(node("p", result.answer, "small"));
    for (const finding of result.aspect_findings || []) {
      const detail = node("details", undefined, "record");
      detail.append(node("summary", finding.aspect + " · " + finding.review_count + " collected mentions"));
      const counts = finding.counts;
      detail.append(node("p", "Rule-based sentiment: " + counts.positive + " positive, " + counts.negative +
        " negative, " + counts.neutral + " neutral, " + counts.mixed + " mixed.", "small"));
      const references = node("ul");
      for (const item of finding.evidence.slice(0, 12)) {
        const entry = node("li");
        const button = node("button", "Open review " + item.review_id.slice(0, 12), "quiet");
        button.addEventListener("click", () => browse(item.review_id));
        entry.append(node("p", item.quotes[0] || item.polarity, "small"), button);
        references.append(entry);
      }
      detail.append(references);
      panel.append(detail);
    }
    panel.append(...result.evidence.map(evidenceCard));
    if (result.generation.status === "degraded") panel.append(node("p", "Ollama unavailable. Showing retrieval results.", "small"));
  } catch (error) { panel.textContent = error.message; }
});

byId("compare").addEventListener("submit", async event => {
  event.preventDefault();
  const panel = byId("compare-results");
  if (!state.analysis || !other.value || other.value === state.analysis.product.product_key) {
    panel.textContent = "Analyze a product and choose a different variant.";
    return;
  }
  panel.textContent = "Comparing collected reviews…";
  try {
    const result = await api("/api/v1/compare", { data: { product_keys: [state.analysis.product.product_key, other.value] } });
    panel.replaceChildren(node("p", "Variants are compared independently. Marketplace identity matching is unavailable.", "small muted"));
    for (const product of result.products) {
      panel.append(node("p", (product.product.title || product.product.product_key) + " · " + product.total_reviews +
        " collected · " + rate(product.raw_rating) + " raw · " + rate(product.trust_adjusted_rating) + " adjusted", "record"));
    }
  } catch (error) { panel.textContent = error.message; }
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
  try {
    const result = await api("/api/v1/uploads?" + params, { body: file });
    message.textContent = result.inserted + " added · " + result.duplicates + " already present.";
    await refresh(result.product_key);
    await analyze();
  } catch (error) { message.textContent = error.message; }
});

byId("export").addEventListener("click", () => {
  if (!state.analysis) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(state.analysis, null, 2)], { type: "application/json" }));
  const link = node("a");
  link.href = url;
  link.download = "review-intelligence.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
refresh();
showRecent();
