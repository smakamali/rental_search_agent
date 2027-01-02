import { expect, test } from "vitest";
import type { Criteria } from "@/api/types";
import { aView } from "@/testing/view";
import { changeType, draftProblems, editDraft, plannedAction, startDraft, summarize } from "./draft";

const rentView = aView();
const rentCriteria = rentView.criteria;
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

test("homes that were never ranked can be ranked without changing anything", () => {
  expect(plannedAction(rentCriteria, aView({ needs: "ranking" }))).toBe("rerank");
  expect(plannedAction(rentCriteria, aView({ needs: "trips" }))).toBe("rerank");
  expect(plannedAction(rentCriteria, aView({ needs: "trips", can_rerank: false }))).toBe("none");
});

test("when nothing was found there is nothing to re-rank, so a new wish is a new search", () => {
  const view = aView({ homes: [], can_rerank: false });
  expect(plannedAction({ ...rentCriteria, qualitative_preferences: "quiet" }, view)).toBe("search");
  expect(plannedAction(rentCriteria, view)).toBe("none");
});

test("when trips ruled out every home, changing them only re-ranks", () => {
  expect(plannedAction({ ...rentCriteria, proximity_preferences: "" }, aView({ homes: [], can_rerank: true }))).toBe("rerank");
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
