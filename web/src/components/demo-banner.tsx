"use client";

import { PlayCircleIcon } from "lucide-react";
import { useDemo } from "@/lib/demo";

const REPO_URL = "https://github.com/analondhe/fieldwise";

/** Shown on every page in demo mode, so a viewer never mistakes a replay for a live run. */
export function DemoBanner() {
  const demo = useDemo();
  if (!demo?.enabled) return null;
  return (
    <div className="border-b border-amber-300/60 bg-amber-50 text-amber-950 dark:border-amber-500/30 dark:bg-amber-950/40 dark:text-amber-100">
      <div className="mx-auto flex max-w-5xl items-start gap-2 px-4 py-2 text-sm sm:px-6">
        <PlayCircleIcon className="mt-0.5 size-4 shrink-0" />
        <p>
          <span className="font-semibold">Demo: recorded runs.</span> The model&apos;s answers were
          recorded from a real run on sample PDFs; the checks, review, and exports run live. Uploads
          are off and no model is called.{" "}
          <a href={REPO_URL} className="font-medium underline underline-offset-2">
            Run Fieldwise yourself
          </a>{" "}
          to use your own PDFs.
        </p>
      </div>
    </div>
  );
}
