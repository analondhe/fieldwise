import type { CellValue, ExtractedValue, FieldType, NormalizedValue, TableRow } from "@/lib/api";

/**
 * A cell needs the reviewer's attention if it is invalid, or not verified and not yet
 * edited. Edited cells count as reviewed (ADR 0020).
 */
export function needsAttention(v: ExtractedValue): boolean {
  return v.status === "invalid" || (v.status !== "verified" && !v.edited);
}

export function isTableValue(value: NormalizedValue): value is TableRow[] {
  return Array.isArray(value) && value.length > 0 && typeof value[0] === "object";
}

export function formatValue(value: NormalizedValue | CellValue): string {
  if (value === null) return "";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (isTableValue(value as NormalizedValue)) {
    const rows = (value as TableRow[]).length;
    return `${rows} row${rows === 1 ? "" : "s"}`;
  }
  if (Array.isArray(value)) return value.join(", ");
  return String(value);
}

export function originalText(v: ExtractedValue): string | null {
  if (v.original_value === null) return null;
  if (Array.isArray(v.original_value)) {
    if (v.original_value.some((item) => typeof item !== "string")) return null; // table rows
    return v.original_value.join(", ");
  }
  return v.original_value;
}

/** A cell as the reviewer would type it, for the row editor. */
export function cellText(value: CellValue, type: FieldType): string {
  if (value === null) return "";
  if (type === "boolean") return value ? "yes" : "no";
  return String(value);
}

/** Cells of one row that need the reviewer's attention, counting like the API does. */
export function flaggedCells(rows: TableRow[]): number {
  return rows.reduce(
    (count, row) =>
      count +
      Object.values(row.cells).filter(
        (c) => c.status === "invalid" || (c.status === "unverified" && !c.edited),
      ).length,
    0,
  );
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
