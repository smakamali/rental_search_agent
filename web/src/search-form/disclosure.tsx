"use client";

import { cn } from "@/lib/cn";
import { ChevronDownIcon } from "lucide-react";
import { useId, useState } from "react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

/** A button that shows more of the form: over the page on a laptop, in place on a phone. */
export function Disclosure({
  label,
  summary,
  inline,
  className,
  children,
  ...button
}: {
  label: string;
  summary?: string;
  inline: boolean;
  className?: string;
  children: React.ReactNode;
} & Pick<React.ComponentProps<"button">, "ref">) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const face = (
    <>
      <span className="min-w-0 truncate">
        <span className={cn(summary && "text-soft")}>{label}</span> {summary && <span className="font-medium">{summary}</span>}
      </span>
      <ChevronDownIcon className={cn("size-4 shrink-0", inline && open && "rotate-180")} aria-hidden />
    </>
  );
  const look = "flex min-h-11 items-center justify-between gap-2 rounded-control border border-control bg-white px-3 text-left hover:bg-hover";
  if (inline) {
    return (
      <div>
        <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)} className={cn(look, "w-full")} {...button}>
          {face}
        </button>
        <div id={id} hidden={!open} className="pt-4 pb-2">
          {open && children}
        </div>
      </div>
    );
  }
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger className={look} {...button}>
        {face}
      </PopoverTrigger>
      <PopoverContent aria-label={label} className={className}>
        {children}
      </PopoverContent>
    </Popover>
  );
}
