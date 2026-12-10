// Runs once when the Next.js server starts.
import { exposureWarning, loadAccessConfig } from "@/lib/access";

export function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  const cfg = loadAccessConfig(process.env);
  // HORUS_HOST is what `npm run dev` / `npm start` pass to `next -H`.
  const warning = exposureWarning(cfg, process.env.HORUS_HOST ?? "127.0.0.1", "it listens on");
  if (warning) console.warn(`[horus] ${warning}`);
  if (cfg.error) console.error(`[horus] access gate misconfigured, denying all requests: ${cfg.error}`);
}
