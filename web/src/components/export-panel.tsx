import { DownloadIcon, FileArchiveIcon, FileJsonIcon, ShieldCheckIcon } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { exportUrl, type ExportFormat } from "@/lib/api";

const FORMATS: {
  format: ExportFormat;
  label: string;
  file: string;
  description: string;
  Icon: typeof FileJsonIcon;
}[] = [
  {
    format: "csv",
    label: "CSV",
    file: ".zip",
    description: "For spreadsheets. main.csv (one row per PDF) + lineage.csv + manifest.",
    Icon: FileArchiveIcon,
  },
  {
    format: "parquet",
    label: "Parquet",
    file: ".zip",
    description: "For DuckDB and warehouses. Typed columns: decimal money, real dates.",
    Icon: FileArchiveIcon,
  },
  {
    format: "json",
    label: "JSON",
    file: ".json",
    description: "For code. Every value with its status, page, source text, and flags.",
    Icon: FileJsonIcon,
  },
];

export function ExportPanel({
  runId,
  confirmedAt,
  includedCount,
  excluded,
}: {
  runId: string;
  confirmedAt: string | null;
  includedCount: number;
  excluded: string[];
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <ShieldCheckIcon className="size-4" />
          Confirmed — ready to export
        </CardTitle>
        <CardDescription>
          {confirmedAt && `Confirmed ${new Date(confirmedAt).toLocaleString()}. `}
          Results are frozen. Exports contain only the {includedCount} included field
          {includedCount === 1 ? "" : "s"}
          {excluded.length > 0 && ` (not ${excluded.join(", ")})`}; flagged values you kept are
          exported with their status in the lineage file.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3 sm:grid-cols-3">
        {FORMATS.map(({ format, label, file, description, Icon }) => (
          <a
            key={format}
            href={exportUrl(runId, format)}
            download
            className="group flex flex-col gap-2 rounded-lg border p-3 transition-colors hover:bg-muted/50"
          >
            <span className="flex items-center justify-between">
              <span className="flex items-center gap-2 font-medium">
                <Icon className="size-4 text-muted-foreground" />
                {label}
                <span className="text-xs font-normal text-muted-foreground">{file}</span>
              </span>
              <span className={buttonVariants({ variant: "outline", size: "icon-sm" })}>
                <DownloadIcon />
              </span>
            </span>
            <span className="text-xs text-muted-foreground">{description}</span>
          </a>
        ))}
      </CardContent>
    </Card>
  );
}
