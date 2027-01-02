import { QueryClient, QueryClientProvider, QueryObserver } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { expect, onTestFinished, test, vi } from "vitest";
import { type RunEvent, type SearchClient, SearchClientContext } from "@/api/client";
import type { SearchView } from "@/api/types";
import { aView, rentHomes } from "@/testing/view";
import { useRun } from "./use-run";

/** A run that the test moves along. */
function script() {
  const waiting: RunEvent[] = [];
  let wake = () => {};
  return {
    say(event: RunEvent) {
      waiting.push(event);
      wake();
    },
    async *events(signal?: AbortSignal): AsyncGenerator<RunEvent> {
      signal?.addEventListener("abort", () => wake());
      while (!signal?.aborted) {
        const event = waiting.shift();
        if (!event) await new Promise<void>((done) => (wake = done));
        else {
          yield event;
          if (event.type === "finished" || event.type === "failed") return;
        }
      }
    },
  };
}

function setUp(view: SearchView, current = true) {
  const run = script();
  const client = {
    run: vi.fn((_view, _criteria, _action, signal?: AbortSignal) => run.events(signal)),
    send: vi.fn((_view, _message, signal?: AbortSignal) => run.events(signal)),
    follow: vi.fn((_view, signal?: AbortSignal) => run.events(signal)),
    cancel: vi.fn(async () => {}),
  } satisfies Partial<SearchClient>;
  const queries = new QueryClient();
  queries.setQueryData(["search", view.id], view);
  const wrapper = ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={queries}>
      <SearchClientContext value={client as unknown as SearchClient}>{children}</SearchClientContext>
    </QueryClientProvider>
  );
  const hook = renderHook(({ view, current }) => useRun(view, current), { wrapper, initialProps: { view, current } });
  return { run, client, queries, ...hook, shown: () => queries.getQueryData<SearchView | null>(["search", view.id]) };
}

test("opening a search that is running shows its progress", async () => {
  const { client, run, result } = setUp(aView({ active_run: { id: "r1", action: "search", message: null } }));
  expect(client.follow).toHaveBeenCalledTimes(1);
  expect(result.current).toMatchObject({ action: "search", stage: "prepare" });
  await act(async () => run.say({ type: "stage", stage: "commute" }));
  expect(result.current.stage).toBe("commute");
  expect(client.run).not.toHaveBeenCalled();
});

test("trips that were removed are worked out again once, by themselves", async () => {
  const view = aView({ needs: "trips" });
  const { client, run, result, rerender } = setUp(view);
  expect(client.run).toHaveBeenCalledTimes(1);
  expect(client.run.mock.calls[0].slice(0, 3)).toEqual([view, view.criteria, "rerank"]);
  await act(async () => run.say({ type: "failed", failure: { code: "limit_reached", runId: null, scope: "user", needed: 1, left: 0 }, view }));
  rerender({ view: { ...view }, current: true });
  expect(client.run).toHaveBeenCalledTimes(1);
  expect(result.current.failure?.code).toBe("limit_reached");
});

test.each([
  ["homes that were never ranked", aView({ needs: "ranking" })],
  ["homes that can only be fetched again", aView({ needs: "trips", homes: [], can_rerank: false })],
  ["an expired search", aView({ homes: null, expired: true })],
])("%s wait for the person", (_name, view) => {
  expect(setUp(view).client.run).not.toHaveBeenCalled();
});

test("a remembered copy starts nothing until the latest one is here", () => {
  const run = script();
  const client = { run: vi.fn(() => run.events()) };
  const queries = new QueryClient();
  const wrapper = ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={queries}>
      <SearchClientContext value={client as unknown as SearchClient}>{children}</SearchClientContext>
    </QueryClientProvider>
  );
  const view = aView({ needs: "trips" });
  const { rerender } = renderHook(({ current }) => useRun(view, current), { wrapper, initialProps: { current: false } });
  expect(client.run).not.toHaveBeenCalled();
  rerender({ current: true });
  expect(client.run).toHaveBeenCalledTimes(1);
});

