"use client";

import { useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  FileTextIcon,
  Loader2Icon,
  PlusIcon,
  SparklesIcon,
  Trash2Icon,
  UploadIcon,
  XIcon,
} from "lucide-react";
import { toast } from "sonner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, createRun, type ApiErrorBody, type FieldDefinition } from "@/lib/api";
import { cn } from "@/lib/utils";

const NAME_PATTERN = /^[A-Za-z_][A-Za-z0-9_]{0,63}$/;
const MAX_FILE_BYTES = 25 * 1024 * 1024;

interface FieldRow {
  key: number;
  name: string;
  description: string;
}

const STARTER_FIELDS: Omit<FieldRow, "key">[] = [
  { name: "invoice_number", description: "The invoice number" },
  { name: "vendor_name", description: "Company that issued the invoice" },
  { name: "total", description: "Grand total including tax" },
];

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function validateRows(rows: FieldRow[]): Record<number, string> {
  const errors: Record<number, string> = {};
  const seen = new Map<string, number>();
  for (const row of rows) {
    const name = row.name.trim();
    if (!name) errors[row.key] = "Name is required.";
    else if (!NAME_PATTERN.test(name))
      errors[row.key] = "Use letters, digits, and underscores; start with a letter or underscore.";
    else if (seen.has(name.toLowerCase())) errors[row.key] = "Another field already has this name.";
    seen.set(name.toLowerCase(), row.key);
  }
  return errors;
}

