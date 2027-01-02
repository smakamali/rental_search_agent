"use client";

import type { Home, ListingType } from "@/api/types";
import { Select } from "@/components/ui/select";
import { countLabel, priceWord } from "@/lib/format";
import { commuteMinutes, type SortKey } from "@/lib/sort";

export function ResultsBar({
  homes,
  listingType,
  sort,
  onSort,
  stacked = false,
  children,
}: {
  homes: Home[];
  listingType: ListingType;
  sort: SortKey;
  onSort: (sort: SortKey) => void;
  stacked?: boolean;
  /** Beside the order, for the homes as a whole. */
  children?: React.ReactNode;
}) {
  const options: { value: SortKey; label: string }[] = [
    { value: "match", label: "Best match" },
    { value: "price", label: `Lowest ${priceWord(listingType).toLowerCase()}` },
  ];
  if (homes.some((home) => commuteMinutes(home) !== null)) options.push({ value: "commute", label: "Shortest trip" });
  return (
    <div className={stacked ? "flex items-center justify-between gap-3 laptop:flex-col laptop:items-start laptop:justify-center" : "flex items-center justify-between gap-3"}>
      <h1 className="text-lead laptop:text-price">{countLabel(homes.length, listingType)}</h1>
      <div className="flex gap-2">
        {homes.length > 1 && <Select label="Sort by" value={options.some((o) => o.value === sort) ? sort : "match"} onChange={onSort} options={options} />}
        {children}
      </div>
    </div>
  );
}
