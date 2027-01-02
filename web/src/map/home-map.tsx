"use client";

import { cn } from "@/lib/cn";
import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Home, ListingType, Route } from "@/api/types";
import { Segmented } from "@/components/ui/segmented";
import { priceWord } from "@/lib/format";
import type { PinLabel } from "@/lib/workspace-state";
import { SimpleMap } from "./simple-map";

const GoogleMap = dynamic(() => import("./google-map").then((module) => module.GoogleMap), { ssr: false });
const KEY = process.env.NEXT_PUBLIC_GOOGLE_MAPS_KEY;
/** Kept between views, or each switch would ask Google again with a key it has turned down. */
let googleFailed = false;

export interface MapProps {
  homes: Home[];
  label: PinLabel;
  selectedId: string | null;
  hotId: string | null;
  onSelect: (id: string) => void;
  /** Drawn on Google's map only, which its terms ask for. */
  route?: Route | null;
}

/** Google draws its logo in the lower-left corner, and its terms say nothing may cover it. */
export const LOGO_ROOM = KEY ? 32 : 0;

/** Pixels at the edges that lie under something else, where no pin should be. */
export interface Covered {
  left: number;
  top: number;
}

export function HomeMap({
  listingType,
  onLabel,
  coveredLeft = 0,
  className,
  ...props
}: MapProps & { listingType: ListingType; onLabel: (label: PinLabel) => void; coveredLeft?: number; className?: string }) {
  const [failed, setFailed] = useState(() => googleFailed);
  const onFail = useCallback(() => {
    googleFailed = true;
    setFailed(true);
  }, []);
  const controls = useRef<HTMLDivElement>(null);
  const [top, setTop] = useState(0);
  useEffect(() => {
    const { current } = controls;
    const observer = new ResizeObserver(() => setTop(current!.offsetTop + current!.offsetHeight));
    observer.observe(current!);
    return () => observer.disconnect();
  }, []);
  const covered = useMemo(() => ({ left: coveredLeft, top }), [coveredLeft, top]);
  const mapped = props.homes.filter((home) => home.latitude !== null && home.longitude !== null).length;
  const notes = [
    mapped < props.homes.length && `${mapped} of ${props.homes.length} on map`,
    failed ? "The map could not load, so this is a simplified one" : !KEY && "Simplified map",
  ].filter(Boolean);
  return (
    <section aria-label="Map" className={cn("relative isolate overflow-hidden bg-land", className)}>
      {KEY && !failed ? <GoogleMap apiKey={KEY} onFail={onFail} covered={covered} {...props} /> : <SimpleMap covered={covered} {...props} />}
      <div ref={controls} className="pointer-events-none absolute inset-x-3 top-3 z-30 flex flex-col items-end gap-2">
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
        {notes.length > 0 && <p className="rounded-small bg-white px-2 py-0.5 text-small">{notes.join(". ")}</p>}
      </div>
    </section>
  );
}
