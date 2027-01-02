import type { Home } from "@/api/types";
import { addressParts, formatPinPrice, formatPrice } from "./format";
import type { PinLabel } from "./workspace-state";

export const PIN_HEIGHT = 34;
/** Room for a dot, which is drawn smaller but can be clicked all over, or for a group. */
export const DOT_SIZE = 28;
/** The furthest a dot is moved to find room, so that it still shows where its home is. */
export const MAX_SHIFT = 44;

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

/** Room kept around the homes, besides what lies over the map's edges. */
export const MAP_MARGIN = { top: 32, right: 48, bottom: 48, left: 48 };

/** For a group, which counts every home in it. */
export const groupName = (homes: Home[]): string => `${homes.length} more homes near ${addressParts(homes[0]).street}`;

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
  mode: "label" | "dot" | "group";
  /** The rest of a group, which has no room to show them apart. Empty for the other two. */
  others: string[];
}

export interface Area {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

/** Places to try for a dot, nearest first. */
const SHIFTS = Array.from({ length: MAX_SHIFT / 4 + 1 }, (_, ring) =>
  Array.from({ length: ring ? 16 : 1 }, (_, turn) => {
    const angle = (turn * Math.PI) / 8 + Math.PI / 2; // below comes first
    return { dx: ring * 4 * Math.cos(angle), dy: ring * 4 * Math.sin(angle) };
  }),
).flat();

/**
 * Better-ranked homes keep their label and the rest become dots. Every pin stays clear of the
 * others: a dot with no room moves a little way, within `area` if the map cannot be moved, and
 * where there is no room at all it joins its neighbour in a group.
 */
export function layoutPins(pins: PinSpot[], selectedId: string | null, area?: Area): PlacedPin[] {
  const width = new Map(pins.map((pin) => [pin.id, pin.width]));
  const size = ({ id, mode }: PlacedPin) => (mode === "label" ? [width.get(id)!, PIN_HEIGHT] : [DOT_SIZE, DOT_SIZE]);
  const touch = (a: PlacedPin, b: PlacedPin) => {
    const [[aw, ah], [bw, bh]] = [size(a), size(b)];
    return Math.abs(a.x - b.x) < (aw + bw) / 2 && Math.abs(a.y - b.y) < (ah + bh) / 2;
  };
  const inside = ({ x, y }: PlacedPin) =>
    !area || (x - DOT_SIZE / 2 >= area.left && x + DOT_SIZE / 2 <= area.right && y - DOT_SIZE / 2 >= area.top && y + DOT_SIZE / 2 <= area.bottom);
  const first = (pin: PinSpot) => (pin.id === selectedId ? 0 : 1);
  const order = pins.toSorted((a, b) => first(a) - first(b) || a.rank - b.rank);

  const placed: PlacedPin[] = [];
  const crowded: PinSpot[] = [];
  for (const pin of order) {
    const label: PlacedPin = { id: pin.id, x: pin.x, y: pin.y, mode: "label", others: [] };
    if (placed.some((other) => touch(label, other))) crowded.push(pin);
    else placed.push(label);
  }

  for (const { id, x, y } of crowded) {
    const distance = (pin: PlacedPin) => Math.hypot(pin.x - x, pin.y - y);
    const near = placed.filter((pin) => distance(pin) < 2 * MAX_SHIFT + width.get(pin.id)!);
    const dot = SHIFTS.map(({ dx, dy }): PlacedPin => ({ id, x: x + dx, y: y + dy, mode: "dot", others: [] })).find(
      (spot) => inside(spot) && !near.some((other) => touch(spot, other)),
    );
    if (dot) {
      placed.push(dot);
      continue;
    }
    // Join the nearest dot or group. With none close by, the nearest label gives way to one.
    const hosts = near.filter((pin) => pin.id !== selectedId).toSorted((a, b) => distance(a) - distance(b));
    const host = hosts.find((pin) => pin.mode !== "label" && distance(pin) <= MAX_SHIFT) ?? hosts[0];
    if (host) {
      host.mode = "group";
      host.others.push(id);
    } else placed.push({ id, x, y, mode: "dot", others: [] });
  }
  return placed;
}
