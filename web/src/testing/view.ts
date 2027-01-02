import type { Criteria, Home, SearchView } from "@/api/types";
import criteriaJson from "@/sample/criteria.json";
import rentJson from "@/sample/rent.json";

export const rentHomes = rentJson as unknown as Home[];

/** A finished search, for tests. */
export const aView = (change: Partial<SearchView> = {}): SearchView => ({
  id: "s1",
  version: 4,
  criteria: criteriaJson.rent as Criteria,
  asked: null,
  fetch_fields: ["listing_type", "cities", "budget_max", "min_bedrooms", "max_bedrooms", "min_bathrooms", "min_sqft"],
  homes: rentHomes,
  warnings: [],
  needs: null,
  can_rerank: true,
  expired: false,
  active_run: null,
  title: null,
  saved: false,
  searched_at: "2027-01-01T12:00:00Z",
  narrowed: [],
  conversation: [],
  unsent: null,
  defaults: null,
  budgets: { for_rent: null, for_sale: null },
  ...change,
});
