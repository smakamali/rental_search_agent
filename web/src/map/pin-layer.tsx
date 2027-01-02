"use client";

import { cn } from "@/lib/cn";
import { useMemo, useRef, useState } from "react";
import type { Home } from "@/api/types";
import { type Area, DOT_SIZE, layoutPins, PIN_HEIGHT, pinName, pinText, pinWidth } from "@/lib/pins";
import type { PinLabel } from "@/lib/workspace-state";
import { GroupPin } from "./group-pin";

export interface Point {
  x: number;
  y: number;
}

/**
 * Pins over either map. They are a fixed size, text included, because they are drawn to the scale of the map. Zooming
 * the page enlarges both. `points` says where each home is, in pixels, and `area` is the part to keep to on a map that
 * cannot be moved.
 */
export function PinLayer({
  homes,
  points,
  area,
  label,
  selectedId,
  hotId,
  onSelect,
}: {
  homes: Home[];
  points: Map<string, Point>;
  area?: Area;
  label: PinLabel;
  selectedId: string | null;
  hotId: string | null;
  onSelect: (id: string) => void;
}) {
  const buttons = useRef(new Map<string, HTMLButtonElement>());
  const [focusedId, setFocusedId] = useState<string | null>(null);

  const { pins, byId } = useMemo(() => {
    const byId = new Map(homes.map((home) => [home.id, home]));
    const spots = homes.flatMap((home) => {
      const point = points.get(home.id);
      return point ? [{ id: home.id, rank: home.rank, width: pinWidth(pinText(home, label)), ...point }] : [];
    });
    const rank = (id: string) => byId.get(id)!.rank;
    const pins = layoutPins(spots, selectedId, area).map((pin) => ({ ...pin, ids: [pin.id, ...pin.others].toSorted((a, b) => rank(a) - rank(b)) }));
    return { pins: pins.toSorted((a, b) => rank(a.id) - rank(b.id)), byId };
  }, [homes, points, label, selectedId, area]);

  // All the pins are one Tab stop: the one last focused, or the selected one, or the best.
  const shown = (id: string | null) => id !== null && pins.some((pin) => pin.id === id);
  const tabStop = shown(focusedId) ? focusedId : shown(selectedId) ? selectedId : pins[0]?.id;

  function move(event: React.KeyboardEvent, from: number) {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    event.stopPropagation(); // the map would pan
    buttons.current.get(pins[(from + step + pins.length) % pins.length].id)?.focus();
  }

  return pins.map((pin, i) => {
    const home = byId.get(pin.id)!;
    const selected = home.id === selectedId;
    const hot = hotId !== null && pin.ids.includes(hotId);
    const text = pinText(home, label);
    const isLabel = pin.mode === "label";
    const shared = {
      ref: (node: HTMLButtonElement | null) => {
        if (node) buttons.current.set(home.id, node);
        else buttons.current.delete(home.id);
      },
      "data-hot": hot || undefined,
      tabIndex: home.id === tabStop ? 0 : -1,
      onFocus: () => setFocusedId(home.id),
      onKeyDown: (event: React.KeyboardEvent) => move(event, i),
      style: { left: pin.x, top: pin.y, width: isLabel ? pinWidth(text) : DOT_SIZE, height: isLabel ? PIN_HEIGHT : DOT_SIZE },
      className: cn(
        "absolute grid -translate-1/2 place-items-center rounded-full",
        pin.mode === "dot" ? "z-0 hover:z-20" : "z-10 leading-none font-bold shadow-md",
        isLabel && "border-2 border-white bg-ink text-[16px] text-white hover:bg-ink-hover",
        pin.mode === "group" && "border border-control bg-white text-[13px] tracking-tight text-ink hover:bg-hover",
        selected && "z-20 scale-115 bg-accent ring-3 ring-accent/35 hover:bg-accent",
        hot && !selected && "z-20 ring-3 ring-accent",
      ),
    };
    if (pin.mode === "group") {
      return <GroupPin key={home.id} {...shared} homes={pin.ids.map((id) => byId.get(id)!)} onPick={onSelect} focusPin={(id) => buttons.current.get(id)?.focus()} />;
    }
    return (
      <button key={home.id} type="button" aria-label={pinName(home)} aria-pressed={selected} onClick={() => onSelect(home.id)} {...shared}>
        {isLabel ? text : <span className="size-[14px] rounded-full border-2 border-white bg-ink shadow" />}
      </button>
    );
  });
}
