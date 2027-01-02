import type { ChecklistItem, Home } from "@/api/types";

export type Tone = "met" | "close" | "missed" | "unstated";

export interface Cell {
  tone: Tone;
  text: string;
}

export function criterionCell(item: ChecklistItem | undefined): Cell {
  if (!item) return { tone: "unstated", text: "Not stated" };
  // The scorer reports an amenity the listing never mentions as unmet, the same as a clear
  // "no". Saying "No" would be a guess.
  const silent = item.status === "unmet" && item.detail?.startsWith("Not mentioned");
  if (item.status === "unknown" || silent) {
    return { tone: "unstated", text: item.group === "proximity" ? "Not available" : "Not stated" };
  }
  if (item.status === "met") return { tone: "met", text: item.observed ?? "Yes" };
  if (item.status === "partial") return { tone: "close", text: item.observed ?? "Close" };
  return { tone: "missed", text: item.observed ?? "No" };
}

export const checklist = (home: Home): ChecklistItem[] => home.score_breakdown?.checklist ?? [];
export const criterion = (home: Home, id: string) => checklist(home).find((item) => item.id === id);

/** What the user asked for, in the order the scorer lists it. Price and size have columns of their own. */
export function scorecardColumns(homes: Home[]): { id: string; name: string }[] {
  const names = new Map<string, string>();
  for (const item of homes.flatMap(checklist)) {
    if (item.id !== "budget" && item.id !== "sqft" && !names.has(item.id)) names.set(item.id, item.name);
  }
  return [...names].map(([id, name]) => ({ id, name }));
}

/** "proximity:Waterfront Station|transit" to "Waterfront Station". */
const placeOf = (item: ChecklistItem) => item.id.replace(/^proximity:/, "").split("|")[0];

/** Up to three short reasons for a home: its trip, then what it offers. */
export function reasons(home: Home): Cell[] {
  const items = checklist(home);
  const trip = items.find((item) => item.group === "proximity");
  const amenities = items.filter((item) => item.group === "amenity");
  return [trip, ...amenities]
    .filter((item) => item !== undefined)
    .slice(0, 3)
    .map((item) => {
      const { tone, text } = criterionCell(item);
      if (item.group === "proximity") {
        return { tone, text: tone === "unstated" ? "Trip time not available" : `${text} to ${placeOf(item)}` };
      }
      if (tone === "unstated") return { tone, text: `${item.name} not stated` };
      return { tone, text: tone === "missed" ? `No ${item.name.toLowerCase()}` : item.name };
    });
}
