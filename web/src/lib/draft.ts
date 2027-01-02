import type { SearchView } from "@/api/client";
import type { Criteria, ListingType } from "@/api/types";
import { money } from "./format";

/** The search being edited. Rent and sale budgets differ too much to share one. */
export interface Draft {
  criteria: Criteria;
  budgets: Record<ListingType, number | null>;
}

const MAX_CITIES = 25;

export const startDraft = (criteria: Criteria): Draft => ({
  criteria,
  budgets: { for_rent: null, for_sale: null, [criteria.listing_type]: criteria.budget_max },
});

export function editDraft(draft: Draft, change: Partial<Omit<Criteria, "listing_type">>): Draft {
  const criteria = { ...draft.criteria, ...change };
  return { criteria, budgets: { ...draft.budgets, [criteria.listing_type]: criteria.budget_max } };
}

export const changeType = (draft: Draft, type: ListingType): Draft => ({
  ...draft,
  criteria: { ...draft.criteria, listing_type: type, budget_max: draft.budgets[type] },
});

const plain = (value: Criteria[keyof Criteria]) => (Array.isArray(value) ? value.toSorted().join("|") : typeof value === "string" ? value.trim() : value);

/** What the button will do. `fetch_fields` says which changes need new listings. */
export function plannedAction(draft: Criteria, view: SearchView): "none" | "search" | "rerank" {
  if (view.homes === null) return "search";
  const changed = (Object.keys(draft) as (keyof Criteria)[]).filter((key) => plain(draft[key]) !== plain(view.criteria[key]));
  if (!changed.length) return "none";
  return changed.some((key) => view.fetch_fields.includes(key)) ? "search" : "rerank";
}

export interface Problem {
  field: "cities" | "budget_max" | "min_bedrooms" | "max_bedrooms" | "min_sqft";
  message: string;
}

export function draftProblems({ cities, budget_max, min_bedrooms, max_bedrooms, min_sqft }: Criteria): Problem[] {
  const problems: Problem[] = [];
  if (!cities.length) problems.push({ field: "cities", message: "Choose at least one city." });
  if (cities.length > MAX_CITIES) problems.push({ field: "cities", message: `Choose ${MAX_CITIES} cities or fewer.` });
  if (Number.isNaN(budget_max)) problems.push({ field: "budget_max", message: "Enter an amount, such as 2,900." });
  if (min_bedrooms === null) problems.push({ field: "min_bedrooms", message: "Choose the fewest bedrooms you need." });
  if (min_bedrooms !== null && max_bedrooms !== null && max_bedrooms < min_bedrooms) {
    problems.push({ field: "max_bedrooms", message: "The most bedrooms is less than the fewest." });
  }
  if (Number.isNaN(min_sqft)) problems.push({ field: "min_sqft", message: "Enter a size, such as 750." });
  return problems;
}

/** "Vancouver, BC" to "Vancouver". */
export const cityName = (city: string) => city.split(",")[0].trim();

export const citiesLabel = (cities: string[]) =>
  cities.length <= 3 ? cities.map(cityName).join(", ") : `${cities.slice(0, 2).map(cityName).join(", ")} and ${cities.length - 2} others`;

export const bedroomsLabel = (least: number) => (least === 0 ? "Studio or larger" : `${least}+ bedrooms`);

/** The whole search on one line, for a phone. */
export function summarize({ listing_type, cities, budget_max, min_bedrooms }: Criteria): string {
  if (!cities.length) return "Choose where to search";
  return [
    `${listing_type === "for_rent" ? "Rent" : "Buy"} in ${citiesLabel(cities)}`,
    budget_max !== null && !Number.isNaN(budget_max) && `up to ${money(budget_max)}`,
    min_bedrooms !== null && bedroomsLabel(min_bedrooms).replace("Studio", "studio"),
  ]
    .filter(Boolean)
    .join(", ");
}
