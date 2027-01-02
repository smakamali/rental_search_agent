import type { Failure, FailureCode, RunEvent, SearchClient, Stage } from "./client";
import { request, ServiceError } from "./request";
import type { Me, Region, SearchSummary, SearchView } from "./types";

export { ServiceError };

/** Seconds before each new try to follow a run. The last one repeats. */
const WAITS = [1, 2, 4, 10];
const GIVE_UP_AFTER = 120_000;
const KNOWN: readonly string[] = [
  "source_unavailable",
  "limit_reached",
  "stale",
  "paused",
  "cancelled",
  "not_started",
  "worker_lost",
  "signed_out",
] satisfies FailureCode[];

const toCode = (code: string) => (KNOWN.includes(code) ? code : "internal") as FailureCode;

function toFailure(error: unknown): Failure {
  if (!(error instanceof ServiceError)) return { code: "connection_lost", runId: null };
  if (error.noAccess) return { code: "signed_out", runId: null };
  const { code, scope, needed, left } = error.problem;
  return { code: toCode(code), runId: null, scope: scope ?? undefined, needed: needed ?? undefined, left: left ?? undefined };
}

const wait = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((done) => {
    const timer = setTimeout(done, ms);
    signal?.addEventListener("abort", () => (clearTimeout(timer), done()), { once: true });
  });

const address = (id: string) => `/api/searches/${encodeURIComponent(id)}`;

async function get(id: string): Promise<SearchView | null> {
  try {
    return await request<SearchView>(address(id));
  } catch (error) {
    if (error instanceof ServiceError && error.status === 404) return null;
    throw error;
  }
}

/** Every failure comes with the search as it is now, because homes may have been saved. */
async function failed(searchId: string, failure: Failure): Promise<RunEvent> {
  return { type: "failed", failure, view: await get(searchId).catch(() => null) };
}

type Message = { type: "open" | "lost" | "left" } | { type: "event"; seq: number; name: string; data: { stage?: Stage; code?: string } };

/** One connection to a run's events, until it is lost or the page is left. */
async function* connection(url: string, signal?: AbortSignal): AsyncGenerator<Message> {
  const waiting: Message[] = [];
  let wake = () => {};
  const push = (message: Message) => {
    waiting.push(message);
    wake();
  };
  const source = new EventSource(url);
  const leave = () => push({ type: "left" });
  source.addEventListener("open", () => push({ type: "open" }));
  source.addEventListener("error", () => push({ type: "lost" }));
  for (const name of ["run_started", "stage", "run_finished", "run_failed"]) {
    source.addEventListener(name, (event: MessageEvent<string>) =>
      push({ type: "event", seq: Number(event.lastEventId) || 0, name, data: JSON.parse(event.data) }),
    );
  }
  signal?.addEventListener("abort", leave, { once: true });
  try {
    while (true) {
      const message = waiting.shift();
      if (message) yield message;
      else await new Promise<void>((done) => (wake = done));
    }
  } finally {
    source.close();
    signal?.removeEventListener("abort", leave);
  }
}

/** The search once its run is over. The connection may drop just then, so this asks until there is an answer. */
async function* afterRun(searchId: string, signal?: AbortSignal): AsyncGenerator<RunEvent, { view: SearchView | null; lost?: Failure }> {
  const since = Date.now();
  for (let tries = 0; ; tries++) {
    try {
      return { view: await get(searchId) };
    } catch (error) {
      const noAccess = error instanceof ServiceError && error.noAccess;
      if (noAccess) return { view: null, lost: toFailure(error) };
      if (signal?.aborted || Date.now() - since >= GIVE_UP_AFTER) return { view: null, lost: { code: "connection_lost", runId: null } };
    }
    if (tries === 0) yield { type: "reconnecting" };
    await wait(WAITS[Math.min(tries, WAITS.length - 1)] * 1000, signal);
  }
}

/** The browser would reconnect by itself after some failures and not after others, so this does it for all. */
async function* follow(searchId: string, runId: string, signal?: AbortSignal): AsyncGenerator<RunEvent> {
  let latest: RunEvent = { type: "started", runId };
  let after = 0;
  let lostAt: number | null = null;
  let tries = 0;
  yield latest;
  while (!signal?.aborted) {
    for await (const message of connection(`/api/runs/${encodeURIComponent(runId)}/events?after=${after}`, signal)) {
      if (message.type === "left") return;
      if (message.type === "lost") break;
      if (lostAt !== null) yield latest; // back again
      [lostAt, tries] = [null, 0];
      if (message.type !== "event") continue;
      after = Math.max(after, message.seq);
      if (message.name === "stage") yield (latest = { type: "stage", stage: message.data.stage! });
      if (message.name === "run_failed" || message.name === "run_finished") {
        const { view, lost } = yield* afterRun(searchId, signal);
        if (signal?.aborted) return;
        if (message.name === "run_finished" && view) return yield { type: "finished", view };
        const code = message.name === "run_failed" ? toCode(message.data.code ?? "") : (lost?.code ?? "connection_lost");
        return yield { type: "failed", failure: { code, runId }, view };
      }
    }
    if (lostAt === null) {
      lostAt = Date.now();
      yield { type: "reconnecting" };
    } else if (Date.now() - lostAt >= GIVE_UP_AFTER) {
      return yield failed(searchId, { code: "connection_lost", runId });
    }
    await wait(WAITS[Math.min(tries++, WAITS.length - 1)] * 1000, signal);
    if (signal?.aborted) return;
    // The events cannot say why they were refused.
    const access = await request<Me>("/api/me").then(
      (me) => me.access === "invited",
      (error) => !(error instanceof ServiceError && error.noAccess),
    );
    if (!access) return yield failed(searchId, { code: "signed_out", runId });
  }
}

/** Sent again once if there was no answer. The key makes that safe: the service starts one run for it. */
async function startRun(path: string, body: object, signal?: AbortSignal): Promise<string> {
  const post = () => request<{ run_id: string }>(path, { method: "POST", body, headers: { "Idempotency-Key": key } });
  const key = crypto.randomUUID();
  const { run_id } = await post().catch(async (error) => {
    if (error instanceof ServiceError) throw error;
    await wait(1000, signal);
    return post();
  });
  return run_id;
}

export function createServiceClient(): SearchClient {
  return {
    list: () => request<SearchSummary[]>("/api/searches"),
    create: async () => (await request<{ id: string }>("/api/searches", { method: "POST" })).id,
    get,
    async *run(view, criteria, action, signal) {
      let runId: string;
      try {
        runId = await startRun(`${address(view.id)}/runs`, { action, criteria, base_version: view.version }, signal);
      } catch (error) {
        const busy = error instanceof ServiceError && error.problem.code === "busy" && error.problem.run_id;
        if (!busy) return yield failed(view.id, toFailure(error));
        runId = busy; // this search is already running, perhaps from another tab
      }
      yield* follow(view.id, runId, signal);
    },
    async *follow(view, signal) {
      if (view.active_run) yield* follow(view.id, view.active_run.id, signal);
    },
    cancel: (runId) => request(`/api/runs/${encodeURIComponent(runId)}/cancel`, { method: "POST" }),
    regions: () => request<Region[]>("/api/regions"),
  };
}
