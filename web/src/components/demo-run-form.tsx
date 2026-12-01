"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ExternalLinkIcon, FileTextIcon, Loader2Icon, PlayIcon } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { ApiError, createDemoRun, demoSamplePdfUrl, type DemoSample } from "@/lib/api";
import { FIELD_TYPE_LABEL } from "@/lib/field-types";
import { cn } from "@/lib/utils";

/** Demo mode's "new run": pick a sample PDF and which of its recorded fields to extract. */
export function DemoRunForm({ samples }: { samples: DemoSample[] }) {
  const router = useRouter();
  const [sampleId, setSampleId] = useState(samples[0]?.id ?? "");
  const sample = samples.find((s) => s.id === sampleId);
  const [excluded, setExcluded] = useState<Set<string>>(new Set());
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const chosen = sample ? sample.fields.filter((f) => !excluded.has(f.name)) : [];

  function pick(id: string) {
    setSampleId(id);
    setExcluded(new Set());
    setError(null);
  }

  function toggle(name: string, include: boolean) {
    setExcluded((current) => {
      const next = new Set(current);
      if (include) next.delete(name);
      else next.add(name);
      return next;
    });
  }

  async function submit() {
    if (!sample || chosen.length === 0) return;
    setSubmitting(true);
    setError(null);
    try {
      const run = await createDemoRun(sample.id, chosen.map((f) => f.name));
      router.push(`/runs/${run.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.body.message : "The demo run couldn't be started.");
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>1. Pick a sample PDF</CardTitle>
          <CardDescription>
            Public-domain or fictional documents. Each was extracted once by{" "}
            {sample?.model ?? "the model"}; that answer is replayed here.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div role="radiogroup" className="grid gap-3 sm:grid-cols-2">
            {samples.map((s) => {
              const selected = s.id === sampleId;
              return (
                <button
                  key={s.id}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  onClick={() => pick(s.id)}
                  className={cn(
                    "flex flex-col gap-1 rounded-lg border p-3 text-left transition-colors hover:bg-muted/50",
                    selected && "border-primary bg-primary/5 ring-1 ring-primary",
                  )}
                >
                  <span className="flex items-center gap-2 font-medium">
                    <FileTextIcon className="size-4 shrink-0 text-muted-foreground" />
                    {s.title}
                  </span>
                  <span className="text-sm text-muted-foreground">{s.description}</span>
                  <span className="text-xs text-muted-foreground">
                    {s.filename} · {s.page_count} page{s.page_count === 1 ? "" : "s"} ·{" "}
                    {s.fields.length} fields
                  </span>
                </button>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {sample && (
        <Card>
          <CardHeader>
            <CardTitle>2. Choose the fields</CardTitle>
            <CardDescription>
              These are the fields recorded for this sample. Untick any you don&apos;t need: the
              output filter drops them even though the recorded answer contains them.{" "}
              <a
                href={demoSamplePdfUrl(sample.id)}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 font-medium text-foreground underline underline-offset-2"
              >
                View the PDF <ExternalLinkIcon className="size-3" />
              </a>
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="divide-y rounded-lg border">
              {sample.fields.map((f) => {
                const id = `demo-field-${f.name}`;
                return (
                  <li key={f.name} className="flex items-start gap-3 px-3 py-2.5">
                    <Checkbox
                      id={id}
                      checked={!excluded.has(f.name)}
                      onCheckedChange={(checked) => toggle(f.name, checked === true)}
                      className="mt-0.5"
                    />
                    <label htmlFor={id} className="min-w-0 flex-1 cursor-pointer space-y-0.5">
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm font-medium">{f.name}</span>
                        <Badge variant="outline">{FIELD_TYPE_LABEL[f.type]}</Badge>
                        {f.required && <Badge variant="secondary">required</Badge>}
                      </span>
                      {f.description && (
                        <span className="block text-sm text-muted-foreground">{f.description}</span>
                      )}
                      {f.sub_fields && (
                        <span className="block text-xs text-muted-foreground">
                          Columns: {f.sub_fields.map((c) => c.name).join(", ")}
                        </span>
                      )}
                    </label>
                  </li>
                );
              })}
            </ul>
          </CardContent>
          <CardFooter className="flex flex-col items-stretch gap-3 sm:flex-row sm:items-center sm:justify-between">
            <span className="text-sm text-muted-foreground">
              {chosen.length} of {sample.fields.length} fields selected
            </span>
            <Button onClick={submit} disabled={submitting || chosen.length === 0}>
              {submitting ? (
                <Loader2Icon data-icon="inline-start" className="animate-spin" />
              ) : (
                <PlayIcon data-icon="inline-start" />
              )}
              Run recorded extraction
            </Button>
          </CardFooter>
        </Card>
      )}

      {error && (
        <Alert variant="destructive">
          <AlertTitle>Couldn&apos;t start the demo run</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
    </div>
  );
}
