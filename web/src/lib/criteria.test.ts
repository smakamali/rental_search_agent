import { expect, test } from "vitest";
import type { ChecklistItem, Home } from "@/api/types";
import rentJson from "@/sample/rent.json";
import { criterionCell, reasons, scorecardColumns } from "./criteria";

const rent = rentJson as unknown as Home[];
const item = (o: Partial<ChecklistItem>): ChecklistItem => ({
  id: "pets",
  name: "Pet-friendly",
  status: "met",
  group: "amenity",
  observed: "Yes",
  required: null,
  comparator: null,
  detail: null,
  ...o,
});

test("silence reads as not stated", () => {
  const unstated = { tone: "unstated", text: "Not stated" };
  expect(criterionCell(item({ status: "unmet", observed: "No", detail: "Not mentioned in listing description" }))).toEqual(unstated);
  expect(criterionCell(item({ status: "unknown", observed: null }))).toEqual(unstated);
  expect(criterionCell(undefined)).toEqual(unstated);
});

test("the other statuses", () => {
  expect(criterionCell(item({}))).toEqual({ tone: "met", text: "Yes" });
  expect(criterionCell(item({ status: "unmet", observed: "No" }))).toEqual({ tone: "missed", text: "No" });
  expect(criterionCell(item({ status: "partial", group: "proximity", observed: "44 min" }))).toEqual({ tone: "close", text: "44 min" });
  expect(criterionCell(item({ status: "unknown", group: "proximity", observed: null }))).toEqual({ tone: "unstated", text: "Not available" });
});

test("columns are what was asked for; price and size have their own", () => {
  const ids = scorecardColumns(rent).map((c) => c.id);
  expect(ids).toEqual(["beds", "proximity:Waterfront Station|transit", "parking", "balcony", "pets", "direction"]);
  expect(scorecardColumns([])).toEqual([]);
});

test("the card gives the trip first, then what the home offers", () => {
  expect(reasons(rent[0])).toEqual([
    { tone: "met", text: "19 min to Waterfront Station" },
    { tone: "met", text: "Parking" },
    { tone: "met", text: "Balcony" },
  ]);
  const quiet = rent.find((h) => h.address.startsWith("Beresford"))!;
  expect(reasons(quiet)[1]).toEqual({ tone: "unstated", text: "Parking not stated" });
  const none = rent.find((h) => h.parking_spaces === 0)!;
  expect(reasons(none)[1]).toEqual({ tone: "missed", text: "No parking" });
  expect(reasons(rent.at(-1)!)).toEqual([]);
});
