"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2Icon, SparklesIcon } from "lucide-react";
import { PdfDropzone } from "@/components/pdf-dropzone";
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

const STARTER_FIELDS: Partial<FieldRow>[] = [
  { name: "invoice_number", type: "text", description: "The invoice number", required: true },
  { name: "invoice_date", type: "date", description: "Date the invoice was issued" },
  { name: "vendor_name", type: "text", description: "Company that issued the invoice" },
  { name: "total", type: "money", description: "Grand total including tax", required: true },
  {
    name: "line_items",
    type: "table",
    description: "One row per invoice line",
    // Fixed keys (below 1000) so server and client render the same ids.
    subFields: [
      { key: 100, name: "description", type: "text", description: "", required: true },
      { key: 101, name: "quantity", type: "number", description: "", required: false },
      { key: 102, name: "unit_price", type: "money", description: "", required: false },
      { key: 103, name: "amount", type: "money", description: "Line total", required: false },
    ],
  },
];

export function NewRunForm() {
  const router = useRouter();
  const [files, setFiles] = useState<File[]>([]);
  const [rows, setRows] = useState<FieldRow[]>(() =>
    STARTER_FIELDS.map((f, i) => newFieldRow({ ...f, key: i })),
  );
  const [showErrors, setShowErrors] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState<ApiErrorBody | null>(null);

  const rowErrors = validateFieldRows(rows);
  const fileError = files.length === 0 ? "Add at least one PDF." : null;
  const hasErrors = Boolean(fileError) || Object.keys(rowErrors).length > 0 || rows.length === 0;

  // API errors point at a field definition or an uploaded file by index; show them there.
  const serverRowErrors: Record<number, string[]> = {};
  const serverFileErrors: Record<number, string> = {};
  for (const d of apiError?.details ?? []) {
    if (d.index === undefined) continue;
    if (d.filename !== undefined) serverFileErrors[d.index] = d.message;
    else if (rows[d.index]) (serverRowErrors[rows[d.index].key] ??= []).push(d.message);
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setShowErrors(true);
    setApiError(null);
    if (hasErrors) return;

    setSubmitting(true);
    try {
      const run = await createRun(files, toFieldDefinitions(rows));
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
                    {d.filename === undefined && d.index !== undefined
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
            <StepNumber n={1} /> Documents
          </CardTitle>
          <CardDescription>
            Up to 20 PDFs, processed one at a time with the same fields. Scanned documents work
            too.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <PdfDropzone
            files={files}
            onChange={(next) => {
              setFiles(next);
              setApiError(null);
            }}
            invalid={showErrors && Boolean(fileError)}
            fileErrors={serverFileErrors}
          />
          {showErrors && fileError && <p className="mt-2 text-xs text-destructive">{fileError}</p>}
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
