"use client";

import { createColumnHelper, tableFeatures, useTable } from "@tanstack/react-table";
import { cn } from "@/lib/cn";
import { useEffect, useMemo, useRef } from "react";
import type { Home, ListingType } from "@/api/types";
import { CriterionText } from "@/components/criterion-mark";
import { Photo } from "@/components/photo";
import { criterion, criterionCell, scorecardColumns } from "@/lib/criteria";
import { opens } from "@/details/use-details";
import { addressParts, priceWord } from "@/lib/format";
import { scrollToShow } from "@/lib/scroll-to";
import { MatchCell, PriceCell, SizeCell } from "./cells";

const features = tableFeatures({});
const helper = createColumnHelper<typeof features, Home>();

export interface ScorecardListProps {
  /** In the order they are sorted. */
  homes: Home[];
  listingType: ListingType;
  selectedId: string | null;
  onPick: (id: string) => void;
  onHover: (id: string | null) => void;
}

function useColumns(homes: Home[], listingType: ListingType, onPick: (id: string) => void) {
  return useMemo(
    () =>
      helper.columns([
        helper.display({
          id: "home",
          header: "Home",
          cell: ({ row: { original: home } }) => {
            const { street, locality } = addressParts(home);
            return (
              <button
                type="button"
                {...opens(home.id)}
                onClick={(event) => {
                  event.stopPropagation(); // the row does the same
                  onPick(home.id);
                }}
                className="grid w-full grid-cols-[1.5rem_3.5rem_minmax(0,1fr)] items-center gap-2 rounded-small text-left"
              >
                <span className="text-lead font-extrabold">{home.rank}</span>
                <Photo home={home} compact className="h-12 rounded-control" />
                <span className="min-w-0">
                  <span className="block leading-tight font-bold">{street}</span>{" "}
                  <span className="block truncate text-small font-normal text-soft">{locality.replace(/, [^,]+$/, "")}</span>
                </span>
              </button>
            );
          },
        }),
        helper.display({ id: "match", header: "Match", cell: ({ row }) => <MatchCell home={row.original} /> }),
        helper.display({ id: "price", header: priceWord(listingType), cell: ({ row }) => <PriceCell home={row.original} /> }),
        ...scorecardColumns(homes).map(({ id, name }) =>
          helper.display({
            id,
            header: name,
            cell: ({ row }) => <CriterionText cell={criterionCell(criterion(row.original, id))} className="text-small whitespace-nowrap" />,
          }),
        ),
        helper.display({ id: "size", header: "Size", cell: ({ row }) => <SizeCell home={row.original} /> }),
      ]),
    [homes, listingType, onPick],
  );
}

export function ScorecardTable({ homes, listingType, selectedId, onPick, onHover }: ScorecardListProps) {
  const columns = useColumns(homes, listingType, onPick);
  const table = useTable({ features, columns, data: homes, getRowId: (home) => home.id });

  // A home picked on the map may be far down the table.
  const body = useRef<HTMLTableSectionElement>(null);
  useEffect(() => {
    scrollToShow(body.current?.querySelector("[aria-current=true]"));
  }, [selectedId]);

  return (
    <div role="region" aria-label="Homes compared" tabIndex={0} className="scroll-quiet h-0 min-h-80 grow scroll-pt-14 scroll-pb-4 overflow-auto rounded-small">
      <table className="w-full border-separate border-spacing-0 text-left">
        <thead>
          {table.getHeaderGroups().map((group) => (
            <tr key={group.id}>
              {group.headers.map((header, i) => (
                <th
                  key={header.id}
                  scope="col"
                  className={cn(
                    "sticky top-0 z-10 max-w-28 border-b border-control bg-white px-1.5 py-2 align-bottom text-small font-semibold text-soft",
                    i === 0 && "left-0 z-20 pl-2",
                  )}
                >
                  <table.FlexRender header={header} />
                </th>
              ))}
            </tr>
          ))}
        </thead>
        <tbody ref={body}>
          {table.getRowModel().rows.map((row) => (
            <tr
              key={row.id}
              aria-current={row.id === selectedId || undefined}
              className="group scroll-mt-14 cursor-pointer"
              onClick={() => onPick(row.id)}
              onMouseEnter={() => onHover(row.id)}
              onMouseLeave={() => onHover(null)}
              onFocus={() => onHover(row.id)}
              onBlur={() => onHover(null)}
            >
              {row.getAllCells().map((cell, i) => {
                const Cell = i === 0 ? "th" : "td";
                return (
                  <Cell
                    key={cell.id}
                    scope={i === 0 ? "row" : undefined}
                    className={cn(
                      "border-b bg-white px-1.5 py-2 group-hover:bg-hover group-aria-[current=true]:bg-hover",
                      i === 0 &&
                        "sticky left-0 z-[5] w-64 min-w-56 pl-2 group-aria-[current=true]:shadow-[inset_3px_0_0_var(--color-accent)]",
                    )}
                  >
                    <table.FlexRender cell={cell} />
                  </Cell>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
