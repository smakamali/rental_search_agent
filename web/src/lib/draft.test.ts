import { expect, test } from "vitest";
import type { SearchView } from "@/api/client";
import type { Criteria, Home } from "@/api/types";
import criteriaJson from "@/sample/criteria.json";
import { changeType, draftProblems, editDraft, plannedAction, startDraft, summarize } from "./draft";

const rentCriteria = criteriaJson.rent as Criteria;
const rentView: SearchView = {
  id: "x",
  title: "x",
  criteria: rentCriteria,
  fetch_fields: ["listing_type", "cities", "budget_max", "min_bedrooms", "max_bedrooms", "min_bathrooms", "min_sqft"],
  homes: [] as Home[],
  warnings: [],
};
const messages = (c: Criteria) => draftProblems(c).map((problem) => problem.message);

test("rent and sale budgets are kept apart", () => {
  let draft = changeType(startDraft({ ...rentCriteria, budget_max: 2900 }), "for_sale");
  expect(draft.criteria).toMatchObject({ listing_type: "for_sale", budget_max: null });
  draft = editDraft(draft, { budget_max: 900000 });
  expect(changeType(draft, "for_rent").criteria.budget_max).toBe(2900);
  expect(changeType(changeType(draft, "for_rent"), "for_sale").criteria.budget_max).toBe(900000);
});

test("the button knows what it will do", () => {
  const c = rentView.criteria;
  expect(plannedAction(c, rentView)).toBe("none");
  expect(plannedAction({ ...c, qualitative_preferences: "quiet" }, rentView)).toBe("rerank");
  expect(plannedAction({ ...c, qualitative_preferences: "quiet", budget_max: 2500 }, rentView)).toBe("search");
  expect(plannedAction({ ...c, cities: [...c.cities].reverse() }, rentView)).toBe("none");
  expect(plannedAction({ ...c, qualitative_preferences: ` ${c.qualitative_preferences} ` }, rentView)).toBe("none");
  expect(plannedAction(c, { ...rentView, homes: null })).toBe("search");
});

test("what is missing is said in words", () => {
  expect(messages({ ...rentCriteria, cities: [], min_bedrooms: null })).toEqual(["Choose at least one city.", "Choose the fewest bedrooms you need."]);
  expect(messages({ ...rentCriteria, cities: Array.from({ length: 26 }, (_, i) => `C${i}`) })).toEqual(["Choose 25 cities or fewer."]);
  expect(messages({ ...rentCriteria, min_bedrooms: 3, max_bedrooms: 2 })).toEqual(["The most bedrooms is less than the fewest."]);
  expect(messages({ ...rentCriteria, budget_max: NaN, min_sqft: NaN })).toEqual(["Enter an amount, such as 2,900.", "Enter a size, such as 750."]);
  expect(messages(rentCriteria)).toEqual([]);
});

test("one line sums up the search", () => {
  expect(summarize(rentCriteria)).toBe("Rent in Vancouver, Burnaby, up to $2,900, 2+ bedrooms");
  expect(summarize({ ...rentCriteria, listing_type: "for_sale", budget_max: null, min_bedrooms: 0, cities: ["A, BC", "B, BC", "C, BC", "D, BC"] })).toBe("Buy in A, B and 2 others, studio or larger");
  expect(summarize({ ...rentCriteria, budget_max: NaN })).toBe("Rent in Vancouver, Burnaby, 2+ bedrooms");
  expect(summarize({ ...rentCriteria, cities: [], min_bedrooms: null, budget_max: null })).toBe("Choose where to search");
});
