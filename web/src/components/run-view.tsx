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
  ShieldCheckIcon,
} from "lucide-react";
import { toast } from "sonner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { DeleteRunButton } from "@/components/delete-run-button";
import { ReviewGrid } from "@/components/review-grid";
import {
  ApiError,
  getResults,
  getRun,
  resultsUrl,
  type DocumentState,
  type Run,
  type RunResults,
  type RunState,
} from "@/lib/api";
import { usageLine, usageTitle } from "@/lib/usage";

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
              {run.progress.completed > run.progress.failed && (
                <span title={usageTitle(run.usage)} className="tabular-nums">
                  {" · "}
                  {usageLine(run.usage)}
                </span>
              )}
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

      {!run ? <LoadingCard /> : !results ? <ProgressCard run={run} /> : <ReviewGrid run={run} results={results} onResults={setResults} onRun={setRun} />}
    </div>
  );
}

function RunStateBadge({ state }: { state: RunState }) {
  const ready = FINAL_STATES.includes(state);
  return (
    <Badge variant={ready ? "default" : "secondary"}>
      {state === "confirmed" ? (
        <ShieldCheckIcon data-icon="inline-start" />
      ) : ready ? (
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
              <div className="flex shrink-0 items-center gap-3">
                {d.state === "done" && (
                  <span
                    className="text-xs text-muted-foreground tabular-nums"
                    title={usageTitle(d.usage)}
                  >
                    {usageLine(d.usage)}
                  </span>
                )}
                <DocumentStateBadge state={d.state} />
              </div>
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
