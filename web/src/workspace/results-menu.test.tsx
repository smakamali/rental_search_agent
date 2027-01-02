import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { ResultsMenu } from "./results-menu";

const show = async (change: Partial<React.ComponentProps<typeof ResultsMenu>> = {}) => {
  const onAgain = vi.fn();
  render(<ResultsMenu searchedAt="2027-01-01T20:00:00Z" cities={2} running={false} onAgain={onAgain} exportUrl={(format) => `/export?format=${format}`} {...change} />);
  await userEvent.click(screen.getByRole("button", { name: "Update or download" }));
  return onAgain;
};

test("searching again says what it uses", async () => {
  const onAgain = await show();
  expect(screen.getByText("Gets the newest listings. Uses 2 of today's city searches.")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Search again" }));
  expect(onAgain).toHaveBeenCalledOnce();
  expect(screen.queryByRole("button", { name: "Search again" })).toBeNull();
});

test("the homes can be downloaded in both formats", async () => {
  await show();
  expect(screen.getByRole("link", { name: "Excel" })).toHaveAttribute("href", "/export?format=xlsx");
  expect(screen.getByRole("link", { name: "CSV" })).toHaveAttribute("href", "/export?format=csv");
});

test("samples have nothing to download, and a search under way is not started again", async () => {
  await show({ exportUrl: () => null, running: true, cities: 1 });
  expect(screen.queryByRole("link")).toBeNull();
  expect(screen.getByText(/Uses 1 of today's city searches/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Search again" })).toBeDisabled();
});
