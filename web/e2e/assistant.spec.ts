import type { Page } from "@playwright/test";
import { expect, expectAccessible, openForm, test } from "./fixtures";

const heading = (page: Page) => page.getByRole("heading", { level: 1 }).filter({ visible: true });
const toggle = (page: Page) => page.getByRole("button", { name: /^Assistant/ }).filter({ visible: true });
const panel = (page: Page) => page.getByRole("region", { name: "Assistant", exact: true });
const box = (page: Page) => page.getByRole("textbox", { name: "Message" });
const close = (page: Page) => panel(page).getByRole("button", { name: /^(Close assistant|Back to homes)$/ }).filter({ visible: true });

async function say(page: Page, text: string) {
  await box(page).fill(text);
  await page.keyboard.press("Enter");
}

test("asking for a change shows the work, the answer, and the new homes", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await toggle(page).click();
  await expectAccessible(page);
  await say(page, "Up to $2,500");
  await expect(panel(page).getByText("Searching listings").first()).toBeVisible();
  const log = page.getByRole("log");
  await expect(log).toContainText(/\d homes fit/, { timeout: 8000 });
  await expect(log).toContainText("Search changed. Rent up to $2,500.");
  await expectAccessible(page);
  await close(page).click();
  await expect(toggle(page)).toBeFocused();
  await expect(heading(page)).not.toHaveText("12 homes for rent");
  await openForm(page);
  await expect(page.getByRole("textbox", { name: /^Rent up to/ })).toHaveValue("2,500");
});

test("a question is answered with a press, and a narrowed list says so", async ({ page }) => {
  await page.goto("/search/sample-rent");
  await toggle(page).click();
  await say(page, "Help me choose");
  await panel(page).getByRole("button", { name: "A low price" }).click();
  await expect(page.getByRole("log")).toContainText("You answered: A low price");
  await expect(page.getByRole("log")).toContainText("This is a sample", { timeout: 8000 });
  await say(page, "Show only homes with parking");
  await expect(page.getByRole("log")).toContainText("of them have parking", { timeout: 8000 });
  await close(page).click();
  await expect(page.getByText("Narrowed by the assistant: homes with parking only.")).toBeVisible();
});

test("a message that fails is back in the box", async ({ page }) => {
  await page.goto("/search/sample-down");
  await toggle(page).click();
  await say(page, "Cheaper");
  await expect(panel(page).getByRole("alert")).toContainText("Your message is back in the box.");
  await expect(box(page)).toHaveValue("Cheaper");
});

test("details lie over the assistant on a laptop, and closing them brings it back", async ({ page, isMobile }) => {
  test.skip(isMobile, "On a phone the assistant covers the homes");
  await page.goto("/search/sample-rent");
  await toggle(page).click();
  await box(page).fill("Half a thought");
  await page.getByRole("link", { name: "See details" }).click();
  await expect(page.getByRole("region", { name: "Listing details" })).toBeVisible();
  await expect(panel(page)).toBeHidden();
  await page.getByRole("button", { name: "Close details" }).click();
  await expect(box(page)).toHaveValue("Half a thought");
});

test("on a phone the assistant fills the screen", async ({ page, isMobile }) => {
  test.skip(!isMobile);
  await page.goto("/search/sample-new");
  await toggle(page).click();
  const { width, height } = page.viewportSize()!;
  const at = (await panel(page).boundingBox())!;
  expect([Math.round(at.width), Math.round(at.height)]).toEqual([width, height]);
  await expect(box(page)).toBeInViewport();
  await expect(box(page)).not.toBeFocused(); // or the keyboard would cover the ideas
});
