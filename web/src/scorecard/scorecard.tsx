"use client";

import { useIsLaptop } from "@/lib/use-is-laptop";
import { HomeMap } from "@/map/home-map";
import { ScorecardBlocks } from "./scorecard-blocks";
import { type ScorecardListProps, ScorecardTable } from "./scorecard-table";

/** Every home against everything that was asked for, with the map alongside. */
export function Scorecard({
  map,
  bar,
  ...list
}: ScorecardListProps & {
  map: Omit<React.ComponentProps<typeof HomeMap>, "homes" | "listingType" | "selectedId" | "inset" | "className">;
  bar: React.ReactNode;
}) {
  const laptop = useIsLaptop();
  return (
    <div className="flex min-h-0 flex-1 gap-4">
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="px-4 laptop:px-0">{bar}</div>
        {laptop ? <ScorecardTable {...list} /> : <ScorecardBlocks {...list} />}
      </div>
      {laptop && (
        <HomeMap
          {...map}
          homes={list.homes}
          listingType={list.listingType}
          selectedId={list.selectedId}
          className="w-70 shrink-0 rounded-panel border wide:w-[350px]"
        />
      )}
    </div>
  );
}
