"use client";

import { cn } from "@/lib/cn";
import type { useDetails } from "@/details/use-details";
import { useIsLaptop } from "@/lib/use-is-laptop";
import { HomeMap } from "@/map/home-map";
import { ScorecardBlocks } from "./scorecard-blocks";
import { type ScorecardListProps, ScorecardTable } from "./scorecard-table";

/** Every home against everything that was asked for, with the map alongside. */
export function Scorecard({
  map,
  bar,
  details,
  besideAssistant,
  ...list
}: Omit<ScorecardListProps, "onPick"> & {
  map: Omit<React.ComponentProps<typeof HomeMap>, "homes" | "listingType" | "selectedId" | "coveredLeft" | "className">;
  bar: React.ReactNode;
  details: ReturnType<typeof useDetails>;
  /** The assistant is open and takes the place of the map. */
  besideAssistant: boolean;
}) {
  const laptop = useIsLaptop();
  return (
    <div className="flex min-h-fit flex-1 gap-4">
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="px-4 laptop:px-0">{bar}</div>
        {laptop ? <ScorecardTable {...list} onPick={details.open} /> : <ScorecardBlocks {...list} onPick={details.open} />}
      </div>
      {laptop && (
        <HomeMap
          {...map}
          homes={list.homes}
          listingType={list.listingType}
          selectedId={list.selectedId}
          className={cn("w-70 shrink-0 rounded-panel border wide:w-[350px]", (details.openId !== null || besideAssistant) && "hidden")}
        />
      )}
    </div>
  );
}
