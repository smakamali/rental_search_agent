import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import type { Home } from "@/api/types";
import rentJson from "@/sample/rent.json";
import { SelectedCard } from "./selected-card";

const card = (lift: number) => {
  render(
    <SelectedCard home={(rentJson as unknown as Home[])[0]} hidden={false} lift={lift}>
      See details
    </SelectedCard>,
  );
  return screen.getByRole("region", { name: "Selected home" });
};

test("above Google's logo, the card floats clear of the map's edge, with room around its text", () => {
  const lifted = card(32);
  expect(lifted.style.bottom).toBe("32px");
  expect(lifted).toHaveClass("left-3", "rounded-panel", "border", "px-6");
});

test("with no logo to clear, the card cuts the map's corner, in line with the page", () => {
  const cut = card(0);
  expect(cut.style.bottom).toBe("-1px");
  expect(cut).toHaveClass("-left-px", "rounded-tr-panel");
  expect(cut).not.toHaveClass("px-6");
});
