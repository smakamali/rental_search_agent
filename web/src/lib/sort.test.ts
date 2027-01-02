import { expect, test } from "vitest";
import type { Home } from "@/api/types";
import rentJson from "@/sample/rent.json";
import { commuteMinutes, sortHomes } from "./sort";

const rent = rentJson as unknown as Home[];

test("sorting keeps rank numbers and puts unknowns last", () => {
  const byTrip = sortHomes(rent, "commute");
  expect(commuteMinutes(byTrip[0])).toBe(19);
  expect(commuteMinutes(byTrip.at(-1)!)).toBeNull();
  expect(sortHomes(rent, "match").at(-1)!.match_pct).toBeNull();
  expect(sortHomes(rent, "price").map((h) => h.price)).toEqual(rent.map((h) => h.price).toSorted((a, b) => a! - b!));
  expect(new Set(byTrip.map((h) => h.rank)).size).toBe(rent.length);
  expect(rent[0].rank).toBe(1);
});

test("a home with no price comes last when sorted by price", () => {
  const [a, b, c] = rent;
  expect(sortHomes([{ ...a, price: null }, b, c], "price").at(-1)!.id).toBe(a.id);
});

test("equal homes stay in rank order", () => {
  const [a, b] = rent;
  expect(sortHomes([{ ...b, price: 1 }, { ...a, price: 1 }], "price").map((h) => h.rank)).toEqual([1, 2]);
});
