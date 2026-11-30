"use client";

import { useMemo, useState } from "react";
import { createColumnHelper, tableFeatures, useTable } from "@tanstack/react-table";
import {
  AlertTriangleIcon,
  CheckCircle2Icon,
  FileTextIcon,
  Loader2Icon,
  PencilIcon,
  RotateCcwIcon,
  ShieldCheckIcon,
  TableIcon,
} from "lucide-react";
import { toast } from "sonner";
import { CellDetailSheet } from "@/components/cell-detail-sheet";
import { ExportPanel } from "@/components/export-panel";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Switch } from "@/components/ui/switch";
import {
  ApiError,
  confirmRun,
  reviewResults,
  type ExtractedValue,
  type FieldDefinition,
  type Run,
  type RunResults,
} from "@/lib/api";
import { usageLine, usageTitle } from "@/lib/usage";
import { FIELD_TYPE_LABEL } from "@/lib/field-types";
import { flaggedCells, formatValue, isTableValue, needsAttention, STATUS_CELL } from "@/lib/review";
import { cn } from "@/lib/utils";

type DocumentRow = RunResults["documents"][number];
export type CellRef = { documentId: string; field: string };

const features = tableFeatures({});
const helper = createColumnHelper<typeof features, DocumentRow>();

interface ReviewGridProps {
  run: Run;
  results: RunResults;
  onResults: (results: RunResults) => void;
  onRun: (run: Run) => void;
}

