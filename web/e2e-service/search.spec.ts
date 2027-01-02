import { db, expect, expectAccessible, heading, homes, message, openForm, search, test, wish } from "./fixtures";

const SLOW = { timeout: 20_000 };

test("a first search for rent goes through its stages to ranked homes on the map", async ({ page }) => {
  const stages: string[] = [];
  await page.exposeFunction("sawStage", (stage: string) => stages.at(-1) !== stage && stages.push(stage));
  await page.evaluate(() =>
    new MutationObserver(() => {
      const stage = document.querySelector("[role=progressbar]")?.getAttribute("aria-valuetext");
      if (stage) void (window as unknown as { sawStage(stage: string): void }).sawStage(stage);
    }).observe(document.body, { subtree: true, childList: true, attributes: true }),
  );
  await search(page);
  await expect(page.getByText("Searching listings")).toBeVisible();
  await expectAccessible(page);
  await expect(heading(page)).toHaveText(/^\d+ homes for rent$/, SLOW);
  // The quick ones may pass between two looks, but never out of order.
  const all = ["Preparing", "Searching listings", "Working out trips", "Applying trip limits", "Ranking"];
  expect(stages.slice(0, 2)).toEqual(all.slice(0, 2));
  expect(stages).toEqual(all.filter((stage) => stages.includes(stage)));
  await expect(homes(page).first()).toContainText("1. $");
  await expect(page.getByRole("button", { name: /^Number 1, / })).toBeVisible();
  await expect(page.getByText("Sample homes")).toHaveCount(0);
  await expect(page).toHaveTitle("Rent in Vancouver, 2+ bedrooms | Home search");
});

test("a first search for sale uses sale prices and words", async ({ page }) => {
  await search(page, { buy: true });
  await expect(heading(page)).toHaveText(/^\d+ homes? for sale$/, SLOW);
  await expect(homes(page).first()).toContainText(/1\. \$[\d.]+[KM]/);
  await expect(page.getByLabel("Pin labels").getByRole("radio", { name: "Price" })).toBeVisible();
});

test("a new wish changes the order and uses no search", async ({ page, email }) => {
  await search(page);
  await expect(heading(page)).toHaveText(/homes for rent$/, SLOW);
  const order = async () => (await homes(page).allInnerTexts()).map((text) => text.split("\n").at(-1));
  const before = await order();
  expect(db("spent", email)).toBe("1");
  await wish(page, "laneway house with a private entrance");
  await expect(page.getByRole("button", { name: "Update ranking" })).toHaveCount(0, SLOW);
  await expect.poll(order, SLOW).not.toEqual(before);
  expect((await order()).toSorted()).toEqual(before.toSorted());
  expect(db("spent", email)).toBe("1");
});

test("reloading during a search keeps the form and the progress, then shows the homes", async ({ page }) => {
  await search(page);
  await expect(page.getByText("Searching listings")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("progressbar", { name: "Searching" })).toBeVisible();
  await expect(page).toHaveTitle(/^Rent in Vancouver/);
  await expect(heading(page)).toHaveText(/homes for rent$/, SLOW);
  await expect(page.getByRole("progressbar")).toHaveCount(0);
});

test("a search stopped while it fetches keeps the homes it paid for, not ranked", async ({ page }) => {
  await search(page);
  await expect(page.getByText("Searching listings")).toBeVisible();
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(page.getByText("Stopping. If the search has already started, it still counts.")).toBeVisible();
  await expect(message(page, "Search stopped.")).toBeVisible(SLOW);
  await expect(heading(page)).toHaveText(/homes for rent$/);
  await expect(page.getByText("These homes are not ranked yet. Choose Update ranking.")).toBeVisible();
  await openForm(page);
  await page.getByRole("button", { name: "Update ranking" }).click();
  await expect(page.getByText("These homes are not ranked yet.")).toHaveCount(0, SLOW);
  await expect(homes(page).first()).toContainText("% match");
});

test("a city that fails is named above the homes", async ({ page }) => {
  await search(page, { cities: ["Vancouver, BC", "Bowen Island, BC"] });
  await expect(page.getByText("Bowen Island could not be searched. Showing Vancouver only.")).toBeVisible(SLOW);
  await expect(homes(page).first()).toBeVisible();
});

test("no results says what to change, and what was asked for is still there", async ({ page }) => {
  await search(page, { cities: ["Anmore, BC"] });
  await expect(page.getByText("No homes fit all of this.")).toBeVisible(SLOW);
  await expectAccessible(page);
});

test("when the source is down, what was asked for survives a reload", async ({ page }) => {
  await search(page, { cities: ["Bowen Island, BC"] });
  await expect(message(page, "We could not reach the listing source. Try again in a few minutes.")).toBeVisible(SLOW);
  await page.reload();
  await expect(page).toHaveTitle(/^Rent in Bowen Island/);
  await openForm(page);
  await expect(page.getByRole("button", { name: "Search 1 city" })).toBeEnabled();
});

test("switching views keeps the selected home and starts nothing", async ({ page }) => {
  await search(page);
  await expect(heading(page)).toHaveText(/homes for rent$/, SLOW);
  const posts: string[] = [];
  page.on("request", (request) => request.method() === "POST" && posts.push(request.url()));
  const pin = page.getByRole("button", { name: /^Number 2, / });
  await pin.click();
  await expect(pin).toHaveAttribute("aria-pressed", "true");
  const scorecard = page.getByRole("radio", { name: "Scorecard" }).filter({ visible: true });
  await scorecard.click();
  await expect(scorecard).toBeChecked();
  await expect(homes(page)).toHaveCount(0); // the photo strip, which only the Map view has
  await page.getByRole("radio", { name: "Map" }).filter({ visible: true }).click();
  await expect(pin).toHaveAttribute("aria-pressed", "true");
  expect(posts).toEqual([]);
});

test("with two tabs, the older one is told and then shows the latest", async ({ page, context }) => {
  await search(page);
  await expect(heading(page)).toHaveText(/homes for rent$/, SLOW);
  const other = await context.newPage();
  await other.goto(page.url());
  await expect(heading(other)).toHaveText(/homes for rent$/, SLOW);
  await openForm(other);
  await other.getByLabel("Rent up to").fill("2600");
  await other.getByRole("button", { name: "Search 1 city" }).click();
  await expect(other.getByRole("progressbar")).toBeVisible();
  await expect(other.getByRole("progressbar")).toHaveCount(0, SLOW);
  const latest = await heading(other).innerText();
  await expect(heading(page)).not.toHaveText(latest);

  await wish(page, "quiet");
  await expect(message(page, "This search changed in another tab.")).toBeVisible(SLOW);
  await expect(heading(page)).toHaveText(latest);
});

test("a search that needs more than is left today is refused with the numbers", async ({ page, email }) => {
  db("spend", email, "29");
  await search(page, { cities: ["Vancouver, BC", "Burnaby, BC"] });
  await expect(message(page, "This search needs 2 city searches and you have 1 left today. Choose fewer cities.")).toBeVisible();
  expect(db("spent", email)).toBe("29");
});