test("a failure shows the homes the service has now", async () => {
  const { run, result, shown } = setUp(aView({ homes: null }));
  act(() => void result.current.start(aView().criteria, "search"));
  const saved = aView({ version: 5, homes: rentHomes.slice(0, 3), needs: "ranking" });
  await act(async () => run.say({ type: "failed", failure: { code: "worker_lost", runId: "r1" }, view: saved }));
  expect(shown()!.homes).toHaveLength(3);
  expect(result.current).toMatchObject({ stage: null, failure: { code: "worker_lost", runId: "r1" } });
});

test("new homes are announced, and one run goes at a time", async () => {
  const { client, run, result, shown } = setUp(aView());
  act(() => void result.current.start(aView().criteria, "search"));
  act(() => void result.current.start(aView().criteria, "search"));
  expect(client.run).toHaveBeenCalledTimes(1);
  await act(async () => run.say({ type: "reconnecting" }));
  expect(result.current.reconnecting).toBe(true);
  await act(async () => run.say({ type: "stage", stage: "rank" }));
  expect(result.current.reconnecting).toBe(false);
  await act(async () => run.say({ type: "finished", view: aView({ homes: rentHomes.slice(0, 2) }) }));
  expect(result.current.news).toBe("2 homes for rent");
  expect(shown()!.homes).toHaveLength(2);
});

test("stopping asks the service once, and can be tried again if that fails", async () => {
  const { client, run, result } = setUp(aView());
  act(() => void result.current.start(aView().criteria, "search"));
  expect(result.current.stop).toBeNull(); // nothing to stop yet
  await act(async () => run.say({ type: "started", runId: "r1" }));
  client.cancel.mockRejectedValueOnce(new Error("offline"));
  const quiet = vi.spyOn(console, "error").mockImplementation(() => {});
  await act(async () => result.current.stop!());
  quiet.mockRestore();
  expect(result.current.stopping).toBe(false);
  await act(async () => result.current.stop!());
  expect(client.cancel).toHaveBeenLastCalledWith("r1");
  expect(result.current.stopping).toBe(true);
  await act(async () => run.say({ type: "failed", failure: { code: "cancelled", runId: "r1" }, view: aView() }));
  expect(result.current).toMatchObject({ stopping: false, stage: null, failure: { code: "cancelled" } });
});

test("leaving the page stops following", async () => {
  const { client, unmount } = setUp(aView({ active_run: { id: "r1", action: "search", message: null } }));
  const signal = client.follow.mock.calls[0][1]!;
  unmount();
  await waitFor(() => expect(signal.aborted).toBe(true));
});

test.each(["online", "visibilitychange"])("after a lost connection, %s looks for the homes again", async (event) => {
  const view = aView({ active_run: { id: "r1", action: "search", message: null } });
  const { queries, run, result, shown } = setUp(view);
  const latest = aView({ version: 9, homes: rentHomes });
  const look = vi.fn(async () => latest);
  onTestFinished(new QueryObserver(queries, { queryKey: ["search", view.id], queryFn: look, staleTime: Infinity }).subscribe(() => {}));
  await act(async () => void (event === "online" ? window : document).dispatchEvent(new Event(event)));
  expect(look).not.toHaveBeenCalled(); // nothing was lost yet
  await act(async () => run.say({ type: "failed", failure: { code: "connection_lost", runId: "r1" }, view: null }));
  expect(result.current.failure?.code).toBe("connection_lost");
  await act(async () => void (event === "online" ? window : document).dispatchEvent(new Event(event)));
  await waitFor(() => expect(result.current.failure).toBeNull());
  expect(shown()).toEqual(latest);
});

test("looking again without an answer keeps the message", async () => {
  const view = aView({ active_run: { id: "r1", action: "search", message: null } });
  const { queries, run, result } = setUp(view);
  const look = vi.fn(async () => Promise.reject(new TypeError("Failed to fetch")));
  onTestFinished(new QueryObserver(queries, { queryKey: ["search", view.id], queryFn: look, staleTime: Infinity, retry: false }).subscribe(() => {}));
  await act(async () => run.say({ type: "failed", failure: { code: "connection_lost", runId: "r1" }, view: null }));
  await act(async () => void window.dispatchEvent(new Event("online")));
  await waitFor(() => expect(look).toHaveBeenCalled());
  expect(result.current.failure?.code).toBe("connection_lost");
});

