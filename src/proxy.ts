import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { buildCsp, isHttpsRequest, makeNonce, wantsPageCsp } from "@/lib/csp";
import { challenge, checkAccess, exposureWarning, loadAccessConfig, type AccessConfig } from "@/lib/access";

// Read once per server process; restart to change credentials. A bad value is
// logged at startup by src/instrumentation.ts and denies every request.
const access = loadAccessConfig(process.env);
let warnedExposure = false;

// 1. Optional access gate (issue #62) on every request: pages, /api/*, RSC and
//    prefetch requests, static files. Unset = open (localhost use only).
// 2. Per-request CSP nonce for pages (issue #59). Next.js reads the policy from
//    the request header and stamps the nonce on its own inline scripts; the root
//    layout reads x-nonce so pages render dynamically. Static headers and the API
//    policy live in next.config.ts.
export function proxy(request: NextRequest) {
  return handleRequest(request, access);
}

/** The proxy logic for a given gate configuration (exported for src/proxy.test.ts). */
export function handleRequest(request: NextRequest, access: AccessConfig) {
  const decision = checkAccess(request.headers.get("authorization"), access);
  if (decision === "misconfigured") {
    return new NextResponse("Access gate misconfigured; see the server log.\n", {
      status: 500,
      headers: { "Cache-Control": "no-store", "Content-Type": "text/plain; charset=utf-8" },
    });
  }
  if (decision === "denied") {
    return new NextResponse("Authentication required.\n", {
      status: 401,
      headers: {
        "WWW-Authenticate": challenge(access),
        "Cache-Control": "no-store",
        "Content-Type": "text/plain; charset=utf-8",
      },
    });
  }
  if (decision === "open" && !warnedExposure) {
    const warning = exposureWarning(access, request.headers.get("host"), "it was reached as");
    if (warning) {
      warnedExposure = true;
      console.warn(`[horus] ${warning}`);
    }
  }

  if (!wantsPageCsp(request.nextUrl.pathname, (name) => request.headers.get(name))) {
    return NextResponse.next();
  }

  const nonce = makeNonce();
  const csp = buildCsp(nonce, {
    dev: process.env.NODE_ENV === "development",
    // Only an upgrade hint, so a spoofed X-Forwarded-Proto affects nobody else.
    https: isHttpsRequest(request.nextUrl.protocol, request.headers.get("x-forwarded-proto")),
  });

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", csp);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

export const config = {
  // Every path, with no `missing` header clause: a matcher that skips prefetch
  // headers would let a client bypass the gate by sending one. Which requests
  // get the page CSP is decided by wantsPageCsp().
  matcher: ["/:path*"],
};
