/* The popup injects this single function into a supported active tab after user action. */
function captureVisibleReviews() {
  const page = new URL(location.href);
  if (page.protocol !== "https:") return { status: "unsupported" };
  const hostname = page.hostname.replace(/^www\./, "");
  const amazonMarkets = new Set(["com", "in", "ca", "de", "fr", "it", "es", "co.uk", "co.jp", "com.au", "com.br", "com.mx"]);
  const visible = element => element && element.getClientRects().length &&
    getComputedStyle(element).visibility === "visible" && !element.closest("[hidden],[aria-hidden='true']");
  const value = element => visible(element) ? element.innerText.trim() : "";
  const source = { kind: "browser_visible", name: hostname, version: "mv3-v2" };
  const path = page.pathname;
  const reviews = [];
  let product;
  if (hostname.startsWith("amazon.") && amazonMarkets.has(hostname.slice(7))) {
    const match = path.match(/\/(dp|product-reviews|gp\/product)\/([A-Z0-9]{10})(?:\/|$)/i);
    if (!match) return { status: "unsupported" };
    const asin = match[2].toUpperCase();
    const selected = document.querySelector("#ASIN")?.value;
    if (selected && /^[A-Z0-9]{10}$/i.test(selected) && selected.toUpperCase() !== asin) return { status: "variant_pending" };
    product = { platform: "amazon", market: hostname.slice(7), identifier: asin };
    source.url = page.origin + "/" + (match[1] === "product-reviews" ? "product-reviews" : "dp") + "/" + asin;
    product.title = value(document.querySelector("#productTitle")) || undefined;
    for (const block of document.querySelectorAll('[data-hook="review"]')) {
      if (!visible(block)) continue;
      const text = value(block.querySelector('[data-hook="review-body"]'));
      if (!text || text.length > 12000) continue;
      const variant = block.querySelector('[data-hook="format-strip"]');
      if (variant) {
        let variantId;
        try { variantId = new URL(variant.href, page).pathname.match(/\/dp\/([A-Z0-9]{10})(?:\/|$)/i)?.[1]; } catch {}
        if (!variantId || variantId.toUpperCase() !== asin) continue;
      }
      const review = { text };
      const marker = block.querySelector('[data-hook="review-star-rating"],[data-hook="cmps-review-star-rating"]');
      const star = visible(marker) && marker.textContent.trim().match(/^([1-5](?:[.,]\d+)?)(?!\d)/);
      if (star) {
        const score = Number(star[1].replace(",", "."));
        if (score >= 1 && score <= 5) review.rating = score;
      }
      const id = block.id.match(/^customer_review-([A-Z0-9]+)$/i)?.[1] ||
        block.id.match(/^(R[A-Z0-9]+)$/i)?.[1];
      if (id) review.review_id = id.toUpperCase();
      const link = block.querySelector('a[href*="/gp/customer-reviews/"]');
      if (link) {
        const observed = new URL(link.href, page);
        if (observed.origin === page.origin && /^\/gp\/customer-reviews\/[A-Z0-9]+\/?$/.test(observed.pathname)) {
          const permalink = observed.pathname.replace(/\/$/, "");
          review.url = observed.origin + permalink;
          review.review_id = permalink.split("/").at(-1);
        }
      }
      if (value(block.querySelector('[data-hook="avp-badge"]'))) review.verified_purchase = true;
      reviews.push(review);
      if (reviews.length === 100) break;
    }
  } else if (hostname === "flipkart.com") {
    const pid = page.searchParams.get("pid")?.toUpperCase();
    const canonicalPath = path.replace(/\/$/, "");
    if (!pid || !/^[A-Z0-9]{8,32}$/.test(pid) ||
        !/^\/(?:[a-zA-Z0-9_.%-]+\/)?(?:p|product-reviews)\/itm[a-zA-Z0-9]+$/.test(canonicalPath)) {
      return { status: "unsupported" };
    }
    // Review-list pages may aggregate variants. Require matching structured product identification.
    const items = [...document.querySelectorAll('[itemprop="review"]')];
    product = { platform: "flipkart", market: "in", identifier: pid };
    source.url = page.origin + canonicalPath;
    for (const block of items) {
      if (!visible(block) || block.getAttribute("data-product-id")?.toUpperCase() !== pid) continue;
      const text = value(block.querySelector('[itemprop="reviewBody"]'));
      if (text && text.length <= 12000) reviews.push({ text });
      if (reviews.length === 100) break;
    }
  } else {
    return { status: "unsupported" };
  }
  if (product.title) product.title = product.title.slice(0, 300);
  return reviews.length ? { status: "ready", product, source, reviews } : { status: "no_visible_reviews" };
}
