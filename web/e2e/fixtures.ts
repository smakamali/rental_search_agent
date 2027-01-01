import AxeBuilder from "@axe-core/playwright";
import { expect, type Locator, type Page } from "@playwright/test";

export { expect, test } from "@playwright/test";

export async function expectAccessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

/** The pin label control. The form has a "Rent" choice too, so look inside this one. */
export const pinLabels = (page: Page) => page.getByLabel("Pin labels");

/** On a phone the search form opens from its summary line. On a laptop it is always there. */
export async function openForm(page: Page) {
  const summary = page.getByRole("button", { name: /^Change search/ });
  await page.getByRole("heading", { level: 1 }).waitFor({ state: "attached" });
  if ((page.viewportSize()?.width ?? 0) < 760) await summary.click();
}

/** Names of the pins that something else on the page lies over. */
export const coveredPins = (pins: Locator) =>
  pins.evaluateAll((all) =>
    all.flatMap((pin) => {
      pin.scrollIntoView({ block: "center" });
      const { x, y, width, height } = pin.getBoundingClientRect();
      const top = document.elementFromPoint(x + width / 2, y + height / 2);
      return top && pin.contains(top) ? [] : [pin.getAttribute("aria-label")];
    }),
  );
