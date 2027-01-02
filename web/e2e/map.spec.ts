import { coveredPins, expect, expectAccessible, pinLabels, test } from "./fixtures";

test("pins change label and are remembered", async ({ page }) => {
  await page.goto("/search/sample-buy");
  const first = page.getByRole("button", { name: /^Number 1,/ });
  await expect(first).toHaveText("1");
  await pinLabels(page).getByRole("radio", { name: "Price" }).click();
  await expect(first).toHaveText(/^\$\d{3}K$|^\$1(\.\d+)?M$/);
  await pinLabels(page).getByRole("radio", { name: "Match score" }).click();
  await expect(first).toHaveText(/^\d+%$/);
  await page.reload();
  await expect(first).toHaveText(/^\d+%$/);
});

test("homes without a location are counted", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await expect(page.getByText("11 of 12 on map")).toBeVisible();
  await expect(pinLabels(page).getByRole("radio", { name: "Rent" })).toBeVisible();
});

test("arrow keys move between pins in rank order", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await page.getByRole("button", { name: /^Number 1,/ }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("button", { name: /^Number 2,/ })).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByRole("button", { name: /^Number 1,/ })).toBeFocused();
});

for (const label of ["Rank", "Rent", "Match score"]) {
  test(`100 homes all stay on the map and within reach: ${label}`, async ({ page }) => {
    await page.goto("/search/sample-100");
    await pinLabels(page).getByRole("radio", { name: label }).click();
    const pins = page.getByRole("region", { name: "Map" }).getByRole("button", { name: /^Number \d+,|more homes? near/ });
    expect(await coveredPins(pins)).toEqual([]);
    const map = (await page.getByRole("region", { name: "Map" }).boundingBox())!;
    const boxes = await pins.evaluateAll((all) => all.map((pin) => pin.getBoundingClientRect().toJSON() as DOMRect));
    for (const box of boxes) {
      expect(box.left).toBeGreaterThanOrEqual(map.x);
      expect(box.right).toBeLessThanOrEqual(map.x + map.width);
      expect(box.bottom).toBeLessThanOrEqual(map.y + map.height);
    }
    const names = await pins.evaluateAll((all) => all.map((pin) => pin.getAttribute("aria-label")!));
    const grouped = names.map((name) => Number(/^(\d+) more/.exec(name)?.[1] ?? 1));
    expect(grouped.reduce((sum, n) => sum + n, 0)).toBe(92); // the other 8 have no location
  });
}

test("a group opens a list of its homes", async ({ page }) => {
  await page.goto("/search/sample-100");
  await page.getByRole("button", { name: /more homes? near/ }).first().click();
  const list = page.getByRole("dialog", { name: /homes? near/ });
  await expectAccessible(page);
  const home = list.getByRole("button").first();
  const rank = /^(\d+)\./.exec((await home.textContent())!)![1];
  await home.click();
  await expect(list).toBeHidden();
  await expect(page.getByRole("button", { name: new RegExp(`^Number ${rank},`) })).toHaveAttribute("aria-pressed", "true");
});

test("nothing on the map covers a pin", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await expect(page.getByRole("button", { name: /^Number 1,/ })).toBeVisible();
  expect(await coveredPins(page.getByRole("button", { name: /^Number \d+,/ }))).toEqual([]);
});
