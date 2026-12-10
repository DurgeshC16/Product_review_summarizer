"use strict";

const DEFAULT_BACKEND = "http://127.0.0.1:8080";

function backendOrigin(value) {
  let url;
  try { url = new URL(value); } catch { throw new Error("Enter a complete backend origin."); }
  const local = ["localhost", "127.0.0.1"].includes(url.hostname);
  if (!(url.protocol === "https:" || (local && url.protocol === "http:")) ||
      url.username || url.password || url.pathname !== "/" || url.search || url.hash) {
    throw new Error("Use an HTTPS backend origin, or HTTP on localhost for local development.");
  }
  return url.origin;
}

function backendPermission(origin) {
  const url = new URL(origin);
  return url.protocol + "//" + url.hostname + "/*";
}

function marketplaceTab(value) {
  let url;
  try { url = new URL(value); } catch { return null; }
  if (url.protocol !== "https:" || url.port || url.username || url.password) return null;
  const host = url.hostname.replace(/^www\./, "");
  if (/^amazon\.(?:com|in|ca|de|fr|it|es|co\.uk|co\.jp|com\.au|com\.br|com\.mx)$/.test(host)) return url;
  return host === "flipkart.com" ? url : null;
}

function productKey(product) {
  return [product.platform, product.market, product.identifier].join(":");
}