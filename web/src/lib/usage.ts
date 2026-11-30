import type { DocumentUsage, RunUsage } from "@/lib/api";

/** "$0.0042" for small amounts, "$1.23" otherwise; "—" when the price is unknown (ADR 0023). */
export function formatCost(usd: number | null | undefined): string {
  if (usd === null || usd === undefined) return "—";
  if (usd === 0) return "$0";
  return usd < 0.01 ? `$${usd.toFixed(4)}` : `$${usd.toFixed(2)}`;
}

/** 950 → "950", 12_345 → "12.3K", 2_400_000 → "2.4M". */
export function formatTokens(tokens: number): string {
  if (tokens < 1000) return String(tokens);
  if (tokens < 1_000_000) return `${(tokens / 1000).toFixed(1)}K`;
  return `${(tokens / 1_000_000).toFixed(1)}M`;
}

/** One line: "$0.0030 · 1.1K tokens". */
export function usageLine(usage: RunUsage | DocumentUsage): string {
  const tokens = (usage.input_tokens ?? 0) + (usage.output_tokens ?? 0);
  return `${formatCost(usage.cost_usd)} · ${formatTokens(tokens)} tokens`;
}

/** Hover text with the details behind `usageLine`. */
export function usageTitle(usage: RunUsage | DocumentUsage): string {
  const parts = [
    `${(usage.input_tokens ?? 0).toLocaleString()} input + ${(usage.output_tokens ?? 0).toLocaleString()} output tokens`,
  ];
  if ("model" in usage && usage.model) parts.unshift(`Model: ${usage.model}`);
  if (usage.cost_usd === null) parts.push("Cost unknown: no price for this model.");
  else parts.push(`Cost: $${usage.cost_usd.toFixed(6)} (includes the retry call)`);
  return parts.join("\n");
}
