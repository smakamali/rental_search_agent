import { expect, expectAccessible, test } from "./fixtures";

test("the shell uses the Graphite theme", async ({ page, baseURL }) => {
  const other: string[] = [];
  page.on("request", (r) => {
    if (!r.url().startsWith(baseURL!)) other.push(r.url());
  });
  await page.goto("/search");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Find a home");
  const body = await page.evaluate(() => {
    const s = getComputedStyle(document.body);
    return [s.color, s.backgroundColor, s.fontSize, s.fontFamily];
  });
  expect(body.slice(0, 3)).toEqual(["rgb(23, 25, 28)", "rgb(255, 255, 255)", "16px"]);
  expect(body[3]).toContain("Figtree");
  expect(await page.evaluate(() => document.fonts.ready.then(() => document.fonts.check("16px 'Figtree Variable'")))).toBe(true);
  expect(other).toEqual([]);
  await expectAccessible(page);
});
