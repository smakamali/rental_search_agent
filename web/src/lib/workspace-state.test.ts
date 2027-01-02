import { expect, test } from "vitest";
import { type WorkspaceState, workspaceReducer } from "./workspace-state";

test("switching view keeps everything else", () => {
  const s: WorkspaceState = { view: "map", pinLabel: "match", sort: "price", selectedId: "a", hotId: null };
  expect(workspaceReducer(s, { type: "setView", view: "scorecard" })).toEqual({ ...s, view: "scorecard" });
});

test("a home that left the results is replaced by the best one", () => {
  const s: WorkspaceState = { view: "map", pinLabel: "rank", sort: "match", selectedId: "gone", hotId: "gone" };
  expect(workspaceReducer(s, { type: "homesChanged", ids: ["b", "c"] })).toMatchObject({ selectedId: "b", hotId: null });
  expect(workspaceReducer(s, { type: "homesChanged", ids: [] })).toMatchObject({ selectedId: null });
  expect(workspaceReducer(s, { type: "homesChanged", ids: ["b", "gone"] })).toMatchObject({ selectedId: "gone" });
});
