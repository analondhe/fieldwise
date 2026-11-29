"use client";

import { useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { FileTextIcon, Loader2Icon, SparklesIcon, UploadIcon, XIcon } from "lucide-react";
import { toast } from "sonner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  FieldBuilder,
  newFieldRow,
  toFieldDefinitions,
  validateFieldRows,
  type FieldRow,
} from "@/components/field-builder";
import { ApiError, createRun, type ApiErrorBody } from "@/lib/api";
import { cn } from "@/lib/utils";

const MAX_FILE_BYTES = 25 * 1024 * 1024;

const STARTER_FIELDS: Partial<FieldRow>[] = [
  { name: "invoice_number", type: "text", description: "The invoice number", required: true },
  { name: "invoice_date", type: "date", description: "Date the invoice was issued" },
  { name: "vendor_name", type: "text", description: "Company that issued the invoice" },
  { name: "total", type: "money", description: "Grand total including tax", required: true },
];

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function NewRunForm() {
  const router = useRouter();
  const fileInputId = useId();
  const fileInput = useRef<HTMLInputElement>(null);

  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [rows, setRows] = useState<FieldRow[]>(() =>
    STARTER_FIELDS.map((f, i) => newFieldRow({ ...f, key: i })),
  );
  const [showErrors, setShowErrors] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState<ApiErrorBody | null>(null);

  const rowErrors = validateFieldRows(rows);
  const fileError = !file
    ? "Choose a PDF to extract from."
    : file.size > MAX_FILE_BYTES
      ? "The file is larger than 25 MB."
      : null;
  const hasErrors = Boolean(fileError) || Object.keys(rowErrors).length > 0 || rows.length === 0;

  // API validation errors point at a field by index; show them on that row.
  const serverRowErrors: Record<number, string[]> = {};
  for (const d of apiError?.details ?? []) {
    const row = d.index !== undefined ? rows[d.index] : undefined;
    if (row) (serverRowErrors[row.key] ??= []).push(d.message);
  }

  function pickFile(candidate: File | undefined) {
    if (!candidate) return;
    if (candidate.type !== "application/pdf" && !candidate.name.toLowerCase().endsWith(".pdf")) {
      toast.error(`${candidate.name} is not a PDF.`);
      return;
    }
    setFile(candidate);
    setApiError(null);
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setShowErrors(true);
    setApiError(null);
    if (hasErrors || !file) return;

    setSubmitting(true);
    try {
      const run = await createRun([file], toFieldDefinitions(rows));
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
                    {d.index !== undefined
                      ? `${rows[d.index]?.name.trim() || `Field ${d.index + 1}`}: `
                      : ""}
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
        <CardContent>
          <FieldBuilder
            rows={rows}
            onChange={(next) => {
              setRows(next);
              setApiError(null);
            }}
            errors={showErrors ? { ...rowErrors, ...serverRowErrors } : serverRowErrors}
          />
        </CardContent>
        <CardFooter className="justify-between gap-4 border-t bg-muted/30 py-4">
          <p className="text-xs text-muted-foreground">
            {rows.length} field{rows.length === 1 ? "" : "s"} · Values are normalized by type and
            checked against your constraints.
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