test("a remembered copy of a run that has ended shows no progress", async () => {
  const { client, result, rerender } = setUp(aView({ active_run: { id: "r1", action: "search", message: null } }), false);
  expect(result.current.stage).toBeNull(); // and the form can be used, should the fresh copy never come
  rerender({ view: aView({ version: 9 }), current: true });
  expect(result.current.stage).toBeNull();
  expect(client.follow).not.toHaveBeenCalled();
});

const chatting = () => setUp(aView({ conversation: [] }));

test("an answer comes in pieces, with the steps taken", async () => {
  const { client, run, result } = chatting();
  let back: Promise<string | null>;
  act(() => void (back = result.current.send({ text: "Cheaper" })));
  expect(client.send.mock.calls[0].slice(1, 2)).toEqual([{ text: "Cheaper" }]);
  expect(result.current).toMatchObject({ running: true, action: "chat", stage: null, reply: { sent: "Cheaper", text: "", steps: [] } });
  await act(async () => {
    run.say({ type: "started", runId: "r1" });
    run.say({ type: "text", text: "Let me look." });
    run.say({ type: "textReset" });
    run.say({ type: "step", seq: 1, label: "Searching listings" });
    run.say({ type: "step", seq: 2, label: "Ranking" });
    run.say({ type: "stepDone", seq: 1, ok: true });
    run.say({ type: "stepDone", seq: 2, ok: false });
    run.say({ type: "text", text: "Here are " });
    run.say({ type: "text", text: "six." });
  });
  expect(result.current.reply).toEqual({
    sent: "Cheaper",
    text: "Here are six.",
    steps: [{ seq: 1, label: "Searching listings", state: "done" }, { seq: 2, label: "Ranking", state: "failed" }],
  });
  await act(async () => run.say({ type: "finished", view: aView({ version: 5 }) }));
  expect(result.current).toMatchObject({ running: false, reply: null, failure: null, news: "The assistant has answered." });
  expect(await back!).toBeNull();
});

test("choices are shown as they were sent", () => {
  const { result } = chatting();
  act(() => void result.current.send({ questionId: "q1", selected: ["Vancouver", "Burnaby"] }));
  expect(result.current.reply?.sent).toBe("Vancouver, Burnaby");
});

test.each([
  ["was never sent", { code: "limit_reached", runId: null }, aView(), "Cheaper"],
  ["got no answer", { code: "assistant_unavailable", runId: "r1" }, aView({ unsent: "Cheaper" }), "Cheaper"],
  ["is part of the conversation already", { code: "cancelled", runId: "r1" }, aView(), null],
  ["may still be answered", { code: "connection_lost", runId: "r1" }, null, null],
] as const)("a message that %s", async (_name, failure, view, back) => {
  const { run, result } = chatting();
  let returned: string | null | undefined;
  act(() => void result.current.send({ text: "Cheaper" }).then((text) => (returned = text)));
  await act(async () => run.say({ type: "failed", failure, view }));
  expect(returned).toBe(back);
  expect(result.current).toMatchObject({ running: false, action: "chat", failure: { code: failure.code } });
});

test("opening a search whose assistant is at work follows it", async () => {
  const { client, run, result } = setUp(aView({ active_run: { id: "r1", action: "chat", message: "Cheaper" } }));
  expect(client.follow).toHaveBeenCalledTimes(1);
  await act(async () => run.say({ type: "text", text: "Here" }));
  expect(result.current).toMatchObject({ running: true, stage: null, reply: { sent: "Cheaper", text: "Here" } });
});

test("nothing is sent while something runs", async () => {
  const { client, result } = chatting();
  act(() => void result.current.start(aView().criteria, "search"));
  expect(await result.current.send({ text: "Hi" })).toBe("Hi");
  expect(client.send).not.toHaveBeenCalled();
});
