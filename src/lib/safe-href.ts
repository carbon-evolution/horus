// Link targets that come from feed payloads (filings, alerts) are built by the
// ETL from fixed bases, but the app must not trust that (ASSURANCE.md gap 2,
// issue #64). Only app-relative paths and https: URLs are rendered as links.

/** The href if it is an app-relative path or an https: URL, else null. */
export function safeHref(href: unknown): string | null {
  if (typeof href !== "string") return null;
  const h = href.trim();
  if (h === "" || /[\u0000-\u001f\u007f\\]/.test(h)) return null; // control chars; "\" acts as "/" in browsers
  if (h.startsWith("/")) return h.startsWith("//") ? null : h; // "//host" is protocol-relative
  let url: URL;
  try {
    url = new URL(h);
  } catch {
    return null; // relative without a leading slash, or not a URL
  }
  if (url.protocol !== "https:" || url.username || url.password) return null;
  return url.href;
}
