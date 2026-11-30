"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  AlertTriangleIcon,
  CheckCircle2Icon,
  CircleDashedIcon,
  CopyIcon,
  FileJsonIcon,
  FileTextIcon,
  Loader2Icon,
  RotateCcwIcon,
} from "lucide-react";
import { toast } from "sonner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { DeleteRunButton } from "@/components/delete-run-button";
import { StatusBadge, STATUS_ORDER, statusLabel } from "@/components/status-badge";
import {
  ApiError,
  getResults,
  getRun,
  resultsUrl,
  type DocumentState,
  type ExtractedValue,
  type FieldStatus,
  type NormalizedValue,
  type Run,
  type RunResults,
  type RunState,
} from "@/lib/api";
import { FIELD_TYPE_LABEL } from "@/lib/field-types";
import { cn } from "@/lib/utils";

const POLL_MS = 1000;
const FINAL_STATES: RunState[] = ["ready_for_review", "confirmed"];

const RUN_STATE_LABEL: Record<RunState, string> = {
  pending: "Queued",
  processing: "Processing",
  ready_for_review: "Ready for review",
  confirmed: "Confirmed",
};

export function RunView() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [run, setRun] = useState<Run | null>(null);
  const [results, setResults] = useState<RunResults | null>(null);
  const [error, setError] = useState<{ status: number; message: string } | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function poll() {
      try {
        const latest = await getRun(id);
        if (cancelled) return;
        setRun(latest);
        setError(null);
        if (FINAL_STATES.includes(latest.state)) {
          const r = await getResults(id);
          if (!cancelled) setResults(r);
          return;
        }
      } catch (e) {
        if (cancelled) return;
        const status = e instanceof ApiError ? e.status : 0;
        setError({ status, message: e instanceof Error ? e.message : "Unknown error" });
        if (status === 404) return;
      }
      timer = setTimeout(poll, POLL_MS);
    }

    poll();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [id]);

  if (error?.status === 404) {
    return (
      <Alert variant="destructive">
        <AlertTriangleIcon />
        <AlertTitle>Run not found</AlertTitle>
        <AlertDescription>
          There is no run with ID <code className="font-mono">{id}</code>.{" "}
          <Link href="/runs/new" className="underline">
            Start a new run
          </Link>
          .
        </AlertDescription>
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <Link
            href="/runs"
            className="text-xs font-medium tracking-wide text-muted-foreground uppercase hover:text-foreground"
          >
            ← All runs
          </Link>
          <h1 className="flex items-center gap-2 font-mono text-lg font-semibold tracking-tight">
            {id}
            <Button
              variant="ghost"
              size="icon-xs"
              aria-label="Copy run ID"
              onClick={() => {
                navigator.clipboard.writeText(id);
                toast.success("Run ID copied");
              }}
            >
              <CopyIcon />
            </Button>
          </h1>
          {run && (
            <p className="text-sm text-muted-foreground">
              Created {new Date(run.created_at).toLocaleString()}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2">
          {run ? <RunStateBadge state={run.state} /> : <Skeleton className="h-5 w-24" />}
          {run && (
            <DeleteRunButton
              runId={id}
              state={run.state}
              documentCount={run.progress.total}
              onDeleted={() => router.push("/runs")}
            />
          )}
          {results && (
            <a
              href={resultsUrl(id)}
              target="_blank"
              rel="noreferrer"
              className={buttonVariants({ variant: "outline", size: "sm" })}
            >
              <FileJsonIcon data-icon="inline-start" />
              Raw JSON
            </a>
          )}
        </div>
      </div>

      {error && error.status !== 404 && (
        <Alert>
          <AlertTriangleIcon />
          <AlertTitle>Connection problem</AlertTitle>
          <AlertDescription>{error.message} Retrying…</AlertDescription>
        </Alert>
      )}

      {!run ? <LoadingCard /> : !results ? <ProgressCard run={run} /> : <ResultsCards results={results} run={run} />}
    </div>
  );
}

function RunStateBadge({ state }: { state: RunState }) {
  const ready = FINAL_STATES.includes(state);
  return (
    <Badge variant={ready ? "default" : "secondary"}>
      {ready ? (
        <CheckCircle2Icon data-icon="inline-start" />
      ) : state === "processing" ? (
        <Loader2Icon data-icon="inline-start" className="animate-spin" />
      ) : (
        <CircleDashedIcon data-icon="inline-start" />
      )}
      {RUN_STATE_LABEL[state]}
    </Badge>
  );
}

function DocumentStateBadge({ state }: { state: DocumentState }) {
  switch (state) {
    case "done":
      return <Badge variant="outline">Done</Badge>;
    case "failed":
      return <Badge variant="destructive">Failed</Badge>;
    case "processing":
      return (
        <Badge variant="secondary">
          <Loader2Icon data-icon="inline-start" className="animate-spin" />
          Extracting
        </Badge>
      );
    default:
      return <Badge variant="secondary">Waiting</Badge>;
  }
}

function LoadingCard() {
  return (
    <Card>
      <CardContent className="space-y-3">
        <Skeleton className="h-4 w-1/3" />
        <Skeleton className="h-2 w-full" />
        <Skeleton className="h-10 w-full" />
      </CardContent>
    </Card>
  );
}

function ProgressCard({ run }: { run: Run }) {
  const { completed, total } = run.progress;
  const percent = total ? Math.round((completed / total) * 100) : 0;
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          {run.state === "pending" ? "Waiting to start" : "Extracting fields"}
        </CardTitle>
        <CardDescription>
          Documents are processed one at a time. You can leave this page and come back; results are
          saved.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="space-y-2">
          <div className="flex justify-between text-sm">
            <span className="text-muted-foreground">Documents</span>
            <span className="font-medium tabular-nums">
              {completed} / {total}
            </span>
          </div>
          <Progress value={run.state === "pending" ? 0 : Math.max(percent, 5)} />
        </div>
        <ul className="divide-y rounded-lg border">
          {run.documents.map((d) => (
            <li key={d.id} className="flex items-center justify-between gap-3 px-4 py-3">
              <div className="flex min-w-0 items-center gap-3">
                <FileTextIcon className="size-4 shrink-0 text-muted-foreground" />
                <span className="truncate text-sm">{d.filename}</span>
                <span className="shrink-0 text-xs text-muted-foreground">
                  {d.page_count} page{d.page_count === 1 ? "" : "s"}
                </span>
              </div>
              <DocumentStateBadge state={d.state} />
            </li>
          ))}
        </ul>
        <div className="flex flex-wrap gap-1.5">
          {run.fields.map((f) => (
            <Badge key={f.name} variant="outline" className="font-mono">
              {f.name}
            </Badge>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function ResultsCards({ results, run }: { results: RunResults; run: Run }) {
  const definitions = Object.fromEntries(run.fields.map((f) => [f.name, f]));
  return (
    <div className="space-y-6">
      {results.documents.map((doc) => (
        <Card key={doc.id}>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileTextIcon className="size-4 text-muted-foreground" />
              {doc.filename}
            </CardTitle>
            <CardDescription>
              {doc.values ? <StatusSummary values={doc.values} /> : "Extraction failed for this document"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {doc.state === "failed" || !doc.values ? (
              <Alert variant="destructive">
                <AlertTriangleIcon />
                <AlertTitle>Extraction failed</AlertTitle>
                <AlertDescription>{doc.error ?? "Unknown error"}</AlertDescription>
              </Alert>
            ) : (
              <div className="overflow-x-auto rounded-lg border">
                <Table>
                  <TableHeader className="bg-muted/50">
                    <TableRow>
                      <TableHead className="w-[26%]">Field</TableHead>
                      <TableHead className="w-[26%]">Value</TableHead>
                      <TableHead className="w-36">Status</TableHead>
                      <TableHead className="w-14 text-right">Page</TableHead>
                      <TableHead>Source text</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {results.fields.map((name) => {
                      const v = doc.values![name];
                      const definition = definitions[name];
                      return (
                        <TableRow key={name} className={cn(v.status === "invalid" && "bg-red-50/40 dark:bg-red-500/5")}>
                          <TableCell className="align-top whitespace-normal">
                            <div className="flex items-center gap-1.5">
                              <span className="font-mono text-sm font-medium">{name}</span>
                              {definition?.required && (
                                <span className="text-xs text-muted-foreground" title="Required">
                                  *
                                </span>
                              )}
                            </div>
                            <div className="text-xs text-muted-foreground">
                              {definition ? FIELD_TYPE_LABEL[definition.type] : ""}
                              {definition?.description ? ` · ${definition.description}` : ""}
                            </div>
                          </TableCell>
                          <TableCell className="align-top whitespace-normal">
                            <ValueCell value={v} />
                          </TableCell>
                          <TableCell className="align-top whitespace-normal">
                            <div className="flex flex-wrap items-center gap-1">
                              <StatusBadge status={v.status} required={definition?.required} />
                              {v.retried && <RetriedMark verified={v.status === "verified"} />}
                            </div>
                            {v.status_detail && (
                              <p className="mt-1 text-xs text-muted-foreground">{v.status_detail}</p>
                            )}
                          </TableCell>
                          <TableCell className="text-right align-top tabular-nums">
                            {v.page ?? "—"}
                            {v.original_page !== v.page && v.page !== null && (
                              <div
                                className="text-xs text-muted-foreground"
                                title="The page the model reported"
                              >
                                model: {v.original_page ?? "—"}
                              </div>
                            )}
                          </TableCell>
                          <TableCell className="align-top whitespace-normal">
                            {v.source_text ? (
                              <blockquote className="border-l-2 pl-2 font-mono text-xs text-muted-foreground">
                                {v.source_text}
                              </blockquote>
                            ) : (
                              <span className="text-muted-foreground">—</span>
                            )}
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>
      ))}
      <p className="text-xs text-muted-foreground">
        Statuses are computed by code, not by the model: a value is verified only when its
        source text is in the PDF and the value is in its source text. Editing and export
        arrive in the next releases.
      </p>
    </div>
  );
}

function RetriedMark({ verified }: { verified: boolean }) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <span className="inline-flex items-center gap-0.5 text-xs text-muted-foreground" />
        }
      >
        <RotateCcwIcon className="size-3" />
        Retried
      </TooltipTrigger>
      <TooltipContent>
        {verified
          ? "The first answer wasn't verified; the retry fixed it."
          : "The first answer wasn't verified, so it was asked for once more, with the reason."}
      </TooltipContent>
    </Tooltip>
  );
}

function StatusSummary({ values }: { values: Record<string, ExtractedValue> }) {
  const counts = new Map<FieldStatus, number>();
  for (const v of Object.values(values)) counts.set(v.status, (counts.get(v.status) ?? 0) + 1);
  return (
    <span>
      {STATUS_ORDER.filter((s) => counts.get(s))
        .map((s) => `${counts.get(s)} ${statusLabel(s).toLowerCase()}`)
        .join(" · ")}
    </span>
  );
}

function formatValue(value: NormalizedValue): string {
  if (value === null) return "";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return value.join(", ");
  return String(value);
}

function ValueCell({ value: v }: { value: ExtractedValue }) {
  const original = Array.isArray(v.original_value)
    ? v.original_value.join(", ")
    : v.original_value;
  const shown = formatValue(v.value);
  return (
    <div className="space-y-1">
      {v.value === null ? (
        v.status === "invalid" ? (
          <span className="text-muted-foreground italic">Could not be read</span>
        ) : (
          <span className="text-muted-foreground italic">Not found</span>
        )
      ) : Array.isArray(v.value) ? (
        <div className="flex flex-wrap gap-1">
          {v.value.map((item, i) => (
            <Badge key={i} variant="secondary" className="font-normal">
              {item}
            </Badge>
          ))}
        </div>
      ) : (
        <span
          className={cn(
            "font-medium",
            (typeof v.value === "number" || /^-?\d/.test(String(v.value))) && "font-mono tabular-nums",
          )}
        >
          {shown}
        </span>
      )}
      {original && original.trim() !== shown && (
        <p className="text-xs text-muted-foreground">
          As printed: <span className="font-mono">{original}</span>
        </p>
      )}
    </div>
  );
}
