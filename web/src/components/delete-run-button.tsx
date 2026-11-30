"use client";

import { useState } from "react";
import { Loader2Icon, Trash2Icon } from "lucide-react";
import { toast } from "sonner";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { ApiError, deleteRun, type RunState } from "@/lib/api";

interface DeleteRunButtonProps {
  runId: string;
  state: RunState;
  documentCount: number;
  onDeleted: () => void;
  /** Icon-only, for table rows. */
  compact?: boolean;
}

export function DeleteRunButton({
  runId,
  state,
  documentCount,
  onDeleted,
  compact,
}: DeleteRunButtonProps) {
  const [open, setOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const processing = state === "processing";

  async function confirm() {
    setDeleting(true);
    try {
      await deleteRun(runId);
      toast.success("Run deleted, with its uploaded PDFs");
      setOpen(false);
      onDeleted();
    } catch (error) {
      toast.error(error instanceof ApiError ? error.body.message : "The run could not be deleted.");
    } finally {
      setDeleting(false);
    }
  }

  return (
    <>
      <Button
        type="button"
        variant={compact ? "ghost" : "outline"}
        size={compact ? "icon-sm" : "sm"}
        aria-label={compact ? `Delete run ${runId}` : undefined}
        title={processing ? "Wait until processing finishes to delete" : "Delete run"}
        disabled={processing}
        onClick={() => setOpen(true)}
      >
        <Trash2Icon data-icon={compact ? undefined : "inline-start"} />
        {!compact && "Delete"}
      </Button>
      <AlertDialog open={open} onOpenChange={setOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this run?</AlertDialogTitle>
            <AlertDialogDescription>
              This permanently removes the run, its results, and the {documentCount} uploaded PDF
              {documentCount === 1 ? "" : "s"}. It can&apos;t be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deleting}>Cancel</AlertDialogCancel>
            <Button variant="destructive" onClick={confirm} disabled={deleting}>
              {deleting && <Loader2Icon data-icon="inline-start" className="animate-spin" />}
              Delete run
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