export function ReviewGrid({ run, results, onResults, onRun }: ReviewGridProps) {
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const [selected, setSelected] = useState<CellRef | null>(null);
  const [saving, setSaving] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const confirmed = results.state === "confirmed";
  const definitions = useMemo(
    () => Object.fromEntries(run.fields.map((f) => [f.name, f])) as Record<string, FieldDefinition>,
    [run.fields],
  );
  const included = results.field_selection;
  const includedNames = results.fields.filter((f) => included[f]);

  // Cells that still need a look, counted over included fields only.
  const attention = useMemo(() => {
    const byDoc = new Map<string, number>();
    for (const doc of results.documents) {
      const count = doc.values
        ? includedNames.filter((f) => needsAttention(doc.values![f])).length
        : 0;
      if (count) byDoc.set(doc.id, count);
    }
    return byDoc;
  }, [results.documents, includedNames]);
  const attentionCells = [...attention.values()].reduce((a, b) => a + b, 0);
  const failedDocs = results.documents.filter((d) => d.state === "failed").length;

  const data = useMemo(
    () => (flaggedOnly ? results.documents.filter((d) => attention.has(d.id)) : results.documents),
    [flaggedOnly, results.documents, attention],
  );
  const columns = useMemo(
    () =>
      helper.columns([
        helper.display({ id: "__document", header: "Document" }),
        ...results.fields.map((name) => helper.display({ id: name, header: name })),
      ]),
    [results.fields],
  );
  const table = useTable({ features, columns, data, getRowId: (row) => row.id });

  async function save(body: Parameters<typeof reviewResults>[1], key: string) {
    setSaving(key);
    try {
      onResults(await reviewResults(run.id, body));
      return true;
    } catch (error) {
      toast.error(error instanceof ApiError ? error.body.message : "The change couldn't be saved.");
      return false;
    } finally {
      setSaving(null);
    }
  }

  async function confirm() {
    setConfirming(true);
    try {
      const updated = await confirmRun(run.id);
      onRun(updated);
      onResults({ ...results, state: updated.state });
      setConfirmOpen(false);
      setSelected(null);
      toast.success("Run confirmed");
    } catch (error) {
      toast.error(error instanceof ApiError ? error.body.message : "The run couldn't be confirmed.");
    } finally {
      setConfirming(false);
    }
  }

  const selectedDoc = selected ? results.documents.find((d) => d.id === selected.documentId) : null;
  const selectedValue = selected && selectedDoc?.values ? selectedDoc.values[selected.field] : null;

  return (
    <div className="space-y-4">
      {confirmed && (
        <ExportPanel
          runId={run.id}
          confirmedAt={run.confirmed_at}
          includedCount={includedNames.length}
          excluded={results.fields.filter((f) => !included[f])}
        />
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-4 text-sm">
          <label className="flex items-center gap-2">
            <Switch checked={flaggedOnly} onCheckedChange={setFlaggedOnly} />
            Needs attention only
          </label>
          <span className="text-muted-foreground">
            {attentionCells === 0 ? (
              <span className="inline-flex items-center gap-1 text-emerald-700 dark:text-emerald-400">
                <CheckCircle2Icon className="size-4" /> Nothing needs attention
              </span>
            ) : (
              `${attentionCells} cell${attentionCells === 1 ? "" : "s"} in ${attention.size} document${attention.size === 1 ? "" : "s"} ${attentionCells === 1 ? "needs" : "need"} attention`
            )}
            {failedDocs > 0 && ` · ${failedDocs} failed`}
          </span>
        </div>
        {!confirmed && (
          <Button onClick={() => setConfirmOpen(true)} disabled={includedNames.length === 0}>
            <ShieldCheckIcon data-icon="inline-start" />
            Confirm run
          </Button>
        )}
      </div>

      <Legend />

      <Card className="overflow-hidden py-0">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              {table.getHeaderGroups().map((group) => (
                <tr key={group.id} className="border-b bg-muted/50">
                  {group.headers.map((header) =>
                    header.column.id === "__document" ? (
                      <th
                        key={header.id}
                        className="sticky left-0 z-10 min-w-48 bg-muted px-3 py-2 text-left font-medium"
                      >
                        Document
                      </th>
                    ) : (
                      <FieldHeader
                        key={header.id}
                        definition={definitions[header.column.id]}
                        included={included[header.column.id]}
                        disabled={confirmed || saving !== null}
                        onToggle={(value) =>
                          save(
                            { fields: { [header.column.id]: { included: value } } },
                            `field:${header.column.id}`,
                          )
                        }
                      />
                    ),
                  )}
                </tr>
              ))}
            </thead>
            <tbody>
              {table.getRowModel().rows.map((row) => {
                const doc = row.original;
                return (
                  <tr key={row.id} className="border-b last:border-0">
                    <th
                      scope="row"
                      className="sticky left-0 z-10 bg-background px-3 py-2 text-left align-top font-normal"
                    >
                      <div className="flex items-center gap-2">
                        <FileTextIcon className="size-4 shrink-0 text-muted-foreground" />
                        <span className="max-w-52 truncate font-medium" title={doc.filename}>
                          {doc.filename}
                        </span>
                      </div>
                      {attention.get(doc.id) ? (
                        <div className="pl-6 text-xs text-muted-foreground">
                          {attention.get(doc.id)} to review
                        </div>
                      ) : null}
                      {doc.state === "done" && (
                        <div
                          className="pl-6 text-xs text-muted-foreground tabular-nums"
                          title={usageTitle(doc.usage)}
                        >
                          {usageLine(doc.usage)}
                        </div>
                      )}
                    </th>
                    {doc.state === "failed" || !doc.values ? (
                      <td colSpan={results.fields.length} className="px-3 py-2">
                        <span className="inline-flex items-center gap-1.5 text-destructive">
                          <AlertTriangleIcon className="size-4" />
                          Extraction failed: {doc.error ?? "unknown error"}
                        </span>
                      </td>
                    ) : (
                      row
                        .getAllCells()
                        .filter((cell) => cell.column.id !== "__document")
                        .map((cell) => {
                          const field = cell.column.id;
                          const v = doc.values![field];
                          const isSelected =
                            selected?.documentId === doc.id && selected.field === field;
                          const dim =
                            !included[field] || (flaggedOnly && !needsAttention(v));
                          return (
                            <td key={cell.id} className="p-0 align-top">
                              <button
                                type="button"
                                onClick={() => setSelected({ documentId: doc.id, field })}
                                className={cn(
                                  "flex h-full min-h-14 w-full min-w-36 flex-col items-start gap-0.5 border-l px-3 py-2 text-left transition hover:brightness-95 focus-visible:outline-2 focus-visible:outline-ring",
                                  STATUS_CELL[v.status],
                                  v.edited && "shadow-[inset_3px_0_0_0] shadow-blue-500",
                                  isSelected && "outline-2 -outline-offset-2 outline-primary",
                                  dim && "opacity-40",
                                )}
                              >
                                <CellValue value={v} />
                                <span className="flex items-center gap-1.5 text-[0.7rem] text-muted-foreground">
                                  {v.status}
                                  {v.edited && (
                                    <span className="inline-flex items-center gap-0.5 text-blue-600 dark:text-blue-400">
                                      <PencilIcon className="size-3" /> edited
                                    </span>
                                  )}
                                  {v.retried && <RotateCcwIcon className="size-3" aria-label="retried" />}
                                  {saving === `${doc.id}:${field}` && (
                                    <Loader2Icon className="size-3 animate-spin" />
                                  )}
                                </span>
                              </button>
                            </td>
                          );
                        })
                    )}
                  </tr>
                );
              })}
              {data.length === 0 && (
                <tr>
                  <td colSpan={results.fields.length + 1} className="px-3 py-10 text-center text-muted-foreground">
                    No documents need attention.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>

      <CellDetailSheet
        open={selected !== null && selectedValue !== null}
        onOpenChange={(open) => !open && setSelected(null)}
        filename={selectedDoc?.filename ?? ""}
        definition={selected ? definitions[selected.field] : undefined}
        value={selectedValue}
        readOnly={confirmed}
        saving={selected !== null && saving === `${selected.documentId}:${selected.field}`}
        onSave={(payload) =>
          selected
            ? save(
                { edits: [{ document_id: selected.documentId, field: selected.field, value: payload }] },
                `${selected.documentId}:${selected.field}`,
              )
            : Promise.resolve(false)
        }
        onRevert={() =>
          selected
            ? save(
                { edits: [{ document_id: selected.documentId, field: selected.field, revert: true }] },
                `${selected.documentId}:${selected.field}`,
              )
            : Promise.resolve(false)
        }
      />

      <AlertDialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Confirm this run?</AlertDialogTitle>
            <AlertDialogDescription>
              Confirming freezes the results. Only included fields will be exported.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <ul className="space-y-1 text-sm">
            <li>
              <strong>{includedNames.length}</strong> of {results.fields.length} fields included
              {includedNames.length < results.fields.length &&
                ` (excluded: ${results.fields.filter((f) => !included[f]).join(", ")})`}
            </li>
            <li>
              <strong>{results.documents.length - failedDocs}</strong> documents with values
              {failedDocs > 0 && `, ${failedDocs} failed`}
            </li>
            {attentionCells > 0 && (
              <li className="text-amber-700 dark:text-amber-400">
                {attentionCells} cell{attentionCells === 1 ? " still needs" : "s still need"}{" "}
                attention. They will be exported with their status recorded in lineage.
              </li>
            )}
          </ul>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={confirming}>Keep reviewing</AlertDialogCancel>
            <Button onClick={confirm} disabled={confirming}>
              {confirming && <Loader2Icon data-icon="inline-start" className="animate-spin" />}
              Confirm run
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

function FieldHeader({
  definition,
  included,
  disabled,
  onToggle,
}: {
  definition: FieldDefinition | undefined;
  included: boolean;
  disabled: boolean;
  onToggle: (included: boolean) => void;
}) {
  if (!definition) return <th />;
  return (
    <th className={cn("min-w-36 border-l px-3 py-2 text-left align-top font-medium", !included && "bg-muted/80")}>
      <label className="flex cursor-pointer items-start gap-2">
        <Checkbox
          checked={included}
          disabled={disabled}
          onCheckedChange={(checked) => onToggle(checked === true)}
          aria-label={`Include ${definition.name} in the export`}
          className="mt-0.5"
        />
        <span className="min-w-0">
          <span className={cn("block font-mono text-sm", !included && "text-muted-foreground line-through")}>
            {definition.name}
            {definition.required && <span className="text-muted-foreground"> *</span>}
          </span>
          <span className="block text-xs font-normal text-muted-foreground">
            {FIELD_TYPE_LABEL[definition.type]}
            {!included && " · excluded"}
          </span>
        </span>
      </label>
    </th>
  );
}

function CellValue({ value: v }: { value: ExtractedValue }) {
  if (isTableValue(v.value)) {
    const flagged = flaggedCells(v.value);
    return (
      <span className="flex flex-col">
        <span className="inline-flex items-center gap-1.5 font-medium">
          <TableIcon className="size-3.5 text-muted-foreground" />
          {formatValue(v.value)}
        </span>
        {flagged > 0 && (
          <span className="text-xs text-muted-foreground">
            {flagged} cell{flagged === 1 ? "" : "s"} to check
          </span>
        )}
      </span>
    );
  }
  if (v.value === null) {
    return (
      <span className="text-muted-foreground italic">
        {v.status === "invalid" ? "Can't be read" : "Not found"}
      </span>
    );
  }
  return <span className="line-clamp-2 font-medium break-words">{formatValue(v.value)}</span>;
}

function Legend() {
  const items: [string, string][] = [
    ["verified", "Verified: found in the PDF"],
    ["unverified", "Unverified"],
    ["invalid", "Invalid"],
    ["missing", "Missing"],
  ];
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {items.map(([status, label]) => (
        <span key={status} className="inline-flex items-center gap-1.5">
          <span className={cn("size-3 rounded-sm border", STATUS_CELL[status as keyof typeof STATUS_CELL])} />
          {label}
        </span>
      ))}
      <span className="inline-flex items-center gap-1.5">
        <span className="h-3 w-1 rounded-sm bg-blue-500" /> Edited
      </span>
      <span>Click a cell for its source and to edit it.</span>
    </div>
  );
}
