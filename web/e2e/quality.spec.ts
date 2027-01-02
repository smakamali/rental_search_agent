import type { Page } from "@playwright/test";
import { coveredPins, expect, expectAccessible, openForm, test } from "./fixtures";

const scorecard = (page: Page) => page.getByRole("radio", { name: "Scorecard" });
const SAMPLES = ["rent", "buy", "new", "empty", "partial", "down", "limit", "100"].map((name) => `/search/sample-${name}`);

for (const path of ["/search", "/search/nope", ...SAMPLES]) {
  test(`anyone can use ${path}`, async ({ page }) => {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeAttached();
    await expectAccessible(page);
    if (!path.includes("sample-")) return;
    await scorecard(page).click();
    await expectAccessible(page);
  });
}

test("anyone can use the open details, form and menus", async ({ page }) => {
  await page.goto("/search/sample-buy/listing/sample-sale-8");
  await expect(page.getByRole("region", { name: "Listing details" })).toBeVisible();
  await expectAccessible(page);
  await page.keyboard.press("Escape");
  await openForm(page);
  await page.getByRole("button", { name: /^More/ }).click();
  await expectAccessible(page);
  await page.getByRole("combobox", { name: "Baths" }).click();
  await expect(page.getByRole("listbox")).toBeVisible();
  await expectAccessible(page);
});

test("everything can be done from the keyboard", async ({ page, isMobile }) => {
  test.skip(isMobile, "phones have no Tab key");
  async function tabTo(name: RegExp, role: string) {
    for (let i = 0; i < 80; i++) {
      await page.keyboard.press("Tab");
      const found = page.getByRole(role as "button", { name }).filter({ visible: true });
      if ((await found.count()) && (await found.first().evaluate((el) => el === document.activeElement))) return;
    }
    throw new Error(`Tab never reached ${name}`);
  }
  await page.goto("/search");
  await page.getByRole("link", { name: "Homes to rent", exact: true }).waitFor(); // the list loads after the page
  await tabTo(/^Homes to rent$/, "link");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1 }).filter({ visible: true })).toHaveText("12 homes for rent");

  await tabTo(/^Map$/, "radio");
  await page.keyboard.press("ArrowRight");
  await expect(scorecard(page)).toBeChecked();

  await tabTo(/Vanness Ave/, "button");
  await page.keyboard.press("Enter");
  const details = page.getByRole("region", { name: "Listing details" });
  await expect(details.getByRole("heading", { level: 2 })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(details).toBeHidden();
  await expect(page.getByRole("row", { name: /Vanness Ave/ }).getByRole("button")).toBeFocused();

  await page.getByRole("radio", { name: "Rent", exact: true }).first().focus();
  await tabTo(/^Rent up to/, "textbox");
  await page.keyboard.press("Control+A");
  await page.keyboard.type("2600");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("progressbar")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 }).filter({ visible: true })).not.toHaveText("12 homes for rent", { timeout: 8000 });
});

/** Text that is outside the screen and cannot be scrolled to, or is cut by a box too small for it. */
const cutOff = (page: Page) =>
  page.evaluate(() => {
    const bad: string[] = [];
    if (document.documentElement.scrollWidth > innerWidth) bad.push(`page is ${document.documentElement.scrollWidth} wide`);
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const el = node.parentElement!;
      if (!node.textContent!.trim() || !el.checkVisibility({ visibilityProperty: true }) || el.closest(".sr-only, [role=status], textarea, script, style, .truncate")) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      const text = range.getBoundingClientRect();
      for (let box: HTMLElement | null = el; box; box = box.parentElement) {
        const { overflowX, overflowY, position } = getComputedStyle(box);
        const edge = box.getBoundingClientRect();
        const scrolls = /auto|scroll/;
        if (scrolls.test(overflowX) && box.scrollWidth > box.clientWidth) break;
        if (overflowX !== "visible" && (text.right > edge.right + 1 || text.left < edge.left - 1)) bad.push(`sideways: ${node.textContent}`);
        if (scrolls.test(overflowY) && box.scrollHeight > box.clientHeight) break;
        if (overflowY !== "visible" && (text.bottom > edge.bottom + 1 || text.top < edge.top - 1)) bad.push(`up or down: ${node.textContent}`);
        if (position === "fixed") break;
      }
    }
    return [...new Set(bad)];
  });

for (const [name, width, height, zoom] of [
  ["a 320 px wide screen", 320, 640, "100%"],
  ["text at 200% on a laptop", 1280, 800, "200%"],
  ["text at 200% on a phone", 412, 840, "200%"],
] as const) {
  test(`nothing is cut off on ${name}`, async ({ page, isMobile }) => {
    test.skip(isMobile, "sizes are set here");
    await page.setViewportSize({ width, height });
    await page.addInitScript((size) => addEventListener("DOMContentLoaded", () => (document.documentElement.style.fontSize = size)), zoom);
    const states = ["/search", "/search/sample-rent", "/search/sample-new", "/search/sample-partial", "/search/sample-rent/listing/sample-rent-2"];
    for (const path of states) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeAttached();
      expect(await cutOff(page), path).toEqual([]);
    }
    await page.goto("/search/sample-rent");
    await expect(page.getByRole("button", { name: /^Number 1,/ })).toBeVisible();
    const map = (await page.getByRole("region", { name: "Map" }).boundingBox())!;
    expect(map.height, "room for the map").toBeGreaterThan(220);
    const pins = page.getByRole("button", { name: /^Number \d+,/ });
    expect(await coveredPins(pins), "pins under something else").toEqual([]);
    const spilling = await pins.evaluateAll((all) =>
      all.flatMap((pin) => {
        const range = document.createRange();
        range.selectNodeContents(pin);
        return range.getBoundingClientRect().height > pin.getBoundingClientRect().height ? [pin.textContent] : [];
      }),
    );
    expect(spilling, "numbers outside their pins").toEqual([]);
    const card = page.getByRole("region", { name: "Selected home" });
    if (await card.isVisible()) expect(await card.evaluate((el) => el.scrollWidth - el.clientWidth), "card").toBeLessThanOrEqual(0);
    await scorecard(page).click();
    expect(await cutOff(page), "scorecard").toEqual([]);
    await openForm(page);
    await page.getByRole("button", { name: "More" }).click();
    expect(await cutOff(page), "form").toEqual([]);
  });
}

test("no text is under 13 px", async ({ page }) => {
  for (const path of ["/search", ...SAMPLES, "/search/sample-rent/listing/sample-rent-2"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeAttached();
    const small = await page.evaluate(() =>
      [...document.querySelectorAll<HTMLElement>("body *")]
        .filter((el) => [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent!.trim()) && el.checkVisibility() && parseFloat(getComputedStyle(el).fontSize) < 13)
        .map((el) => el.textContent),
    );
    expect(small, path).toEqual([]);
  }
});

test("nothing moves by itself when reduced motion is asked for", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/search/sample-rent");
  await expect(page.getByRole("button", { name: /^Number 11,/ })).toBeVisible();
  const [soon, later] = await page.evaluate(async () => {
    const list = document.querySelector('[aria-label="Homes"]')!;
    const frame = () => new Promise(requestAnimationFrame);
    document.querySelector<HTMLElement>('[aria-label^="Number 11,"]')!.click();
    for (let i = 0; i < 3; i++) await frame();
    const soon = list.scrollLeft;
    await new Promise((done) => setTimeout(done, 700));
    return [soon, list.scrollLeft];
  });
  expect(later).toBeGreaterThan(0);
  expect(soon).toBe(later);
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
});
