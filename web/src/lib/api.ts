// Typed client for the public Fieldwise API. The browser calls /api/*, which Next.js
// rewrites to the API service (ADR 0015). No private endpoints (ADR 0001).

export type RunState = "pending" | "processing" | "ready_for_review" | "confirmed";
export type DocumentState = "pending" | "processing" | "done" | "failed";

export type FieldType =
  | "text"
  | "number"
  | "money"
  | "date"
  | "boolean"
  | "list_of_text"
  | "table";

/** Types a table cell can have (ADR 0022): no lists, no nested tables. */
export type SubFieldType = "text" | "number" | "money" | "date" | "boolean";

/** Deterministic trust label computed by code (ADR 0005). */
export type FieldStatus = "missing" | "invalid" | "unverified" | "verified";

export interface FieldDefinition {
  name: string;
  type: FieldType;
  description: string;
  required?: boolean;
  pattern?: string | null;
  allowed_values?: string[] | null;
  /** Table fields only: the columns of each row. */
  sub_fields?: SubFieldDefinition[] | null;
  /** Field selection at review; only returned by the API. */
  included?: boolean;
}

export interface SubFieldDefinition {
  name: string;
  type: SubFieldType;
  description: string;
  required?: boolean;
  pattern?: string | null;
  allowed_values?: string[] | null;
}

/** Tokens and cost over a run's finished documents (ADR 0023). */
export interface RunUsage {
  input_tokens: number;
  output_tokens: number;
  /** USD; null when any document's price is unknown (never a guessed 0). */
  cost_usd: number | null;
}

/** What one document's model calls used, including the retry; null until it is done. */
export interface DocumentUsage {
  model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  cost_usd: number | null;
}

export interface RunDocument {
  id: string;
  filename: string;
  page_count: number;
  state: DocumentState;
  error: string | null;
  usage: DocumentUsage;
}

export interface Run {
  id: string;
  state: RunState;
  created_at: string;
  updated_at: string;
  confirmed_at: string | null;
  progress: { total: number; completed: number; failed: number };
  usage: RunUsage;
  fields: FieldDefinition[];
  documents: RunDocument[];
}

/** A scalar cell value, normalized like a field's value. */
export type CellValue = string | number | boolean | null;

export interface TableCell {
  status: FieldStatus;
  detail: string | null;
  edited: boolean;
}

/** One checked row of a table field (ADR 0022). */
export interface TableRow {
  values: Record<string, CellValue>;
  cells: Record<string, TableCell>;
  /** What the model printed for each cell (unchanged by edits). */
  original_values: Record<string, string | null>;
  page: number | null;
  original_page: number | null;
  /** The row's own line, quoted by the model; null for a row added by a reviewer. */
  source_text: string | null;
}

/** Normalized value: money is a decimal string, dates are ISO 8601 (ADR 0016). */
export type NormalizedValue = string | number | boolean | string[] | TableRow[] | null;

export interface ExtractedValue {
  value: NormalizedValue;
  status: FieldStatus;
  status_detail: string | null;
  /** Asked for again in the one retry call because the first answer wasn't verified. */
  retried: boolean;
  /** Corrected by a reviewer (ADR 0020). */
  edited: boolean;
  /** What the model returned, as printed in the document (raw rows for a table). */
  original_value: string | string[] | unknown[] | null;
  /** Page where the source text was found (falls back to the page the model reported). */
  page: number | null;
  /** Page the model reported. */
  original_page: number | null;
  source_text: string | null;
}

export interface RunResults {
  run_id: string;
  state: RunState;
  fields: string[];
  field_selection: Record<string, boolean>;
  usage: RunUsage;
  documents: (Omit<RunDocument, "page_count"> & {
    values: Record<string, ExtractedValue> | null;
  })[];
}

export interface RunSummary {
  id: string;
  state: RunState;
  created_at: string;
  updated_at: string;
  progress: { total: number; completed: number; failed: number };
  field_count: number;
  first_filename: string | null;
  /** Total USD over finished documents; null when any price is unknown. */
  cost_usd: number | null;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  details?: {
    index?: number;
    loc?: (string | number)[];
    filename?: string;
    code?: string;
    message: string;
  }[];
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public body: ApiErrorBody,
  ) {
    super(body.message);
  }
}

const BASE = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, { cache: "no-store", ...init });
  } catch {
    throw new ApiError(0, { code: "network_error", message: "Could not reach the Fieldwise API." });
  }
  const text = await response.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    // fall through: non-JSON body
  }
  if (!response.ok) {
    const error = (data as { error?: ApiErrorBody } | null)?.error;
    throw new ApiError(
      response.status,
      error ?? { code: "http_error", message: `The API responded with ${response.status}.` },
    );
  }
  return data as T;
}

export function createRun(files: File[], fields: FieldDefinition[]): Promise<Run> {
  const form = new FormData();
  for (const file of files) form.append("files", file);
  form.append("fields", JSON.stringify(fields));
  return request<Run>("/v1/runs", { method: "POST", body: form });
}

/** A sample PDF with a recorded model answer, for demo mode (ADR 0025). */
export interface DemoSample {
  id: string;
  title: string;
  description: string;
  filename: string;
  page_count: number;
  fields: FieldDefinition[];
  model: string;
  recorded_at: string;
}

export interface DemoInfo {
  enabled: boolean;
  samples: DemoSample[];
}

export function getDemo(): Promise<DemoInfo> {
  return request<DemoInfo>("/v1/demo");
}

/** Start a run on a sample; `fields` are the recorded field names to include. */
export function createDemoRun(sample: string, fields: string[]): Promise<Run> {
  return request<Run>("/v1/demo/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sample, fields }),
  });
}

export function demoSamplePdfUrl(sampleId: string): string {
  return `${BASE}/v1/demo/samples/${encodeURIComponent(sampleId)}/pdf`;
}

export async function listRuns(): Promise<RunSummary[]> {
  return (await request<{ runs: RunSummary[] }>("/v1/runs")).runs;
}

export function deleteRun(runId: string): Promise<null> {
  return request<null>(`/v1/runs/${encodeURIComponent(runId)}`, { method: "DELETE" });
}

export function getRun(runId: string): Promise<Run> {
  return request<Run>(`/v1/runs/${encodeURIComponent(runId)}`);
}

export function getResults(runId: string): Promise<RunResults> {
  return request<RunResults>(`/v1/runs/${encodeURIComponent(runId)}/results`);
}

/** One row of a table edit: cells as typed, and the current row it came from. */
export interface RowEdit {
  cells: Record<string, string | null>;
  source_row?: number | null;
}

export interface CellEdit {
  document_id: string;
  field: string;
  value?: unknown;
  revert?: boolean;
}

export function reviewResults(
  runId: string,
  body: { edits?: CellEdit[]; fields?: Record<string, { included: boolean }> },
): Promise<RunResults> {
  return request<RunResults>(`/v1/runs/${encodeURIComponent(runId)}/results`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function confirmRun(runId: string): Promise<Run> {
  return request<Run>(`/v1/runs/${encodeURIComponent(runId)}/confirm`, { method: "POST" });
}

export type ExportFormat = "json" | "csv" | "parquet";

export function exportUrl(runId: string, format: ExportFormat): string {
  return `${BASE}/v1/runs/${encodeURIComponent(runId)}/export?format=${format}`;
}

export function resultsUrl(runId: string): string {
  return `${BASE}/v1/runs/${encodeURIComponent(runId)}/results`;
}

/** Upload limits, mirrored from the API (it remains the authority). */
export const MAX_FILES_PER_RUN = 20;
export const MAX_FILE_BYTES = 25 * 1024 * 1024;
