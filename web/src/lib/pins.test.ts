import { expect, test } from "vitest";
import type { Home } from "@/api/types";
import rentJson from "@/sample/rent.json";
import { addressParts, formatPrice } from "./format";
import { layoutPins, pinName, pinText, type PlacedPin } from "./pins";

const rent = rentJson as unknown as Home[];
const at = (id: string, rank: number, x: number, y: number) => ({ id, rank, x, y, width: 60 });
const box = (p: PlacedPin) => (p.mode === "label" ? { w: 60, h: 34 } : { w: 24, h: 24 });
const overlap = (a: PlacedPin, b: PlacedPin) =>
  Math.abs(a.x - b.x) < (box(a).w + box(b).w) / 2 && Math.abs(a.y - b.y) < (box(a).h + box(b).h) / 2;

test("the better-ranked home keeps its label", () => {
  const out = layoutPins([at("b", 2, 110, 100), at("a", 1, 100, 100)], null);
  expect(Object.fromEntries(out.map((p) => [p.id, p.mode]))).toEqual({ a: "label", b: "dot" });
});

test("the selected home always keeps its label and its place", () => {
  const out = layoutPins([at("a", 1, 100, 100), at("b", 2, 110, 100)], "b");
  expect(out.find((p) => p.id === "b")).toEqual({ id: "b", x: 110, y: 100, mode: "label" });
});

test("homes at one address each keep a clickable spot", () => {
  const out = layoutPins(["a", "b", "c", "d", "e"].map((id, i) => at(id, i + 1, 200, 200)), null);
  expect(out).toHaveLength(5);
  for (const a of out) for (const b of out) if (a !== b) expect(overlap(a, b)).toBe(false);
});

test("100 crowded homes stay apart and quick to place", () => {
  const pins = Array.from({ length: 100 }, (_, i) => at(`h${i}`, i + 1, (i * 137) % 700, (i * 71) % 500));
  const start = performance.now();
  const out = layoutPins(pins, "h50");
  expect(performance.now() - start).toBeLessThan(50);
  expect(out).toHaveLength(100);
  for (const a of out) for (const b of out) if (a !== b) expect(overlap(a, b)).toBe(false);
});

test("the match label shows a dash without a score, and the name always says everything", () => {
  const home = { ...rent[0], match_pct: null };
  expect(pinText(home, "match")).toBe("–");
  expect([pinText(rent[0], "rank"), pinText(rent[0], "price"), pinText(rent[0], "match")]).toEqual(["1", "$2,650", "97%"]);
  expect(pinName(home)).toBe(`Number 1, ${addressParts(home).street}, ${formatPrice(home.price, "for_rent")}, no match score`);
  expect(pinName(rent[0])).toMatch(/, 97% match$/);
});
