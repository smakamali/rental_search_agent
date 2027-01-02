import { expect, test } from "vitest";
import { decode } from "./polyline";

test("reads Google's own example", () => {
  expect(decode("_p~iF~ps|U_ulLnnqC_mqNvxq`@")).toEqual([
    { lat: 38.5, lng: -120.2 },
    { lat: 40.7, lng: -120.95 },
    { lat: 43.252, lng: -126.453 },
  ]);
  expect(decode("")).toEqual([]);
});

test("a line that is cut short gives the points it has", () => {
  expect(decode("_p~iF~ps|U_ulL")).toEqual([{ lat: 38.5, lng: -120.2 }]);
});
