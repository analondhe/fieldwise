import { Suspense } from "react";
import type { Metadata } from "next";
import { RunView } from "@/components/run-view";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = { title: "Run" };

export default function RunPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-4">
          <Skeleton className="h-6 w-80" />
          <Skeleton className="h-48 w-full" />
        </div>
      }
    >
      <RunView />
    </Suspense>
  );
}
