"use client";

import { CriterionText } from "@/components/criterion-mark";
import { Photo } from "@/components/photo";
import { criterion, criterionCell, scorecardColumns } from "@/lib/criteria";
import { opens } from "@/details/use-details";
import { addressParts } from "@/lib/format";
import { MatchCell, PriceCell, SizeCell } from "./cells";
import type { ScorecardListProps } from "./scorecard-table";

/** The table for a phone: one block a home, so nothing scrolls sideways. */
export function ScorecardBlocks({ homes, onPick }: Pick<ScorecardListProps, "homes" | "onPick">) {
  const columns = scorecardColumns(homes);
  return (
    <div className="h-0 min-h-80 grow overflow-y-auto border-t px-4">
      {homes.map((home) => {
        const { street, locality } = addressParts(home);
        return (
          <article key={home.id} aria-label={`${home.rank}. ${street}`} className="grid gap-3 border-b py-4">
            <button
              type="button"
              {...opens(home.id)}
              onClick={() => onPick(home.id)}
              className="grid grid-cols-[1.75rem_5rem_minmax(0,1fr)] items-center gap-3 rounded-small text-left"
            >
              <span className="text-price font-extrabold">{home.rank}</span>
              <Photo home={home} compact className="h-15 rounded-control" />
              <span className="min-w-0">
                <span className="block leading-tight font-bold">{street}</span>{" "}
                <span className="block text-small text-soft">{locality}</span>
              </span>
            </button>
            <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
              <PriceCell home={home} />
              <MatchCell home={home} />
            </div>
            <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(9rem,100%),1fr))] gap-x-4 gap-y-2">
              {columns.map(({ id, name }) => (
                <div key={id}>
                  <dt className="text-small text-soft">{name}</dt>
                  <dd>
                    <CriterionText cell={criterionCell(criterion(home, id))} />
                  </dd>
                </div>
              ))}
              <div>
                <dt className="text-small text-soft">Size</dt>
                <dd>
                  <SizeCell home={home} />
                </dd>
              </div>
            </dl>
          </article>
        );
      })}
    </div>
  );
}
