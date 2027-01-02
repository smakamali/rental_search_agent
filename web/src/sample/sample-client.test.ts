import { expect, test } from "vitest";
import type { RunEvent, SearchClient } from "@/api/client";
import type { Criteria } from "@/api/types";
import { createSampleClient } from "./sample-client";

async function runSample(client: SearchClient, id: string, change: Partial<Criteria>) {
  const view = (await client.get(id))!;
  const seen: RunEvent[] = [];
  for await (const event of client.run(view, { ...view.criteria, ...change }, "search")) seen.push(event);
  return seen;
}

test("a run reports five stages, then the result", async () => {
  const seen = await runSample(createSampleClient({ stageMs: 0 }), "sample-rent", { budget_max: 2600 });
  expect(seen.map((e) => (e.type === "stage" ? e.stage : e.type))).toEqual(["started", "prepare", "search", "commute", "limits", "rank", "finished"]);
  const { view } = seen.at(-1) as Extract<RunEvent, { type: "finished" }>;
  expect(view.homes!.length).toBeGreaterThan(2);
  expect(view.homes!.every((h) => h.price! <= 2600)).toBe(true);
  expect(view.homes!.map((h) => h.rank)).toEqual(view.homes!.map((_, i) => i + 1));
  expect(view.homes![0].score_breakdown!.checklist[0]).toMatchObject({ id: "budget", required: "$2,600", status: "met" });
});

test("the finished search is what opens next time", async () => {
  const client = createSampleClient({ stageMs: 0 });
  await runSample(client, "sample-rent", { listing_type: "for_sale", budget_max: 900000 });
  expect((await client.get("sample-rent"))!.homes!.every((h) => h.listing_type === "for_sale")).toBe(true);
});

test.each([
  ["sample-down", "source_unavailable"],
  ["sample-limit", "limit_reached"],
])("%s fails and keeps its homes", async (id, code) => {
  const client = createSampleClient({ stageMs: 0 });
  const before = (await client.get(id))!.homes;
  expect((await runSample(client, id, { budget_max: 2500 })).at(-1)).toMatchObject({ type: "failed", failure: { code } });
  expect((await client.get(id))!.homes).toEqual(before);
});

test("a limit does not stop a re-rank", async () => {
  const seen = await runSample(createSampleClient({ stageMs: 0 }), "sample-limit", { qualitative_preferences: "quiet" });
  expect(seen).toMatchObject([{ type: "started" }, { type: "stage", stage: "rank" }, { type: "finished" }]);
});

test("a search that is stopped keeps its homes", async () => {
  const client = createSampleClient({ stageMs: 0 });
  const view = (await client.get("sample-rent"))!;
  const seen: RunEvent[] = [];
  for await (const event of client.run(view, { ...view.criteria, budget_max: 2500 }, "search")) {
    seen.push(event);
    if (event.type === "started") await client.cancel(event.runId);
  }
  expect(seen.at(-1)).toMatchObject({ type: "failed", failure: { code: "cancelled" } });
  expect((await client.get("sample-rent"))!.homes).toEqual(view.homes);
});

test("there are 100 homes with their own ids", async () => {
  const homes = (await createSampleClient().get("sample-100"))!.homes!;
  expect(new Set(homes.map((h) => h.id)).size).toBe(100);
  expect(homes.map((h) => h.rank)).toEqual(homes.map((_, i) => i + 1));
});
