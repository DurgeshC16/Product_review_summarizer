/* Serialised by chrome.scripting. Keep the adapters and their helpers inside this function. */
function captureVisibleReviews(mode = "collect") {
  const page = new URL(location.href);
  if (page.protocol !== "https:" || page.port || page.username || page.password) return { status: "unsupported" };
  const hostname = page.hostname.replace(/^www\./, "");
  const markets = new Set(["com", "in", "ca", "de", "fr", "it", "es", "co.uk", "co.jp", "com.au", "com.br", "com.mx"]);
  const visible = element => element && element.getClientRects().length &&
    getComputedStyle(element).visibility === "visible" && !element.closest("[hidden],[aria-hidden='true']");
  const read = element => visible(element) ? element.innerText.trim() : "";
  const firstText = (root, selectors) => [...root.querySelectorAll(selectors)].map(read).find(Boolean);
  const cleanDigits = text => text.replace(/[०-९]/g, digit => String("०१२३४५६७८९".indexOf(digit)));
  const count = text => Number(cleanDigits(text).replace(/[,\s]/g, ""));
  const observedUrl = link => {
    if (!link) return null;
    try {
      const url = new URL(link.href, page);
      return url.origin === page.origin && !url.username && !url.password ? url : null;
    } catch { return null; }
  };
  const asinIn = path => path.match(/\/(dp|product-reviews|gp\/product)\/([a-z0-9]{10})(?:\/|$)/i);
  const flipkartPath = /^\/(?:[a-zA-Z0-9_.%-]+\/)?(?:p|product-reviews)\/itm[a-zA-Z0-9]+$/;
  const source = { kind: "browser_visible", name: hostname, version: "mv3-v3" };
  if (document.querySelector('form[action*="validateCaptcha"],input#captchacharacters,form[name="signIn"]')) {
    return { status: "restricted" };
  }

  function publicationDay(text) {
    if (!text) return undefined;
    const months = [
      ["january", "जनवरी", "जानेवारी"], ["february", "फ़रवरी", "फरवरी", "फेब्रुवारी"],
      ["march", "मार्च"], ["april", "अप्रैल", "एप्रिल"], ["may", "मई", "मे"], ["june", "जून"],
      ["july", "जुलाई", "जुलै"], ["august", "अगस्त", "ऑगस्ट"], ["september", "सितंबर", "सप्टेंबर"],
      ["october", "अक्टूबर", "ऑक्टोबर"], ["november", "नवंबर", "नोव्हेंबर"], ["december", "दिसंबर", "डिसेंबर"]
    ];
    const value = cleanDigits(text).toLowerCase();
    const iso = value.match(/^\d{4}-\d{2}-\d{2}$/);
    let normalized = iso?.[0];
    if (!normalized) {
      const dayFirst = value.match(/(?:^|\s)(\d{1,2})\s+([\p{L}\p{M}]+)\s+(\d{4})(?:$|\s)/u);
      const monthFirst = value.match(/(?:^|\s)([a-z]+)\s+(\d{1,2}),\s+(\d{4})(?:$|\s)/);
      const match = dayFirst || monthFirst;
      if (!match) return undefined;
      const month = months.findIndex(names => names.includes(match[dayFirst ? 2 : 1])) + 1;
      if (!month) return undefined;
      normalized = [match[3], String(month).padStart(2, "0"), match[dayFirst ? 1 : 2].padStart(2, "0")].join("-");
    }
    const time = new Date(normalized + "T00:00:00Z");
    return Number.isFinite(time.valueOf()) && time.toISOString().slice(0, 10) === normalized ? normalized : undefined;
  }

  function ratingOf(text) {
    const initial = cleanDigits(text || "").match(/^([1-5](?:[.,]\d+)?)(?!\d)/);
    const rating = initial && Number(initial[1].replace(",", "."));
    return rating >= 1 && rating <= 5 ? rating : undefined;
  }

  function amazon() {
    const match = asinIn(page.pathname);
    if (!match) return null;
    const identifier = match[2].toUpperCase();
    const selected = document.querySelector("#ASIN")?.value;
    if (selected && /^[A-Z0-9]{10}$/i.test(selected) && selected.toUpperCase() !== identifier) {
      return { status: "variant_pending" };
    }
    const listing = match[1].toLowerCase() === "product-reviews";
    source.url = page.origin + "/" + (listing ? "product-reviews" : "dp") + "/" + identifier;
    const number = page.searchParams.get("pageNumber");
    if (listing && /^[1-9]\d{0,3}$/.test(number || "")) source.page_number = Number(number);
    const totalText = firstText(document, ['[data-hook="cr-filter-info-review-rating-count"]', '[data-hook="total-review-count"]'].join(","));
    const total = cleanDigits(totalText || "").match(/([\d,]+)\s+(?:(?:global|with)\s+)?reviews?\b/i);
    if (total && Number.isSafeInteger(count(total[1])) && count(total[1]) <= 100000000) source.reported_review_total = count(total[1]);
    const product = { platform: "amazon", market: hostname.slice(7), identifier,
      title: firstText(document, '#productTitle,[data-hook="product-link"]')?.slice(0, 300) };
    const offer = [...document.querySelectorAll('#corePrice_feature_div .a-price:not(.a-text-price)')].find(visible);
    const symbol = offer && firstText(offer, '.a-price-symbol');
    const whole = offer && cleanDigits(firstText(offer, '.a-price-whole') || "").replace(/[,.\s]/g, "");
    const fraction = offer && cleanDigits(firstText(offer, '.a-price-fraction') || "");
    const price = product.market === "in" && symbol === "₹" && /^\d{1,8}$/.test(whole || "") &&
      (!fraction || /^\d{2}$/.test(fraction)) ? { currency: "INR", amount: Number(whole) + Number(fraction || "0") / 100 } : undefined;
    const sameListing = url => url && asinIn(url.pathname)?.[2].toUpperCase() === identifier &&
      url.pathname.includes("/product-reviews/");
    const nav = [...document.querySelectorAll('a[href*="/product-reviews/"]')].filter(visible).map(observedUrl).find(sameListing);
    const next = listing && [...document.querySelectorAll('li.a-last:not(.a-disabled) a[href],a[rel="next"][href]')]
      .filter(visible).map(observedUrl).find(url => {
        if (!sameListing(url)) return false;
        const target = url.searchParams.get("pageNumber");
        return /^[1-9]\d{0,3}$/.test(target || "") && Number(target) === (source.page_number ?? 1) + 1;
      });
    let nextPage;
    if (next) {
      const destination = new URL("/product-reviews/" + identifier, page.origin);
      const filters = { pageNumber: /^[1-9]\d{0,3}$/, reviewerType: /^(?:all_reviews|avp_only_reviews)$/,
        sortBy: /^(?:recent|helpful)$/, filterByStar: /^(?:one|two|three|four|five|all)_star$/,
        formatType: /^(?:current_format|all_formats)$/ };
      for (const [name, accepted] of Object.entries(filters)) {
        const filter = next.searchParams.get(name) || page.searchParams.get(name);
        if (filter && accepted.test(filter)) destination.searchParams.set(name, filter);
      }
      nextPage = destination.href;
    }
    return { product, price, blocks: document.querySelectorAll('[data-hook="review"]'),
      reviewPage: !listing && nav ? page.origin + "/product-reviews/" + identifier : undefined, nextPage,
      read(block) {
        const variant = block.querySelector('[data-hook="format-strip"]');
        const variantId = variant && (asinIn(observedUrl(variant)?.pathname || "")?.[2] || variant.dataset.asin);
        if (variant && variantId?.toUpperCase() !== identifier) return null;
        const text = firstText(block, '[data-hook="review-body"]');
        if (!text || text.length > 12000) return null;
        const marker = [...block.querySelectorAll('[data-hook="review-star-rating"],[data-hook="cmps-review-star-rating"]')].find(visible);
        const review = { text, rating: ratingOf(marker?.textContent.trim()) };
        const id = block.id.match(/^customer_review-([A-Z0-9]+)$/i)?.[1] || block.id.match(/^(R[A-Z0-9]+)$/i)?.[1];
        if (id) review.review_id = id.toUpperCase();
        const link = [...block.querySelectorAll('a[href*="/gp/customer-reviews/"]')].map(observedUrl)
          .find(url => url && /^\/gp\/customer-reviews\/[A-Z0-9]+\/?$/.test(url.pathname));
        if (link) {
          const permalink = link.pathname.replace(/\/$/, "");
          const permalinkId = permalink.split("/").at(-1);
          if (review.review_id && review.review_id !== permalinkId) return null;
          review.url = link.origin + permalink;
          review.review_id = permalinkId;
        }
        const title = block.querySelector('[data-hook="review-title"]');
        const titleParts = title && [...title.childNodes].filter(child => child.nodeType === Node.TEXT_NODE ||
          (child.nodeType === Node.ELEMENT_NODE && child.matches("span") && visible(child) && !child.classList.contains("a-icon-alt")))
          .map(child => child.textContent.trim()).filter(Boolean);
        if (visible(title) && titleParts.length) review.title = titleParts.join(" ").slice(0, 500);
        const day = publicationDay(firstText(block, '[data-hook="review-date"]'));
        if (day) review.published_date = day;
        if (firstText(block, '[data-hook="avp-badge"]')) review.verified_purchase = true;
        const helpful = cleanDigits(firstText(block, '[data-hook="helpful-vote-statement"]') || "");
        const votes = helpful.match(/^([\d,]+)\s+(?:people|persons?)\s+found\b/i);
        if (votes && Number.isSafeInteger(count(votes[1]))) review.helpful_votes = count(votes[1]);
        else if (/^one person found\b/i.test(helpful)) review.helpful_votes = 1;
        const media = [];
        if ([...block.querySelectorAll('img[data-hook="review-image-tile"],[data-hook="review-image-tile"] img')].some(visible)) media.push("image");
        if ([...block.querySelectorAll('[data-hook="review-video"],[data-hook="review-video-tile"]')].some(visible)) media.push("video");
        if (media.length) review.media_types = media;
        return review;
      } };
  }

  function flipkart() {
    const identifier = page.searchParams.get("pid")?.toUpperCase();
    const path = page.pathname.replace(/\/$/, "");
    if (!identifier || !/^[A-Z0-9]{8,32}$/.test(identifier) || !flipkartPath.test(path)) return null;
    source.url = page.origin + path;
    const product = { platform: "flipkart", market: "in", identifier,
      title: firstText(document, 'h1[itemprop="name"],h1')?.slice(0, 300) };
    return { product, blocks: document.querySelectorAll('[itemprop="review"][data-product-id]'),
      read(block) {
        // A product-page PID does not establish the variant of a shared review list.
        if (block.getAttribute("data-product-id")?.toUpperCase() !== identifier) return null;
        const text = firstText(block, '[itemprop="reviewBody"]');
        if (!text || text.length > 12000) return null;
        const review = { text };
        const title = firstText(block, '[itemprop="name"]');
        if (title) review.title = title.slice(0, 500);
        const day = publicationDay(firstText(block, '[itemprop="datePublished"]'));
        if (day) review.published_date = day;
        const rating = ratingOf(firstText(block, '[itemprop="ratingValue"]'));
        if (rating !== undefined) review.rating = rating;
        return review;
      } };
  }

  const adapter = hostname.startsWith("amazon.") && markets.has(hostname.slice(7)) ? amazon() :
    hostname === "flipkart.com" ? flipkart() : null;
  if (!adapter) return { status: "unsupported" };
  if (adapter.status) return adapter;
  const context = { product: adapter.product, source, review_page: adapter.reviewPage,
    next_review_page: adapter.nextPage, price: adapter.price };
  if (mode === "context") return { status: "supported", ...context };
  const reviews = [];
  const seen = new Set();
  let visibleBlocks = 0;
  let skipped = 0;
  let capped = false;
  for (const block of adapter.blocks) {
    if (!visible(block)) continue;
    visibleBlocks++;
    const review = adapter.read(block);
    if (!review) { skipped++; continue; }
    const key = review.review_id || JSON.stringify([review.text.normalize("NFKC").toLowerCase().replace(/\s+/g, " ").trim(), review.rating]);
    if (seen.has(key)) { skipped++; continue; }
    seen.add(key);
    if (reviews.length >= 100) { capped = true; continue; }
    reviews.push(Object.fromEntries(Object.entries(review).filter(([, value]) => value !== undefined)));
  }
  return { status: reviews.length ? "ready" : "no_visible_reviews", ...context, reviews,
    coverage: { visible_blocks: visibleBlocks, skipped_blocks: skipped, capped } };
}
