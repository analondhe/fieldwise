"use client";

import { useId, useRef, useState } from "react";
import { FileTextIcon, UploadIcon, XIcon } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { MAX_FILE_BYTES, MAX_FILES_PER_RUN } from "@/lib/api";
import { cn } from "@/lib/utils";

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const sameFile = (a: File, b: File) =>
  a.name === b.name && a.size === b.size && a.lastModified === b.lastModified;

interface PdfDropzoneProps {
  files: File[];
  onChange: (files: File[]) => void;
  invalid?: boolean;
  /** Per-file problems reported by the API, keyed by upload index. */
  fileErrors?: Record<number, string>;
}

export function PdfDropzone({ files, onChange, invalid, fileErrors }: PdfDropzoneProps) {
  const inputId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const full = files.length >= MAX_FILES_PER_RUN;

  function add(candidates: FileList | null) {
    if (!candidates?.length) return;
    const next = [...files];
    const skipped: string[] = [];
    for (const file of Array.from(candidates)) {
      const isPdf = file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
      if (!isPdf) skipped.push(`${file.name} is not a PDF`);
      else if (file.size > MAX_FILE_BYTES) skipped.push(`${file.name} is larger than 25 MB`);
      else if (next.some((f) => sameFile(f, file))) continue;
      else if (next.length >= MAX_FILES_PER_RUN) {
        skipped.push(`only ${MAX_FILES_PER_RUN} PDFs fit in one run`);
        break;
      } else next.push(file);
    }
    if (skipped.length) toast.error(`Skipped: ${skipped.join("; ")}.`);
    onChange(next);
    if (input.current) input.current.value = "";
  }

  const totalBytes = files.reduce((sum, f) => sum + f.size, 0);

  return (
    <div className="space-y-3">
      {!full && (
        <label
          htmlFor={inputId}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            add(e.dataTransfer.files);
          }}
          className={cn(
            "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed px-6 text-center transition-colors hover:bg-muted/40",
            files.length ? "py-5" : "py-10",
            dragging && "border-primary bg-muted/60",
            invalid && "border-destructive/60",
          )}
        >
          <span className="flex size-10 items-center justify-center rounded-full bg-muted">
            <UploadIcon className="size-5 text-muted-foreground" />
          </span>
          <span className="text-sm font-medium">
            {files.length ? "Add more PDFs" : "Drop PDFs here or click to browse"}
          </span>
          <span className="text-xs text-muted-foreground">
            Up to {MAX_FILES_PER_RUN} PDFs, 25 MB each
          </span>
        </label>
      )}
      <input
        ref={input}
        id={inputId}
        type="file"
        multiple
        accept="application/pdf,.pdf"
        className="sr-only"
        onChange={(e) => add(e.target.files)}
      />

      {files.length > 0 && (
        <div className="rounded-lg border">
          <div className="flex items-center justify-between border-b bg-muted/40 px-4 py-2 text-xs text-muted-foreground">
            <span>
              {files.length} of {MAX_FILES_PER_RUN} PDFs · {formatBytes(totalBytes)}
            </span>
            <button
              type="button"
              className="hover:text-foreground hover:underline"
              onClick={() => onChange([])}
            >
              Remove all
            </button>
          </div>
          <ul className="max-h-72 divide-y overflow-y-auto">
            {files.map((file, index) => {
              const error = fileErrors?.[index];
              return (
                <li
                  key={`${file.name}-${file.size}-${file.lastModified}`}
                  className={cn(
                    "flex items-center justify-between gap-3 px-4 py-2",
                    error && "bg-red-50/60 dark:bg-red-500/5",
                  )}
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <FileTextIcon className="size-4 shrink-0 text-muted-foreground" />
                    <div className="min-w-0">
                      <p className="truncate text-sm">{file.name}</p>
                      {error ? (
                        <p className="text-xs text-destructive">{error}</p>
                      ) : (
                        <p className="text-xs text-muted-foreground">{formatBytes(file.size)}</p>
                      )}
                    </div>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Remove ${file.name}`}
                    onClick={() => onChange(files.filter((_, i) => i !== index))}
                  >
                    <XIcon />
                  </Button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}
