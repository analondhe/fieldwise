"use client";

import { useState } from "react";
import { Loader2Icon, PencilIcon, PlusIcon, Trash2Icon, Undo2Icon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { ExtractedValue, FieldDefinition, RowEdit, TableRow } from "@/lib/api";
import { FIELD_TYPE_LABEL } from "@/lib/field-types";
import { cellText, formatValue, STATUS_CELL } from "@/lib/review";
import { cn } from "@/lib/utils";

interface DraftRow {
  key: number;
  /** Index of the current row this draft came from; null for a row the reviewer added. */
  sourceRow: number | null;
  cells: Record<string, string>;
}

interface TableRowsEditorProps {
  definition: FieldDefinition;
  value: ExtractedValue;
  readOnly: boolean;
  saving: boolean;
  onSave: (rows: RowEdit[]) => Promise<boolean>;
  onRevert: () => Promise<boolean>;
}

/**
 * A table field's rows (ADR 0022): each cell coloured by its own status, the row's page and
 * quoted line beneath it. Editing sends the whole table back; unchanged cells keep their
 * status on the server, changed ones are re-checked and marked edited.
 */
export function TableRowsEditor({
  definition,
  value: v,
  readOnly,
  saving,
  onSave,
  onRevert,
}: TableRowsEditorProps) {
  const subs = definition.sub_fields ?? [];
  const rows: TableRow[] = Array.isArray(v.value) ? (v.value as TableRow[]) : [];
  const [draft, setDraft] = useState<DraftRow[] | null>(null);

  function startEditing() {
    setDraft(
      rows.map((row, index) => ({
        key: index,
        sourceRow: index,
        cells: Object.fromEntries(
          subs.map((s) => {
            const cell = row.cells[s.name];
            // An invalid cell has no value: start from what the model printed.
            const text =
              cell?.status === "invalid" && row.values[s.name] === null
                ? (row.original_values[s.name] ?? "")
                : cellText(row.values[s.name] ?? null, s.type);
            return [s.name, text];
          }),
        ),
      })),
    );
  }

  async function save() {
    if (!draft) return;
    const payload: RowEdit[] = draft.map((row) => ({
      cells: Object.fromEntries(subs.map((s) => [s.name, row.cells[s.name]?.trim() || null])),
      source_row: row.sourceRow,
    }));
    if (await onSave(payload)) setDraft(null);
  }

  const setCell = (key: number, name: string, text: string) =>
    setDraft((d) =>
      d!.map((row) => (row.key === key ? { ...row, cells: { ...row.cells, [name]: text } } : row)),
    );

  const columns = (
    <thead>
      <tr className="border-b bg-muted/50 text-left">
        <th className="w-10 px-2 py-1.5 text-xs font-medium text-muted-foreground">#</th>
        {subs.map((s) => (
          <th key={s.name} className="min-w-28 border-l px-2 py-1.5 font-medium">
            <span className="block font-mono text-xs">
              {s.name}
              {s.required && <span className="text-muted-foreground"> *</span>}
            </span>
            <span className="block text-[0.7rem] font-normal text-muted-foreground">
              {FIELD_TYPE_LABEL[s.type]}
            </span>
          </th>
        ))}
        {draft && <th className="w-10" />}
      </tr>
    </thead>
  );

  if (draft) {
    return (
      <div className="space-y-3">
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full border-collapse text-sm">
            {columns}
            <tbody>
              {draft.map((row, index) => (
                <tr key={row.key} className="border-b last:border-0">
                  <td className="px-2 py-1 text-xs text-muted-foreground tabular-nums">
                    {index + 1}
                  </td>
                  {subs.map((s) => (
                    <td key={s.name} className="border-l p-1">
                      <Input
                        value={row.cells[s.name] ?? ""}
                        aria-label={`Row ${index + 1} ${s.name}`}
                        className="h-7 text-xs"
                        onChange={(e) => setCell(row.key, s.name, e.target.value)}
                      />
                    </td>
                  ))}
                  <td className="p-1">
                    <Button
                      variant="ghost"
                      size="icon-xs"
                      aria-label={`Delete row ${index + 1}`}
                      onClick={() => setDraft((d) => d!.filter((r) => r.key !== row.key))}
                    >
                      <Trash2Icon />
                    </Button>
                  </td>
                </tr>
              ))}
              {draft.length === 0 && (
                <tr>
                  <td colSpan={subs.length + 2} className="px-3 py-6 text-center text-muted-foreground">
                    No rows. Saving an empty table marks it missing.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() =>
            setDraft((d) => [
              ...d!,
              {
                key: Math.max(-1, ...d!.map((r) => r.key)) + 1,
                sourceRow: null,
                cells: Object.fromEntries(subs.map((s) => [s.name, ""])),
              },
            ])
          }
        >
          <PlusIcon data-icon="inline-start" />
          Add row
        </Button>
        <p className="text-xs text-muted-foreground">
          Cells you leave unchanged keep their status. Changed and new cells are re-checked for
          their type and marked edited; they aren&apos;t re-checked against the PDF. A row with
          every cell cleared is removed.
        </p>
        <div className="flex gap-2">
          <Button size="sm" onClick={save} disabled={saving}>
            {saving && <Loader2Icon data-icon="inline-start" className="animate-spin" />}
            Save rows
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setDraft(null)} disabled={saving}>
            Cancel
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full border-collapse text-sm">
          {columns}
          <tbody>
            {rows.map((row, index) => (
              <RowView key={index} row={row} index={index} subs={subs} />
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={subs.length + 1} className="px-3 py-6 text-center text-muted-foreground">
                  No rows were found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {!readOnly && (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={startEditing}>
            <PencilIcon data-icon="inline-start" />
            Edit rows
          </Button>
          {v.edited && (
            <Button size="sm" variant="ghost" onClick={onRevert} disabled={saving}>
              <Undo2Icon data-icon="inline-start" />
              Revert to model rows
            </Button>
          )}
        </div>
      )}
    </div>
  );
}

function RowView({
  row,
  index,
  subs,
}: {
  row: TableRow;
  index: number;
  subs: NonNullable<FieldDefinition["sub_fields"]>;
}) {
  return (
    <>
      <tr className="border-t first:border-t-0">
        <td rowSpan={2} className="px-2 py-1.5 align-top text-xs text-muted-foreground tabular-nums">
          {index + 1}
        </td>
        {subs.map((s) => {
          const cell = row.cells[s.name];
          const value = row.values[s.name] ?? null;
          return (
            <td
              key={s.name}
              title={cell?.detail ?? cell?.status}
              className={cn(
                "border-l px-2 py-1.5 align-top",
                cell && STATUS_CELL[cell.status],
                cell?.edited && "shadow-[inset_3px_0_0_0] shadow-blue-500",
              )}
            >
              <span className="block font-medium break-words">
                {value === null ? (
                  <span className="font-normal text-muted-foreground italic">
                    {cell?.status === "invalid" ? "Can't be read" : "—"}
                  </span>
                ) : (
                  formatValue(value)
                )}
              </span>
              <span className="text-[0.65rem] text-muted-foreground">
                {cell?.status}
                {cell?.edited && " · edited"}
              </span>
            </td>
          );
        })}
      </tr>
      <tr>
        <td colSpan={subs.length} className="border-l px-2 pb-1.5 text-[0.7rem] text-muted-foreground">
          {row.source_text ? (
            <>
              p. {row.page ?? "?"}
              {row.original_page !== row.page && row.page !== null && (
                <> (model said {row.original_page ?? "none"})</>
              )}
              {" · "}
              <span className="font-mono break-all">“{row.source_text}”</span>
            </>
          ) : (
            "Added by a reviewer"
          )}
        </td>
      </tr>
    </>
  );
}
