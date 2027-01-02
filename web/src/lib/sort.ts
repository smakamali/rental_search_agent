import type { Home } from "@/api/types";

export type SortKey = "match" | "price" | "commute";

/** Minutes to the first place the user asked about, or null when it is not known. */
export function commuteMinutes(home: Home): number | null {
  return Object.values(home.proximity ?? {})[0]?.duration_min ?? null;
}

/** Order only: every home keeps its rank, so "number 3" is the same home however the list is sorted. */
export function sortHomes(homes: Home[], key: SortKey): Home[] {
  const value = (home: Home): number => {
    if (key === "price") return home.price ?? Infinity;
    if (key === "commute") return commuteMinutes(home) ?? Infinity;
    return home.match_pct === null ? Infinity : -home.match_pct;
  };
  return homes.toSorted((a, b) => {
    const [x, y] = [value(a), value(b)];
    return x === y ? a.rank - b.rank : x - y;
  });
}
