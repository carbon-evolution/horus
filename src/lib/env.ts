// Required settings for the web app (issue #61). No connection string has a
// built-in default: the old fallbacks pointed at a database whose password was
// the well-known `scr`.

export class MissingEnvError extends Error {
  constructor(readonly variable: string) {
    super(
      `${variable} is not set. Copy .env.example to .env in the repo root and fill it in ` +
        "(Next.js reads .env and .env.local).",
    );
    this.name = "MissingEnvError";
  }
}

/** Value of a required variable, trimmed; throws MissingEnvError when unset or blank. */
export function requireEnv(name: string, env: Record<string, string | undefined> = process.env): string {
  const value = (env[name] ?? "").trim();
  if (!value) throw new MissingEnvError(name);
  return value;
}

/** Positive integer seconds from CACHE_TTL, defaulting to one day. */
export function cacheTtl(env: Record<string, string | undefined> = process.env): number {
  const raw = (env.CACHE_TTL ?? "").trim();
  if (raw === "") return 86400;
  const n = Number(raw);
  if (!Number.isInteger(n) || n <= 0) throw new Error(`CACHE_TTL must be a positive integer (seconds), got ${JSON.stringify(raw)}`);
  return n;
}
