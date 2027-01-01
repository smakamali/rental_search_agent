"use client";

import { cn } from "@/lib/cn";
import { useMemo, useRef, useState } from "react";
import type { Home } from "@/api/types";
import { DOT_SIZE, layoutPins, PIN_HEIGHT, pinName, pinText, pinWidth } from "@/lib/pins";
import type { PinLabel } from "@/lib/workspace-state";

export interface Point {
  x: number;
  y: number;
}

/**
 * Pins over either map. They are a fixed size, text included, because they are drawn to the scale of the map. Zooming
 * the page enlarges both. `points` says where each home is, in pixels.
 */
export function PinLayer({
  homes,
  points,
  label,
  selectedId,
  hotId,
  onSelect,
}: {
  homes: Home[];
  points: Map<string, Point>;
  label: PinLabel;
  selectedId: string | null;
  hotId: string | null;
  onSelect: (id: string) => void;
}) {
  const buttons = useRef(new Map<string, HTMLButtonElement>());
  const [focusedId, setFocusedId] = useState<string | null>(null);

  const ranked = useMemo(() => homes.filter((home) => points.has(home.id)).toSorted((a, b) => a.rank - b.rank), [homes, points]);
  const placed = useMemo(() => {
    const spots = ranked.map((home) => ({ id: home.id, rank: home.rank, width: pinWidth(pinText(home, label)), ...points.get(home.id)! }));
    return new Map(layoutPins(spots, selectedId).map((pin) => [pin.id, pin]));
  }, [ranked, points, label, selectedId]);

  // All the pins are one Tab stop: the one last focused, or the selected one, or the best.
  const shown = (id: string | null) => id !== null && placed.has(id);
  const tabStop = shown(focusedId) ? focusedId : shown(selectedId) ? selectedId : ranked[0]?.id;

  function move(event: React.KeyboardEvent, from: number) {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    event.stopPropagation(); // the map would pan
    const next = ranked[(from + step + ranked.length) % ranked.length];
    buttons.current.get(next.id)?.focus();
  }

  return ranked.map((home, i) => {
    const pin = placed.get(home.id)!;
    const selected = home.id === selectedId;
    const hot = home.id === hotId;
    const text = pinText(home, label);
    const isLabel = pin.mode === "label";
    return (
      <button
        key={home.id}
        ref={(node) => {
          if (node) buttons.current.set(home.id, node);
          else buttons.current.delete(home.id);
        }}
        type="button"
        aria-label={pinName(home)}
        aria-pressed={selected}
        data-hot={hot || undefined}
        tabIndex={home.id === tabStop ? 0 : -1}
        onFocus={() => setFocusedId(home.id)}
        onKeyDown={(event) => move(event, i)}
        onClick={() => onSelect(home.id)}
        style={{ left: pin.x, top: pin.y, width: isLabel ? pinWidth(text) : DOT_SIZE, height: isLabel ? PIN_HEIGHT : DOT_SIZE }}
        className={cn(
          "absolute grid -translate-1/2 place-items-center rounded-full",
          isLabel ? "z-10 border-2 border-white bg-ink text-[16px] leading-none font-bold text-white shadow-md hover:bg-ink-hover" : "z-0 hover:z-20",
          selected && "z-20 scale-115 bg-accent ring-3 ring-accent/35 hover:bg-accent",
          hot && !selected && "z-20 ring-3 ring-accent",
        )}
      >
        {isLabel ? text : <span className="size-[14px] rounded-full border-2 border-white bg-ink shadow" />}
      </button>
    );
  });
}
