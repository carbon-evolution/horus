// Content-Security-Policy for HORUS pages (issue #59). Built per request by
// src/proxy.ts so every page gets a fresh script nonce; next.config.ts adds the
// static headers and a deny-all policy for /api/*. Same approach as
// carbon-evolution/osiris#94, with origins narrowed to what HORUS loads.
//
// - script-src: no 'unsafe-inline'. Next.js reads the nonce from this header and
//   puts it on its own inline bootstrap/RSC scripts, and 'strict-dynamic' lets
//   those trusted scripts load the app's chunks. There are no inline event-handler
//   attributes, so script-src-attr is 'none'. 'unsafe-eval' is only for Next dev
//   (React uses eval to rebuild server error stacks in the browser).
// - style-src keeps 'unsafe-inline': React `style` props set style attributes,
//   and 3d-force-graph / three-render-objects (the supply-chain map) inject their
//   own <style> elements at runtime without a nonce. CSS cannot run script.
//   A nonce is deliberately NOT added to style-src: it would make browsers ignore
//   'unsafe-inline' and block those library styles.
// - img-src: local /logos, then simple-icons, then Google's favicon service, which
//   301-redirects to t0-t3.gstatic.com (CSP checks the redirect target too).
// - font-src 'self': next/font self-hosts Geist at build time.
// - connect-src 'self': the only client fetch is /api/search (plus RSC requests);
//   dev adds the HMR websocket.
// - frame-ancestors 'none': HORUS never frames itself.
// - upgrade-insecure-requests only when the page was requested over HTTPS. On
//   plain http from any host but localhost, browsers would upgrade the app's own
//   /_next assets to https and the page would not load (checked in Chromium).

export const LOGO_ORIGINS = [
  "https://cdn.simpleicons.org",
  "https://www.google.com",
  "https://*.gstatic.com",
] as const;

export interface CspOptions {
  /** Next dev server: allow eval (React error stacks) and the HMR websocket. */
  dev: boolean;
  /** The request reached HORUS over HTTPS (directly or via a TLS proxy). */
  https: boolean;
}

export function buildCsp(nonce: string, { dev: isDev, https }: CspOptions): string {
  if (!/^[A-Za-z0-9+/=]+$/.test(nonce)) throw new Error("CSP nonce must be base64");
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDev ? " 'unsafe-eval'" : ""}`,
    "script-src-attr 'none'",
    "style-src 'self' 'unsafe-inline'",
    `img-src 'self' data: ${LOGO_ORIGINS.join(" ")}`,
    "font-src 'self'",
    `connect-src 'self'${isDev ? " ws: wss:" : ""}`,
    "worker-src 'self'",
    "manifest-src 'self'",
    "frame-src 'none'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    ...(https ? ["upgrade-insecure-requests"] : []),
  ].join("; ");
}

/** True when the request arrived over HTTPS, at Next or at a proxy in front. */
export function isHttpsRequest(protocol: string, forwardedProto: string | null): boolean {
  if (protocol === "https:") return true;
  return (forwardedProto ?? "").split(",")[0].trim().toLowerCase() === "https";
}

/** CSP for API responses (JSON only): nothing may load, run or be framed. */
export const API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'";

/** 128 random bits, base64. */
export function makeNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s);
}

const STATIC_FILE = /\.(?:ico|png|svg|jpg|jpeg|gif|webp)$/i;

/**
 * Whether src/proxy.ts should attach the per-request page CSP. The proxy now
 * runs on every path (so the access gate covers everything, issue #62); this
 * keeps the CSP on exactly the requests the old matcher selected: not /api
 * (deny-all policy from next.config.ts), not static files, not prefetches.
 */
export function wantsPageCsp(pathname: string, header: (name: string) => string | null): boolean {
  if (pathname === "/api" || pathname.startsWith("/api/")) return false;
  if (pathname.startsWith("/_next/static/") || pathname.startsWith("/_next/image")) return false;
  if (STATIC_FILE.test(pathname)) return false;
  if (header("next-router-prefetch") !== null) return false;
  if (header("purpose") === "prefetch") return false;
  return true;
}
