"use client";

import { useRef, useState } from "react";
import {
  ArrowDownIcon,
  ArrowUpIcon,
  CopyIcon,
  GripVerticalIcon,
  MoreHorizontalIcon,
  PlusIcon,
  SlidersHorizontalIcon,
  TableIcon,
  Trash2Icon,
  XIcon,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import type { FieldDefinition, FieldType, SubFieldType } from "@/lib/api";
import {
  CONSTRAINABLE,
  FIELD_TYPE_LABEL,
  FIELD_TYPES,
  SUB_FIELD_TYPES,
} from "@/lib/field-types";
import { cn } from "@/lib/utils";

const NAME_PATTERN = /^[A-Za-z_][A-Za-z0-9_]{0,63}$/;

export interface FieldRow {
  key: number;
  name: string;
  type: FieldType;
  description: string;
  required: boolean;
  pattern: string;
  allowedValues: string[];
  showConstraints: boolean;
  /** Table fields: one entry per column. */
  subFields: SubFieldRow[];
}

export interface SubFieldRow {
  key: number;
  name: string;
  type: SubFieldType;
  description: string;
  required: boolean;
}

// Keys below 1000 are reserved for rows created during render (stable across server
// and client, so element ids hydrate); rows added later take keys from this counter.
let nextKey = 1000;

export function newFieldRow(init: Partial<FieldRow> = {}): FieldRow {
  return {
    name: "",
    type: "text",
    description: "",
    required: false,
    pattern: "",
    allowedValues: [],
    showConstraints: false,
    subFields: [],
    ...init,
    key: init.key ?? nextKey++,
  };
}

export function newSubFieldRow(init: Partial<SubFieldRow> = {}): SubFieldRow {
  return {
    name: "",
    type: "text",
    description: "",
    required: false,
    ...init,
    key: init.key ?? nextKey++,
  };
}

/** The definitions to send to the API; constraints only where the type supports them. */
export function toFieldDefinitions(rows: FieldRow[]): FieldDefinition[] {
  return rows.map((r) => {
    const constrainable = CONSTRAINABLE.has(r.type);
    return {
      name: r.name.trim(),
      type: r.type,
      description: r.description.trim(),
      required: r.required,
      pattern: constrainable && r.pattern.trim() ? r.pattern.trim() : null,
      allowed_values: constrainable && r.allowedValues.length ? r.allowedValues : null,
      ...(r.type === "table"
        ? {
            sub_fields: r.subFields.map((s) => ({
              name: s.name.trim(),
              type: s.type,
              description: s.description.trim(),
              required: s.required,
            })),
          }
        : {}),
    };
  });
}

/** Client-side checks that mirror the API; the API remains the authority. */
export function validateFieldRows(rows: FieldRow[]): Record<number, string[]> {
  const errors: Record<number, string[]> = {};
  const add = (key: number, message: string) => (errors[key] ??= []).push(message);
  const seen = new Set<string>();
  for (const row of rows) {
    const name = row.name.trim();
    if (!name) add(row.key, "Name is required.");
    else if (!NAME_PATTERN.test(name))
      add(row.key, "Name: use letters, digits, and underscores; start with a letter or underscore.");
    else if (seen.has(name.toLowerCase())) add(row.key, "Another field already has this name.");
    seen.add(name.toLowerCase());
    if (row.type === "table") {
      if (row.subFields.length === 0) add(row.key, "A table needs at least one column.");
      const columns = new Set<string>();
      row.subFields.forEach((sub, i) => {
        const subName = sub.name.trim();
        const label = `Column ${i + 1}`;
        if (!subName) add(row.key, `${label}: name is required.`);
        else if (!NAME_PATTERN.test(subName))
          add(row.key, `${label}: use letters, digits, and underscores.`);
        else if (columns.has(subName.toLowerCase()))
          add(row.key, `${label}: another column already has this name.`);
        columns.add(subName.toLowerCase());
      });
    }
    if (CONSTRAINABLE.has(row.type) && row.pattern.trim()) {
      try {
        // Python named groups (?P<x>) are written (?<x>) in JavaScript.
        new RegExp(row.pattern.replaceAll("(?P<", "(?<"));
      } catch {
        add(row.key, "Pattern is not a valid regular expression.");
      }
    }
  }
  return errors;
}

interface FieldBuilderProps {
  rows: FieldRow[];
  onChange: (rows: FieldRow[]) => void;
  errors: Record<number, string[]>;
}

export function FieldBuilder({ rows, onChange, errors }: FieldBuilderProps) {
  const [dragKey, setDragKey] = useState<number | null>(null);
  const [dropIndex, setDropIndex] = useState<number | null>(null);

  const update = (key: number, patch: Partial<FieldRow>) =>
    onChange(rows.map((r) => (r.key === key ? { ...r, ...patch } : r)));

  const move = (from: number, to: number) => {
    if (to < 0 || to >= rows.length || from === to) return;
    const next = [...rows];
    const [row] = next.splice(from, 1);
    next.splice(to, 0, row);
    onChange(next);
  };

  const duplicate = (index: number) => {
    const source = rows[index];
    const copy = newFieldRow({
      ...source,
      key: undefined,
      name: `${source.name}_copy`,
      subFields: source.subFields.map((sub) => newSubFieldRow({ ...sub, key: undefined })),
    });
    onChange([...rows.slice(0, index + 1), copy, ...rows.slice(index + 1)]);
  };

  return (
    <div className="space-y-3">
      <ol className="space-y-3">
        {rows.map((row, index) => (
          <li
            key={row.key}
            onDragOver={(e) => {
              if (dragKey === null) return;
              e.preventDefault();
              const rect = e.currentTarget.getBoundingClientRect();
              setDropIndex(e.clientY < rect.top + rect.height / 2 ? index : index + 1);
            }}
            onDrop={(e) => {
              e.preventDefault();
              const from = rows.findIndex((r) => r.key === dragKey);
              if (from !== -1 && dropIndex !== null)
                move(from, dropIndex > from ? dropIndex - 1 : dropIndex);
              setDragKey(null);
              setDropIndex(null);
            }}
            className={cn(
              "relative",
              dropIndex === index && "before:absolute before:inset-x-0 before:-top-2 before:h-0.5 before:rounded before:bg-primary",
              dropIndex === index + 1 &&
                index === rows.length - 1 &&
                "after:absolute after:inset-x-0 after:-bottom-2 after:h-0.5 after:rounded after:bg-primary",
            )}
          >
            <FieldRowEditor
              row={row}
              index={index}
              count={rows.length}
              errors={errors[row.key]}
              dragging={dragKey === row.key}
              onUpdate={(patch) => update(row.key, patch)}
              onMove={(to) => move(index, to)}
              onDuplicate={() => duplicate(index)}
              onRemove={() => onChange(rows.filter((r) => r.key !== row.key))}
              onDragStart={() => setDragKey(row.key)}
              onDragEnd={() => {
                setDragKey(null);
                setDropIndex(null);
              }}
            />
          </li>
        ))}
      </ol>
      <Button type="button" variant="outline" size="sm" onClick={() => onChange([...rows, newFieldRow()])}>
        <PlusIcon data-icon="inline-start" />
        Add field
      </Button>
    </div>
  );
}

interface FieldRowEditorProps {
  row: FieldRow;
  index: number;
  count: number;
  errors?: string[];
  dragging: boolean;
  onUpdate: (patch: Partial<FieldRow>) => void;
  onMove: (to: number) => void;
  onDuplicate: () => void;
  onRemove: () => void;
  onDragStart: () => void;
  onDragEnd: () => void;
}

function FieldRowEditor({
  row,
  index,
  count,
  errors,
  dragging,
  onUpdate,
  onMove,
  onDuplicate,
  onRemove,
  onDragStart,
  onDragEnd,
}: FieldRowEditorProps) {
  const constrainable = CONSTRAINABLE.has(row.type);
  const constraintCount = constrainable
    ? Number(Boolean(row.pattern.trim())) + Number(row.allowedValues.length > 0)
    : 0;
  const id = `field-${row.key}`;

  return (
    <div
      className={cn(
        "rounded-lg border bg-card p-3 transition-opacity",
        dragging && "opacity-50",
        errors?.length && "border-destructive/50",
      )}
    >
      <div className="flex items-start gap-2">
        <button
          type="button"
          draggable
          onDragStart={(e) => {
            e.dataTransfer.effectAllowed = "move";
            e.dataTransfer.setData("text/plain", String(row.key));
            const card = e.currentTarget.closest("li");
            if (card) e.dataTransfer.setDragImage(card, 20, 20);
            onDragStart();
          }}
          onDragEnd={onDragEnd}
          onKeyDown={(e) => {
            if (e.altKey && e.key === "ArrowUp") {
              e.preventDefault();
              onMove(index - 1);
            } else if (e.altKey && e.key === "ArrowDown") {
              e.preventDefault();
              onMove(index + 1);
            }
          }}
          aria-label={`Reorder field ${index + 1}. Drag, or press Alt+Arrow keys.`}
          title="Drag to reorder (or Alt+↑/↓)"
          className="mt-1.5 cursor-grab rounded text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none active:cursor-grabbing"
        >
          <GripVerticalIcon className="size-4" />
        </button>

        <div className="grid min-w-0 flex-1 gap-2">
          <div className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_11rem_auto]">
            <div>
              <Label htmlFor={`${id}-name`} className="sr-only">
                Field {index + 1} name
              </Label>
              <Input
                id={`${id}-name`}
                value={row.name}
                placeholder="field_name"
                autoComplete="off"
                spellCheck={false}
                aria-invalid={Boolean(errors?.length)}
                className="font-mono text-sm"
                onChange={(e) => onUpdate({ name: e.target.value })}
              />
            </div>
            <Select
              items={FIELD_TYPE_LABEL}
              value={row.type}
              onValueChange={(value) => {
                if (!value) return;
                const type = value as FieldType;
                // Start a new table with one empty column so there is something to fill in.
                const seed =
                  type === "table" && row.subFields.length === 0 ? [newSubFieldRow()] : row.subFields;
                onUpdate({ type, subFields: seed });
              }}
            >
              <SelectTrigger aria-label={`Field ${index + 1} type`} className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {FIELD_TYPES.map((t) => (
                  <SelectItem key={t.value} value={t.value}>
                    <div className="flex flex-col">
                      <span>{t.label}</span>
                      <span className="text-xs text-muted-foreground">{t.hint}</span>
                    </div>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <label className="flex h-8 items-center gap-2 text-sm whitespace-nowrap">
              <Switch
                checked={row.required}
                onCheckedChange={(checked) => onUpdate({ required: checked })}
                aria-label={`Field ${index + 1} required`}
              />
              Required
            </label>
          </div>

          <div>
            <Label htmlFor={`${id}-description`} className="sr-only">
              Field {index + 1} description
            </Label>
            <Input
              id={`${id}-description`}
              value={row.description}
              placeholder="What this field means, e.g. “grand total including tax”"
              onChange={(e) => onUpdate({ description: e.target.value })}
            />
          </div>

          {constrainable && row.showConstraints && (
            <ConstraintsEditor row={row} id={id} onUpdate={onUpdate} />
          )}

          {row.type === "table" && (
            <SubFieldsEditor
              fieldIndex={index}
              subFields={row.subFields}
              onChange={(subFields) => onUpdate({ subFields })}
            />
          )}

          {errors?.map((message) => (
            <p key={message} className="text-xs text-destructive">
              {message}
            </p>
          ))}
        </div>

        <div className="flex items-center gap-1">
          {!constrainable && <span className="size-8" aria-hidden />}
          {constrainable && (
            <Button
              type="button"
              variant={row.showConstraints ? "secondary" : "ghost"}
              size="icon"
              aria-label={`Constraints for field ${index + 1}`}
              aria-expanded={row.showConstraints}
              title="Pattern and allowed values"
              onClick={() => onUpdate({ showConstraints: !row.showConstraints })}
              className="relative"
            >
              <SlidersHorizontalIcon />
              {constraintCount > 0 && (
                <span className="absolute -top-0.5 -right-0.5 flex size-3.5 items-center justify-center rounded-full bg-primary text-[0.6rem] text-primary-foreground">
                  {constraintCount}
                </span>
              )}
            </Button>
          )}
          <DropdownMenu>
            <DropdownMenuTrigger
              render={
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={`More actions for field ${index + 1}`}
                />
              }
            >
              <MoreHorizontalIcon />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-40">
              <DropdownMenuItem disabled={index === 0} onClick={() => onMove(index - 1)}>
                <ArrowUpIcon />
                Move up
              </DropdownMenuItem>
              <DropdownMenuItem disabled={index === count - 1} onClick={() => onMove(index + 1)}>
                <ArrowDownIcon />
                Move down
              </DropdownMenuItem>
              <DropdownMenuItem onClick={onDuplicate}>
                <CopyIcon />
                Duplicate
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" disabled={count === 1} onClick={onRemove}>
                <Trash2Icon />
                Remove
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    </div>
  );
}

function ConstraintsEditor({
  row,
  id,
  onUpdate,
}: {
  row: FieldRow;
  id: string;
  onUpdate: (patch: Partial<FieldRow>) => void;
}) {
  const [draft, setDraft] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const perItem = row.type === "list_of_text" ? " (checked for each item)" : "";

  const addDraft = () => {
    const value = draft.split(/\s+/).join(" ").trim();
    if (!value) return;
    if (!row.allowedValues.some((v) => v.toLowerCase() === value.toLowerCase()))
      onUpdate({ allowedValues: [...row.allowedValues, value] });
    setDraft("");
  };

  return (
    <div className="grid gap-3 rounded-md border border-dashed bg-muted/30 p-3 sm:grid-cols-2">
      <div className="space-y-1.5">
        <Label htmlFor={`${id}-pattern`} className="text-xs">
          Pattern{perItem}
        </Label>
        <Input
          id={`${id}-pattern`}
          value={row.pattern}
          placeholder="e.g. INV/\d{4}/\d{2}/\d+"
          spellCheck={false}
          className="font-mono text-sm"
          onChange={(e) => onUpdate({ pattern: e.target.value })}
        />
        <p className="text-xs text-muted-foreground">
          Regular expression the whole value must match.
        </p>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor={`${id}-allowed`} className="text-xs">
          Allowed values{perItem}
        </Label>
        <div
          className="flex min-h-8 flex-wrap items-center gap-1 rounded-lg border bg-background px-1.5 py-1 focus-within:ring-2 focus-within:ring-ring/50"
          onClick={() => input.current?.focus()}
        >
          {row.allowedValues.map((value) => (
            <Badge key={value} variant="secondary" className="gap-0.5 pr-0.5">
              {value}
              <button
                type="button"
                aria-label={`Remove ${value}`}
                className="rounded-full p-0.5 hover:bg-foreground/10"
                onClick={() =>
                  onUpdate({ allowedValues: row.allowedValues.filter((v) => v !== value) })
                }
              >
                <XIcon className="size-3" />
              </button>
            </Badge>
          ))}
          <input
            ref={input}
            id={`${id}-allowed`}
            value={draft}
            placeholder={row.allowedValues.length ? "" : "Type a value, press Enter"}
            className="min-w-24 flex-1 bg-transparent px-1 text-sm outline-none placeholder:text-muted-foreground"
            onChange={(e) => setDraft(e.target.value)}
            onBlur={addDraft}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === ",") {
                e.preventDefault();
                addDraft();
              } else if (e.key === "Backspace" && !draft && row.allowedValues.length) {
                onUpdate({ allowedValues: row.allowedValues.slice(0, -1) });
              }
            }}
          />
        </div>
        <p className="text-xs text-muted-foreground">Matched ignoring case.</p>
      </div>
    </div>
  );
}

