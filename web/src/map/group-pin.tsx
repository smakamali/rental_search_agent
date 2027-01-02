"use client";

import { useRef, useState } from "react";
import type { Home } from "@/api/types";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { addressParts, formatPinPrice } from "@/lib/format";
import { groupName } from "@/lib/pins";

/** Homes too close together to show apart. It opens a list of them. */
export function GroupPin({
  homes,
  onPick,
  focusPin,
  ...button
}: {
  /** Best first. */
  homes: Home[];
  onPick: (id: string) => void;
  /** Moves the focus to a home's own pin. */
  focusPin: (id: string) => void;
} & React.ComponentProps<"button">) {
  const [open, setOpen] = useState(false);
  const picked = useRef<string | null>(null);
  const name = groupName(homes);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger {...button} type="button" aria-label={name}>
        +{homes.length}
      </PopoverTrigger>
      <PopoverContent
        aria-label={name}
        className="p-2"
        onCloseAutoFocus={(event) => {
          if (!picked.current) return; // back to the group
          event.preventDefault();
          focusPin(picked.current);
          picked.current = null;
        }}
      >
        <ul role="list">
          {homes.map((home) => (
            <li key={home.id}>
              <button
                type="button"
                onClick={() => {
                  picked.current = home.id;
                  onPick(home.id);
                  setOpen(false);
                }}
                className="min-h-11 w-full rounded-control px-3 text-left hover:bg-hover"
              >
                <span className="font-bold">
                  {home.rank}. {formatPinPrice(home.price, home.listing_type)}
                </span>{" "}
                <span className="text-soft">{addressParts(home).street}</span>
              </button>
            </li>
          ))}
        </ul>
      </PopoverContent>
    </Popover>
  );
}
