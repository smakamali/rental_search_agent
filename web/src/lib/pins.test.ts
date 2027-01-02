import { expect, test } from "vitest";
import type { Home } from "@/api/types";
import rentJson from "@/sample/rent.json";
import { addressParts, formatPrice } from "./format";
import { DOT_SIZE, layoutPins, MAX_SHIFT, pinName, pinText, type PlacedPin } from "./pins";

const rent = rentJson as unknown as Home[];
const at = (id: string, rank: number, x: number, y: number) => ({ id, rank, x, y, width: 60 });
const box = (p: PlacedPin) => (p.mode === "label" ? { w: 60, h: 34 } : { w: DOT_SIZE, h: DOT_SIZE });
const overlap = (a: PlacedPin, b: PlacedPin) =>
  Math.abs(a.x - b.x) < (box(a).w + box(b).w) / 2 && Math.abs(a.y - b.y) < (box(a).h + box(b).h) / 2;

const everyone = (out: PlacedPin[]) => out.flatMap((p) => [p.id, ...p.others]).sort();

test("the better-ranked home keeps its label", () => {
  const out = layoutPins([at("b", 2, 110, 100), at("a", 1, 100, 100)], null);
  expect(Object.fromEntries(out.map((p) => [p.id, p.mode]))).toEqual({ a: "label", b: "dot" });
});

test("the selected home always keeps its label and its place", () => {
  const out = layoutPins([at("a", 1, 100, 100), at("b", 2, 110, 100)], "b");
  expect(out.find((p) => p.id === "b")).toEqual({ id: "b", x: 110, y: 100, mode: "label", others: [] });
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
  expect(everyone(out)).toEqual(pins.map((p) => p.id).sort());
  for (const a of out) for (const b of out) if (a !== b) expect(overlap(a, b)).toBe(false);
});

test("no pin strays from its home or leaves the map, and homes without room join a group", () => {
  // 60 homes in a space for about 20, in the corner of the map
  const pins = Array.from({ length: 60 }, (_, i) => at(`h${i}`, i + 1, 40 + ((i * 37) % 120), 30 + ((i * 53) % 90)));
  const area = { left: 0, top: 0, right: 400, bottom: 300 };
  const out = layoutPins(pins, "h59", area);
  expect(everyone(out)).toEqual(pins.map((p) => p.id).sort());
  expect(out.find((p) => p.id === "h59")!.mode).toBe("label");
  expect(out.some((p) => p.mode === "group")).toBe(true);
  for (const p of out) {
    const home = pins.find(({ id }) => id === p.id)!;
    expect(Math.hypot(p.x - home.x, p.y - home.y)).toBeLessThanOrEqual(MAX_SHIFT + 0.001);
    if (p.mode !== "label") {
      expect(p.x - DOT_SIZE / 2).toBeGreaterThanOrEqual(area.left);
      expect(p.y - DOT_SIZE / 2).toBeGreaterThanOrEqual(area.top);
    }
  }
  for (const a of out) for (const b of out) if (a !== b) expect(overlap(a, b)).toBe(false);
});

test("the match label shows a dash without a score, and the name always says everything", () => {
  const home = { ...rent[0], match_pct: null };
  expect(pinText(home, "match")).toBe("–");
  expect([pinText(rent[0], "rank"), pinText(rent[0], "price"), pinText(rent[0], "match")]).toEqual(["1", "$2,650", "97%"]);
  expect(pinName(home)).toBe(`Number 1, ${addressParts(home).street}, ${formatPrice(home.price, "for_rent")}, no match score`);
  expect(pinName(rent[0])).toMatch(/, 97% match$/);
  expect(pinText({ ...home, price: null }, "price")).toBe("–");
  expect(pinName({ ...home, price: null })).toContain(", Price not given, ");
});
