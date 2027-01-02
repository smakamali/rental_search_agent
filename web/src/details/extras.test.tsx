import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { act, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { type Failure, RequestFailed, type SearchClient, SearchClientContext } from "@/api/client";
import type { Home, Route, Summary } from "@/api/types";
import { renderWithService } from "@/testing/service";
import { rentHomes } from "@/testing/view";
import { Details } from "./details";

const SUMMARY: Summary = { text: "Bright and quiet.", matches: ["Fits your budget"], gaps: ["Pets are not mentioned"] };
const leg = (mode: Route["parts"][number]["mode"], minutes: number, line: string | null = null, path: string[] = []) => ({ mode, minutes, line, from_stop: null, to_stop: null, path });
const ROUTE: Route = { minutes: 22, parts: [leg("walk", 5, null, ["??"]), leg("wait", 0), leg("transit", 14, "Expo Line"), leg("walk", 3)] };
const home: Home = {
  ...rentHomes[0],
  proximity: { "Work|transit": { duration_min: 22, distance_km: 8 }, "School|walk": { duration_min: 9, distance_km: 0.7 }, "Gym|walk": null },
};
const other: Home = { ...home, id: "other" };
const fails = (code: Failure["code"], scope?: Failure["scope"]) => new RequestFailed({ code, scope, runId: null });

const client = { summary: vi.fn(), route: vi.fn() };
const onRoute = vi.fn();
const details = (shown: Home) => <Details home={shown} searchId="s1" version={4} onRoute={onRoute} />;
/** Time goes by, and then what it set off arrives. */
async function pass(ms: number) {
  await act(() => vi.advanceTimersByTimeAsync(ms));
  await act(() => vi.advanceTimersByTimeAsync(10));
}

beforeEach(() => {
  vi.useFakeTimers();
  client.summary.mockReset().mockResolvedValue(SUMMARY);
  client.route.mockReset().mockResolvedValue(ROUTE);
  onRoute.mockReset();
});
afterEach(() => vi.useRealTimers());

test("flicking through homes uses up no summaries and no routes", async () => {
  const { rerender, queries } = renderWithService(details(home), client);
  for (let i = 0; i < 20; i++) {
    await pass(500);
    rerender(wrapped(queries, { ...home, id: `home-${i}` }));
  }
  expect(client.summary).not.toHaveBeenCalled();
  await pass(1100);
  expect(client.summary).toHaveBeenCalledOnce();
  expect(client.route).toHaveBeenCalledOnce();
  expect(client.summary.mock.calls[0].slice(0, 2)).toEqual(["s1", "home-19"]);
});

test("a summary says who wrote it, and is kept when the home is opened again", async () => {
  const { rerender, queries } = renderWithService(details(home), client);
  expect(screen.getByText("Reading the listing")).toBeInTheDocument();
  await pass(1100);
  const block = within(screen.getByRole("region", { name: "Summary written by AI" }));
  expect(block.getByText("Bright and quiet.")).toBeInTheDocument();
  expect(block.getByText("Fits your budget")).toBeInTheDocument();
  expect(block.getByText("Pets are not mentioned")).toBeInTheDocument();
  const [summary, listing] = ["Summary written by AI", "From the listing"].map((name) => screen.getByRole("heading", { name }));
  expect(summary.compareDocumentPosition(listing) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  rerender(wrapped(queries, other));
  await pass(1100);
  rerender(wrapped(queries, home));
  expect(screen.getByText("Bright and quiet.")).toBeInTheDocument();
  await pass(1100);
  expect(client.summary).toHaveBeenCalledTimes(2);
});

test("a summary that fails can be asked for again, and the facts stay", async () => {
  client.summary.mockRejectedValueOnce(fails("assistant_unavailable"));
  renderWithService(details(home), client);
  await pass(1100);
  expect(screen.getByText("The summary could not be written.")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "From the listing" })).toBeInTheDocument();
  expect(client.summary).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await pass(10);
  expect(screen.getByText("Bright and quiet.")).toBeInTheDocument();
});

test("a limit says when summaries are back, and offers nothing to press", async () => {
  client.summary.mockRejectedValue(fails("limit_reached", "user"));
  renderWithService(details(home), client);
  await pass(1100);
  expect(screen.getByText("You have used today's summaries. You can read new ones tomorrow.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
});

test("the first trip is told step by step, others when asked, and the last one goes on the map", async () => {
  const { unmount } = renderWithService(details(home), client);
  await pass(1100);
  expect(client.route.mock.calls).toEqual([["s1", home.id, "Work|transit"]]);
  expect(screen.getByText("Leaving now: 5 min walk, 14 min Expo Line, 3 min walk.")).toBeInTheDocument();
  expect(onRoute).toHaveBeenLastCalledWith(ROUTE);
  expect(screen.queryByRole("button", { name: /Gym/ })).toBeNull(); // no trip there to show
  const walk = { minutes: 9, parts: [leg("walk", 9)] };
  client.route.mockResolvedValue(walk);
  fireEvent.click(screen.getByRole("button", { name: "Show route to School on foot" }));
  await pass(10);
  expect(screen.getByText("Leaving now: 9 min walk.")).toBeInTheDocument();
  expect(onRoute).toHaveBeenLastCalledWith(walk);
  unmount();
  expect(onRoute).toHaveBeenLastCalledWith(null);
});

test("a route that fails leaves the trip time and can be asked for again", async () => {
  client.route.mockRejectedValueOnce(fails("route_unavailable"));
  renderWithService(details(home), client);
  await pass(1100);
  expect(screen.getByText("22 min, 8.0 km")).toBeInTheDocument();
  expect(screen.getByText("We could not get this route.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Show route to Work by transit" }));
  await pass(10);
  expect(screen.getByText(/^Leaving now: 5 min walk/)).toBeInTheDocument();
});

test("highlights and what nobody stated are listed, and left out when there are none", () => {
  const checklist = home.score_breakdown!.checklist.map((item, i) => (i === 0 ? { ...item, name: "Pets allowed", group: "amenity" as const, status: "unknown" as const } : item));
  const { rerender, queries } = renderWithService(
    details({ ...home, highlights: [{ title: "New", body: "Listed 2 days ago" }], score_breakdown: { ...home.score_breakdown!, checklist } }),
    client,
  );
  expect(within(screen.getByRole("region", { name: "Good to know" })).getByText("Listed 2 days ago")).toBeInTheDocument();
  expect(within(screen.getByRole("region", { name: "Worth asking about" })).getByText("Pets allowed")).toBeInTheDocument();
  rerender(wrapped(queries, { ...home, highlights: [], score_breakdown: null }));
  expect(screen.queryByText("Good to know")).toBeNull();
  expect(screen.queryByText("Worth asking about")).toBeNull();
});

/** The same page with another home. */
function wrapped(queries: QueryClient, shown: Home) {
  return (
    <QueryClientProvider client={queries}>
      <SearchClientContext value={client as unknown as SearchClient}>{details(shown)}</SearchClientContext>
    </QueryClientProvider>
  );
}
