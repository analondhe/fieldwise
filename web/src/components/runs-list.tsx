"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangleIcon,
  CheckCircle2Icon,
  CircleDashedIcon,
  FilesIcon,
  Loader2Icon,
  PlusIcon,
} from "lucide-react";
import { DeleteRunButton } from "@/components/delete-run-button";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { listRuns, type RunState, type RunSummary } from "@/lib/api";
import { formatCost } from "@/lib/usage";

const ACTIVE: RunState[] = ["pending", "processing"];

export function RunsList() {
  const router = useRouter();
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [refreshKey, setRefreshKey] = useState(0);
  const refresh = useCallback(() => setRefreshKey((k) => k + 1), []);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const fetchRuns = () =>
      listRuns()
        .then((latest) => {
          if (cancelled) return;
          setRuns(latest);
          setError(null);
          if (latest.some((r) => ACTIVE.includes(r.state))) timer = setTimeout(fetchRuns, 2000);
        })
        .catch((e: unknown) => {
          if (!cancelled) setError(e instanceof Error ? e.message : "Could not load runs.");
        });
    fetchRuns();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [refreshKey]);

  if (error && !runs) {
    return (
      <Alert variant="destructive">
        <AlertTriangleIcon />
        <AlertTitle>Couldn&apos;t load runs</AlertTitle>
        <AlertDescription>{error}</AlertDescription>
      </Alert>
    );
  }

  if (!runs) {
    return (
      <Card>
        <CardContent className="space-y-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-10 w-full" />
          ))}
        </CardContent>
      </Card>
    );
  }

  if (runs.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center gap-3 py-14 text-center">
          <span className="flex size-12 items-center justify-center rounded-full bg-muted">
            <FilesIcon className="size-5 text-muted-foreground" />
          </span>
          <div className="space-y-1">
            <p className="font-medium">No runs yet</p>
            <p className="text-sm text-muted-foreground">
              Upload up to 20 PDFs and choose the fields to extract.
            </p>
          </div>
          <Link href="/runs/new" className={buttonVariants()}>
            <PlusIcon data-icon="inline-start" />
            New run
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="py-0">
      <div className="overflow-x-auto">
        <Table>
          <TableHeader className="bg-muted/50">
            <TableRow>
              <TableHead className="pl-4">Documents</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="text-right">Progress</TableHead>
              <TableHead className="text-right">Fields</TableHead>
              <TableHead className="text-right">Cost</TableHead>
              <TableHead>Created</TableHead>
              <TableHead className="w-12 pr-4" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {runs.map((run) => {
              const { total, completed, failed } = run.progress;
              return (
                <TableRow
                  key={run.id}
                  className="cursor-pointer"
                  onClick={() => router.push(`/runs/${run.id}`)}
                >
                  <TableCell className="pl-4">
                    <Link
                      href={`/runs/${run.id}`}
                      className="font-medium hover:underline"
                      onClick={(e) => e.stopPropagation()}
                    >
                      {run.first_filename ?? "—"}
                    </Link>
                    {total > 1 && (
                      <span className="text-muted-foreground"> + {total - 1} more</span>
                    )}
                    <div className="font-mono text-xs text-muted-foreground">{run.id}</div>
                  </TableCell>
                  <TableCell>
                    <RunStatus state={run.state} />
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {completed} / {total}
                    {failed > 0 && <div className="text-xs text-destructive">{failed} failed</div>}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{run.field_count}</TableCell>
                  <TableCell
                    className="text-right tabular-nums text-muted-foreground"
                    title={run.cost_usd === null ? "No price known for this model" : undefined}
                  >
                    {completed > failed ? formatCost(run.cost_usd) : "—"}
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-muted-foreground">
                    {formatWhen(run.created_at)}
                  </TableCell>
                  <TableCell className="pr-4" onClick={(e) => e.stopPropagation()}>
                    <DeleteRunButton
                      compact
                      runId={run.id}
                      state={run.state}
                      documentCount={total}
                      onDeleted={refresh}
                    />
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
    </Card>
  );
}

function RunStatus({ state }: { state: RunState }) {
  switch (state) {
    case "pending":
      return (
        <Badge variant="secondary">
          <CircleDashedIcon data-icon="inline-start" />
          Queued
        </Badge>
      );
    case "processing":
      return (
        <Badge variant="secondary">
          <Loader2Icon data-icon="inline-start" className="animate-spin" />
          Processing
        </Badge>
      );
    case "ready_for_review":
      return (
        <Badge>
          <CheckCircle2Icon data-icon="inline-start" />
          Ready for review
        </Badge>
      );
    case "confirmed":
      return <Badge variant="outline">Confirmed</Badge>;
  }
}

function formatWhen(iso: string): string {
  const date = new Date(iso);
  const minutes = Math.round((Date.now() - date.getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 24 * 60) return `${Math.round(minutes / 60)} h ago`;
  return date.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}