function SubFieldsEditor({
  fieldIndex,
  subFields,
  onChange,
}: {
  fieldIndex: number;
  subFields: SubFieldRow[];
  onChange: (subFields: SubFieldRow[]) => void;
}) {
  const update = (key: number, patch: Partial<SubFieldRow>) =>
    onChange(subFields.map((s) => (s.key === key ? { ...s, ...patch } : s)));
  const field = `Field ${fieldIndex + 1}`;

  return (
    <div className="space-y-2 rounded-md border border-dashed bg-muted/30 p-3">
      <div className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
        <TableIcon className="size-3.5" />
        Columns: one value per row, e.g. description, quantity, unit price
      </div>
      <ol className="space-y-2">
        {subFields.map((sub, i) => (
          <li
            key={sub.key}
            className="grid items-center gap-2 sm:grid-cols-[minmax(0,10rem)_8.5rem_minmax(0,1fr)_auto_auto]"
          >
            <Input
              value={sub.name}
              placeholder="column_name"
              autoComplete="off"
              spellCheck={false}
              aria-label={`${field} column ${i + 1} name`}
              className="h-7 bg-background font-mono text-xs"
              onChange={(e) => update(sub.key, { name: e.target.value })}
            />
            <Select
              items={FIELD_TYPE_LABEL}
              value={sub.type}
              onValueChange={(value) => value && update(sub.key, { type: value as SubFieldType })}
            >
              <SelectTrigger
                size="sm"
                aria-label={`${field} column ${i + 1} type`}
                className="h-7 w-full bg-background text-xs"
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {SUB_FIELD_TYPES.map((t) => (
                  <SelectItem key={t.value} value={t.value}>
                    {t.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Input
              value={sub.description}
              placeholder="What this column means (optional)"
              aria-label={`${field} column ${i + 1} description`}
              className="h-7 bg-background text-xs"
              onChange={(e) => update(sub.key, { description: e.target.value })}
            />
            <label className="flex items-center gap-1.5 text-xs whitespace-nowrap">
              <Switch
                size="sm"
                checked={sub.required}
                onCheckedChange={(checked) => update(sub.key, { required: checked })}
                aria-label={`${field} column ${i + 1} required`}
              />
              Required
            </label>
            <Button
              type="button"
              variant="ghost"
              size="icon-xs"
              aria-label={`Remove ${field} column ${i + 1}`}
              disabled={subFields.length === 1}
              onClick={() => onChange(subFields.filter((s) => s.key !== sub.key))}
            >
              <XIcon />
            </Button>
          </li>
        ))}
      </ol>
      <Button
        type="button"
        variant="ghost"
        size="xs"
        onClick={() => onChange([...subFields, newSubFieldRow()])}
      >
        <PlusIcon data-icon="inline-start" />
        Add column
      </Button>
    </div>
  );
}
