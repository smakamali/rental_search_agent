"use client";

import type { Home, ListingType } from "@/api/types";
import { useIsLaptop } from "@/lib/use-is-laptop";
import { HomeMap } from "@/map/home-map";
import { PhotoStrip } from "./photo-strip";
import { CARD_WIDTH, SelectedCard } from "./selected-card";

/** The map is the page: the selected home sits in its corner and the photos run beneath it. */
export function MapView({
  homes,
  listingType,
  map,
  bar,
  selectedId,
  onPick,
  onHover,
}: {
  /** In the order they are sorted. */
  homes: Home[];
  listingType: ListingType;
  map: Omit<React.ComponentProps<typeof HomeMap>, "homes" | "listingType" | "selectedId" | "inset" | "className">;
  bar: React.ReactNode;
  selectedId: string | null;
  onPick: (id: string) => void;
  onHover: (id: string | null) => void;
}) {
  const laptop = useIsLaptop();
  const selected = homes.find((home) => home.id === selectedId);
  return (
    <div className="flex min-h-0 flex-1 flex-col laptop:gap-3">
      <div className="relative min-h-0 flex-1">
        <HomeMap
          {...map}
          homes={homes}
          listingType={listingType}
          selectedId={selectedId}
          inset={laptop && selected ? CARD_WIDTH : 0}
          className="h-full border-y laptop:rounded-panel laptop:border"
        />
        {selected && <SelectedCard home={selected} />}
      </div>
      <div className="grid shrink-0 gap-1 pt-2 laptop:grid-cols-[170px_minmax(0,1fr)] laptop:gap-4 laptop:pt-0">
        <div className="px-4 laptop:grid laptop:px-0">{bar}</div>
        <PhotoStrip homes={homes} selectedId={selectedId} onPick={onPick} onHover={onHover} />
      </div>
    </div>
  );
}
