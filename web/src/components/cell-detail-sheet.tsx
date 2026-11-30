"use client";

import { useState } from "react";
import { Loader2Icon, PencilIcon, RotateCcwIcon, Undo2Icon } from "lucide-react";
import { StatusBadge } from "@/components/status-badge";
import { TableRowsEditor } from "@/components/table-rows-editor";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import type { ExtractedValue, FieldDefinition, RowEdit } from "@/lib/api";
import { FIELD_TYPE_LABEL } from "@/lib/field-types";
import { cn } from "@/lib/utils";
import { editPayload, editText, formatValue, originalText } from "@/lib/review";

const EDIT_HINT: Record<Exclude<FieldDefinition["type"], "table">, string> = {
  text: "Any text.",
  number: "e.g. 42 or 1,000.50",
  money: "e.g. 279.84 or $1,234.56. Stored as a decimal.",
  date: "e.g. 2023-03-20 or 20 Mar 2023. Day-first or month-first numbers must be unambiguous.",
  boolean: "yes or no",
  list_of_text: "One item per line.",
};

interface CellDetailSheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  filename: string;
  definition: FieldDefinition | undefined;
  value: ExtractedValue | null;
  readOnly: boolean;
  saving: boolean;
  onSave: (payload: string | string[] | RowEdit[]) => Promise<boolean>;
  onRevert: () => Promise<boolean>;
}

export function CellDetailSheet(props: CellDetailSheetProps) {
  const { open, onOpenChange, filename, definition, value } = props;
  const isTable = definition?.type === "table";
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        className={cn("w-full gap-0 overflow-y-auto", isTable ? "data-[side=right]:sm:max-w-3xl" : "data-[side=right]:sm:max-w-md")}
      >
        {definition && value && (
          <>
            <SheetHeader className="border-b">
              <SheetTitle className="font-mono">{definition.name}</SheetTitle>
              <SheetDescription>
                {FIELD_TYPE_LABEL[definition.type]}
                {definition.required ? " · required" : ""} · {filename}
                {definition.description && (
                  <span className="mt-1 block text-foreground/80">{definition.description}</span>
                )}
              </SheetDescription>
            </SheetHeader>
            {/* Remount the body per cell so the edit box starts from that cell's value. */}
            {isTable ? (
              <TableBody
                key={`${filename}:${definition.name}:${JSON.stringify(value)}`}
                {...props}
                definition={definition}
                value={value}
              />
            ) : (
              <DetailBody
                key={`${filename}:${definition.name}:${JSON.stringify(value)}`}
                {...props}
                definition={definition}
                value={value}
              />
            )}
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}

function StatusSection({ definition, value: v }: { definition: FieldDefinition; value: ExtractedValue }) {
  return (
    <section className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={v.status} required={definition.required} />
        {v.edited && (
          <span className="inline-flex items-center gap-1 text-xs text-blue-600 dark:text-blue-400">
            <PencilIcon className="size-3" /> Edited by a reviewer
          </span>
        )}
        {v.retried && (
          <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
            <RotateCcwIcon className="size-3" /> Retried
          </span>
        )}
      </div>
      {v.status_detail && <p className="text-sm text-muted-foreground">{v.status_detail}</p>}
    </section>
  );
}

function TableBody({
  definition,
  value,
  readOnly,
  saving,
  onSave,
  onRevert,
}: CellDetailSheetProps & { definition: FieldDefinition; value: ExtractedValue }) {
  return (
    <div className="space-y-5 p-4">
      <StatusSection definition={definition} value={value} />
      <TableRowsEditor
        definition={definition}
        value={value}
        readOnly={readOnly}
        saving={saving}
        onSave={onSave}
        onRevert={onRevert}
      />
    </div>
  );
}

function DetailBody({
  definition,
  value: v,
  readOnly,
  saving,
  onSave,
  onRevert,
}: CellDetailSheetProps & { definition: FieldDefinition; value: ExtractedValue }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(() => editText(v, definition.type));
  const printed = originalText(v);
  const shown = formatValue(v.value);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (await onSave(editPayload(text, definition.type))) setEditing(false);
  }

  return (
    <div className="space-y-5 p-4">
      <StatusSection definition={definition} value={v} />

      <section className="space-y-1">
        <h3 className="text-xs font-medium text-muted-foreground uppercase">Value</h3>
        <p className="text-lg font-medium break-words">
          {v.value === null ? (
            <span className="text-base text-muted-foreground italic">
              {v.status === "invalid" ? "Can't be read as this type" : "Not found"}
            </span>
          ) : (
            shown
          )}
        </p>
      </section>

      <section className="space-y-2 rounded-lg border bg-muted/30 p-3">
        <h3 className="text-xs font-medium text-muted-foreground uppercase">From the document</h3>
        <dl className="grid grid-cols-[6rem_1fr] gap-x-3 gap-y-1.5 text-sm">
          <dt className="text-muted-foreground">As printed</dt>
          <dd className="font-mono break-words">{printed ?? "—"}</dd>
          <dt className="text-muted-foreground">Page</dt>
          <dd>
            {v.page ?? "—"}
            {v.original_page !== v.page && v.page !== null && (
              <span className="text-muted-foreground"> (model said {v.original_page ?? "none"})</span>
            )}
          </dd>
          <dt className="text-muted-foreground">Source text</dt>
          <dd>
            {v.source_text ? (
              <blockquote className="border-l-2 pl-2 font-mono text-xs whitespace-pre-wrap">
                {v.source_text}
              </blockquote>
            ) : (
              "—"
            )}
          </dd>
        </dl>
      </section>

      {!readOnly && (
        <section className="space-y-2">
          {editing ? (
            <form onSubmit={submit} className="space-y-2">
              <Label htmlFor="cell-edit">Corrected value</Label>
              {definition.type === "list_of_text" ? (
                <Textarea
                  id="cell-edit"
                  value={text}
                  rows={5}
                  autoFocus
                  onChange={(e) => setText(e.target.value)}
                />
              ) : (
                <Input
                  id="cell-edit"
                  value={text}
                  autoFocus
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => e.key === "Escape" && (e.stopPropagation(), setEditing(false))}
                />
              )}
              <p className="text-xs text-muted-foreground">
                {EDIT_HINT[definition.type as keyof typeof EDIT_HINT]} Leave empty to mark it missing. Your edit is
                re-checked; it isn&apos;t re-checked against the PDF.
              </p>
              <div className="flex gap-2">
                <Button type="submit" size="sm" disabled={saving}>
                  {saving && <Loader2Icon data-icon="inline-start" className="animate-spin" />}
                  Save
                </Button>
                <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
                  Cancel
                </Button>
              </div>
            </form>
          ) : (
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" onClick={() => setEditing(true)}>
                <PencilIcon data-icon="inline-start" />
                Edit value
              </Button>
              {v.edited && (
                <Button size="sm" variant="ghost" onClick={onRevert} disabled={saving}>
                  <Undo2Icon data-icon="inline-start" />
                  Revert to model value
                </Button>
              )}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
