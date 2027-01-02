"use client";

import Link from "next/link";
import type { Home, ListingType } from "@/api/types";
import { Button } from "@/components/ui/button";
import { opens, type useDetails } from "@/details/use-details";
import { useIsLaptop } from "@/lib/use-is-laptop";
import { HomeMap, LOGO_ROOM } from "@/map/home-map";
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
  details,
}: {
  /** In the order they are sorted. */
  homes: Home[];
  listingType: ListingType;
  map: Omit<React.ComponentProps<typeof HomeMap>, "homes" | "listingType" | "selectedId" | "coveredLeft" | "className">;
  bar: React.ReactNode;
  selectedId: string | null;
  onPick: (id: string) => void;
  onHover: (id: string | null) => void;
  details: ReturnType<typeof useDetails>;
}) {
  const laptop = useIsLaptop();
  const selected = homes.find((home) => home.id === selectedId);
  return (
    <div className="flex min-h-fit flex-1 flex-col laptop:gap-3">
      <div className="relative min-h-60 flex-1 laptop:min-h-80">
        <HomeMap
          {...map}
          homes={homes}
          listingType={listingType}
          selectedId={selectedId}
          coveredLeft={laptop && selected && !details.openId ? CARD_WIDTH : 0}
          className="absolute inset-0 border-y laptop:rounded-panel laptop:border"
        />
        {selected && (
          <SelectedCard home={selected} hidden={details.openId !== null} lift={LOGO_ROOM}>
            <Button asChild>
              <Link href={details.href(selected.id)} scroll={false} onClick={details.opening} {...opens(selected.id)}>
                See details
              </Link>
            </Button>
          </SelectedCard>
        )}
      </div>
      <div className="grid shrink-0 gap-1 pt-2 laptop:grid-cols-[200px_minmax(0,1fr)] laptop:gap-4 laptop:pt-0">
        <div className="px-4 laptop:grid laptop:px-0">{bar}</div>
        <PhotoStrip homes={homes} selectedId={selectedId} onPick={laptop ? onPick : details.open} onHover={onHover} />
      </div>
    </div>
  );
}
