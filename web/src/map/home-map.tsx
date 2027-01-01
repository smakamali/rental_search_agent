"use client";

import { cn } from "cn";
import dynamic from "next/dynamic";
import { useCallback, useState } from "react";
import type { Home, ListingType } from "@/api/types";
import { Segmented } from "@/components/ui/toggle-group";
import { priceWord } from "@/lib/format";
import type { PinLabel } from "@/lib/workspace-state";
import { SimpleMap } from "./simple-map";

const GoogleMap = dynamic(() => import("./google-map").then((module) => module.GoogleMap), { ssr: false });
const KEY = process.env.NEXT_PUBLIC_GOOGLE_MAPS_KEY;

export interface MapProps {
  homes: Home[];
  label: PinLabel;
  selectedId: string | null;
  hotId: string | null;
  onSelect: (id: string) => void;
  /** Pixels at the left that something else covers. */
  inset?: number;
}

export function HomeMap({
  listingType,
  onLabel,
  className,
  ...props
}: MapProps & { listingType: ListingType; onLabel: (label: PinLabel) => void; className?: string }) {
  const [failed, setFailed] = useState(false);
  const onFail = useCallback(() => setFailed(true), []);
  const mapped = props.homes.filter((home) => home.latitude !== null && home.longitude !== null).length;
  const note = failed ? "The map could not load. Showing a simplified one." : KEY ? null : "Simplified map";
  return (
    <section aria-label="Map" className={cn("relative isolate overflow-hidden bg-land", className)}>
      {KEY && !failed ? <GoogleMap apiKey={KEY} onFail={onFail} {...props} /> : <SimpleMap {...props} />}
      <div className="pointer-events-none absolute inset-x-3 top-3 z-30 flex flex-col items-end gap-2">
        <Segmented
          label="Pin labels"
          value={props.label}
          onChange={onLabel}
          className="pointer-events-auto"
          options={[
            { value: "rank", label: "Rank" },
            { value: "price", label: priceWord(listingType) },
            { value: "match", label: "Match score" },
          ]}
        />
        {mapped < props.homes.length && (
          <p className="rounded-small bg-white px-2 py-0.5 text-small">
            {mapped} of {props.homes.length} on map
          </p>
        )}
      </div>
      {note && <p className="absolute right-3 bottom-3 z-30 rounded-small bg-white px-2 py-0.5 text-note text-soft">{note}</p>}
    </section>
  );
}
