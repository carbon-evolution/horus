// Optional access gate for the whole app (issue #62), enforced by src/proxy.ts
// on pages, /api/* and prefetches alike.
//
// - HORUS_BASIC_AUTH="user:password": browsers get a login prompt (HTTP Basic).
//   Only safe over HTTPS or on localhost: Basic sends the password in every
//   request, base64-encoded, not encrypted.
// - HORUS_ACCESS_TOKEN="<token>": API clients or a reverse proxy send
//   `Authorization: Bearer <token>`.
// Either credential is accepted when both are set. With neither set the app is
// open, which is only meant for a localhost bind (see SECURITY.md).
//
// Secrets are compared with safeEqual: both sides are MACed to fixed-length
// HMAC-SHA-256 values under a random per-process key and compared with
// crypto.timingSafeEqual, so neither the content nor the length of a guess shows
// in the response time. The user name
// and password are both compared before the result is combined, so a wrong user
// name takes as long as a wrong password.
import crypto from "node:crypto";

export interface AccessConfig {
  /** Accepted Basic credential, or null. */
  basic: { user: string; password: string } | null;
  /** Accepted bearer token, or null. */
  token: string | null;
  /** Set when an env var is present but unusable; the gate then denies everything. */
  error: string | null;
}

/** Minimum bearer-token length; shorter values are treated as a misconfiguration. */
export const MIN_TOKEN_LENGTH = 16;

export function loadAccessConfig(env: Record<string, string | undefined>): AccessConfig {
  const rawBasic = env.HORUS_BASIC_AUTH ?? "";
  const rawToken = (env.HORUS_ACCESS_TOKEN ?? "").trim();
  const errors: string[] = [];

  let basic: AccessConfig["basic"] = null;
  if (rawBasic !== "") {
    const i = rawBasic.indexOf(":");
    const user = i > 0 ? rawBasic.slice(0, i) : "";
    const password = i > 0 ? rawBasic.slice(i + 1) : "";
    if (!user || !password) errors.push("HORUS_BASIC_AUTH must be user:password with both parts non-empty");
    else basic = { user, password };
  }

  let token: string | null = null;
  if (rawToken !== "") {
    if (rawToken.length < MIN_TOKEN_LENGTH) {
      errors.push(`HORUS_ACCESS_TOKEN must be at least ${MIN_TOKEN_LENGTH} characters`);
    } else token = rawToken;
  }

  return { basic, token, error: errors.length ? errors.join("; ") : null };
}

/** True when any access credential is configured (valid or not). */
export function gateEnabled(cfg: AccessConfig): boolean {
  return cfg.basic !== null || cfg.token !== null || cfg.error !== null;
}

// Per-process random key for the comparison MACs below. Not a password store:
// nothing is persisted, the MACs only give both sides the same fixed length.
const COMPARE_KEY = crypto.randomBytes(32);

/**
 * Constant-time string equality ("double HMAC"): both sides become 32-byte
 * HMAC-SHA-256 values under a random key, then crypto.timingSafeEqual compares
 * them, so the time taken does not depend on the content or length of either.
 */
export function safeEqual(a: string, b: string): boolean {
  const ma = crypto.createHmac("sha256", COMPARE_KEY).update(a, "utf8").digest();
  const mb = crypto.createHmac("sha256", COMPARE_KEY).update(b, "utf8").digest();
  return crypto.timingSafeEqual(ma, mb);
}

export type AccessDecision = "open" | "allowed" | "denied" | "misconfigured";

/** Decode a Basic credential (UTF-8, RFC 7617). Null when it is not one. */
export function parseBasic(b64: string): { user: string; password: string } | null {
  if (!/^[A-Za-z0-9+/]+={0,2}$/.test(b64)) return null;
  let text: string;
  try {
    text = Buffer.from(b64, "base64").toString("utf8");
  } catch {
    return null;
  }
  const i = text.indexOf(":");
  if (i < 0) return null;
  return { user: text.slice(0, i), password: text.slice(i + 1) };
}

/**
 * Decide whether a request may proceed, from its Authorization header.
 * `eq` is injectable only so tests can prove every secret comparison goes
 * through the constant-time compare.
 */
export function checkAccess(
  authorization: string | null,
  cfg: AccessConfig,
  eq: (a: string, b: string) => boolean = safeEqual,
): AccessDecision {
  if (cfg.error !== null) return "misconfigured";
  if (cfg.basic === null && cfg.token === null) return "open";
  if (!authorization) return "denied";

  const m = /^\s*(\S+)\s+(\S+)\s*$/.exec(authorization);
  if (!m) return "denied";
  const scheme = m[1].toLowerCase();
  const value = m[2];

  if (scheme === "basic" && cfg.basic !== null) {
    const cred = parseBasic(value);
    if (!cred) return "denied";
    // Evaluate both before combining: no short-circuit on a wrong user name.
    const userOk = eq(cred.user, cfg.basic.user);
    const passOk = eq(cred.password, cfg.basic.password);
    return userOk && passOk ? "allowed" : "denied";
  }
  if (scheme === "bearer" && cfg.token !== null) {
    return eq(value, cfg.token) ? "allowed" : "denied";
  }
  return "denied";
}

/** `WWW-Authenticate` challenge for a 401: Basic when configured (browser prompt), else Bearer. */
export function challenge(cfg: AccessConfig): string {
  return cfg.basic !== null ? 'Basic realm="HORUS", charset="UTF-8"' : 'Bearer realm="HORUS"';
}

/** True for localhost / 127.0.0.0/8 / ::1, with or without a port. */
export function isLoopbackHost(host: string | null | undefined): boolean {
  if (!host) return false;
  let h = host.trim().toLowerCase();
  if (h.startsWith("[")) h = h.slice(1, h.indexOf("]") > 0 ? h.indexOf("]") : undefined);
  else if (h.split(":").length === 2) h = h.split(":")[0]; // name:port or v4:port
  if (h === "localhost" || h.endsWith(".localhost")) return true;
  if (h === "::1" || h === "0:0:0:0:0:0:0:1") return true;
  return /^127(\.\d{1,3}){3}$/.test(h);
}

/**
 * Startup/first-request warning text when the app is open but listens on, or
 * is reached through, a non-loopback address. Null when nothing to warn about.
 */
export function exposureWarning(cfg: AccessConfig, where: string | null | undefined, what: string): string | null {
  if (gateEnabled(cfg) || !where || isLoopbackHost(where)) return null;
  return (
    `HORUS has no access gate but ${what} ${where}, which is not loopback. ` +
    "Anyone who can reach it can read the dashboard and call /api. Set HORUS_BASIC_AUTH or " +
    "HORUS_ACCESS_TOKEN (see SECURITY.md), or bind to 127.0.0.1 (HORUS_HOST)."
  );
}
