"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { DemoRunForm } from "@/components/demo-run-form";
import { NewRunForm } from "@/components/new-run-form";
import { useDemo } from "@/lib/demo";

/** The upload form, or the sample picker when the API is in demo mode (ADR 0025). */
export function NewRun() {
  const demo = useDemo();
  if (demo === null) return <Skeleton className="h-64 w-full" />;
  return demo.enabled ? <DemoRunForm samples={demo.samples} /> : <NewRunForm />;
}
