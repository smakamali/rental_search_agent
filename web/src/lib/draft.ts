import type { Action } from "@/api/client";
import type { Criteria, ListingType, SearchView } from "@/api/types";
import { money } from "./format";

/** The search being edited. Rent and sale budgets differ too much to share one. */
export interface Draft {
  criteria: Criteria;
  budgets: Record<ListingType, number | null>;
}

const MAX_CITIES = 25;

/** `budgets` are the saved ones, for when the type is changed. */
export const startDraft = (criteria: Criteria, budgets?: Draft["budgets"]): Draft => ({
  criteria,
  budgets: { for_rent: null, for_sale: null, ...budgets, [criteria.listing_type]: criteria.budget_max },
});

/** Nothing was ever asked of this search, in the form or of the assistant. */
export const neverUsed = (view: SearchView) => view.homes === null && !view.expired && !view.asked && !view.criteria.cities.length;

export function editDraft(draft: Draft, change: Partial<Omit<Criteria, "listing_type">>): Draft {
  const criteria = { ...draft.criteria, ...change };
  return { criteria, budgets: { ...draft.budgets, [criteria.listing_type]: criteria.budget_max } };
}

export const changeType = (draft: Draft, type: ListingType): Draft => ({
  ...draft,
  criteria: { ...draft.criteria, listing_type: type, budget_max: draft.budgets[type] },
});

const plain = (value: Criteria[keyof Criteria]) => (Array.isArray(value) ? value.toSorted().join("|") : typeof value === "string" ? value.trim() : value);

const changes = (a: Criteria, b: Criteria) => (Object.keys(a) as (keyof Criteria)[]).filter((key) => plain(a[key]) !== plain(b[key]));

export const sameCriteria = (a: Criteria, b: Criteria) => !changes(a, b).length;

/**
 * What the button will do. `fetch_fields` says which changes need new listings. Any change does
 * when nothing was found, and homes that are not fully ranked can be ranked without a change.
 */
export function plannedAction(draft: Criteria, view: SearchView): "none" | Action {
  if (view.homes === null) return "search";
  const changed = changes(draft, view.criteria);
  if (!changed.length) return view.needs && view.can_rerank ? "rerank" : "none";
  return !view.can_rerank || changed.some((key) => view.fetch_fields.includes(key)) ? "search" : "rerank";
}

export interface Problem {
  field: "cities" | "budget_max" | "min_bedrooms" | "max_bedrooms" | "min_sqft";
  message: string;
}

/** `complete` is for a search, which needs a place and a size. Defaults can do without. */
export function draftProblems({ cities, budget_max, min_bedrooms, max_bedrooms, min_sqft }: Criteria, { complete } = { complete: true }): Problem[] {
  const problems: Problem[] = [];
  if (complete && !cities.length) problems.push({ field: "cities", message: "Choose at least one city." });
  if (cities.length > MAX_CITIES) problems.push({ field: "cities", message: `Choose ${MAX_CITIES} cities or fewer.` });
  if (Number.isNaN(budget_max)) problems.push({ field: "budget_max", message: "Enter an amount, such as 2,900." });
  if (complete && min_bedrooms === null) problems.push({ field: "min_bedrooms", message: "Choose the fewest bedrooms you need." });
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
