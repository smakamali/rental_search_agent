"use client";

import { DownloadIcon, EllipsisIcon } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { dateLabel } from "@/lib/format";

interface ResultsMenuProps {
  searchedAt: string | null;
  /** How many a new search would look in. */
  cities: number;
  running: boolean;
  onAgain: () => void;
  exportUrl: (format: "csv" | "xlsx") => string | null;
}

const FORMATS = [
  { format: "xlsx", name: "Excel" },
  { format: "csv", name: "CSV" },
] as const;

/** What can be done with the homes as a whole. */
export function ResultsMenu({ searchedAt, cities, running, onAgain, exportUrl }: ResultsMenuProps) {
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button look="plain" aria-label="Update or download" className="w-11 shrink-0 px-0">
          <EllipsisIcon aria-hidden />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" aria-label="Update or download" className="grid w-80 max-w-[calc(100vw-1.5rem)] gap-4">
        <div className="grid justify-items-start gap-2">
          {searchedAt && <p>Homes found {dateLabel(searchedAt)}</p>}
          <Button
            look="plain"
            disabled={running}
            onClick={() => {
              setOpen(false);
              onAgain();
            }}
          >
            Search again
          </Button>
          <p className="text-small text-soft">Gets the newest listings. Uses {cities} of today&apos;s city searches.</p>
        </div>
        {exportUrl("csv") && (
          <div className="border-t pt-4">
            <p>Download these homes</p>
            <div className="mt-2 flex gap-2">
              {FORMATS.map(({ format, name }) => (
                <Button key={format} asChild look="plain">
                  <a href={exportUrl(format)!} download>
                    <DownloadIcon aria-hidden />
                    {name}
                  </a>
                </Button>
              ))}
            </div>
          </div>
        )}
      </PopoverContent>
    </Popover>
  );
}
