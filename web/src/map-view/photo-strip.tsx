"use client";

import { useEffect, useRef } from "react";
import type { Home } from "@/api/types";
import { Photo } from "@/components/photo";
import { opens } from "@/details/use-details";
import { addressParts, formatPinPrice } from "@/lib/format";
import { scrollToShow } from "@/lib/scroll-to";
import { useIsLaptop } from "@/lib/use-is-laptop";

export function PhotoStrip({
  homes,
  selectedId,
  onPick,
  onHover,
}: {
  homes: Home[];
  selectedId: string | null;
  onPick: (id: string) => void;
  onHover: (id: string | null) => void;
}) {
  const laptop = useIsLaptop();
  const list = useRef<HTMLUListElement>(null);
  useEffect(() => {
    // A phone strip snaps to the start of a home, so "nearest" could leave the chosen one cut off.
    scrollToShow(list.current?.querySelector("[aria-pressed=true]"), laptop ? "nearest" : "start");
  }, [selectedId, laptop]);

  return (
    <ul
      ref={list}
      role="list"
      aria-label="Homes"
      className="scroll-quiet flex min-w-0 snap-x scroll-px-4 gap-3 overflow-x-auto px-4 pt-1.5 pb-2 laptop:snap-none laptop:scroll-px-1.5 laptop:px-1.5"
    >
      {homes.map((home) => {
        const selected = home.id === selectedId;
        return (
          <li key={home.id} className="shrink-0 snap-start">
            <button
              type="button"
              aria-pressed={selected}
              {...(laptop ? {} : opens(home.id))}
              onClick={() => onPick(home.id)}
              onMouseEnter={() => onHover(home.id)}
              onMouseLeave={() => onHover(null)}
              onFocus={() => onHover(home.id)}
              onBlur={() => onHover(null)}
              className="group grid w-60 grid-cols-[104px_1fr] items-center gap-3 rounded-photo text-left laptop:block laptop:w-40"
            >
              <Photo
                home={home}
                className="h-22 w-full group-hover:brightness-96 group-aria-pressed:ring-3 group-aria-pressed:ring-accent group-aria-pressed:ring-offset-2"
              />
              <span className="block min-w-0 laptop:mt-2">
                <span className="block leading-snug font-bold">
                  {home.rank}. {formatPinPrice(home.price, home.listing_type)}
                </span>{" "}
                <span className="block text-small text-soft">{home.match_pct === null ? "No score" : `${home.match_pct}% match`}</span>{" "}
                <span className="block truncate text-small text-soft">{addressParts(home).street}</span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
