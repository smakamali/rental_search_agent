import { expect, test } from "vitest";
import type { Home } from "@/api/types";
import rentJson from "@/sample/rent.json";
import { addressParts, ageLabel, countLabel, factsLine, formatPinPrice, formatPrice, priceWord } from "./format";

const home = rentJson[0] as unknown as Home;

test.each([
  [2650, "for_rent", "$2,650"],
  [12500, "for_rent", "$12,500"],
  [879000, "for_sale", "$879K"],
  [1250000, "for_sale", "$1.25M"],
  [1000000, "for_sale", "$1M"],
  [999600, "for_sale", "$1M"],
] as const)("pin price %d %s", (price, type, out) => expect(formatPinPrice(price, type)).toBe(out));

test("wording follows rent or sale", () => {
  expect(formatPrice(2650, "for_rent")).toBe("$2,650 a month");
  expect(formatPrice(879000, "for_sale")).toBe("$879,000");
  expect([countLabel(1, "for_rent"), countLabel(7, "for_sale")]).toEqual(["1 home for rent", "7 homes for sale"]);
  expect([priceWord("for_rent"), priceWord("for_sale")]).toEqual(["Rent", "Price"]);
});

test("a home with no price says so", () => {
  expect([formatPrice(null, "for_rent"), formatPrice(null, "for_sale")]).toEqual(["Price not given", "Price not given"]);
  expect(formatPinPrice(null, "for_sale")).toBe("–");
});

test("the street leads and the rest follows", () => {
  expect(addressParts(home)).toEqual({ street: "Victoria Dr at E 14th", locality: "Vancouver, British Columbia" });
  expect(addressParts({ ...home, address: "Rural route" })).toEqual({ street: "Rural route", locality: "" });
  expect(addressParts({ ...home, address: "" }).street).toBe("Address not given");
});

test("facts leave out what is unknown", () => {
  expect(factsLine({ ...home, bedrooms_display: "2 + 1", bathrooms: 2.5, sqft: 1380 })).toBe("2 + 1 bedrooms, 2.5 baths, 1,380 sq ft");
  expect(factsLine({ ...home, bedrooms: 1, bathrooms: 1, sqft: null })).toBe("1 bedroom, 1 bath");
  expect(factsLine({ ...home, bedrooms: 0, bathrooms: null, sqft: null })).toBe("Studio");
});

test("age in plain words", () => {
  expect([null, 5, 30, 72].map(ageLabel)).toEqual([null, "Listed today", "Listed 1 day ago", "Listed 3 days ago"]);
});
