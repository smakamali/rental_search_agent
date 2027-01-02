import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import type { SearchView } from "@/api/types";
import { renderWithService } from "@/testing/service";
import { aView } from "@/testing/view";
import { SaveSearch } from "./save-search";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));
const client = { update: vi.fn(), remove: vi.fn() };
beforeEach(() => {
  replace.mockClear();
  client.update.mockReset().mockResolvedValue(undefined);
  client.remove.mockReset().mockResolvedValue(undefined);
});

function open(view: SearchView = aView()) {
  const { queries } = renderWithService(<SaveSearch search={view} />, client);
  queries.setQueryData(["search", "s1"], view);
  return { queries, now: () => queries.getQueryData<SearchView>(["search", "s1"]) };
}
const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));

test("saving offers a name, which can be changed", async () => {
  const { now } = open();
  await press("Save search");
  const name = screen.getByRole("textbox", { name: "Name" });
  expect(name).toHaveValue("Rent in Vancouver, Burnaby, up to $2,900, 2+ bedrooms");
  await userEvent.clear(name);
  await userEvent.type(name, "  Near work {Enter}");
  expect(client.update).toHaveBeenCalledWith("s1", { title: "Near work", saved: true });
  await waitFor(() => expect(now()).toMatchObject({ title: "Near work", saved: true }));
  expect(screen.queryByRole("textbox")).toBeNull();
});

test("a name is needed, and a failure keeps what was typed", async () => {
  client.update.mockRejectedValue(new Error("offline"));
  const { now } = open();
  await press("Save search");
  const name = screen.getByRole("textbox", { name: "Name" });
  await userEvent.clear(name);
  expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  await userEvent.type(name, "Near work{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("That did not work. Try again.");
  expect(name).toHaveValue("Near work");
  expect(now()).toMatchObject({ saved: false });
});

test("a saved search can be renamed or taken off the list", async () => {
  const { now } = open(aView({ title: "Near work", saved: true }));
  await press("Saved");
  expect(screen.getByRole("textbox", { name: "Name" })).toHaveValue("Near work");
  await press("Remove from saved");
  expect(client.update).toHaveBeenCalledWith("s1", { saved: false });
  await waitFor(() => expect(now()).toMatchObject({ title: "Near work", saved: false }));
});

test("deleting asks first, then goes back to the list", async () => {
  const { queries } = open();
  await press("Save search");
  await press("Delete search");
  expect(client.remove).not.toHaveBeenCalled();
  expect(screen.getByText("Delete this search, its homes and its conversation? This cannot be undone.")).toBeVisible();
  await press("Keep it");
  await press("Delete search");
  await press("Delete");
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/search"));
  expect(client.remove).toHaveBeenCalledWith("s1");
  expect(queries.getQueryData(["search", "s1"])).toBeUndefined();
});

test("a search that was only talked about is offered a plain name", async () => {
  const view = aView({ homes: null });
  open({ ...view, criteria: { ...view.criteria, cities: [] } });
  await press("Save search");
  expect(screen.getByRole("textbox", { name: "Name" })).toHaveValue("New search");
});
