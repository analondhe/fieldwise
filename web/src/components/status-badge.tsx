import { CheckCircle2Icon, CircleDashedIcon, CircleHelpIcon, XCircleIcon } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { FieldStatus } from "@/lib/api";
import { cn } from "@/lib/utils";

const STATUS: Record<
  FieldStatus,
  { label: string; help: string; className: string; Icon: typeof CheckCircle2Icon }
> = {
  verified: {
    label: "Verified",
    help: "Valid, and its source text was found in the document.",
    className: "bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-500/10 dark:text-emerald-400",
    Icon: CheckCircle2Icon,
  },
  unverified: {
    label: "Unverified",
    help: "Valid for its type and constraints, but not confirmed against the document's text.",
    className: "bg-amber-50 text-amber-800 ring-amber-600/20 dark:bg-amber-500/10 dark:text-amber-400",
    Icon: CircleHelpIcon,
  },
  invalid: {
    label: "Invalid",
    help: "Could not be read as its type, or fails a constraint.",
    className: "bg-red-50 text-red-700 ring-red-600/20 dark:bg-red-500/10 dark:text-red-400",
    Icon: XCircleIcon,
  },
  missing: {
    label: "Missing",
    help: "No value was found in the document.",
    className: "bg-muted text-muted-foreground ring-foreground/10",
    Icon: CircleDashedIcon,
  },
};

export const STATUS_ORDER: FieldStatus[] = ["verified", "unverified", "invalid", "missing"];

export function statusLabel(status: FieldStatus): string {
  return STATUS[status].label;
}

export function StatusBadge({ status, required }: { status: FieldStatus; required?: boolean }) {
  const { label, help, className, Icon } = STATUS[status];
  const requiredMissing = status === "missing" && required;
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <Badge
            variant="outline"
            className={cn(
              "border-transparent ring-1 ring-inset",
              className,
              requiredMissing && "bg-red-50 text-red-700 ring-red-600/30 dark:bg-red-500/10 dark:text-red-400",
            )}
          />
        }
      >
        <Icon data-icon="inline-start" />
        {requiredMissing ? "Missing · required" : label}
      </TooltipTrigger>
      <TooltipContent>{help}</TooltipContent>
    </Tooltip>
  );
}
