import type { ExtractedValue, FieldType, NormalizedValue } from "@/lib/api";

/**
 * A cell needs the reviewer's attention if it is invalid, or not verified and not yet
 * edited. Edited cells count as reviewed (ADR 0020).
 */
export function needsAttention(v: ExtractedValue): boolean {
  return v.status === "invalid" || (v.status !== "verified" && !v.edited);
}

export function formatValue(value: NormalizedValue): string {
  if (value === null) return "";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return value.join(", ");
  return String(value);
}

export function originalText(v: ExtractedValue): string | null {
  if (v.original_value === null) return null;
  return Array.isArray(v.original_value) ? v.original_value.join(", ") : v.original_value;
}

/** What to put in the edit box: the current value, in a format the API accepts. */
export function editText(v: ExtractedValue, type: FieldType): string {
  if (v.value === null) return originalText(v) ?? "";
  if (type === "list_of_text" && Array.isArray(v.value)) return v.value.join("\n");
  if (type === "boolean") return v.value ? "yes" : "no";
  return String(v.value);
}

/** Turn the edit box text into the value sent to the API. */
export function editPayload(text: string, type: FieldType): string | string[] {
  if (type === "list_of_text") return text.split("\n").map((s) => s.trim()).filter(Boolean);
  return text;
}

export const STATUS_CELL: Record<ExtractedValue["status"], string> = {
  verified: "bg-emerald-50/70 dark:bg-emerald-500/10",
  unverified: "bg-amber-50 dark:bg-amber-500/10",
  invalid: "bg-red-50 dark:bg-red-500/10",
  missing: "bg-muted/60",
};
