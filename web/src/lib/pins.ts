import type { Home } from "@/api/types";
import { addressParts, formatPinPrice, formatPrice } from "./format";
import type { PinLabel } from "./workspace-state";

export const PIN_HEIGHT = 34;
/** A dot is drawn smaller, but this much of it can be clicked. */
export const DOT_SIZE = 24;

export function pinText(home: Home, label: PinLabel): string {
  if (label === "rank") return String(home.rank);
  if (label === "price") return formatPinPrice(home.price, home.listing_type);
  return home.match_pct === null ? "–" : `${home.match_pct}%`;
}

export const pinName = (home: Home): string =>
  [
    `Number ${home.rank}`,
    addressParts(home).street,
    formatPrice(home.price, home.listing_type),
    home.match_pct === null ? "no match score" : `${home.match_pct}% match`,
  ].join(", ");

/** Room kept around the homes. More at the top, where the map's controls are. */
export const MAP_MARGIN = { top: 124, right: 48, bottom: 56, left: 48 };

export const pinWidth = (text: string): number => Math.max(PIN_HEIGHT, Math.round(18 + text.length * 9.5));

interface PinSpot {
  id: string;
  rank: number;
  x: number;
  y: number;
  width: number;
}

export interface PlacedPin {
  id: string;
  x: number;
  y: number;
  mode: "label" | "dot";
}

/**
 * Better-ranked homes keep their label and the rest become dots. Every dot stays clear of the
 * others: one with no room moves to the first free spot under the label in its way, so that
 * several homes in one building can each be reached.
 */
export function layoutPins(pins: PinSpot[], selectedId: string | null): PlacedPin[] {
  const width = new Map(pins.map((pin) => [pin.id, pin.width]));
  const size = (pin: PlacedPin) => (pin.mode === "label" ? [width.get(pin.id)!, PIN_HEIGHT] : [DOT_SIZE, DOT_SIZE]);
  const touch = (a: PlacedPin, b: PlacedPin) => {
    const [[aw, ah], [bw, bh]] = [size(a), size(b)];
    return Math.abs(a.x - b.x) < (aw + bw) / 2 && Math.abs(a.y - b.y) < (ah + bh) / 2;
  };
  const first = (pin: PinSpot) => (pin.id === selectedId ? 0 : 1);
  const order = pins.toSorted((a, b) => first(a) - first(b) || a.rank - b.rank);

  const labels: PlacedPin[] = [];
  const crowded: PinSpot[] = [];
  for (const { id, x, y, ...rest } of order) {
    const label: PlacedPin = { id, x, y, mode: "label" };
    if (labels.some((other) => touch(label, other))) crowded.push({ id, x, y, ...rest });
    else labels.push(label);
  }

  const placed = [...labels];
  for (const { id, x, y } of crowded) {
    let dot: PlacedPin = { id, x, y, mode: "dot" };
    const inTheWay = labels.find((label) => touch(dot, label)) ?? placed.find((other) => touch(dot, other));
    if (inTheWay) {
      const [w, h] = size(inTheWay);
      const columns = Math.max(1, Math.floor(w / DOT_SIZE));
      for (let slot = 0; placed.some((other) => touch(dot, other)); slot++) {
        dot = {
          ...dot,
          x: inTheWay.x + ((slot % columns) - (columns - 1) / 2) * DOT_SIZE,
          y: inTheWay.y + h / 2 + DOT_SIZE / 2 + Math.floor(slot / columns) * DOT_SIZE,
        };
      }
    }
    placed.push(dot);
  }
  return placed;
}