export function NewRunForm() {
  const router = useRouter();
  const fileInputId = useId();
  const fileInput = useRef<HTMLInputElement>(null);
  const nextKey = useRef(STARTER_FIELDS.length);

  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [rows, setRows] = useState<FieldRow[]>(() =>
    STARTER_FIELDS.map((f, i) => ({ ...f, key: i })),
  );
  const [showErrors, setShowErrors] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState<ApiErrorBody | null>(null);

  const rowErrors = validateRows(rows);
  const fileError = !file
    ? "Choose a PDF to extract from."
    : file.size > MAX_FILE_BYTES
      ? "The file is larger than 25 MB."
      : null;
  const hasErrors = Boolean(fileError) || Object.keys(rowErrors).length > 0 || rows.length === 0;

  function pickFile(candidate: File | undefined) {
    if (!candidate) return;
    if (candidate.type !== "application/pdf" && !candidate.name.toLowerCase().endsWith(".pdf")) {
      toast.error(`${candidate.name} is not a PDF.`);
      return;
    }
    setFile(candidate);
    setApiError(null);
  }

  function updateRow(key: number, patch: Partial<FieldRow>) {
    setRows((current) => current.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  }

  function addRow() {
    setRows((current) => [...current, { key: nextKey.current++, name: "", description: "" }]);
  }

  function removeRow(key: number) {
    setRows((current) => current.filter((r) => r.key !== key));
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setShowErrors(true);
    setApiError(null);
    if (hasErrors || !file) return;

    const fields: FieldDefinition[] = rows.map((r) => ({
      name: r.name.trim(),
      type: "text",
      description: r.description.trim(),
    }));
    setSubmitting(true);
    try {
      const run = await createRun([file], fields);
      router.push(`/runs/${run.id}`);
    } catch (error) {
      setSubmitting(false);
      if (error instanceof ApiError) setApiError(error.body);
      else setApiError({ code: "unexpected", message: "Something went wrong creating the run." });
    }
  }

  return (
    <form onSubmit={submit} className="space-y-6" noValidate>
      {apiError && (
        <Alert variant="destructive">
          <AlertTitle>The run could not be created</AlertTitle>
          <AlertDescription>
            <p>{apiError.message}</p>
            {apiError.details && apiError.details.length > 0 && (
              <ul className="mt-1 list-disc pl-4">
                {apiError.details.map((d, i) => (
                  <li key={i}>
                    {d.index !== undefined ? `Field ${d.index + 1}: ` : ""}
                    {d.message}
                  </li>
                ))}
              </ul>
            )}
          </AlertDescription>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <StepNumber n={1} /> Document
          </CardTitle>
          <CardDescription>One PDF, up to 25 MB. Scanned documents work too.</CardDescription>
        </CardHeader>
        <CardContent>
          {file ? (
            <div className="flex items-center justify-between gap-3 rounded-lg border bg-muted/40 px-4 py-3">
              <div className="flex min-w-0 items-center gap-3">
                <FileTextIcon className="size-5 shrink-0 text-muted-foreground" />
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{file.name}</p>
                  <p className="text-xs text-muted-foreground">{formatBytes(file.size)}</p>
                </div>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label="Remove file"
                onClick={() => {
                  setFile(null);
                  if (fileInput.current) fileInput.current.value = "";
                }}
              >
                <XIcon />
              </Button>
            </div>
          ) : (
            <label
              htmlFor={fileInputId}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                pickFile(e.dataTransfer.files[0]);
              }}
              className={cn(
                "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed px-6 py-10 text-center transition-colors hover:bg-muted/40",
                dragging && "border-primary bg-muted/60",
                showErrors && fileError && "border-destructive/60",
              )}
            >
              <span className="flex size-10 items-center justify-center rounded-full bg-muted">
                <UploadIcon className="size-5 text-muted-foreground" />
              </span>
              <span className="text-sm font-medium">Drop a PDF here or click to browse</span>
              <span className="text-xs text-muted-foreground">PDF only</span>
            </label>
          )}
          <input
            ref={fileInput}
            id={fileInputId}
            type="file"
            accept="application/pdf,.pdf"
            className="sr-only"
            onChange={(e) => pickFile(e.target.files?.[0])}
          />
          {showErrors && fileError && (
            <p className="mt-2 text-xs text-destructive">{fileError}</p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <StepNumber n={2} /> Fields
          </CardTitle>
          <CardDescription>
            Name each field and describe what it means. The description is what the model reads,
            so be specific (e.g. “grand total including tax”, not “total”).
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="hidden grid-cols-[minmax(0,2fr)_minmax(0,3fr)_auto_auto] gap-3 px-1 text-xs font-medium text-muted-foreground sm:grid">
            <span>Name</span>
            <span>Description</span>
            <span className="w-14">Type</span>
            <span className="w-8" />
          </div>
          {rows.map((row, index) => {
            const error = showErrors ? rowErrors[row.key] : undefined;
            return (
              <div
                key={row.key}
                className="space-y-1 max-sm:rounded-lg max-sm:border max-sm:bg-muted/20 max-sm:p-3"
              >
                <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,3fr)_auto_auto] sm:items-center">
                  <div className="space-y-1">
                    <Label htmlFor={`name-${row.key}`} className="sr-only">
                      Field {index + 1} name
                    </Label>
                    <Input
                      id={`name-${row.key}`}
                      value={row.name}
                      placeholder="field_name"
                      autoComplete="off"
                      spellCheck={false}
                      aria-invalid={Boolean(error)}
                      className="font-mono text-sm"
                      onChange={(e) => updateRow(row.key, { name: e.target.value })}
                    />
                  </div>
                  <div className="order-3 col-span-2 sm:order-none sm:col-span-1">
                    <Label htmlFor={`description-${row.key}`} className="sr-only">
                      Field {index + 1} description
                    </Label>
                    <Input
                      id={`description-${row.key}`}
                      value={row.description}
                      placeholder="What this field means"
                      onChange={(e) => updateRow(row.key, { description: e.target.value })}
                    />
                  </div>
                  <Badge variant="secondary" className="hidden w-14 sm:inline-flex">
                    text
                  </Badge>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove field ${index + 1}`}
                    onClick={() => removeRow(row.key)}
                    disabled={rows.length === 1}
                  >
                    <Trash2Icon />
                  </Button>
                </div>
                {error && <p className="px-1 text-xs text-destructive">{error}</p>}
              </div>
            );
          })}
          <Button type="button" variant="outline" size="sm" onClick={addRow}>
            <PlusIcon data-icon="inline-start" />
            Add field
          </Button>
        </CardContent>
        <CardFooter className="justify-between gap-4 border-t bg-muted/30 py-4">
          <p className="text-xs text-muted-foreground">
            {rows.length} field{rows.length === 1 ? "" : "s"} · More field types (number, money,
            date…) are coming.
          </p>
          <Button type="submit" disabled={submitting || (showErrors && hasErrors)}>
            {submitting ? (
              <Loader2Icon data-icon="inline-start" className="animate-spin" />
            ) : (
              <SparklesIcon data-icon="inline-start" />
            )}
            {submitting ? "Starting…" : "Start extraction"}
          </Button>
        </CardFooter>
      </Card>
    </form>
  );
}

function StepNumber({ n }: { n: number }) {
  return (
    <span className="flex size-5 items-center justify-center rounded-full bg-primary text-[0.7rem] font-semibold text-primary-foreground">
      {n}
    </span>
  );
}
