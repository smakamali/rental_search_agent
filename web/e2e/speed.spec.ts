import type { Browser, Page } from "@playwright/test";
import { expect, test } from "./fixtures";

// A mid-range phone on 4G: 9 Mbps, 170 ms, a processor four times slower than this one.
async function slowPhone(browser: Browser, run: (page: Page) => Promise<number>) {
  const times: number[] = [];
  for (let i = 0; i < 3; i++) {
    const page = await (await browser.newContext(test.info().project.use)).newPage(); // nothing cached
    const cdp = await page.context().newCDPSession(page);
    await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 170, downloadThroughput: 9e6 / 8, uploadThroughput: 3e6 / 8 });
    await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
    times.push(await run(page));
    await page.context().close();
  }
  console.log(test.info().title, times.map(Math.round));
  return times.sort((a, b) => a - b)[1];
}

test("100 homes: the first can be tapped within 2.5 seconds", async ({ browser }) => {
  const middle = await slowPhone(browser, async (page) => {
    await page.addInitScript(() => {
      const look = () => {
        const first = document.querySelector('[aria-label="Homes"] button');
        const box = first?.getBoundingClientRect();
        if (box && first!.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2))) Object.assign(window, { ready: performance.now() });
        else requestAnimationFrame(look);
      };
      requestAnimationFrame(look);
    });
    await page.goto("/search/sample-100");
    const time = await page.waitForFunction(() => (window as unknown as { ready?: number }).ready);
    await page.getByRole("list", { name: "Homes" }).getByRole("button").first().tap();
    await expect(page).toHaveURL(/\/listing\//);
    return (await time.jsonValue()) as number;
  });
  expect(middle).toBeLessThan(2500);
});

test("100 Scorecard blocks scroll without a frame over 100 ms", async ({ browser }) => {
  const middle = await slowPhone(browser, async (page) => {
    await page.goto("/search/sample-100");
    await page.getByRole("radio", { name: "Scorecard" }).click();
    await expect(page.getByRole("article")).toHaveCount(100);
    return page.evaluate(async () => {
      const box = document.querySelector("article")!.parentElement!;
      const frame = () => new Promise<number>(requestAnimationFrame);
      for (let i = 0; i < 20; i++) await frame();
      let worst = 0;
      let last = await frame();
      for (let i = 0; i < 180; i++) {
        box.scrollTop += 200;
        const now = await frame();
        worst = Math.max(worst, now - last);
        last = now;
      }
      return worst;
    });
  });
  expect(middle).toBeLessThan(100);
});
