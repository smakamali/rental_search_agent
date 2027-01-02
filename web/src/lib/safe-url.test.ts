import { expect, test } from "vitest";
import { listingUrl, photoUrl } from "./safe-url";

test.each([
  ["https://www.realtor.ca/x", true],
  ["https://realtor.ca/x", true],
  ["http://www.realtor.ca/x", false],
  ["https://realtor.ca.evil.com/", false],
  ["https://user@www.realtor.ca:8443/x", false],
  ["javascript:alert(1)", false],
  ["", false],
])("listing url %s", (raw, ok) => expect(listingUrl(raw) !== null).toBe(ok));

test.each([
  ["https://cdn.realtor.ca/a.jpg", true],
  ["/sample/one.jpg", true],
  ["//evil.example/one.jpg", false],
  ["/sample/../api/x", false],
  ["https://www.realtor.ca/a.jpg", false],
  [null, false],
])("photo %s", (raw, ok) => expect(photoUrl(raw) !== null).toBe(ok));

test("links still work on browsers without URL.parse", () => {
  const { parse } = URL;
  Object.assign(URL, { parse: undefined });
  try {
    expect(listingUrl("https://www.realtor.ca/x")).toBe("https://www.realtor.ca/x");
    expect(listingUrl("not a link")).toBeNull();
  } finally {
    Object.assign(URL, { parse });
  }
});
