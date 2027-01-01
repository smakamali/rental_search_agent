import { expect, test } from "vitest";
import regions from "@/sample/regions.json";
import { eachSearchedOnce } from "./city-picker";

test("places that share one search are offered once", () => {
  const metro = eachSearchedOnce(regions.find((r) => r.name === "Metro Vancouver")!.cities);
  expect(new Set(metro.map((c) => c.search_location)).size).toBe(metro.length);
  expect(metro.filter((c) => c.label.includes("North Vancouver")).map((c) => c.label)).toEqual(["North Vancouver"]);
  expect(metro.map((c) => c.label)).toContain("Township of Langley");
});
