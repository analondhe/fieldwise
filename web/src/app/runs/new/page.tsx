import type { Metadata } from "next";
import { NewRun } from "@/components/new-run";

export const metadata: Metadata = { title: "New run" };

export default function NewRunPage() {
  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">New extraction run</h1>
        <p className="text-sm text-muted-foreground">
          Choose a PDF and the fields you need. Fieldwise extracts only those fields, with the page
          and source text for every value.
        </p>
      </div>
      <NewRun />
    </div>
  );
}
