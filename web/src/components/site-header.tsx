import Link from "next/link";
import { FileSearchIcon, ListIcon, PlusIcon } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-10 border-b bg-background/90 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-5xl items-center justify-between px-4 sm:px-6">
        <Link href="/runs" className="flex items-center gap-2 font-semibold tracking-tight">
          <span className="flex size-7 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <FileSearchIcon className="size-4" />
          </span>
          Fieldwise
        </Link>
        <nav className="flex items-center gap-2">
          <Link href="/runs" className={buttonVariants({ variant: "ghost", size: "sm" })}>
            <ListIcon data-icon="inline-start" />
            Runs
          </Link>
          <Link href="/runs/new" className={buttonVariants({ size: "sm" })}>
            <PlusIcon data-icon="inline-start" />
            New run
          </Link>
        </nav>
      </div>
    </header>
  );
}
