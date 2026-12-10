// Node.js-only startup checks, loaded by src/instrumentation.ts. Kept separate
// so the Edge build of instrumentation never pulls in node:crypto via access.ts.
import { exposureWarning, loadAccessConfig } from "@/lib/access";

export function startupChecks(env: Record<string, string | undefined> = process.env): string[] {
  const cfg = loadAccessConfig(env);
  const messages: string[] = [];
  // HORUS_HOST is what `npm run dev` / `npm start` pass to `next -H`.
  const warning = exposureWarning(cfg, env.HORUS_HOST ?? "127.0.0.1", "it listens on");
  if (warning) messages.push(warning);
  if (cfg.error) messages.push(`access gate misconfigured, denying all requests: ${cfg.error}`);
  return messages;
}
