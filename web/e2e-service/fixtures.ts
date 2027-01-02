import { execFileSync } from "node:child_process";
import { expect, type Page, test as base } from "@playwright/test";
import { openForm } from "../e2e/fixtures";

export { expect, expectAccessible, openForm } from "../e2e/fixtures";

export const db = (...args: string[]) =>
  execFileSync(process.env.PYTHON ?? "python", ["e2e-service/db.py", ...args], { encoding: "utf8" }).trim();

let count = 0;
/** Someone new, so that tests share nothing. People at example.com are invited. */
export const someone = (domain = "example.com") => `p${Date.now()}-${process.pid}-${++count}@${domain}`;

export async function signIn(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Local sign-in" }).click();
  await page.waitForURL("**/search");
}

export const heading = (page: Page) => page.getByRole("heading", { level: 1 }).filter({ visible: true });
export const homes = (page: Page) => page.getByRole("list", { name: "Homes" }).getByRole("button");
export const message = (page: Page, text: string | RegExp) => page.getByRole("alert").filter({ hasText: text });

/** Fills the form of the open search and presses its button. */
export async function search(page: Page, { cities = ["Vancouver, BC"], buy = false }: { cities?: string[]; buy?: boolean } = {}) {
  await openForm(page);
  if (buy) await page.getByRole("radio", { name: "Buy" }).click();
  const where = page.getByRole("button", { name: /^Where/ });
  await where.click();
  for (const city of cities) {
    await page.getByLabel("Add a city").fill(city);
    await page.keyboard.press("Enter");
  }
  await where.click();
  await page.getByRole("combobox", { name: "Bedrooms", exact: true }).click();
  await page.getByRole("option", { name: "2+ bedrooms" }).click();
  await page.getByRole("button", { name: /^Search \d/ }).click();
}

export async function wish(page: Page, text: string) {
  await openForm(page);
  const more = page.getByRole("button", { name: /^More/ });
  if (!(await page.getByLabel("Anything else").isVisible())) await more.click();
  await page.getByLabel("Anything else").fill(text);
  await page.getByRole("button", { name: "Update ranking" }).click();
}

/** `page` is signed in as `email`, with a new search open. */
export const test = base.extend<{ email: string }>({
  email: async ({}, provide) => provide(someone()),
  page: async ({ page, email }, provide) => {
    await signIn(page, email);
    await page.getByRole("button", { name: "New search" }).click();
    await expect(page.getByText("Choose a city and the number of bedrooms to start.")).toBeVisible();
    await provide(page);
  },
});
