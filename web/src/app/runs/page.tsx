import type { Metadata } from "next";
import Link from "next/link";
import { PlusIcon } from "lucide-react";
import { RunsList } from "@/components/runs-list";
import { buttonVariants } from "@/components/ui/button";

export const metadata: Metadata = { title: "Runs" };

export default function RunsPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">Runs</h1>
          <p className="text-sm text-muted-foreground">
            Each run is a batch of PDFs extracted with one set of fields.
          </p>
        </div>
        <Link href="/runs/new" className={buttonVariants()}>
          <PlusIcon data-icon="inline-start" />
          New run
        </Link>
      </div>
      <RunsList />
    </div>
  );
}
