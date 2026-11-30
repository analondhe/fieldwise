import type { FieldType, SubFieldType } from "@/lib/api";

export const FIELD_TYPES: { value: FieldType; label: string; hint: string }[] = [
  { value: "text", label: "Text", hint: "Any text, e.g. a vendor name" },
  { value: "number", label: "Number", hint: "e.g. 42, 1,000, 15%" },
  { value: "money", label: "Money", hint: "Amount as a decimal, e.g. $1,234.56 → 1234.56" },
  { value: "date", label: "Date", hint: "Normalized to YYYY-MM-DD" },
  { value: "boolean", label: "Yes / No", hint: "Yes/no answers and checkboxes" },
  { value: "list_of_text", label: "List of text", hint: "Several entries, e.g. product names" },
  { value: "table", label: "Table", hint: "Repeating rows with columns, e.g. line items" },
];

/** Column types for a table's sub-fields. */
export const SUB_FIELD_TYPES = FIELD_TYPES.filter(
  (t): t is (typeof FIELD_TYPES)[number] & { value: SubFieldType } =>
    t.value !== "list_of_text" && t.value !== "table",
);

export const FIELD_TYPE_LABEL = Object.fromEntries(
  FIELD_TYPES.map((t) => [t.value, t.label]),
) as Record<FieldType, string>;

/** Pattern and allowed values apply to text, and to each item of a list. */
export const CONSTRAINABLE: ReadonlySet<FieldType> = new Set(["text", "list_of_text"]);
