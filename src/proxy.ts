import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { buildCsp, isHttpsRequest, makeNonce } from "@/lib/csp";

// Per-request CSP nonce for pages (issue #59). Next.js reads the policy from the
// request header and stamps the nonce on its own inline scripts; the root layout
// reads x-nonce so pages render dynamically. Static headers and the API policy
// live in next.config.ts.
export function proxy(request: NextRequest) {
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
  matcher: [
    // Everything except API routes (deny-all CSP from next.config.ts) and static
    // files, which carry no scripts. Prefetches are skipped as the Next.js CSP
    // guide recommends.
    {
      source: "/((?!api|_next/static|_next/image|.*\\.(?:ico|png|svg|jpg|jpeg|gif|webp)$).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
