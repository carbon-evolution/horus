// How a price change is shown. `null` means the feed sent no price history (#134);
// private companies have no quote at all.
export function priceChange(ticker: string, value: number | null, digits = 1): { text: string; color: string } {
  if (ticker === "Private" && !value) return { text: "Private", color: "var(--text-faint)" };
  if (value === null) return { text: "—", color: "var(--text-faint)" };
  const shown = Number(value.toFixed(digits));
  if (shown === 0) return { text: `${(0).toFixed(digits)}%`, color: "var(--text-dim)" };
  return { text: `${shown > 0 ? "+" : ""}${shown.toFixed(digits)}%`, color: shown > 0 ? "var(--pos)" : "var(--neg)" };
}
