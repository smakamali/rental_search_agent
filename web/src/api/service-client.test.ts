import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { aView } from "@/testing/view";
import type { RunEvent } from "./client";
import { createServiceClient, ServiceError } from "./service-client";

/** What the browser's EventSource does, with the test as the server. */
class FakeSource extends EventTarget {
  static all: FakeSource[] = [];
  static get last() {
    return FakeSource.all.at(-1)!;
  }
  closed = false;
  constructor(readonly url: string) {
    super();
    FakeSource.all.push(this);
  }
  close() {
    this.closed = true;
  }
  open() {
    this.dispatchEvent(new Event("open"));
  }
  send(seq: number, type: string, data: object = {}) {
    this.dispatchEvent(new MessageEvent(type, { data: JSON.stringify(data), lastEventId: String(seq) }));
  }
  drop() {
    this.dispatchEvent(new Event("error"));
  }
}

const json = (body: unknown, status = 200) => Response.json(body, { status });
type Answer = Response | Error;
let routes: Record<string, () => Answer>;
const calls = vi.fn<(input: string, init?: RequestInit) => void>();
const posts = () => calls.mock.calls.filter(([, init]) => init?.method === "POST");

beforeEach(() => {
  vi.useFakeTimers();
  FakeSource.all = [];
  calls.mockClear();
  routes = {
    "POST /api/searches/s1/runs": () => json({ run_id: "r1" }, 202),
    "GET /api/searches/s1": () => json(aView({ version: 5 })),
    "GET /api/me": () => json({ access: "invited", email: "a@x.com", name: "", picture_url: "" }),
  };
  vi.stubGlobal("EventSource", FakeSource);
  vi.stubGlobal("fetch", async (input: string, init?: RequestInit) => {
    calls(input, init);
    const answer = (routes[`${init?.method ?? "GET"} ${input}`] ?? (() => json({ code: "not_found" }, 404)))();
    if (answer instanceof Error) throw answer;
    return answer;
  });
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

/** Collects what a run says, without waiting for its end. */
function watch(events: AsyncIterable<RunEvent>) {
  const seen: RunEvent[] = [];
  const done = (async () => {
    for await (const event of events) seen.push(event);
  })();
  return { seen, done, types: () => seen.map((event) => (event.type === "stage" ? event.stage : event.type)) };
}
const settle = (ms = 0) => vi.advanceTimersByTimeAsync(ms);
const search = (signal?: AbortSignal) => createServiceClient().run(aView(), { ...aView().criteria, budget_max: 2500 }, "search", signal);

test("a run posts once with a key and the version it was based on", async () => {
  watch(search());
  await settle();
  expect(posts()).toHaveLength(1);
  const [, init] = posts()[0];
  expect(JSON.parse(init!.body as string)).toEqual({ action: "search", criteria: { ...aView().criteria, budget_max: 2500 }, base_version: 4 });
  expect(new Headers(init!.headers).get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/);
  watch(search());
  await settle();
  expect(new Headers(posts()[1][1]!.headers).get("Idempotency-Key")).not.toBe(new Headers(init!.headers).get("Idempotency-Key"));
});

test("a request that got lost is sent again with the same key", async () => {
  const answers: Answer[] = [new TypeError("Failed to fetch"), json({ run_id: "r1" }, 202)];
  routes["POST /api/searches/s1/runs"] = () => answers.shift()!;
  const { types } = watch(search());
  await settle(1000);
  const keys = posts().map(([, init]) => new Headers(init!.headers).get("Idempotency-Key"));
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBe(keys[1]);
  expect(types()).toEqual(["started"]);
});

test("a finished run gives the search as it is now", async () => {
  const { seen, types, done } = watch(search());
  await settle();
  expect(FakeSource.last.url).toBe("/api/runs/r1/events?after=0");
  FakeSource.last.open();
  FakeSource.last.send(1, "run_started");
  FakeSource.last.send(2, "stage", { stage: "search" });
  FakeSource.last.send(3, "run_finished");
  await done;
  expect(types()).toEqual(["started", "search", "finished"]);
  expect(seen.at(-1)).toMatchObject({ view: { version: 5 } });
  expect(FakeSource.last.closed).toBe(true);
});

test("a failed run says why and gives the search too", async () => {
  const { seen, done } = watch(search());
  await settle();
  FakeSource.last.send(3, "run_failed", { code: "worker_lost" });
  await done;
  expect(seen.at(-1)).toMatchObject({ type: "failed", failure: { code: "worker_lost", runId: "r1" }, view: { version: 5 } });
});

test.each([
  [409, { code: "stale" }, { code: "stale" }],
  [429, { code: "limit_reached", scope: "user", needed: 5, left: 2 }, { code: "limit_reached", scope: "user", needed: 5, left: 2 }],
  [503, { code: "paused" }, { code: "paused" }],
  [401, { code: "signed_out" }, { code: "signed_out" }],
  [403, { code: "not_invited" }, { code: "signed_out" }],
  [500, { code: "internal" }, { code: "internal" }],
  [422, { code: "invalid" }, { code: "internal" }],
])("an answer of %i %o ends the run", async (status, body, failure) => {
  routes["POST /api/searches/s1/runs"] = () => json(body, status);
  const { seen, done } = watch(search());
  await done;
  expect(seen).toMatchObject([{ type: "failed", failure: { ...failure, runId: null }, view: { version: 5 } }]);
  expect(FakeSource.all).toHaveLength(0);
});

test("busy follows the run that is already going", async () => {
  routes["POST /api/searches/s1/runs"] = () => json({ code: "busy", run_id: "r0" }, 409);
  const { seen } = watch(search());
  await settle();
  expect(seen).toEqual([{ type: "started", runId: "r0" }]);
  expect(FakeSource.last.url).toBe("/api/runs/r0/events?after=0");
});

const following = () => watch(createServiceClient().follow(aView({ active_run: { id: "r1", action: "search", message: null } })));

test("a dropped connection says so and carries on from the last event", async () => {
  const { types, done } = following();
  await settle();
  FakeSource.last.open();
  FakeSource.last.send(3, "stage", { stage: "commute" });
  FakeSource.last.drop();
  await settle(1000);
  expect(FakeSource.all).toHaveLength(2);
  expect(FakeSource.all[0].closed).toBe(true);
  expect(FakeSource.last.url).toBe("/api/runs/r1/events?after=3");
  expect(types()).toEqual(["started", "commute", "reconnecting"]);
  FakeSource.last.open();
  await settle();
  expect(types().at(-1)).toBe("commute"); // no longer reconnecting
  FakeSource.last.send(4, "run_finished");
  await done;
  expect(types().at(-1)).toBe("finished");
});

test("a connection the browser gives up on is opened again after 1, 2, 4 then 10 seconds", async () => {
  following();
  await settle();
  for (const [seconds, opened] of [[1, 2], [2, 3], [4, 4], [10, 5], [10, 6]]) {
    FakeSource.last.drop();
    await settle(seconds * 1000 - 1);
    expect(FakeSource.all).toHaveLength(opened - 1);
    await settle(1);
    expect(FakeSource.all).toHaveLength(opened);
  }
});

test("after two minutes without a connection it stops and says so", async () => {
  const { seen, types } = following();
  routes["GET /api/searches/s1"] = () => new TypeError("Failed to fetch");
  for (let second = 0; second < 140; second++) {
    await settle(1000);
    if (!FakeSource.last.closed) FakeSource.last.drop();
  }
  expect(types().filter((type) => type === "reconnecting")).toHaveLength(1);
  expect(seen.at(-1)).toEqual({ type: "failed", failure: { code: "connection_lost", runId: "r1" }, view: null });
});

test.each(["run_finished", "run_failed"])("when the connection drops at %s, the homes are asked for until they come", async (name) => {
  const { seen, types, done } = following();
  await settle();
  routes["GET /api/searches/s1"] = () => new TypeError("Failed to fetch");
  FakeSource.last.send(4, name, name === "run_failed" ? { code: "cancelled" } : {});
  await settle(5000);
  expect(types()).toEqual(["started", "reconnecting"]);
  routes["GET /api/searches/s1"] = () => json(aView({ version: 5 }));
  await settle(4000);
  await done;
  expect(seen.at(-1)).toMatchObject({ type: name.slice(4), view: { version: 5 } });
});

test("homes that never come after a finished run end in a lost connection", async () => {
  const { seen, types } = following();
  await settle();
  routes["GET /api/searches/s1"] = () => json({ code: "internal" }, 500);
  FakeSource.last.send(4, "run_finished");
  await settle(140_000);
  expect(types()).toEqual(["started", "reconnecting", "failed"]);
  expect(seen.at(-1)).toMatchObject({ failure: { code: "connection_lost", runId: "r1" }, view: null });
});

test("someone signed out while the connection is down is told so", async () => {
  const { seen, done } = following();
  await settle();
  routes["GET /api/me"] = () => json({ code: "signed_out" }, 401);
  FakeSource.last.drop();
  await settle(1000);
  await done;
  expect(seen.at(-1)).toMatchObject({ type: "failed", failure: { code: "signed_out" } });
});

test("leaving the page closes the connection", async () => {
  const leave = new AbortController();
  const { types, done } = watch(search(leave.signal));
  await settle();
  leave.abort();
  await done;
  expect(FakeSource.last.closed).toBe(true);
  expect(types()).toEqual(["started"]);
});

test("a search that does not exist is null, and other trouble is an error", async () => {
  const client = createServiceClient();
  expect(await client.get("nope")).toBeNull();
  routes["GET /api/searches/s1"] = () => new Response("Internal Server Error", { status: 500 });
  await expect(client.get("s1")).rejects.toEqual(new ServiceError(500, { code: "internal" }));
});

test("cancel and create", async () => {
  routes["POST /api/runs/r1/cancel"] = () => json(null, 202);
  routes["POST /api/searches"] = () => json({ id: "s9" });
  const client = createServiceClient();
  await client.cancel("r1");
  expect(await client.create()).toBe("s9");
});

// --- The assistant, and single homes --------------------------------------

const client = createServiceClient();

test("a message is sent with its key, and its answer comes in pieces", async () => {
  routes["POST /api/searches/s1/messages"] = () => json({ run_id: "r2" }, 202);
  const answer = watch(client.send(aView(), { questionId: "q1", selected: ["Burnaby"] }));
  await settle();
  expect(JSON.parse(posts()[0][1]!.body as string)).toEqual({ selected: ["Burnaby"], question_id: "q1", base_version: 4 });
  const source = FakeSource.last;
  source.open();
  source.send(1, "run_started");
  source.send(2, "tool_start", { seq: 1, label: "Searching listings" });
  source.send(3, "tool_end", { seq: 1, ok: true });
  source.send(4, "text_delta", { text: "Here" });
  source.send(5, "text_reset");
  source.send(6, "run_finished");
  await settle();
  await answer.done;
  expect(answer.seen.slice(1, -1)).toEqual([
    { type: "step", seq: 1, label: "Searching listings" },
    { type: "stepDone", seq: 1, ok: true },
    { type: "text", text: "Here" },
    { type: "textReset" },
  ]);
  expect(answer.types().at(-1)).toBe("finished");
});

test("a message does not take the run of another tab for its own", async () => {
  routes["POST /api/searches/s1/messages"] = () => json({ code: "busy", run_id: "r9" }, 409);
  const answer = watch(client.send(aView(), { text: "Hi" }));
  await settle();
  await answer.done;
  expect(FakeSource.all).toHaveLength(0);
  expect(answer.seen).toMatchObject([{ type: "failed", failure: { code: "busy", runId: null } }]);
});

const SUMMARY = { text: "Bright.", matches: [], gaps: [] };
const ASK = "POST /api/searches/s1/listings/mls%201/summary";

test("a summary that is there is not waited for", async () => {
  routes[ASK] = () => json({ summary: SUMMARY, run_id: null });
  await expect(client.summary("s1", "mls 1")).resolves.toEqual(SUMMARY);
  expect(FakeSource.all).toHaveLength(0);
});

test("a summary that is being written is asked for again when it is done", async () => {
  let written = false;
  routes[ASK] = () => json(written ? { summary: SUMMARY, run_id: null } : { summary: null, run_id: "r3" });
  const summary = client.summary("s1", "mls 1");
  await settle();
  written = true;
  FakeSource.last.send(1, "run_finished");
  await settle();
  await expect(summary).resolves.toEqual(SUMMARY);
  expect(FakeSource.last.closed).toBe(true);
});

test("a summary or a route that fails says why, and is not asked for again", async () => {
  routes[ASK] = () => json({ summary: null, run_id: "r3" });
  const failed = expect(client.summary("s1", "mls 1")).rejects.toMatchObject({ failure: { code: "assistant_unavailable" } });
  await settle();
  FakeSource.last.send(1, "run_failed", { code: "assistant_unavailable" });
  await settle();
  await failed;
  expect(posts()).toHaveLength(1);
  routes["POST /api/searches/s1/listings/mls%201/route"] = () => json({ code: "route_unavailable" }, 502);
  await expect(client.route("s1", "mls 1", "Work|transit")).rejects.toMatchObject({ failure: { code: "route_unavailable" } });
});
